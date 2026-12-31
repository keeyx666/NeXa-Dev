import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from gateway.jobs import Conflict, Jobs
from gateway.retention import expire_results


class ResultRetentionTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / 'jobs.db'
        self.now = 100
        self.jobs = Jobs(self.path, clock=lambda: self.now)
        self.messages = [{'role': 'user', 'content': 'fixture prompt'}]

    def create(self, job_id, messages=None):
        return self.jobs.create('owner', job_id, 'fixture', self.messages if messages is None else messages,
                                allows=lambda *_: True)

    def submit(self):
        job_id = str(uuid4())
        self.create(job_id)
        return job_id

    def expire(self, **options):
        return expire_results(self.path, days=1, clock=lambda: self.now, **options)

    def test_batch_preview_apply_and_no_replay(self):
        one, two = self.submit(), self.submit()
        for _ in range(2):
            self.assertTrue(self.jobs.run_one(lambda *_: 'old reply', allows=lambda *_: True))
        self.now += 86400
        fresh = self.submit()
        self.assertTrue(self.jobs.run_one(lambda *_: 'fresh reply', allows=lambda *_: True))
        self.assertEqual(1, self.expire(limit=1))
        self.assertEqual(['succeeded'] * 2, [self.jobs.get('owner', job_id)['status'] for job_id in (one, two)])
        self.assertEqual(1, self.expire(limit=1, apply=True))
        self.assertEqual(1, self.expire(apply=True))
        self.assertEqual(0, self.expire(apply=True))
        self.assertEqual('fresh reply', self.jobs.get('owner', fresh)['result'])
        for job_id in (one, two):
            expired = {'id': job_id, 'status': 'failed', 'result': None, 'error': 'result_expired'}
            self.assertEqual(expired, self.jobs.get('owner', job_id))
            self.assertEqual(expired, self.create(job_id))
            self.assertEqual(expired, self.jobs.cancel('owner', job_id))
            self.assertIsNone(self.jobs.get('other', job_id))
            with self.assertRaises(Conflict):
                self.create(job_id, [{'role': 'user', 'content': 'different'}])
        self.assertFalse(self.jobs.run_one(lambda *_: self.fail('Expired job must never run'), allows=lambda *_: True))

    def test_old_queued_or_cancelled_jobs_are_not_changed(self):
        queued, cancelled = self.submit(), self.submit()
        self.jobs.cancel('owner', cancelled)
        self.now += 86401
        self.assertEqual(0, self.expire(apply=True))
        self.assertEqual('queued', self.jobs.get('owner', queued)['status'])
        self.assertEqual('cancelled', self.jobs.get('owner', cancelled)['status'])

    def test_no_implicit_creation_or_unbounded_batch(self):
        missing = self.path.parent / 'missing.db'
        for apply in (False, True):
            with self.assertRaises(sqlite3.OperationalError):
                expire_results(missing, days=1, apply=apply)
        self.assertFalse(missing.exists())
        for options in ({'days': 0}, {'days': 3651}, {'days': 1, 'limit': 1001}, {'days': 1, 'limit': 0}):
            with self.assertRaises(ValueError):
                expire_results(self.path, **options)
