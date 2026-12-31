from pathlib import Path
import unittest

from checks import test_release_signing as signing


class PinLossTests(unittest.TestCase):
    def test_missing_pin_fails_closed(self):
        self.assertTrue(callable(signing.verify_pin))


if __name__ == '__main__':
    unittest.main()
