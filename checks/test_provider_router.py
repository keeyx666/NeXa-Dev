"""Provider adapter and routing regressions."""
import json
import socket
import tempfile
import unittest
from http.client import HTTPResponse
from io import BytesIO
from unittest.mock import patch

from gateway.jobs import ProviderUnavailable
from gateway.provider_router import CircuitBreaker, SmartRouter, LocalProvider


class FakeConnection:
    def __init__(self, response):
        self.response = response
        self.requested = None
    def request(self, method, path, body=None, headers=None): self.requested = method, path, body, headers
    def getresponse(self): return self.response
    def close(self): pass


def response(status, content_type, lines):
    raw = ('HTTP/1.1 %d OK\r\nContent-Type: %s\r\n\r\n' % (status, content_type)).encode() + b''.join(lines)
    result = HTTPResponse(BytesIO(raw)); result.begin(); return result


class ProviderRouterTests(unittest.TestCase):
    def test_local_provider_validates_ndjson_and_emits_deltas(self):
        stream = [b'{"message":{"role":"assistant","content":"hello "},"done":false}\n', b'{"message":{"role":"assistant","content":"world"},"done":true}\n']
        fake = FakeConnection(response(200, 'application/x-ndjson', stream))
        provider = LocalProvider('http://127.0.0.1:11434', ['local-model'], connect=lambda *args, **kwargs: fake)
        self.assertEqual(['hello ', 'world'], list(provider.stream('local-model', [{'role': 'user', 'content': 'hi'}])))
        self.assertEqual('/api/chat', fake.requested[1])
        body = json.loads(fake.requested[2])
        self.assertTrue(body['stream'])

    def test_local_provider_rejects_non_success_and_invalid_event(self):
        bad_status = FakeConnection(response(503, 'application/json', [b'{}']))
        provider = LocalProvider('http://127.0.0.1', ['m'], connect=lambda *args, **kwargs: bad_status)
        with self.assertRaises(ProviderUnavailable): list(provider.stream('m', [{'role': 'user', 'content': 'x'}]))
        bad_event = FakeConnection(response(200, 'application/x-ndjson', [b'{"message":{"role":"assistant","content":"x"},"done":true,"extra":1}\n']))
        provider = LocalProvider('http://127.0.0.1', ['m'], connect=lambda *args, **kwargs: bad_event)
        with self.assertRaises(ProviderUnavailable): list(provider.stream('m', [{'role': 'user', 'content': 'x'}]))

    def test_router_does_not_emit_partial_primary_before_fallback(self):
        class Adapter:
            def __init__(self, values, failure=False): self.values, self.failure, self.calls = values, failure, 0
            def active_models(self): return frozenset(['m'])
            def stream(self, model, messages):
                self.calls += 1
                if self.failure: yield 'partial'; raise ProviderUnavailable
                yield from self.values
        primary, secondary = Adapter([], True), Adapter(['fallback'], False)
        router = SmartRouter(primary, secondary, secondary_models=['m'], retries=0)
        self.assertEqual(['fallback'], list(router.stream('m', [{'role': 'user', 'content': 'x'}])))
        self.assertEqual(1, primary.calls)
        self.assertEqual(1, secondary.calls)

    def test_breaker_opens_and_recovers(self):
        now = [0.0]
        breaker = CircuitBreaker(failures=2, cooldown=10, clock=lambda: now[0])
        breaker.failure(); self.assertTrue(breaker.available())
        breaker.failure(); self.assertFalse(breaker.available())
        now[0] = 10; self.assertTrue(breaker.available())
