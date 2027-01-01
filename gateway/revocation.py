"""Per-device session revocation for the NeXa gateway.

A revoked token or device is rejected on the next request, before any
provider call. The store is a small SQLite table in the same database file
as the durable jobs, so revocation survives a gateway restart without a new
configuration surface.

No prompts, tokens or provider credentials are stored here: only the token
signature (a public HMAC digest) and the device identifier.
"""
from contextlib import closing
import sqlite3
import time


_DEVICE_MAX = 64


class SessionRevocations:
    """SQLite-backed revocation list for owner sessions."""

    def __init__(self, path, *, clock=time.time):
        if not isinstance(path, str) or not path:
            raise ValueError('A database path is required')
        if not callable(clock):
            raise ValueError('A clock is required')
        self.path = path
        self.clock = clock
        with closing(self.connect()) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS revoked_tokens (
                token_id TEXT PRIMARY KEY,
                expires REAL NOT NULL
            )''')
            db.execute('''CREATE TABLE IF NOT EXISTS revoked_devices (
                device TEXT PRIMARY KEY,
                revoked_at REAL NOT NULL
            )''')

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _valid_device(device):
        return (isinstance(device, str) and 1 <= len(device) <= _DEVICE_MAX
                and all(char.isalnum() or char in '_-' for char in device))

    def revoke_token(self, token_id, expires):
        if not isinstance(token_id, str) or not token_id or len(token_id) > 128:
            raise ValueError('Invalid token identifier')
        if isinstance(expires, bool) or not isinstance(expires, (int, float)) or expires <= 0:
            raise ValueError('Invalid token expiry')
        with closing(self.connect()) as db, db:
            db.execute('INSERT OR REPLACE INTO revoked_tokens(token_id, expires) VALUES(?, ?)',
                       (token_id, float(expires)))

    def revoke_device(self, device):
        if not self._valid_device(device):
            raise ValueError('Invalid device identifier')
        with closing(self.connect()) as db, db:
            db.execute('INSERT OR REPLACE INTO revoked_devices(device, revoked_at) VALUES(?, ?)',
                       (device, float(self.clock())))

    def is_token_revoked(self, token_id):
        if not isinstance(token_id, str) or not token_id:
            return True
        with closing(self.connect()) as db:
            row = db.execute('SELECT 1 FROM revoked_tokens WHERE token_id=?',
                             (token_id,)).fetchone()
        return row is not None

    def is_device_revoked(self, device):
        if not self._valid_device(device):
            return True
        with closing(self.connect()) as db:
            row = db.execute('SELECT 1 FROM revoked_devices WHERE device=?',
                             (device,)).fetchone()
        return row is not None

    def devices(self):
        """Revoked device identifiers, newest first. Never returns tokens."""
        with closing(self.connect()) as db:
            rows = db.execute('SELECT device, revoked_at FROM revoked_devices '
                              'ORDER BY revoked_at DESC').fetchall()
        return [{'device': row['device'], 'revoked_at': row['revoked_at']} for row in rows]

    def prune(self, now=None):
        """Drop expired token entries. Device revocations are kept until cleared."""
        moment = self.clock() if now is None else now
        with closing(self.connect()) as db, db:
            db.execute('DELETE FROM revoked_tokens WHERE expires <= ?', (float(moment),))
