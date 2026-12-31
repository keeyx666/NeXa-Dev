import unittest
from io import BytesIO
from unittest.mock import Mock

from gateway.jobs import ProviderUnavailable
from gateway.provider_router import LOCAL_PREFIX, LocalProvider, OwnerModels

MESSAGES = [{'role': 'user', 'content': 'fixture'}]
FRAME = b'{"message":{"role":"assistant","content":"one","thinking":"not emitted"},"done":false}\n'
DONE = b'{"message":{"role":"assistant","content":" two"},"done":true,"done_reason":"stop","eval_count":2}\n'


def fake(media, raw):
    response = BytesIO(raw)
    response.status = 200
    response.getheader = lambda *_: media
    connection = Mock()
    connection.getresponse.return_value = response
    return connection, response


class ProviderRouterTests(unittest.TestCase):
    def test_exact_local_endpoint_and_catalog(self):
        for invalid in ('http://localhost:11434', 'http://127.0.0.1:65536', 'http://127.0.0.1:11434/tools', 'https://127.0.0.1:11434'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                LocalProvider(invalid, ['one'])
        connection, response = fake('application/json', b'{"models":[{"name":"one","size":25},{"name":"two","size":30},{"name":"cloud","size":1,"remote_host":"test"}]}')
        connector = Mock(return_value=connection)
        local = LocalProvider('http://127.0.0.1:11434', ['one', 'cloud'], connect=connector)
        self.assertEqual({'one'}, local.active_models())
        connector.assert_called_once_with('127.0.0.1', 11434, timeout=20)
        self.assertEqual(('GET', '/api/tags'), connection.request.call_args.args)
        self.assertTrue(response.closed)

    def test_local_provider_malformed_catalog_is_unavailable(self):
        for raw in (b'{}', b'{"models":null}', b'{"models":[{"name":"one"}]}', b'{bad}\n'):
            connection, response = fake('application/json', raw)
            with self.subTest(raw=raw):
                with self.assertRaises(ProviderUnavailable):
                    LocalProvider('http://127.0.0.1:11434', ['one'], connect=Mock(return_value=connection)).active_models()
                self.assertTrue(response.closed)

    def test_stream_completion_or_fail_closed(self):
        for tail in (DONE, b'', DONE.rstrip(), DONE.replace(b'"stop"', b'"length"')):
            with self.subTest(tail=tail):
                connection, response = fake('application/x-ndjson', FRAME + tail)
                local = LocalProvider('http://127.0.0.1:11434', ['one'], connect=Mock(return_value=connection))
                stream = local.stream('one', MESSAGES)
                self.assertEqual('one', next(stream))
                if tail == DONE:
                    self.assertEqual([' two'], list(stream))
                else:
                    with self.assertRaises(ProviderUnavailable):
                        next(stream)
                self.assertTrue(response.closed)
                connection.close.assert_called_once()

    def test_provider_outage_does_not_replay_to_another_provider(self):
        remote, local = Mock(), Mock()
        remote.active_models.side_effect = ProviderUnavailable
        local.active_models.return_value = {'one'}
        local.generate.return_value = 'fixture answer'
        remote.generate.side_effect = ProviderUnavailable
        router = OwnerModels(remote, local)
        self.assertEqual({LOCAL_PREFIX + 'one'}, router.catalog())
        self.assertTrue(router.active(LOCAL_PREFIX + 'one'))
        with self.assertRaises(ProviderUnavailable):
            router.generate('one', MESSAGES)
        local.generate.assert_not_called()
        self.assertEqual('fixture answer', router.generate(LOCAL_PREFIX + 'one', MESSAGES))
        local.generate.assert_called_once_with('one', MESSAGES)
