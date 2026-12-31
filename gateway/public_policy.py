"""Opt-in owner policy for future Nexa public clients; does not expose public inference."""
from contextlib import closing
from http import HTTPStatus
import json
import re
import sqlite3
import time

from .chat_jobs_api import _BEARER, RequestError

ROOT = '/v1/owner/public-policy'
_FEATURES = ('chat', 'attachments', 'workspaces')
_PAGE = 50
_MAX_BODY = 128 * 1024


class StaleRevision(Exception):
    """The owner needs to refresh before attempting a new write."""


def _revision(value):
    return type(value) is int and 0 <= value <= 10**15 - 1


def _ids(values, count, units):
    if not isinstance(values, list) or len(values) > count:
        raise ValueError('Invalid list')
    if any(not isinstance(v, str) or not 1 <= len(v) <= units or v != v.strip()
           or not v.isprintable() for v in values):
        raise ValueError('Invalid identifier')
    if len(set(values)) != len(values):
        raise ValueError('Duplicate identifier')
    return sorted(values)


def _initial():
    return {'models': [], 'subjects': [], 'features': dict.fromkeys(_FEATURES, False)}


class PublicPolicy:
    def __init__(self, jobs, approved, *, clock=time.time):
        self.jobs = jobs
        self.approved = frozenset(approved)
        self.clock = clock
        with jobs.transaction() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS public_policy_revisions (
                         revision INTEGER PRIMARY KEY, actor TEXT NOT NULL,
                         created_at INTEGER NOT NULL, policy TEXT NOT NULL,
                         action TEXT NOT NULL, restored_from INTEGER)''')

    @staticmethod
    def _current(db):
        row = db.execute('SELECT revision, policy FROM public_policy_revisions ORDER BY revision DESC LIMIT 1').fetchone()
        return {'revision': row[0], 'policy': json.loads(row[1])} if row else {'revision': 0, 'policy': _initial()}

    def current(self):
        with closing(self.jobs.connect()) as db:
            return self._current(db)

    def _validate(self, policy):
        if not isinstance(policy, dict) or set(policy) != {'models', 'subjects', 'features'}:
            raise ValueError('Invalid policy')
        models = _ids(policy['models'], 128, 160)
        if not self.approved.issuperset(models):
            raise ValueError('Model not approved by server')
        flags = policy['features']
        if not isinstance(flags, dict) or set(flags) != set(_FEATURES) or any(type(v) is not bool for v in flags.values()):
            raise ValueError('Invalid feature flags')
        return {'models': models, 'subjects': _ids(policy['subjects'], 256, 256), 'features': flags}

    def save(self, actor, base, *, policy=None, restore=None):
        if not _revision(base) or (restore is None and policy is None):
            raise ValueError('Invalid revision or policy')
        if restore is None:
            policy = self._validate(policy)
        elif not _revision(restore) or not restore < base:
            raise ValueError('Invalid rollback target')
        with self.jobs.transaction() as db:
            previous, = db.execute('SELECT COALESCE(MAX(revision), 0) FROM public_policy_revisions').fetchone()
            if previous != base:
                raise StaleRevision
            if restore is not None:
                row = db.execute('SELECT policy FROM public_policy_revisions WHERE revision=?', (restore,)).fetchone()
                if restore != 0 and row is None:
                    raise ValueError('Unknown rollback revision')
                policy = self._validate(_initial() if restore == 0 else json.loads(row[0]))
            revision = previous + 1
            if not _revision(revision):
                raise ValueError('Revision out of range')
            db.execute('INSERT INTO public_policy_revisions VALUES (?, ?, ?, ?, ?, ?)',
                       (revision, actor, int(self.clock()), json.dumps(policy, ensure_ascii=False, separators=(',', ':')),
                        'update' if restore is None else 'rollback', restore))
        return {'revision': revision, 'policy': policy}

    def audit(self, before):
        with closing(self.jobs.connect()) as db:
            rows = db.execute('''SELECT revision, actor, created_at, action, restored_from
                                 FROM public_policy_revisions WHERE revision < ?
                                 ORDER BY revision DESC LIMIT ?''', (before, _PAGE + 1)).fetchall()
        return {'events': [dict(row) for row in rows[:_PAGE]],
                'next_before': rows[_PAGE - 1]['revision'] if len(rows) > _PAGE else None}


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
    return json.loads(raw.decode('utf-8'))


def with_public_policy(application, store, *, authorize):
    """Wrap only the policy endpoints; the caller authenticates the configured owner."""
    routes = {ROOT: 'GET, PUT', ROOT + '/audit': 'GET', ROOT + '/rollback': 'POST'}

    def dispatch(env, path):
        match = _BEARER.fullmatch(env.get('HTTP_AUTHORIZATION', ''))
        actor = authorize(match[1]) if match else None
        if not actor:
            return 401, {'error': 'owner_policy_session_required'}, [('WWW-Authenticate', 'Bearer')]
        method = env.get('REQUEST_METHOD')
        allow = routes[path]
        if method not in allow.split(', '):
            return 405, {'error': 'method_not_allowed'}, [('Allow', allow)]
        if path == ROOT + '/audit':
            query = env.get('QUERY_STRING', '')
            cursor = re.fullmatch(r'before=([1-9][0-9]{0,14})', query) if query else None
            if query and not cursor:
                raise ValueError('Invalid cursor')
            return 200, store.audit(int(cursor[1]) if cursor else 10**15), []
        if method == 'GET':
            return 200, store.current(), []
        body = _read(env)
        key = 'policy' if method == 'PUT' else 'target_revision'
        if not isinstance(body, dict) or set(body) != {'expected_revision', key}:
            raise ValueError('Invalid payload')
        if method == 'POST' and not _revision(body[key]):
            raise ValueError('Invalid rollback target')
        change = {'policy': body[key]} if method == 'PUT' else {'restore': body[key]}
        return 200, store.save(actor, body['expected_revision'], **change), []

    def wrapped(env, start):
        path = env.get('PATH_INFO')
        if path not in routes:
            return application(env, start)
        try:
            status, result, extra = dispatch(env, path)
        except RequestError as exc:
            status, result, extra = exc.status, {'error': exc.code}, []
        except StaleRevision:
            status, result, extra = 409, {'error': 'stale_revision'}, []
        except (ValueError, RecursionError):
            status, result, extra = 400, {'error': 'invalid_policy_request'}, []
        except sqlite3.Error:
            status, result, extra = 503, {'error': 'policy_unavailable'}, []
        except Exception:
            status, result, extra = 500, {'error': 'internal_error'}, []
        body = json.dumps(result, ensure_ascii=True, separators=(',', ':')).encode('ascii')
        start(f'{status} {HTTPStatus(status).phrase}', [('Content-Type', 'application/json; charset=utf-8'),
              ('Cache-Control', 'no-store'), ('Content-Length', str(len(body))), *extra])
        return [body]

    return wrapped
