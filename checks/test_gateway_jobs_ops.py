import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from gateway.jobs import Jobs
from gateway.operations import backup_jobs, with_health


class OperationsTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / 'jobs #1.db'
        self.jobs = Jobs(self.source)
        self.id = str(uuid4())

    def request(self, path, method='GET', database=None):
        head = []

        def auth_required(_env, start):
            start('401 Unauthorized', [])
            return [b'']

        app = with_health(auth_required, database if database is not None else self.source)
        body = b''.join(app({'PATH_INFO': path, 'REQUEST_METHOD': method},
                            lambda status, headers: head.extend((status, dict(headers)))))
        return *head, body

    def test_probe_only_exposes_local_state_and_preserves_auth(self):
        status, headers, body = self.request('/readyz')
        self.assertEqual('200 OK', status)
        self.assertEqual({'status': 'ok'}, json.loads(body))
        self.assertEqual('no-store', headers['Cache-Control'])
        self.assertEqual((status, headers, b''), self.request('/readyz', 'HEAD'))
        status, headers, _ = self.request('/readyz', 'POST')
        self.assertEqual(('405 Method Not Allowed', 'GET, HEAD'), (status, headers['Allow']))
        self.assertEqual('401 Unauthorized', self.request('/v1/models')[0])

    def test_missing_or_damaged_database_never_exposes_paths_or_creates_file(self):
        missing = self.root / 'missing.db'
        damaged = self.root / 'damaged.db'
        damaged.write_bytes(b'not sqlite')
        for path in (missing, damaged):
            self.assertEqual('200 OK', self.request('/healthz', database=path)[0])
            status, _, body = self.request('/readyz', database=path)
            self.assertEqual('503 Service Unavailable', status)
            self.assertEqual({'status': 'not_ready'}, json.loads(body))
        self.assertFalse(missing.exists())

    def test_backup_keeps_running_database_intact_and_never_overwrites(self):
        self.jobs.create('owner', self.id, 'fixture', [{'role': 'user', 'content': 'fixture prompt'}],
                         allows=lambda *_: True)
        self.jobs.run_one(lambda *_: 'fixture result', allows=lambda *_: True)
        destination = self.root / 'copy.db'
        backup_jobs(self.source, destination)
        self.assertEqual(0o600, destination.stat().st_mode & 0o777)
        self.assertEqual(self.jobs.get('owner', self.id), Jobs(destination).get('owner', self.id))
        with self.assertRaises(FileExistsError):
            backup_jobs(self.source, destination)
        self.assertEqual('fixture result', self.jobs.get('owner', self.id)['result'])

    def test_backup_fails_closed_for_missing_source_and_open_directory(self):
        missing = self.root / 'missing.db'
        destination = self.root / 'copy.db'
        with self.assertRaises(OSError if False else __import__('sqlite3').Error):
            backup_jobs(missing, destination)
        self.assertFalse(destination.exists())
        self.assertFalse(missing.exists())
        self.assertFalse(list(self.root.glob('.nexa-backup-*')))
        open_dir = self.root / 'open'
        open_dir.mkdir(mode=0o755)
        open_dir.chmod(0o755)
        with self.assertRaises(PermissionError):
            backup_jobs(self.source, open_dir / 'copy.db')
