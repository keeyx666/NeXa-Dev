"""Owner-only session revocation endpoints.

Routes (all require a verified owner session):

    POST /v1/owner/sessions/revoke   {"device": "..."}  or {"token": "..."}
    GET  /v1/owner/sessions/revoked  list revoked devices

The token itself is never stored: only its public signature is kept as the
revocation key. Responses never echo a token.
"""
import re

from .chat_jobs_api import _BEARER
from .dev_access import _reply
from .validation import strict_json


_LIMIT = 4096
_DEVICE = re.compile('[A-Za-z0-9_-]{1,64}', re.ASCII)


def _read_body(env):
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
    if not isinstance(data, dict) or not data:
        raise ValueError
    return data


def _expiry_of(token):
    """Best-effort expiry for pruning. Unknown values are kept until pruned."""
    try:
        parts = token.split('.')
        return float(int(parts[3]))
    except (ValueError, IndexError):
        return float(2 ** 31)


def with_session_revocation(application, *, authorize, revocations, verifier):
    """Wrap the gateway with owner-only revocation routes."""
    if not callable(authorize) or revocations is None or verifier is None:
        raise ValueError('Owner authorization and a revocation store are required')

    def wrapped(env, start):
        path = env.get('PATH_INFO')
        if path not in ('/v1/owner/sessions/revoke', '/v1/owner/sessions/revoked'):
            return application(env, start)
        match = _BEARER.fullmatch(env.get('HTTP_AUTHORIZATION', ''))
        try:
            subject = authorize(match[1]) if match else None
        except Exception:
            return _reply(start, 503, {'error': 'authentication_unavailable'})
        if not subject:
            return _reply(start, 401, {'error': 'owner_session_required'})
        method = env.get('REQUEST_METHOD')
        if path == '/v1/owner/sessions/revoked':
            if method not in ('GET', 'HEAD'):
                return _reply(start, 405, {'error': 'method_not_allowed'},
                              [('Allow', 'GET, HEAD')])
            return _reply(start, 200, {'devices': revocations.devices()})
        if method != 'POST':
            return _reply(start, 405, {'error': 'method_not_allowed'}, [('Allow', 'POST')])
        if env.get('CONTENT_TYPE', '').split(';', 1)[0].strip().lower() != 'application/json':
            return _reply(start, 415, {'error': 'expected_json'})
        try:
            data = _read_body(env)
        except OverflowError:
            return _reply(start, 413, {'error': 'body_too_large'})
        except (ValueError, RecursionError):
            return _reply(start, 400, {'error': 'invalid_submission'})
        device = data.get('device')
        token = data.get('token')
        if device is not None and token is not None:
            return _reply(start, 400, {'error': 'invalid_submission'})
        if device is not None:
            if not isinstance(device, str) or not _DEVICE.fullmatch(device):
                return _reply(start, 400, {'error': 'invalid_device'})
            revocations.revoke_device(device)
            return _reply(start, 200, {'revoked': 'device'})
        if token is not None:
            if not isinstance(token, str) or not token:
                return _reply(start, 400, {'error': 'invalid_token'})
            token_id = verifier.token_id(token)
            if not token_id:
                return _reply(start, 400, {'error': 'invalid_token'})
            revocations.revoke_token(token_id, _expiry_of(token))
            return _reply(start, 200, {'revoked': 'token'})
        return _reply(start, 400, {'error': 'invalid_submission'})

    return wrapped
