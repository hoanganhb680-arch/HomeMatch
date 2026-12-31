"""AI Gateway: multi-key Gemini pool, per-key circuit breakers, provider failover, and semantic cache."""

from __future__ import annotations

import hashlib
import os
import re
import threading
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from .rate_limit import SharedJsonCache

DEFAULT_KEY_COOLDOWN_SECONDS = 15.0

# Patterns that indicate personal state, mutation, or account-specific reasoning (NEVER cache!).
_NON_CACHEABLE_RE = re.compile(
    r"(\d|triệu|tr\b|củ\b|m2|m²|lưu\s+(?!ý\b)|đổi|sửa|xóa|hủy|tìm|phòng này|căn này|đính kèm|"
    r"ngân sách|mặc định|lâu dài|hồ sơ|so sánh|chủ nhà|quận|phường|đường|ngõ)",
    re.IGNORECASE,
)


@dataclass
class KeySlot:
    slot_id: str
    provider: str
    api_key: str
    cooldown_until: float = 0.0
    consecutive_503: int = 0
    total_requests: int = 0
    total_rate_limits: int = 0
    state: str = "CLOSED"  # CLOSED | OPEN | HALF_OPEN
    half_open_probe_in_flight: bool = False


@dataclass(frozen=True)
class ProviderRoute:
    provider: str
    model: str
    tier: str
    slot_id: str
    api_key: str | None = None
    base_url: str | None = None


def discover_gemini_keys(explicit_key: str | None = None) -> list[str]:
    """Collect deduplicated Gemini API keys from explicit arg, GEMINI_API_KEY, and BACKUP_1..N."""
    candidates: list[str] = []
    if explicit_key and explicit_key.strip():
        candidates.append(explicit_key.strip())
    primary = os.getenv("GEMINI_API_KEY", "").strip()
    if primary:
        candidates.append(primary)
    csv_keys = os.getenv("GEMINI_API_KEYS", "").strip()
    if csv_keys:
        candidates.extend(part.strip() for part in csv_keys.split(",") if part.strip())
    for idx in range(1, 11):
        val = os.getenv(f"GEMINI_API_KEY_BACKUP_{idx}", "").strip()
        if val:
            candidates.append(val)
    return list(dict.fromkeys(candidates))


def _normalize_query(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold().replace("đ", "d"))
    stripped = "".join(ch for ch in folded if not unicodedata.combining(ch))
    tokens = re.findall(r"[a-z0-9]+", stripped)
    return " ".join(tokens)


def is_cacheable_informational(text: str, *, has_attachment: bool = False) -> bool:
    """Only pure general-knowledge housing questions may hit the shared semantic cache."""
    if has_attachment or not text:
        return False
    cleaned = text.strip()
    if len(cleaned) < 12 or len(cleaned) > 240:
        return False
    return _NON_CACHEABLE_RE.search(cleaned) is None


class SemanticResponseCache:
    """Valkey-backed (with RAM fallback) exact + token-Jaccard semantic cache for general FAQs."""

    def __init__(
        self,
        *,
        redis_url: str | None = None,
        redis_client=None,
        ttl_seconds: float = 900.0,
        similarity_threshold: float = 0.82,
    ):
        self._cache = SharedJsonCache(
            namespace="ai_semantic",
            ttl_seconds=ttl_seconds,
            max_local_entries=256,
            redis_url=redis_url,
            redis_client=redis_client,
        )
        self._threshold = similarity_threshold
        self._lock = threading.Lock()
        self._recent_index: list[tuple[str, frozenset[str], str]] = []

    def get(self, text: str, *, has_attachment: bool = False) -> str | None:
        if not is_cacheable_informational(text, has_attachment=has_attachment):
            return None
        norm = _normalize_query(text)
        if not norm:
            return None
        exact_key = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:32]
        hit = self._cache.get(exact_key)
        if isinstance(hit, dict) and isinstance(hit.get("reply"), str):
            return hit["reply"]

        query_tokens = frozenset(norm.split())
        if len(query_tokens) < 3:
            return None
        with self._lock:
            best_score = 0.0
            best_key: str | None = None
            for _, tokens, key in self._recent_index:
                union = len(query_tokens | tokens)
                if union == 0:
                    continue
                score = len(query_tokens & tokens) / union
                if score >= self._threshold and score > best_score:
                    best_score = score
                    best_key = key
        if best_key:
            near = self._cache.get(best_key)
            if isinstance(near, dict) and isinstance(near.get("reply"), str):
                return near["reply"]
        return None

    def put(self, text: str, reply: str, *, has_attachment: bool = False) -> None:
        if not reply or not is_cacheable_informational(text, has_attachment=has_attachment):
            return
        norm = _normalize_query(text)
        if not norm:
            return
        key = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:32]
        self._cache.set(key, {"reply": reply, "norm": norm})
        tokens = frozenset(norm.split())
        with self._lock:
            self._recent_index = [item for item in self._recent_index if item[2] != key]
            self._recent_index.append((norm, tokens, key))
            if len(self._recent_index) > 128:
                self._recent_index = self._recent_index[-128:]


class AIGateway:
    """Multi-key rotation, per-key circuit breaker, tiered routing, and provider failover."""

    def __init__(
        self,
        *,
        gemini_keys: list[str] | None = None,
        gemini_model: str = "gemini-3.1-flash-lite",
        gemini_fast_model: str | None = None,
        openai_api_key: str | None = None,
        openai_model: str = "gpt-5.4-mini-2026-03-17",
        gateway_base_url: str | None = None,
        redis_url: str | None = None,
        redis_client=None,
        clock: Callable[[], float] = time.monotonic,
        default_cooldown_s: float = DEFAULT_KEY_COOLDOWN_SECONDS,
    ):
        self._clock = clock
        self._default_cooldown_s = max(1.0, float(default_cooldown_s))
        self._lock = threading.Lock()
        self._cursor = 0
        self.gemini_model = gemini_model
        self.gemini_fast_model = gemini_fast_model or gemini_model
        self.openai_api_key = openai_api_key.strip() if openai_api_key else None
        self.openai_model = openai_model
        self.gateway_base_url = gateway_base_url.strip() if gateway_base_url else None
        self.gemini_slots: list[KeySlot] = [
            KeySlot(slot_id=f"gemini-{idx}", provider="gemini", api_key=key)
            for idx, key in enumerate(gemini_keys or [])
            if key and key.strip()
        ]
        self.semantic_cache = SemanticResponseCache(
            redis_url=redis_url,
            redis_client=redis_client,
        )

    @classmethod
    def from_settings(
        cls,
        settings,
        *,
        explicit_gemini_key: str | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> AIGateway:
        # When an explicit key is supplied by unit tests (e.g. "test-only"), do not mix in host .env
        # keys unless GEMINI_USE_POOL_WITH_EXPLICIT=1; in production open(), explicit_gemini_key is None.
        if explicit_gemini_key is not None:
            keys = [explicit_gemini_key]
        else:
            keys = discover_gemini_keys()
        return cls(
            gemini_keys=keys,
            gemini_model=settings.gemini_model,
            openai_api_key=os.getenv("OPENAI_API_KEY") or None,
            openai_model=settings.openai_model,
            gateway_base_url=getattr(settings, "ai_gateway_base_url", None),
            redis_url=getattr(settings, "redis_url", None),
            clock=clock,
        )

    def _slot_can_accept_locked(self, slot: KeySlot, now: float) -> bool:
        if slot.state == "HALF_OPEN" and slot.half_open_probe_in_flight:
            return False
        return slot.cooldown_until <= now

    def acquire_gemini_key(self) -> KeySlot | None:
        """Select next healthy Gemini key with 3-state circuit breaker (CLOSED -> OPEN -> HALF_OPEN).

        When an OPEN slot's cooldown expires, it transitions to HALF_OPEN and admits strictly 1
        canary probe (`half_open_probe_in_flight = True`) until `mark_key_success` or failure.
        """
        now = self._clock()
        with self._lock:
            total = len(self.gemini_slots)
            if total == 0:
                return None
            for offset in range(total):
                idx = (self._cursor + offset) % total
                slot = self.gemini_slots[idx]
                if not self._slot_can_accept_locked(slot, now):
                    continue
                if slot.state == "OPEN":
                    slot.state = "HALF_OPEN"
                    slot.half_open_probe_in_flight = True
                elif slot.state == "HALF_OPEN":
                    slot.half_open_probe_in_flight = True
                self._cursor = (idx + 1) % total
                slot.total_requests += 1
                return slot
            return None

    def has_healthy_gemini_key(self) -> bool:
        now = self._clock()
        with self._lock:
            return any(self._slot_can_accept_locked(slot, now) for slot in self.gemini_slots)

    def mark_key_cooldown(self, slot_id: str, wait_seconds: float | None = None) -> bool:
        """Trip ONLY the failed key slot to OPEN; return True if another available key remains."""
        wait = (
            wait_seconds
            if wait_seconds is not None and wait_seconds > 0
            else self._default_cooldown_s
        )
        now = self._clock()
        with self._lock:
            for slot in self.gemini_slots:
                if slot.slot_id == slot_id:
                    slot.state = "OPEN"
                    slot.half_open_probe_in_flight = False
                    slot.cooldown_until = max(slot.cooldown_until, now + wait)
                    slot.total_rate_limits += 1
                    break
            return any(self._slot_can_accept_locked(slot, now) for slot in self.gemini_slots)

    def mark_key_503(self, slot_id: str) -> bool:
        """Trip a slot's circuit breaker to OPEN after 2 consecutive 503s (or 1 during HALF_OPEN)."""
        now = self._clock()
        with self._lock:
            for slot in self.gemini_slots:
                if slot.slot_id == slot_id:
                    slot.consecutive_503 += 1
                    if slot.state == "HALF_OPEN" or slot.consecutive_503 >= 2:
                        slot.state = "OPEN"
                        slot.half_open_probe_in_flight = False
                        slot.cooldown_until = max(
                            slot.cooldown_until, now + self._default_cooldown_s
                        )
                    break
            return any(self._slot_can_accept_locked(slot, now) for slot in self.gemini_slots)

    def mark_key_success(self, slot_id: str) -> None:
        """Close the circuit breaker (HALF_OPEN/OPEN -> CLOSED) and clear consecutive error state."""
        with self._lock:
            for slot in self.gemini_slots:
                if slot.slot_id == slot_id:
                    slot.state = "CLOSED"
                    slot.half_open_probe_in_flight = False
                    slot.consecutive_503 = 0
                    slot.cooldown_until = 0.0
                    break

    def select_failover_chain(self, *, tier: str = "standard") -> list[ProviderRoute]:
        """Return ordered provider routes: all available Gemini slots -> OpenAI -> Gateway fallback."""
        now = self._clock()
        routes: list[ProviderRoute] = []
        g_model = self.gemini_fast_model if tier == "fast" else self.gemini_model
        with self._lock:
            total = len(self.gemini_slots)
            for offset in range(total):
                idx = (self._cursor + offset) % total
                slot = self.gemini_slots[idx]
                if self._slot_can_accept_locked(slot, now):
                    routes.append(
                        ProviderRoute(
                            provider="gemini",
                            model=g_model,
                            tier=tier,
                            slot_id=slot.slot_id,
                            api_key=slot.api_key,
                        )
                    )
        if self.openai_api_key:
            routes.append(
                ProviderRoute(
                    provider="openai",
                    model=self.openai_model,
                    tier=tier,
                    slot_id="openai-primary",
                    api_key=self.openai_api_key,
                )
            )
        if self.gateway_base_url:
            routes.append(
                ProviderRoute(
                    provider="openai_compatible",
                    model=g_model,
                    tier=tier,
                    slot_id="gateway-fallback",
                    base_url=self.gateway_base_url,
                )
            )
        return routes

    def health_snapshot(self) -> dict:
        now = self._clock()
        with self._lock:
            slots = [
                {
                    "slot_id": s.slot_id,
                    "state": s.state,
                    "half_open_probe_in_flight": s.half_open_probe_in_flight,
                    "healthy": self._slot_can_accept_locked(s, now),
                    "cooldown_remaining_s": round(max(0.0, s.cooldown_until - now), 2),
                    "total_requests": s.total_requests,
                    "total_rate_limits": s.total_rate_limits,
                }
                for s in self.gemini_slots
            ]
        return {
            "gemini_total_keys": len(slots),
            "gemini_healthy_keys": sum(1 for s in slots if s["healthy"]),
            "openai_failover_configured": bool(self.openai_api_key),
            "gateway_fallback_configured": bool(self.gateway_base_url),
            "slots": slots,
        }
