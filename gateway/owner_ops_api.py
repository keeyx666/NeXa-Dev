"""Owner-only HTTP surface for the new control modules.

Every route requires a verified owner session. Nothing here can be reached by
a public-scoped session or an anonymous client, and no route returns a secret.
The handlers are thin: validation and state live in the modules themselves.
"""
from http import HTTPStatus
import json
import re
import sqlite3

from .chat_jobs_api import _BEARER, RequestError
from .validation import strict_json

ROOT = '/v1/owner'
_MAX_BODY = 128 * 1024


def _read(env):
    if env.get('CONTENT_TYPE', '').split(';', 1)[0].strip().lower() != 'application/json':
        raise RequestError(415, 'expected_json')
    size = env.get('CONTENT_LENGTH', '')
    if not re.fullmatch(r'[0-9]{1,10}', size):
        raise RequestError(400, 'invalid_body_length')
    length = int(size)
    if length > _MAX_BODY:
        raise RequestError(413, 'body_too_large')
    raw = env['wsgi.input'].read(length)
    if len(raw) != length:
        raise RequestError(400, 'invalid_body_length')
    return strict_json(raw)


def _reply(start, status, payload, extra=()):
    body = json.dumps(payload, ensure_ascii=True, separators=(',', ':')).encode('ascii')
    headers = [('Content-Type', 'application/json; charset=utf-8'),
               ('Cache-Control', 'no-store'), ('Content-Length', str(len(body))), *extra]
    if status == 401:
        headers.append(('WWW-Authenticate', 'Bearer'))
    start(f'{status} {HTTPStatus(status).phrase}', headers)
    return [body]


def with_owner_ops(application, *, authorize, permissions=None, knowledge=None,
                   automation=None, cost=None):
    """Mount owner-only control routes. Missing modules simply disable their routes."""
    routes = {}
    if permissions is not None:
        routes[ROOT + '/permissions'] = 'GET, POST, DELETE'
        routes[ROOT + '/permissions/audit'] = 'GET'
    if knowledge is not None:
        routes[ROOT + '/knowledge'] = 'GET, POST, DELETE'
        routes[ROOT + '/knowledge/search'] = 'GET'
        routes[ROOT + '/knowledge/reindex'] = 'POST'
    if automation is not None:
        routes[ROOT + '/automation'] = 'GET, POST, DELETE'
        routes[ROOT + '/automation/audit'] = 'GET'
        routes[ROOT + '/automation/runs'] = 'GET'
        routes[ROOT + '/automation/pause'] = 'POST'
        routes[ROOT + '/automation/resume'] = 'POST'
        routes[ROOT + '/automation/cancel'] = 'POST'
    if cost is not None:
        routes[ROOT + '/cost'] = 'GET, PUT'

    def dispatch(env, path, actor):
        method = env.get('REQUEST_METHOD')
        allow = routes[path]
        if method not in allow.split(', '):
            return 405, {'error': 'method_not_allowed'}, [('Allow', allow)]
        query = env.get('QUERY_STRING', '')
        if path == ROOT + '/permissions':
            if method == 'GET':
                return 200, {'grants': permissions.grants()}, []
            body = _read(env)
            if method == 'POST':
                if not isinstance(body, dict) or set(body) != {'actor', 'action', 'scope', 'ttl_seconds'}:
                    raise ValueError('Invalid payload')
                return 200, permissions.grant(body['actor'], body['action'], body['scope'],
                                              granted_by=actor,
                                              ttl_seconds=body['ttl_seconds']), []
            if not isinstance(body, dict) or set(body) != {'grant_id'}:
                raise ValueError('Invalid payload')
            return 200, permissions.revoke(body['grant_id'], revoked_by=actor), []
        if path == ROOT + '/permissions/audit':
            cursor = re.fullmatch(r'before=([0-9]{1,15})', query) if query else None
            if query and not cursor:
                raise ValueError('Invalid cursor')
            return 200, permissions.audit(before=int(cursor[1]) if cursor else 0), []
        if path == ROOT + '/knowledge/search':
            workspace = re.match(r'workspace=([A-Za-z0-9_.:-]{1,128})', query) if query else None
            if not workspace:
                raise ValueError('Workspace required')
            rest = query[len(workspace[0]):].lstrip('&')
            term = re.fullmatch(r'q=([^&]{1,512})', rest) if rest else None
            if not term:
                raise ValueError('Query required')
            return 200, {'hits': knowledge.search(workspace[1], term[1])}, []
        if path == ROOT + '/knowledge':
            if method == 'GET':
                workspace = re.fullmatch(r'workspace=([A-Za-z0-9_.:-]{1,128})', query) if query else None
                if query and not workspace:
                    raise ValueError('Invalid workspace')
                if not workspace:
                    raise ValueError('Workspace required')
                return 200, {'documents': knowledge.documents(workspace[1])}, []
            body = _read(env)
            if method == 'POST':
                if not isinstance(body, dict) or set(body) != {'workspace', 'doc_id', 'title', 'text'}:
                    raise ValueError('Invalid payload')
                return 200, knowledge.ingest(body['workspace'], body['doc_id'],
                                             body['title'], body['text']), []
            if not isinstance(body, dict) or set(body) != {'doc_id', 'workspace'}:
                raise ValueError('Invalid payload')
            return 200, knowledge.delete(body['doc_id'], workspace=body['workspace']), []
        if path == ROOT + '/knowledge/reindex':
            body = _read(env)
            if not isinstance(body, dict) or set(body) != {'doc_id'}:
                raise ValueError('Invalid payload')
            return 200, knowledge.reindex(body['doc_id']), []
        if path == ROOT + '/automation':
            if method == 'GET':
                return 200, {'schedules': automation.schedules()}, []
            body = _read(env)
            if method == 'DELETE':
                if not isinstance(body, dict) or set(body) != {'name'}:
                    raise ValueError('Invalid payload')
                return 200, automation.delete(body['name']), []
            if not isinstance(body, dict) or set(body) != {'name', 'action', 'interval_seconds'}:
                raise ValueError('Invalid payload')
            return 200, automation.create(body['name'], body['action'],
                                          body['interval_seconds']), []
        if path == ROOT + '/automation/runs':
            name = re.fullmatch(r'name=([a-z][a-z0-9_.-]{0,63})', query) if query else None
            if query and not name:
                raise ValueError('Invalid schedule name')
            return 200, {'runs': automation.runs(name[1] if name else None)}, []
        if path in (ROOT + '/automation/pause', ROOT + '/automation/resume',
                    ROOT + '/automation/cancel'):
            body = _read(env)
            if not isinstance(body, dict) or set(body) != {'name'}:
                raise ValueError('Invalid payload')
            action = path.rsplit('/', 1)[1]
            return 200, getattr(automation, action)(body['name']), []
        if path == ROOT + '/automation/audit':
            cursor = re.fullmatch(r'before=([0-9]{1,15})', query) if query else None
            if query and not cursor:
                raise ValueError('Invalid cursor')
            return 200, automation.audit(before=int(cursor[1]) if cursor else 0), []
        if path == ROOT + '/cost':
            if method == 'GET':
                return 200, cost.summary(), []
            body = _read(env)
            if not isinstance(body, dict) or set(body) != {'subject', 'period', 'limit_micros'}:
                raise ValueError('Invalid payload')
            return 200, cost.set_budget(body['subject'], body['period'],
                                        body['limit_micros']), []
        raise ValueError('Unknown route')

    def wrapped(env, start):
        path = env.get('PATH_INFO')
        if path not in routes:
            return application(env, start)
        match = _BEARER.fullmatch(env.get('HTTP_AUTHORIZATION', ''))
        try:
            actor = authorize(match[1]) if match else None
        except Exception:
            return _reply(start, 503, {'error': 'authentication_unavailable'})
        if not actor:
            return _reply(start, 401, {'error': 'owner_session_required'})
        try:
            status, payload, extra = dispatch(env, path, actor)
        except RequestError as exc:
            status, payload, extra = exc.status, {'error': exc.code}, []
        except (ValueError, RecursionError):
            status, payload, extra = 400, {'error': 'invalid_request'}, []
        except sqlite3.Error:
            status, payload, extra = 503, {'error': 'storage_unavailable'}, []
        except Exception:
            status, payload, extra = 500, {'error': 'internal_error'}, []
        return _reply(start, status, payload, extra)
    return wrapped
