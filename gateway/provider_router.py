"""Owner model routing by explicit ID, with no cross-provider replay."""
from contextlib import closing, contextmanager
from http.client import HTTPConnection
import json
import re
from time import monotonic

from .dev_access import ProviderRateLimited
from .jobs import ProviderUnavailable
from .resilience import CircuitBreaker, ProviderHealth, backoff_delay
from .validation import strict_json, valid_model, validate_messages, validate_conversation
from .provider_sse import completion

# Owner-local models are served by a loopback llama.cpp OpenAI-compatible server.
LOCAL_PREFIX = 'local/'
_ENDPOINT = re.compile(r'http://127\.0\.0\.1:([1-9][0-9]{0,4})(/v1)?/?\Z')
_MODEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9][A-Za-z0-9_.-]*){0,2}(?::[A-Za-z0-9][A-Za-z0-9_.-]*)?')
_MAX_CATALOG = 1024 * 1024


class LlamaLocalProvider:
    """Owner-local OpenAI-compatible llama.cpp router; no Ollama dependency."""

    SUPPORTS_TOOLS = True

    def __init__(self, endpoint, models, *, connect=HTTPConnection, timeout=180):
        match = _ENDPOINT.fullmatch(endpoint) if isinstance(endpoint, str) else None
        if not match or int(match[1]) > 65535:
            raise ValueError('llama.cpp endpoint must use literal IPv4 loopback and an explicit port')
        if (not isinstance(models, (list, tuple, set, frozenset)) or not 1 <= len(models) <= 128
                or any(not isinstance(m, str) or len(m) + len(LOCAL_PREFIX) > 160
                       or not _MODEL.fullmatch(m) for m in models)):
            raise ValueError('Invalid llama.cpp model allowlist')
        if type(timeout) is not int or not 1 <= timeout <= 3600:
            raise ValueError('Invalid llama.cpp provider timeout')
        self._port = int(match[1])
        self._base = match[2] or '/v1'
        self._models = frozenset(models)
        self._connect = connect
        self._timeout = timeout

    def _path(self, suffix):
        return self._base + suffix

    @contextmanager
    def _open(self, method, path, media, body=None):
        headers = {'Accept': media, 'Accept-Encoding': 'identity', 'Connection': 'close'}
        if body is not None:
            headers['Content-Type'] = 'application/json; charset=utf-8'
        try:
            with closing(self._connect('127.0.0.1', self._port, timeout=20)) as connection:
                connection.request(method, path, body=body, headers=headers)
                sock = getattr(connection, 'sock', None)
                if body is not None and sock is not None:
                    sock.settimeout(min(90, self._timeout))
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
        with self._open('GET', self._path('/models'), 'application/json') as response:
            raw = response.read(_MAX_CATALOG + 1)
            if len(raw) > _MAX_CATALOG:
                raise ProviderUnavailable
            payload = strict_json(raw)
            rows = payload.get('data') if isinstance(payload, dict) else None
            if not isinstance(rows, list):
                raise ProviderUnavailable
            active = set()
            seen = set()
            for row in rows:
                if not isinstance(row, dict):
                    raise ProviderUnavailable
                name = row.get('id')
                if (not isinstance(name, str) or len(name) > 160 or not _MODEL.fullmatch(name)
                        or name in seen):
                    raise ProviderUnavailable
                seen.add(name)
                if name in self._models:
                    active.add(name)
            return frozenset(active)

    def stream(self, model, messages, tools=None, tool_sink=None):
        if model not in self._models:
            raise PermissionError('Model not approved')
        (validate_messages if tools is None else validate_conversation)(messages)
        payload = {'model': model, 'messages': messages, 'stream': True}
        if tools is not None:
            payload['tools'] = tools
        body = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        deadline = monotonic() + self._timeout
        with self._open('POST', self._path('/chat/completions'), 'text/event-stream', body) as response:
            return (yield from completion(response, deadline, monotonic, tools, tool_sink))

    def generate(self, model, messages, tools=None, tool_sink=None):
        try:
            return ''.join(self.stream(model, messages, tools=tools, tool_sink=tool_sink))
        except ProviderRateLimited:
            raise ProviderUnavailable from None


class OwnerModels:
    """Owner routing across an explicit, ordered provider list.

    Each configured adapter owns its own circuit breaker and health counters.
    Failover only happens to an adapter that is explicitly configured, already
    offers the requested model ID, and is not currently open. Failover is only
    attempted before any output is produced: a partially streamed answer is
    never replayed into the same request, so the owner is never billed twice
    for one completion.
    """

    def __init__(self, remote, local=None, *, fallback=None, breaker=None, health=None):
        self._primary = (remote, '')
        self._local_adapter = (local, LOCAL_PREFIX) if local is not None else None
        self._remote = remote
        self._local = local
        self._fallback = []
        for adapter, prefix in (fallback or ()):
            if adapter is None:
                continue
            if prefix is not None and not isinstance(prefix, str):
                raise ValueError('Fallback prefix must be a string or None')
            self._fallback.append((adapter, prefix))
        # One breaker and one health record per adapter instance.
        self._breaker_factory = breaker if breaker is not None else (lambda: CircuitBreaker())
        self._health_factory = health if health is not None else (lambda: ProviderHealth())
        self._breakers = {}
        self._health = {}
        for pair in self._adapters():
            self._breaker_for(pair[0])
            self._health_for(pair[0])

    def _adapters(self):
        chain = []
        for pair in (self._primary, self._local_adapter):
            if pair is not None and pair[0] is not None:
                chain.append(pair)
        chain.extend(self._fallback)
        return chain

    def _breaker_for(self, adapter):
        key = id(adapter)
        if key not in self._breakers:
            self._breakers[key] = self._breaker_factory()
        return self._breakers[key]

    def _health_for(self, adapter):
        key = id(adapter)
        if key not in self._health:
            self._health[key] = self._health_factory()
        return self._health[key]

    @staticmethod
    def _native(model):
        return model[len(LOCAL_PREFIX):] if model.startswith(LOCAL_PREFIX) else model

    def _candidates(self, model):
        """Namespace-compatible adapters in configured order."""
        if model.lower().startswith('astra/') or model.lower() == 'astra':
            return
        local = model.startswith(LOCAL_PREFIX)
        flagship = model.startswith('flagship/')
        for adapter, prefix in self._adapters():
            if (prefix == LOCAL_PREFIX) != local:
                continue
            if adapter is None:
                continue
            if flagship and getattr(adapter, 'FLAGSHIP_NAMESPACE', False) is not True:
                continue
            yield adapter, prefix

    def _chain(self, model):
        """Ordered failover chain for this exact model ID.

        The namespace primary (remote or owner-local) always comes first.
        Explicit fallbacks only join the chain when their breaker is closed and
        they actually report the requested model ID, so failover never switches
        the owner to a different model or an unconfigured provider.
        """
        wanted = self._native(model)
        chain = []
        for index, (adapter, prefix) in enumerate(self._candidates(model)):
            breaker = self._breaker_for(adapter)
            if not breaker.allows():
                continue
            if index == 0:
                chain.append((adapter, prefix))
                continue
            try:
                offered = wanted in self._checked_catalog(adapter, prefix)
            except ProviderUnavailable:
                breaker.record_failure()
                self._health_for(adapter).record(ok=False)
                continue
            if offered:
                chain.append((adapter, prefix))
        return chain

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
        return frozenset(prefix + model for model in ids if prefix or (not model.lower().startswith((LOCAL_PREFIX, 'astra/')) and model.lower() != 'astra'))

    def remote_catalog(self):
        """Public consumers never query the owner-local daemon."""
        return self._checked_catalog(self._remote, '')

    def catalog(self):
        result = set()
        reachable = False
        for adapter, prefix in self._adapters():
            if adapter is None:
                continue
            try:
                ids = self._checked_catalog(adapter, prefix)
            except ProviderUnavailable:
                self._breaker_for(adapter).record_failure()
                self._health_for(adapter).record(ok=False)
                continue
            reachable = True
            self._breaker_for(adapter).record_success()
            self._health_for(adapter).record(ok=True)
            result.update(ids)
        if not reachable:
            raise ProviderUnavailable
        return frozenset(result)

    def active(self, model):
        chain = self._chain(model)
        if not chain:
            return False
        adapter, prefix = chain[0]
        try:
            return model in self._checked_catalog(adapter, prefix)
        except ProviderUnavailable:
            return False

    def _finish(self, adapter, ok, started):
        # ProviderHealth reports milliseconds, not seconds.
        duration_ms = (monotonic() - started) * 1000
        if ok:
            self._breaker_for(adapter).record_success()
            self._health_for(adapter).record(ok=True, latency=duration_ms)
        else:
            self._breaker_for(adapter).record_failure()
            self._health_for(adapter).record(ok=False, latency=duration_ms)

    def _capable_chain(self, model, messages, tools, tool_sink):
        """Forward tool metadata only to adapters that implement the protocol."""
        has_tool_history = any(message.get('role') == 'tool' or 'tool_calls' in message
                               for message in messages)
        for adapter, _ in self._chain(model):
            if tools is not None and getattr(adapter, 'SUPPORTS_TOOLS', False) is True:
                yield adapter, {'tools': tools, 'tool_sink': tool_sink}
            elif not has_tool_history:
                # A text-only turn is safe; never strip or flatten a tool transcript.
                yield adapter, {}

    def generate(self, model, messages, tools=None, tool_sink=None):
        """Try each eligible adapter once. Safe: no output has been produced yet."""
        for adapter, extra in self._capable_chain(model, messages, tools, tool_sink):
            started = monotonic()
            try:
                output = adapter.generate(self._native(model), messages, **extra)
            except (ProviderUnavailable, ProviderRateLimited):
                self._finish(adapter, False, started)
                continue
            self._finish(adapter, True, started)
            return output
        raise ProviderUnavailable

    def stream(self, model, messages, tools=None, tool_sink=None):
        """Observe the real stream outcome; never replay a started request.

        Generator-based transports do not connect until consumed. Only failures
        raised before an adapter returns its stream can safely try a backup.
        """
        for adapter, extra in self._capable_chain(model, messages, tools, tool_sink):
            started = monotonic()
            try:
                stream = adapter.stream(self._native(model), messages, **extra)
            except (ProviderUnavailable, ProviderRateLimited):
                self._finish(adapter, False, started)
                continue

            def observed(source=stream, chosen=adapter, since=started):
                try:
                    total = yield from source
                except Exception:
                    self._finish(chosen, False, since)
                    raise
                else:
                    self._finish(chosen, True, since)
                    return total
                finally:
                    close = getattr(source, 'close', None)
                    if close is not None:
                        close()

            return observed()
        raise ProviderUnavailable

    def diagnostics(self):
        """Bounded, credential-free counters for the observability surface."""
        adapters = []
        for index, (adapter, prefix) in enumerate(self._adapters()):
            adapters.append({'adapter': index,
                             'namespace': 'local' if prefix == LOCAL_PREFIX else 'remote',
                             'breaker': self._breaker_for(adapter).snapshot(),
                             'health': self._health_for(adapter).snapshot()})
        return {'adapters': adapters}
