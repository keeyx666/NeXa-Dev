from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gateway.owner_session import issue_private_owner_session, main
from gateway.session import SessionVerifier


class OwnerBootstrapTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.env = {'NEXA_OWNER_SUBJECT': 'fixture-owner', 'NEXA_SESSION_SECRET': 'fixture-secret-' * 3}
        self.output = self.root / 'session.private'

    def test_private_owner_session_uses_existing_verifier_never_stdout(self):
        stdout = StringIO()
        with redirect_stdout(stdout):
            issue_private_owner_session(self.env, self.output, ttl=60)
        self.assertEqual('', stdout.getvalue())
        self.assertEqual(0o600, self.output.stat().st_mode & 0o777)
        token = self.output.read_text().strip()
        verifier = SessionVerifier(self.env['NEXA_SESSION_SECRET'])
        self.assertEqual('fixture-owner', verifier.authenticate_owner(token))
        self.assertIsNone(verifier._verify(token, 'public:chat'))
        original = self.output.read_bytes()
        with self.assertRaises(FileExistsError):
            issue_private_owner_session(self.env, self.output)
        self.assertEqual(original, self.output.read_bytes())

    def test_invalid_config_never_publishes_token(self):
        for changes in ({'NEXA_OWNER_SUBJECT': ' owner'}, {'NEXA_SESSION_SECRET': 'short'},
                        {'NEXA_SESSION_SECRET': None}, {'NEXA_OWNER_SUBJECT': ''}):
            with self.assertRaises(ValueError):
                issue_private_owner_session({**self.env, **changes}, self.output)
        for ttl in (59, 3601, True, 60.5):
            with self.assertRaises(ValueError):
                issue_private_owner_session(self.env, self.output, ttl=ttl)
        self.assertFalse(self.output.exists())

    def test_open_directory_relative_path_and_symlink_are_rejected(self):
        public = self.root / 'public'
        public.mkdir(mode=0o755)
        public.chmod(0o755)  # Keep this fixture public even under umask 077.
        with self.assertRaises(PermissionError):
            issue_private_owner_session(self.env, public / 'token')
        with self.assertRaises(ValueError):
            issue_private_owner_session(self.env, Path('relative-token'))
        link = self.root / 'link'
        link.symlink_to(self.output)
        with self.assertRaises(FileExistsError):
            issue_private_owner_session(self.env, link)
        self.assertFalse(self.output.exists())

    def test_interactive_entrypoint_refuses_ci_before_issuance(self):
        with patch('sys.argv', ['owner_session', '--output', str(self.output)]), \
             patch.dict(os.environ, {'CI': 'true'}), patch('sys.stdin.isatty', return_value=True), \
             patch('sys.stdout.isatty', return_value=True):
            with self.assertRaises(SystemExit):
                main()
        self.assertFalse(self.output.exists())
