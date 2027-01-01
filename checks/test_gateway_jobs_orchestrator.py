"""Batch 16 orchestrator lifecycle, safety invariants and worker integration."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
import unittest
from uuid import uuid4

from gateway.jobs import Jobs, ProviderUnavailable
from gateway.orchestrator import Conflict, Orchestrator
from gateway.runtime import GatewayRuntime
from gateway.worker import run_worker


class OrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = Jobs(self.root / 'jobs.db')
        self.clock = [1000.0]
        self.orchestrator = Orchestrator(self.jobs, clock=lambda: self.clock[0])
        self.task_id = str(uuid4())

    def plan(self, goals, *, agent='developer'):
        """Stable deterministic ids so the same logical request replays identically."""
        tasks, previous = [], None
        for index, goal in enumerate(goals):
            tasks.append({'id': 'task-%d' % index, 'agent': agent, 'goal': goal,
                          'depends_on': [] if previous is None else [previous]})
            previous = tasks[-1]['id']
        return tasks

    def create(self, goals, *, budget=100000, allows=None, owner='owner-1', task_id=None):
        return self.orchestrator.create(
            owner, task_id or self.task_id, goals[0], self.plan(goals), budget,
            allows=allows or (lambda *_: True))

    def generate(self, output='step result'):
        return Mock(return_value=output)

    def test_create_is_idempotent_and_conflicts_on_reuse(self):
        first = self.create(['audit repository', 'write report'])
        again = self.create(['audit repository', 'write report'])
        self.assertEqual(first['task_id'], again['task_id'])
        with self.assertRaises(Conflict):
            self.create(['audit repository', 'different report'])

    def test_invalid_owner_scope_or_plan_never_creates_rows(self):
        with self.assertRaises(ValueError):
            self.orchestrator.create(' owner', self.task_id, 'goal', self.plan('a'), 1000,
                                     allows=lambda *_: True)
        with self.assertRaises(PermissionError):
            self.create(['a'], allows=lambda subject, task: subject != 'owner-1')
        with self.jobs.connect() as db:
            self.assertEqual(0, db.execute('SELECT COUNT(*) FROM nexa_tasks').fetchone()[0])

    def test_sensitive_step_requires_explicit_owner_approval(self):
        self.create(['deploy to production'])
        self.assertTrue(self.orchestrator.run_next(generate=self.generate(), allows=lambda *_: True))
        row = self.orchestrator.get(self.task_id)
        self.assertEqual('waiting_approval', row['status'])
        self.assertEqual('production', row['approval_action'])
        approved = self.orchestrator.approve('owner-1', self.task_id, 'production')
        self.assertEqual('queued', approved['status'])  # worker resumes via the idempotent queue path
        self.assertTrue(self.orchestrator.run_next(generate=self.generate(), allows=lambda *_: True))
        self.assertEqual('succeeded', self.orchestrator.get(self.task_id)['status'])

    def test_approval_is_consumed_by_one_step_and_bound_to_action(self):
        self.orchestrator.create(
            'owner-1', self.task_id, 'release housekeeping',
            [{'id': 'task-0', 'agent': 'devops', 'goal': 'deploy to production', 'depends_on': []},
             {'id': 'task-1', 'agent': 'devops', 'goal': 'delete old release', 'depends_on': ['task-0']}],
            100000, allows=lambda *_: True)
        self.orchestrator.run_next(generate=self.generate(), allows=lambda *_: True)
        row = self.orchestrator.get(self.task_id)
        self.assertEqual('waiting_approval', row['status'])
        self.assertEqual('production', row['approval_action'])
        self.orchestrator.approve('owner-1', self.task_id, 'production')
        self.orchestrator.run_next(generate=self.generate(), allows=lambda *_: True)
        row = self.orchestrator.get(self.task_id)
        # The second sensitive step needs its own approval, not the first one.
        self.assertEqual('waiting_approval', row['status'])
        self.assertEqual('delete', row['approval_action'])
        self.assertEqual(1, len(row['step_results']))

    def test_lifecycle_completes_steps_without_duplicates(self):
        self.create(['inspect code', 'write tests', 'summarize'])
        generator = self.generate()
        self.assertTrue(self.orchestrator.run_next(generate=generator, allows=lambda *_: True))
        row = self.orchestrator.get(self.task_id)
        self.assertEqual('succeeded', row['status'])
        self.assertEqual(3, len(row['step_results']))
        self.assertEqual(3, generator.call_count)
        audit = self.orchestrator.audit(self.task_id)
        self.assertEqual(5, len(audit['events']))  # create + 3 step_done + status:succeeded
        self.assertFalse(self.orchestrator.run_next(generate=Mock(), allows=lambda *_: True))

    def test_provider_outage_pauses_and_resume_continues_without_repeating(self):
        self.create(['first step', 'second step'])
        calls = []

        def flaky(_model, messages):
            calls.append(messages)
            if len(calls) == 1:
                raise ProviderUnavailable
            return 'ok'

        self.assertTrue(self.orchestrator.run_next(generate=flaky, allows=lambda *_: True))
        self.assertEqual('paused', self.orchestrator.get(self.task_id)['status'])
        self.assertTrue(self.orchestrator.resume(self.task_id, generate=flaky, allows=lambda *_: True))
        row = self.orchestrator.get(self.task_id)
        self.assertEqual('succeeded', row['status'])
        self.assertEqual(3, len(calls))  # outage + first step + second step; no step replayed

    def test_oversized_output_fails_the_task(self):
        self.create(['one step'])
        self.assertTrue(self.orchestrator.run_next(generate=self.generate('x' * 70000),
                                                   allows=lambda *_: True))
        self.assertEqual('failed', self.orchestrator.get(self.task_id)['status'])

    def test_cancel_pause_and_terminal_guards(self):
        self.create(['never runs'])
        self.assertEqual('cancelled', self.orchestrator.cancel('owner-1', self.task_id)['status'])
        self.assertFalse(self.orchestrator.run_next(generate=self.generate(), allows=lambda *_: True))
        self.assertEqual('cancelled', self.orchestrator.pause('owner-1', self.task_id)['status'])

    def test_audit_cursor_pagination(self):
        self.create(['a', 'b'])
        self.orchestrator.run_next(generate=self.generate(), allows=lambda *_: True)
        first = self.orchestrator.audit(self.task_id, limit=2)
        self.assertEqual(2, len(first['events']))
        self.assertIsNotNone(first['next_before'])
        second = self.orchestrator.audit(self.task_id, before=first['next_before'], limit=2)
        self.assertTrue(second['events'])


class OrchestratorRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = Jobs(self.root / 'jobs.db')
        provider = Mock()
        provider.generate.return_value = 'orchestrated result'
        provider.catalog.return_value = frozenset({'fixture'})
        self.runtime = GatewayRuntime(owner_subject='owner-1', verifier=Mock(), provider=provider,
                                      jobs=self.jobs)
        self.provider = provider
        self.task_id = str(uuid4())

    def test_runtime_exposes_orchestrator_and_advances_tasks(self):
        self.assertIsInstance(self.runtime.orchestrator, Orchestrator)
        row = self.runtime.orchestrator.create(
            'owner-1', self.task_id, 'audit the gateway',
            [{'id': str(uuid4()), 'agent': 'qa', 'goal': 'run checks', 'depends_on': []}],
            50000, allows=lambda *_: True)
        self.assertEqual('queued', row['status'])
        self.assertTrue(self.runtime.run_orchestrator())
        final = self.runtime.orchestrator.get(self.task_id)
        self.assertEqual('succeeded', final['status'])
        self.provider.generate.assert_called()

    def _worker_runtime(self, orchestrator=None):
        """Mock runtime sharing THIS test's orchestrator and jobs database."""
        runtime = Mock()
        runtime.run_one.return_value = False
        runtime.orchestrator = orchestrator if orchestrator is not None else self.runtime.orchestrator
        runtime.provider = self.runtime.provider
        runtime.gateway = self.runtime.gateway
        return runtime

    def test_worker_loop_advances_orchestrator_tasks(self):
        self.runtime.orchestrator.create(
            'owner-1', self.task_id, 'audit the gateway',
            [{'id': str(uuid4()), 'agent': 'qa', 'goal': 'run checks', 'depends_on': []}],
            50000, allows=lambda *_: True)
        runtime = self._worker_runtime()
        calls = []

        def stop():
            # Let exactly one iteration run, then stop on the next check.
            calls.append(1)
            return len(calls) > 1

        run_worker(runtime, stop, sleep=lambda _: None)
        runtime.run_one.assert_called()
        self.assertEqual('succeeded', self.runtime.orchestrator.get(self.task_id)['status'])

    def test_worker_swallows_permission_error_from_unauthorised_plan(self):
        from gateway.orchestrator import Orchestrator
        orchestrator = Mock(spec=Orchestrator)
        orchestrator.run_next.side_effect = PermissionError('not authorised')
        runtime = self._worker_runtime(orchestrator=orchestrator)
        waits = []
        run_worker(runtime, lambda: len(waits) >= 1, sleep=waits.append)
        # The loop survived the unauthorised plan: the jobs worker ran once, the
        # PermissionError was swallowed, and the worker stopped cleanly after
        # the first sleep because neither queue advanced.
        runtime.orchestrator.run_next.assert_called_once()
        runtime.run_one.assert_called_once()
        self.assertEqual([1], waits)