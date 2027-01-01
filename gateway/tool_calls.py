"""OpenAI-compatible streaming tool_call fragments, assembled safely.

Upstream fragments are untrusted data: they are bounded, validated and can only
name a tool that the server-side registry already allows. Nothing here grants
permission; the registry re-checks the scope on every single call.
"""
import json
import re
from typing import Dict, List

MAX_CALLS = 8
MAX_ARGUMENT_BYTES = 8192
MAX_NAME = 64
_NAME = re.compile(r'[a-z][a-z0-9_.-]{0,63}\Z', re.ASCII)


class ToolCallError(ValueError):
    """A malformed or oversized tool call fragment."""


class ToolCallAccumulator:
    """Collect streamed fragments into complete, validated tool calls."""

    def __init__(self):
        self._calls: Dict[int, Dict[str, str]] = {}

    def add(self, delta) -> None:
        if not isinstance(delta, list) or len(delta) > MAX_CALLS:
            raise ToolCallError('invalid tool_calls delta')
        for fragment in delta:
            if not isinstance(fragment, dict):
                raise ToolCallError('invalid tool call fragment')
            index = fragment.get('index', 0)
            if type(index) is not int or not 0 <= index < MAX_CALLS:
                raise ToolCallError('invalid tool call index')
            if index not in self._calls:
                if len(self._calls) >= MAX_CALLS:
                    raise ToolCallError('too many tool calls')
                self._calls[index] = {'id': '', 'name': '', 'arguments': ''}
            slot = self._calls[index]
            call_id = fragment.get('id')
            if call_id is not None:
                if not isinstance(call_id, str) or len(call_id) > 128:
                    raise ToolCallError('invalid tool call id')
                slot['id'] = call_id
            function = fragment.get('function')
            if function is None:
                continue
            if not isinstance(function, dict):
                raise ToolCallError('invalid tool function')
            name = function.get('name')
            if name is not None:
                if not isinstance(name, str) or len(name) > MAX_NAME:
                    raise ToolCallError('invalid tool name')
                slot['name'] += name
            arguments = function.get('arguments')
            if arguments is not None:
                if not isinstance(arguments, str):
                    raise ToolCallError('invalid tool arguments')
                slot['arguments'] += arguments
                if len(slot['arguments'].encode('utf-8')) > MAX_ARGUMENT_BYTES:
                    raise ToolCallError('tool arguments too large')

    def __bool__(self) -> bool:
        return bool(self._calls)

    def finish(self) -> List[Dict[str, object]]:
        """Return complete calls; every name and argument object is validated."""
        calls = []
        for index in sorted(self._calls):
            slot = self._calls[index]
            name = slot['name']
            if not _NAME.fullmatch(name):
                raise ToolCallError('invalid tool name')
            raw = slot['arguments'] or '{}'
            try:
                arguments = json.loads(raw)
            except ValueError:
                raise ToolCallError('tool arguments are not JSON') from None
            if not isinstance(arguments, dict):
                raise ToolCallError('tool arguments must be an object')
            calls.append({'id': slot['id'] or f'call_{index}', 'name': name,
                          'arguments': arguments})
        return calls
