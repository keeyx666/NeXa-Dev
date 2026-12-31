import unittest
from unittest.mock import Mock

from gateway.jobs import Jobs
from gateway.worker import run_worker


class WorkerTests(unittest.TestCase):
    def test_worker_returns_when_queue_empty(self):
        jobs = Mock()
        jobs.run_one.return_value = False
        self.assertEqual(0, run_worker(jobs, generate=lambda *a: 'x', allows=lambda *a: True))
