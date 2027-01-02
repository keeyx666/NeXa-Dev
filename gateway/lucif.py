"""Lucif transport for the owner gateway. No credentials or provider URL from clients."""
from contextlib import closing, contextmanager
from http.client import HTTPSConnection
import json
from time import monotonic
from threading import Lock

from .dev_access import ProviderRateLimited, _valid_model
from .jobs import ProviderUnavailable
from .provider_sse import MAX_EVENT, MAX_STREAM, completion
from .validation import strict_json, validate_conversation

DEFAULT_HOST = 'lucif.ai'
HOST = DEFAULT_HOST
MAX_CATALOG = 1024 * 1024
# Bound positive catalog staleness; upstream still authorizes each completion.
CATALOG_TTL = 10.0


class Lucif:
    """OpenAI-compatible remote provider (lucif.ai via api key)."""

    SUPPORTS_TOOLS = True

    def __init__(self, api_key, approved, *, connect=HTTPSConnection, host=None, deadline=240, request_usage=False):
        if not isinstance(api_key, str) or not 1 <= len(api_key) <= 4096 or \
           not api_key.isascii() or not api_key.isprintable() or ' ' in api_key:
            raise ValueError('Invalid provider credential')
        if (not isinstance(approved, (list, tuple, set, frozenset)) or not approved or
                not all(_valid_model(model) for model in approved)):
            raise ValueError('An approved model catalog is required')
        if type(deadline) is not int or not 30 <= deadline <= 900:
            raise ValueError('Invalid provider deadline')
        host = DEFAULT_HOST if host is None else host
        # This adapter carries the Lucif credential: never send it to an
        # operator-supplied arbitrary hostname or a provider-selected redirect.
        if host != DEFAULT_HOST:
            raise ValueError('Lucif credential requires the approved provider host')
        self._deadline = deadline
        self._request_usage = request_usage
        self._approved = frozenset(approved)
        self._key = api_key
        self._connect = connect
        self._host = host
        self._catalog_lock = Lock()
        self._catalog = frozenset()
        self._catalog_expires = 0.0

    @contextmanager
    def _open(self, method, path, payload=None):
        media = 'application/json' if payload is None else 'text/event-stream'
        headers = {'Authorization': 'Bearer ' + self._key, 'Accept': media,
                   'Accept-Encoding': 'identity', 'Connection': 'close'}
        body = None
        if payload is not None:
            headers['Content-Type'] = 'application/json; charset=utf-8'
            body = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        try:
            with closing(self._connect(self._host, timeout=20)) as connection:
                connection.request(method, path, body=body, headers=headers)
                # A connection deadline is not an idle timeout. Slow first deltas
                # used to hit the 20s connect budget before the stream deadline.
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

    def active_models(self):
        # The gateway checks availability for each chat and again for durable jobs.
        # Serialize a short-lived positive lookup to avoid duplicate TLS handshakes
        # on every request, but never return a stale catalog after TTL or outage.
        with self._catalog_lock:
            if monotonic() < self._catalog_expires:
                return self._catalog
            self._catalog_expires = 0.0
            with self._open('GET', '/v1/models') as response:
                raw = response.read(MAX_CATALOG + 1)
                if len(raw) > MAX_CATALOG:
                    raise ProviderUnavailable
                data = strict_json(raw)['data']
                if not isinstance(data, list):
                    raise ProviderUnavailable
                ids = set()
                for row in data:
                    model = row['id']
                    if not _valid_model(model):
                        raise ProviderUnavailable
                    ids.add(model)
                self._catalog = frozenset(self._approved.intersection(ids))
                self._catalog_expires = monotonic() + CATALOG_TTL
                return self._catalog

    def stream(self, model, messages, tools=None, tool_sink=None):
        if model not in self._approved:
            raise PermissionError('Model not approved')
        deadline = monotonic() + self._deadline
        payload = {'model': model, 'messages': messages, 'stream': True}
        if self._request_usage:
            payload['stream_options'] = {'include_usage': True}
        if tools is not None:
            validate_conversation(messages)
            payload['tools'] = tools
        with self._open('POST', '/v1/chat/completions', payload) as response:
            return (yield from completion(response, deadline, monotonic, tools, tool_sink))

    def generate(self, model, messages, tools=None, tool_sink=None):
        try:
            return ''.join(self.stream(model, messages, tools=tools, tool_sink=tool_sink))
        except ProviderRateLimited:
            raise ProviderUnavailable from None
