"""Adapter universal owner-only: Claude (Anthropic) dan Gemini (Google).

Dipakai sebagai fallback eksplisit di OwnerModels; kredensial hanya di server.
"""
from contextlib import closing, contextmanager
from http.client import HTTPSConnection
import json
from time import monotonic

from .dev_access import ProviderRateLimited, _valid_model
from .jobs import ProviderUnavailable
from .validation import strict_json


class _Base:
    HOST = ''
    def __init__(self, api_key, approved, *, connect=HTTPSConnection, deadline=240):
        if (not isinstance(api_key, str) or not 1 <= len(api_key) <= 4096
                or not api_key.isascii() or not api_key.isprintable() or ' ' in api_key):
            raise ValueError('Invalid provider credential')
        if (not isinstance(approved, (list, tuple, set, frozenset)) or not approved
                or not all(_valid_model(m) for m in approved)):
            raise ValueError('An approved model catalog is required')
        if type(deadline) is not int or not 30 <= deadline <= 900:
            raise ValueError('Invalid provider deadline')
        self._key = api_key
        self._approved = frozenset(approved)
        self._connect = connect
        self._deadline = deadline

    def _headers(self):
        raise NotImplementedError

    @contextmanager
    def _open(self, method, path, payload=None):
        media = 'application/json' if payload is None else 'text/event-stream'
        headers = {'Accept': media, 'Accept-Encoding': 'identity', 'Connection': 'close'}
        headers.update(self._headers())
        body = None
        if payload is not None:
            headers['Content-Type'] = 'application/json; charset=utf-8'
            body = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        try:
            with closing(self._connect(self.HOST, timeout=20)) as connection:
                connection.request(method, path, body=body, headers=headers)
                sock = getattr(connection, 'sock', None)
                if payload is not None and sock is not None:
                    sock.settimeout(min(90, self._deadline))
                with closing(connection.getresponse()) as response:
                    if response.status == 429:
                        raise ProviderRateLimited
                    actual = response.getheader('Content-Type', '').split(';', 1)[0].strip().lower()
                    if response.status != 200 or actual != media:
                        raise ProviderUnavailable
                    yield response
        except (ProviderRateLimited, ProviderUnavailable):
            raise
        except Exception:
            raise ProviderUnavailable from None

    @staticmethod
    def _sse(response, deadline):
        """Yield payload string data SSE until EOF or deadline."""
        data = []
        while True:
            if monotonic() >= deadline:
                raise ProviderUnavailable
            line = response.readline(256 * 1024 + 1)
            if not line or len(line) > 256 * 1024:
                if data:
                    yield '\n'.join(data)
                return
            line = line.rstrip(b'\r\n')
            if not line:
                if data:
                    yield '\n'.join(data)
                    data = []
                continue
            field, _, value = line.partition(b':')
            if value.startswith(b' '):
                value = value[1:]
            if field == b'event' and value == b'error':
                raise ProviderUnavailable
            if field == b'data':
                data.append(value.decode('utf-8'))

    def active_models(self):
        raise NotImplementedError

    def stream(self, model, messages, tools=None, tool_sink=None):
        raise NotImplementedError

    def generate(self, model, messages, tools=None, tool_sink=None):
        try:
            return ''.join(self.stream(model, messages, tools=tools, tool_sink=tool_sink))
        except ProviderRateLimited:
            raise ProviderUnavailable from None


class ClaudeProvider(_Base):
    """Anthropic Claude Messages API (streaming SSE)."""
    HOST = 'api.anthropic.com'
    def _headers(self):
        return {'x-api-key': self._key, 'anthropic-version': '2023-06-01'}

    def active_models(self):
        with self._open('GET', '/v1/models') as response:
            raw = response.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise ProviderUnavailable
            payload = strict_json(raw)
            rows = payload.get('data') if isinstance(payload, dict) else None
            if not isinstance(rows, list):
                raise ProviderUnavailable
            ids = set()
            for row in rows:
                name = row.get('id') if isinstance(row, dict) else None
                if not isinstance(name, str) or not _valid_model(name):
                    raise ProviderUnavailable
                ids.add(name)
            return frozenset(self._approved.intersection(ids))

    def stream(self, model, messages, tools=None, tool_sink=None):
        if model not in self._approved:
            raise PermissionError('Model not approved')
        if tools is not None:
            raise ProviderUnavailable
        system = '\n'.join(m['content'] for m in messages if m.get('role') == 'system')
        chat = [{'role': 'user' if m.get('role') != 'assistant' else 'assistant',
                 'content': m.get('content', '')} for m in messages if m.get('role') != 'system']
        payload = {'model': model, 'max_tokens': 4096, 'stream': True, 'messages': chat}
        if system:
            payload['system'] = system
        deadline = monotonic() + self._deadline
        with self._open('POST', '/v1/messages', payload) as response:
            usage = None
            done = False
            for raw in self._sse(response, deadline):
                tile = strict_json(raw)
                if not isinstance(tile, dict):
                    raise ProviderUnavailable
                kind = tile.get('type')
                if kind == 'error':
                    raise ProviderUnavailable
                if kind == 'content_block_delta':
                    delta = tile.get('delta') or {}
                    if delta.get('type') == 'text_delta' and delta.get('text'):
                        yield delta['text']
                elif kind == 'message_delta':
                    info = tile.get('usage') or {}
                    count = info.get('output_tokens')
                    if type(count) is int and 0 < count <= 10_000_000:
                        usage = count
                elif kind == 'message_stop':
                    done = True
                    return usage
            if not done:
                raise ProviderUnavailable


class GeminiProvider(_Base):
    """Google Gemini generateContent (streaming SSE)."""
    HOST = 'generativelanguage.googleapis.com'
    def _headers(self):
        return {'x-goog-api-key': self._key}

    def active_models(self):
        with self._open('GET', '/v1beta/models') as response:
            raw = response.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise ProviderUnavailable
            payload = strict_json(raw)
            rows = payload.get('models') if isinstance(payload, dict) else None
            if not isinstance(rows, list):
                raise ProviderUnavailable
            ids = set()
            for row in rows:
                name = row.get('name') if isinstance(row, dict) else None
                if not isinstance(name, str) or not name.startswith('models/'):
                    raise ProviderUnavailable
                short = name[len('models/'):]
                if not _valid_model(short):
                    raise ProviderUnavailable
                ids.add(short)
            return frozenset(self._approved.intersection(ids))

    def stream(self, model, messages, tools=None, tool_sink=None):
        if model not in self._approved:
            raise PermissionError('Model not approved')
        if tools is not None:
            raise ProviderUnavailable
        system = '\n'.join(m['content'] for m in messages if m.get('role') == 'system')
        contents = []
        for m in messages:
            if m.get('role') == 'system':
                continue
            role = 'model' if m.get('role') == 'assistant' else 'user'
            contents.append({'role': role, 'parts': [{'text': m.get('content', '')}]})
        payload = {'contents': contents, 'generationConfig': {'maxOutputTokens': 4096}}
        if system:
            payload['systemInstruction'] = {'parts': [{'text': system}]}
        path = '/v1beta/models/' + model + ':streamGenerateContent?alt=sse'
        deadline = monotonic() + self._deadline
        with self._open('POST', path, payload) as response:
            done = False
            for raw in self._sse(response, deadline):
                tile = strict_json(raw)
                if not isinstance(tile, dict):
                    raise ProviderUnavailable
                if tile.get('error'):
                    raise ProviderUnavailable
                candidates = tile.get('candidates') or []
                if candidates:
                    cand = candidates[0] or {}
                    parts = ((cand.get('content') or {}).get('parts') or [])
                    for part in parts:
                        text = part.get('text')
                        if isinstance(text, str) and text:
                            yield text
                    if cand.get('finishReason'):
                        done = True
            if not done:
                raise ProviderUnavailable
