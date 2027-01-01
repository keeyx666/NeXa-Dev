"""Operator-run retention: clear old job results without allowing a job to run again."""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import time


_ELIGIBLE = """SELECT rowid FROM jobs
               WHERE status = 'succeeded' AND result IS NOT NULL AND updated <= ?
               ORDER BY updated, subject, id LIMIT ?"""


def expire_results(database, *, days, limit=500, apply=False, clock=time.time):
    """Return this batch's candidate count (preview) or updated count (apply)."""
    if type(days) is not int or not 1 <= days <= 3650:
        raise ValueError('days must be between 1 and 3650')
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError('limit must be between 1 and 1000')
    path = Path(database)
    if not path.is_absolute():
        raise ValueError('database path must be absolute')
    parameters = (clock() - days * 86400, limit)
    mode = 'rw' if apply else 'ro'
    with closing(sqlite3.connect(path.as_uri() + '?mode=' + mode, uri=True, timeout=5)) as db:
        if not apply:
            return db.execute('SELECT COUNT(*) FROM (' + _ELIGIBLE + ')', parameters).fetchone()[0]
        with db:
            db.execute('BEGIN IMMEDIATE')
            # Keep subject, UUID and fingerprint in the existing row: a retry returns
            # this terminal state and a conflicting payload is still refused.
            result = db.execute("""UPDATE jobs SET status='failed', error='result_expired', result=NULL
                                   WHERE rowid IN (""" + _ELIGIBLE + ')', parameters)
            return result.rowcount


def main():
    parser = argparse.ArgumentParser(description='Preview or expire one batch of old NeXa job results')
    parser.add_argument('--database', default=os.environ.get('NEXA_JOBS_DB'))
    parser.add_argument('--days', type=int, required=True, help='Minimum age of a successful result')
    parser.add_argument('--limit', type=int, default=500, help='Maximum results in this batch')
    parser.add_argument('--apply', action='store_true', help='Actually remove results; default is preview')
    args = parser.parse_args()
    if not args.database:
        parser.error('Pass --database or set NEXA_JOBS_DB')
    try:
        count = expire_results(args.database, days=args.days, limit=args.limit, apply=args.apply)
    except (OSError, ValueError, sqlite3.Error) as failure:
        parser.exit(1, f'Retensi gagal ({type(failure).__name__}); periksa konfigurasi dan akses SQLite.\n')
    print(('Hasil dihapus: ' if args.apply else 'Kandidat dalam batch (belum dihapus): ') + str(count))


if __name__ == '__main__':
    main()
