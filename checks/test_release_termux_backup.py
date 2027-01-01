import io
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.signing_setup import encrypted_backup, load_local_key, main, private_file


class TermuxBackupTests(unittest.TestCase):
    def test_only_ciphertext_written_and_verified_archive_has_required_files(self):
        with TemporaryDirectory() as folder:
            destination = Path(folder) / "backup.tar.age"
            ciphertext = b"age-encryption.org/v1\nfixture ciphertext"
            plaintext = None
            def fake_age(command, **kwargs):
                nonlocal plaintext
                if command == ["age", "-p"]:
                    plaintext = kwargs["input"]
                    with tarfile.open(fileobj=io.BytesIO(plaintext)) as archive:
                        self.assertEqual(set(archive.getnames()), {
                            "nexa-dev-release.p12", "credentials.json", "signing-public.json"})
                        self.assertEqual(b"private-key-fixture", archive.extractfile("nexa-dev-release.p12").read())
                        self.assertIn(b"private-pass-fixture", archive.extractfile("credentials.json").read())
                    return subprocess.CompletedProcess(command, 0, stdout=ciphertext)
                self.assertEqual(["age", "-d", str(destination)], command)
                self.assertEqual(ciphertext, destination.read_bytes())
                return subprocess.CompletedProcess(command, 0, stdout=plaintext)
            with patch("scripts.signing_setup.shutil.which", return_value="age"), \
                 patch("scripts.signing_setup.sys.stdin.isatty", return_value=True), \
                 patch("scripts.signing_setup.subprocess.run", side_effect=fake_age):
                encrypted_backup(destination, b"private-key-fixture", "alias", "private-pass-fixture", "private-pass-fixture", "a"*64)
                self.assertEqual(ciphertext, destination.read_bytes())
                with self.assertRaises(ValueError):
                    encrypted_backup(destination, b"new", "alias", "pass", "pass", "a"*64)

    def test_decryption_mismatch_fails(self):
        with TemporaryDirectory() as folder:
            destination = Path(folder) / "backup.tar.age"
            outputs = [
                subprocess.CompletedProcess([], 0, stdout=b"age-encryption.org/v1\nfixture"),
                subprocess.CompletedProcess([], 0, stdout=b"wrong")]
            with patch("scripts.signing_setup.shutil.which", return_value="age"), \
                 patch("scripts.signing_setup.sys.stdin.isatty", return_value=True), \
                 patch("scripts.signing_setup.subprocess.run", side_effect=outputs):
                with self.assertRaisesRegex(ValueError, "verification failed"):
                    encrypted_backup(destination, b"fixture", "alias", "pass", "pass", "a"*64)

    def test_resume_reuses_private_key_and_original_credentials(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder) / "signing"
            directory.mkdir(mode=0o700)
            private_file(directory / "nexa-dev-release.p12", b"fixture")
            private_file(directory / "credentials.json", b'{"alias":"original","store_password":"store","key_password":"key"}')
            store, alias, password, key_password = load_local_key(directory)
            self.assertEqual((b"fixture", "original", "store", "key"), (store.read_bytes(), alias, password, key_password))
            (directory / "credentials.json").chmod(0o644)
            with self.assertRaises(ValueError):
                load_local_key(directory)

    def test_new_key_rejected_when_any_prior_signing_secret_exists_even_with_replace(self):
        with patch("scripts.signing_setup.sys.argv", ["setup", "--new", "--replace-secrets"]), \
             patch("scripts.signing_setup.os.environ", {}), \
             patch("scripts.signing_setup.shutil.which", return_value="fixture"), \
             patch("scripts.signing_setup.run", return_value=b'[{"name":"NEXA_RELEASE_KEY_ALIAS"}]'), \
             patch("scripts.signing_setup.current_pin", return_value=""), \
             patch("builtins.input") as confirm:
            self.assertEqual(1, main())
            confirm.assert_not_called()
