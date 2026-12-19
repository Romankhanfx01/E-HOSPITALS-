"""Fixed-window rate limiting (AUTH-010).

A generic kernel service keyed by an opaque string (client IP, username, or a
combination). The in-memory implementation is suitable for a single process;
Phase 1 runs one API instance and the store can be swapped for Redis later.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from threading import Lock
from typing import Protocol


class RateLimiter(Protocol):
    def allow(self, key: str) -> bool:
        """Return True if the request is within the limit for this key."""
        ...


class InMemoryRateLimiter:
    """Sliding fixed-window counter with a defensive lock."""

    def __init__(
        self,
        limit: int,
        window_seconds: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        if window_seconds < 1:
            raise ValueError("window_seconds must be at least 1")
        self._limit = limit
        self._window = float(window_seconds)
        self._clock = clock
        self._entries: dict[str, tuple[float, int]] = {}
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        now = self._clock()
        with self._lock:
            window_start, count = self._entries.get(key, (now, 0))
            if now - window_start >= self._window:
                # New window begins with this request.
                self._entries[key] = (now, 1)
                return True
            if count >= self._limit:
                return False
            self._entries[key] = (window_start, count + 1)
            return True
