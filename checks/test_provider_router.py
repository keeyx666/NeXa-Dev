import json
import unittest
from io import BytesIO
from unittest.mock import Mock

from gateway.jobs import ProviderUnavailable
from gateway.provider_router import LOCAL_PREFIX, LlamaLocalProvider, OwnerModels

MESSAGES = [{'role': 'user', 'content': 'fixture'}]
FRAME = b'data: {"choices":[{"index":0,"delta":{"content":"one"}}]}\n\n'
DONE = b'data: [DONE]\n\n'


def fake(media, raw):
    response = BytesIO(raw)
    response.status = 200
    response.getheader = lambda *_: media
    connection = Mock()
    connection.getresponse.return_value = response
    return connection, response


class ProviderRouterTests(unittest.TestCase):
    def test_exact_llama_endpoint_and_catalog(self):
        for invalid in ('http://localhost:8790', 'http://127.0.0.1:65536',
                        'http://127.0.0.1:8791/tools', 'https://127.0.0.1:8791'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                LlamaLocalProvider(invalid, ['qwen2.5-coder-14b-instruct'])
        connection, response = fake('application/json',
                                    b'{"data":[{"id":"qwen2.5-coder-14b-instruct"},{"id":"other"}]}')
        connector = Mock(return_value=connection)
        local = LlamaLocalProvider('http://127.0.0.1:8791/v1', ['qwen2.5-coder-14b-instruct'], connect=connector)
        self.assertEqual({'qwen2.5-coder-14b-instruct'}, local.active_models())
        connector.assert_called_once_with('127.0.0.1', 8791, timeout=20)
        self.assertEqual(('GET', '/v1/models'), connection.request.call_args.args)
        self.assertTrue(response.closed)

    def test_malformed_catalog_fails_closed(self):
        for raw in (b'{}', b'{"data":null}', b'{"data":[{"id":""}]}', b'{bad}'):
            connection, response = fake('application/json', raw)
            with self.subTest(raw=raw):
                with self.assertRaises(ProviderUnavailable):
                    LlamaLocalProvider('http://127.0.0.1:8791', ['qwen2.5-coder-14b-instruct'],
                                       connect=Mock(return_value=connection)).active_models()
                self.assertTrue(response.closed)

    def test_stream_completion_or_fail_closed(self):
        for tail in (DONE, b'', DONE.rstrip(),
                     b'data: {"choices":[{"index":0,"finish_reason":"length","delta":{}}]}\n\n' + DONE):
            with self.subTest(tail=tail):
                connection, response = fake('text/event-stream', FRAME + tail)
                local = LlamaLocalProvider('http://127.0.0.1:8791', ['qwen2.5-coder-14b-instruct'],
                                           connect=Mock(return_value=connection))
                stream = local.stream('qwen2.5-coder-14b-instruct', MESSAGES)
                self.assertEqual('one', next(stream))
                if tail == DONE:
                    self.assertEqual([], list(stream))
                else:
                    with self.assertRaises(ProviderUnavailable):
                        next(stream)
                self.assertTrue(response.closed)
                connection.close.assert_called_once()

    def test_request_uses_openai_compatible_contract(self):
        connection, response = fake('text/event-stream', FRAME + DONE)
        local = LlamaLocalProvider('http://127.0.0.1:8791', ['qwen2.5-coder-14b-instruct'],
                                   connect=Mock(return_value=connection))
        self.assertEqual(['one'], list(local.stream('qwen2.5-coder-14b-instruct', MESSAGES)))
        method, path = connection.request.call_args.args
        body = connection.request.call_args.kwargs['body']
        headers = connection.request.call_args.kwargs['headers']
        self.assertEqual(('POST', '/v1/chat/completions'), (method, path))
        self.assertEqual({'model': 'qwen2.5-coder-14b-instruct', 'messages': MESSAGES, 'stream': True}, json.loads(body))
        self.assertEqual('text/event-stream', headers['Accept'])

    def test_provider_outage_does_not_replay_to_another_provider(self):
        remote, local = Mock(), Mock()
        remote.active_models.side_effect = ProviderUnavailable
        local.active_models.return_value = {'qwen2.5-coder-14b-instruct'}
        local.generate.return_value = 'fixture answer'
        remote.generate.side_effect = ProviderUnavailable
        router = OwnerModels(remote, local)
        self.assertEqual({LOCAL_PREFIX + 'qwen2.5-coder-14b-instruct'}, router.catalog())
        self.assertTrue(router.active(LOCAL_PREFIX + 'qwen2.5-coder-14b-instruct'))
        with self.assertRaises(ProviderUnavailable):
            router.generate('qwen2.5-coder-14b-instruct', MESSAGES)
        local.generate.assert_not_called()
        self.assertEqual('fixture answer', router.generate(LOCAL_PREFIX + 'qwen2.5-coder-14b-instruct', MESSAGES))
        local.generate.assert_called_once_with('qwen2.5-coder-14b-instruct', MESSAGES)


    def test_undeclared_adapter_receives_only_text_request(self):
        adapter = Mock(spec=['stream', 'generate'])
        adapter.stream.return_value = iter(['streamed'])
        adapter.generate.return_value = 'generated'
        router = OwnerModels(adapter)
        specs = [{'type': 'function', 'function': {'name': 'skill_list'}}]
        sink = Mock()
        self.assertEqual(['streamed'], list(router.stream('model-a', MESSAGES, tools=specs, tool_sink=sink)))
        self.assertEqual('generated', router.generate('model-a', MESSAGES, tools=specs, tool_sink=sink))
        adapter.stream.assert_called_once_with('model-a', MESSAGES)
        adapter.generate.assert_called_once_with('model-a', MESSAGES)
        self.assertEqual([], sink.mock_calls)

    def test_text_adapter_does_not_receive_tool_history(self):
        adapter = Mock(spec=['stream', 'generate', 'SUPPORTS_TOOLS'])
        adapter.SUPPORTS_TOOLS = False
        router = OwnerModels(adapter)
        messages = MESSAGES + [
            {'role': 'assistant', 'content': None, 'tool_calls': [
                {'id': 'call_1', 'type': 'function',
                 'function': {'name': 'skill_list', 'arguments': '{}'}}]},
            {'role': 'tool', 'tool_call_id': 'call_1', 'content': '{"skills":[]}'},
        ]
        for send in (router.stream, router.generate):
            for specs in (None, [{'type': 'function', 'function': {'name': 'skill_list'}}]):
                with self.subTest(send=send.__name__, with_tools=specs is not None):
                    with self.assertRaises(ProviderUnavailable):
                        send('model-a', messages, tools=specs)
        adapter.stream.assert_not_called()
        adapter.generate.assert_not_called()


if __name__ == '__main__':
    unittest.main()
