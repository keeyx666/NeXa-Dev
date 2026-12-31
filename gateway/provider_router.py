"""Safe owner-only local-provider adapter and bounded smart router.

The adapter targets an operator-managed Ollama-compatible endpoint on a private
network. It never accepts a provider URL or credential from an HTTP request and
is disabled unless explicitly configured. It is not a claim that a local model
is uncensored, safe, or production-ready; capabilities are operator-declared
and must be verified independently.
"""
from contextlib import closing
from http.client import HTTPConnection, HTTPSConnection
import json
from time import monotonic, sleep
from urllib.parse import urlsplit

from .dev_access import ProviderRateLimited
from .jobs import ProviderUnavailable
from .validation import valid_model, validate_messages


class LocalProvider:
    """Ollama-compatible /api/chat adapter with bounded NDJSON validation."""
    def __init__(self, endpoint, models, *, connect_timeout=5, read_timeout=90,
                 connect=None):
        if not isinstance(endpoint, str) or not endpoint.startswith(('http://', 'https://')):
            raise ValueError('Local provider endpoint must use HTTP(S)')
        parsed = urlsplit(endpoint)
        if parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('', '/'):
            raise ValueError('Local provider endpoint must not contain credentials or a path')
        if parsed.hostname is None or parsed.port is not None and not 1 <= parsed.port <= 65535:
            raise ValueError('Invalid local provider endpoint')
        if not isinstance(models, (list, tuple, set, frozenset)) or not models or not all(valid_model(m) for m in models):
            raise ValueError('Local provider models are required')
        if type(connect_timeout) is not int or not 1 <= connect_timeout <= 30:
            raise ValueError('Invalid local connect timeout')
        if type(read_timeout) is not int or not 10 <= read_timeout <= 300:
            raise ValueError('Invalid local read timeout')
        self.endpoint = parsed
        self._models = frozenset(models)
        self._connect_timeout = connect_timeout
        self._read_timeout = read_timeout
        self._connect = connect or (HTTPSConnection if parsed.scheme == 'https' else HTTPConnection)

    def active_models(self):
        return frozenset(self._models)

    def _connection(self):
        host = self.endpoint.hostname
        if self.endpoint.port is None:
            return self._connect(host, timeout=self._connect_timeout)
        return self._connect(host, self.endpoint.port, timeout=self._connect_timeout)

    def stream(self, model, messages):
        if model not in self._models:
            raise PermissionError('Model not approved for local provider')
        validate_messages(messages)
        payload = json.dumps({'model': model, 'messages': messages, 'stream': True},
                             ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        connection = self._connection()
        try:
            connection.request('POST', '/api/chat', body=payload, headers={
                'Accept': 'application/x-ndjson', 'Content-Type': 'application/json; charset=utf-8',
                'Content-Length': str(len(payload)), 'Connection': 'close'})
            response = connection.getresponse()
            if response.status == 429:
                raise ProviderRateLimited
            content_type = response.getheader('Content-Type', '').split(';', 1)[0].strip().lower()
            if response.status != 200 or content_type not in ('application/x-ndjson', 'application/json', 'text/plain'):
                raise ProviderUnavailable
            deadline = monotonic() + self._read_timeout
            total = 0
            meaningful = False
            while True:
                if monotonic() >= deadline:
                    raise ProviderUnavailable
                line = response.readline(256 * 1024 + 1)
                if not line or len(line) > 256 * 1024:
                    raise ProviderUnavailable
                total += len(line)
                if total > 4 * 1024 * 1024:
                    raise ProviderUnavailable
                try:
                    event = json.loads(line.decode('utf-8'))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    raise ProviderUnavailable from None
                if not isinstance(event, dict) or set(event) - {'model', 'created_at', 'message', 'done', 'done_reason'}:
                    raise ProviderUnavailable
                message = event.get('message')
                if message is not None:
                    if not isinstance(message, dict) or set(message) - {'role', 'content'}:
                        raise ProviderUnavailable
                    delta = message.get('content')
                    if not isinstance(delta, str) or len(delta.encode('utf-16-le')) > 128000:
                        raise ProviderUnavailable
                    if delta:
                        meaningful |= bool(delta.strip())
                        yield delta
                done = event.get('done')
                if done is True:
                    if not meaningful:
                        raise ProviderUnavailable
                    return
                if done is not None and done is not False:
                    raise ProviderUnavailable
        except (ProviderRateLimited, ProviderUnavailable):
            raise
        except Exception:
            raise ProviderUnavailable from None
        finally:
            connection.close()

    def generate(self, model, messages):
        try:
            return ''.join(self.stream(model, messages))
        except ProviderRateLimited:
            raise ProviderUnavailable from None


class CircuitBreaker:
    def __init__(self, *, failures=3, cooldown=30, clock=monotonic):
        if type(failures) is not int or not 1 <= failures <= 20 or type(cooldown) is not int or not 1 <= cooldown <= 3600:
            raise ValueError('Invalid circuit breaker')
        self.failures = failures
        self.cooldown = cooldown
        self.clock = clock
        self.count = 0
        self.opened = 0.0

    def available(self):
        return self.count < self.failures or self.clock() - self.opened >= self.cooldown

    def success(self):
        self.count = 0
        self.opened = 0.0

    def failure(self):
        self.count += 1
        if self.count >= self.failures:
            self.opened = self.clock()


class SmartRouter:
    """Routes only to explicitly configured adapters, with no ambiguous replay."""
    def __init__(self, primary, secondary=None, *, secondary_models=(), retries=1, backoff=0.05):
        self.primary = primary
        self.secondary = secondary
        self.secondary_models = frozenset(secondary_models)
        if type(retries) is not int or not 0 <= retries <= 2 or type(backoff) not in (int, float) or not 0 <= backoff <= 5:
            raise ValueError('Invalid router retry policy')
        self.retries = retries
        self.backoff = backoff
        self.primary_breaker = CircuitBreaker()
        self.secondary_breaker = CircuitBreaker()

    def active_models(self):
        result = set(self.primary.active_models())
        if self.secondary is not None and self.secondary_breaker.available():
            result.update(self.secondary.active_models().intersection(self.secondary_models))
        return frozenset(result)

    def _candidates(self, model):
        candidates = []
        if self.primary_breaker.available() and model in self.primary.active_models():
            candidates.append((self.primary, self.primary_breaker))
        if self.secondary is not None and self.secondary_breaker.available() and model in self.secondary_models \
                and model in self.secondary.active_models():
            candidates.append((self.secondary, self.secondary_breaker))
        return candidates

    def stream(self, model, messages):
        # A provider stream cannot be safely resumed after bytes were emitted: only
        # choose the next adapter before yielding any output.
        for index, (adapter, breaker) in enumerate(self._candidates(model)):
            for attempt in range(self.retries + 1):
                try:
                    output = list(adapter.stream(model, messages))
                    if not output or not ''.join(output).strip():
                        raise ProviderUnavailable
                    breaker.success()
                    yield from output
                    return
                except (ProviderUnavailable, ProviderRateLimited):
                    breaker.failure()
                    if index + 1 < len(self._candidates(model)) or attempt < self.retries:
                        if self.backoff:
                            sleep(self.backoff * (attempt + 1))
                        continue
                    break
        raise ProviderUnavailable

    def generate(self, model, messages):
        return ''.join(self.stream(model, messages))
