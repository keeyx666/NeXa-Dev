import subprocess
import unittest
from unittest.mock import Mock

from gradle_retry import build


class GradleRetryTests(unittest.TestCase):
    def result(self, code, text):
        return subprocess.CompletedProcess(['gradle'], code, text)

    def test_maven_429_retries_with_bounded_backoff(self):
        execute = Mock(side_effect=[self.result(1, 'Received status code 429 from server: Too Many Requests'), self.result(0, 'BUILD SUCCESSFUL')])
        sleep = Mock()
        self.assertEqual(0, build(['gradle', ':app:assembleDebug'], execute=execute, sleep=sleep))
        sleep.assert_called_once_with(20)
        self.assertEqual(2, execute.call_count)

    def test_compilation_failure_never_retried(self):
        execute = Mock(return_value=self.result(1, 'error: cannot find symbol'))
        sleep = Mock()
        self.assertEqual(1, build(['gradle'], execute=execute, sleep=sleep))
        self.assertEqual(1, execute.call_count)
        sleep.assert_not_called()

    def test_transport_failure_exhausts_three_attempts_and_stays_failed(self):
        execute = Mock(return_value=self.result(7, 'Received status code 503 from server'))
        sleep = Mock()
        self.assertEqual(7, build(['gradle'], execute=execute, sleep=sleep))
        self.assertEqual(3, execute.call_count)
        self.assertEqual([20, 60], [call.args[0] for call in sleep.call_args_list])
