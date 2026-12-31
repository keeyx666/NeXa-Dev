import json
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from gateway.public_policy import ROOT
from gateway.runtime import create_runtime


class OwnerPolicyTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.env = {'NEXA_OWNER_SUBJECT': 'operator', 'NEXA_SESSION_SECRET': secrets.token_hex(32),
                    'NEXA_APPROVED_MODELS': 'alpha,beta', 'XEMARUX_API_KEY': 'fixture-only',
                    'NEXA_JOBS_DB': str(Path(directory.name) / 'test.db'), 'NEXA_OWNER_POLICY': '1'}
        provider = patch('gateway.runtime.Xemarux')
        self.adapter = provider.start().return_value
        self.addCleanup(provider.stop)
        self.runtime = create_runtime(self.env)
        self.token = self.runtime.verifier.issue('operator', ['owner'], ttl=600)
        self.policy = {'models': ['beta', 'alpha'], 'subjects': ['guest'],
                       'features': {'chat': True, 'attachments': False, 'workspaces': False}}

    def call(self, method='GET', suffix='', data=None, token=None, runtime=None, query='', media='application/json'):
        raw = json.dumps(data).encode() if data is not None else b''
        env = {'PATH_INFO': ROOT + suffix, 'REQUEST_METHOD': method, 'QUERY_STRING': query,
               'CONTENT_TYPE': media, 'CONTENT_LENGTH': str(len(raw)), 'wsgi.input': BytesIO(raw),
               'HTTP_AUTHORIZATION': 'Bearer ' + (self.token if token is None else token)}
        head = []
        body = b''.join((runtime or self.runtime).application(env, lambda s, h: head.extend((s, dict(h)))))
        self.assertEqual('no-store', head[1]['Cache-Control'])
        return int(head[0].split()[0]), json.loads(body)

    def put(self, base, **changes):
        return self.call('PUT', data={'expected_revision': base, 'policy': {**self.policy, **changes}})

    def rollback(self, base, target):
        return self.call('POST', '/rollback', {'expected_revision': base, 'target_revision': target})

    def test_opt_in_and_identity(self):
        env = self.env.copy()
        del env['NEXA_OWNER_POLICY']
        self.assertEqual(404, self.call(runtime=create_runtime(env))[0])
        with self.assertRaisesRegex(RuntimeError, 'NEXA_OWNER_POLICY'):
            create_runtime({**env, 'NEXA_OWNER_POLICY': 'yes'})
        issue = self.runtime.verifier.issue
        for token in ('', 'invalid', issue('other', ['owner'], ttl=600), issue('operator', ['chat'], ttl=600)):
            for method, suffix in [('GET', ''), ('PUT', ''), ('GET', '/audit'), ('POST', '/rollback')]:
                self.assertEqual(401, self.call(method, suffix, {}, token=token)[0])
        self.assertEqual(0, self.call()[1]['revision'])
        self.assertEqual([], self.call(suffix='/audit')[1]['events'])
        self.adapter.active_models.assert_not_called()

    def test_rollback_audit_and_stale_writes(self):
        initial = self.call()[1]
        self.assertEqual(0, initial['revision'])
        self.assertFalse(any(initial['policy']['features'].values()))
        status, first = self.put(0)
        self.assertEqual((200, 1, ['alpha', 'beta']), (status, first['revision'], first['policy']['models']))
        self.assertEqual((200, first), self.call(runtime=create_runtime(self.env)))
        self.assertEqual(409, self.put(0)[0])
        self.assertEqual(200, self.put(1, subjects=[])[0])
        self.assertEqual(409, self.rollback(1, 0)[0])
        self.assertEqual((200, {**first, 'revision': 3}), self.rollback(2, 1))
        self.assertEqual((200, {**initial, 'revision': 4}), self.rollback(3, 0))
        events = self.call(suffix='/audit')[1]['events']
        self.assertEqual([(4, 'rollback', 0), (3, 'rollback', 1), (2, 'update', None), (1, 'update', None)],
                         [(e['revision'], e['action'], e['restored_from']) for e in events])
        for event in events:
            self.assertEqual('operator', event['actor'])
            self.assertNotIn('policy', event)
        self.assertEqual(400, self.call(suffix='/audit', query='before=-2')[0])

    def test_invalid_changes_never_create_a_revision(self):
        for change in ({'models': ['denied']}, {'subjects': ['x', 'x']}, {'subjects': [' ']},
                       {'features': {**self.policy['features'], 'chat': 1}}, {'actor': 'other'}):
            self.assertEqual(400, self.put(0, **change)[0])
        self.assertEqual(400, self.put(False)[0])
        self.assertEqual(400, self.rollback(0, 0)[0])
        self.assertEqual(415, self.call('PUT', data={}, media='text/plain')[0])
        self.assertEqual(413, self.call('PUT', data={'x': 'z' * 131072})[0])
        self.assertEqual(405, self.call('DELETE')[0])
        self.assertEqual(0, self.call()[1]['revision'])

    def test_concurrent_edit_and_revoked_model(self):
        gate = Barrier(2, timeout=5)
        def update(i):
            gate.wait()
            return self.put(0, subjects=[str(i)])[0]
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual([200, 409], sorted(pool.map(update, range(2))))
        self.assertEqual(200, self.put(1, models=['alpha'])[0])
        limited = create_runtime({**self.env, 'NEXA_APPROVED_MODELS': 'alpha'})
        self.assertEqual(400, self.call('POST', '/rollback', {'expected_revision': 2, 'target_revision': 1}, runtime=limited)[0])
        self.assertEqual(2, self.call()[1]['revision'])
        self.adapter.generate.assert_not_called()
        self.adapter.stream.assert_not_called()

    def test_audit_cursor_is_exclusive(self):
        for base in range(51):
            self.assertEqual(200, self.put(base)[0])
        page = self.call(suffix='/audit')[1]
        self.assertEqual(50, len(page['events']))
        self.assertEqual(2, page['next_before'])
        last = self.call(suffix='/audit', query='before=2')[1]
        self.assertEqual([1], [e['revision'] for e in last['events']])
        self.assertIsNone(last['next_before'])
