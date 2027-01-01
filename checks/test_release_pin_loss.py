import unittest
from unittest.mock import patch

from release_signing import prepare


class EstablishedSigningIdentityTests(unittest.TestCase):
    def test_pin_without_secrets_never_silently_becomes_unsigned(self):
        for expected in ('ab' * 32, 'invalid-nonempty-pin', ' '):
            for required in (False, True):
                with self.subTest(required=required, expected=expected), self.assertRaises(ValueError):
                    prepare({'EXPECTED_CERT_SHA256': expected}, require_signed=required)

    def test_empty_initial_audit_only_is_allowed(self):
        self.assertFalse(prepare({'EXPECTED_CERT_SHA256': ''}))
        with self.assertRaises(ValueError):
            prepare({'EXPECTED_CERT_SHA256': ''}, require_signed=True)

    def test_incomplete_pinned_configuration_cannot_create_signing_files(self):
        with patch('release_signing.os.open') as opened:
            with self.assertRaises(ValueError):
                prepare({'EXPECTED_CERT_SHA256': 'ab' * 32, 'KEY_ALIAS': 'fixture'})
            opened.assert_not_called()
