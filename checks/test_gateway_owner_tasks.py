"""Batch 16: owner-only HTTP surface for the autonomous task ledger."""
from pathlib import Path
from tempfile import TemporaryDirectory
import io
import json
import unittest
from uuid import uuid4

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


class OwnerTaskRouteTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = Jobs(self.root / 'jobs.db')
        self.verifier = SessionVerifier(b'x' * 32)
        self.owner = self.verifier.issue('owner-1', ['owner'], ttl=600)
        self.runtime = GatewayRuntime(owner_subject='owner-1', verifier=self.verifier,
                                      provider=_Provider(), jobs=self.jobs,
                                      control_modules=True)
        self.task_id = str(uuid4())
        self.plan = [{'id': 'task-0', 'agent': 'developer', 'goal': 'audit repository',
                      'depends_on': []}]

    def create(self, goal='audit repository', plan=None, task_id=None):
        return _call(self.runtime.application, 'POST', '/v1/owner/tasks',
                     {'task_id': task_id or self.task_id, 'goal': goal,
                      'plan': plan or self.plan, 'budget': 50000}, token=self.owner)

    def test_routes_require_owner_session(self):
        for method, path in (('GET', '/v1/owner/tasks'), ('POST', '/v1/owner/tasks'),
                             ('GET', '/v1/owner/tasks/' + self.task_id),
                             ('POST', '/v1/owner/tasks/' + self.task_id + '/cancel')):
            status, payload = _call(self.runtime.application, method, path)
            self.assertEqual(401, status)
            self.assertEqual('owner_session_required', payload['error'])

    def test_public_scoped_session_cannot_reach_task_routes(self):
        public = self.verifier.issue('user-1', ['public:chat'], ttl=600)
        status, _ = _call(self.runtime.application, 'GET', '/v1/owner/tasks', token=public)
        self.assertEqual(401, status)

    def test_create_list_get_and_audit(self):
        status, created = self.create()
        self.assertEqual(200, status)
        self.assertEqual('queued', created['status'])
        status, listing = _call(self.runtime.application, 'GET', '/v1/owner/tasks',
                                token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual(1, len(listing['tasks']))
        self.assertEqual(self.task_id, listing['tasks'][0]['task_id'])
        status, task = _call(self.runtime.application, 'GET',
                             '/v1/owner/tasks/' + self.task_id, token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual('audit repository', task['goal'])
        status, audit = _call(self.runtime.application, 'GET',
                              '/v1/owner/tasks/' + self.task_id + '/audit', token=self.owner)
        self.assertEqual(200, status)
        self.assertTrue(audit['events'])

    def test_create_is_idempotent_and_conflicts_on_reuse(self):
        self.assertEqual(200, self.create()[0])
        self.assertEqual(200, self.create()[0])
        status, payload = self.create(goal='different goal')
        self.assertEqual(409, status)
        self.assertEqual('task_id_conflict', payload['error'])

    def test_invalid_payload_and_unknown_task_are_refused(self):
        status, _ = _call(self.runtime.application, 'POST', '/v1/owner/tasks',
                          {'task_id': self.task_id}, token=self.owner)
        self.assertEqual(400, status)
        status, _ = _call(self.runtime.application, 'GET',
                          '/v1/owner/tasks/' + str(uuid4()), token=self.owner)
        self.assertEqual(404, status)

    def test_sensitive_task_waits_for_owner_approval_then_runs(self):
        status, _ = self.create(goal='deploy to production')
        self.assertEqual(200, status)
        self.assertTrue(self.runtime.run_orchestrator())
        status, task = _call(self.runtime.application, 'GET',
                             '/v1/owner/tasks/' + self.task_id, token=self.owner)
        self.assertEqual('waiting_approval', task['status'])
        self.assertEqual('production', task['approval_action'])
        status, approved = _call(self.runtime.application, 'POST',
                                 '/v1/owner/tasks/' + self.task_id + '/approve',
                                 {'action': 'production'}, token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual('queued', approved['status'])
        self.assertTrue(self.runtime.run_orchestrator())
        status, task = _call(self.runtime.application, 'GET',
                             '/v1/owner/tasks/' + self.task_id, token=self.owner)
        self.assertEqual('succeeded', task['status'])

    def test_approval_with_wrong_action_is_refused(self):
        self.create(goal='deploy to production')
        self.runtime.run_orchestrator()
        status, _ = _call(self.runtime.application, 'POST',
                          '/v1/owner/tasks/' + self.task_id + '/approve',
                          {'action': 'merge'}, token=self.owner)
        self.assertEqual(400, status)

    def test_pause_and_cancel_are_owner_actions(self):
        self.create()
        status, paused = _call(self.runtime.application, 'POST',
                               '/v1/owner/tasks/' + self.task_id + '/pause',
                               {}, token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual('paused', paused['status'])
        status, cancelled = _call(self.runtime.application, 'POST',
                                  '/v1/owner/tasks/' + self.task_id + '/cancel',
                                  {}, token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual('cancelled', cancelled['status'])
        self.assertFalse(self.runtime.run_orchestrator())

    def test_resume_requeues_paused_task_only(self):
        self.create()
        self.runtime.run_orchestrator()
        status, _ = _call(self.runtime.application, 'POST',
                          '/v1/owner/tasks/' + self.task_id + '/resume', {}, token=self.owner)
        self.assertEqual(409, status)
        self.create(task_id=str(uuid4()))
        paused_id = str(uuid4())
        self.create(task_id=paused_id)
        _call(self.runtime.application, 'POST', '/v1/owner/tasks/' + paused_id + '/pause',
              {}, token=self.owner)
        status, resumed = _call(self.runtime.application, 'POST',
                                '/v1/owner/tasks/' + paused_id + '/resume', {}, token=self.owner)
        self.assertEqual(200, status)
        self.assertEqual('queued', resumed['status'])

    def test_task_routes_are_mounted_without_control_modules(self):
        runtime = GatewayRuntime(owner_subject='owner-1', verifier=self.verifier,
                                 provider=_Provider(), jobs=self.jobs)
        status, _ = _call(runtime.application, 'GET', '/v1/owner/tasks', token=self.owner)
        self.assertEqual(200, status)


if __name__ == '__main__':
    unittest.main()
