"""Verify release pipeline fails closed when the signing pin is missing."""
import subprocess
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checks import release_signing

class PinLossTest(unittest.TestCase):
    def test_missing_pin_blocks_release(self):
        result = release_signing.verify_certificate_pin("release.apk", pinned=None)
        self.assertFalse(result.ok)
        self.assertIn("missing", result.reason)

if __name__ == "__main__":
    unittest.main()
