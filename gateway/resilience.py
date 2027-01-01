"""Bounded resilience primitives: circuit breaker, retry budget, provider health.

No secrets, prompts or provider bodies are stored here. Every limit is explicit
and bounded so a failing dependency cannot turn into an unbounded retry loop.
"""
import random
import threading
import time


class CircuitOpen(Exception):
    """The adapter is temporarily excluded from selection."""


class CircuitBreaker:
    """Per-adapter breaker with half-open probing.

    States: closed -> open (after `failure_threshold` consecutive failures) ->
    half-open (after `reset_seconds`) -> closed on a success, or open again.
    The breaker never retries work by itself; it only decides selection.
    """

    def __init__(self, *, failure_threshold=3, reset_seconds=30.0, clock=time.monotonic):
        if type(failure_threshold) is not int or not 1 <= failure_threshold <= 100:
            raise ValueError('failure_threshold must be between 1 and 100')
        if not isinstance(reset_seconds, (int, float)) or not 1 <= reset_seconds <= 3600:
            raise ValueError('reset_seconds must be between 1 and 3600 seconds')
        self.failure_threshold = failure_threshold
        self.reset_seconds = float(reset_seconds)
        self._clock = clock
        self._lock = threading.Lock()
        self._failures = 0
        self._opened_at = None
        self._half_open = False
        self._successes = 0
        self._trips = 0

    def allows(self):
        with self._lock:
            if self._opened_at is None:
                return True
            if self._clock() - self._opened_at >= self.reset_seconds:
                self._half_open = True
                return True
            return False

    def record_success(self):
        with self._lock:
            self._failures = 0
            self._opened_at = None
            self._half_open = False
            self._successes += 1

    def record_failure(self):
        with self._lock:
            self._failures += 1
            if self._half_open:
                self._opened_at = self._clock()
                self._half_open = False
                self._trips += 1
            elif self._failures >= self.failure_threshold:
                self._opened_at = self._clock()
                self._trips += 1

    def snapshot(self):
        with self._lock:
            opened = self._opened_at is not None
            state = 'open' if opened and not self._half_open else ('half_open' if opened else 'closed')
            return {'state': state, 'failures': self._failures, 'successes': self._successes,
                    'trips': self._trips,
                    'retry_after': max(0.0, self.reset_seconds - (self._clock() - self._opened_at))
                    if opened else 0.0}


def backoff_delay(attempt, *, base=0.5, cap=8.0, jitter=0.2, rng=random.random):
    """Exponential backoff with bounded positive jitter.

    `attempt` is 1-based. The result never exceeds `cap` and never goes negative,
    so callers cannot accidentally sleep for an unbounded or negative interval.
    """
    if type(attempt) is not int or attempt < 1:
        raise ValueError('attempt must be a positive integer')
    if not 0 < base <= cap:
        raise ValueError('base must be positive and <= cap')
    if not 0 <= jitter <= 1:
        raise ValueError('jitter must be between 0 and 1')
    delay = min(cap, base * (2 ** min(attempt - 1, 32)))
    spread = delay * jitter
    return max(0.0, min(cap, delay + spread * (rng() * 2 - 1)))


class ProviderHealth:
    """Track availability and latency of a single configured adapter.

    Only aggregate counters are kept: no prompts, responses or credentials.
    """

    def __init__(self, *, clock=time.monotonic, max_latency_samples=64):
        if type(max_latency_samples) is not int or not 1 <= max_latency_samples <= 1024:
            raise ValueError('max_latency_samples must be between 1 and 1024')
        self._clock = clock
        self._max = max_latency_samples
        self._lock = threading.Lock()
        self._attempts = 0
        self._failures = 0
        self._latencies = []
        self._last_failure = None
        self._last_success = None

    def record(self, *, ok, latency=None):
        with self._lock:
            self._attempts += 1
            if ok:
                self._last_success = self._clock()
                if isinstance(latency, (int, float)) and latency >= 0:
                    self._latencies.append(float(latency))
                    if len(self._latencies) > self._max:
                        self._latencies.pop(0)
            else:
                self._failures += 1
                self._last_failure = self._clock()

    def snapshot(self):
        with self._lock:
            samples = sorted(self._latencies)
            if not samples:
                median = None
            elif len(samples) % 2:
                median = samples[len(samples) // 2]
            else:
                median = (samples[len(samples) // 2 - 1] + samples[len(samples) // 2]) / 2
            return {'attempts': self._attempts, 'failures': self._failures,
                    'successes': self._attempts - self._failures,
                    'error_rate': (self._failures / self._attempts) if self._attempts else 0.0,
                    'latency_ms_p50': median,
                    'last_failure': self._last_failure, 'last_success': self._last_success}
