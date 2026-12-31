"""Distributed GCRA (Valkey/Redis Lua) rate limiter and shared TTL JSON cache."""

from __future__ import annotations

import json
import logging
import math
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any

from fastapi import HTTPException, Request

logger = logging.getLogger("homematch.rate_limit")

_MAX_TRACKED_KEYS = 4096

# Atomic GCRA Lua script for Valkey/Redis:
# KEYS[1] = rate-limit key
# ARGV[1] = now_ms (float/int)
# ARGV[2] = emission_interval_ms (window_ms / max_requests)
# ARGV[3] = burst_tolerance_ms (window_ms)
# Returns: {allowed (1 or 0), retry_after_seconds}
_GCRA_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local emission = tonumber(ARGV[2])
local burst = tonumber(ARGV[3])

local tat = tonumber(redis.call('GET', key) or '0')
if tat < now then
  tat = now
end

local allow_at = tat - burst
if now < allow_at then
  local retry_ms = allow_at - now
  return {0, math.max(1, math.ceil(retry_ms / 1000.0))}
end

local new_tat = tat + emission
local ttl_sec = math.max(1, math.ceil((new_tat - now) / 1000.0) + 1)
redis.call('SETEX', key, ttl_sec, tostring(new_tat))
return {1, 0}
"""


def _connect_redis(redis_url: str | None):
    if not redis_url:
        return None
    try:
        import redis

        return redis.Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=0.4,
            socket_timeout=0.4,
        )
    except Exception:  # noqa: BLE001 - fall back to in-memory limiter if Valkey is unavailable.
        logger.warning("Unable to initialize Valkey/Redis rate limiter; falling back to memory.")
        return None


class SlidingWindowRateLimiter:
    """Rate limiter supporting atomic Valkey GCRA when REDIS_URL is set, with in-memory fallback."""

    def __init__(
        self,
        max_requests: int,
        window_seconds: int,
        *,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
        redis_url: str | None = None,
        redis_client: Any = None,
        audit_hook: Callable[[str, str], None] | None = None,
    ):
        self.max_requests = max(0, int(max_requests))
        self.window_seconds = max(1, int(window_seconds))
        self._clock = clock
        self._wall_clock = wall_clock
        self._redis = redis_client if redis_client is not None else _connect_redis(redis_url)
        self._audit_hook = audit_hook
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def _check_redis_gcra(self, composite: str) -> tuple[bool, int] | None:
        if self._redis is None:
            return None
        key = f"hm:rl:{composite}"
        now_ms = int(self._wall_clock() * 1000)
        window_ms = self.window_seconds * 1000.0
        emission_ms = window_ms / float(self.max_requests)
        burst_ms = max(0.0, window_ms - emission_ms)
        try:
            result = self._redis.eval(_GCRA_LUA, 1, key, now_ms, emission_ms, burst_ms)
            allowed = bool(int(result[0]))
            retry_after = int(result[1])
            return allowed, retry_after
        except Exception:
            logger.debug("Valkey GCRA eval failed; falling back to local limiter.", exc_info=True)
            return None

    def check(self, bucket: str, client_key: str) -> tuple[bool, int]:
        """Record an attempt if allowed; return `(allowed, retry_after_seconds)`."""
        if self.max_requests <= 0:
            return True, 0
        composite = f"{bucket}:{client_key}"

        distributed = self._check_redis_gcra(composite)
        if distributed is not None:
            return distributed

        now = self._clock()
        cutoff = now - self.window_seconds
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
            if self._audit_hook is not None:
                self._audit_hook(bucket, host)
            raise HTTPException(
                status_code=429,
                detail="Bạn thao tác quá nhanh. Vui lòng thử lại sau ít giây.",
                headers={"Retry-After": str(retry_after)},
            )


GCRARateLimiter = SlidingWindowRateLimiter


class SharedJsonCache:
    """Process-safe TTL JSON cache: uses Valkey/Redis when configured, falls back to local RAM."""

    def __init__(
        self,
        *,
        namespace: str,
        ttl_seconds: float = 300.0,
        max_local_entries: int = 256,
        redis_url: str | None = None,
        redis_client: Any = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.namespace = namespace
        self.ttl_seconds = max(1.0, float(ttl_seconds))
        self.max_local_entries = max(16, int(max_local_entries))
        self._redis = redis_client if redis_client is not None else _connect_redis(redis_url)
        self._clock = clock
        self._lock = threading.Lock()
        self._local: dict[str, tuple[float, Any]] = {}

    def _full_key(self, key: str) -> str:
        return f"hm:cache:{self.namespace}:{key}"

    def get(self, key: str) -> Any | None:
        if self._redis is not None:
            try:
                raw = self._redis.get(self._full_key(key))
                if raw is not None:
                    return json.loads(raw)
                return None
            except Exception:  # noqa: BLE001 - degrade gracefully to local TTL cache.
                logger.debug("Valkey cache get failed for %s; falling back locally.", key)

        now = self._clock()
        with self._lock:
            hit = self._local.get(key)
            if hit is None:
                return None
            expires_at, payload = hit
            if expires_at <= now:
                self._local.pop(key, None)
                return None
            return payload

    def set(self, key: str, payload: Any, *, ttl_seconds: float | None = None) -> None:
        ttl = max(1.0, float(ttl_seconds if ttl_seconds is not None else self.ttl_seconds))
        if self._redis is not None:
            try:
                serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
                self._redis.setex(self._full_key(key), round(ttl), serialized)
                return
            except Exception:  # noqa: BLE001 - degrade gracefully to local TTL cache.
                logger.debug("Valkey cache set failed for %s; falling back locally.", key)

        now = self._clock()
        with self._lock:
            if len(self._local) >= self.max_local_entries and key not in self._local:
                expired = [k for k, (exp, _) in self._local.items() if exp <= now]
                for k in expired:
                    self._local.pop(k, None)
                if len(self._local) >= self.max_local_entries:
                    oldest = min(self._local, key=lambda k: self._local[k][0])
                    self._local.pop(oldest, None)
            self._local[key] = (now + ttl, payload)
