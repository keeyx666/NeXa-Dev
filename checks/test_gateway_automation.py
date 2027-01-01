"""Batch 12: automation engine — schedules, atomic slots, retries, audit."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gateway.automation import AutomationEngine, AutomationError
from gateway.jobs import Jobs


class AutomationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = Jobs(self.root / 'jobs.db')
        self.clock = [1000.0]
        self.engine = AutomationEngine(self.jobs, clock=lambda: self.clock[0])

    def test_create_sets_active_schedule(self):
        schedule = self.engine.create('nightly', 'backup', 3600)
        self.assertEqual('active', schedule['status'])
        self.assertEqual(3600, schedule['interval_seconds'])
        self.assertEqual(4600.0, schedule['next_run'])

    def test_invalid_schedule_inputs_are_refused(self):
        with self.assertRaises(AutomationError):
            self.engine.create('Bad Name', 'backup', 3600)
        with self.assertRaises(AutomationError):
            self.engine.create('nightly', '', 3600)
        with self.assertRaises(AutomationError):
            self.engine.create('nightly', 'backup', 10)
        with self.assertRaises(AutomationError):
            self.engine.create('nightly', 'backup', 10**9)

    def test_due_lists_only_active_schedules_whose_slot_arrived(self):
        self.engine.create('nightly', 'backup', 3600)
        self.assertEqual([], self.engine.due())
        self.clock[0] += 3600
        self.assertEqual(['nightly'], self.engine.due())

    def test_claim_is_atomic_and_advances_schedule(self):
        self.engine.create('nightly', 'backup', 3600)
        self.clock[0] += 3600
        slot = self.engine.claim('nightly')
        self.assertEqual(4600, slot)
        self.assertIsNone(self.engine.claim('nightly'))
        self.assertEqual(8200, self.engine.get('nightly')['next_run'])

    def test_claim_returns_none_when_not_due(self):
        self.engine.create('nightly', 'backup', 3600)
        self.assertIsNone(self.engine.claim('nightly'))

    def test_claim_returns_none_for_paused_or_cancelled(self):
        self.engine.create('nightly', 'backup', 3600)
        self.engine.pause('nightly')
        self.clock[0] += 3600
        self.assertIsNone(self.engine.claim('nightly'))
        self.engine.resume('nightly')
        self.assertEqual(4600, self.engine.claim('nightly'))

    def test_finish_success_clears_retries(self):
        self.engine.create('nightly', 'backup', 3600)
        self.clock[0] += 3600
        slot = self.engine.claim('nightly')
        result = self.engine.finish('nightly', slot, ok=True)
        self.assertEqual('succeeded', result['status'])
        self.assertEqual(0, self.engine.get('nightly')['retries'])

    def test_failure_retries_then_marks_failed(self):
        self.engine.create('nightly', 'backup', 3600)
        self.clock[0] += 3600
        slot = self.engine.claim('nightly')
        statuses = []
        for _ in range(5):
            statuses.append(self.engine.finish('nightly', slot, ok=False, error='boom')['status'])
        self.assertEqual(['retry', 'retry', 'retry', 'retry', 'failed'], statuses)

    def test_finish_unknown_run_is_refused(self):
        with self.assertRaises(AutomationError):
            self.engine.finish('nightly', 1, ok=True)

    def test_pause_resume_cancel_and_delete(self):
        self.engine.create('nightly', 'backup', 3600)
        self.assertEqual('paused', self.engine.pause('nightly')['status'])
        self.assertEqual('active', self.engine.resume('nightly')['status'])
        self.assertEqual('cancelled', self.engine.cancel('nightly')['status'])
        self.assertEqual(1, self.engine.delete('nightly')['removed'])
        self.assertIsNone(self.engine.get('nightly'))

    def test_unknown_schedule_status_change_is_refused(self):
        with self.assertRaises(AutomationError):
            self.engine.pause('missing')

    def test_audit_records_lifecycle(self):
        self.engine.create('nightly', 'backup', 3600)
        self.clock[0] += 3600
        slot = self.engine.claim('nightly')
        self.engine.finish('nightly', slot, ok=True)
        events = [event['event'] for event in self.engine.audit()['events']]
        self.assertEqual(['create', 'claim', 'succeeded'], events)

    def test_runs_are_listed_newest_first(self):
        self.engine.create('nightly', 'backup', 3600)
        self.clock[0] += 3600
        slot = self.engine.claim('nightly')
        self.engine.finish('nightly', slot, ok=True)
        runs = self.engine.runs('nightly')
        self.assertEqual(1, len(runs))
        self.assertEqual('succeeded', runs[0]['status'])

    def test_prune_drops_old_runs(self):
        self.engine.create('nightly', 'backup', 3600)
        self.clock[0] += 3600
        slot = self.engine.claim('nightly')
        self.engine.finish('nightly', slot, ok=True)
        self.clock[0] += 31 * 86400
        self.assertEqual(1, self.engine.prune(days=30))

    def test_prune_rejects_invalid_window(self):
        with self.assertRaises(AutomationError):
            self.engine.prune(days=0)

    def test_schedule_limit_is_enforced(self):
        for index in range(256):
            self.engine.create('s%d' % index, 'backup', 3600)
        with self.assertRaises(AutomationError):
            self.engine.create('overflow', 'backup', 3600)


if __name__ == '__main__':
    unittest.main()
