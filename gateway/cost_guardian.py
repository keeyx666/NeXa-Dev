"""Cost Guardian: actual usage metering, budgets and bounded enforcement.

Metering records what the provider actually returned (UTF-16 units of output),
never an estimate invented by the client. Budgets are owner configuration and
are enforced server-side before a request is admitted; the guardian can only
narrow access, never widen it. Provider billing remains authoritative: this
module is an internal guard, not a billing system.

Design contract (tests: checks/test_gateway_cost_guardian.py):
* every limit is explicit and bounded, so a runaway agent cannot spend forever;
* a denied request never contacts a provider and never writes a usage row;
* usage rows contain no prompts, responses or credentials;
* budgets are per subject and per period, and never silently raised by the agent.
"""
from contextlib import closing
import math
import sqlite3
import time

MAX_UNITS_PER_REQUEST = 128_000
MAX_COST_MICROS_PER_REQUEST = 10**12
PERIODS = ('day', 'month')


class BudgetExceeded(Exception):
    """The subject has no remaining budget for this request."""


class CostGuardian:
    """Durable usage ledger plus owner-configured budgets."""

    def __init__(self, jobs, *, clock=time.time, pricing=None):
        self.jobs = jobs
        self.clock = clock
        self.pricing = dict(pricing or {})
        with jobs.transaction() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS usage_events (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, subject TEXT NOT NULL,
                model TEXT NOT NULL, units INTEGER NOT NULL, cost_micros INTEGER NOT NULL,
                created REAL NOT NULL)''')
            db.execute('CREATE INDEX IF NOT EXISTS usage_subject_time ON usage_events(subject, created)')
            db.execute('''CREATE TABLE IF NOT EXISTS usage_budgets (
                subject TEXT PRIMARY KEY, period TEXT NOT NULL,
                limit_micros INTEGER NOT NULL, updated REAL NOT NULL,
                CHECK(period IN ('day','month')))''')

    # -- pricing ---------------------------------------------------------
    def price_micros(self, model, units):
        """Cost in micro-units for `units` of output on `model`. Unknown model is free."""
        if type(units) is not int or units < 0 or units > MAX_UNITS_PER_REQUEST:
            raise ValueError('Invalid usage units')
        per_thousand = self.pricing.get(model)
        if per_thousand is None:
            return 0
        if not isinstance(per_thousand, (int, float)) or per_thousand < 0:
            raise ValueError('Invalid model price')
        cost = int(round(per_thousand * units / 1000.0))
        if cost > MAX_COST_MICROS_PER_REQUEST:
            raise ValueError('Cost exceeds per-request bound')
        return cost

    # -- budgets ---------------------------------------------------------
    def set_budget(self, subject, period, limit_micros):
        if not isinstance(subject, str) or not 1 <= len(subject) <= 256:
            raise ValueError('Invalid budget subject')
        if period not in PERIODS:
            raise ValueError('Invalid budget period')
        if type(limit_micros) is not int or not 0 <= limit_micros <= MAX_COST_MICROS_PER_REQUEST:
            raise ValueError('Invalid budget limit')
        with self.jobs.transaction() as db:
            db.execute('INSERT OR REPLACE INTO usage_budgets(subject, period, limit_micros, updated) '
                       'VALUES(?,?,?,?)', (subject, period, limit_micros, self.clock()))
        return {'subject': subject, 'period': period, 'limit_micros': limit_micros}

    def budget(self, subject):
        with closing(self.jobs.connect()) as db:
            row = db.execute('SELECT period, limit_micros FROM usage_budgets WHERE subject=?',
                             (subject,)).fetchone()
        return dict(row) if row is not None else None

    def _window_start(self, period, now):
        if period == 'day':
            return now - 86400
        return now - 30 * 86400

    def spent_micros(self, subject, period='day'):
        now = self.clock()
        start = self._window_start(period, now)
        with closing(self.jobs.connect()) as db:
            row = db.execute('SELECT COALESCE(SUM(cost_micros), 0) FROM usage_events '
                             'WHERE subject=? AND created >= ?', (subject, start)).fetchone()
        return int(row[0])

    def remaining_micros(self, subject):
        budget = self.budget(subject)
        if budget is None:
            return None
        return max(0, budget['limit_micros'] - self.spent_micros(subject, budget['period']))

    def exhausted(self, subject):
        """True when the subject has no remaining budget for any request."""
        budget = self.budget(subject)
        if budget is None:
            return False
        return self.spent_micros(subject, budget['period']) >= budget['limit_micros']

    def allows(self, subject, model, units):
        """True when this request fits the remaining budget. No provider call happens here."""
        if type(units) is not int or units < 0 or units > MAX_UNITS_PER_REQUEST:
            return False
        budget = self.budget(subject)
        if budget is None:
            return True
        cost = self.price_micros(model, units)
        return self.spent_micros(subject, budget['period']) + cost <= budget['limit_micros']

    # -- metering --------------------------------------------------------
    def record(self, subject, model, units):
        """Record one completed request. Returns the cost in micro-units."""
        if not isinstance(subject, str) or not 1 <= len(subject) <= 256:
            raise ValueError('Invalid usage subject')
        if not isinstance(model, str) or not 1 <= len(model) <= 160:
            raise ValueError('Invalid usage model')
        cost = self.price_micros(model, units)
        with self.jobs.transaction() as db:
            db.execute('INSERT INTO usage_events(subject, model, units, cost_micros, created) '
                       'VALUES(?,?,?,?,?)', (subject, model, units, cost, self.clock()))
        return cost

    def summary(self, subject=None):
        """Aggregate counters only: no prompts, responses or credentials."""
        now = self.clock()
        with closing(self.jobs.connect()) as db:
            if subject is None:
                rows = db.execute('SELECT subject, COUNT(*) AS requests, '
                                  'COALESCE(SUM(units),0) AS units, '
                                  'COALESCE(SUM(cost_micros),0) AS cost_micros '
                                  'FROM usage_events GROUP BY subject ORDER BY subject').fetchall()
            else:
                rows = db.execute('SELECT subject, COUNT(*) AS requests, '
                                  'COALESCE(SUM(units),0) AS units, '
                                  'COALESCE(SUM(cost_micros),0) AS cost_micros '
                                  'FROM usage_events WHERE subject=? GROUP BY subject',
                                  (subject,)).fetchall()
        return {'generated_at': now,
                'subjects': [dict(row) for row in rows]}

    def prune(self, *, days=90):
        """Drop usage rows older than `days`. Budgets are kept."""
        if type(days) is not int or not 1 <= days <= 3650:
            raise ValueError('Invalid retention window')
        cutoff = self.clock() - days * 86400
        with self.jobs.transaction() as db:
            return db.execute('DELETE FROM usage_events WHERE created < ?', (cutoff,)).rowcount
