"""Tests for configurable auth rate limiting and expired guest/session cleanup."""

import os
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.auth import hash_password
from app.db import (
    Account,
    Base,
    LoginSession,
    PersonalAccess,
    Privacy,
    SavedOffer,
    Search,
    Thread,
    build_engine,
    make_session_factory,
)
from app.main import create_app
from app.personal_access import cleanup_expired_guests_and_sessions
from app.rate_limit import SlidingWindowRateLimiter
from app.settings import Settings


def test_sliding_window_rate_limiter_enforces_window_and_recovers():
    now = [1000.0]
    limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=60, clock=lambda: now[0])

    for _ in range(3):
        allowed, retry_after = limiter.check("login", "10.0.0.1")
        assert allowed is True
        assert retry_after == 0

    # 4th attempt inside window is blocked with positive Retry-After.
    allowed, retry_after = limiter.check("login", "10.0.0.1")
    assert allowed is False
    assert 1 <= retry_after <= 60

    # Independent bucket and independent IP remain unaffected.
    assert limiter.check("guest", "10.0.0.1")[0] is True
    assert limiter.check("login", "10.0.0.2")[0] is True

    # Advancing clock past window recovers cleanly.
    now[0] += 61.0
    assert limiter.check("login", "10.0.0.1")[0] is True


def test_auth_endpoints_return_429_when_rate_limit_exceeded(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'rate.sqlite'}"
    engine = build_engine(db_url)
    Base.metadata.create_all(engine)
    engine.dispose()

    settings = Settings(
        database_url=db_url,
        model_mode="fixture",
        auth_rate_limit_max=2,
        auth_rate_limit_window_seconds=60,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        r1 = client.post("/v1/auth/login", json={"account": "unknown", "password": "wrong"})
        r2 = client.post("/v1/auth/login", json={"account": "unknown", "password": "wrong"})
        r3 = client.post("/v1/auth/login", json={"account": "unknown", "password": "wrong"})
        assert r1.status_code == 401
        assert r2.status_code == 401
        assert r3.status_code == 429
        assert int(r3.headers["Retry-After"]) >= 1

        # Guest bucket has its own counter of 2.
        g1 = client.post("/v1/auth/guest")
        assert g1.status_code == 200
        client.post("/v1/auth/logout")
        g2 = client.post("/v1/auth/guest")
        assert g2.status_code == 200
        client.post("/v1/auth/logout")
        g3 = client.post("/v1/auth/guest")
        assert g3.status_code == 429


def _seed_cleanup_scenario(sessions, now: float):
    expired_guest = str(uuid4())
    active_guest = str(uuid4())
    registered_user = str(uuid4())
    demo_user = f"demo-{uuid4().hex[:8]}"

    with sessions.begin() as db:
        # 1. Expired guest with expired session, old search, thread, and saved offer -> MUST be deleted.
        db.add(Account(id=expired_guest, password_hash=hash_password("pw1")))
        db.flush()
        db.add(Privacy(owner_id=expired_guest))
        db.add(PersonalAccess(owner_id=expired_guest, username=None))
        db.add(
            LoginSession(token_hash=uuid4().hex, owner_id=expired_guest, expires_at=now - 10_000)
        )
        old_search = Search(id=str(uuid4()), owner_id=expired_guest, created_at=now - 10_000)
        db.add(old_search)
        db.flush()
        db.add(Thread(id=str(uuid4()), owner_id=expired_guest, search_id=old_search.id))
        db.add(
            SavedOffer(
                id=str(uuid4()),
                owner_id=expired_guest,
                search_id=old_search.id,
                origin="MANUAL",
                status="SAVED",
                offer_key="old-guest-room",
                fingerprint="fp-old",
                title="Phòng khách cũ",
            )
        )

        # 2. Active guest with unexpired session -> MUST be preserved.
        db.add(Account(id=active_guest, password_hash=hash_password("pw2")))
        db.flush()
        db.add(Privacy(owner_id=active_guest))
        db.add(PersonalAccess(owner_id=active_guest, username=None))
        db.add(LoginSession(token_hash=uuid4().hex, owner_id=active_guest, expires_at=now + 3600))

        # 3. Registered personal account with ONLY expired session -> session deleted, account PRESERVED!
        db.add(Account(id=registered_user, password_hash=hash_password("pw3")))
        db.flush()
        db.add(Privacy(owner_id=registered_user))
        db.add(PersonalAccess(owner_id=registered_user, username=f"reg_{uuid4().hex[:8]}"))
        db.add(
            LoginSession(token_hash=uuid4().hex, owner_id=registered_user, expires_at=now - 10_000)
        )

        # 4. Demo account (no PersonalAccess row) with expired session -> session deleted, account PRESERVED!
        db.add(Account(id=demo_user, password_hash=hash_password("pw4")))
        db.flush()
        db.add(Privacy(owner_id=demo_user))
        db.add(LoginSession(token_hash=uuid4().hex, owner_id=demo_user, expires_at=now - 10_000))

    return expired_guest, active_guest, registered_user, demo_user


def test_guest_cleanup_sqlite_deletes_abandoned_guests_and_preserves_registered(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path / 'cleanup.sqlite'}")
    Base.metadata.create_all(engine)
    sessions = make_session_factory(engine)
    now = time.time()

    try:
        expired_guest, active_guest, registered_user, demo_user = _seed_cleanup_scenario(
            sessions, now
        )
        result = cleanup_expired_guests_and_sessions(sessions, now=now, retention_seconds=3600)
        assert result["expired_guests_removed"] == 1
        assert result["expired_sessions_removed"] >= 2

        with sessions() as db:
            assert db.get(Account, expired_guest) is None
            assert db.get(Account, active_guest) is not None
            assert db.get(Account, registered_user) is not None
            assert db.get(Account, demo_user) is not None
    finally:
        engine.dispose()


@pytest.mark.postgres
def test_guest_cleanup_postgresql_preserves_registered_accounts():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL cleanup test")

    engine = build_engine(url)
    Base.metadata.create_all(engine)
    sessions = make_session_factory(engine)
    now = time.time()

    try:
        expired_guest, active_guest, registered_user, demo_user = _seed_cleanup_scenario(
            sessions, now
        )
        result = cleanup_expired_guests_and_sessions(sessions, now=now, retention_seconds=3600)
        assert result["expired_guests_removed"] >= 1

        with sessions() as db:
            assert db.get(Account, expired_guest) is None
            assert db.get(Account, active_guest) is not None
            assert db.get(Account, registered_user) is not None
            assert db.get(Account, demo_user) is not None
    finally:
        engine.dispose()
