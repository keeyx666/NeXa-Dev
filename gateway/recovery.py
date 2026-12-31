"""Stage a NEW recovery database, never overwrite a live service or replay old work."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
from tempfile import mkdtemp
import time

from .operations import backup_jobs


def stage_restore(source, destination):
    source, destination = Path(source), Path(destination)
    if not source.is_absolute() or not destination.is_absolute():
        raise ValueError('Use absolute private paths')
    if source.is_symlink() or not source.is_file() or source.stat().st_mode & 0o077:
        raise PermissionError('Only trusted, private backup files may be restored')
    if destination.parent.stat().st_mode & 0o077:
        raise PermissionError('Recovery directory must be private')
    if os.path.lexists(destination):
        raise FileExistsError('Recovery destination already exists')
    directory = Path(mkdtemp(prefix='.nexa-restore-', dir=destination.parent))
    candidate = directory / 'candidate.db'
    try:
        backup_jobs(source, candidate)
        with closing(sqlite3.connect(candidate)) as db:
            db.execute('PRAGMA trusted_schema=OFF')
            if db.execute('PRAGMA quick_check(1)').fetchall() != [('ok',)]:
                raise sqlite3.DatabaseError('Invalid recovery database')
            with db:
                db.execute('BEGIN IMMEDIATE')
                # A queued/running snapshot may already have been executed after backup.
                # Retain identity+fingerprint so a replay still returns a terminal row.
                changed = db.execute("""UPDATE jobs SET status='failed',
                    error='restore_requires_review', request=NULL, result=NULL, claim=NULL,
                    deadline=NULL, updated=? WHERE status IN ('queued','running')""", (time.time(),)).rowcount
                # A recently backed-up heartbeat is not evidence of a worker on this restore.
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='worker_runtime_health'").fetchone():
                    db.execute('DELETE FROM worker_runtime_health')
                policy_reset = False
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='public_policy_revisions'").fetchone():
                    revision = db.execute('SELECT COALESCE(MAX(revision),0) FROM public_policy_revisions').fetchone()[0]
                    if not 0 <= revision < 10**15 - 1:
                        raise ValueError('Invalid policy revision')
                    policy = {'models': [], 'subjects': [], 'features': {'chat': False, 'attachments': False, 'workspaces': False}}
                    db.execute('INSERT INTO public_policy_revisions VALUES(?,?,?,?,?,?)',
                        (revision + 1, 'recovery-tool', int(time.time()), json.dumps(policy, separators=(',', ':')), 'rollback', 0))
                    policy_reset = True
            if db.execute('PRAGMA journal_mode=DELETE').fetchone() != ('delete',):
                raise sqlite3.DatabaseError('Recovery copy must be standalone')
            if db.execute('PRAGMA quick_check(1)').fetchall() != [('ok',)]:
                raise sqlite3.DatabaseError('Recovery integrity check failed')
        with candidate.open('rb') as handle:
            os.fsync(handle.fileno())
        os.link(candidate, destination)
        parent = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
        return {'quarantined_jobs': changed, 'public_policy_reset': policy_reset}
    finally:
        shutil.rmtree(directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True)
    parser.add_argument('destination')
    options = parser.parse_args()
    try:
        result = stage_restore(options.source, options.destination)
    except (OSError, ValueError, sqlite3.Error):
        parser.exit(1, 'Restore staging stopped. Inspect destination state before retrying; no live database is overwritten.\n')
    print(json.dumps(result, sort_keys=True))
    print('Recovery candidate only. Keep HTTP and workers stopped until an operator reconciles state and explicitly promotes it.')


if __name__ == '__main__':
    main()
