import json
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from gateway.jobs import ProviderUnavailable
from gateway.runtime import create_runtime

MODEL = 'local/qwen2.5-coder-14b-instruct'


def request(runtime, route, token='', data=None):
    raw = b'' if data is None else json.dumps(data).encode()
    env = {'PATH_INFO': route, 'REQUEST_METHOD': 'GET' if data is None else 'POST',
           'CONTENT_TYPE': 'application/json', 'CONTENT_LENGTH': str(len(raw)),
           'HTTP_AUTHORIZATION': 'Bearer ' + token, 'wsgi.input': BytesIO(raw)}
    status = []
    body = b''.join(runtime.application(env, lambda line, _: status.append(int(line[:3]))))
    return status[0], body


def submission():
    return {'model': MODEL, 'messages': [{'role': 'user', 'content': 'synthetic fixture'}]}


class ProviderRuntimeTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.env = {'NEXA_OWNER_SUBJECT': 'owner', 'NEXA_SESSION_SECRET': 'fixture-only-' * 4,
                    'NEXA_JOBS_DB': str(Path(root) / 'jobs.db'),
                    'NEXA_LOCAL_PROVIDER_URL': 'http://127.0.0.1:8790', 'NEXA_LOCAL_MODELS': 'qwen2.5-coder-14b-instruct'}
        self.remote = self.enterContext(patch('gateway.runtime.Lucif'))
        self.local = self.enterContext(patch('gateway.runtime.LlamaLocalProvider')).return_value
        self.local.active_models.return_value = {'qwen2.5-coder-14b-instruct'}

    def test_local_only_works_without_remote_credentials(self):
        env = {**self.env, 'NEXA_REMOTE_PROVIDER': 'off'}
        runtime = create_runtime(env)
        token = runtime.verifier.issue('owner', ['owner'], ttl=60)
        self.assertEqual(401, request(runtime, '/v1/models')[0])
        self.local.active_models.assert_not_called()
        code, payload = request(runtime, '/v1/models', token)
        self.assertEqual((200, [{'id': MODEL}]), (code, json.loads(payload)['data']))
        self.local.stream.return_value = iter(['fixture response'])
        code, payload = request(runtime, '/v1/chat/completions', token, {**submission(), 'stream': True})
        self.assertEqual(200, code)
        self.assertTrue(payload.endswith(b'data: [DONE]\n\n'))
        self.local.stream.assert_called_once_with('qwen2.5-coder-14b-instruct', submission()['messages'])
        job = {**submission(), 'id': str(uuid4())}
        self.assertEqual(202, request(runtime, '/v1/chat/jobs', token, job)[0])
        self.local.generate.return_value = 'stored result'
        self.assertTrue(create_runtime(env).run_one())
        code, payload = request(runtime, '/v1/chat/jobs/' + job['id'], token)
        self.assertEqual((200, 'stored result'), (code, json.loads(payload)['result']))
        self.local.generate.assert_called_once_with('qwen2.5-coder-14b-instruct', submission()['messages'])
        self.assertEqual(404, request(runtime, '/v1/public/models', token)[0])
        self.remote.assert_not_called()

    def test_public_catalog_never_calls_the_local_daemon(self):
        self.remote.return_value.active_models.return_value = {'remote-a'}
        runtime = create_runtime({**self.env, 'LUCIF_API_KEY': 'fixture-only',
                                  'NEXA_APPROVED_MODELS': 'remote-a',
                                  'NEXA_OWNER_POLICY': '1', 'NEXA_PUBLIC_API': '1'})
        policy = {'models': ['remote-a'], 'subjects': ['guest'],
                  'features': {'chat': True, 'attachments': False, 'workspaces': False}}
        with self.assertRaises(ValueError):
            runtime.public_policy.save('owner', 0, policy={**policy, 'models': [MODEL]})
        runtime.public_policy.save('owner', 0, policy=policy)
        token = runtime.verifier.issue('guest', ['public:chat'], ttl=60)
        code, payload = request(runtime, '/v1/public/models', token)
        self.assertEqual((200, [{'id': 'remote-a'}]), (code, json.loads(payload)['data']))
        job = {**submission(), 'id': str(uuid4())}
        self.assertEqual(403, request(runtime, '/v1/public/chat/jobs', token, job)[0])
        self.assertFalse(runtime.gateway.allows('guest', MODEL))
        self.remote.return_value.active_models.side_effect = ProviderUnavailable
        self.assertEqual(503, request(runtime, '/v1/public/models', token)[0])
        self.local.active_models.assert_not_called()
        self.local.generate.assert_not_called()

    def test_invalid_modes_and_mixed_configuration_fail_closed(self):
        for overrides in ({'NEXA_REMOTE_PROVIDER': 'unknown'},
                          {'NEXA_REMOTE_PROVIDER': 'off', 'NEXA_OWNER_POLICY': '1'},
                          {'NEXA_REMOTE_PROVIDER': 'off', 'NEXA_OWNER_POLICY': '1', 'NEXA_PUBLIC_API': '1'},
                          {'NEXA_APPROVED_MODELS': MODEL, 'LUCIF_API_KEY': 'fixture-only'}):
            with self.subTest(overrides=overrides), self.assertRaises(RuntimeError):
                create_runtime({**self.env, **overrides})
        with self.assertRaises(RuntimeError):
            create_runtime({**self.env, 'NEXA_REMOTE_PROVIDER': 'off', 'NEXA_LOCAL_MODELS': None})
        self.remote.assert_not_called()
