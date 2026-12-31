"""Owner model routing by explicit ID, with no cross-provider replay."""
from contextlib import closing, contextmanager
from http.client import HTTPConnection
import json
import re
from time import monotonic

from .dev_access import ProviderRateLimited
from .jobs import ProviderUnavailable
from .validation import strict_json, valid_model, validate_messages

LOCAL_PREFIX = 'nexa-local/'
_ENDPOINT = re.compile(r'http://127\.0\.0\.1:([1-9][0-9]{0,4})/?')
_MODEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9][A-Za-z0-9_.-]*){0,2}(?::[A-Za-z0-9][A-Za-z0-9_.-]*)?')
_EVENT_MAX = 256 * 1024


class LocalProvider:
    """Text-only Ollama adapter. The operator binds a cloud-disabled daemon to loopback."""
    def __init__(self, endpoint, models, *, connect=HTTPConnection):
        match = _ENDPOINT.fullmatch(endpoint) if isinstance(endpoint, str) else None
        if not match or int(match[1]) > 65535:
            raise ValueError('Ollama endpoint must use literal IPv4 loopback and an explicit port')
        if (not isinstance(models, (list, tuple, set, frozenset)) or not 1 <= len(models) <= 128
                or any(not isinstance(m, str) or len(m) + len(LOCAL_PREFIX) > 160
                       or not _MODEL.fullmatch(m) for m in models)):
            raise ValueError('Invalid local model allowlist')
        self._port = int(match[1])
        self._models = frozenset(models)
        self._connect = connect

    @contextmanager
    def _open(self, method, path, media, body=None):
        headers = {'Accept': media, 'Accept-Encoding': 'identity', 'Connection': 'close'}
        if body is not None:
            headers['Content-Type'] = 'application/json; charset=utf-8'
        try:
            with closing(self._connect('127.0.0.1', self._port, timeout=20)) as connection:
                connection.request(method, path, body=body, headers=headers)
                with closing(connection.getresponse()) as response:
                    if response.status == 429:
                        raise ProviderRateLimited
                    actual = response.getheader('Content-Type', '').split(';', 1)[0].strip().lower()
                    if response.status != 200 or actual != media:
                        raise ProviderUnavailable
                    yield response
        except (ProviderUnavailable, ProviderRateLimited):
            raise
        except Exception:
            raise ProviderUnavailable from None

    def active_models(self):
        limit = 1024 * 1024
        with self._open('GET', '/api/tags', 'application/json') as response:
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise ProviderUnavailable
            rows = strict_json(raw)['models']
            if not isinstance(rows, list):
                raise ProviderUnavailable
            active = set()
            seen = set()
            for row in rows:
                if not isinstance(row, dict):
                    raise ProviderUnavailable
                name = row.get('name')
                if not isinstance(name, str) or len(name) > 160 or not _MODEL.fullmatch(name) or name in seen:
                    raise ProviderUnavailable
                seen.add(name)
                flags = (row.get('remote_model'), row.get('remote_host'))
                if any(flag is not None and not isinstance(flag, str) for flag in flags):
                    raise ProviderUnavailable
                if any(flags):
                    continue  # An explicitly remote entry need not have a local weight size.
                size = row.get('size')
                if type(size) is not int or size <= 0:
                    raise ProviderUnavailable
                if name in self._models:
                    active.add(name)
            return frozenset(active)

    def stream(self, model, messages):
        if model not in self._models:
            raise PermissionError('Model not approved')
        validate_messages(messages)
        body = json.dumps({'model': model, 'messages': messages, 'stream': True},
                          ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        deadline = monotonic() + 80
        used = units = 0
        meaningful = False
        with self._open('POST', '/api/chat', 'application/x-ndjson', body) as response:
            while monotonic() < deadline:
                line = response.readline(_EVENT_MAX + 1)
                used += len(line)
                if (monotonic() >= deadline or not line.endswith(b'\n') or len(line) > _EVENT_MAX
                        or used > 4 * 1024 * 1024):
                    raise ProviderUnavailable
                event = strict_json(line)
                if (not isinstance(event, dict) or 'error' in event or event.get('remote_model')
                        or event.get('remote_host') or type(event.get('done')) is not bool):
                    raise ProviderUnavailable
                message = event.get('message')
                if not isinstance(message, dict) or message.get('role') != 'assistant' or message.get('tool_calls'):
                    raise ProviderUnavailable
                delta = message.get('content')
                if not isinstance(delta, str) or (event['done'] and event.get('done_reason', 'stop') != 'stop'):
                    raise ProviderUnavailable
                units += len(delta.encode('utf-16-le')) // 2
                if units > 64_000:
                    raise ProviderUnavailable
                meaningful |= bool(delta.strip())
                for offset in range(0, len(delta), 8192):
                    yield delta[offset:offset + 8192]
                if event['done']:
                    if not meaningful:
                        raise ProviderUnavailable
                    return
            raise ProviderUnavailable

    def generate(self, model, messages):
        try:
            return ''.join(self.stream(model, messages))
        except ProviderRateLimited:
            raise ProviderUnavailable from None


class OwnerModels:
    def __init__(self, remote, local=None):
        self._remote, self._local = remote, local

    def _route(self, model):
        if model.startswith(LOCAL_PREFIX):
            return self._local, model[len(LOCAL_PREFIX):]
        return self._remote, model

    @staticmethod
    def _checked_catalog(adapter, prefix):
        if adapter is None:
            raise ProviderUnavailable
        try:
            ids = adapter.active_models()
        except ProviderRateLimited:
            raise ProviderUnavailable from None
        if not isinstance(ids, (list, tuple, set, frozenset)) or not all(
                valid_model(model) and valid_model(prefix + model) for model in ids):
            raise ProviderUnavailable
        return frozenset(prefix + model for model in ids if prefix or not model.startswith(LOCAL_PREFIX))

    def remote_catalog(self):
        """Public consumers never query the owner-local daemon."""
        return self._checked_catalog(self._remote, '')

    def catalog(self):
        result = set()
        reachable = False
        for adapter, prefix in ((self._remote, ''), (self._local, LOCAL_PREFIX)):
            if adapter is None:
                continue
            try:
                ids = self._checked_catalog(adapter, prefix)
            except ProviderUnavailable:
                continue
            reachable = True
            result.update(ids)
        if not reachable:
            raise ProviderUnavailable
        return frozenset(result)

    def active(self, model):
        adapter, _ = self._route(model)
        try:
            prefix = LOCAL_PREFIX if model.startswith(LOCAL_PREFIX) else ''
            return model in self._checked_catalog(adapter, prefix)
        except ProviderUnavailable:
            return False

    def stream(self, model, messages):
        adapter, native = self._route(model)
        if adapter is None:
            raise ProviderUnavailable
        return adapter.stream(native, messages)

    def generate(self, model, messages):
        adapter, native = self._route(model)
        if adapter is None:
            raise ProviderUnavailable
        return adapter.generate(native, messages)
