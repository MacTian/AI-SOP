"""In-process login failure rate limiter.

The API runs as a single process; this limiter protects against password
spraying and accidental credential loops without adding an external store.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import Callable

from backend.config import settings


class LoginRateLimiter:
    """Track failed login attempts per client/username key."""

    def __init__(self, clock: Callable[[], float] | None = None):
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._failures: dict[str, deque[float]] = {}
        self._locked_until: dict[str, float] = {}

    def _prune(self, key: str, now: float) -> deque[float]:
        window = max(1, int(settings.login_rate_limit_window_seconds))
        failures = self._failures.setdefault(key, deque())
        while failures and failures[0] <= now - window:
            failures.popleft()
        return failures

    def retry_after(self, key: str) -> int:
        """Return remaining lockout seconds, or 0 when the key may proceed."""
        with self._lock:
            now = self._clock()
            locked_until = self._locked_until.get(key, 0.0)
            if locked_until > now:
                return max(1, math.ceil(locked_until - now))
            if locked_until:
                self._locked_until.pop(key, None)
            self._prune(key, now)
            return 0

    def record_failure(self, key: str) -> int:
        """Record a failure and return the new lockout seconds (0 if not locked)."""
        with self._lock:
            now = self._clock()
            failures = self._prune(key, now)
            failures.append(now)
            attempts = max(1, int(settings.login_rate_limit_attempts))
            if len(failures) >= attempts:
                lockout = max(1, int(settings.login_lockout_seconds))
                self._locked_until[key] = now + lockout
                failures.clear()
                return lockout
            return 0

    def reset(self, key: str) -> None:
        """Clear failure state after a successful login."""
        with self._lock:
            self._failures.pop(key, None)
            self._locked_until.pop(key, None)

    def clear(self) -> None:
        """Clear all state (tests and maintenance)."""
        with self._lock:
            self._failures.clear()
            self._locked_until.clear()


login_limiter = LoginRateLimiter()
