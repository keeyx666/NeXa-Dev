"""Opt-in, owner-only read-only tool capability discovery (no execution)."""

from .chat_jobs_api import _BEARER
from .dev_access import _reply
from .tools import UnifiedToolRegistry

ROOT = '/v1/owner/tools'


def with_tool_registry(application, *, authorize, registry: UnifiedToolRegistry):
    if not callable(authorize) or not isinstance(registry, UnifiedToolRegistry):
        raise ValueError('verified owner authorization and registry are required')

    def wrapped(env, start):
        path = env.get('PATH_INFO')
        if path != ROOT and not (isinstance(path, str) and path.startswith(ROOT + '/')):
            return application(env, start)
        match = _BEARER.fullmatch(env.get('HTTP_AUTHORIZATION', ''))
        try:
            actor = authorize(match[1]) if match else None
        except Exception:
            return _reply(start, 503, {'error': 'authentication_unavailable'})
        if not actor:
            return _reply(start, 401, {'error': 'owner_session_required'})
        if path == ROOT + '/call':
            return _reply(start, 403, {'error': 'tool_execution_disabled'})
        if path not in (ROOT, ROOT + '/health'):
            return _reply(start, 404, {'error': 'not_found'})
        if env.get('REQUEST_METHOD') != 'GET':
            return _reply(start, 405, {'error': 'method_not_allowed'}, [('Allow', 'GET')])
        if path == ROOT + '/health':
            return _reply(start, 200, {'health': registry.health_snapshot()})
        return _reply(start, 200, {'fingerprint': registry.fingerprint(),
                                    'stats': registry.stats(),
                                    'tools': [s.schema() for s in registry.specs()]})

    return wrapped
