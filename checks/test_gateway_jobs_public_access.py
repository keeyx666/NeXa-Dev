from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from gateway.runtime import create_runtime
from gateway.public_policy import ROOT


class PublicAccessTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.env = {'NEXA_OWNER_SUBJECT': 'owner', 'NEXA_SESSION_SECRET': 'fixture-secret-' * 4,
                    'NEXA_APPROVED_MODELS': 'alpha,beta', 'XEMARUX_API_KEY': 'fixture',
                    'NEXA_JOBS_DB': str(Path(directory) / 'jobs.db'),
                    'NEXA_OWNER_POLICY': '1', 'NEXA_PUBLIC_API': '1'}
        self.provider = self.enterContext(patch('gateway.runtime.Xemarux')).return_value
        self.provider.active_models.return_value = {'alpha', 'beta'}
        self.provider.generate.return_value = 'fixture result'
        self.runtime = create_runtime(self.env)
        self.token = self.runtime.verifier.issue('guest', ['public:chat'], ttl=600)
        self.policy = {'models': ['alpha'], 'subjects': ['guest', 'other'],
                       'features': {'chat': True, 'attachments': True, 'workspaces': True}}
        self.store = self.runtime.public_policy

    def request(self, path, token=None, payload=None, method=None, runtime=None):
        raw = b'' if payload is None else json.dumps(payload).encode()
        env = {'PATH_INFO': path, 'REQUEST_METHOD': method or ('GET' if payload is None else 'POST'),
               'CONTENT_TYPE': 'application/json', 'CONTENT_LENGTH': str(len(raw)),
               'wsgi.input': BytesIO(raw), 'HTTP_AUTHORIZATION': 'Bearer ' + (token or '')}
        head = []
        body = b''.join((runtime or self.runtime).application(env, lambda s, h: head.extend((s, dict(h)))))
        self.assertEqual('no-store', head[1]['Cache-Control'])
        return int(head[0].split()[0]), json.loads(body)

    def submission(self, model='alpha'):
        return {'id': str(uuid4()), 'model': model, 'messages': [{'role': 'user', 'content': 'synthetic fixture'}]}

    def enable(self):
        self.store.save('owner', 0, policy=self.policy)

    def test_default_disabled_and_zero_revision_denies(self):
        disabled = create_runtime({**self.env, 'NEXA_PUBLIC_API': '0'})
        self.assertEqual(404, self.request('/v1/public/models', self.token, runtime=disabled)[0])
        self.assertEqual(403, self.request('/v1/public/models', self.token)[0])
        self.provider.active_models.assert_not_called()
        for value in ('yes', '2'):
            with self.assertRaises(RuntimeError):
                create_runtime({**self.env, 'NEXA_PUBLIC_API': value})
        with self.assertRaises(RuntimeError):
            create_runtime({**self.env, 'NEXA_OWNER_POLICY': '0'})

    def test_scope_owner_route_isolation_and_unsupported_capabilities(self):
        self.enable()
        issue = self.runtime.verifier.issue
        for bad in ('', 'invalid', issue('guest', ['owner'], ttl=600), issue('stranger', ['public:chat'], ttl=600)):
            self.assertIn(self.request('/v1/public/models', bad)[0], (401, 403))
        self.assertEqual(401, self.request('/v1/models', self.token)[0])
        self.assertEqual(401, self.request(ROOT, self.token)[0])
        code, catalog = self.request('/v1/public/models', self.token)
        self.assertEqual(200, code)
        self.assertEqual([{'id': 'alpha'}], catalog['data'])
        self.assertEqual({'chat': True, 'attachments': False, 'workspaces': False}, catalog['capabilities'])
        for route in ('/v1/public/owner/public-policy', '/v1/public/chat/completions', '/v1/public/attachments'):
            self.assertEqual(404, self.request(route, self.token)[0])

    def test_jobs_account_isolation_and_admission_enforcement(self):
        self.enable()
        job = self.submission()
        collection = '/v1/public/chat/jobs'
        # Every active model is free; unknown models stay refused.
        beta = self.request(collection, self.token, self.submission('beta'))
        self.assertEqual(202, beta[0])
        self.assertEqual(403, self.request(collection, self.token, self.submission('unknown'))[0])
        self.assertEqual(200, self.request(collection + '/' + beta[1]['id'] + '/cancel', self.token, method='POST')[0])
        self.assertEqual((202, 'queued'), (lambda pair: (pair[0], pair[1]['status']))(self.request(collection, self.token, job)))
        other = self.runtime.verifier.issue('other', ['public:chat'], ttl=600)
        self.assertEqual(404, self.request(collection + '/' + job['id'], other)[0])
        self.assertTrue(self.runtime.run_one())
        code, result = self.request(collection + '/' + job['id'], self.token)
        self.assertEqual((200, 'succeeded', 'fixture result'), (code, result['status'], result['result']))
        self.assertEqual(202, self.request(collection, self.token, job)[0])
        self.assertFalse(self.runtime.run_one())
        self.provider.generate.assert_called_once()
        # Removal takes effect before a cached result or replay can be read.
        self.store.save('owner', 1, policy={**self.policy, 'subjects': []})
        self.assertEqual(403, self.request(collection + '/' + job['id'], self.token)[0])
        self.assertEqual(403, self.request(collection, self.token, job)[0])

    def test_policy_is_rechecked_by_reopened_worker_before_inference(self):
        self.enable()
        job = self.submission()
        self.assertEqual(202, self.request('/v1/public/chat/jobs', self.token, job)[0])
        self.store.save('owner', 1, policy={**self.policy, 'features': {**self.policy['features'], 'chat': False}})
        worker = create_runtime(self.env)
        self.assertTrue(worker.run_one())
        self.assertEqual('model_not_allowed', worker.jobs.get('guest', job['id'])['error'])
        self.provider.generate.assert_not_called()

    def test_policy_failure_is_closed_and_cannot_create_work(self):
        self.enable()
        with patch.object(self.store, 'current', side_effect=RuntimeError('private fixture detail')):
            code, body = self.request('/v1/public/chat/jobs', self.token, self.submission())
        self.assertEqual((503, {'error': 'public_policy_unavailable'}), (code, body))
        self.assertFalse(self.runtime.run_one())
        self.provider.generate.assert_not_called()

    def test_empty_model_list_grants_every_active_model_free(self):
        self.enable()
        # Empty models list plus any verified subject: every active model is free.
        self.store.save('owner', 1, policy={**self.policy, 'models': [], 'subjects': ['guest', 'other']})
        code, catalog = self.request('/v1/public/models', self.token)
        self.assertEqual(200, code)
        self.assertEqual(['alpha', 'beta'], [item['id'] for item in catalog['data']])
        job = self.submission('beta')
        self.assertEqual(202, self.request('/v1/public/chat/jobs', self.token, job)[0])
        self.assertTrue(self.runtime.run_one())
        code, result = self.request('/v1/public/chat/jobs/' + job['id'], self.token)
        self.assertEqual((200, 'succeeded', 'fixture result'), (code, result['status'], result['result']))
        # Unknown models are still refused: the policy grants approved models only.
        self.assertEqual(403, self.request('/v1/public/chat/jobs', self.token, self.submission('unknown'))[0])
