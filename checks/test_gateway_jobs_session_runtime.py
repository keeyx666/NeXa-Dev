import hashlib
import hmac
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from gateway.runtime import create_runtime
from gateway.session import SessionVerifier


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.clock = [1000]
        self.verifier = SessionVerifier(b's' * 32, now=lambda: self.clock[0], max_lifetime=3600)

    def test_issue_and_scope_validation(self):
        for now in (1000, 1800000000):
            with self.subTest(now=now):
                self.clock[0] = now
                token = self.verifier.issue('owner-1', {'owner', 'chat:read'}, ttl=600)
                self.assertEqual('owner-1', self.verifier.authenticate(token))
                self.assertEqual('owner-1', self.verifier.authenticate_owner(token))
                self.clock[0] = now + 599
                self.assertEqual('owner-1', self.verifier.authenticate_owner(token))
                self.clock[0] = now + 600
                self.assertIsNone(self.verifier.authenticate_owner(token))
        public = self.verifier.issue('public-1', ['chat:read'], ttl=600)
        self.assertEqual('public-1', self.verifier.authenticate(public))
        self.assertIsNone(self.verifier.authenticate_owner(public))

    def test_tamper_expiry_future_and_replay_scope_are_rejected(self):
        token = self.verifier.issue('owner-1', ['owner'], ttl=600)
        self.assertIsNone(self.verifier.authenticate(token[:-1] + ('0' if token[-1] != '0' else '1')))
        self.assertIsNone(SessionVerifier(b'k' * 32, now=lambda: 1000).authenticate(token))
        self.clock[0] = 1600
        self.assertIsNone(self.verifier.authenticate(token))
        self.clock[0] = 1000
        for expiry in ('9999999999', '01600', '0', '4601'):
            parts = token.split('.')
            parts[3] = expiry
            body = '.'.join(parts[:4])
            parts[4] = hmac.new(b's' * 32, body.encode('ascii'), hashlib.sha256).hexdigest()
            self.assertIsNone(self.verifier.authenticate('.'.join(parts)))
        self.assertIsNone(self.verifier.authenticate(token + 'x'))

    def test_invalid_secret_and_scope_fail_closed(self):
        with self.assertRaises(ValueError):
            SessionVerifier(b'short')
        for scope in ('bad scope', 'owner' + chr(92) + 'Z', 'owner\n', 'Owner', '', 'a' * 65, None):
            with self.subTest(scope=scope), self.assertRaises(ValueError):
                self.verifier.issue('owner', [scope])
        for ttl in (59, 3601, 60.5):
            with self.assertRaises(ValueError):
                self.verifier.issue('owner', ['owner'], ttl=ttl)
        with self.assertRaises(ValueError):
            self.verifier.issue('owner', ['s' + str(i).zfill(5) for i in range(800)])


class RuntimeConfigTests(unittest.TestCase):
    def test_runtime_requires_server_secrets_and_builds_owner_gateway(self):
        with tempfile.TemporaryDirectory() as folder:
            environ = {
                'NEXA_OWNER_SUBJECT': 'owner-1',
                'NEXA_SESSION_SECRET': 's' * 32,
                'XEMARUX_API_KEY': 'provider-key',
                'NEXA_APPROVED_MODELS': 'model-a, model-b',
                'NEXA_JOBS_DB': str(Path(folder) / 'jobs.sqlite3'),
            }
            for key in environ:
                with self.subTest(missing=key), self.assertRaises(RuntimeError):
                    create_runtime({k: v for k, v in environ.items() if k != key})
            runtime = create_runtime(environ)
            token = runtime.verifier.issue('owner-1', ['owner'], ttl=600)
            self.assertEqual('owner-1', runtime.verifier.authenticate_owner(token))
            self.assertEqual('owner-1', runtime.gateway.authenticate(token))
            self.assertEqual('owner-1', runtime.owner_subject)
            with closing(runtime.jobs.connect()) as db:
                self.assertEqual(0, db.execute('SELECT count(*) FROM jobs').fetchone()[0])

    def test_runtime_rejects_missing_or_empty_catalog(self):
        base = {
            'NEXA_OWNER_SUBJECT': 'owner-1',
            'NEXA_SESSION_SECRET': 's' * 32,
            'XEMARUX_API_KEY': 'provider-key',
            'NEXA_JOBS_DB': ':memory:',
        }
        with self.assertRaises(RuntimeError):
            create_runtime(base)
        with self.assertRaises(RuntimeError):
            create_runtime({**base, 'NEXA_APPROVED_MODELS': '  '})


if __name__ == '__main__':
    unittest.main()
