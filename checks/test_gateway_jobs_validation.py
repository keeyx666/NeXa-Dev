from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from gateway.jobs import Jobs
from gateway.runtime import create_runtime
from gateway.validation import strict_json, validate_messages


class StrictJsonTests(unittest.TestCase):
    def test_duplicate_keys_constants_overflow_and_surrogates_rejected(self):
        for raw in ('{"a":1,"a":2}', '{"a":{"b":true,"b":false}}', '[NaN]',
                    '[Infinity]', '[-Infinity]', '[1e999]', '"\\ud800"', '{"\\udc00":1}',
                    '[' * 34 + '0' + ']' * 34, 'true false', '\ufeff{}'):
            with self.subTest(raw=raw[:40]), self.assertRaises(ValueError):
                strict_json(raw)
        with self.assertRaises(UnicodeError):
            strict_json(b'\xff')

    def test_valid_utf8_non_bmp_and_numbers_are_not_coerced(self):
        value = strict_json(b'{"text":"\\ud83d\\udd25","version":1,"flag":true,"ratio":1.5}')
        self.assertEqual('\U0001f525', value['text'])
        self.assertIs(type(value['version']), int)
        self.assertIs(value['flag'], True)
        self.assertEqual(1.5, value['ratio'])

    def test_utf16_limit_matches_android_not_python_codepoint_count(self):
        accepted = [{'role': 'user', 'content': '\U0001f525' * 32000}]
        self.assertIs(accepted, validate_messages(accepted))
        for text in ('\U0001f525' * 32001, 'a' * 64001, '\ud800', '\udc00'):
            with self.subTest(length=len(text)), self.assertRaises(ValueError):
                validate_messages([{'role': 'user', 'content': text}])


class BoundaryValidationTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.env = {'NEXA_OWNER_SUBJECT': 'owner', 'NEXA_SESSION_SECRET': 'fixture-' * 8,
                    'NEXA_APPROVED_MODELS': 'alpha', 'XEMARUX_API_KEY': 'fixture',
                    'NEXA_JOBS_DB': str(Path(directory) / 'jobs.db'),
                    'NEXA_OWNER_POLICY': '1', 'NEXA_PUBLIC_API': '1'}
        self.provider = self.enterContext(patch('gateway.runtime.Xemarux')).return_value
        self.provider.active_models.return_value = {'alpha'}
        self.runtime = create_runtime(self.env)
        self.owner = self.runtime.verifier.issue('owner', ['owner'], ttl=600)
        self.guest = self.runtime.verifier.issue('guest', ['public:chat'], ttl=600)
        self.runtime.public_policy.save('owner', 0, policy={'models': ['alpha'], 'subjects': ['guest'],
            'features': {'chat': True, 'attachments': False, 'workspaces': False}})

    def request(self, path, raw, token, method='POST'):
        env = {'PATH_INFO': path, 'REQUEST_METHOD': method, 'CONTENT_TYPE': 'application/json',
               'CONTENT_LENGTH': str(len(raw)), 'wsgi.input': BytesIO(raw),
               'HTTP_AUTHORIZATION': 'Bearer ' + token}
        response = []
        body = b''.join(self.runtime.application(env, lambda s, h: response.append((s, dict(h)))))
        self.assertEqual('no-store', response[0][1]['Cache-Control'])
        return int(response[0][0].split()[0]), json.loads(body)

    def test_owner_and_public_job_duplicate_fields_have_no_side_effect(self):
        raw = json.dumps({'id': str(uuid4()), 'model': 'alpha',
                          'messages': [{'role': 'user', 'content': 'fixture'}]})
        invalid = [raw.replace('"model": "alpha"', '"model":"other","model":"alpha"'),
                   raw.replace('"content": "fixture"', '"content":"one","content":"fixture"'),
                   raw.replace('"content": "fixture"', '"content":"\\ud800"')]
        for path, token in (('/v1/chat/jobs', self.owner), ('/v1/public/chat/jobs', self.guest)):
            for text in invalid:
                with self.subTest(path=path):
                    self.assertEqual(400, self.request(path, text.encode(), token)[0])
        with closing(self.runtime.jobs.connect()) as db:
            self.assertEqual(0, db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0])
        self.provider.active_models.assert_not_called()
        self.provider.generate.assert_not_called()

    def test_duplicate_policy_flag_and_stream_field_rejected(self):
        policy = b'{"expected_revision":1,"policy":{"models":[],"subjects":[],"features":{"chat":false,"chat":true,"attachments":false,"workspaces":false}}}'
        self.assertEqual(400, self.request('/v1/owner/public-policy', policy, self.owner, 'PUT')[0])
        self.assertEqual(1, self.runtime.public_policy.current()['revision'])
        chat = b'{"model":"alpha","messages":[{"role":"user","content":"fixture"}],"stream":false,"stream":true}'
        self.assertEqual(400, self.request('/v1/chat/completions', chat, self.owner)[0])
        self.provider.stream.assert_not_called()
        self.provider.active_models.assert_not_called()

    def test_core_rejects_invalid_text_before_policy_or_insert(self):
        allows = Mock(return_value=True)
        for text in ('\ud800', '\U0001f525' * 32001):
            identifier = str(uuid4())
            with self.assertRaises(ValueError):
                self.runtime.jobs.create('owner', identifier, 'alpha', [{'role': 'user', 'content': text}], allows=allows)
            self.assertIsNone(self.runtime.jobs.get('owner', identifier))
        allows.assert_not_called()

    def test_authentication_outage_returns_redacted_503(self):
        from gateway.chat_jobs_api import make_app
        app = make_app(self.runtime.jobs, authenticate=Mock(side_effect=RuntimeError('private fixture')),
                       allows=Mock())
        result = []
        body = b''.join(app({'PATH_INFO': '/v1/chat/jobs', 'REQUEST_METHOD': 'POST',
                           'HTTP_AUTHORIZATION': 'Bearer fixture'}, lambda s, h: result.append(s)))
        self.assertEqual('503 Service Unavailable', result[0])
        self.assertEqual({'error': 'authentication_unavailable'}, json.loads(body))
