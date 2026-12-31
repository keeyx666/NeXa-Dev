import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator

from gateway.dev_access import DevGateway, ProviderRateLimited
from gateway.jobs import Jobs


class DevAccessTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.active = {'a', 'b'}
        self.calls = []
        self.public_checks = []
        self.sessions = {'fixture-a': 'verified-owner', 'fixture-b': 'public-user'}
        self.app = DevGateway(Jobs(Path(folder.name) / 'db'), owner_subject='verified-owner',
                              authenticate=self.sessions.get, active_models=lambda: self.active,
                              public_allows=self.public, stream=self.stream)
        self.payload = {'model': 'a', 'messages': [{'role': 'user', 'content': 'Halo'}], 'stream': True}

    def public(self, subject, model):
        self.public_checks.append((subject, model))
        return model == 'a'

    def stream(self, model, messages):
        self.calls.append((model, messages))
        yield 'Halo '
        yield 'NeXa'

    def request(self, data=None, token='fixture-a', path='/v1/chat/completions'):
        env = {}
        setup_testing_defaults(env)
        body = json.dumps(data).encode() if data is not None else b''
        env.update(PATH_INFO=path, REQUEST_METHOD='POST' if data is not None else 'GET',
                   CONTENT_TYPE='application/json; charset=utf-8', CONTENT_LENGTH=str(len(body)))
        env['wsgi.input'] = io.BytesIO(body)
        env['HTTP_AUTHORIZATION'] = 'Bearer ' + token
        env['QUERY_STRING'] = ''
        result = []

        def start(status, headers, exc_info=None):
            self.assertEqual('no-store', dict(headers)['Cache-Control'])
            result.append(int(status.split()[0]))
            return lambda _: None

        response = validator(self.app)(env, start)
        try:
            content = b''.join(response)
        finally:
            response.close()
        self.assertEqual(1, len(result))
        return result[0], content

    def job(self, model, token='fixture-a'):
        data = {'id': str(uuid4()), 'model': model, 'messages': self.payload['messages']}
        status, content = self.request(data, token, '/v1/chat/jobs')
        return status, json.loads(content)

    def test_all_active_models_without_neXa_quota(self):
        self.active.add('new/model')
        code, body = self.request(path='/v1/models')
        self.assertEqual(200, code)
        self.assertEqual(sorted(self.active), [m['id'] for m in json.loads(body)['data']])
        self.assertIsNone(json.loads(body)['nexa_usage_quota'])
        for model in sorted(self.active):
            for _ in range(100):
                code, body = self.request({**self.payload, 'model': model})
                self.assertEqual(200, code)
                self.assertTrue(body.endswith(b'data: [DONE]\n\n'))
                self.assertEqual(['Halo ', 'NeXa'], [json.loads(line[6:])['choices'][0]['delta']['content']
                                                    for line in body.splitlines() if line.startswith(b'data: {')])
            self.assertEqual(202, self.job(model)[0])
        self.assertEqual(300, len(self.calls))
        executed = []
        while self.app.run_one(lambda m, _: executed.append(m) or 'ok'):
            pass
        self.assertCountEqual(self.active, executed)
        self.assertFalse(self.public_checks)

    def test_isolation_and_revocation(self):
        self.assertEqual(401, self.request(self.payload, 'unknown')[0])
        self.assertEqual(403, self.request(self.payload, 'fixture-b')[0])
        self.assertEqual(403, self.request(token='fixture-b', path='/v1/models')[0])
        self.assertEqual(400, self.request({**self.payload, 'owner': True})[0])
        self.assertEqual(403, self.request({**self.payload, 'model': 'disabled'})[0])
        self.assertEqual(403, self.job('b', 'fixture-b')[0])
        self.assertEqual(202, self.job('a', 'fixture-b')[0])
        self.assertEqual([('public-user', 'b'), ('public-user', 'a')], self.public_checks)
        self.assertEqual(403, self.job('disabled')[0])
        self.assertFalse(self.calls)
        self.assertTrue(self.app.run_one(lambda *_: 'public result'))
        status, job = self.job('b')
        self.assertEqual(202, status)
        self.active.remove('b')
        self.assertTrue(self.app.run_one(lambda *_: self.fail('disabled job executed')))
        self.assertEqual('model_not_allowed', self.app.jobs.get('verified-owner', job['id'])['error'])
        self.sessions.clear()
        self.assertEqual(401, self.request(self.payload)[0])

    def test_provider_limits_and_partial_stream(self):
        def limited(*_):
            raise ProviderRateLimited('private details')
        self.app.stream = limited
        code, body = self.request(self.payload)
        self.assertEqual(429, code)
        self.assertEqual({'error': 'provider_rate_limited'}, json.loads(body))

        def broken(*_):
            yield 'partial'
            raise RuntimeError('private details')
        self.app.stream = broken
        code, body = self.request(self.payload)
        self.assertEqual(200, code)
        self.assertIn(b'partial', body)
        self.assertNotIn(b'[DONE]', body)
        self.assertNotIn(b'private details', body)

    def test_invalid_configuration_and_missing_catalog_fail_closed(self):
        self.active = None
        self.assertEqual(503, self.request(self.payload)[0])
        self.assertFalse(self.calls)
        with self.assertRaises(ValueError):
            DevGateway(self.app.jobs, owner_subject='', authenticate=self.sessions.get,
                       active_models=lambda: [], public_allows=self.public, stream=self.stream)


if __name__ == '__main__':
    unittest.main()
