from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from gateway.jobs import Jobs
from gateway.operations import backup_jobs
from gateway.public_policy import PublicPolicy
from gateway.recovery import stage_restore


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(TemporaryDirectory())
        self.root = Path(self.directory)
        self.jobs = Jobs(self.root / 'live.db')
        self.backup = self.root / 'backup.db'
        self.output = self.root / 'recovered.db'
        self.messages = [{'role': 'user', 'content': 'synthetic fixture'}]

    def add(self):
        job_id = str(uuid4())
        self.jobs.create('guest', job_id, 'alpha', self.messages, allows=lambda *_: True)
        return job_id

    def test_queued_running_are_quarantined_completed_data_preserved_and_no_replay(self):
        complete, running, queued = self.add(), self.add(), self.add()
        with self.jobs.transaction() as db:
            db.execute("UPDATE jobs SET status='succeeded', result='fixture result', request=NULL WHERE id=?", (complete,))
            db.execute("UPDATE jobs SET status='running', claim='fixture', deadline=9999999999 WHERE id=?", (running,))
        policy = PublicPolicy(self.jobs, ['alpha'])
        policy.save('owner', 0, policy={'models': ['alpha'], 'subjects': ['guest'],
                    'features': {'chat': True, 'attachments': False, 'workspaces': False}})
        backup_jobs(Path(self.jobs.path), self.backup)
        result = stage_restore(self.backup, self.output)
        self.assertEqual({'quarantined_jobs': 2, 'public_policy_reset': True}, result)
        self.assertEqual(0o600, self.output.stat().st_mode & 0o777)
        restored = Jobs(self.output)
        for job_id in (queued, running):
            row = restored.get('guest', job_id)
            self.assertEqual(('failed', 'restore_requires_review'), (row['status'], row['error']))
            self.assertEqual(row, restored.create('guest', job_id, 'alpha', self.messages, allows=lambda *_: True))
        self.assertFalse(restored.run_one(lambda *_: self.fail('Must not replay restored work'), allows=lambda *_: True))
        self.assertEqual('fixture result', restored.get('guest', complete)['result'])
        reset = PublicPolicy(restored, ['alpha']).current()
        self.assertEqual(2, reset['revision'])
        self.assertFalse(reset['policy']['features']['chat'])
        self.assertEqual([], reset['policy']['subjects'])
        self.assertEqual('queued', self.jobs.get('guest', queued)['status'])
        self.assertEqual(1, policy.current()['revision'])
        self.assertFalse(list(self.root.glob('.nexa-restore-*')))

    def test_refuses_overwrite_open_source_and_symlink(self):
        self.add()
        backup_jobs(Path(self.jobs.path), self.backup)
        stage_restore(self.backup, self.output)
        original = self.output.read_bytes()
        with self.assertRaises(FileExistsError):
            stage_restore(self.backup, self.output)
        self.assertEqual(original, self.output.read_bytes())
        link = self.root / 'link.db'
        link.symlink_to(self.backup)
        with self.assertRaises(PermissionError):
            stage_restore(link, self.root / 'other.db')
        self.backup.chmod(0o644)
        with self.assertRaises(PermissionError):
            stage_restore(self.backup, self.root / 'other.db')
        self.assertFalse((self.root / 'other.db').exists())

    def test_corrupt_input_leaves_no_published_database(self):
        import sqlite3
        self.backup.write_bytes(b'not a database')
        self.backup.chmod(0o600)
        with self.assertRaises(sqlite3.Error):
            stage_restore(self.backup, self.output)
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.root.glob('.nexa-restore-*')))
