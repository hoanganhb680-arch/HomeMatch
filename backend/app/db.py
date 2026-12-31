import time
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def uid() -> str:
    return str(uuid4())


def utcnow() -> datetime:
    return datetime.now(UTC)


Json = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[str] = mapped_column(String(60), primary_key=True)
    password_hash: Mapped[str] = mapped_column(String(256))


class PersonalAccess(Base):
    __tablename__ = "personal_access"

    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    username: Mapped[str | None] = mapped_column(String(60), unique=True)
    recovery_hash: Mapped[str | None] = mapped_column(String(64))


class LoginSession(Base):
    __tablename__ = "login_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    expires_at: Mapped[float] = mapped_column(Float)


class Search(Base):
    __tablename__ = "search_contexts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    title: Mapped[str] = mapped_column(String(160), default="Đợt tìm nhà")
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class Thread(Base):
    __tablename__ = "conversation_threads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    search_id: Mapped[str] = mapped_column(ForeignKey("search_contexts.id"), index=True)
    title: Mapped[str] = mapped_column(String(160), default="Cuộc trò chuyện")
    state: Mapped[dict] = mapped_column(Json, default=dict)
    zep_thread_id: Mapped[str | None] = mapped_column(String(64))
    zep_epoch: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (UniqueConstraint("run_id", "role"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    thread_id: Mapped[str] = mapped_column(ForeignKey("conversation_threads.id"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("agent_runs.id"))
    role: Mapped[str] = mapped_column(String(12))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class Profile(Base):
    __tablename__ = "preference_profiles"
    __table_args__ = (UniqueConstraint("owner_id", "scope", "scope_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    scope: Mapped[str] = mapped_column(String(20))
    scope_key: Mapped[str] = mapped_column(String(36))
    search_id: Mapped[str | None] = mapped_column(ForeignKey("search_contexts.id"))
    document: Mapped[dict] = mapped_column(Json)
    version: Mapped[int] = mapped_column(Integer, default=0)


class Revision(Base):
    __tablename__ = "preference_revisions"
    __table_args__ = (UniqueConstraint("profile_id", "version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    profile_id: Mapped[str] = mapped_column(ForeignKey("preference_profiles.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    previous_version: Mapped[int] = mapped_column(Integer)
    before: Mapped[dict] = mapped_column(Json)
    after: Mapped[dict] = mapped_column(Json)
    changes: Mapped[list] = mapped_column(Json)
    operation_id: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class Run(Base):
    __tablename__ = "agent_runs"
    __table_args__ = (UniqueConstraint("thread_id", "request_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    thread_id: Mapped[str] = mapped_column(ForeignKey("conversation_threads.id"), index=True)
    request_id: Mapped[str] = mapped_column(String(36))
    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="RUNNING")
    deadline: Mapped[float] = mapped_column(Float)
    cancelled: Mapped[bool] = mapped_column(default=False)
    memory_consent_revision: Mapped[int | None] = mapped_column(Integer)
    result: Mapped[dict] = mapped_column(Json, default=dict)
    counters: Mapped[dict] = mapped_column(Json, default=dict)
    execution: Mapped[dict] = mapped_column(Json, default=dict, server_default="{}")
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


Index(
    "one_running_run_per_thread",
    Run.thread_id,
    unique=True,
    postgresql_where=Run.status == "RUNNING",
    sqlite_where=Run.status == "RUNNING",
)


class RunEvent(Base):
    __tablename__ = "run_events"
    __table_args__ = (UniqueConstraint("run_id", "sequence"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    run_id: Mapped[str] = mapped_column(ForeignKey("agent_runs.id"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict] = mapped_column(Json)
    timestamp: Mapped[float] = mapped_column(Float, default=time.time)


class Receipt(Base):
    __tablename__ = "operation_receipts"

    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    operation_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("agent_runs.id"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(Json)


class Snapshot(Base):
    __tablename__ = "profile_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    search_id: Mapped[str] = mapped_column(ForeignKey("search_contexts.id"))
    document: Mapped[dict] = mapped_column(Json)


class ResearchJob(Base):
    __tablename__ = "research_jobs"
    __table_args__ = (
        UniqueConstraint("owner_id", "request_id"),
        Index("ix_research_queue", "status", "created_at"),
        Index("ix_research_history", "search_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    search_id: Mapped[str] = mapped_column(ForeignKey("search_contexts.id"))
    run_id: Mapped[str | None] = mapped_column(ForeignKey("agent_runs.id"), unique=True)
    snapshot_id: Mapped[str] = mapped_column(ForeignKey("profile_snapshots.id"))
    versions: Mapped[dict] = mapped_column(Json)
    request_id: Mapped[str] = mapped_column(String(36))
    fingerprint: Mapped[str] = mapped_column(String(64))
    inputs: Mapped[dict] = mapped_column(Json, default=dict)
    origin: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="QUEUED")
    created_at: Mapped[float] = mapped_column(Float, default=time.time)
    deadline: Mapped[float] = mapped_column(Float)
    lease: Mapped[str | None] = mapped_column(String(36))
    lease_until: Mapped[float | None] = mapped_column(Float)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    execution: Mapped[dict] = mapped_column(Json, default=dict, server_default="{}")
    report: Mapped[dict] = mapped_column(Json, default=dict)
    expires_at: Mapped[float | None] = mapped_column(Float, index=True)


class ResearchBinding(Base):
    """A wire message can be replayed but never redirected to another effect."""

    __tablename__ = "research_bindings"
    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    message_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    is_root: Mapped[bool] = mapped_column(default=False)
    job_id: Mapped[str] = mapped_column(
        ForeignKey("research_jobs.id", ondelete="CASCADE"), index=True
    )
    snapshot_id: Mapped[str] = mapped_column(ForeignKey("profile_snapshots.id"))


class Privacy(Base):
    __tablename__ = "privacy_settings"

    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    memory_enabled: Mapped[bool] = mapped_column(default=False)
    memory_epoch: Mapped[int] = mapped_column(Integer, default=0)
    consent_revision: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    memory_provider: Mapped[str | None] = mapped_column(String(16))
    zep_user_id: Mapped[str | None] = mapped_column(String(64))
    zep_user_epoch: Mapped[int | None] = mapped_column(Integer)
    deletion: Mapped[dict] = mapped_column(Json, default=dict)


class Outbox(Base):
    __tablename__ = "outbox_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    epoch: Mapped[int | None] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(24), default="QUEUED", index=True)
    payload: Mapped[dict] = mapped_column(Json)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[float] = mapped_column(Float, default=time.time)


class SavedOffer(Base):
    """Account-scoped saved rental offers (from F02 search or manual entry)."""

    __tablename__ = "saved_offers"
    __table_args__ = (
        UniqueConstraint("owner_id", "search_id", "offer_key"),
        UniqueConstraint("owner_id", "request_id"),
        Index("ix_saved_offers_owner_search", "owner_id", "search_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    search_id: Mapped[str] = mapped_column(ForeignKey("search_contexts.id"), index=True)
    origin: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="SAVED")
    source_job_id: Mapped[str | None] = mapped_column(
        ForeignKey("research_jobs.id", ondelete="SET NULL")
    )
    offer_key: Mapped[str] = mapped_column(String(512))
    request_id: Mapped[str | None] = mapped_column(String(36))
    fingerprint: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(240))
    url: Mapped[str | None] = mapped_column(String(2083))
    source: Mapped[str] = mapped_column(String(120), default="Tự nhập")
    address: Mapped[str | None] = mapped_column(String(300))
    floor_area_m2: Mapped[float | None] = mapped_column(Float)
    rent_vnd: Mapped[int | None] = mapped_column(Integer)
    room_fee_vnd: Mapped[int] = mapped_column(Integer, default=0)
    person_fee_vnd: Mapped[int] = mapped_column(Integer, default=0)
    property_type: Mapped[str | None] = mapped_column(String(32))
    lead_snapshot: Mapped[dict] = mapped_column(Json, default=dict)
    image_phash: Mapped[str | None] = mapped_column(String(16), index=True, default=None)
    dedup_cluster_id: Mapped[str | None] = mapped_column(String(36), default=None)
    note: Mapped[str] = mapped_column(Text, default="")
    expires_at: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)
    updated_at: Mapped[float] = mapped_column(Float, default=time.time)


class CatalogListing(Base):
    """Deduplicated public rental listings refreshed via SourceRegistry (F05)."""

    __tablename__ = "catalog_listings"
    __table_args__ = (
        Index("ix_catalog_region_expires", "region", "expires_at"),
        Index("ix_catalog_source_observed", "source", "observed_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    unit_fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    source: Mapped[str] = mapped_column(String(120), index=True)
    offer_key: Mapped[str] = mapped_column(String(512))
    title: Mapped[str] = mapped_column(String(240))
    url: Mapped[str] = mapped_column(String(2083))
    address: Mapped[str | None] = mapped_column(String(300))
    region: Mapped[str | None] = mapped_column(String(120), index=True)
    district: Mapped[str | None] = mapped_column(String(120), index=True)
    ward: Mapped[str | None] = mapped_column(String(120))
    ward_2025: Mapped[str | None] = mapped_column(String(120), index=True, default=None)
    property_type: Mapped[str | None] = mapped_column(String(32), index=True)
    rent_vnd: Mapped[int | None] = mapped_column(Integer, index=True)
    room_fee_vnd: Mapped[int] = mapped_column(Integer, default=0)
    person_fee_vnd: Mapped[int] = mapped_column(Integer, default=0)
    floor_area_m2: Mapped[float | None] = mapped_column(Float)
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    availability: Mapped[str] = mapped_column(String(24), default="UNCONFIRMED")
    lead_snapshot: Mapped[dict] = mapped_column(Json, default=dict)
    embedding_json: Mapped[list | None] = mapped_column(Json, default=None)
    image_phash: Mapped[str | None] = mapped_column(String(16), index=True, default=None)
    dedup_cluster_id: Mapped[str | None] = mapped_column(String(36), index=True, default=None)
    observed_at: Mapped[float] = mapped_column(Float, default=time.time, index=True)
    expires_at: Mapped[float] = mapped_column(Float, index=True)
    updated_at: Mapped[float] = mapped_column(Float, default=time.time)


class GeoCache(Base):
    __tablename__ = "geo_cache"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    query_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    normalized_query: Mapped[str] = mapped_column(String(320))
    provider: Mapped[str] = mapped_column(String(32))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    label: Mapped[str] = mapped_column(String(320))
    province_2025: Mapped[str | None] = mapped_column(String(120))
    ward_2025: Mapped[str | None] = mapped_column(String(120))
    raw_payload: Mapped[dict] = mapped_column(Json, default=dict)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)
    expires_at: Mapped[float] = mapped_column(Float, index=True)


class SecurityAuditLog(Base):
    __tablename__ = "security_audit_logs"
    __table_args__ = (Index("ix_security_audit_event_time", "event_type", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    actor_id: Mapped[str | None] = mapped_column(String(64), index=True)
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict] = mapped_column(Json, default=dict)
    created_at: Mapped[float] = mapped_column(Float, default=time.time, index=True)


class A2ATaskEvent(Base):
    __tablename__ = "a2a_task_events"
    __table_args__ = (UniqueConstraint("task_id", "sequence", name="uq_a2a_task_event_seq"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(String(36), index=True)
    owner_id: Mapped[str] = mapped_column(String(36), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict] = mapped_column(Json, default=dict)
    created_at: Mapped[float] = mapped_column(Float, default=time.time, index=True)


class HitlApproval(Base):
    __tablename__ = "hitl_approvals"
    __table_args__ = (
        UniqueConstraint("owner_id", "idempotency_key", name="uq_hitl_owner_idempotency"),
        Index("ix_hitl_status_expires", "status", "expires_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    owner_id: Mapped[str] = mapped_column(String(36), index=True)
    search_id: Mapped[str] = mapped_column(String(36), index=True)
    action_type: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)
    idempotency_key: Mapped[str] = mapped_column(String(64))
    checkpoint_thread_id: Mapped[str] = mapped_column(String(64), unique=True)
    payload: Mapped[dict] = mapped_column(Json, default=dict)
    edited_payload: Mapped[dict | None] = mapped_column(Json, default=None)
    decision_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[float] = mapped_column(Float, default=time.time, index=True)
    decided_at: Mapped[float | None] = mapped_column(Float, default=None)
    expires_at: Mapped[float] = mapped_column(Float, index=True)


def build_engine(url: str):
    engine = create_engine(url, pool_pre_ping=True)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

    return engine


def make_session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)


def lock_account(db, owner_id: str) -> Account | None:
    return db.scalar(select(Account).where(Account.id == owner_id).with_for_update())


def lock_search(db, owner_id: str, search_id: str) -> Search | None:
    return db.scalar(
        select(Search).where(Search.id == search_id, Search.owner_id == owner_id).with_for_update()
    )


def lock_thread(db, owner_id: str, thread_id: str) -> Thread | None:
    return db.scalar(
        select(Thread).where(Thread.id == thread_id, Thread.owner_id == owner_id).with_for_update()
    )


def lock_saved_offer(db, owner_id: str, saved_id: str) -> SavedOffer | None:
    return db.scalar(
        select(SavedOffer)
        .where(SavedOffer.id == saved_id, SavedOffer.owner_id == owner_id)
        .with_for_update()
    )


@contextmanager
def memory_gate(engine, owner_id: str, *, wait: bool = True):
    """Serialize consent changes with provider operations, outside SQL transactions."""
    if engine.dialect.name != "postgresql":
        yield True
        return
    from sqlalchemy import text

    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        argument = {"owner": f"homematch-memory:{owner_id}"}
        if wait:
            connection.execute(
                text("SELECT pg_advisory_lock(hashtextextended(:owner, 0))"), argument
            )
        elif not connection.scalar(
            text("SELECT pg_try_advisory_lock(hashtextextended(:owner, 0))"), argument
        ):
            yield False
            return
        try:
            yield True
        finally:
            connection.execute(
                text("SELECT pg_advisory_unlock(hashtextextended(:owner, 0))"), argument
            )
