"""Xemarux transport for the owner gateway. No credentials or provider URL from clients."""
from contextlib import closing, contextmanager
from http.client import HTTPSConnection
import json
from time import monotonic

from .dev_access import ProviderRateLimited, _valid_model
from .jobs import ProviderUnavailable

HOST = 'ai.xemarux.com'
MAX_CATALOG = 1024 * 1024
MAX_EVENT = 256 * 1024
MAX_STREAM = 4 * 1024 * 1024


def _events(response, deadline):
    """Only dispatch complete SSE events. EOF is not an upstream completion."""
    data = []
    total = size = 0
    while True:
        if monotonic() >= deadline:
            raise ProviderUnavailable
        line = response.readline(MAX_EVENT + 1)
        total += len(line)
        if not line or len(line) > MAX_EVENT or total > MAX_STREAM:
            raise ProviderUnavailable
        line = line.rstrip(b'\r\n')
        if not line:
            if data:
                yield b'\n'.join(data).decode('utf-8')
                data.clear()
                size = 0
            continue
        if line.startswith(b':'):
            continue
        field, _, value = line.partition(b':')
        if value.startswith(b' '):
            value = value[1:]
        if field == b'event' and value == b'error':
            raise ProviderUnavailable
        if field == b'data':
            size += len(value) + 1
            if size > MAX_EVENT:
                raise ProviderUnavailable
            data.append(value)


class Xemarux:
    def __init__(self, api_key, approved, *, connect=HTTPSConnection):
        if (not isinstance(api_key, str) or not 1 <= len(api_key) <= 4096
                or not api_key.isascii() or not api_key.isprintable() or ' ' in api_key):
            raise ValueError('Invalid provider credential')
        if (not isinstance(approved, (list, tuple, set, frozenset)) or not approved
                or not all(_valid_model(model) for model in approved)):
            raise ValueError('An approved model catalog is required')
        self._approved = frozenset(approved)
        self._key = api_key
        self._connect = connect

    @contextmanager
    def _open(self, method, path, payload=None):
        media = 'application/json' if payload is None else 'text/event-stream'
        headers = {'Authorization': 'Bearer ' + self._key, 'Accept': media,
                   'Accept-Encoding': 'identity', 'Connection': 'close'}
        body = None
        if payload is not None:
            headers['Content-Type'] = 'application/json; charset=utf-8'
            body = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        # HTTPSConnection validates TLS by default. It does not follow redirects or retry.
        try:
            with closing(self._connect(HOST, timeout=20)) as connection:
                connection.request(method, path, body=body, headers=headers)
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
            # Do not surface upstream body, network diagnostics or authorization headers.
            raise ProviderUnavailable from None

    def active_models(self):
        with self._open('GET', '/v1/models') as response:
            raw = response.read(MAX_CATALOG + 1)
            if len(raw) > MAX_CATALOG:
                raise ProviderUnavailable
            data = json.loads(raw.decode('utf-8'))['data']
            if not isinstance(data, list):
                raise ProviderUnavailable
            ids = set()
            for row in data:
                model = row['id']
                if not _valid_model(model):
                    raise ProviderUnavailable
                ids.add(model)
            return self._approved.intersection(ids)

    def stream(self, model, messages):
        if model not in self._approved:
            raise PermissionError('Model not approved')
        deadline = monotonic() + 80
        units = 0
        meaningful = False
        with self._open('POST', '/v1/chat/completions',
                        {'model': model, 'messages': messages, 'stream': True}) as response:
            for event in _events(response, deadline):
                if event == '[DONE]':
                    if not meaningful:
                        raise ProviderUnavailable
                    return
                payload = json.loads(event)
                if not isinstance(payload, dict) or 'error' in payload:
                    raise ProviderUnavailable
                choices = payload['choices']
                if not isinstance(choices, list) or len(choices) > 1:
                    raise ProviderUnavailable
                if not choices:  # Optional usage-only event.
                    continue
                choice = choices[0]
                if choice.get('index', 0) != 0 or choice.get('finish_reason') not in (None, 'stop'):
                    raise ProviderUnavailable
                delta = choice['delta']
                if not isinstance(delta, dict) or 'tool_calls' in delta or 'function_call' in delta:
                    raise ProviderUnavailable
                text = delta.get('content')
                if text is None:
                    continue
                if not isinstance(text, str):
                    raise ProviderUnavailable
                units += len(text.encode('utf-16-le')) // 2
                if units > 64000:
                    raise ProviderUnavailable
                meaningful |= bool(text.strip())
                # Bound the re-encoded JSON event even for non-BMP characters on Android.
                for offset in range(0, len(text), 8192):
                    yield text[offset:offset + 8192]

    def generate(self, model, messages):
        """Use the same completion checks for durable jobs; never accept partial text."""
        try:
            return ''.join(self.stream(model, messages))
        except ProviderRateLimited:
            # The existing job contract has a single provider outage status.
            raise ProviderUnavailable from None
