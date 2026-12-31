import asyncio
import logging
import math
import re
import time
from itertools import islice
from typing import Literal

from langgraph.store.memory import InMemoryStore
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from .agents.guardrail_critic import detect_prompt_injection
from .db import (
    Outbox,
    Privacy,
    Thread,
    build_engine,
    lock_account,
    make_session_factory,
    memory_gate,
    uid,
)
from .settings import Settings

logger = logging.getLogger("homematch.memory")
ACTIVE_DELETION = {"WAITING", "SUBMITTING", "DELETING", "NEEDS_RECONCILIATION", "FAILED"}
ACTIVE_INGESTION = {"QUEUED", "DISPATCHING", "ACCEPTED", "UNKNOWN"}

_EXTERNAL_AD_RE = re.compile(
    r"(https?://\S+|zalo\s*[:.]|sđt\s*[:.]|lh\s*[:.]|liên\s*hệ\s*chính\s*chủ|"
    r"cho\s*thuê\s*phòng.*điện\s*\d|địa\s*chỉ\s*:)",
    re.IGNORECASE,
)
_PROVENANCE_TRUST = {
    "user_verified": 1.0,
    "inferred": 0.65,
    "untrusted_external_excerpt": 0.0,
}


def classify_message_provenance(text: str, *, attached_listing: bool = False) -> str:
    """Classify turn text provenance to prevent OWASP Agentic ASI06 memory poisoning."""
    if attached_listing:
        return "untrusted_external_excerpt"
    injected, _ = detect_prompt_injection(text)
    if injected:
        return "untrusted_external_excerpt"
    if len(text or "") >= 140 and _EXTERNAL_AD_RE.search(text or ""):
        return "untrusted_external_excerpt"
    return "user_verified"


def rank_and_decay_facts(
    facts: list[dict | str],
    *,
    now: float | None = None,
    half_life_days: float = 30.0,
    min_score: float = 0.25,
    max_items: int = 5,
) -> list[str]:
    """Filter untrusted/injected facts and rank remaining memories by provenance * time-decay."""
    ts = now if now is not None else time.time()
    half_life_s = max(86_400.0, float(half_life_days) * 86_400.0)
    scored: list[tuple[float, str]] = []
    for raw in facts:
        if isinstance(raw, str):
            text = raw.strip()
            provenance = "user_verified"
            recorded_at = ts
        elif isinstance(raw, dict):
            text = str(raw.get("fact") or raw.get("text") or "").strip()
            provenance = str(raw.get("provenance") or "inferred")
            recorded_at = float(raw.get("recorded_at") or ts)
        else:
            continue
        if not text:
            continue
        injected, _ = detect_prompt_injection(text)
        if injected:
            continue
        trust = _PROVENANCE_TRUST.get(provenance, 0.5)
        if trust <= 0.0:
            continue
        age_s = max(0.0, ts - recorded_at)
        decay = math.pow(0.5, age_s / half_life_s)
        score = trust * decay
        if score >= min_score:
            scored.append((score, text[:140]))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [text for _, text in scored[:max_items]]


ReplyStyle = Literal["concise", "balanced", "detailed"]
NegotiationTone = Literal["polite", "direct"]
CommuteMode = Literal["WALK", "BICYCLE", "MOTORBIKE", "CAR"]


class ProceduralProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reply_style: ReplyStyle = "balanced"
    negotiation_tone: NegotiationTone = "polite"
    preferred_commute_mode: CommuteMode | None = None
    avoid_jargon: bool = False
    updated_at: float = 0.0


class ProceduralMemoryStore:
    """Owner-isolated procedural memory backed by LangGraph BaseStore (InMemory or PostgresStore)."""

    def __init__(self, store=None):
        self._store = store if store is not None else InMemoryStore()

    @staticmethod
    def _ns(owner_id: str) -> tuple[str, str]:
        return ("homematch_procedural", owner_id)

    def get(self, owner_id: str) -> ProceduralProfile:
        item = self._store.get(self._ns(owner_id), "preferences")
        if item is None or not isinstance(item.value, dict):
            return ProceduralProfile()
        return ProceduralProfile.model_validate(item.value)

    def update(self, owner_id: str, **changes) -> ProceduralProfile:
        current = self.get(owner_id).model_dump()
        for key, value in changes.items():
            if value is not None:
                current[key] = value
        current["updated_at"] = time.time()
        profile = ProceduralProfile.model_validate(current)
        self._store.put(self._ns(owner_id), "preferences", profile.model_dump())
        return profile

    def clear(self, owner_id: str) -> None:
        self._store.delete(self._ns(owner_id), "preferences")


class IngestionRejected(RuntimeError):
    """The provider stopped before writing any data from this event."""


class MemoryConflict(RuntimeError):
    pass


def public_deletion(deletion):
    return {key: value for key, value in deletion.items() if key != "provider_task_id"}


class ZepProvider:
    name = "zep"

    def __init__(self, api_key: str):
        from zep_cloud.client import Zep

        self.client = Zep(api_key=api_key, timeout=2, max_retries=0)

    def create_user(self, key):
        return self.client.user.create(idempotency_key=f"{key}:user").uuid_

    def create_thread(self, user, key):
        return self.client.thread.create(user_uuid=user, idempotency_key=f"{key}:thread").uuid_

    def ingest(self, thread, messages, key):
        from zep_cloud.types import AddMessage

        result = self.client.thread.add_messages(
            thread,
            messages=[AddMessage(**message) for message in messages],
            return_context=False,
            ignore_roles=["assistant"],
            idempotency_key=key,
        )
        return result.task.uuid_ if result.task else None

    def delete(self, user, key):
        result = self.client.user.delete(user, idempotency_key=key)
        return result.task.uuid_ if result.task else None

    def task(self, task_id):
        return self.client.task.get(task_id).status

    def search(self, user, query, timeout):
        results = self.client.graph.search_edges(
            user, query=query, page_size=5, request_options={"timeout_in_seconds": timeout}
        )
        return [edge.fact for edge in islice(results, 5) if edge.fact]


class MemoryService:
    def __init__(self, sessions, engine, settings, *, provider=None, poll_interval=2.0):
        self.sessions = sessions
        self.engine = engine
        choice = settings.selected_memory_provider() if provider is None else None
        if choice == "graphiti":
            # Load the local provider before the first timed retrieval.
            from .graphiti_memory import GraphitiProvider

            provider = GraphitiProvider(settings)
        elif choice == "zep":
            provider = ZepProvider(settings.zep_key)
        self.provider = provider
        self.provider_name = getattr(provider, "name", "zep") if provider is not None else "offline"
        self.poll_interval = poll_interval

    def status(self, owner) -> dict:
        with self.sessions() as db:
            privacy = db.get(Privacy, owner)
            return {
                "memory_enabled": bool(privacy and privacy.memory_enabled),
                "provider": self.provider_name,
                "bound_provider": privacy.memory_provider if privacy else None,
                "memory_epoch": privacy.memory_epoch if privacy else 0,
                "deletion": public_deletion(privacy.deletion)
                if privacy and privacy.deletion
                else {"status": "NOT_REQUESTED"},
            }

    def set_enabled(self, owner: str, enabled: bool) -> dict:
        with memory_gate(self.engine, owner), self.sessions.begin() as db:
            lock_account(db, owner)
            privacy = db.get(Privacy, owner)
            if enabled and privacy.deletion.get("status") in ACTIVE_DELETION:
                raise MemoryConflict("Chờ đối soát hoặc hoàn tất xóa trước khi bật bộ nhớ.")
            if enabled:
                if privacy.memory_provider not in (None, self.provider_name):
                    raise MemoryConflict("Cần xử lý bộ nhớ đã liên kết trước khi đổi dịch vụ.")
                privacy.memory_provider = self.provider_name
            if privacy.memory_enabled != enabled:
                privacy.consent_revision += 1
                privacy.memory_enabled = enabled
            if not enabled:
                self.cancel_queued(db, owner)
                if not privacy.zep_user_id and not self.has_inflight(db, owner):
                    privacy.memory_provider = None
        return self.status(owner)

    @staticmethod
    def has_inflight(db, owner):
        return (
            db.scalar(
                select(Outbox.id)
                .where(
                    Outbox.owner_id == owner,
                    Outbox.kind == "ZEP_INGEST",
                    Outbox.state.in_(("DISPATCHING", "ACCEPTED", "UNKNOWN")),
                )
                .limit(1)
            )
            is not None
        )

    def cancel_queued(self, db, owner):
        for event in db.scalars(
            select(Outbox).where(
                Outbox.kind == "ZEP_INGEST", Outbox.owner_id == owner, Outbox.state == "QUEUED"
            )
        ):
            event.state = "CANCELLED"
            event.payload = {}

    def delete(self, owner: str) -> dict:
        with memory_gate(self.engine, owner), self.sessions.begin() as db:
            lock_account(db, owner)
            privacy = db.get(Privacy, owner)
            if privacy.deletion.get("status") in ACTIVE_DELETION - {"FAILED"}:
                return public_deletion(privacy.deletion)
            privacy.memory_enabled = False
            privacy.memory_epoch += 1
            privacy.consent_revision += 1
            self.cancel_queued(db, owner)
            pending = bool(privacy.zep_user_id or self.has_inflight(db, owner))
            if not pending:
                privacy.memory_provider = None
            privacy.deletion = {
                "id": uid(),
                "status": (
                    "NEEDS_RECONCILIATION" if privacy.memory_provider == "unresolved" else "WAITING"
                )
                if pending
                else "COMPLETED",
                "requested_at": time.time(),
            }
            return public_deletion(privacy.deletion)

    def enqueue_turn(
        self,
        db,
        owner,
        thread_id,
        user_message,
        assistant_message=None,
        *,
        accepted_revision,
        untrusted_external: bool = False,
    ):
        # OWASP Agentic ASI06: classify provenance & block untrusted external listing text.
        provenance = classify_message_provenance(
            user_message.text, attached_listing=untrusted_external
        )
        if provenance != "user_verified":
            return
        privacy = db.get(Privacy, owner)
        if (
            not self.provider
            or not privacy
            or not privacy.memory_enabled
            or privacy.memory_provider != self.provider_name
            or privacy.consent_revision != accepted_revision
            or privacy.deletion.get("status") in ACTIVE_DELETION
        ):
            return
        messages = [{"content": user_message.text[:4000], "role": "user"}]
        if assistant_message:
            messages.append({"content": assistant_message.text[:4000], "role": "assistant"})
        db.add(
            Outbox(
                owner_id=owner,
                epoch=privacy.memory_epoch,
                kind="ZEP_INGEST",
                payload={
                    "key": user_message.id,
                    "thread_id": thread_id,
                    "provenance": provenance,
                    "recorded_at": time.time(),
                    "messages": messages,
                },
            )
        )

    async def retrieve(
        self, owner_id, thread_id, message_text, *, accepted_revision=None
    ) -> list[str]:
        if not self.provider or accepted_revision is None:
            return []
        deadline = time.monotonic() + 0.8
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(
                    self._retrieve, owner_id, thread_id, message_text, deadline, accepted_revision
                ),
                timeout=0.8,
            )
        except Exception as error:  # noqa: BLE001 - retrieval is optional at the vendor boundary.
            logger.info("memory_retrieval_fallback error_class=%s", type(error).__name__)
            return []

    def _retrieve(self, owner, thread_id, message_text, deadline, accepted_revision):
        with memory_gate(self.engine, owner, wait=False) as acquired:
            if not acquired:
                return []
            with self.sessions() as db:
                privacy = db.get(Privacy, owner)
                thread = db.get(Thread, thread_id)
                if (
                    not thread
                    or thread.owner_id != owner
                    or not privacy
                    or not privacy.memory_enabled
                    or privacy.memory_provider != self.provider_name
                    or privacy.consent_revision != accepted_revision
                    or not privacy.zep_user_id
                    or privacy.zep_user_epoch != privacy.memory_epoch
                    or privacy.deletion.get("status") in ACTIVE_DELETION
                ):
                    return []
                user = privacy.zep_user_id
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return []
            facts = self.provider.search(user, message_text[:1200], remaining)
            # Filter injected/untrusted facts and apply provenance * time-decay ranking (ASI06).
            return rank_and_decay_facts(list(facts), max_items=5)

    def step(self) -> bool:
        if self.provider is None:
            return False
        with self.sessions() as db:
            owners = list(db.scalars(select(Privacy.owner_id).order_by(Privacy.owner_id)))
        moved = False
        for owner in owners:
            with memory_gate(self.engine, owner):
                moved = self._step_owner(owner) or moved
        return moved

    def _step_owner(self, owner):
        with self.sessions() as db:
            privacy = db.get(Privacy, owner)
            if privacy.memory_provider != self.provider_name:
                return False
            deletion = dict(privacy.deletion)
            event_query = (
                select(Outbox)
                .where(
                    Outbox.owner_id == owner,
                    Outbox.kind == "ZEP_INGEST",
                    Outbox.state.in_(ACTIVE_INGESTION),
                )
                .order_by(Outbox.id)
                .limit(1)
            )
            if db.bind is not None and db.bind.dialect.name == "postgresql":
                event_query = event_query.with_for_update(skip_locked=True)
            event = db.scalar(event_query)
        if event and event.state == "DISPATCHING":
            self._event(event.id, "UNKNOWN")
            event.state = "UNKNOWN"
        if event and event.state == "UNKNOWN":
            if deletion.get("status") == "WAITING":
                self._deletion(owner, deletion, "NEEDS_RECONCILIATION")
                return True
            return False
        if event and event.state == "ACCEPTED":
            if event.available_at > time.time():
                return False
            return self._poll_ingestion(event)
        if deletion.get("status") in ACTIVE_DELETION:
            return self._advance_deletion(privacy, deletion)
        if event and event.state == "QUEUED" and event.available_at <= time.time():
            return self._dispatch(privacy, event)
        return False

    def _event(self, event_id, state, *, task_id=None):
        with self.sessions.begin() as db:
            event = db.get(Outbox, event_id)
            payload = dict(event.payload)
            if task_id:
                payload["task_id"] = task_id
            if state in ("PROCESSED", "FAILED", "CANCELLED", "ACCEPTED", "UNKNOWN"):
                payload.pop("messages", None)
            if state == "DISPATCHING":
                event.attempts += 1
            event.state = state
            event.payload = payload
            event.available_at = time.time() + self.poll_interval

    def _dispatch(self, privacy, event):
        if not privacy.memory_enabled or privacy.memory_epoch != event.epoch:
            self._event(event.id, "CANCELLED")
            return True
        self._event(event.id, "DISPATCHING")
        try:
            thread_id, key = event.payload["thread_id"], event.payload["key"]
            with self.sessions() as db:
                thread = db.get(Thread, thread_id)
                if not thread or thread.owner_id != privacy.owner_id:
                    self._event(event.id, "CANCELLED")
                    return True
            user = privacy.zep_user_id
            if not user or privacy.zep_user_epoch != event.epoch:
                user = self.provider.create_user(key)
                with self.sessions.begin() as db:
                    row = db.get(Privacy, privacy.owner_id)
                    row.zep_user_id, row.zep_user_epoch = user, event.epoch
            remote_thread = thread.zep_thread_id
            if not remote_thread or thread.zep_epoch != event.epoch:
                remote_thread = self.provider.create_thread(user, key)
                with self.sessions.begin() as db:
                    row = db.get(Thread, thread_id)
                    row.zep_thread_id, row.zep_epoch = remote_thread, event.epoch
            task = self.provider.ingest(remote_thread, event.payload["messages"], key)
            self._event(event.id, "ACCEPTED" if task else "UNKNOWN", task_id=task)
        except Exception as error:  # noqa: BLE001 - unknown dispatch outcome must be reconciled.
            logger.warning(
                "memory_ingestion_error event_id=%s error_class=%s", event.id, type(error).__name__
            )
            code = getattr(error, "status_code", None)
            definite_rejection = isinstance(error, IngestionRejected) or (
                isinstance(code, int) and 400 <= code < 500 and code != 408
            )
            self._event(event.id, "FAILED" if definite_rejection else "UNKNOWN")
        return True

    def _poll_ingestion(self, event):
        try:
            status = self.provider.task(event.payload["task_id"])
        except Exception:  # noqa: BLE001 - retry the read of the existing provider task.
            status = None
        next_state = {"succeeded": "PROCESSED", "partial": "PROCESSED", "failed": "FAILED"}.get(
            status, "ACCEPTED"
        )
        self._event(event.id, next_state)
        return next_state != "ACCEPTED"

    def _deletion(self, owner, deletion, status, **updates):
        with self.sessions.begin() as db:
            privacy = db.get(Privacy, owner)
            privacy.deletion = {**deletion, **updates, "status": status}
            if status == "COMPLETED":
                privacy.memory_provider = None
                privacy.zep_user_id = None
                privacy.zep_user_epoch = None
                for thread in db.scalars(select(Thread).where(Thread.owner_id == owner)):
                    thread.zep_thread_id = None
                    thread.zep_epoch = None

    def _advance_deletion(self, privacy, deletion):
        owner, status = privacy.owner_id, deletion["status"]
        if status == "SUBMITTING":
            self._deletion(owner, deletion, "NEEDS_RECONCILIATION")
        elif status == "WAITING":
            if not privacy.zep_user_id:
                self._deletion(owner, deletion, "COMPLETED", completed_at=time.time())
                return True
            self._deletion(owner, deletion, "SUBMITTING")
            try:
                task_id = self.provider.delete(privacy.zep_user_id, deletion["id"])
            except Exception as error:  # noqa: BLE001 - submission failures must not report completion.
                logger.warning("memory_deletion_error error_class=%s", type(error).__name__)
                code = getattr(error, "status_code", None)
                state = (
                    "FAILED"
                    if isinstance(code, int) and 400 <= code < 500 and code != 408
                    else "NEEDS_RECONCILIATION"
                )
                self._deletion(owner, deletion, state)
            else:
                self._deletion(
                    owner,
                    deletion,
                    "DELETING" if task_id else "NEEDS_RECONCILIATION",
                    provider_task_id=task_id,
                )
        elif status == "DELETING":
            try:
                progress = self.provider.task(deletion["provider_task_id"])
            except Exception:  # noqa: BLE001 - keep the existing task pending for another poll.
                return False
            if progress == "succeeded":
                self._deletion(
                    owner,
                    {k: v for k, v in deletion.items() if k != "provider_task_id"},
                    "COMPLETED",
                    completed_at=time.time(),
                )
            elif progress in ("failed", "partial"):
                self._deletion(owner, deletion, "FAILED")
            else:
                return False
        else:
            return False
        return True


def main():
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    engine = build_engine(settings.database_url)
    sessions = make_session_factory(engine)
    memory = MemoryService(sessions, engine, settings)
    catalog_service = None
    if settings.catalog_sync_enabled:
        from .catalog import CatalogService
        from .preferences import PreferenceService
        from .saved_offers import SavedOfferService

        prefs = PreferenceService(sessions)
        catalog_service = CatalogService(
            sessions, prefs, SavedOfferService(sessions, prefs, settings), settings
        )
    last_cleanup_at = 0.0
    try:
        while True:
            try:
                memory.step()
            except Exception as error:  # noqa: BLE001 - keep the worker alive for later attempts.
                logger.warning("memory_worker_error error_class=%s", type(error).__name__)
            if catalog_service is not None:
                try:
                    asyncio.run(catalog_service.sync_if_due())
                except Exception as error:  # noqa: BLE001 - catalog sync never blocks worker.
                    logger.warning("catalog_sync_worker_error error_class=%s", type(error).__name__)
            if (
                settings.guest_cleanup_enabled
                and time.time() - last_cleanup_at >= settings.cleanup_interval_seconds
            ):
                try:
                    from .personal_access import cleanup_expired_guests_and_sessions

                    cleanup_expired_guests_and_sessions(
                        sessions, retention_seconds=settings.guest_retention_seconds
                    )
                    last_cleanup_at = time.time()
                except Exception as error:  # noqa: BLE001 - cleanup never blocks worker.
                    logger.warning(
                        "guest_cleanup_worker_error error_class=%s", type(error).__name__
                    )
            time.sleep(2)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
