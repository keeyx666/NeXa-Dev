from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gateway.mcp import PATH, VERSION
from gateway.runtime import create_runtime


class McpTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.env = {'NEXA_OWNER_SUBJECT': 'owner', 'NEXA_SESSION_SECRET': 'fixture-secret-' * 3,
                    'NEXA_APPROVED_MODELS': 'alpha', 'XEMARUX_API_KEY': 'fixture-unused',
                    'NEXA_JOBS_DB': str(root / 'jobs.db'), 'NEXA_MCP_READONLY': '1'}
        self.provider = self.enterContext(patch('gateway.runtime.Xemarux')).return_value
        self.runtime = create_runtime(self.env)
        self.token = self.runtime.verifier.issue('owner', ['owner'], ttl=600)

    def request(self, method='tools/list', params=None, *, token=None, raw=None, extra=None, runtime=None):
        payload = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}
        body = json.dumps(payload).encode() if raw is None else raw
        env = {'PATH_INFO': PATH, 'REQUEST_METHOD': 'POST', 'CONTENT_TYPE': 'application/json',
               'CONTENT_LENGTH': str(len(body)), 'wsgi.input': BytesIO(body),
               'HTTP_AUTHORIZATION': 'Bearer ' + (self.token if token is None else token), **(extra or {})}
        head = []
        reply = b''.join((runtime or self.runtime).application(env, lambda s, h: head.extend((s, dict(h)))))
        self.assertEqual('no-store', head[1]['Cache-Control'])
        return int(head[0].split()[0]), json.loads(reply) if reply else None

    def test_default_off_and_identity_isolation(self):
        self.assertEqual(404, self.request(runtime=create_runtime({**self.env, 'NEXA_MCP_READONLY': '0'}))[0])
        for token in ('', 'invalid', self.runtime.verifier.issue('guest', ['owner'], ttl=600),
                      self.runtime.verifier.issue('owner', ['public:chat'], ttl=600)):
            self.assertEqual(401, self.request(token=token)[0])
        with self.assertRaisesRegex(RuntimeError, 'NEXA_MCP_READONLY'):
            create_runtime({**self.env, 'NEXA_MCP_READONLY': 'yes'})
        self.provider.active_models.assert_not_called()

    def test_initialize_list_and_only_two_readonly_tools(self):
        code, reply = self.request('initialize', {'protocolVersion': VERSION, 'capabilities': {}, 'clientInfo': {'name': 'fixture', 'version': '1'}})
        self.assertEqual(200, code)
        self.assertEqual(VERSION, reply['result']['protocolVersion'])
        tools = self.request()[1]['result']['tools']
        self.assertEqual({'nexa_capabilities', 'nexa_policy_revision'}, {tool['name'] for tool in tools})
        self.assertTrue(all(tool['annotations']['readOnlyHint'] for tool in tools))
        for name in ('nexa_capabilities', 'nexa_policy_revision'):
            code, reply = self.request('tools/call', {'name': name, 'arguments': {}})
            self.assertEqual(200, code)
            self.assertFalse(reply['result']['isError'])
            self.assertNotIn(self.env['NEXA_SESSION_SECRET'], str(reply))
            self.assertNotIn('fixture-unused', str(reply))
        self.provider.generate.assert_not_called()
        self.provider.stream.assert_not_called()
        self.provider.active_models.assert_not_called()
        self.assertEqual({}, self.request('ping')[1]['result'])

    def test_origin_transport_envelope_and_size_fail_closed(self):
        for extra, status in (({'HTTP_ORIGIN': 'https://untrusted.invalid'}, 403),
                              ({'REQUEST_METHOD': 'GET'}, 405), ({'CONTENT_TYPE': 'text/plain'}, 415),
                              ({'HTTP_MCP_PROTOCOL_VERSION': 'unsupported'}, 400),
                              ({'CONTENT_LENGTH': '999999'}, 413)):
            self.assertEqual(status, self.request(extra=extra)[0])
        for body in (b'[]', b'{', b'{"jsonrpc":"2.0","id":1,"id":2,"method":"ping"}',
                     b'{"jsonrpc":"2.0","id":true,"method":"ping"}'):
            self.assertEqual(-32600, self.request(raw=body)[1]['error']['code'])

    def test_no_unknown_tools_arbitrary_url_or_write_execution(self):
        for params in ({'name': 'shell_exec', 'arguments': {}},
                       {'name': 'nexa_capabilities', 'arguments': {'url': 'http://127.0.0.1/private'}},
                       {'name': 'nexa_policy_revision', 'arguments': {'revision': 0}}):
            self.assertIn('error', self.request('tools/call', params)[1])
        self.assertIn('error', self.request('resources/read', {'uri': 'file:///private'})[1])
        self.assertEqual(202, self.request(raw=b'{"jsonrpc":"2.0","method":"notifications/initialized"}')[0])
        self.provider.generate.assert_not_called()
