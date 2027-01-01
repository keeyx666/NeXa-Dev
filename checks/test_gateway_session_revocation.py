import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator

from gateway.revocation import SessionRevocations
from gateway.revocation_api import with_session_revocation
from gateway.session import SessionVerifier


class FakeClock:
    def __init__(self, start=1000):
        self.now = start

    def __call__(self):
        return self.now


class RevocationStoreTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.clock = FakeClock()
        self.store = SessionRevocations(str(Path(folder.name) / 'db.sqlite3'),
                                        clock=self.clock)

    def test_token_and_device_revocation_are_independent(self):
        self.store.revoke_token('sig-a', 2000)
        self.assertTrue(self.store.is_token_revoked('sig-a'))
        self.assertFalse(self.store.is_token_revoked('sig-b'))
        self.store.revoke_device('device-1')
        self.assertTrue(self.store.is_device_revoked('device-1'))
        self.assertFalse(self.store.is_device_revoked('device-2'))

    def test_invalid_identifiers_fail_closed(self):
        for token_id in ('', None, 'x' * 129):
            with self.assertRaises(ValueError):
                self.store.revoke_token(token_id, 2000)
        for expires in (0, -1, True, 'soon'):
            with self.assertRaises(ValueError):
                self.store.revoke_token('sig', expires)
        for device in ('', 'bad device', 'x' * 65, None, 'a/b'):
            with self.assertRaises(ValueError):
                self.store.revoke_device(device)
        self.assertTrue(self.store.is_token_revoked(''))
        self.assertTrue(self.store.is_device_revoked('bad device'))

    def test_prune_drops_expired_tokens_only(self):
        self.store.revoke_token('old', 1500)
        self.store.revoke_token('new', 5000)
        self.store.revoke_device('device-1')
        self.store.prune(now=2000)
        self.assertFalse(self.store.is_token_revoked('old'))
        self.assertTrue(self.store.is_token_revoked('new'))
        self.assertTrue(self.store.is_device_revoked('device-1'))

    def test_devices_list_never_contains_tokens(self):
        self.store.revoke_device('device-1')
        listed = self.store.devices()
        self.assertEqual(1, len(listed))
        self.assertEqual('device-1', listed[0]['device'])
        self.assertNotIn('token', json.dumps(listed).lower())


class VerifierRevocationTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.clock = FakeClock()
        self.store = SessionRevocations(str(Path(folder.name) / 'db.sqlite3'),
                                        clock=self.clock)
        self.verifier = SessionVerifier(b's' * 32, now=self.clock,
                                        max_lifetime=3600, revocations=self.store)

    def test_device_token_is_rejected_after_device_revocation(self):
        token = self.verifier.issue('owner-1', ['owner'], ttl=600, device='device-1')
        self.assertEqual('owner-1', self.verifier.authenticate_owner(token))
        self.assertEqual('device-1', self.verifier.device_of(token))
        self.store.revoke_device('device-1')
        self.assertIsNone(self.verifier.authenticate_owner(token))
        self.assertIsNone(self.verifier.device_of(token))

    def test_token_revocation_rejects_only_that_token(self):
        first = self.verifier.issue('owner-1', ['owner'], ttl=600, device='device-1')
        second = self.verifier.issue('owner-1', ['owner'], ttl=900, device='device-1')
        self.assertNotEqual(self.verifier.token_id(first), self.verifier.token_id(second))
        self.store.revoke_token(self.verifier.token_id(first), 1600)
        self.assertIsNone(self.verifier.authenticate_owner(first))
        self.assertEqual('owner-1', self.verifier.authenticate_owner(second))

    def test_legacy_v1_token_still_verifies(self):
        token = self.verifier.issue('owner-1', ['owner'], ttl=600)
        self.assertEqual('owner-1', self.verifier.authenticate_owner(token))
        self.assertIsNone(self.verifier.device_of(token))

    def test_invalid_device_is_rejected_at_issue(self):
        for device in ('', 'bad device', 'x' * 65, 'a/b', 'a.b'):
            with self.assertRaises(ValueError):
                self.verifier.issue('owner-1', ['owner'], ttl=600, device=device)


class RevocationApiTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.clock = FakeClock()
        self.store = SessionRevocations(str(Path(folder.name) / 'db.sqlite3'),
                                        clock=self.clock)
        self.verifier = SessionVerifier(b's' * 32, now=self.clock,
                                        max_lifetime=3600, revocations=self.store)
        self.owner = self.verifier.issue('owner-1', ['owner'], ttl=600, device='device-1')
        self.app = with_session_revocation(
            lambda env, start: self._fallback(env, start),
            authorize=lambda token: 'owner-1' if self.verifier.authenticate_owner(token) else None,
            revocations=self.store, verifier=self.verifier)

    @staticmethod
    def _fallback(env, start):
        start('404 Not Found', [('Content-Type', 'application/json')])
        return [b'{"error":"not_found"}']

    def request(self, path, payload=None, token=None):
        env = {}
        setup_testing_defaults(env)
        body = json.dumps(payload).encode() if payload is not None else b''
        env.update(PATH_INFO=path, REQUEST_METHOD='POST' if payload is not None else 'GET',
                   CONTENT_TYPE='application/json; charset=utf-8', CONTENT_LENGTH=str(len(body)))
        env['wsgi.input'] = io.BytesIO(body)
        if token is not None:
            env['HTTP_AUTHORIZATION'] = 'Bearer ' + token
        env['QUERY_STRING'] = ''
        result = []

        def start(status, headers, exc_info=None):
            result.append((int(status.split()[0]), dict(headers)))
            return lambda _: None

        response = validator(self.app)(env, start)
        try:
            content = b''.join(response)
        finally:
            response.close()
        return result[0][0], result[0][1], content

    def test_revoke_device_requires_owner_session(self):
        code, _, _ = self.request('/v1/owner/sessions/revoke', {'device': 'device-1'})
        self.assertEqual(401, code)
        code, _, _ = self.request('/v1/owner/sessions/revoke', {'device': 'device-1'},
                                  token='not-a-token')
        self.assertEqual(401, code)

    def test_revoke_device_then_token_is_rejected(self):
        code, _, body = self.request('/v1/owner/sessions/revoke', {'device': 'device-1'},
                                     token=self.owner)
        self.assertEqual(200, code)
        self.assertEqual({'revoked': 'device'}, json.loads(body))
        self.assertIsNone(self.verifier.authenticate_owner(self.owner))

    def test_revoke_token_does_not_echo_token(self):
        code, _, body = self.request('/v1/owner/sessions/revoke', {'token': self.owner},
                                     token=self.owner)
        self.assertEqual(200, code)
        self.assertEqual({'revoked': 'token'}, json.loads(body))
        self.assertNotIn(self.owner.encode(), body)

    def test_revoked_list_returns_devices_only(self):
        self.store.revoke_device('device-2')
        code, _, body = self.request('/v1/owner/sessions/revoked', token=self.owner)
        self.assertEqual(200, code)
        payload = json.loads(body)
        self.assertEqual('device-2', payload['devices'][0]['device'])
        self.assertNotIn('token', body.decode().lower())

    def test_invalid_payloads_are_rejected(self):
        for payload in ({}, {'device': 'bad device'}, {'device': 'a', 'token': 'b'},
                        {'token': ''}, {'token': 'not-a-token'}):
            with self.subTest(payload=payload):
                code, _, _ = self.request('/v1/owner/sessions/revoke', payload, token=self.owner)
                self.assertEqual(400, code)

    def test_wrong_method_is_rejected(self):
        code, headers, _ = self.request('/v1/owner/sessions/revoked', token=self.owner)
        self.assertEqual(200, code)
        code, _, _ = self.request('/v1/owner/sessions/revoke', token=self.owner)
        self.assertEqual(405, code)


if __name__ == '__main__':
    unittest.main()
