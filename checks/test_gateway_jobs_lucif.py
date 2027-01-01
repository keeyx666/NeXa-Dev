import io
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from gateway.dev_access import ProviderRateLimited
from gateway.jobs import ProviderUnavailable
from gateway.lucif import CATALOG_TTL, HOST, MAX_CATALOG, MAX_EVENT, Lucif


class Response(io.BytesIO):
    def __init__(self, body, status=200, media='text/event-stream'):
        super().__init__(body)
        self.status = status
        self.media = media

    def getheader(self, key, default=''):
        return self.media if key.lower() == 'content-type' else default


class Transport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        self.closed = 0

    def connect(self, host, *, timeout):
        self.host = host
        self.timeout = timeout
        return self

    def request(self, method, path, *, body, headers):
        self.calls.append((self.host, method, path, body, headers))

    def getresponse(self):
        reply = self.responses.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def close(self):
        self.closed += 1


def delta(content):
    data = {'choices': [{'index': 0, 'delta': {'content': content}}]}
    return b'data: ' + json.dumps(data, ensure_ascii=False).encode() + b'\n\n'


DONE = b'data: [DONE]\n\n'
MESSAGES = [{'role': 'user', 'content': 'Halo'}]


class LucifTests(unittest.TestCase):
    def provider(self, *responses):
        self.transport = Transport(*responses)
        return Lucif('fixture-key', ['active', 'missing'], connect=self.transport.connect)

    def test_catalog_is_intersection_not_client_input(self):
        catalog = Response(b'{"data":[{"id":"active"},{"id":"unapproved"}]}', media='application/json; charset=utf-8')
        provider = self.provider(catalog)
        self.assertEqual({'active'}, provider.active_models())
        host, method, path, body, headers = self.transport.calls[0]
        self.assertEqual(('lucif.ai', 'GET', '/v1/models', None), (host, method, path, body))
        self.assertEqual('Bearer fixture-key', headers['Authorization'])
        self.assertTrue(catalog.closed)
        with self.assertRaises(PermissionError):
            list(provider.stream('unapproved', MESSAGES))
        self.assertEqual(1, len(self.transport.calls))

    def test_catalog_cache_coalesces_requests_and_expires_closed(self):
        now = [100.0]
        first = Response(b'{"data":[{"id":"active"}]}', media='application/json')
        changed = Response(b'{"data":[{"id":"missing"}]}', media='application/json')
        provider = self.provider(first, changed)
        with patch('gateway.lucif.monotonic', side_effect=lambda: now[0]):
            with ThreadPoolExecutor(max_workers=8) as pool:
                catalogs = list(pool.map(lambda _: provider.active_models(), range(16)))
            self.assertEqual([{'active'}] * 16, catalogs)
            self.assertEqual(1, len(self.transport.calls))
            now[0] += CATALOG_TTL + 0.1
            self.assertEqual({'missing'}, provider.active_models())
            self.assertEqual(2, len(self.transport.calls))
            now[0] += CATALOG_TTL + 0.1
            with self.assertRaises(ProviderUnavailable):
                provider.active_models()  # No stale positive result when refresh fails.
            self.assertTrue(first.closed and changed.closed)
            self.assertEqual(3, len(self.transport.calls))

    def test_stream_and_durable_generation_use_the_same_contract(self):
        events = (b': ping\r\n\r\ndata: {"choices":[{"delta":{"role":"assistant"}}]}\r\n\r\n'
                  + delta('Halo ') + delta('NeXa 🌏') + b'data: {"choices":[]}\n\n' + DONE)
        first, second = Response(events), Response(events)
        provider = self.provider(first, second)
        self.assertEqual(['Halo ', 'NeXa 🌏'], list(provider.stream('active', MESSAGES)))
        self.assertEqual('Halo NeXa 🌏', provider.generate('active', MESSAGES))
        host, method, path, body, headers = self.transport.calls[0]
        self.assertEqual((HOST, 'POST', '/v1/chat/completions'), (host, method, path))
        self.assertEqual({'model': 'active', 'messages': MESSAGES, 'stream': True}, json.loads(body))
        self.assertEqual('text/event-stream', headers['Accept'])
        self.assertTrue(first.closed and second.closed)
        self.assertEqual(2, self.transport.closed)

    def test_disconnect_closes_transport(self):
        reply = Response(delta('awal') + delta('akhir') + DONE)
        stream = self.provider(reply).stream('active', MESSAGES)
        self.assertEqual('awal', next(stream))
        stream.close()
        self.assertTrue(reply.closed)
        self.assertEqual(1, self.transport.closed)

    def test_partial_or_invalid_never_finishes(self):
        for data in (delta('partial'), delta('partial') + b'data: [DONE]\n', DONE,
                     delta(' ') + DONE, delta(42) + DONE, b'data: {bad}\n\n' + DONE,
                     b'event: error\ndata: {}\n\n' + DONE, b'data: {"error":"private"}\n\n',
                     b'data: {"choices":[{"finish_reason":"length","delta":{}}]}\n\n' + DONE,
                     b'data: ' + b'x' * MAX_EVENT + b'\n\n', delta('🌏' * 32001) + DONE):
            with self.subTest(size=len(data)):
                reply = Response(data)
                with self.assertRaises(ProviderUnavailable):
                    self.provider(reply).generate('active', MESSAGES)
                self.assertTrue(reply.closed)
                self.assertEqual(1, len(self.transport.calls))

    def test_status_and_wrong_media_are_redacted_without_retry(self):
        for failure in (Response(b'private', 302), Response(b'private', 401),
                        Response(b'private', 503), Response(b'private', media='application/json'),
                        TimeoutError('private')):
            with self.subTest(failure=type(failure)):
                with self.assertRaises(ProviderUnavailable) as caught:
                    list(self.provider(failure).stream('active', MESSAGES))
                self.assertNotIn('private', str(caught.exception))
                self.assertEqual(1, len(self.transport.calls))
                self.assertEqual(1, self.transport.closed)
        with self.assertRaises(ProviderRateLimited):
            list(self.provider(Response(b'private', 429)).stream('active', MESSAGES))

    def test_bad_catalog_or_configuration_fails_closed(self):
        for data in (b'{}', b'{"data":[{"id":""}]}', b'{"data":null}', b' ' * (MAX_CATALOG + 1)):
            with self.assertRaises(ProviderUnavailable):
                self.provider(Response(data, media='application/json')).active_models()
        for key, ids in (('', ['a']), ('x\n', ['a']), ('x', []), ('x', 'abc'), ('x', [' bad'])):
            with self.assertRaises(ValueError):
                Lucif(key, ids)
        for host in ('', 'evil.example', 'lucif.ai:443', 'lucif.ai.evil.example'):
            with self.subTest(host=host), self.assertRaises(ValueError):
                Lucif('fixture-key', ['active'], host=host)
