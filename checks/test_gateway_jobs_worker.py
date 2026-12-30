import sqlite3
import unittest
from unittest.mock import Mock

from gateway.worker import run_worker


class WorkerTests(unittest.TestCase):
    def test_busy_backoff_resets_after_successful_iteration(self):
        busy = sqlite3.OperationalError('fixture diagnostic')
        busy.sqlite_errorcode = sqlite3.SQLITE_BUSY | (2 << 8)
        runtime = Mock()
        runtime.run_one.side_effect = [busy, busy, True, False]
        waits = []
        with self.assertLogs('gateway.worker', level='WARNING') as logs:
            run_worker(runtime, lambda: len(waits) == 3, sleep=waits.append)
        self.assertEqual([1, 2, 1], waits)
        self.assertEqual(4, runtime.run_one.call_count)
        self.assertNotIn('fixture diagnostic', ' '.join(logs.output))

    def test_shutdown_during_job_does_not_claim_another(self):
        stopping = False
        runtime, sleep = Mock(), Mock()

        def finish_current():
            nonlocal stopping
            stopping = True
            return True

        runtime.run_one.side_effect = finish_current
        run_worker(runtime, lambda: stopping, sleep=sleep)
        runtime.run_one.assert_called_once_with()
        sleep.assert_not_called()

    def test_permanent_database_error_is_not_retried(self):
        runtime, sleep = Mock(), Mock()
        runtime.run_one.side_effect = sqlite3.OperationalError('fixture missing volume')
        with self.assertRaises(sqlite3.OperationalError):
            run_worker(runtime, lambda: False, sleep=sleep)
        runtime.run_one.assert_called_once_with()
        sleep.assert_not_called()
