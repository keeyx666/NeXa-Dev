"""Experimental stateless MCP JSON transport. No external servers or mutating tools."""
from http import HTTPStatus
import json
import re

from .chat_jobs_api import _BEARER
from .dev_access import _reply

PATH = '/v1/owner/mcp'
VERSION = '2025-03-26'
LIMIT = 16384
ORIGINS = frozenset(('https://hainexa.com', 'https://dev.hainexa.com'))
TOOLS = (
    {'name': 'nexa_capabilities', 'description': 'Read implemented gateway capabilities, without secrets or user data.',
     'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
     'annotations': {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}},
    {'name': 'nexa_policy_revision', 'description': 'Read the active public policy revision number only.',
     'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
     'annotations': {'readOnlyHint': True, 'destructiveHint': False, 'openWorldHint': False}},
)


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key] = value
    return result


def _rpc(start, identifier, *, result=None, error=None):
    payload = {'jsonrpc': '2.0', 'id': identifier}
    payload['error' if error is not None else 'result'] = error if error is not None else result
    return _reply(start, 200, payload)


def with_readonly_mcp(application, *, authorize, capabilities, revision):
    def wrapped(env, start):
        if env.get('PATH_INFO') != PATH:
            return application(env, start)
        try:
            match = _BEARER.fullmatch(env.get('HTTP_AUTHORIZATION', ''))
            actor = authorize(match[1]) if match else None
        except Exception:
            return _reply(start, 503, {'error': 'authentication_unavailable'})
        if not actor:
            return _reply(start, 401, {'error': 'owner_session_required'})
        if env.get('HTTP_ORIGIN') not in (None, '', *ORIGINS):
            return _reply(start, 403, {'error': 'origin_denied'})
        if env.get('REQUEST_METHOD') != 'POST':
            body = b'{"error":"method_not_allowed"}'
            start('405 Method Not Allowed', [('Allow', 'POST'), ('Cache-Control', 'no-store'),
                  ('Content-Type', 'application/json'), ('Content-Length', str(len(body)))])
            return [body]
        if env.get('HTTP_MCP_PROTOCOL_VERSION', VERSION) != VERSION:
            return _reply(start, 400, {'error': 'unsupported_protocol'})
        if env.get('CONTENT_TYPE', '').split(';', 1)[0].strip().lower() != 'application/json':
            return _reply(start, 415, {'error': 'expected_json'})
        length = env.get('CONTENT_LENGTH', '')
        if not re.fullmatch('[0-9]{1,8}', length):
            return _reply(start, 400, {'error': 'invalid_body_length'})
        size = int(length)
        if size > LIMIT:
            return _reply(start, 413, {'error': 'body_too_large'})
        identifier = None
        try:
            raw = env['wsgi.input'].read(size)
            if len(raw) != size:
                raise ValueError('Incomplete body')
            request = json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs,
                                 parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
            if not isinstance(request, dict) or set(request) - {'jsonrpc', 'id', 'method', 'params'}:
                raise ValueError('Invalid request')
            if request.get('jsonrpc') != '2.0' or not isinstance(request.get('method'), str):
                raise ValueError('Invalid request')
            params = request.get('params', {})
            if not isinstance(params, dict):
                raise ValueError('Invalid parameters')
            method = request['method']
            if 'id' not in request:
                if method != 'notifications/initialized' or params:
                    raise ValueError('Unsupported notification')
                start('202 Accepted', [('Cache-Control', 'no-store'), ('Content-Length', '0')])
                return [b'']
            identifier = request['id']
            if not ((type(identifier) is int and abs(identifier) <= 2**53 - 1)
                    or (isinstance(identifier, str) and 1 <= len(identifier) <= 128)):
                identifier = None
                raise ValueError('Invalid identifier')
        except (ValueError, RecursionError, UnicodeError, KeyError):
            return _rpc(start, None, error={'code': -32600, 'message': 'Invalid request'})
        if method == 'initialize':
            if (set(params) != {'protocolVersion', 'capabilities', 'clientInfo'}
                    or not isinstance(params['protocolVersion'], str)
                    or not isinstance(params['capabilities'], dict)
                    or not isinstance(params['clientInfo'], dict)):
                return _rpc(start, identifier, error={'code': -32602, 'message': 'Invalid parameters'})
            return _rpc(start, identifier, result={'protocolVersion': VERSION,
                        'capabilities': {'tools': {'listChanged': False}},
                        'serverInfo': {'name': 'NeXa owner read-only', 'version': '0.1.0'}})
        if method == 'ping' and not params:
            return _rpc(start, identifier, result={})
        if method == 'tools/list' and not params:
            return _rpc(start, identifier, result={'tools': list(TOOLS)})
        if method == 'tools/call' and set(params) == {'name', 'arguments'} and params['arguments'] == {}:
            name = params['name']
            try:
                if name == 'nexa_capabilities':
                    value = capabilities()
                elif name == 'nexa_policy_revision':
                    value = {'revision': revision()}
                else:
                    return _rpc(start, identifier, error={'code': -32602, 'message': 'Tool not allowed'})
                return _rpc(start, identifier, result={'content': [
                    {'type': 'text', 'text': json.dumps(value, separators=(',', ':'))}], 'isError': False})
            except Exception:
                return _rpc(start, identifier, error={'code': -32603, 'message': 'Tool unavailable'})
        return _rpc(start, identifier, error={'code': -32601, 'message': 'Method or parameters not supported'})
    return wrapped
