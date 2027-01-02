"""Astra loopback policies: no external provider, model, key or native runtime needed."""
from contextlib import contextmanager
from http.client import HTTPConnection
from importlib import import_module
from io import BytesIO
import json
from threading import Event, Thread
from unittest import TestCase
from unittest.mock import Mock, patch

from scripts.astra_chat import CHAT, DEFAULT, FRESH, MAX_BYTES, LocalServer, TooLarge, Worker, fit_history, prepare


def turn(role, text):
    return {'role': role, 'content': text}


ASK = turn('user', '7 + 5?')
OLD = [turn('user', 'old'), turn('assistant', 'prior reply')]
SYSTEM = turn('system', 'Use Indonesian.')


class AstraRequests(TestCase):
    def test_default_passes_complete_history_without_a_turn_or_output_cap(self):
        rows = [SYSTEM] + OLD * 150 + [ASK]
        result = prepare({'model': DEFAULT, 'messages': rows, 'stream': True})
        self.assertEqual(result, {'model': DEFAULT, 'messages': rows, 'stream': True})

    def test_explicit_budget_and_no_limit_sentinels(self):
        for field in ('max_tokens', 'max_completion_tokens', 'n_predict'):
            for limit in (None, 0, -1, 7, 50000):
                with self.subTest(field=field, limit=limit):
                    result = prepare({'model': DEFAULT, 'messages': [ASK], field: limit})
                    self.assertEqual(result.get('max_tokens'), limit if limit and limit > 0 else None)
            for bad in (True, '9', -2, 12.9):
                with self.assertRaises(ValueError):
                    prepare({'model': DEFAULT, 'messages': [ASK], field: bad})

    def test_no_context_sends_just_text_of_latest_user_and_disables_caching(self):
        data = {'model': FRESH, 'messages': [SYSTEM] + OLD + [dict(ASK, name='old', tool_calls=['old'])],
                'tools': ['old'], 'cache_prompt': True, 'id_slot': 7, 'prompt': 'old', 'grammar': 'old',
                'messages_history': OLD, 'chat_template_kwargs': {'extra': 'old'}}
        self.assertEqual(prepare(data), {'model': DEFAULT, 'messages': [ASK], 'cache_prompt': False})
        self.assertEqual(len(data['messages']), 4)

    def test_text_parts_and_fresh_requires_a_current_user(self):
        parts = [{'type': 'text', 'text': x} for x in ('Halo', 'dunia')]
        self.assertEqual(prepare({'model': FRESH, 'messages': [turn('user', parts)]})['messages'],
                         [turn('user', 'Halo\ndunia')])
        for rows in ([], [None], OLD, [ASK, SYSTEM], [turn('user',' ')], [turn('user',[{'type':'image_url'}])]):
            with self.assertRaises(ValueError):
                prepare({'model': FRESH, 'messages': rows})
        with self.assertRaises(ValueError):
            prepare({'model': 'Other', 'messages': [ASK]})

    def test_drop_oldest_complete_turns_and_keep_current_tools_and_instructions(self):
        pinned = turn('developer', 'Follow the format.')
        tools = [dict(turn('assistant', ''), tool_calls=[{'id':'x'}]), dict(turn('tool', 'result'),tool_call_id='x')]
        recent = [turn('user','recent'),turn('assistant','recent answer')]
        req = {'messages': [SYSTEM] + OLD + tools + [pinned] + recent + [ASK] + tools, 'stream': True}
        pruned = fit_history(req, 8, lambda candidate: len(candidate['messages']))
        self.assertEqual(pruned['messages'], [SYSTEM,pinned]+recent+[ASK]+tools)
        self.assertTrue(pruned['stream'])
        self.assertEqual(req['messages'][1]['content'], 'old')

    def test_never_cut_system_or_final_text_even_at_capacity(self):
        for messages in ([ASK], [SYSTEM] + OLD + [ASK], [SYSTEM]):
            with self.assertRaises(TooLarge):
                fit_history({'messages': messages}, 10, lambda candidate: 10)

    def test_no_gaps_when_an_intermediate_turn_will_not_fit(self):
        middle = turn('user', 'long' * 30)
        req = {'messages': OLD*20 + [middle, turn('assistant','x'),ASK]}
        self.assertEqual(fit_history(req, 60, lambda q: sum(len(m['content']) for m in q['messages']))['messages'], [ASK])


class Reply(BytesIO):
    def __init__(self, status, error=None):
        super().__init__(json.dumps({'error': error}).encode())
        self.status = status


class AstraWorker(TestCase):
    def setUp(self):
        self.worker = Worker('/tmp/no-llama-test.sock', b'test')
        self.worker.context = 512
        self.worker.count = Mock(return_value=30)
        self.req = {'messages': OLD + [ASK]}

    def test_only_retry_on_confirmed_input_overflow_once(self):
        overflow = {'type':'exceed_context_size_error', 'n_ctx':512}
        self.worker.request = Mock(side_effect=[Reply(400,overflow),Reply(200)])
        with self.worker.chat(self.req) as (reply, dropped):
            self.assertEqual((reply.status,dropped), (200,2))
        self.worker.request.assert_called_with(CHAT, {'messages':[ASK]}, peer=None)
        self.worker.request = Mock(side_effect=[Reply(400,overflow),Reply(400,overflow)])
        with self.assertRaises(TooLarge), self.worker.chat(self.req):
            self.fail('must not return success')
        self.assertEqual(self.worker.request.call_count, 2)

    def test_never_replay_on_other_errors_or_disconnect(self):
        for status in (400, 401, 503, 200):
            self.worker.request = Mock(return_value=Reply(status, {'type':'bad_parameter'}))
            with self.assertRaises((OSError, ValueError)), self.worker.chat(self.req):
                raise BrokenPipeError()
            self.worker.request.assert_called_once_with(CHAT, self.req, peer=None)
        self.worker.count.assert_not_called()


class AstraHTTP(TestCase):
    def setUp(self):
        self.worker = Worker('/tmp/no-llama-test.sock', b'test')
        self.server = LocalServer(self.worker, 0)
        self.assertEqual(self.server.server_address[0], '127.0.0.1')
        thread = Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.shutdown)

    def call(self, path=CHAT, payload=None, **headers):
        c = HTTPConnection('127.0.0.1', self.server.server_port, timeout=4)
        try:
            c.request('GET' if payload is None else 'POST', path,
                      None if payload is None else json.dumps(payload),
                      {'Authorization': 'Bearer test', 'Content-Type':'application/json', **headers})
            reply = c.getresponse()
            return reply.status, reply.read()
        finally:
            c.close()

    def test_health_cannot_report_success_if_native_worker_is_gone(self):
        self.worker.data = Mock(side_effect=OSError('unreachable'))
        self.assertEqual(self.call('/health')[0],503)
        self.worker.data.assert_called_once_with('/health')
        self.worker.data = Mock(return_value={'status':'ok'})
        self.assertEqual(self.call('/health')[0],200)

    def test_denied_requests_never_touch_worker(self):
        self.worker.request = Mock(side_effect=AssertionError('unexpected native request'))
        for path in (CHAT,'/v1/models'):
            self.assertEqual(self.call(path, {} if path == CHAT else None, Authorization='Bearer wrong')[0],401)
        for route in ('/completion','/tokenize','/v1/responses','/props'):
            self.assertEqual(self.call(route, {})[0],404)
        self.assertEqual(self.call(payload={}, **{'Content-Length':str(MAX_BYTES+1)})[0],413)
        self.assertEqual(self.call(payload={'model':'Unknown','messages':[ASK]})[0],400)
        self.worker.request.assert_not_called()

    def test_fresh_alias_echoed_and_removed_rows_not_sent_to_worker(self):
        @contextmanager
        def chat(body, *, peer):
            self.assertIsNotNone(peer)
            self.assertEqual(body, {'model': DEFAULT,'messages':[ASK],'cache_prompt':False})
            yield BytesIO(b'{"model":"Astra","choices":[]}'), 0
        self.worker.chat = chat
        status,raw = self.call(payload={'model':FRESH,'messages':[SYSTEM]+OLD+[ASK]})
        self.assertEqual(status,200)
        self.assertEqual(json.loads(raw)['model'],FRESH)

    def test_first_sse_event_arrives_while_worker_is_still_running(self):
        import socket
        unblock = Event()
        event = b'data: {"model":"Astra","choices":[{"delta":{"content":"Hi"}}]}\n\n'

        @contextmanager
        def chat(body, *, peer):
            self.assertEqual(peer.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY), 1)

            def lines():
                yield event[:-1]
                yield b'\n'
                if unblock.wait(5):
                    yield b'data: [DONE]\n\n'

            stream = Mock()
            stream.__iter__ = Mock(return_value=lines())
            stream.headers.get_content_type.return_value = 'text/event-stream'
            yield stream, 0

        self.worker.chat = chat
        client = HTTPConnection('127.0.0.1', self.server.server_port, timeout=3)
        try:
            client.request('POST', CHAT, json.dumps({'model': FRESH, 'stream': True, 'messages': [ASK]}),
                           {'Authorization': 'Bearer test', 'Content-Type': 'application/json'})
            with client.getresponse() as response:
                self.assertEqual(response.status, 200)
                frame = json.loads(response.readline()[6:])
                self.assertEqual(frame['model'], FRESH)
                self.assertEqual(frame['choices'][0]['delta']['content'], 'Hi')
                self.assertEqual(response.readline(), b'\n')
                unblock.set()
                self.assertEqual(response.read(), b'data: [DONE]\n\n')
        finally:
            unblock.set()
            client.close()

    def test_busy_slot_reports_busy_instead_of_queuing_for_an_hour(self):
        with self.server.slot, patch('scripts.astra_chat.SLOT_WAIT', 0):
            status, raw = self.call(payload={'model':DEFAULT, 'messages':[ASK]})
        self.assertEqual(status, 503)
        self.assertEqual(json.loads(raw)['error']['type'], 'server_busy')
        self.assertNotIn(b'7 + 5', raw)

    def test_malformed_incomplete_stream_is_not_a_successful_end(self):
        @contextmanager
        def chat(body, *, peer):
            stream = BytesIO(b'data: {"choices":[]}\n\n')
            stream.headers = Mock()
            stream.headers.get_content_type.return_value = 'text/event-stream'
            yield stream, 0
        self.worker.chat = chat
        status,raw = self.call(payload={'model':DEFAULT,'messages':[ASK],'stream':True})
        self.assertEqual(status,200)
        self.assertIn(b'"error"',raw)
        self.assertNotIn(b'[DONE]',raw)
        self.assertFalse(self.server.slot.locked())


class AstraStop(TestCase):
    def test_disconnect_releases_wait_for_native_model_before_first_token(self):
        import socket
        from scripts.astra_chat import cancel_on_disconnect
        a,b = socket.socketpair()
        c,d = socket.socketpair()
        with a,b,c,d,cancel_on_disconnect(b,c):
            d.settimeout(2)
            a.close()
            self.assertEqual(d.recv(1), b'')

    def test_watcher_does_not_cancel_a_finished_or_different_request(self):
        import socket
        from scripts.astra_chat import cancel_on_disconnect
        a,b = socket.socketpair()
        c,d = socket.socketpair()
        with a,b,c,d:
            d.settimeout(2)
            with cancel_on_disconnect(b,c):
                c.sendall(b'1')
                self.assertEqual(d.recv(1),b'1')
            a.close()
            c.sendall(b'2')
            self.assertEqual(d.recv(1),b'2')


class AstraPerformance(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.launcher = import_module('scripts.start-astra-local')

    def test_mixed_cpu_selects_fast_pair_and_uses_permitted_batch_mask(self):
        capacities = {i: (1024 if i in (6, 7) else 471) for i in range(8)}
        self.assertEqual(self.launcher.cpu_args(range(8), capacities),
                         ['-t', '2', '-tb', '6', '--cpu-mask', 'c0', '--cpu-mask-batch', 'ff'])
        # The two fastest cores need not be the last numbered CPUs. Excluded cores stay excluded.
        caps = {0: 1024, 1: 1200, 2: 490, 3: 1024, 5: 500}
        self.assertEqual(self.launcher.cpu_args([0, 2, 3, 5], caps),
                         ['-t', '2', '-tb', '4', '--cpu-mask', '9', '--cpu-mask-batch', '2d'])

    def test_small_equal_or_unknown_topology_leaves_placement_to_os(self):
        self.assertEqual(self.launcher.cpu_args([5], {}), ['-t', '1', '-tb', '1'])
        for caps in ({}, {3: 512}, dict.fromkeys(range(8), 1024)):
            self.assertEqual(self.launcher.cpu_args(range(8), caps), ['-t', '3', '-tb', '6'])

    def test_memory_pressure_falls_back_without_altering_context_or_security(self):
        for info, expected in [('MemAvailable: 4200000 kB', '--repack'),
                               ('MemAvailable: 1800000 kB', '--no-repack'), ('', '--no-repack')]:
            with patch('pathlib.Path.read_text', return_value=info):
                args = self.launcher.launch_args('/tmp/fixture.sock')
            self.assertIn(expected, args)
            self.assertEqual('--load-mode' in args, expected == '--repack')
            self.assertNotIn('--mlock', args)
            for name in ('--offline', '--no-webui', '--no-slots', '--context-shift', '--log-disable'):
                self.assertIn(name, args)
            for flag, value in [('-c', '0'), ('--predict', '-1'), ('--host', '/tmp/fixture.sock'),
                                ('--parallel', '1'), ('--api-key-file', str(self.launcher.KEY))]:
                self.assertEqual(args[args.index(flag) + 1], value)
