"""Credential-free health probes and private SQLite backups for single-host operations."""
import argparse
from contextlib import closing, contextmanager
import os
from pathlib import Path
import sqlite3
from tempfile import mkstemp
from time import monotonic, time

import json

from .worker_health import worker_is_fresh


@contextmanager
def _existing(path, timeout):
    uri = Path(path).absolute().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True, timeout=timeout)) as db:
        db.execute('PRAGMA query_only=ON')
        yield db


def _probe(db):
    db.execute('SELECT status FROM jobs LIMIT 1').fetchone()


def with_health(application, database, *, worker_required=False, worker_max_age=180):
    """Liveness is process-only. Optional readiness checks durable worker progress."""
    if type(worker_required) is not bool or type(worker_max_age) is not int or not 30 <= worker_max_age <= 600:
        raise ValueError('Invalid worker readiness configuration')

    def wrapped(env, start_response):
        path = env.get('PATH_INFO')
        if path not in ('/healthz', '/readyz'):
            return application(env, start_response)
        method = env.get('REQUEST_METHOD')
        extra = []
        if method not in ('GET', 'HEAD'):
            status, body = '405 Method Not Allowed', b'{"status":"method_not_allowed"}'
            extra.append(('Allow', 'GET, HEAD'))
        else:
            status, body = '200 OK', b'{"status":"ok"}'
            if path == '/readyz':
                try:
                    with _existing(database, 0.25) as db:
                        _probe(db)
                        if worker_required and not worker_is_fresh(db, max_age=worker_max_age):
                            raise sqlite3.OperationalError('Worker progress unavailable')
                except (OSError, sqlite3.Error):
                    status, body = '503 Service Unavailable', b'{"status":"not_ready"}'
        start_response(status, [('Content-Type', 'application/json'), ('Cache-Control', 'no-store'),
                                ('Content-Length', str(len(body))), *extra])
        return [] if method == 'HEAD' else [body]
    return wrapped


def with_metrics(application, database, *, diagnostics=None, worker_required=False, worker_max_age=180):
    """Owner-authenticated, read-only metrics surface. No secrets or payloads.

    Mounted on a path that is not part of the public API, so it cannot be read
    by a public-scoped session or an anonymous client.
    """
    if diagnostics is not None and not callable(diagnostics):
        raise ValueError('diagnostics must be callable')

    def wrapped(env, start_response):
        if env.get('PATH_INFO') != '/v1/owner/metrics':
            return application(env, start_response)
        method = env.get('REQUEST_METHOD')
        extra = []
        if method not in ('GET', 'HEAD'):
            status, body = '405 Method Not Allowed', b'{"error":"method_not_allowed"}'
            extra.append(('Allow', 'GET, HEAD'))
        else:
            payload = {'jobs': _queue_state(database),
                       'worker_required': bool(worker_required)}
            if diagnostics is not None:
                try:
                    payload['providers'] = diagnostics()
                except Exception:
                    payload['providers'] = {'error': 'diagnostics_unavailable'}
            body = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('ascii')
            status = '200 OK'
        start_response(status, [('Content-Type', 'application/json'), ('Cache-Control', 'no-store'),
                                ('Content-Length', str(len(body))), *extra])
        return [] if method == 'HEAD' else [body]
    return wrapped


def _queue_state(database):
    try:
        with _existing(database, 0.25) as db:
            counts = {'queued': 0, 'running': 0, 'succeeded': 0, 'failed': 0, 'cancelled': 0}
            for row in db.execute('SELECT status, COUNT(*) FROM jobs GROUP BY status'):
                if row[0] in counts:
                    counts[row[0]] = row[1]
            counts['active'] = counts['queued'] + counts['running']
            counts['stuck'] = db.execute(
                "SELECT COUNT(*) FROM jobs WHERE status='running' AND deadline IS NOT NULL "
                "AND deadline <= ?", (time(),)).fetchone()[0]
            return counts
    except (OSError, sqlite3.Error):
        return {'error': 'jobs_unavailable'}


@contextmanager
def staged_snapshot(source, destination):
    """Prepare and publish a new private snapshot only after its caller succeeds.

    The staging file and destination share one private directory. Publishing
    with link() is atomic and fails if another writer wins the destination;
    no link into a temporary subdirectory must survive that directory's removal.
    """
    source, destination = Path(source), Path(destination)
    if not source.is_absolute() or not destination.is_absolute():
        raise ValueError('Use absolute paths for database and backup')
    if destination.parent.stat().st_mode & 0o077:
        raise PermissionError('Backup directory must not be accessible by group or others')
    if os.path.lexists(destination):
        raise FileExistsError('Backup already exists')
    descriptor, name = mkstemp(prefix='.nexa-backup-', dir=destination.parent)
    os.close(descriptor)
    temporary = Path(name)
    try:
        deadline = monotonic() + 60

        def bounded(_status, _remaining, _total):
            if monotonic() >= deadline:
                raise TimeoutError('SQLite snapshot deadline exceeded')

        with _existing(source, 1) as original, closing(sqlite3.connect(temporary)) as snapshot:
            _probe(original)
            original.backup(snapshot, pages=128, progress=bounded, sleep=0.05)
            if snapshot.execute('PRAGMA journal_mode=DELETE').fetchone() != ('delete',):
                raise sqlite3.DatabaseError('Backup is not a standalone file')
            if snapshot.execute('PRAGMA quick_check(1)').fetchall() != [('ok',)]:
                raise sqlite3.DatabaseError('Backup integrity check failed')
            _probe(snapshot)
        yield temporary
        with temporary.open('rb') as handle:
            os.fsync(handle.fileno())
        os.link(temporary, destination)
        temporary.unlink()
        directory = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)


def backup_jobs(source, destination):
    """Copy a live SQLite snapshot to a new, private file."""
    with staged_snapshot(source, destination):
        pass


def main():
    parser = argparse.ArgumentParser(description='Back up NeXa job SQLite to a new private file')
    parser.add_argument('destination')
    parser.add_argument('--source', default=os.environ.get('NEXA_JOBS_DB'))
    args = parser.parse_args()
    if not args.source:
        parser.error('Pass --source or set NEXA_JOBS_DB')
    try:
        backup_jobs(args.source, args.destination)
    except (OSError, ValueError, sqlite3.Error) as failure:
        parser.exit(1, f'Backup gagal ({type(failure).__name__}); periksa sumber dan direktori tujuan privat.\n')


if __name__ == '__main__':
    main()
