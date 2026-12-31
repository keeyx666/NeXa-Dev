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
