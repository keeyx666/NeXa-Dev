import unittest
from release_apk import verify_signer

PIN = 'ab' * 32
REPORT = ('Verified using v2 scheme (APK Signature Scheme v2): true\n'
          'Signer #1 certificate DN: CN=NeXa Dev Distribution\n'
          'Signer #1 certificate SHA-256 digest: ' + PIN + '\n')


class SignerPinTests(unittest.TestCase):
    def test_exact_owner_certificate_is_required(self):
        self.assertEqual(PIN, verify_signer(REPORT, ':'.join(['AB'] * 32)))
        for wrong in ('cd' * 32, '', 'not-a-fingerprint'):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                verify_signer(REPORT, wrong)

    def test_debug_qa_missing_and_multiple_signers_are_rejected(self):
        for report in (REPORT.replace('NeXa Dev Distribution', 'Android Debug'),
                       REPORT.replace('NeXa Dev Distribution', 'NeXa CI QA ONLY'),
                       REPORT.replace(PIN, ''), REPORT + REPORT,
                       REPORT.replace('): true', '): false')):
            with self.subTest(report=report), self.assertRaises(ValueError):
                verify_signer(report, PIN)
