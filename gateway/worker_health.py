"""Single-host worker progress, stored without job IDs, prompts or credentials."""
from contextlib import closing
import math
import time
from uuid import uuid4

TABLE = 'worker_runtime_health'


class WorkerHeartbeat:
    def __init__(self, jobs, *, clock=time.time):
        self.jobs = jobs
        self.clock = clock
        self.generation = str(uuid4())
        with jobs.transaction() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS worker_runtime_health (
                slot INTEGER PRIMARY KEY CHECK(slot=1),
                generation TEXT NOT NULL, checked_at REAL NOT NULL)''')

    def pulse(self):
        now = self.clock()
        if not isinstance(now, (int, float)) or not math.isfinite(now) or now < 0:
            raise ValueError('Invalid worker clock')
        with self.jobs.transaction() as db:
            db.execute('INSERT OR REPLACE INTO worker_runtime_health VALUES(1,?,?)',
                       (self.generation, now))

    def stop(self):
        with self.jobs.transaction() as db:
            # A late shutdown must not delete a newer worker's progress.
            db.execute('DELETE FROM worker_runtime_health WHERE slot=1 AND generation=?',
                       (self.generation,))


def worker_is_fresh(db, *, now=None, max_age=180):
    """Use an existing read-only connection; missing table/row fails readiness."""
    now = time.time() if now is None else now
    row = db.execute('SELECT checked_at FROM worker_runtime_health WHERE slot=1').fetchone()
    if row is None:
        return False
    updated = row[0]
    return (type(updated) in (int, float) and type(now) in (int, float)
            and math.isfinite(updated) and math.isfinite(now)
            and 0 <= now - updated <= max_age)
