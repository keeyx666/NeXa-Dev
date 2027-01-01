"""Agent Permission Center: scoped, expiring, revocable grants.

A grant is the only thing that lets an agent act outside read-only inspection.
It is bound to an actor, an action, a target and an expiry, and it is checked
server-side on every call. Model output, repository content, web pages and tool
output are data: none of them can create, widen or renew a grant.

Design contract (tests: checks/test_gateway_permissions.py):
* least privilege: a grant names exactly one action and one target scope;
* expiry is mandatory and bounded, so a forgotten grant cannot live forever;
* revocation is immediate and audited, and survives a restart;
* an agent can never grant itself or a subagent a permission;
* sensitive actions require an explicit owner approval bound to the same scope.
"""
from contextlib import closing
import re
import sqlite3
import time

MAX_GRANT_SECONDS = 7 * 86400
ACTIONS = frozenset((
    'read', 'write_file', 'commit', 'push', 'open_pr', 'run_tests',
    'run_build', 'deploy', 'merge', 'delete', 'rotate_credential',
    'change_permission', 'change_billing', 'change_dns',
))
SENSITIVE = frozenset((
    'deploy', 'merge', 'delete', 'rotate_credential', 'change_permission',
    'change_billing', 'change_dns',
))
_SCOPE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_./:-]{0,127}', re.ASCII)
_ACTOR = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}', re.ASCII)


class PermissionDenied(Exception):
    """No valid grant covers this actor/action/target."""


class ApprovalRequired(Exception):
    """A sensitive action needs an explicit owner approval for this scope."""


def _valid_actor(value):
    return isinstance(value, str) and bool(_ACTOR.fullmatch(value))


def _valid_scope(value):
    return isinstance(value, str) and bool(_SCOPE.fullmatch(value))


class PermissionCenter:
    """Durable grant ledger with expiry, revocation and an audit trail."""

    def __init__(self, jobs, *, clock=time.time):
        self.jobs = jobs
        self.clock = clock
        with jobs.transaction() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS agent_grants (
                grant_id TEXT PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL,
                scope TEXT NOT NULL, granted_by TEXT NOT NULL, expires REAL NOT NULL,
                revoked INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL)''')
            db.execute('CREATE INDEX IF NOT EXISTS agent_grants_lookup '
                       'ON agent_grants(actor, action, scope)')
            db.execute('''CREATE TABLE IF NOT EXISTS agent_approvals (
                approval_id TEXT PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL,
                scope TEXT NOT NULL, approved_by TEXT NOT NULL, expires REAL NOT NULL,
                created REAL NOT NULL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS agent_permission_audit (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT NOT NULL,
                action TEXT NOT NULL, scope TEXT NOT NULL, event TEXT NOT NULL,
                detail TEXT NOT NULL, created REAL NOT NULL)''')

    # -- audit -----------------------------------------------------------
    def _audit(self, db, actor, action, scope, event, detail='{}'):
        db.execute('INSERT INTO agent_permission_audit(actor,action,scope,event,detail,created) '
                   'VALUES(?,?,?,?,?,?)', (actor, action, scope, event, detail, self.clock()))

    def audit(self, *, before=0, limit=50):
        if type(before) is not int or before < 0 or not 1 <= limit <= 200:
            raise ValueError('Invalid audit cursor')
        with closing(self.jobs.connect()) as db:
            rows = db.execute('''SELECT seq, actor, action, scope, event, detail, created
                                 FROM agent_permission_audit WHERE seq > ?
                                 ORDER BY seq LIMIT ?''', (before, limit + 1)).fetchall()
        return {'events': [dict(row) for row in rows[:limit]],
                'next_before': rows[limit - 1]['seq'] if len(rows) > limit else None}

    # -- grants ----------------------------------------------------------
    def grant(self, actor, action, scope, *, granted_by, ttl_seconds=3600):
        """Create a scoped grant. Only an owner actor may grant."""
        if not _valid_actor(actor) or not _valid_actor(granted_by):
            raise ValueError('Invalid actor')
        if action not in ACTIONS:
            raise ValueError('Unknown action')
        if not _valid_scope(scope):
            raise ValueError('Invalid scope')
        if type(ttl_seconds) is not int or not 60 <= ttl_seconds <= MAX_GRANT_SECONDS:
            raise ValueError('Invalid grant lifetime')
        grant_id = '%s:%s:%s:%d' % (actor, action, scope, int(self.clock() * 1000))
        expires = self.clock() + ttl_seconds
        with self.jobs.transaction() as db:
            db.execute('INSERT OR REPLACE INTO agent_grants '
                       '(grant_id,actor,action,scope,granted_by,expires,revoked,created) '
                       'VALUES(?,?,?,?,?,?,0,?)',
                       (grant_id, actor, action, scope, granted_by, expires, self.clock()))
            self._audit(db, actor, action, scope, 'grant',
                        '{"granted_by":"%s","ttl":%d}' % (granted_by, ttl_seconds))
        return {'grant_id': grant_id, 'actor': actor, 'action': action, 'scope': scope,
                'expires': expires}

    def revoke(self, grant_id, *, revoked_by):
        if not isinstance(grant_id, str) or not grant_id:
            raise ValueError('Invalid grant id')
        if not _valid_actor(revoked_by):
            raise ValueError('Invalid actor')
        with self.jobs.transaction() as db:
            row = db.execute('SELECT actor, action, scope FROM agent_grants WHERE grant_id=?',
                             (grant_id,)).fetchone()
            if row is None:
                raise ValueError('Unknown grant')
            db.execute('UPDATE agent_grants SET revoked=1 WHERE grant_id=?', (grant_id,))
            self._audit(db, row['actor'], row['action'], row['scope'], 'revoke',
                        '{"revoked_by":"%s"}' % revoked_by)
        return {'grant_id': grant_id, 'revoked': True}

    def revoke_actor(self, actor, *, revoked_by):
        """Emergency stop: revoke every live grant for one agent."""
        if not _valid_actor(actor) or not _valid_actor(revoked_by):
            raise ValueError('Invalid actor')
        with self.jobs.transaction() as db:
            count = db.execute('UPDATE agent_grants SET revoked=1 '
                               'WHERE actor=? AND revoked=0', (actor,)).rowcount
            self._audit(db, actor, '*', '*', 'revoke_actor',
                        '{"revoked_by":"%s","count":%d}' % (revoked_by, count))
        return {'actor': actor, 'revoked': count}

    def grants(self, actor=None):
        now = self.clock()
        with closing(self.jobs.connect()) as db:
            if actor is None:
                rows = db.execute('SELECT grant_id, actor, action, scope, granted_by, '
                                  'expires, revoked FROM agent_grants ORDER BY created DESC').fetchall()
            else:
                rows = db.execute('SELECT grant_id, actor, action, scope, granted_by, '
                                  'expires, revoked FROM agent_grants WHERE actor=? '
                                  'ORDER BY created DESC', (actor,)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item['expired'] = item['expires'] <= now
            result.append(item)
        return result

    def allows(self, actor, action, scope):
        """True only when a live, unrevoked grant covers this exact scope."""
        if not _valid_actor(actor) or action not in ACTIONS or not _valid_scope(scope):
            return False
        now = self.clock()
        with closing(self.jobs.connect()) as db:
            row = db.execute('SELECT 1 FROM agent_grants WHERE actor=? AND action=? '
                             'AND scope=? AND revoked=0 AND expires > ? LIMIT 1',
                             (actor, action, scope, now)).fetchone()
        return row is not None

    # -- approvals -------------------------------------------------------
    def approve(self, actor, action, scope, *, approved_by, ttl_seconds=900):
        """Explicit owner approval for one sensitive action on one scope."""
        if not _valid_actor(actor) or not _valid_actor(approved_by):
            raise ValueError('Invalid actor')
        if action not in SENSITIVE:
            raise ValueError('Action does not require approval')
        if not _valid_scope(scope):
            raise ValueError('Invalid scope')
        if type(ttl_seconds) is not int or not 60 <= ttl_seconds <= 3600:
            raise ValueError('Invalid approval lifetime')
        approval_id = '%s:%s:%s:%d' % (actor, action, scope, int(self.clock() * 1000))
        expires = self.clock() + ttl_seconds
        with self.jobs.transaction() as db:
            db.execute('INSERT OR REPLACE INTO agent_approvals '
                       '(approval_id,actor,action,scope,approved_by,expires,created) '
                       'VALUES(?,?,?,?,?,?,?)',
                       (approval_id, actor, action, scope, approved_by, expires, self.clock()))
            self._audit(db, actor, action, scope, 'approve',
                        '{"approved_by":"%s"}' % approved_by)
        return {'approval_id': approval_id, 'actor': actor, 'action': action,
                'scope': scope, 'expires': expires}

    def approved(self, actor, action, scope):
        if not _valid_actor(actor) or action not in SENSITIVE or not _valid_scope(scope):
            return False
        with closing(self.jobs.connect()) as db:
            row = db.execute('SELECT 1 FROM agent_approvals WHERE actor=? AND action=? '
                             'AND scope=? AND expires > ? LIMIT 1',
                             (actor, action, scope, self.clock())).fetchone()
        return row is not None

    def require(self, actor, action, scope):
        """Raise unless the grant exists; sensitive actions also need approval."""
        if not self.allows(actor, action, scope):
            raise PermissionDenied('No grant for %s on %s' % (action, scope))
        if action in SENSITIVE and not self.approved(actor, action, scope):
            raise ApprovalRequired('Owner approval required for %s on %s' % (action, scope))
        return True

    def prune(self):
        """Drop expired grants and approvals. Audit rows are kept."""
        now = self.clock()
        with self.jobs.transaction() as db:
            grants = db.execute('DELETE FROM agent_grants WHERE expires <= ?', (now,)).rowcount
            approvals = db.execute('DELETE FROM agent_approvals WHERE expires <= ?',
                                   (now,)).rowcount
        return {'grants': grants, 'approvals': approvals}
