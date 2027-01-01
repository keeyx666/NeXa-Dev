"""Shared request validation. No coercion, duplicate keys or invalid Unicode."""
import json
import math


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON member')
        result[key] = value
    return result


def _constant(_value):
    raise ValueError('Nonfinite JSON number')


def strict_json(raw):
    if isinstance(raw, bytes):
        raw = raw.decode('utf-8')
    if not isinstance(raw, str):
        raise ValueError('JSON text required')
    value = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_constant)
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        if depth > 32:
            raise ValueError('JSON nesting limit')
        if isinstance(item, str):
            item.encode('utf-8')  # Refuse unpaired surrogate escapes accepted by json.loads.
        elif isinstance(item, dict):
            pending.extend((child, depth + 1) for pair in item.items() for child in pair)
        elif isinstance(item, list):
            pending.extend((child, depth + 1) for child in item)
        elif isinstance(item, float) and not math.isfinite(item):
            raise ValueError('Nonfinite JSON number')
    return value


def valid_subject(value):
    return (isinstance(value, str) and 1 <= len(value) <= 256
            and value.strip() == value and value.isprintable())


def valid_model(value):
    return (isinstance(value, str) and 1 <= len(value) <= 160
            and value.strip() == value and value.isprintable())


def validate_messages(messages):
    if not isinstance(messages, list) or not 1 <= len(messages) <= 200:
        raise ValueError('Invalid messages')
    for item in messages:
        if (not isinstance(item, dict) or set(item) != {'role', 'content'}
                or item['role'] not in ('user', 'assistant')
                or not isinstance(item['content'], str)):
            raise ValueError('Invalid message')
        if len(item['content'].encode('utf-16-le')) > 128000:
            raise ValueError('Message exceeds Android UTF-16 limit')
    if messages[-1]['role'] != 'user' or not messages[-1]['content'].strip():
        raise ValueError('Expected a nonempty final user message')
    return messages


def validate_conversation(messages):
    """Messages for a server-side tool loop: user, assistant and tool turns.

    Only the gateway builds these; a client request still goes through
    ``validate_messages`` and can never inject a tool turn of its own.
    """
    if not isinstance(messages, list) or not 1 <= len(messages) <= 200:
        raise ValueError('Invalid messages')
    for item in messages:
        if not isinstance(item, dict):
            raise ValueError('Invalid message')
        role = item.get('role')
        if role in ('user', 'assistant'):
            if not set(item) <= {'role', 'content', 'tool_calls'}:
                raise ValueError('Invalid message')
            content = item.get('content')
            if content is not None and not isinstance(content, str):
                raise ValueError('Invalid message')
            if content is not None and len(content.encode('utf-16-le')) > 128000:
                raise ValueError('Message exceeds Android UTF-16 limit')
            calls = item.get('tool_calls')
            if calls is not None:
                if role != 'assistant' or not isinstance(calls, list) or len(calls) > 8:
                    raise ValueError('Invalid tool calls')
                for call in calls:
                    if (not isinstance(call, dict) or set(call) != {'id', 'type', 'function'}
                            or call['type'] != 'function'
                            or not isinstance(call['function'], dict)
                            or set(call['function']) != {'name', 'arguments'}
                            or not isinstance(call['function']['name'], str)
                            or not isinstance(call['function']['arguments'], str)):
                        raise ValueError('Invalid tool call')
        elif role == 'tool':
            if (set(item) != {'role', 'content', 'tool_call_id'}
                    or not isinstance(item['content'], str)
                    or not isinstance(item['tool_call_id'], str)
                    or len(item['content'].encode('utf-16-le')) > 128000):
                raise ValueError('Invalid tool result')
        else:
            raise ValueError('Invalid message role')
    if messages[-1]['role'] not in ('user', 'tool'):
        raise ValueError('Expected a final user or tool message')
    return messages
