import unittest
from checks import gradle_retry


class GradleRetryTests(unittest.TestCase):
    def test_main_is_callable(self):
        self.assertTrue(callable(gradle_retry.main))
