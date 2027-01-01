"""Persistent job core for an authenticated gateway; no HTTP or provider credentials here."""
from contextlib import closing, contextmanager
from hashlib import sha256
import json
import sqlite3
import time
from uuid import UUID, uuid4

from .validation import validate_messages, valid_model, valid_subject


class Conflict(ValueError):
    """A request ID was reused with different input."""


class QueueFull(Exception):
    """A new job could not be admitted; no row was inserted."""


class ProviderUnavailable(Exception):
    """Raised by the configured provider adapter when live inference is unavailable."""


class Jobs:
    def __init__(self, path, *, clock=time.time, max_active=None):
        if max_active is not None and (type(max_active) is not int or not 1 <= max_active <= 10000):
            raise ValueError('max_active must be between 1 and 10000')
        self.path = path
        self.clock = clock
        self.max_active = max_active
        with closing(self.connect()) as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('''CREATE TABLE IF NOT EXISTS jobs (
                subject TEXT NOT NULL, id TEXT NOT NULL, fingerprint TEXT NOT NULL,
                model TEXT NOT NULL, request TEXT, status TEXT NOT NULL,
                result TEXT, error TEXT, claim TEXT, deadline REAL,
                created REAL NOT NULL, updated REAL NOT NULL,
                PRIMARY KEY(subject, id),
                CHECK(status IN ('queued','running','succeeded','failed','cancelled'))
            )''')
            db.execute('CREATE INDEX IF NOT EXISTS jobs_queue ON jobs(status, created)')

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    @contextmanager
    def transaction(self):
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            yield db

    @staticmethod
    def identity(subject, job_id):
        if not valid_subject(subject):
            raise ValueError('Verified account subject required')
        if not isinstance(job_id, str) or str(UUID(job_id)) != job_id:
            raise ValueError('Canonical request UUID required')
        return subject, job_id

    @staticmethod
    def view(db, key):
        row = db.execute('''SELECT id, status, result, error FROM jobs
                           WHERE subject=? AND id=?''', key).fetchone()
        return dict(row) if row is not None else None

    def create(self, subject, job_id, model, messages, *, allows):
        key = self.identity(subject, job_id)
        if not valid_model(model):
            raise ValueError('Invalid model ID')
        validate_messages(messages)
        # Keep the original canonical encoding/fingerprint for existing UUID replay.
        encoded = json.dumps(messages, sort_keys=True, separators=(',', ':'))
        if len(encoded) > 256000:
            raise ValueError('Request exceeds size limit')
        fingerprint = sha256(json.dumps([model, encoded]).encode('ascii')).hexdigest()
        with closing(self.connect()) as db:
            existing = self._existing(db, key, fingerprint)
            if existing is not None:
                return existing
        # Never hold the SQLite write lock while fetching a remote model catalog.
        allowed = allows(subject, model)
        with self.transaction() as db:
            existing = self._existing(db, key, fingerprint)
            if existing is not None:
                return existing
            if not allowed:
                raise PermissionError('Model not allowed')
            if self.max_active is not None and db.execute(
                    "SELECT 1 FROM jobs WHERE status IN ('queued','running') LIMIT 1 OFFSET ?",
                    (self.max_active - 1,)).fetchone() is not None:
                raise QueueFull('Too many active jobs')
            now = self.clock()
            db.execute('''INSERT INTO jobs(subject,id,fingerprint,model,request,status,created,updated)
                          VALUES(?,?,?,?,?,'queued',?,?)''', (*key, fingerprint, model, encoded, now, now))
            return self.view(db, key)

    @staticmethod
    def _existing(db, key, fingerprint):
        row = db.execute('''SELECT id, status, result, error, fingerprint FROM jobs
                           WHERE subject=? AND id=?''', key).fetchone()
        if row is None:
            return None
        result = dict(row)
        if result.pop('fingerprint') != fingerprint:
            raise Conflict('Request ID already used')
        return result

    def get(self, subject, job_id):
        key = self.identity(subject, job_id)
        with closing(self.connect()) as db:
            return self.view(db, key)

    def counts(self):
        """Aggregate queue state. No subjects, IDs, prompts or results."""
        with closing(self.connect()) as db:
            rows = db.execute('SELECT status, COUNT(*) AS total FROM jobs GROUP BY status').fetchall()
        counts = {'queued': 0, 'running': 0, 'succeeded': 0, 'failed': 0, 'cancelled': 0}
        for row in rows:
            if row['status'] in counts:
                counts[row['status']] = row['total']
        counts['active'] = counts['queued'] + counts['running']
        counts['total'] = sum(counts[key] for key in
                              ('queued', 'running', 'succeeded', 'failed', 'cancelled'))
        return counts

    def stuck(self, *, max_age_seconds=1800, clock=None):
        """Jobs still running past the lease: an operator-facing stuck signal."""
        now = self.clock() if clock is None else clock()
        with closing(self.connect()) as db:
            row = db.execute("""SELECT COUNT(*) FROM jobs
                                WHERE status='running' AND deadline IS NOT NULL
                                  AND deadline <= ?""", (now - max_age_seconds,)).fetchone()
        return row[0]

    def cancel(self, subject, job_id):
        key = self.identity(subject, job_id)
        with self.transaction() as db:
            db.execute('''UPDATE jobs SET status='cancelled', request=NULL, claim=NULL,
                          deadline=NULL, updated=? WHERE subject=? AND id=?
                          AND status IN ('queued','running')''', (self.clock(), *key))
            return self.view(db, key)

    def run_one(self, generate, *, allows, lease_seconds=120):
        if not 1 <= lease_seconds <= 3600:
            raise ValueError('Invalid lease duration')
        with self.transaction() as db:
            now = self.clock()
            db.execute('''UPDATE jobs SET status='failed', error='worker_interrupted',
                          request=NULL, claim=NULL, deadline=NULL, updated=?
                          WHERE status='running' AND deadline <= ?''', (now, now))
            job = db.execute('''SELECT subject,id,model,request FROM jobs WHERE status='queued'
                                ORDER BY created,subject,id LIMIT 1''').fetchone()
            if job is None:
                return False
            key = job['subject'], job['id']
            claim = str(uuid4())
            deadline = now + lease_seconds
            db.execute('''UPDATE jobs SET status='running', claim=?, deadline=?, updated=?
                          WHERE subject=? AND id=?''', (claim, deadline, now, *key))
        result = None
        try:
            if not allows(job['subject'], job['model']):
                error = 'model_not_allowed'
            else:
                try:
                    messages = validate_messages(json.loads(job['request']))
                    output = generate(job['model'], messages)
                except ProviderUnavailable:
                    error = 'provider_unavailable'
                else:
                    if not isinstance(output, str) or not output.strip() or len(output.encode('utf-16-le')) > 128000:
                        raise ValueError('Invalid model output')
                    result, error = output, None
        except Exception:
            error = 'generation_failed'
        with self.transaction() as db:
            now = self.clock()
            if now >= deadline:
                error, result = 'worker_interrupted', None
            db.execute('''UPDATE jobs SET status=?, result=?, error=?, request=NULL,
                          claim=NULL, deadline=NULL, updated=? WHERE subject=? AND id=?
                          AND status='running' AND claim=?''',
                       ('succeeded' if error is None else 'failed', result, error, now, *key, claim))
        return True
