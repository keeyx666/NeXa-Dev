import sqlite3


class WorkerHealth:
    def __init__(self, path):
        self.path = path

    def heartbeat(self):
        with sqlite3.connect(self.path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS worker_health (id INTEGER PRIMARY KEY, seen REAL NOT NULL)')
            db.execute('REPLACE INTO worker_health (id, seen) VALUES (1, strftime("%s","now"))')

    def age(self):
        with sqlite3.connect(self.path) as db:
            row = db.execute('SELECT seen FROM worker_health WHERE id=1').fetchone()
        return None if row is None else max(0, __import__('time').time() - row[0])
