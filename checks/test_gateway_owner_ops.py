"""Batch 10/11/12/14/15: owner control routes wired into the gateway runtime."""
from pathlib import Path
from tempfile import TemporaryDirectory
import io
import json
import unittest

from gateway.jobs import Jobs
from gateway.runtime import GatewayRuntime
from gateway.session import SessionVerifier


class _Provider:
    def active_models(self):
        return frozenset({'model-a'})

    def stream(self, model, messages):
        yield 'ok'

    def generate(self, model, messages):
        return 'ok'


def _call(app, method, path, body=None, token=None, query=''):
    raw = b'' if body is None else json.dumps(body).encode('utf-8')
    env = {'PATH_INFO': path, 'REQUEST_METHOD': method, 'QUERY_STRING': query,
           'CONTENT_TYPE': 'application/json', 'CONTENT_LENGTH': str(len(raw)),
           'wsgi.input': io.BytesIO(raw)}
    if token:
        env['HTTP_AUTHORIZATION'] = 'Bearer ' + token
    captured = {}

    def start(status, headers):
        captured['status'] = int(status.split()[0])

    payload = b''.join(app(env, start))
    return captured['status'], json.loads(payload.decode('utf-8'))


class OwnerOpsRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = Jobs(self.root / 'jobs.db')
        self.verifier = SessionVerifier(b'x' * 32)
        self.owner = self.verifier.issue('owner-1', ['owner'], ttl=600)
        self.runtime = GatewayRuntime(owner_subject='owner-1', verifier=self.verifier,
                                      provider=_Provider(), jobs=self.jobs,
                                      control_modules=True)

    def test_control_modules_are_created(self):
        self.assertIsNotNone(self.runtime.permissions)
        self.assertIsNotNone(self.runtime.knowledge)
        self.assertIsNotNone(self.runtime.automation)
        self.assertIsNotNone(self.runtime.cost)
        self.assertIsNotNone(self.runtime.feature_flags)

    def test_owner_routes_require_owner_session(self):
        status, payload = _call(self.runtime.application, 'GET', '/v1/owner/permissions')
        self.assertEqual(401, status)
        self.assertEqual('owner_session_required', payload['error'])

    def test_public_scoped_session_cannot_reach_owner_routes(self):
        public = self.verifier.issue('user-1', ['public:chat'], ttl=600)
        status, _ = _call(self.runtime.application, 'GET', '/v1/owner/permissions',
                          token=public)
        self.assertEqual(401, status)

    def test_permission_grant_and_list_roundtrip(self):
        status, payload = _call(self.runtime.application, 'POST', '/v1/owner/permissions',
                                {'actor': 'developer', 'action': 'read',
                                 'scope': 'repo:nexa-dev', 'ttl_seconds': 600},
                                token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual('developer', payload['actor'])
        status, payload = _call(self.runtime.application, 'GET', '/v1/owner/permissions',
                                token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual(1, len(payload['grants']))

    def test_knowledge_ingest_and_list(self):
        status, payload = _call(self.runtime.application, 'POST', '/v1/owner/knowledge',
                                {'workspace': 'ws-1', 'doc_id': 'doc-1',
                                 'title': 'Catatan', 'text': 'alpha beta'},
                                token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual(1, payload['chunks'])
        status, payload = _call(self.runtime.application, 'GET', '/v1/owner/knowledge',
                                token=self.owner, query='workspace=ws-1')
        self.assertEqual(200, status)
        self.assertEqual(1, len(payload['documents']))

    def test_knowledge_search_returns_citations(self):
        _call(self.runtime.application, 'POST', '/v1/owner/knowledge',
              {'workspace': 'ws-1', 'doc_id': 'doc-1', 'title': 'Catatan',
               'text': 'alpha beta gamma'}, token=self.owner)
        status, payload = _call(self.runtime.application, 'GET',
                                '/v1/owner/knowledge/search', token=self.owner,
                                query='workspace=ws-1&q=alpha')
        self.assertEqual(200, status)
        self.assertEqual(1, len(payload['hits']))
        self.assertEqual('doc-1#0', payload['hits'][0]['citation'])

    def test_knowledge_search_requires_workspace_and_query(self):
        status, _ = _call(self.runtime.application, 'GET',
                          '/v1/owner/knowledge/search', token=self.owner, query='q=alpha')
        self.assertEqual(400, status)
        status, _ = _call(self.runtime.application, 'GET',
                          '/v1/owner/knowledge/search', token=self.owner, query='workspace=ws-1')
        self.assertEqual(400, status)

    def test_knowledge_requires_workspace_query(self):
        status, payload = _call(self.runtime.application, 'GET', '/v1/owner/knowledge',
                                token=self.owner)
        self.assertEqual(400, status)
        self.assertEqual('invalid_request', payload['error'])

    def test_automation_create_and_list(self):
        status, payload = _call(self.runtime.application, 'POST', '/v1/owner/automation',
                                {'name': 'nightly', 'action': 'backup',
                                 'interval_seconds': 3600}, token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual('active', payload['status'])
        status, payload = _call(self.runtime.application, 'GET', '/v1/owner/automation',
                                token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual(1, len(payload['schedules']))

    def test_automation_lifecycle_routes(self):
        status, created = _call(self.runtime.application, 'POST', '/v1/owner/automation',
                                {'name': 'nightly', 'action': 'backup',
                                 'interval_seconds': 3600}, token=self.owner)
        self.assertEqual(200, status)
        status, paused = _call(self.runtime.application, 'POST', '/v1/owner/automation/pause',
                               {'name': 'nightly'}, token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual('paused', paused['status'])
        status, resumed = _call(self.runtime.application, 'POST', '/v1/owner/automation/resume',
                                {'name': 'nightly'}, token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual('active', resumed['status'])
        status, cancelled = _call(self.runtime.application, 'POST', '/v1/owner/automation/cancel',
                                  {'name': 'nightly'}, token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual('cancelled', cancelled['status'])
        status, runs = _call(self.runtime.application, 'GET', '/v1/owner/automation/runs',
                             token=self.owner, query='name=nightly')
        self.assertEqual(200, status)
        self.assertEqual([], runs['runs'])
        status, deleted = _call(self.runtime.application, 'DELETE', '/v1/owner/automation',
                                {'name': 'nightly'}, token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual(1, deleted['removed'])

    def test_automation_lifecycle_requires_owner_session(self):
        status, _ = _call(self.runtime.application, 'POST', '/v1/owner/automation/pause',
                          {'name': 'nightly'})
        self.assertEqual(401, status)

    def test_knowledge_reindex_route(self):
        _call(self.runtime.application, 'POST', '/v1/owner/knowledge',
              {'workspace': 'ws-1', 'doc_id': 'doc-1', 'title': 'Catatan',
               'text': 'alpha beta'}, token=self.owner)
        status, payload = _call(self.runtime.application, 'POST', '/v1/owner/knowledge/reindex',
                                {'doc_id': 'doc-1'}, token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual(1, payload['chunks'])
        status, _ = _call(self.runtime.application, 'POST', '/v1/owner/knowledge/reindex',
                          {'doc_id': 'missing'}, token=self.owner)
        self.assertEqual(400, status)

    def test_cost_budget_roundtrip(self):
        status, payload = _call(self.runtime.application, 'PUT', '/v1/owner/cost',
                                {'subject': 'owner-1', 'period': 'day',
                                 'limit_micros': 5000}, token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual(5000, payload['limit_micros'])
        status, payload = _call(self.runtime.application, 'GET', '/v1/owner/cost',
                                token=self.owner)
        self.assertEqual(200, status)
        self.assertIn('subjects', payload)

    def test_feature_flag_route_is_mounted(self):
        status, payload = _call(self.runtime.application, 'GET', '/v1/owner/feature-flags',
                                token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual(0, payload['revision'])

    def test_unknown_owner_route_falls_through(self):
        status, _ = _call(self.runtime.application, 'GET', '/v1/owner/unknown',
                          token=self.owner)
        self.assertEqual(404, status)

    def test_control_modules_default_off(self):
        runtime = GatewayRuntime(owner_subject='owner-1', verifier=self.verifier,
                                 provider=_Provider(), jobs=self.jobs)
        self.assertIsNone(runtime.permissions)
        status, _ = _call(runtime.application, 'GET', '/v1/owner/permissions',
                          token=self.owner)
        self.assertEqual(404, status)


if __name__ == '__main__':
    unittest.main()
