import tempfile
import unittest
from pathlib import Path

from gateway.runtime import create_runtime
from gateway.session import SessionVerifier


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.clock = [1000]
        self.verifier = SessionVerifier(b"s" * 32, now=lambda: self.clock[0], max_lifetime=3600)

    def test_issue_and_scope_validation(self):
        token = self.verifier.issue("owner-1", {"owner", "chat:read"}, ttl=600)
        self.assertEqual("owner-1", self.verifier.authenticate(token))
        self.assertEqual("owner-1", self.verifier.authenticate_owner(token))
        public = self.verifier.issue("public-1", ["chat:read"], ttl=600)
        self.assertEqual("public-1", self.verifier.authenticate(public))
        self.assertIsNone(self.verifier.authenticate_owner(public))

    def test_tamper_expiry_future_and_replay_scope_are_rejected(self):
        token = self.verifier.issue("owner-1", ["owner"], ttl=600)
        self.assertIsNone(self.verifier.authenticate(token[:-1] + ("0" if token[-1] != "0" else "1")))
        self.clock[0] = 1600
        self.assertIsNone(self.verifier.authenticate(token))
        self.clock[0] = 1000
        future = SessionVerifier(b"s" * 32, now=lambda: 1000, max_lifetime=3600)
        parts = token.split(".")
        parts[3] = "9999999999"
        import hmac
        import hashlib
        body = ".".join(parts[:4])
        parts[4] = hmac.new(b"s" * 32, body.encode("ascii"), hashlib.sha256).hexdigest()
        self.assertIsNone(future.authenticate(".".join(parts)))
        self.assertIsNone(self.verifier.authenticate(token + "x"))

    def test_invalid_secret_and_scope_fail_closed(self):
        with self.assertRaises(ValueError):
            SessionVerifier(b"short")
        with self.assertRaises(ValueError):
            self.verifier.issue("owner", ["bad scope"])
        with self.assertRaises(ValueError):
            self.verifier.issue("owner", ["owner"], ttl=59)


class RuntimeConfigTests(unittest.TestCase):
    def test_runtime_requires_server_secrets_and_builds_owner_gateway(self):
        with tempfile.TemporaryDirectory() as folder:
            environ = {
                "NEXA_OWNER_SUBJECT": "owner-1",
                "NEXA_SESSION_SECRET": "s" * 32,
                "XEMARUX_API_KEY": "provider-key",
                "NEXA_APPROVED_MODELS": "model-a, model-b",
                "NEXA_JOBS_DB": str(Path(folder) / "jobs.sqlite3"),
            }
            runtime = create_runtime(environ)
            token = runtime.verifier.issue("owner-1", ["owner"], ttl=600)
            self.assertEqual("owner-1", runtime.verifier.authenticate_owner(token))
            self.assertEqual("owner-1", runtime.gateway.authenticate(token))
            self.assertEqual("owner-1", runtime.owner_subject)
            self.assertEqual(0, len(runtime.jobs.connect().execute("SELECT * FROM jobs").fetchall()))

    def test_runtime_rejects_missing_or_empty_catalog(self):
        base = {
            "NEXA_OWNER_SUBJECT": "owner-1",
            "NEXA_SESSION_SECRET": "s" * 32,
            "XEMARUX_API_KEY": "provider-key",
            "NEXA_JOBS_DB": ":memory:",
        }
        with self.assertRaises(RuntimeError):
            create_runtime(base)
        with self.assertRaises(RuntimeError):
            create_runtime({**base, "NEXA_APPROVED_MODELS": "  "})


if __name__ == "__main__":
    unittest.main()
