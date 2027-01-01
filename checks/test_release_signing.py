import base64
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from release_signing import fingerprint, prepare
from scripts.signing_setup import NAMES, outside_checkout, private_file, upload


class SigningPreparationTests(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(TemporaryDirectory())
        self.env = {'RUNNER_TEMP': self.directory, 'GITHUB_ENV': str(Path(self.directory) / 'env'),
                    'KEYSTORE_B64': base64.b64encode(b'fixture-only').decode(),
                    'STORE_PASSWORD': 'fixture-store', 'KEY_ALIAS': 'fixture', 'KEY_PASSWORD': 'fixture-key',
                    'EXPECTED_CERT_SHA256': 'ab' * 32}

    def test_full_setup_is_private_and_does_not_export_passwords(self):
        self.assertTrue(prepare(self.env, require_signed=True))
        directory = Path(self.directory) / 'nexa-release-signing'
        store = directory / 'distribution.keystore'
        self.assertEqual(b'fixture-only', store.read_bytes())
        self.assertEqual(0o700, directory.stat().st_mode & 0o777)
        self.assertEqual(0o600, store.stat().st_mode & 0o777)
        self.assertEqual('NEXA_RELEASE_STORE_FILE=' + str(store) + '\n', Path(self.env['GITHUB_ENV']).read_text())
        with self.assertRaises(FileExistsError):
            prepare(self.env)

    def test_unsigned_audit_allowed_but_installable_requires_credentials(self):
        self.assertFalse(prepare({}))
        with self.assertRaises(ValueError):
            prepare({}, require_signed=True)

    def test_partial_configuration_and_missing_pin_fail_closed(self):
        for missing in ('KEYSTORE_B64', 'STORE_PASSWORD', 'KEY_ALIAS', 'KEY_PASSWORD', 'EXPECTED_CERT_SHA256'):
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                prepare({key: value for key, value in self.env.items() if key != missing})
        self.assertFalse((Path(self.directory) / 'nexa-release-signing').exists())

    def test_invalid_base64_empty_oversize_and_line_break_rejected(self):
        for changed in ({'KEYSTORE_B64': 'not base64!'}, {'KEYSTORE_B64': 'a' * 200000},
                        {'KEYSTORE_B64': '===='}, {'KEY_PASSWORD': 'fixture\nunsafe'}):
            with self.subTest(changed=next(iter(changed))), self.assertRaises(ValueError):
                prepare({**self.env, **changed})
        self.assertFalse((Path(self.directory) / 'nexa-release-signing').exists())

    def test_public_fingerprint_normalization_is_strict(self):
        self.assertEqual('ab' * 32, fingerprint(':'.join(['AB'] * 32)))
        for invalid in ('', 'a' * 63, 'g' * 64, 'a' * 65, None):
            with self.assertRaises(ValueError):
                fingerprint(invalid)


class OwnerProvisioningTests(unittest.TestCase):
    def test_private_backup_refuses_overwrite(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'private'
            private_file(path, b'fixture')
            self.assertEqual(0o600, path.stat().st_mode & 0o777)
            with self.assertRaises(FileExistsError):
                private_file(path, b'other')
            self.assertEqual(b'fixture', path.read_bytes())

    def test_private_backup_must_be_outside_checkout(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / '.git').mkdir()
            with self.assertRaises(ValueError):
                outside_checkout(root / 'nested' / 'signing')

    def test_secrets_use_stdin_and_failure_is_not_retried(self):
        calls = []
        def fake(command, **options):
            import json
            calls.append((command, options))
            if command[1:3] == ['secret', 'list']:
                return json.dumps([{'name': name} for name in NAMES]).encode()
            if command[1:3] == ['variable', 'list']:
                return json.dumps([{'name': 'NEXA_RELEASE_CERT_SHA256', 'value': 'a' * 64}]).encode()
            return b''
        with patch('scripts.signing_setup.run', side_effect=fake):
            upload(('private-b64', 'private-store', 'alias', 'private-key'), 'a' * 64)
        for command, options in calls[:4]:
            self.assertNotIn('--body', command)
            self.assertNotIn('private', ' '.join(command))
            self.assertIn('data', options)
        with patch('scripts.signing_setup.run', side_effect=RuntimeError('fixture failure')) as mocked:
            with self.assertRaises(RuntimeError):
                upload(('a', 'b', 'c', 'd'), 'a' * 64)
            self.assertEqual(1, mocked.call_count)
