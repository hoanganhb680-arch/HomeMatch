"""Adversarial tests for Auth, Recovery, Privacy, Chat, Preferences, A2A, MCP, Assessment, Geo, and NUL bytes."""

import os
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from test_api import create_conversation

from app.db import Base, Privacy, ResearchJob, Snapshot, build_engine, make_session_factory
from app.main import create_app
from app.settings import Settings

pytest_plugins = ["test_api"]


def _anon_app(tmp_path):
    url = f"sqlite+pysqlite:///{tmp_path / 'platform.sqlite'}"
    engine = build_engine(url)
    Base.metadata.create_all(engine)
    engine.dispose()
    return create_app(
        Settings(
            database_url=url,
            demo_username=None,
            model_mode="fixture",
            auth_origin="http://testserver",
        )
    )


def test_nul_bytes_rejected_cleanly_across_endpoints(clients):
    """NUL bytes (0x00) must be rejected with 422 before hitting PostgreSQL VARCHAR/TEXT/JSONB."""
    alice, _, _ = clients
    conv = create_conversation(alice, "NUL test")
    search_id, thread_id = conv["search_id"], conv["id"]

    # Query param NUL byte
    assert alice.get("/v1/conversations", params={"q": "abc\x00def"}).status_code == 422

    # Body NUL bytes across conversations, chat, preferences, saved offers, manual assessment, auth
    assert alice.post("/v1/conversations", json={"title": "Hội thoại\x00xấu"}).status_code == 422
    assert (
        alice.post(
            f"/v1/conversations/{thread_id}/messages:stream",
            json={"request_id": str(uuid4()), "content": "Tìm phòng\x00Tây Hồ"},
        ).status_code
        == 422
    )
    assert (
        alice.patch(
            f"/v1/preferences?search_id={search_id}",
            json={
                "operation_id": str(uuid4()),
                "scope": "CURRENT_SEARCH",
                "expected_versions": {"current_search": 0, "persistent": 0},
                "operations": [
                    {
                        "op": "SET",
                        "field": "location.area",
                        "value": "Tây Hồ\x00",
                        "strength": "HARD",
                    }
                ],
            },
        ).status_code
        == 422
    )
    assert (
        alice.post(
            f"/v1/saved-offers?search_id={search_id}",
            json={"origin": "MANUAL", "title": "Phòng\x00lỗi"},
        ).status_code
        == 422
    )
    assert (
        alice.post(
            f"/v1/research/assessments:preview?search_id={search_id}",
            json={
                "expected_versions": {"current_search": 0, "persistent": 0},
                "listing": {"source_text": "Cho thuê\x00phòng 3tr"},
            },
        ).status_code
        == 422
    )
    assert (
        alice.post("/v1/auth/login", json={"account": "an\x00", "password": "wrong"}).status_code
        == 422
    )


def test_guest_registration_recovery_session_revocation_and_privacy_abuse(tmp_path):
    """Auth lifecycle abuse: weak/blank passwords, reserved names, one-use recovery, revoke others, guest privacy."""
    app = _anon_app(tmp_path)
    with TestClient(app) as c1:
        c2 = TestClient(app)
        # Guest start
        g = c1.post("/v1/auth/guest")
        assert g.status_code == 200
        assert g.json()["guest"] is True

        # Already authenticated cannot call /auth/guest again
        assert c1.post("/v1/auth/guest").status_code == 409

        # Guest cannot enable long-term memory
        assert c1.patch("/v1/privacy", json={"memory_enabled": True}).status_code == 403

        # Weak / whitespace-only / reserved demo usernames rejected
        assert (
            c1.post(
                "/v1/auth/register",
                json={"account": "validuser1", "password": "               "},
            ).status_code
            == 422
        )
        assert (
            c1.post(
                "/v1/auth/register",
                json={"account": "validuser1", "password": "short123"},
            ).status_code
            == 422
        )
        assert (
            c1.post(
                "/v1/auth/register",
                json={"account": "an", "password": "a-very-strong-password-12345"},
            ).status_code
            == 422
        )
        assert (
            c1.post(
                "/v1/auth/register",
                json={"account": "binh", "password": "a-very-strong-password-12345"},
            ).status_code
            == 409
        )

        # Valid registration produces one-use recovery code
        reg = c1.post(
            "/v1/auth/register",
            json={"account": "ChaosUser.1", "password": "initial-strong-password-999"},
        )
        assert reg.status_code == 200
        code = reg.json()["recovery_code"]
        assert reg.json()["session"]["guest"] is False

        # Re-registering already registered account -> 403
        assert (
            c1.post(
                "/v1/auth/register",
                json={"account": "othername", "password": "another-strong-password-999"},
            ).status_code
            == 403
        )

        # Logged-in user cannot call /auth/recover -> 409
        assert (
            c1.post(
                "/v1/auth/recover",
                json={
                    "account": "chaosuser.1",
                    "code": code,
                    "password": "recovered-strong-password-123",
                },
            ).status_code
            == 409
        )

        # Wrong password for regenerating recovery code -> 403
        assert c1.post("/v1/auth/recovery-code", json={"password": "wrong"}).status_code == 403

        # Second device logs in -> revoking "others" kills c2 immediately while c1 stays valid
        assert (
            c2.post(
                "/v1/auth/login",
                json={"account": "chaosuser.1", "password": "initial-strong-password-999"},
            ).status_code
            == 200
        )
        assert c2.get("/v1/auth/session").status_code == 200
        assert c1.delete("/v1/auth/sessions/others").status_code == 200
        assert c1.get("/v1/auth/session").status_code == 200
        assert c2.get("/v1/auth/session").status_code == 401

        # One-use recovery invalidates c1 session and cannot be replayed
        rec = c2.post(
            "/v1/auth/recover",
            json={
                "account": "CHAOSUSER.1",
                "code": code,
                "password": "recovered-strong-password-123",
            },
        )
        assert rec.status_code == 200
        assert c1.get("/v1/auth/session").status_code == 401
        replay = c2.post(
            "/v1/auth/recover",
            json={
                "account": "chaosuser.1",
                "code": code,
                "password": "replay-strong-password-12345",
            },
        )
        assert replay.status_code == 400

        # Login with new password + verify memory deletion conflict blocks re-enable
        assert (
            c2.post(
                "/v1/auth/login",
                json={"account": "chaosuser.1", "password": "recovered-strong-password-123"},
            ).status_code
            == 200
        )
        owner = c2.get("/v1/auth/session").json()["account"]
        with app.state.sessions.begin() as db:
            priv = db.get(Privacy, owner)
            priv.deletion = {"id": str(uuid4()), "status": "WAITING", "requested_at": time.time()}
        assert c2.patch("/v1/privacy", json={"memory_enabled": True}).status_code == 409
        # Double delete while WAITING is idempotent (returns same WAITING status, no 500)
        d = c2.delete("/v1/memory/long-term")
        assert d.status_code == 202
        assert d.json()["status"] == "WAITING"


def test_chat_preferences_restore_a2a_assessment_and_geo_abuse(clients):
    """Cross-domain adversarial checks: chat mismatch, pref conflicts, A2A errors, assessment spoofing, geo bounds."""
    alice, bob, engine = clients
    sessions = make_session_factory(engine)
    owner = alice.get("/v1/auth/session").json()["account"]
    conv = create_conversation(alice, "Adversarial F01/F02/A2A/Geo")
    search_id, thread_id = conv["search_id"], conv["id"]

    # 1. Chat: oversized message (>4000), request_id mismatch, cross-account thread IDOR
    assert (
        alice.post(
            f"/v1/conversations/{thread_id}/messages:stream",
            json={"request_id": str(uuid4()), "content": "x" * 4001},
        ).status_code
        == 422
    )
    req_id = str(uuid4())
    r1 = alice.post(
        f"/v1/conversations/{thread_id}/messages:stream",
        json={"request_id": req_id, "content": "Tìm phòng ở Cầu Giấy giá dưới 4 triệu"},
    )
    assert r1.status_code == 200
    r_mismatch = alice.post(
        f"/v1/conversations/{thread_id}/messages:stream",
        json={"request_id": req_id, "content": "Nội dung khác hẳn"},
    )
    assert r_mismatch.status_code == 409
    assert r_mismatch.json()["status"] == "REQUEST_MISMATCH"
    assert (
        bob.post(
            f"/v1/conversations/{thread_id}/messages:stream",
            json={"request_id": str(uuid4()), "content": "Hijack"},
        ).status_code
        == 403
    )

    # 2. Preferences: stale versions (409), contradictory budget min>max (422), NO_CHANGE keeps version, restore IDOR (403)
    prof = alice.get(f"/v1/preferences?search_id={search_id}").json()
    v = prof["versions"]
    bad_range = alice.patch(
        f"/v1/preferences?search_id={search_id}",
        json={
            "operation_id": str(uuid4()),
            "scope": "CURRENT_SEARCH",
            "expected_versions": v,
            "operations": [
                {"op": "SET", "field": "budget.min", "value": 6_000_000, "strength": "HARD"},
                {"op": "SET", "field": "budget.max", "value": 4_000_000, "strength": "HARD"},
            ],
        },
    )
    assert bad_range.status_code == 422

    # Valid edit bumps version; repeating identical value returns NO_CHANGE without version bump
    ok_op = str(uuid4())
    ok = alice.patch(
        f"/v1/preferences?search_id={search_id}",
        json={
            "operation_id": ok_op,
            "scope": "CURRENT_SEARCH",
            "expected_versions": v,
            "operations": [
                {"op": "SET", "field": "budget.max", "value": 4_200_000, "strength": "HARD"}
            ],
        },
    )
    assert ok.status_code == 200
    v2 = ok.json()["versions"]
    assert v2["current_search"] == v["current_search"] + 1

    # Reusing same operation_id with different payload -> 422
    reuse_diff = alice.patch(
        f"/v1/preferences?search_id={search_id}",
        json={
            "operation_id": ok_op,
            "scope": "CURRENT_SEARCH",
            "expected_versions": v,
            "operations": [
                {"op": "SET", "field": "budget.max", "value": 5_000_000, "strength": "HARD"}
            ],
        },
    )
    assert reuse_diff.status_code == 422

    # Stale version -> 409
    stale = alice.patch(
        f"/v1/preferences?search_id={search_id}",
        json={
            "operation_id": str(uuid4()),
            "scope": "CURRENT_SEARCH",
            "expected_versions": v,
            "operations": [
                {"op": "SET", "field": "budget.max", "value": 4_300_000, "strength": "HARD"}
            ],
        },
    )
    assert stale.status_code == 409

    # NO_CHANGE does not bump version
    noop = alice.patch(
        f"/v1/preferences?search_id={search_id}",
        json={
            "operation_id": str(uuid4()),
            "scope": "CURRENT_SEARCH",
            "expected_versions": v2,
            "operations": [
                {"op": "SET", "field": "budget.max", "value": 4_200_000, "strength": "HARD"}
            ],
        },
    )
    assert noop.status_code == 200
    assert noop.json()["status"] == "NO_CHANGE"
    assert noop.json()["versions"] == v2

    # Bob cannot preview or restore Alice's revision
    revs = alice.get(f"/v1/preferences/revisions?search_id={search_id}").json()["revisions"]
    rev_id = revs[0]["id"]
    assert (
        bob.get(
            f"/v1/preferences/revisions/{rev_id}/restore-preview?search_id={search_id}"
        ).status_code
        == 403
    )
    assert (
        bob.post(
            f"/v1/preferences:restore?search_id={search_id}",
            json={"revision_id": rev_id, "operation_id": str(uuid4()), "expected_versions": v2},
        ).status_code
        == 403
    )

    # 3. A2A JSON-RPC protocol abuse + cross-account GetTask/CancelTask IDOR
    bad_json = alice.post(
        "/v1/a2a/research",
        content=b"{broken",
        headers={"Content-Type": "application/json", "A2A-Version": "1.0"},
    )
    assert bad_json.status_code == 200
    assert bad_json.json()["error"]["code"] == -32700

    bad_rpc = alice.post("/v1/a2a/research", json=[1, 2, 3], headers={"A2A-Version": "1.0"})
    assert bad_rpc.json()["error"]["code"] == -32600

    wrong_ver = alice.post(
        "/v1/a2a/research",
        json={"jsonrpc": "2.0", "id": "1", "method": "GetTask", "params": {"id": str(uuid4())}},
        headers={"A2A-Version": "0.1"},
    )
    assert wrong_ver.json()["error"]["code"] == -32009

    unknown_method = alice.post(
        "/v1/a2a/research",
        json={"jsonrpc": "2.0", "id": 2, "method": "DeleteEverything", "params": {}},
        headers={"A2A-Version": "1.0"},
    )
    assert unknown_method.json()["error"]["code"] == -32601

    # Seed a completed research job for Alice; Bob querying via A2A GetTask / CancelTask gets -32001
    snap_id, job_id, now = str(uuid4()), str(uuid4()), time.time()
    with sessions.begin() as db:
        db.add(
            Snapshot(
                id=snap_id,
                owner_id=owner,
                search_id=search_id,
                document={"items": {}, "unresolved_notes": []},
            )
        )
        db.flush()
        db.add(
            ResearchJob(
                id=job_id,
                owner_id=owner,
                search_id=search_id,
                snapshot_id=snap_id,
                request_id=str(uuid4()),
                fingerprint=str(uuid4()),
                origin="CHAT",
                status="COMPLETED",
                inputs={},
                versions=v2,
                report={"leads": [], "uncertain": [], "sources": []},
                deadline=now + 3600,
                expires_at=now + 3600,
                created_at=now,
            )
        )
    bob_a2a = bob.post(
        "/v1/a2a/research",
        json={"jsonrpc": "2.0", "id": "bob-1", "method": "GetTask", "params": {"id": job_id}},
        headers={"A2A-Version": "1.0"},
    )
    assert bob_a2a.json()["error"]["code"] == -32001

    # Negative & out-of-bounds trial index -> 409 INVALID_TRIAL (never 500)
    for bad_idx in (-1, 9999):
        tr = alice.post(
            f"/v1/research/jobs/{job_id}/alternatives/{bad_idx}/try",
            json={"request_id": str(uuid4()), "expected_versions": v2},
        )
        assert tr.status_code == 409

    # 4. Manual listing assessment: spoofed quote, credential URL, inverted bounds, huge int (no 500!)
    for bad_listing in (
        {
            "source_text": "Phòng 3.5 triệu ở Cầu Giấy",
            "price": {
                "lower_vnd": 3_500_000,
                "upper_vnd": 3_500_000,
                "period": "MONTH",
                "basis": "WHOLE_UNIT",
                "cost_scope": "RENT_ONLY",
                "quote": "đoạn trích bịa đặt không có trong tin",
            },
        },
        {
            "source_text": "Phòng 3.5 triệu",
            "reference_url": "https://user:pass@example.com/ad",
        },
        {
            "source_text": "Phòng 3.5 - 4 triệu",
            "price": {
                "lower_vnd": 4_000_000,
                "upper_vnd": 3_500_000,
                "period": "MONTH",
                "basis": "WHOLE_UNIT",
                "cost_scope": "RENT_ONLY",
                "quote": "3.5 - 4 triệu",
            },
        },
    ):
        resp = alice.post(
            f"/v1/research/assessments:preview?search_id={search_id}",
            json={"expected_versions": v2, "listing": bad_listing},
        )
        assert resp.status_code == 422

    # Extreme integer price (10**50) must never crash with OverflowError/500
    huge_price = alice.post(
        f"/v1/research/assessments:preview?search_id={search_id}",
        json={
            "expected_versions": v2,
            "listing": {
                "source_text": "Phòng 3.5 triệu/tháng",
                "price": {
                    "lower_vnd": 10**50,
                    "upper_vnd": None,
                    "period": "MONTH",
                    "basis": "WHOLE_UNIT",
                    "cost_scope": "RENT_ONLY",
                    "quote": "3.5 triệu/tháng",
                },
            },
        },
    )
    assert huge_price.status_code in (200, 422)

    # 5. Geo & Matrix invalid coordinates / bounds / mode -> 422 (never 500)
    assert alice.post("/v1/research/map/places", json={"query": "a"}).status_code == 422
    assert (
        alice.post(
            "/v1/research/map/route",
            json={
                "origin": {"lat": 91.0, "lon": 105.8},
                "destination": {"lat": 21.0, "lon": 105.8},
                "mode": "MOTORBIKE",
            },
        ).status_code
        == 422
    )
    assert (
        alice.post(
            "/v1/research/map/route",
            json={
                "origin": {"lat": 21.0, "lon": 105.8},
                "destination": {"lat": 21.0, "lon": 105.8},
                "mode": "TELEPORT",
            },
        ).status_code
        == 422
    )
    assert (
        alice.post(
            "/v1/research/map/matrix",
            json={
                "origins": [{"lat": 21.0, "lon": 105.8}] * 21,
                "destination": {"lat": 21.0, "lon": 105.8},
                "mode": "WALK",
            },
        ).status_code
        == 422
    )
    assert (
        alice.post(
            "/v1/research/map/matrix",
            json={
                "origins": [],
                "destination": {"lat": 21.0, "lon": 105.8},
                "mode": "WALK",
            },
        ).status_code
        == 422
    )


@pytest.mark.postgres
def test_postgres_nul_byte_and_auth_registration_recovery_races():
    """Real PostgreSQL 17: NUL bytes return 422 (never 503), concurrent register & recovery code races stay atomic."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a dedicated PostgreSQL test database")
    if not url.split("?")[0].endswith("/homematch_test"):
        pytest.fail("TEST_DATABASE_URL must name the dedicated homematch_test database")

    app = create_app(
        Settings(
            database_url=url,
            demo_username=None,
            model_mode="fixture",
            auth_origin="http://testserver",
        )
    )
    engine = build_engine(url)
    Base.metadata.create_all(engine)
    engine.dispose()

    with TestClient(app) as client:
        assert client.post("/v1/auth/guest").status_code == 200
        # Real PostgreSQL 17: NUL bytes in query/body must NEVER trigger psycopg DataError 503!
        assert client.get("/v1/conversations", params={"q": "abc\x00def"}).status_code == 422
        assert client.post("/v1/conversations", json={"title": "PG\x00NUL"}).status_code == 422

        # 1. 4 guests concurrently racing to register the SAME username -> exactly 1 succeeds (200), 3 get 409!
        contested = f"race_{uuid4().hex[:10]}"
        barrier = Barrier(4)

        def race_register(_):
            guest_client = TestClient(app)
            assert guest_client.post("/v1/auth/guest").status_code == 200
            barrier.wait()
            resp = guest_client.post(
                "/v1/auth/register",
                json={"account": contested, "password": "strong-race-password-12345"},
            )
            return resp.status_code, (
                resp.json().get("recovery_code") if resp.status_code == 200 else None
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            reg_results = list(pool.map(race_register, range(4)))
        statuses = [s for s, _ in reg_results]
        assert statuses.count(200) == 1
        assert statuses.count(409) == 3
        code = next(c for s, c in reg_results if s == 200)

        # 2. 4 anonymous clients concurrently racing to consume the SAME one-use recovery code -> 1 gets 200, 3 get 400!
        barrier2 = Barrier(4)

        def race_recover(i):
            anon_client = TestClient(app)
            barrier2.wait()
            return anon_client.post(
                "/v1/auth/recover",
                json={
                    "account": contested,
                    "code": code,
                    "password": f"new-recovered-password-{i:02d}-9999",
                },
            ).status_code

        with ThreadPoolExecutor(max_workers=4) as pool:
            rec_statuses = list(pool.map(race_recover, range(4)))
        assert rec_statuses.count(200) == 1
        assert rec_statuses.count(400) == 3
