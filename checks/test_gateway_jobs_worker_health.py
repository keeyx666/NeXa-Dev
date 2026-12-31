from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from gateway.jobs import Jobs
from gateway.operations import backup_jobs, with_health
from gateway.recovery import stage_restore
from gateway.runtime import create_runtime
from gateway.worker import run_worker
from gateway.worker_health import WorkerHeartbeat, worker_is_fresh


class WorkerHealthTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.jobs = Jobs(self.root / 'jobs.db')
        self.clock = [1000.0]
        self.heartbeat = WorkerHeartbeat(self.jobs, clock=lambda: self.clock[0])

    def fresh(self, now, age=180):
        with closing(self.jobs.connect()) as db:
            return worker_is_fresh(db, now=now, max_age=age)

    def request(self, required, method='GET', path='/readyz'):
        app = with_health(lambda *_: [], self.jobs.path, worker_required=required)
        head = []
        with patch('gateway.worker_health.time.time', return_value=self.clock[0]):
            body = b''.join(app({'PATH_INFO': path, 'REQUEST_METHOD': method},
                               lambda status, headers: head.extend((status, dict(headers)))))
        return head, body

    def test_missing_fresh_expired_future_and_nonfinite_progress(self):
        self.assertFalse(self.fresh(1000))
        self.heartbeat.pulse()
        for now, expected in ((1000, True), (1180, True), (1181, False), (999, False), (float('inf'), False)):
            self.assertEqual(expected, self.fresh(now))
        for value in (float('inf'), float('nan'), -1):
            self.clock[0] = value
            with self.assertRaises(ValueError):
                self.heartbeat.pulse()
        self.assertTrue(self.fresh(1001))

    def test_readiness_opt_in_and_head_preserve_private_minimal_response(self):
        self.assertEqual('200 OK', self.request(False)[0][0])
        head, body = self.request(True)
        self.assertEqual(('503 Service Unavailable', b'{"status":"not_ready"}'), (head[0], body))
        self.heartbeat.pulse()
        head, body = self.request(True)
        self.assertEqual(('200 OK', b'{"status":"ok"}'), (head[0], body))
        self.assertEqual((head, b''), self.request(True, 'HEAD'))
        self.assertEqual('no-store', head[1]['Cache-Control'])
        self.clock[0] += 181
        self.assertEqual('503 Service Unavailable', self.request(True)[0][0])
        self.assertEqual('200 OK', self.request(True, path='/healthz')[0][0])

    def test_late_stop_does_not_clear_new_generation(self):
        self.heartbeat.pulse()
        replacement = WorkerHeartbeat(self.jobs, clock=lambda: self.clock[0])
        replacement.pulse()
        self.heartbeat.stop()
        self.assertTrue(self.fresh(1000))
        replacement.stop()
        self.assertFalse(self.fresh(1000))

    def test_worker_loop_pulses_only_around_work_and_cleans_up(self):
        stopping = [False]
        def job():
            self.assertTrue(self.fresh(1000))
            stopping[0] = True
            return True
        runtime = SimpleNamespace(worker_heartbeat=self.heartbeat, run_one=Mock(side_effect=job))
        run_worker(runtime, lambda: stopping[0])
        runtime.run_one.assert_called_once_with()
        self.assertFalse(self.fresh(1000))

    def test_unexpected_worker_failure_clears_its_progress(self):
        runtime = SimpleNamespace(worker_heartbeat=self.heartbeat, run_one=Mock(side_effect=RuntimeError('fixture')))
        with self.assertRaises(RuntimeError):
            run_worker(runtime, lambda: False)
        self.assertFalse(self.fresh(1000))

    def test_restore_does_not_resurrect_heartbeat(self):
        self.heartbeat.pulse()
        backup = self.root / 'backup.db'
        candidate = self.root / 'candidate.db'
        backup_jobs(self.jobs.path, backup)
        stage_restore(backup, candidate)
        with closing(Jobs(candidate).connect()) as db:
            self.assertFalse(worker_is_fresh(db, now=1000))
        self.assertTrue(self.fresh(1000))

    def test_configuration_fail_closed(self):
        for flag in ('yes', '', 'true'):
            env = {'NEXA_OWNER_SUBJECT': 'owner', 'NEXA_SESSION_SECRET': 's' * 32,
                   'NEXA_APPROVED_MODELS': 'fixture', 'XEMARUX_API_KEY': 'fixture-only',
                   'NEXA_JOBS_DB': str(self.jobs.path), 'NEXA_WORKER_REQUIRED': flag}
            with self.assertRaisesRegex(RuntimeError, 'NEXA_WORKER_REQUIRED'):
                create_runtime(env)
        for age in (29, 601, True):
            with self.assertRaises(ValueError):
                with_health(lambda *_: [], self.jobs.path, worker_max_age=age)
