"""Automation Engine: durable scheduled triggers with deduplication and audit.

A schedule is owner configuration. It never grants permission: when a schedule
fires, the resulting task still passes through the existing permission and
policy boundaries. Firing is idempotent per (schedule, slot), so a restart or a
double worker can never run the same slot twice.

Design contract (tests: checks/test_gateway_automation.py):
* every schedule has an explicit interval and a bounded next-run horizon;
* a slot is claimed atomically before the action runs, so no duplicate effect;
* pause, resume, cancel and delete are explicit and audited;
* a failing action is retried a bounded number of times, then marked failed;
* no prompt, credential or provider body is stored in the schedule row.
"""
from contextlib import closing
import re
import sqlite3
import time

MIN_INTERVAL_SECONDS = 60
MAX_INTERVAL_SECONDS = 30 * 86400
MAX_RETRIES = 5
MAX_SCHEDULES = 256
_NAME = re.compile(r'[a-z][a-z0-9_.-]{0,63}', re.ASCII)
STATUSES = ('active', 'paused', 'cancelled')


class AutomationError(ValueError):
    """Invalid schedule input."""


class AutomationEngine:
    """Durable schedule ledger with atomic slot claiming."""

    def __init__(self, jobs, *, clock=time.time):
        self.jobs = jobs
        self.clock = clock
        with jobs.transaction() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS automation_schedules (
                name TEXT PRIMARY KEY, action TEXT NOT NULL, interval_seconds INTEGER NOT NULL,
                status TEXT NOT NULL, next_run REAL NOT NULL, retries INTEGER NOT NULL DEFAULT 0,
                created REAL NOT NULL, updated REAL NOT NULL,
                CHECK(status IN ('active','paused','cancelled')))''')
            db.execute('''CREATE TABLE IF NOT EXISTS automation_runs (
                name TEXT NOT NULL, slot INTEGER NOT NULL, status TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0, error TEXT,
                created REAL NOT NULL, updated REAL NOT NULL,
                PRIMARY KEY(name, slot))''')
            db.execute('''CREATE TABLE IF NOT EXISTS automation_audit (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                event TEXT NOT NULL, detail TEXT NOT NULL, created REAL NOT NULL)''')

    def _audit(self, db, name, event, detail='{}'):
        db.execute('INSERT INTO automation_audit(name,event,detail,created) VALUES(?,?,?,?)',
                   (name, event, detail, self.clock()))

    def audit(self, *, before=0, limit=50):
        if type(before) is not int or before < 0 or not 1 <= limit <= 200:
            raise AutomationError('Invalid audit cursor')
        with closing(self.jobs.connect()) as db:
            rows = db.execute('''SELECT seq, name, event, detail, created
                                 FROM automation_audit WHERE seq > ?
                                 ORDER BY seq LIMIT ?''', (before, limit + 1)).fetchall()
        return {'events': [dict(row) for row in rows[:limit]],
                'next_before': rows[limit - 1]['seq'] if len(rows) > limit else None}

    # -- schedules -------------------------------------------------------
    def create(self, name, action, interval_seconds, *, start_in=None):
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise AutomationError('Invalid schedule name')
        if not isinstance(action, str) or not 1 <= len(action) <= 128:
            raise AutomationError('Invalid action')
        if type(interval_seconds) is not int or not MIN_INTERVAL_SECONDS <= interval_seconds <= MAX_INTERVAL_SECONDS:
            raise AutomationError('Invalid interval')
        if start_in is None:
            start_in = interval_seconds
        if type(start_in) is not int or not 0 <= start_in <= MAX_INTERVAL_SECONDS:
            raise AutomationError('Invalid start offset')
        now = self.clock()
        with self.jobs.transaction() as db:
            count = db.execute('SELECT COUNT(*) FROM automation_schedules').fetchone()[0]
            if count >= MAX_SCHEDULES:
                raise AutomationError('Schedule limit reached')
            db.execute('INSERT OR REPLACE INTO automation_schedules '
                       '(name,action,interval_seconds,status,next_run,retries,created,updated) '
                       'VALUES(?,?,?,?,?,0,?,?)',
                       (name, action, interval_seconds, 'active', now + start_in, now, now))
            self._audit(db, name, 'create', '{"interval":%d}' % interval_seconds)
        return self.get(name)

    def get(self, name):
        with closing(self.jobs.connect()) as db:
            row = db.execute('SELECT name, action, interval_seconds, status, next_run, '
                             'retries, created, updated FROM automation_schedules WHERE name=?',
                             (name,)).fetchone()
        return dict(row) if row is not None else None

    def schedules(self):
        with closing(self.jobs.connect()) as db:
            rows = db.execute('SELECT name, action, interval_seconds, status, next_run, '
                              'retries, created, updated FROM automation_schedules '
                              'ORDER BY name').fetchall()
        return [dict(row) for row in rows]

    def _set_status(self, name, status, event):
        with self.jobs.transaction() as db:
            row = db.execute('SELECT status FROM automation_schedules WHERE name=?',
                             (name,)).fetchone()
            if row is None:
                raise AutomationError('Unknown schedule')
            db.execute('UPDATE automation_schedules SET status=?, updated=? WHERE name=?',
                       (status, self.clock(), name))
            self._audit(db, name, event)
        return self.get(name)

    def pause(self, name):
        return self._set_status(name, 'paused', 'pause')

    def resume(self, name):
        return self._set_status(name, 'active', 'resume')

    def cancel(self, name):
        return self._set_status(name, 'cancelled', 'cancel')

    def delete(self, name):
        with self.jobs.transaction() as db:
            removed = db.execute('DELETE FROM automation_schedules WHERE name=?',
                                 (name,)).rowcount
            db.execute('DELETE FROM automation_runs WHERE name=?', (name,))
            self._audit(db, name, 'delete')
        return {'name': name, 'removed': removed}

    # -- execution -------------------------------------------------------
    def due(self):
        """Names of active schedules whose next slot has arrived."""
        now = self.clock()
        with closing(self.jobs.connect()) as db:
            rows = db.execute("SELECT name FROM automation_schedules "
                              "WHERE status='active' AND next_run <= ? ORDER BY next_run, name",
                              (now,)).fetchall()
        return [row['name'] for row in rows]

    def claim(self, name):
        """Atomically claim the current slot. Returns the slot id or None."""
        now = self.clock()
        with self.jobs.transaction() as db:
            row = db.execute('SELECT interval_seconds, next_run, status FROM automation_schedules '
                             'WHERE name=?', (name,)).fetchone()
            if row is None or row['status'] != 'active' or row['next_run'] > now:
                return None
            slot = int(row['next_run'])
            existing = db.execute('SELECT 1 FROM automation_runs WHERE name=? AND slot=?',
                                  (name, slot)).fetchone()
            if existing is not None:
                # Already claimed: advance the schedule so the slot is never retried.
                db.execute('UPDATE automation_schedules SET next_run=?, updated=? WHERE name=?',
                           (slot + row['interval_seconds'], now, name))
                return None
            db.execute('INSERT INTO automation_runs(name,slot,status,attempts,created,updated) '
                       "VALUES(?,?,'running',1,?,?)", (name, slot, now, now))
            db.execute('UPDATE automation_schedules SET next_run=?, updated=? WHERE name=?',
                       (slot + row['interval_seconds'], now, name))
            self._audit(db, name, 'claim', '{"slot":%d}' % slot)
        return slot

    def finish(self, name, slot, *, ok, error=None):
        """Record the outcome of a claimed slot. Bounded retry on failure."""
        if type(slot) is not int or slot <= 0:
            raise AutomationError('Invalid slot')
        now = self.clock()
        with self.jobs.transaction() as db:
            row = db.execute('SELECT attempts FROM automation_runs WHERE name=? AND slot=?',
                             (name, slot)).fetchone()
            if row is None:
                raise AutomationError('Unknown run')
            if ok:
                db.execute("UPDATE automation_runs SET status='succeeded', error=NULL, "
                           'updated=? WHERE name=? AND slot=?', (now, name, slot))
                db.execute('UPDATE automation_schedules SET retries=0, updated=? WHERE name=?',
                           (now, name))
                self._audit(db, name, 'succeeded', '{"slot":%d}' % slot)
                return {'name': name, 'slot': slot, 'status': 'succeeded'}
            attempts = row['attempts']
            if attempts >= MAX_RETRIES:
                db.execute("UPDATE automation_runs SET status='failed', error=?, "
                           'updated=? WHERE name=? AND slot=?',
                           (error or 'failed', now, name, slot))
                db.execute('UPDATE automation_schedules SET retries=?, updated=? WHERE name=?',
                           (attempts, now, name))
                self._audit(db, name, 'failed', '{"slot":%d}' % slot)
                return {'name': name, 'slot': slot, 'status': 'failed'}
            db.execute('UPDATE automation_runs SET attempts=?, error=?, updated=? '
                       'WHERE name=? AND slot=?',
                       (attempts + 1, error or 'retry', now, name, slot))
            db.execute('UPDATE automation_schedules SET retries=?, updated=? WHERE name=?',
                       (attempts, now, name))
            self._audit(db, name, 'retry', '{"slot":%d}' % slot)
            return {'name': name, 'slot': slot, 'status': 'retry'}

    def runs(self, name=None, *, limit=50):
        if type(limit) is not int or not 1 <= limit <= 200:
            raise AutomationError('Invalid limit')
        with closing(self.jobs.connect()) as db:
            if name is None:
                rows = db.execute('SELECT name, slot, status, attempts, error, created, updated '
                                  'FROM automation_runs ORDER BY created DESC LIMIT ?',
                                  (limit,)).fetchall()
            else:
                rows = db.execute('SELECT name, slot, status, attempts, error, created, updated '
                                  'FROM automation_runs WHERE name=? ORDER BY created DESC LIMIT ?',
                                  (name, limit)).fetchall()
        return [dict(row) for row in rows]

    def run_due(self, handler):
        """Claim and execute every due slot once. Returns the number of slots run.

        `handler(name, action)` returns True on success. A failure is recorded
        with a bounded retry; the slot is never executed twice.
        """
        if not callable(handler):
            raise AutomationError('Handler must be callable')
        ran = 0
        for name in self.due():
            slot = self.claim(name)
            if slot is None:
                continue
            schedule = self.get(name)
            if schedule is None:
                continue
            try:
                ok = handler(name, schedule['action']) is True
                error = None if ok else 'handler_failed'
            except Exception as failure:
                ok = False
                error = type(failure).__name__
            self.finish(name, slot, ok=ok, error=error)
            ran += 1
        return ran

    def prune(self, *, days=30):
        if type(days) is not int or not 1 <= days <= 3650:
            raise AutomationError('Invalid retention window')
        cutoff = self.clock() - days * 86400
        with self.jobs.transaction() as db:
            return db.execute('DELETE FROM automation_runs WHERE updated < ?',
                              (cutoff,)).rowcount
