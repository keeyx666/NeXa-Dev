"""Batch 16: owner-only tool discovery routes wired into the gateway runtime."""
from __future__ import annotations

import tempfile
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gateway.runtime import create_runtime


class _Provider:
    def active_models(self):
        return frozenset({'model-a'})

    def stream(self, model, messages):
        yield 'ok'

    def generate(self, model, messages):
        return 'ok'


class ToolsRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.env = {'NEXA_OWNER_SUBJECT': 'owner', 'NEXA_SESSION_SECRET': 'fixture-secret-' * 3,
                    'NEXA_LOCAL_PROVIDER_URL': 'http://127.0.0.1:8080', 'NEXA_LOCAL_MODELS': 'llama-3',
                    'NEXA_JOBS_DB': str(self.root / 'jobs.db'), 'NEXA_TOOLS': '1',
                    'NEXA_REMOTE_PROVIDER': 'off'}
        self.runtime = create_runtime(self.env)
        self.token = self.runtime.verifier.issue('owner', ['owner'], ttl=600)

    def request(self, path='/v1/owner/tools', method='GET', token=None):
        env = {'PATH_INFO': path, 'REQUEST_METHOD': method,
               'HTTP_AUTHORIZATION': 'Bearer ' + (self.token if token is None else token)}
        head = []
        reply = b''.join(self.runtime.application(env, lambda s, h: head.extend((s, dict(h)))))
        return int(head[0].split()[0]), json.loads(reply) if reply else None

    def test_discovery_requires_owner_session(self):
        status, payload = self.request(token='')
        self.assertEqual(401, status)
        status, payload = self.request(token=self.runtime.verifier.issue('guest', ['owner'], ttl=600))
        self.assertEqual(401, status)
        status, payload = self.request(token=self.runtime.verifier.issue('owner', ['public:chat'], ttl=600))
        self.assertEqual(401, status)

    def test_discovery_reports_registry_fingerprint(self):
        status, payload = self.request()
        self.assertEqual(200, status)
        self.assertIn('fingerprint', payload)
        self.assertIn('stats', payload)
        self.assertEqual('disabled', payload['stats']['execution'])
        self.assertTrue(payload['tools'])
        self.assertTrue(all(not tool['executable'] for tool in payload['tools']))

    def test_health_route(self):
        status, payload = self.request('/v1/owner/tools/health')
        self.assertEqual(200, status)

    def test_call_route_rejected(self):
        status, payload = self.request('/v1/owner/tools/call', method='POST')
        self.assertEqual((403, 'tool_execution_disabled'), (status, payload['error']))

    def test_unknown_and_mutating_routes_rejected(self):
        self.assertEqual(404, self.request('/v1/owner/tools/missing')[0])
        self.assertEqual(405, self.request(method='POST')[0])
        self.assertEqual(403, self.request('/v1/owner/tools/call', method='POST')[0])
        self.assertEqual(401, self.request('/v1/owner/tools/call', method='POST', token='')[0])

    def test_invalid_flag_fails_closed(self):
        with self.assertRaises(RuntimeError):
            create_runtime(dict(self.env, NEXA_TOOLS='yes'))

    def test_disabled_by_default(self):
        env = dict(self.env, NEXA_TOOLS='0')
        runtime = create_runtime(env)
        head = []
        env2 = {'PATH_INFO': '/v1/owner/tools', 'REQUEST_METHOD': 'GET',
                'HTTP_AUTHORIZATION': 'Bearer ' + runtime.verifier.issue('owner', ['owner'], ttl=600)}
        b''.join(runtime.application(env2, lambda s, h: head.extend((s, dict(h)))))
        self.assertEqual(404, int(head[0].split()[0]))


if __name__ == '__main__':
    unittest.main()

class ScopedRuntimeTests(unittest.TestCase):
    def setUp(self):
        # Reuse fixture setup without inheriting disabled-tool expectations.
        ToolsRuntimeTests.setUp(self)
        self.env.update({'NEXA_CONTROL_MODULES': '1', 'NEXA_TOOL_ALLOWLIST': 'workspace_file_read',
                         'NEXA_TOOL_WORKSPACE_ROOT': str(self.root)})
        self.runtime = create_runtime(self.env)
        self.token = self.runtime.verifier.issue('owner', ['owner'], ttl=600)

    def request(self, path='/v1/owner/tools', method='GET', token=None, body=None, origin=None):
        import io
        env = {'PATH_INFO': path, 'REQUEST_METHOD': method,
               'HTTP_AUTHORIZATION': 'Bearer ' + (self.token if token is None else token)}
        if origin is not None:
            env['HTTP_ORIGIN'] = origin
        if body is not None:
            raw = json.dumps(body).encode()
            env.update({'CONTENT_TYPE': 'application/json', 'CONTENT_LENGTH': str(len(raw)),
                        'wsgi.input': io.BytesIO(raw)})
        head = []
        reply = b''.join(self.runtime.application(env, lambda s, h: head.extend((s, dict(h)))))
        return int(head[0].split()[0]), json.loads(reply) if reply else None

    def test_discovery_reports_only_one_executable_read(self):
        _, payload = self.request()
        enabled = [item['name'] for item in payload['tools'] if item['executable']]
        self.assertEqual(['workspace_file_read'], enabled)
        self.assertEqual('scoped_read_only', payload['stats']['execution'])

    def test_explicit_call_and_origin_are_scoped(self):
        (self.root / 'public.txt').write_text('untrusted data', encoding='utf8')
        request = {'name': 'workspace_file_read', 'arguments': {'path': 'public.txt'},
                   'scope': 'workspace:dev'}
        route = '/v1/owner/tools/call'
        self.assertEqual(403, self.request(route, 'POST', body=request)[0])
        self.runtime.permissions.grant('owner', 'read', 'workspace:dev', granted_by='owner')
        self.assertEqual('untrusted data', self.request(route, 'POST', body=request)[1]['content'])
        self.assertEqual(403, self.request(route, 'POST', body=request, origin='https://evil.test')[0])
        self.assertEqual(401, self.request(route, 'POST', token='', body=request)[0])
        self.assertEqual(403, self.request(route, 'POST', body=dict(request, scope='workspace:other'))[0])
        self.assertEqual(403, self.request(route, 'POST', body=dict(request, name='terminal_sandbox'))[0])

    def test_invalid_config_refuses_to_start(self):
        for overrides in ({'NEXA_TOOL_ALLOWLIST': 'terminal_sandbox'},
                          {'NEXA_TOOL_TIMEOUT': '0'},
                          {'NEXA_CONTROL_MODULES': '0'},
                          {'NEXA_TOOL_WORKSPACE_ROOT': '/no/such/project'},
                          {'NEXA_TOOL_ALLOWLIST': 'workspace_file_read,workspace_file_read'}):
            with self.subTest(overrides=overrides), self.assertRaises((RuntimeError, ValueError)):
                create_runtime(dict(self.env, **overrides))
