"""Owner-only HTTP surface for the autonomous task ledger (Batch 16).

Every route requires a verified owner session. A public-scoped session or an
anonymous client never reaches this module. The handlers are thin: validation
and state live in ``gateway.orchestrator``.

Safety invariants carried over from the ledger:

* creating a task never runs it; the worker advances it through the existing
  provider and policy boundaries;
* a sensitive step stops at ``waiting_approval`` until the owner approves the
  exact action, and approval is bound to that action;
* no route returns a secret, a provider body or another owner's task.
"""
from http import HTTPStatus
import json
import re
import sqlite3

from .chat_jobs_api import _BEARER, RequestError
from .orchestrator import Conflict, Orchestrator
from .validation import strict_json

ROOT = '/v1/owner/tasks'
_ITEM = re.compile(r'/v1/owner/tasks/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})'
                   r'(?:/(cancel|pause|resume|approve|audit))?\Z')
_MAX_BODY = 128 * 1024
_PAGE = 50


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


def with_owner_tasks(application, *, authorize, orchestrator, owner_subject):
    """Mount owner-only task routes. Missing orchestrator disables the routes."""
    if not isinstance(orchestrator, Orchestrator):
        raise TypeError('Orchestrator ledger required')

    def dispatch(env, path, actor):
        method = env.get('REQUEST_METHOD')
        item = _ITEM.fullmatch(path)
        if path == ROOT:
            if method == 'GET':
                return 200, {'tasks': orchestrator.tasks()}, []
            if method != 'POST':
                return 405, {'error': 'method_not_allowed'}, [('Allow', 'GET, POST')]
            body = _read(env)
            if not isinstance(body, dict) or set(body) != {'task_id', 'goal', 'plan', 'budget'}:
                raise ValueError('Invalid payload')
            created = orchestrator.create(
                actor, body['task_id'], body['goal'], body['plan'], body['budget'],
                allows=lambda subject, _task: subject == owner_subject)
            return 200, created, []
        if item is None:
            raise ValueError('Unknown route')
        task_id, action = item[1], item[2]
        if action is None:
            if method != 'GET':
                return 405, {'error': 'method_not_allowed'}, [('Allow', 'GET')]
            task = orchestrator.get(task_id)
            if task is None or task['owner'] != actor:
                return 404, {'error': 'not_found'}, []
            return 200, task, []
        if action == 'audit':
            if method != 'GET':
                return 405, {'error': 'method_not_allowed'}, [('Allow', 'GET')]
            query = env.get('QUERY_STRING', '')
            cursor = re.fullmatch(r'before=([0-9]{1,15})', query) if query else None
            if query and not cursor:
                raise ValueError('Invalid cursor')
            task = orchestrator.get(task_id)
            if task is None or task['owner'] != actor:
                return 404, {'error': 'not_found'}, []
            return 200, orchestrator.audit(task_id, before=int(cursor[1]) if cursor else 0), []
        if method != 'POST':
            return 405, {'error': 'method_not_allowed'}, [('Allow', 'POST')]
        if action == 'approve':
            body = _read(env)
            if not isinstance(body, dict) or set(body) != {'action'}:
                raise ValueError('Invalid payload')
            return 200, orchestrator.approve(actor, task_id, body['action']), []
        if action == 'resume':
            # Resume only re-queues a paused task; the worker still advances it
            # through the existing provider and policy boundaries.
            task = orchestrator.get(task_id)
            if task is None or task['owner'] != actor:
                return 404, {'error': 'not_found'}, []
            if task['status'] != 'paused':
                return 409, {'error': 'task_not_paused'}, []
            with orchestrator.jobs.transaction() as db:
                db.execute("UPDATE nexa_tasks SET status='queued', updated=? WHERE task_id=?",
                           (orchestrator.clock(), task_id))
                orchestrator._audit(db, task_id, 'report', actor, 'resume', '{}')
            return 200, orchestrator.get(task_id), []
        if action == 'cancel':
            result = orchestrator.cancel(actor, task_id)
        else:
            result = orchestrator.pause(actor, task_id)
        if result is None or result['owner'] != actor:
            return 404, {'error': 'not_found'}, []
        return 200, result, []

    def wrapped(env, start):
        path = env.get('PATH_INFO')
        if path != ROOT and not path.startswith(ROOT + '/'):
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
        except Conflict:
            status, payload, extra = 409, {'error': 'task_id_conflict'}, []
        except PermissionError:
            status, payload, extra = 403, {'error': 'task_not_allowed'}, []
        except (ValueError, RecursionError):
            status, payload, extra = 400, {'error': 'invalid_request'}, []
        except sqlite3.Error:
            status, payload, extra = 503, {'error': 'storage_unavailable'}, []
        except Exception:
            status, payload, extra = 500, {'error': 'internal_error'}, []
        return _reply(start, status, payload, extra)
    return wrapped
