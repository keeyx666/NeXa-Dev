from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from uuid import uuid4

from gateway.jobs import Conflict, Jobs


class JobsTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'jobs.db'
        self.now = 100
        self.jobs = Jobs(self.path, clock=lambda: self.now)
        self.id = str(uuid4())
        self.messages = [{'role': 'user', 'content': 'fixture offline'}]
        self.allows = lambda subject, model: subject == 'owner' and model == 'fixture'

    def create(self, messages=None):
        return self.jobs.create('owner', self.id, 'fixture', self.messages if messages is None else messages, allows=self.allows)

    def reopen(self):
        return Jobs(self.path, clock=lambda: self.now)

    def test_job_finishes_after_submitter_leaves_and_is_not_replayed(self):
        self.assertEqual('queued', self.create()['status'])
        worker = self.reopen()
        calls = []

        def generate(model, messages):
            calls.append((model, messages))
            return 'hasil fixture'

        self.assertTrue(worker.run_one(generate, allows=self.allows))
        self.assertEqual('hasil fixture', self.reopen().get('owner', self.id)['result'])
        self.assertEqual('succeeded', self.create()['status'])
        self.assertFalse(worker.run_one(generate, allows=self.allows))
        self.assertEqual([('fixture', self.messages)], calls)
        with self.assertRaises(Conflict):
            self.create([{'role': 'user', 'content': 'different'}])

    def test_forbidden_model_and_cross_account_access(self):
        with self.assertRaises(PermissionError):
            self.jobs.create('owner', self.id, 'unknown', self.messages, allows=self.allows)
        self.create()
        self.assertIsNone(self.reopen().get('other', self.id))
        self.assertIsNone(self.reopen().cancel('other', self.id))
        self.assertEqual('queued', self.jobs.get('owner', self.id)['status'])

    def test_duplicate_submission_concurrent(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.create()['status'], range(12)))
        self.assertEqual(['queued'] * 12, results)
        self.assertTrue(self.jobs.run_one(lambda *_: 'one', allows=self.allows))
        self.assertFalse(self.jobs.run_one(lambda *_: 'two', allows=self.allows))

    def test_cancel_during_generation_discards_late_result(self):
        self.create()
        started, release = Event(), Event()

        def generate(*_):
            started.set()
            release.wait(5)
            return 'late output'

        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(self.jobs.run_one, generate, allows=self.allows)
            try:
                self.assertTrue(started.wait(5))
                self.assertFalse(self.reopen().run_one(lambda *_: 'duplicate', allows=self.allows))
                self.assertEqual('cancelled', self.reopen().cancel('owner', self.id)['status'])
            finally:
                release.set()
            self.assertTrue(future.result(timeout=5))
        self.assertIsNone(self.jobs.get('owner', self.id)['result'])

    def test_abandoned_worker_is_not_replayed(self):
        self.create()

        def worker_exit(*_):
            raise SystemExit

        with self.assertRaises(SystemExit):
            self.jobs.run_one(worker_exit, allows=self.allows, lease_seconds=5)
        self.now += 6
        self.assertFalse(self.reopen().run_one(lambda *_: self.fail('must not replay'), allows=self.allows))
        self.assertEqual('worker_interrupted', self.jobs.get('owner', self.id)['error'])

    def test_policy_rechecked_and_failure_not_leaked(self):
        self.create()
        self.jobs.run_one(lambda *_: self.fail('must not run'), allows=lambda *_: False)
        self.assertEqual('model_not_allowed', self.jobs.get('owner', self.id)['error'])
        self.id = str(uuid4())
        self.create()

        def fail(*_):
            raise RuntimeError('private upstream details')

        self.jobs.run_one(fail, allows=self.allows)
        self.assertEqual('generation_failed', self.jobs.get('owner', self.id)['error'])


if __name__ == '__main__':
    unittest.main()
