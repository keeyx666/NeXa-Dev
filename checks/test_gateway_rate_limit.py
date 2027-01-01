import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator

from gateway.dev_access import DevGateway
from gateway.jobs import Jobs
from gateway.ratelimit import RateLimiter


class FakeClock:
    def __init__(self, start=1000.0):
        self.now = start

    def __call__(self):
        return self.now


class RateLimiterTests(unittest.TestCase):
    def test_window_rolls_over_and_retry_after_is_bounded(self):
        clock = FakeClock()
        limiter = RateLimiter(2, window=60.0, clock=clock)
        self.assertEqual((True, 0.0), limiter.check('owner'))
        self.assertEqual((True, 0.0), limiter.check('owner'))
        allowed, retry = limiter.check('owner')
        self.assertFalse(allowed)
        self.assertGreater(retry, 0.0)
        self.assertLessEqual(retry, 60.0)
        clock.now += 60.0
        self.assertEqual((True, 0.0), limiter.check('owner'))

    def test_subjects_are_independent_and_memory_is_bounded(self):
        clock = FakeClock()
        limiter = RateLimiter(1, window=60.0, clock=clock, max_subjects=2)
        self.assertTrue(limiter.check('a')[0])
        self.assertTrue(limiter.check('b')[0])
        self.assertTrue(limiter.check('c')[0])
        self.assertLessEqual(len(limiter._buckets), 2)
        # The oldest bucket ('a') was evicted to keep memory bounded.
        self.assertNotIn('a', limiter._buckets)
        self.assertFalse(limiter.check('c')[0])

    def test_invalid_configuration_is_rejected(self):
        for kwargs in ({'limit': 0}, {'limit': 10, 'window': 0}, {'limit': 10, 'max_subjects': 0}):
            with self.assertRaises(ValueError):
                RateLimiter(**kwargs)


class GatewayRateLimitTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.clock = FakeClock()
        self.limiter = RateLimiter(2, window=60.0, clock=self.clock)
        self.app = DevGateway(
            Jobs(Path(folder.name) / 'db'), owner_subject='verified-owner',
            authenticate={'fixture-a': 'verified-owner'}.get,
            active_models=lambda: {'a'}, public_allows=lambda *_: False,
            stream=lambda *_: iter(['Halo']), rate_limiter=self.limiter)

    def request(self, path='/v1/models', payload=None):
        env = {}
        setup_testing_defaults(env)
        body = json.dumps(payload).encode() if payload is not None else b''
        env.update(PATH_INFO=path, REQUEST_METHOD='POST' if payload is not None else 'GET',
                   CONTENT_TYPE='application/json; charset=utf-8', CONTENT_LENGTH=str(len(body)))
        env['wsgi.input'] = io.BytesIO(body)
        env['HTTP_AUTHORIZATION'] = 'Bearer fixture-a'
        env['QUERY_STRING'] = ''
        result = []

        def start(status, headers, exc_info=None):
            result.append((int(status.split()[0]), dict(headers)))
            return lambda _: None

        response = validator(self.app)(env, start)
        try:
            content = b''.join(response)
        finally:
            response.close()
        return result[0][0], result[0][1], content

    def test_owner_requests_are_limited_with_retry_after(self):
        self.assertEqual(200, self.request()[0])
        self.assertEqual(200, self.request()[0])
        code, headers, body = self.request()
        self.assertEqual(429, code)
        self.assertEqual({'error': 'rate_limited'}, json.loads(body))
        self.assertIn('Retry-After', headers)
        self.assertGreaterEqual(int(headers['Retry-After']), 1)
        self.clock.now += 60.0
        self.assertEqual(200, self.request()[0])

    def test_chat_is_limited_before_provider_call(self):
        payload = {'model': 'a', 'messages': [{'role': 'user', 'content': 'Halo'}], 'stream': True}
        self.assertEqual(200, self.request('/v1/chat/completions', payload)[0])
        self.assertEqual(200, self.request('/v1/chat/completions', payload)[0])
        self.assertEqual(429, self.request('/v1/chat/completions', payload)[0])


if __name__ == '__main__':
    unittest.main()
