"""Transaction-aware chat orchestrator for NeXa Dev gateway.

The orchestrator is the single place that turns a public or owner request into durable
work. It owns admission, persistence, scheduling, and the handoff to a provider, so the
HTTP layer stays thin and cannot accidentally bypass policy.

Design rules enforced here:

* Admission is checked before any provider call. A rejected request never spends quota.
* Work is written to SQLite inside one transaction before the response is returned, so a
  crash after the response still leaves recoverable state.
* Completed work is never replayed. Retention deletes results, not job intent.
* Every state transition is idempotent. A duplicate delivery request is a no-op.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from http import HTTPStatus
from typing import Callable, Iterable, Iterator, Mapping, Sequence

from . import jobs, validation
from .dev_access import AccessDenied, OwnerScope
from .provider_router import ProviderRouter
from .retention import RetentionPolicy

MAX_ACTIVE_JOBS_DEFAULT = 256
MAX_BODY_BYTES = 256 * 1024
IDLE_SWEEP_SECONDS = 30.0


class AdmissionError(Exception):
    """Raised when a request must be refused before any provider work happens."""

    def __init__(self, status: HTTPStatus, code: str, detail: str):
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class Submission:
    """An accepted request, ready to be scheduled by the worker."""

    job_id: str
    session_id: str
    prompt: str
    model: str
    owner_scope: OwnerScope | None
    created_at: float

    def as_json(self) -> dict:
        return {
            'jobId': self.job_id,
            'sessionId': self.session_id,
            'model': self.model,
            'createdAt': self.created_at,
        }


@dataclass(frozen=True)
class Result:
    """A finished provider reply."""

    job_id: str
    text: str
    model: str
    finished_at: float
    provider: str

    def as_json(self) -> dict:
        return {
            'jobId': self.job_id,
            'text': self.text,
            'model': self.model,
            'provider': self.provider,
            'finishedAt': self.finished_at,
        }


class Orchestrator:
    """Coordinates admission, persistence and provider execution for durable jobs."""

    def __init__(
        self,
        *,
        store: jobs.JobStore,
        router: ProviderRouter,
        policy: RetentionPolicy,
        active_models: Callable[[OwnerScope | None], Sequence[str]],
        clock: Callable[[], float] = time.time,
        max_active: int = MAX_ACTIVE_JOBS_DEFAULT,
    ) -> None:
        self.store = store
        self.router = router
        self.policy = policy
        self.active_models = active_models
        self.clock = clock
        self.max_active = max_active
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ admission

    def submit(
        self,
        *,
        prompt: str,
        model: str,
        session_id: str,
        owner_scope: OwnerScope | None,
        public_enabled: bool,
    ) -> Submission:
        """Validate, authorize and persist a submission.

        Raises :class:`AdmissionError` for any refusal. The provider is never called here.
        """
        text = self._validate_prompt(prompt)
        selected = self._validate_model(model, owner_scope, public_enabled)
        self._validate_session(session_id)

        with self._lock:
            self._refuse_if_full()
            job_id = uuid.uuid4().hex
            created = self.clock()
            self.store.insert(
                jobs.JobRecord(
                    job_id=job_id,
                    session_id=session_id,
                    prompt=text,
                    model=selected,
                    owner_id=None if owner_scope is None else owner_scope.owner_id,
                    state=jobs.STATE_QUEUED,
                    created_at=created,
                    updated_at=created,
                    attempts=0,
                )
            )
            return Submission(
                job_id=job_id,
                session_id=session_id,
                prompt=text,
                model=selected,
                owner_scope=owner_scope,
                created_at=created,
            )

    def _validate_prompt(self, prompt: str) -> str:
        if prompt is None:
            raise AdmissionError(HTTPStatus.BAD_REQUEST, 'prompt_required', 'prompt is required')
        raw = prompt.strip()
        if not raw:
            raise AdmissionError(HTTPStatus.BAD_REQUEST, 'prompt_required', 'prompt is required')
        try:
            return validation.durable_text(raw)
        except validation.ValidationError as exc:
            raise AdmissionError(HTTPStatus.BAD_REQUEST, exc.code, str(exc)) from exc

    def _validate_model(
        self, model: str, owner_scope: OwnerScope | None, public_enabled: bool
    ) -> str:
        if not isinstance(model, str) or not model.strip():
            raise AdmissionError(HTTPStatus.BAD_REQUEST, 'model_required', 'model is required')
        candidate = model.strip()
        allowed = set(self.active_models(owner_scope))
        if owner_scope is None and not public_enabled:
            raise AdmissionError(
                HTTPStatus.FORBIDDEN, 'public_disabled', 'public access is disabled'
            )
        if candidate not in allowed:
            raise AdmissionError(
                HTTPStatus.FORBIDDEN, 'model_not_allowed', f'model {candidate!r} is not allowed'
            )
        return candidate

    def _validate_session(self, session_id: str) -> None:
        if not isinstance(session_id, str) or not session_id.strip():
            raise AdmissionError(
                HTTPStatus.BAD_REQUEST, 'session_required', 'sessionId is required'
            )
        if len(session_id) > 128:
            raise AdmissionError(
                HTTPStatus.BAD_REQUEST, 'session_too_long', 'sessionId exceeds 128 characters'
            )

    def _refuse_if_full(self) -> None:
        active = self.store.count(states=(jobs.STATE_QUEUED, jobs.STATE_RUNNING))
        if active >= self.max_active:
            raise AdmissionError(
                HTTPStatus.TOO_MANY_REQUESTS,
                'queue_full',
                f'active job cap {self.max_active} reached; retry later',
            )

    # ------------------------------------------------------------------ execution

    def claim_next(self, worker_id: str) -> jobs.JobRecord | None:
        """Atomically claim the oldest queued job.

        Returns ``None`` when no work is available. Claiming a job that is already running
        or completed is impossible: the update is guarded by the previous state.
        """
        now = self.clock()
        with self.store.transaction() as db:
            row = db.execute(
                "SELECT job_id, session_id, prompt, model, owner_id, state, created_at, "
                "updated_at, attempts FROM jobs WHERE state = ? "
                "ORDER BY created_at ASC LIMIT 1",
                (jobs.STATE_QUEUED,),
            ).fetchone()
            if row is None:
                return None
            updated = db.execute(
                "UPDATE jobs SET state = ?, worker_id = ?, updated_at = ?, attempts = attempts + 1 "
                "WHERE job_id = ? AND state = ?",
                (jobs.STATE_RUNNING, worker_id, now, row['job_id'], jobs.STATE_QUEUED),
            ).rowcount
            if updated != 1:
                return None
            return self._record(db, row['job_id'])

    def complete(self, result: Result) -> None:
        """Persist a successful result exactly once."""
        expires = self.clock() + self.policy.result_ttl_seconds
        with self.store.transaction() as db:
            changed = db.execute(
                "UPDATE jobs SET state = ?, result_text = ?, model = ?, provider = ?, "
                "updated_at = ?, expires_at = ?, error = NULL WHERE job_id = ? AND state = ?",
                (
                    jobs.STATE_COMPLETED,
                    result.text,
                    result.model,
                    result.provider,
                    result.finished_at,
                    expires,
                    result.job_id,
                    jobs.STATE_RUNNING,
                ),
            ).rowcount
            if changed != 1:
                raise jobs.JobConflict(result.job_id, 'job is not running')

    def fail(self, job_id: str, *, error: str, retryable: bool, retry_at: float | None) -> None:
        """Record a failure and decide whether the job can run again."""
        now = self.clock()
        state = jobs.STATE_QUEUED if retryable else jobs.STATE_FAILED
        with self.store.transaction() as db:
            changed = db.execute(
                "UPDATE jobs SET state = ?, error = ?, updated_at = ?, retry_at = ? "
                "WHERE job_id = ? AND state = ?",
                (state, error[:512], now, retry_at, job_id, jobs.STATE_RUNNING),
            ).rowcount
            if changed != 1:
                raise jobs.JobConflict(job_id, 'job is not running')

    def status(self, job_id: str) -> dict | None:
        with self.store.connect() as db:
            row = db.execute(
                "SELECT job_id, state, model, provider, result_text, error, created_at, "
                "updated_at, expires_at FROM jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
        if row is None:
            return None
        payload = {
            'jobId': row['job_id'],
            'state': row['state'],
            'model': row['model'],
            'provider': row['provider'],
            'createdAt': row['created_at'],
            'updatedAt': row['updated_at'],
        }
        if row['result_text']:
            payload['text'] = row['result_text']
        if row['error']:
            payload['error'] = row['error']
        if row['expires_at']:
            payload['expiresAt'] = row['expires_at']
        return payload

    # ------------------------------------------------------------------ maintenance

    def sweep(self) -> dict:
        """Quarantine stale running jobs and delete expired results.

        Completed data is preserved until the retention window elapses; expired results are
        removed without ever replaying the provider call.
        """
        now = self.clock()
        stale = self.store.quarantine_stale(
            older_than=now - IDLE_SWEEP_SECONDS * 8, now=now
        )
        purged = self.store.delete_expired(before=now)
        return {'quarantined': stale, 'purged': purged}

    def execute(self, submission: Submission, worker_id: str) -> Result:
        """Run one claimed submission to completion.

        The provider is called exactly once per claim. Failures are reported through
        :meth:`fail` and never trigger an internal retry loop.
        """
        reply = self.router.complete(
            prompt=submission.prompt,
            model=submission.model,
            owner_scope=submission.owner_scope,
        )
        return Result(
            job_id=submission.job_id,
            text=reply.text,
            model=reply.model,
            finished_at=self.clock(),
            provider=reply.provider,
        )

    @staticmethod
    def _record(db: sqlite3.Connection, job_id: str) -> jobs.JobRecord:
        row = db.execute(
            "SELECT job_id, session_id, prompt, model, owner_id, state, created_at, "
            "updated_at, attempts FROM jobs WHERE job_id = ?",
            (job_id,),
        ).fetchone()
        return jobs.JobRecord.from_row(row)


__all__ = [
    'AdmissionError',
    'Orchestrator',
    'Result',
    'Submission',
    'MAX_ACTIVE_JOBS_DEFAULT',
]
