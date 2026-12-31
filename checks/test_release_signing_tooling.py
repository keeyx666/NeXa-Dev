import hashlib
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.signing_setup import export_certificate, key_environment, keytool_args, outside_checkout, run, upload


class ProvisioningToolingTests(unittest.TestCase):
    def test_symlink_into_checkout_is_rejected(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            checkout = root / 'checkout'
            checkout.mkdir()
            (checkout / '.git').mkdir()
            link = root / 'alias'
            link.symlink_to(checkout, target_is_directory=True)
            with self.assertRaises(ValueError):
                outside_checkout(link / 'nested' / 'private')

    def test_invalid_upload_is_rejected_before_any_remote_write(self):
        with patch('scripts.signing_setup.run') as mocked:
            for payload, pin in ((('a', 'b'), 'a' * 64), (('a', '', 'c', 'd'), 'a' * 64), (('a', 'b', 'c', 'd'), 'bad')):
                with self.assertRaises(ValueError):
                    upload(payload, pin)
            mocked.assert_not_called()

    @unittest.skipUnless(shutil.which('keytool'), 'JDK needed for isolated tooling fixture')
    def test_real_keytool_private_entry_and_certificate_roundtrip(self):
        # This is a short-lived fixture, not a distribution key; no upload or artifact.
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'qa-only.p12'
            env = key_environment('fixture-only-password', 'fixture-only-password')
            run(['keytool', '-genkeypair', '-storetype', 'PKCS12', *keytool_args(path, 'qa-only'),
                 '-keypass:env', 'NEXA_SETUP_KEY_PASSWORD', '-keyalg', 'RSA', '-keysize', '2048',
                 '-validity', '2', '-dname', 'CN=NeXa CI QA ONLY', '-noprompt'], env=env)
            certificate = export_certificate(path, 'qa-only', env)
            self.assertTrue(certificate)
            self.assertEqual(64, len(hashlib.sha256(certificate).hexdigest()))
            with self.assertRaises(RuntimeError):
                export_certificate(path, 'missing-alias', env)
            with self.assertRaises(RuntimeError):
                export_certificate(path, 'qa-only', key_environment('wrong-fixture', 'wrong-fixture'))
