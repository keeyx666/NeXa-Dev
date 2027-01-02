"""Owner-only discovery and explicit scoped tool invocation; default OFF."""

from .chat_jobs_api import _BEARER, RequestError
from .dev_access import _reply
from .owner_ops_api import _read
from .tools import ToolRegistryError, UnifiedToolRegistry

ROOT = '/v1/owner/tools'
ORIGINS = frozenset(('https://hainexa.com', 'https://dev.hainexa.com'))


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
        if env.get('HTTP_ORIGIN') not in (None, '', *ORIGINS):
            return _reply(start, 403, {'error': 'origin_denied'})
        if path == ROOT + '/call':
            if registry.stats()['execution'] == 'disabled':
                return _reply(start, 403, {'error': 'tool_execution_disabled'})
            if env.get('REQUEST_METHOD') != 'POST':
                return _reply(start, 405, {'error': 'method_not_allowed'}, [('Allow', 'POST')])
            # Never accept actor, policy, a grant, or a root from the request body.
            try:
                body = _read(env)
                if (not isinstance(body, dict) or set(body) != {'name', 'arguments', 'scope'}):
                    raise ValueError
                return _reply(start, 200, registry.call(body['name'], body['arguments'],
                                                         actor=actor, scope=body['scope']))
            except RequestError as exc:
                return _reply(start, exc.status, {'error': exc.code})
            except (ToolRegistryError, ValueError, TypeError, RecursionError):
                return _reply(start, 403, {'error': 'tool_denied'})
            except OSError:
                return _reply(start, 503, {'error': 'tool_unavailable'})
        if path not in (ROOT, ROOT + '/health'):
            return _reply(start, 404, {'error': 'not_found'})
        if env.get('REQUEST_METHOD') != 'GET':
            return _reply(start, 405, {'error': 'method_not_allowed'}, [('Allow', 'GET')])
        if path == ROOT + '/health':
            return _reply(start, 200, {'health': registry.health_snapshot()})
        return _reply(start, 200, {'fingerprint': registry.fingerprint(),
                                    'stats': registry.stats(),
                                    'tools': [registry.schema(s.name) for s in registry.specs()]})

    return wrapped
