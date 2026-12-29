"""Thread-safe, configurable sliding-window rate limiter for public auth endpoints."""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import HTTPException, Request

_MAX_TRACKED_KEYS = 4096


class SlidingWindowRateLimiter:
    """In-memory sliding-window rate limiter with bounded key cardinality and injectable clock."""

    def __init__(
        self,
        max_requests: int,
        window_seconds: int,
        *,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.max_requests = max(0, int(max_requests))
        self.window_seconds = max(1, int(window_seconds))
        self._clock = clock
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def check(self, bucket: str, client_key: str) -> tuple[bool, int]:
        """Record an attempt if allowed; return `(allowed, retry_after_seconds)`."""
        if self.max_requests <= 0:
            return True, 0
        now = self._clock()
        cutoff = now - self.window_seconds
        composite = f"{bucket}:{client_key}"

        with self._lock:
            if len(self._hits) >= _MAX_TRACKED_KEYS and composite not in self._hits:
                stale = [
                    k for k, stamps in self._hits.items() if not stamps or stamps[-1] <= cutoff
                ]
                for k in stale:
                    del self._hits[k]
                if len(self._hits) >= _MAX_TRACKED_KEYS:
                    oldest_key = next(iter(self._hits))
                    del self._hits[oldest_key]

            stamps = self._hits.setdefault(composite, deque())
            while stamps and stamps[0] <= cutoff:
                stamps.popleft()

            if len(stamps) >= self.max_requests:
                retry_after = max(1, math.ceil(self.window_seconds - (now - stamps[0])))
                return False, retry_after

            stamps.append(now)
            return True, 0

    def enforce(self, bucket: str, request: Request) -> None:
        host = request.client.host if request.client and request.client.host else "unknown"
        allowed, retry_after = self.check(bucket, host)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Bạn thao tác quá nhanh. Vui lòng thử lại sau ít giây.",
                headers={"Retry-After": str(retry_after)},
            )
