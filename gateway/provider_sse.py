"""Bounded chat-completion transport shared by the two OpenAI-compatible adapters."""
from .jobs import ProviderUnavailable
from .validation import strict_json

MAX_EVENT = 256 * 1024
MAX_STREAM = 4 * 1024 * 1024


def _events(response, deadline, clock):
    """Only dispatch complete SSE events. EOF is not an upstream completion."""
    data = []
    total = size = 0
    while True:
        if clock() >= deadline:
            raise ProviderUnavailable
        line = response.readline(MAX_EVENT + 1)
        total += len(line)
        if clock() >= deadline or not line or len(line) > MAX_EVENT or total > MAX_STREAM:
            raise ProviderUnavailable
        line = line.rstrip(b'\r\n')
        if not line:
            if data:
                yield b'\n'.join(data).decode('utf-8')
                data.clear()
                size = 0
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


def completion(response, deadline, clock, tools, sink):
    """Yield only text; return a verified final completion count, if available.

    Keeping metadata in the iterator return preserves ordinary joins, durable
    generation and backups. Never derive a token count from event boundaries.
    """
    units = 0
    meaningful = False
    usage = None
    requested = False
    finished = False
    for raw in _events(response, deadline, clock):
        if raw == '[DONE]':
            if not meaningful or (requested and not finished):
                raise ProviderUnavailable
            return usage
        payload = strict_json(raw)
        if not isinstance(payload, dict) or 'error' in payload:
            raise ProviderUnavailable
        choices = payload.get('choices')
        if not isinstance(choices, list) or len(choices) > 1:
            raise ProviderUnavailable
        if choices:
            choice = choices[0]
            if (not isinstance(choice, dict) or choice.get('index', 0) != 0 or finished
                    or choice.get('finish_reason') not in (None, 'stop', 'tool_calls')):
                raise ProviderUnavailable
            delta = choice.get('delta')
            if not isinstance(delta, dict) or 'function_call' in delta:
                raise ProviderUnavailable
            if 'tool_calls' in delta:
                if not tools or sink is None:
                    raise ProviderUnavailable
                sink.add(delta['tool_calls'])
                requested = True
                meaningful = True
                usage = None
            finish = choice.get('finish_reason')
            if finish is not None:
                if (finish == 'tool_calls') != requested:
                    raise ProviderUnavailable
                finished = True
            text = delta.get('content')
            if text is not None:
                if not isinstance(text, str):
                    raise ProviderUnavailable
                units += len(text.encode('utf-16-le')) // 2
                if units > 64000:
                    raise ProviderUnavailable
                if text:
                    usage = None
                    meaningful |= bool(text.strip())
                    for offset in range(0, len(text), 8192):
                        yield text[offset:offset + 8192]
        info = payload.get('usage')
        if isinstance(info, dict):
            count = info.get('completion_tokens')
            usage = count if type(count) is int and 0 < count <= 10000000 else None
    raise ProviderUnavailable
