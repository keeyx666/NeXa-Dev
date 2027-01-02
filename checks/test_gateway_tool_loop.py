"""End-to-end: chat -> gateway -> tool -> result back to the model -> answer."""
from __future__ import annotations

import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from gateway.runtime import create_runtime
from gateway.universal import FLAGSHIP_MODEL


class _FakeAdapter:
    """Scripted OpenAI-compatible adapter: one step per upstream request."""

    SUPPORTS_TOOLS = True

    def __init__(self, steps):
        self.steps = list(steps)
        self.requests = []

    def active_models(self):
        return frozenset({'model-a'})

    def stream(self, model, messages, tools=None, tool_sink=None):
        # Snapshot: the gateway keeps appending to the same conversation list.
        self.requests.append({'messages': json.loads(json.dumps(messages)), 'tools': tools})
        step = self.steps.pop(0)
        yield from step(messages, tools, tool_sink)

    def generate(self, model, messages, tools=None, tool_sink=None):
        return ''.join(self.stream(model, messages, tools=tools, tool_sink=tool_sink))


def _tool_call(name, arguments, call_id='call_1'):
    def step(messages, tools, sink):
        sink.add([{'index': 0, 'id': call_id,
                   'function': {'name': name, 'arguments': json.dumps(arguments)}}])
        return iter(())
    return step


def _text(value):
    def step(messages, tools, sink):
        yield value
    return step


class ToolLoopTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        (self.root / 'docs').mkdir()
        (self.root / 'docs' / 'note.txt').write_text('isi catatan proyek', encoding='utf-8')
        skills = self.root / '.agents' / 'skills' / 'contoh'
        skills.mkdir(parents=True)
        (skills / 'SKILL.md').write_text(
            '---\nname: contoh\ndescription: Skill contoh untuk uji.\n---\n\n# contoh\n\nLangkah satu.\n',
            encoding='utf-8')
        self.env = {
            'NEXA_OWNER_SUBJECT': 'owner', 'NEXA_SESSION_SECRET': 'fixture-secret-' * 3,
            'LUCIF_API_KEY': 'fixture-key', 'NEXA_APPROVED_MODELS': 'model-a',
            'NEXA_JOBS_DB': str(self.root / 'jobs.db'),
            'NEXA_TOOLS': '1', 'NEXA_CONTROL_MODULES': '1',
            'NEXA_TOOL_ALLOWLIST': 'workspace_file_read,skill_list,skill_read',
            'NEXA_TOOL_WORKSPACE_ROOT': str(self.root),
            'NEXA_TOOL_SKILLS_ROOT': str(self.root / '.agents' / 'skills'),
        }

    def runtime(self, adapter, env=None):
        with patch('gateway.runtime.Lucif', lambda *a, **k: adapter):
            return create_runtime(dict(self.env, **(env or {})))

    def chat(self, runtime, token, payload=None):
        raw = json.dumps(payload or {'model': 'model-a', 'stream': True,
                                     'messages': [{'role': 'user', 'content': 'baca catatan'}]}).encode()
        env = {'PATH_INFO': '/v1/chat/completions', 'REQUEST_METHOD': 'POST',
               'CONTENT_TYPE': 'application/json', 'CONTENT_LENGTH': str(len(raw)),
               'HTTP_AUTHORIZATION': 'Bearer ' + token, 'wsgi.input': io.BytesIO(raw)}
        head = []
        body = b''.join(runtime.application(env, lambda s, h: head.extend((s, dict(h)))))
        return int(head[0].split()[0]), body.decode('utf-8')

    def test_chat_runs_file_tool_and_returns_result_to_model(self):
        adapter = _FakeAdapter([_tool_call('workspace_file_read', {'path': 'docs/note.txt'}),
                                _text('Isinya: isi catatan proyek')])
        runtime = self.runtime(adapter)
        runtime.permissions.grant('owner', 'read', 'workspace:dev', granted_by='owner')
        token = runtime.verifier.issue('owner', ['owner'], ttl=600)
        status, body = self.chat(runtime, token)
        self.assertEqual(200, status)
        self.assertIn('Isinya: isi catatan proyek', body)
        self.assertEqual(2, len(adapter.requests))
        first, second = adapter.requests
        self.assertEqual(['skill_list', 'skill_read', 'workspace_file_read'],
                         [t['function']['name'] for t in first['tools']])
        self.assertTrue(all(t['type'] == 'function' for t in first['tools']))
        tool_message = second['messages'][-1]
        self.assertEqual('tool', tool_message['role'])
        self.assertIn('isi catatan proyek', tool_message['content'])
        self.assertTrue(json.loads(tool_message['content'])['untrusted'])

    def test_skill_tools_run_without_owner_grant(self):
        adapter = _FakeAdapter([_tool_call('skill_list', {}),
                                _tool_call('skill_read', {'name': 'contoh'}, 'call_2'),
                                _text('Skill contoh sudah dibaca.')])
        runtime = self.runtime(adapter)
        token = runtime.verifier.issue('owner', ['owner'], ttl=600)
        status, body = self.chat(runtime, token)
        self.assertEqual(200, status)
        self.assertIn('Skill contoh sudah dibaca.', body)
        self.assertEqual(3, len(adapter.requests))
        listed = json.loads(adapter.requests[1]['messages'][-1]['content'])
        self.assertEqual(['contoh'], [item['name'] for item in listed['skills']])
        read = json.loads(adapter.requests[2]['messages'][-1]['content'])
        self.assertIn('Langkah satu.', read['content'])
        self.assertTrue(read['untrusted'])

    def test_denied_tool_is_reported_to_model_not_executed(self):
        adapter = _FakeAdapter([_tool_call('workspace_file_read', {'path': 'docs/note.txt'}),
                                _text('Tidak bisa membaca.')])
        runtime = self.runtime(adapter)
        token = runtime.verifier.issue('owner', ['owner'], ttl=600)
        status, body = self.chat(runtime, token)
        self.assertEqual(200, status)
        self.assertIn('Tidak bisa membaca.', body)
        denied = json.loads(adapter.requests[1]['messages'][-1]['content'])
        self.assertEqual({'error': 'tool_denied'}, denied)

    def test_unknown_tool_name_is_denied(self):
        adapter = _FakeAdapter([_tool_call('terminal_sandbox', {}), _text('Ditolak.')])
        runtime = self.runtime(adapter)
        token = runtime.verifier.issue('owner', ['owner'], ttl=600)
        status, body = self.chat(runtime, token)
        self.assertEqual(200, status)
        self.assertEqual({'error': 'tool_denied'},
                         json.loads(adapter.requests[1]['messages'][-1]['content']))

    def test_flagship_streams_text_with_owner_tools_enabled(self):
        remote = _FakeAdapter([])
        runtime = self.runtime(remote, {'NEXA_CLAUDE_API_KEY': 'fixture-key',
                                        'NEXA_CLAUDE_MODELS': 'claude-fixture'})
        token = runtime.verifier.issue('owner', ['owner'], ttl=600)
        messages = [{'role': 'user', 'content': 'halo flagship'}]
        with patch('gateway.universal.ClaudeProvider.generate', return_value='Jawaban Flagship') as member:
            status, body = self.chat(runtime, token, {'model': FLAGSHIP_MODEL, 'stream': True,
                                                     'messages': messages})
        self.assertEqual(200, status)
        self.assertIn('### Claude', body)
        self.assertIn('Jawaban Flagship', body)
        self.assertNotIn('nexa_tool', body)
        self.assertTrue(body.endswith('data: [DONE]\n\n'))
        member.assert_called_once_with('claude-fixture', messages)
        self.assertEqual([], remote.requests)

    def test_tools_are_not_advertised_when_disabled(self):
        adapter = _FakeAdapter([_text('Halo tanpa tool.')])
        runtime = self.runtime(adapter, {'NEXA_TOOLS': '0', 'NEXA_TOOL_ALLOWLIST': '',
                                         'NEXA_TOOL_WORKSPACE_ROOT': '',
                                         'NEXA_TOOL_SKILLS_ROOT': ''})
        token = runtime.verifier.issue('owner', ['owner'], ttl=600)
        status, body = self.chat(runtime, token)
        self.assertEqual(200, status)
        self.assertIn('Halo tanpa tool.', body)
        self.assertIsNone(adapter.requests[0]['tools'])

    def test_skill_root_must_be_configured_with_allowlist(self):
        with self.assertRaises(RuntimeError):
            self.runtime(_FakeAdapter([]), {'NEXA_TOOL_ALLOWLIST': ''})

    def test_tool_activity_is_streamed_to_the_client(self):
        adapter = _FakeAdapter([_tool_call('skill_list', {}), _text('Selesai.')])
        runtime = self.runtime(adapter)
        token = runtime.verifier.issue('owner', ['owner'], ttl=600)
        status, body = self.chat(runtime, token)
        self.assertEqual(200, status)
        self.assertIn('"nexa_tool":{"name":"skill_list","status":"running"}', body)
        self.assertIn('"nexa_tool":{"name":"skill_list","status":"done"}', body)
        self.assertIn('Selesai.', body)

    def test_denied_tool_activity_is_reported(self):
        adapter = _FakeAdapter([_tool_call('workspace_file_read', {'path': 'docs/note.txt'}),
                                _text('Ditolak.')])
        runtime = self.runtime(adapter)
        token = runtime.verifier.issue('owner', ['owner'], ttl=600)
        status, body = self.chat(runtime, token)
        self.assertEqual(200, status)
        self.assertIn('"status":"denied"', body)


if __name__ == '__main__':
    unittest.main()
