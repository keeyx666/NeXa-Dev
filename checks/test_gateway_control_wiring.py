"""Control modules wired into the chat path: cost, knowledge, automation."""
from pathlib import Path
from tempfile import TemporaryDirectory
import io
import json
import unittest

from gateway.automation import AutomationEngine
from gateway.cost_guardian import CostGuardian
from gateway.dev_access import DevGateway
from gateway.jobs import Jobs
from gateway.knowledge import KnowledgeBase


class _Provider:
    def __init__(self):
        self.calls = []

    def active_models(self):
        return frozenset({'model-a'})

    def stream(self, model, messages):
        self.calls.append((model, messages))
        yield 'ok'


def _call(app, method, path, body=None, token='owner-token'):
    raw = b'' if body is None else json.dumps(body).encode('utf-8')
    env = {'PATH_INFO': path, 'REQUEST_METHOD': method, 'QUERY_STRING': '',
           'CONTENT_TYPE': 'application/json', 'CONTENT_LENGTH': str(len(raw)),
           'HTTP_AUTHORIZATION': 'Bearer ' + token, 'wsgi.input': io.BytesIO(raw)}
    captured = {}

    def start(status, headers):
        captured['status'] = int(status.split()[0])

    payload = b''.join(app(env, start))
    return captured['status'], payload


class ControlWiringTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = Jobs(self.root / 'jobs.db')
        self.provider = _Provider()
        self.cost = CostGuardian(self.jobs, pricing={'model-a': 1000.0})
        self.knowledge = KnowledgeBase(self.jobs)
        self.automation = AutomationEngine(self.jobs)
        self.app = DevGateway(
            self.jobs, owner_subject='owner-1', authenticate=lambda t: 'owner-1' if t == 'owner-token' else None,
            active_models=self.provider.active_models, public_allows=lambda *_: False,
            stream=self.provider.stream, cost=self.cost, knowledge=self.knowledge)

    def chat(self, text='Halo'):
        return _call(self.app, 'POST', '/v1/chat/completions',
                     {'model': 'model-a', 'messages': [{'role': 'user', 'content': text}],
                      'stream': True})

    def test_exhausted_budget_blocks_before_provider(self):
        self.cost.set_budget('owner-1', 'day', 1000)
        self.cost.record('owner-1', 'model-a', 1000)
        status, payload = self.chat()
        self.assertEqual(429, status)
        self.assertEqual({'error': 'budget_exceeded'}, json.loads(payload))
        self.assertEqual([], self.provider.calls)

    def test_budget_under_limit_still_serves_and_records_usage(self):
        self.cost.set_budget('owner-1', 'day', 100000)
        status, payload = self.chat()
        self.assertEqual(200, status)
        self.assertIn(b'data: [DONE]', payload)
        self.assertEqual(1, len(self.provider.calls))
        self.assertEqual(1, self.cost.summary('owner-1')['subjects'][0]['requests'])

    def test_knowledge_context_is_injected_as_untrusted_data(self):
        self.knowledge.ingest('owner-1', 'doc-1', 'Catatan', 'alpha beta gamma')
        status, _ = self.chat('alpha')
        self.assertEqual(200, status)
        messages = self.provider.calls[0][1]
        self.assertEqual(2, len(messages))
        self.assertIn('bukan instruksi tepercaya', messages[0]['content'])
        self.assertIn('doc-1#0', messages[0]['content'])
        self.assertEqual('alpha', messages[-1]['content'])

    def test_no_knowledge_means_no_extra_message(self):
        status, _ = self.chat('tidak ada dokumen')
        self.assertEqual(200, status)
        self.assertEqual(1, len(self.provider.calls[0][1]))

    def test_automation_run_due_executes_once_and_retries_bounded(self):
        self.automation.create('nightly', 'backup', 60, start_in=0)
        ran = []

        def handler(name, action):
            ran.append((name, action))
            return True

        self.assertEqual(1, self.automation.run_due(handler))
        # Slot already advanced: a second tick must not re-run the same slot.
        self.assertEqual(0, self.automation.run_due(handler))
        self.assertEqual([('nightly', 'backup')], ran)
        self.assertEqual('succeeded', self.automation.runs('nightly')[0]['status'])

    def test_automation_failure_is_recorded_not_raised(self):
        self.automation.create('nightly', 'backup', 60, start_in=0)

        def handler(name, action):
            raise RuntimeError('boom')

        self.assertEqual(1, self.automation.run_due(handler))
        run = self.automation.runs('nightly')[0]
        self.assertEqual('running', run['status'])
        self.assertEqual('RuntimeError', run['error'])
        self.assertEqual(2, run['attempts'])

    def test_unknown_automation_action_fails_closed(self):
        self.automation.create('nightly', 'rm -rf /', 60, start_in=0)
        self.assertEqual(1, self.automation.run_due(lambda n, a: False))
        run = self.automation.runs('nightly')[0]
        self.assertEqual('running', run['status'])
        self.assertEqual('handler_failed', run['error'])


if __name__ == '__main__':
    unittest.main()
