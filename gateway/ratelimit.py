"""Per-subject request rate limiting for the NeXa gateway.

A fixed-window counter keyed by the verified session subject. The limiter is
deliberately in-process and bounded: it protects a single-host deployment from
credential-stuffing floods and runaway clients without adding a dependency.
It never stores prompts, tokens or provider credentials.
"""
from threading import Lock
from time import monotonic


class RateLimiter:
    """Thread-safe fixed-window limiter with bounded memory.

    ``check`` returns ``(allowed, retry_after_seconds)``. A subject that has
    exhausted its window is refused until the window rolls over; the caller
    turns that into HTTP 429 with a ``Retry-After`` header.
    """

    def __init__(self, limit, *, window=60.0, clock=monotonic, max_subjects=4096):
        if type(limit) is not int or not 1 <= limit <= 100000:
            raise ValueError('limit must be an integer between 1 and 100000')
        if isinstance(window, bool) or not isinstance(window, (int, float)) or not 1 <= window <= 3600:
            raise ValueError('window must be between 1 and 3600 seconds')
        if type(max_subjects) is not int or not 1 <= max_subjects <= 100000:
            raise ValueError('max_subjects must be between 1 and 100000')
        self.limit = limit
        self.window = float(window)
        self.clock = clock
        self.max_subjects = max_subjects
        self._lock = Lock()
        self._buckets = {}

    def check(self, subject):
        if not isinstance(subject, str) or not subject:
            return False, self.window
        now = self.clock()
        with self._lock:
            entry = self._buckets.get(subject)
            if entry is None or now >= entry[0] + self.window:
                if entry is None and len(self._buckets) >= self.max_subjects:
                    self._evict(now)
                self._buckets[subject] = [now, 1]
                return True, 0.0
            if entry[1] >= self.limit:
                return False, max(0.0, entry[0] + self.window - now)
            entry[1] += 1
            return True, 0.0

    def _evict(self, now):
        expired = [key for key, (start, _) in self._buckets.items()
                   if now >= start + self.window]
        for key in expired:
            del self._buckets[key]
        if len(self._buckets) >= self.max_subjects:
            oldest = min(self._buckets, key=lambda key: self._buckets[key][0])
            del self._buckets[oldest]

    def reset(self):
        with self._lock:
            self._buckets.clear()
