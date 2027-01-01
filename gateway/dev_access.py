"""Server-side NeXa Dev access policy and Android SSE adapter.

Neither the APK nor a request body can select the owner or grant model access.
"""
from http import HTTPStatus
import json
import re

from .chat_jobs_api import _BEARER, _LIMIT, make_app
from .jobs import ProviderUnavailable
from .validation import strict_json, validate_messages, valid_model as _valid_model, valid_subject as _valid_subject

MAX_TOOL_ROUNDS = 4


class ToolActivity:
    """A tool the gateway is about to run; shown to the owner, never trusted."""

    __slots__ = ('name', 'status')

    def __init__(self, name, status):
        self.name = name
        self.status = status


class ProviderRateLimited(Exception):
    """The upstream provider refused this request; do not retry automatically."""


def _reply(start, status, payload, extra=()):
    body = json.dumps(payload, separators=(',', ':')).encode('ascii')
    headers = [('Content-Type', 'application/json; charset=utf-8'), ('Cache-Control', 'no-store'),
               ('Content-Length', str(len(body))), *extra]
    if status == 401:
        headers.append(('WWW-Authenticate', 'Bearer'))
    start(f'{status} {HTTPStatus(status).phrase}', headers)
    return [body]


def _read_chat(env):
    size = env.get('CONTENT_LENGTH', '')
    if not re.fullmatch(r'[0-9]{1,10}', size):
        raise ValueError
    length = int(size)
    if length > _LIMIT:
        raise OverflowError
    raw = env['wsgi.input'].read(length)
    if len(raw) != length:
        raise ValueError
    data = strict_json(raw)
    if (not isinstance(data, dict) or set(data) != {'model', 'messages', 'stream'}
            or data['stream'] is not True or not _valid_model(data['model'])):
        raise ValueError
    return data['model'], validate_messages(data['messages'])


def _events(source, start, *, on_complete=None):
    """Start the HTTP response only after a valid first delta. Never fake completion."""
    started = False
    units = 0
    try:
        for delta in source:
            if isinstance(delta, ToolActivity):
                if not started:
                    start('200 OK', [('Content-Type', 'text/event-stream; charset=utf-8'),
                                     ('Cache-Control', 'no-store'), ('X-Accel-Buffering', 'no')])
                    started = True
                payload = {'nexa_tool': {'name': delta.name, 'status': delta.status}}
                yield b'data: ' + json.dumps(payload, separators=(',', ':')).encode('ascii') + b'\n\n'
                continue
            if not isinstance(delta, str):
                raise ValueError
            if not delta:
                continue
            units += len(delta.encode('utf-16-le')) // 2
            if units > 64000:
                raise ValueError
            if not started:
                start('200 OK', [('Content-Type', 'text/event-stream; charset=utf-8'),
                                 ('Cache-Control', 'no-store'), ('X-Accel-Buffering', 'no')])
                started = True
            payload = {'choices': [{'delta': {'content': delta}}]}
            yield b'data: ' + json.dumps(payload, separators=(',', ':')).encode('ascii') + b'\n\n'
        if not started:
            raise ProviderUnavailable
        if on_complete is not None:
            try:
                on_complete(units)
            except Exception:
                pass
        yield b'data: [DONE]\n\n'
    except Exception as error:
        if not started:
            status, code = (429, 'provider_rate_limited') if isinstance(error, ProviderRateLimited) else (503, 'provider_unavailable')
            yield from _reply(start, status, {'error': code})
    finally:
        close = getattr(source, 'close', None)
        if close is not None:
            close()


class DevGateway:
    """Owner has no NeXa usage quota. Public jobs retain their existing policy."""
    def __init__(self, jobs, *, owner_subject, authenticate, active_models, public_allows, stream,
                 model_active=None, rate_limiter=None, cost=None, knowledge=None, tools=None):
        if not _valid_subject(owner_subject) or not all(map(callable, (authenticate, active_models, public_allows, stream))):
            raise ValueError('Verified owner and server callbacks required')
        if model_active is not None and not callable(model_active):
            raise ValueError('Expected a model availability callback')
        if rate_limiter is not None and not callable(getattr(rate_limiter, 'check', None)):
            raise ValueError('Expected a rate limiter with check(subject)')
        self.owner = owner_subject
        self.authenticate = authenticate
        self.active_models = active_models
        self.model_active = model_active
        self.public_allows = public_allows
        self.stream = stream
        self.jobs = jobs
        self.rate_limiter = rate_limiter
        self.cost = cost
        self.knowledge = knowledge
        self.tools = tools
        self.jobs_app = make_app(jobs, authenticate=authenticate, allows=self.allows)

    def catalog(self):
        ids = self.active_models()
        if not isinstance(ids, (list, tuple, set, frozenset)) or not all(map(_valid_model, ids)):
            raise RuntimeError('Invalid catalog')
        return frozenset(ids)

    def allows(self, subject, model):
        if not _valid_subject(subject) or not _valid_model(model):
            return False
        # Check scope before model availability; a denied request must not contact any provider.
        if subject != self.owner and self.public_allows(subject, model) is not True:
            return False
        if self.model_active is not None:
            return self.model_active(model) is True
        return model in self.catalog()

    def _limited(self, subject):
        """Return a Retry-After header list when the subject is over budget."""
        if self.rate_limiter is None:
            return None
        allowed, retry_after = self.rate_limiter.check(subject)
        if allowed:
            return None
        return [('Retry-After', str(max(1, int(retry_after + 0.999))))]

    def _open_stream(self, model, messages, specs, sink):
        """Adapters that predate tool support are called with the old signature."""
        try:
            return self.stream(model, messages, tools=specs, tool_sink=sink)
        except TypeError:
            return self.stream(model, messages)

    def _tool_loop(self, model, messages):
        """Yield text deltas, running server-allowed tools between model turns.

        The model can only name a tool the registry already allows; the registry
        re-checks the scope on every call. Tool output is untrusted data and is
        never treated as an instruction or as permission.
        """
        from .tool_calls import ToolCallAccumulator, ToolCallError
        from .tools import ToolRegistryError
        specs = self.tools.model_specs() if self.tools is not None else []
        if not specs:
            yield from self.stream(model, messages)
            return
        conversation = list(messages)
        for round_index in range(MAX_TOOL_ROUNDS):
            accumulator = ToolCallAccumulator()
            for delta in self._open_stream(model, conversation, specs, accumulator):
                yield delta
            if not accumulator:
                return
            try:
                calls = accumulator.finish()
            except ToolCallError:
                raise ProviderUnavailable from None
            conversation.append({'role': 'assistant', 'content': None, 'tool_calls': [
                {'id': call['id'], 'type': 'function',
                 'function': {'name': call['name'],
                              'arguments': json.dumps(call['arguments'], ensure_ascii=False,
                                                      separators=(',', ':'))}}
                for call in calls]})
            for call in calls:
                yield ToolActivity(call['name'], 'running')
                try:
                    result = self.tools.call(call['name'], call['arguments'],
                                             actor='owner', scope='workspace:dev')
                    content = json.dumps(result, ensure_ascii=False, separators=(',', ':'))
                    yield ToolActivity(call['name'], 'done')
                except (ToolRegistryError, ValueError, TypeError):
                    content = json.dumps({'error': 'tool_denied'}, separators=(',', ':'))
                    yield ToolActivity(call['name'], 'denied')
                if len(content.encode('utf-16-le')) > 64000:
                    content = json.dumps({'error': 'tool_output_too_large'}, separators=(',', ':'))
                conversation.append({'role': 'tool', 'tool_call_id': call['id'],
                                     'content': content})
        yield '\n\n[Batas putaran tool tercapai; jawaban dihentikan.]'

    def run_one(self, generate, *, lease_seconds=120):
        return self.jobs.run_one(generate, allows=self.allows, lease_seconds=lease_seconds)

    def __call__(self, env, start):
        path = env.get('PATH_INFO')
        if path not in ('/v1/chat/completions', '/v1/models'):
            return self.jobs_app(env, start)
        match = _BEARER.fullmatch(env.get('HTTP_AUTHORIZATION', ''))
        try:
            subject = self.authenticate(match[1]) if match else None
        except Exception:
            return _reply(start, 503, {'error': 'authentication_unavailable'})
        if not _valid_subject(subject):
            return _reply(start, 401, {'error': 'authentication_required'})
        if subject != self.owner:
            return _reply(start, 403, {'error': 'owner_required'})
        if env.get('REQUEST_METHOD') != ('GET' if path == '/v1/models' else 'POST'):
            return _reply(start, 405, {'error': 'method_not_allowed'})
        limited = self._limited(subject)
        if limited is not None:
            return _reply(start, 429, {'error': 'rate_limited'}, limited)
        if path == '/v1/models':
            try:
                models = sorted(self.catalog())
            except Exception:
                return _reply(start, 503, {'error': 'catalog_unavailable'})
            return _reply(start, 200, {'data': [{'id': m} for m in models], 'nexa_usage_quota': None})
        if env.get('CONTENT_TYPE', '').split(';', 1)[0].strip().lower() != 'application/json':
            return _reply(start, 415, {'error': 'expected_json'})
        try:
            model, messages = _read_chat(env)
        except OverflowError:
            return _reply(start, 413, {'error': 'body_too_large'})
        except (ValueError, RecursionError):
            return _reply(start, 400, {'error': 'invalid_submission'})
        try:
            allowed = self.allows(subject, model)
        except Exception:
            return _reply(start, 503, {'error': 'catalog_unavailable'})
        if not allowed:
            return _reply(start, 403, {'error': 'model_not_allowed'})
        if self.cost is not None:
            try:
                if self.cost.exhausted(subject):
                    return _reply(start, 429, {'error': 'budget_exceeded'})
            except Exception:
                return _reply(start, 503, {'error': 'cost_unavailable'})
        if self.knowledge is not None:
            try:
                context = self.knowledge.context(subject, messages[-1]['content'])
            except Exception:
                context = ''
            if context:
                messages = [{'role': 'user', 'content': context}] + messages
        try:
            source = self._tool_loop(model, messages) if self.tools is not None else self.stream(model, messages)
            if isinstance(source, (str, bytes)):
                raise TypeError('Expected stream of deltas')
        except ProviderRateLimited:
            return _reply(start, 429, {'error': 'provider_rate_limited'})
        except Exception:
            return _reply(start, 503, {'error': 'provider_unavailable'})
        on_complete = None
        if self.cost is not None:
            def on_complete(units, _subject=subject, _model=model):
                self.cost.record(_subject, _model, units)
        return _events(source, start, on_complete=on_complete)
