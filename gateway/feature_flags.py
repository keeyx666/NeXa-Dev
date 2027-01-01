"""Feature Flag Engine: revisioned, audited, kill-switchable server-side flags.

A flag is a policy input, never an authorization grant. The policy layer still
enforces authentication, entitlement and model policy; a flag can only narrow
behaviour, never widen it. Every write is revisioned, audited and reversible.

Flag shape (stored as JSON):

    {"enabled": bool, "rollout": int 0..100, "segments": [subject, ...]}

Evaluation is deterministic: a subject in ``segments`` is always included, and
otherwise the subject is bucketed by SHA-256 of ``name:subject`` so the same
subject always lands in the same bucket for the same flag.
"""
from contextlib import closing
from hashlib import sha256
from http import HTTPStatus
import json
import re
import sqlite3
import time

from .chat_jobs_api import _BEARER, RequestError
from .validation import strict_json

ROOT = '/v1/owner/feature-flags'
_PAGE = 50
_MAX_BODY = 128 * 1024
_MAX_FLAGS = 256
_NAME = re.compile(r'[a-z][a-z0-9_.-]{0,63}', re.ASCII)
_MAX_SEGMENTS = 512


class StaleRevision(Exception):
    """The owner needs to refresh before attempting a new write."""


def _revision(value):
    return type(value) is int and 0 <= value <= 10**15 - 1


def _name(value):
    return isinstance(value, str) and bool(_NAME.fullmatch(value))


def _segments(values):
    if not isinstance(values, list) or len(values) > _MAX_SEGMENTS:
        raise ValueError('Invalid segments')
    if any(not isinstance(v, str) or not 1 <= len(v) <= 256 or v != v.strip()
           or not v.isprintable() for v in values):
        raise ValueError('Invalid segment subject')
    if len(set(values)) != len(values):
        raise ValueError('Duplicate segment subject')
    return sorted(values)


def _flag(value):
    if not isinstance(value, dict) or set(value) != {'enabled', 'rollout', 'segments'}:
        raise ValueError('Invalid flag')
    if type(value['enabled']) is not bool:
        raise ValueError('Invalid flag enabled')
    rollout = value['rollout']
    if type(rollout) is not int or not 0 <= rollout <= 100:
        raise ValueError('Invalid rollout percentage')
    return {'enabled': value['enabled'], 'rollout': rollout,
            'segments': _segments(value['segments'])}


def _flags(value):
    if not isinstance(value, dict) or len(value) > _MAX_FLAGS:
        raise ValueError('Invalid flag map')
    prepared = {}
    for name, flag in value.items():
        if not _name(name):
            raise ValueError('Invalid flag name')
        prepared[name] = _flag(flag)
    return prepared


def bucket(name, subject):
    """Deterministic 0..99 bucket for a subject on one flag."""
    digest = sha256(('%s:%s' % (name, subject)).encode('utf-8')).hexdigest()
    return int(digest[:8], 16) % 100


def evaluate(flags, name, subject):
    """True only when the flag exists, is enabled and includes this subject."""
    flag = flags.get(name)
    if not isinstance(flag, dict) or flag.get('enabled') is not True:
        return False
    if not isinstance(subject, str) or not subject:
        return False
    if subject in flag.get('segments', ()):
        return True
    rollout = flag.get('rollout', 0)
    if type(rollout) is not int or rollout <= 0:
        return False
    return bucket(name, subject) < rollout


class FeatureFlags:
    """Durable flag ledger. Owner approval is explicit, never inferred."""

    def __init__(self, jobs, *, clock=time.time):
        self.jobs = jobs
        self.clock = clock
        with jobs.transaction() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS feature_flag_revisions (
                         revision INTEGER PRIMARY KEY, actor TEXT NOT NULL,
                         created_at INTEGER NOT NULL, flags TEXT NOT NULL,
                         action TEXT NOT NULL, restored_from INTEGER)''')

    @staticmethod
    def _current(db):
        row = db.execute('SELECT revision, flags FROM feature_flag_revisions '
                         'ORDER BY revision DESC LIMIT 1').fetchone()
        return {'revision': row[0], 'flags': json.loads(row[1])} if row else {'revision': 0, 'flags': {}}

    def current(self):
        with closing(self.jobs.connect()) as db:
            return self._current(db)

    def flags(self):
        return self.current()['flags']

    def enabled(self, name, subject):
        """Read-only evaluation used by policy layers. Never raises on bad input."""
        try:
            return evaluate(self.flags(), name, subject)
        except Exception:
            return False

    def save(self, actor, base, *, flags=None, restore=None):
        if not _revision(base) or (restore is None and flags is None):
            raise ValueError('Invalid revision or flags')
        if restore is None:
            flags = _flags(flags)
        elif not _revision(restore) or not restore < base:
            raise ValueError('Invalid rollback target')
        with self.jobs.transaction() as db:
            previous, = db.execute('SELECT COALESCE(MAX(revision), 0) FROM feature_flag_revisions').fetchone()
            if previous != base:
                raise StaleRevision
            if restore is not None:
                row = db.execute('SELECT flags FROM feature_flag_revisions WHERE revision=?',
                                 (restore,)).fetchone()
                if restore != 0 and row is None:
                    raise ValueError('Unknown rollback revision')
                flags = _flags({} if restore == 0 else json.loads(row[0]))
            revision = previous + 1
            if not _revision(revision):
                raise ValueError('Revision out of range')
            db.execute('INSERT INTO feature_flag_revisions VALUES (?, ?, ?, ?, ?, ?)',
                       (revision, actor, int(self.clock()),
                        json.dumps(flags, ensure_ascii=False, separators=(',', ':')),
                        'update' if restore is None else 'rollback', restore))
        return {'revision': revision, 'flags': flags}

    def kill(self, actor, base, name):
        """Emergency kill switch: disable one flag immediately, keeping its segments."""
        if not _name(name):
            raise ValueError('Invalid flag name')
        current = self.current()
        if current['revision'] != base:
            raise StaleRevision
        flags = dict(current['flags'])
        existing = flags.get(name, {'enabled': False, 'rollout': 0, 'segments': []})
        flags[name] = {'enabled': False, 'rollout': 0, 'segments': existing.get('segments', [])}
        return self.save(actor, base, flags=flags)

    def audit(self, before):
        with closing(self.jobs.connect()) as db:
            rows = db.execute('''SELECT revision, actor, created_at, action, restored_from
                                 FROM feature_flag_revisions WHERE revision < ?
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
    return strict_json(raw)


def with_feature_flags(application, store, *, authorize):
    routes = {ROOT: 'GET, PUT', ROOT + '/audit': 'GET',
              ROOT + '/rollback': 'POST', ROOT + '/kill': 'POST'}

    def dispatch(env, path):
        match = _BEARER.fullmatch(env.get('HTTP_AUTHORIZATION', ''))
        actor = authorize(match[1]) if match else None
        if not actor:
            return 401, {'error': 'owner_flag_session_required'}, [('WWW-Authenticate', 'Bearer')]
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
        if path == ROOT + '/kill':
            if not isinstance(body, dict) or set(body) != {'expected_revision', 'name'}:
                raise ValueError('Invalid payload')
            return 200, store.kill(actor, body['expected_revision'], body['name']), []
        key = 'flags' if method == 'PUT' else 'target_revision'
        if not isinstance(body, dict) or set(body) != {'expected_revision', key}:
            raise ValueError('Invalid payload')
        if method == 'POST' and not _revision(body[key]):
            raise ValueError('Invalid rollback target')
        change = {'flags': body[key]} if method == 'PUT' else {'restore': body[key]}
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
            status, result, extra = 400, {'error': 'invalid_flag_request'}, []
        except sqlite3.Error:
            status, result, extra = 503, {'error': 'flags_unavailable'}, []
        except Exception:
            status, result, extra = 500, {'error': 'internal_error'}, []
        body = json.dumps(result, ensure_ascii=True, separators=(',', ':')).encode('ascii')
        start(f'{status} {HTTPStatus(status).phrase}', [('Content-Type', 'application/json; charset=utf-8'),
              ('Cache-Control', 'no-store'), ('Content-Length', str(len(body))), *extra])
        return [body]
    return wrapped
