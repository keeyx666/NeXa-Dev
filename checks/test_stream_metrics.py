"""The stream remains text-first; token usage is optional and never guessed by the server."""
import json
import unittest
from unittest.mock import Mock

from checks.test_gateway_jobs_lucif import DONE, MESSAGES, Response, Transport, delta
from gateway.dev_access import _events, ToolActivity
from gateway.jobs import ProviderUnavailable
from gateway.lucif import Lucif
from gateway.provider_router import OwnerModels
from gateway.provider_sse import completion


def usage(count):
    frame = {'choices': [], 'usage': {'completion_tokens': count, 'other': 'do-not-relay'}}
    return b'data: ' + json.dumps(frame).encode() + b'\n\n'


class StreamMetricsTests(unittest.TestCase):
    def test_text_immediate_final_usage_and_no_guess_from_chunk_count(self):
        for count in (9, None, 0, -1, True, 1.5, '1', 10000001):
            wire = Transport(Response(delta('awal') + delta('akhir') + usage(count) + DONE))
            wire.sock = Mock()
            provider = Lucif('fixture', ['m'], connect=wire.connect, request_usage=True)
            source = OwnerModels(provider).stream('m', MESSAGES)
            reply = _events(source, lambda *_: None)
            self.assertIn(b'awal', next(reply))
            self.assertEqual(0, wire.closed)
            rest = b''.join(reply)
            self.assertTrue(rest.endswith(DONE))
            self.assertIn(b'akhir', rest)
            self.assertEqual(count == 9, b'completion_tokens' in rest)
            self.assertNotIn(b'do-not-relay', rest)
            self.assertEqual({'include_usage': True}, json.loads(wire.calls[0][3])['stream_options'])
            wire.sock.settimeout.assert_called_once_with(90)

    def test_usage_only_or_interrupted_cannot_fake_completion(self):
        for frame in (usage(9) + DONE, delta('awal') + usage(9)):
            wire = Transport(Response(frame))
            source = Lucif('fixture', ['m'], connect=wire.connect).stream('m', MESSAGES)
            self.assertNotIn(DONE, b''.join(_events(source, lambda *_: None)))
        self.assertNotIn(DONE, b''.join(_events([ToolActivity('test', 'done')], lambda *_: None)))

    def test_deadline_after_blocking_read_and_no_replay(self):
        times = iter([1, 121])
        with self.assertRaises(ProviderUnavailable):
            list(completion(Response(delta('terlambat') + DONE), 120, lambda: next(times), None, None))
        for n in (29, 901, True):
            with self.assertRaises(ValueError):
                Lucif('fixture', ['m'], deadline=n)

    def test_joining_for_durable_jobs_still_returns_only_text(self):
        wire = Transport(Response(delta('halo') + usage(12) + DONE))
        self.assertEqual('halo', Lucif('fixture', ['m'], connect=wire.connect).generate('m', MESSAGES))
        self.assertEqual(1, len(wire.calls))
