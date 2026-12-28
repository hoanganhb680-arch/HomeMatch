"""Adversarial, boundary, fault-injection, security, and concurrency tests for F03/F04."""

import os
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_api import create_conversation

from app.db import (
    Account,
    Base,
    ResearchJob,
    SavedOffer,
    Search,
    Snapshot,
    build_engine,
    make_session_factory,
)
from app.decision_support import DecisionScenario, OfferFacts, analyze_decision
from app.preferences import PreferenceService
from app.saved_offers import (
    MAX_SAVED_PER_SEARCH,
    RecordAnswerInput,
    SavedOfferService,
    SaveManualOfferInput,
    SaveResearchOfferInput,
)

pytest_plugins = ["test_api"]


def _seed_research_job(
    sessions,
    *,
    owner: str,
    search_id: str,
    status: str = "COMPLETED",
    expires_at: float | None = None,
    leads: list[dict] | None = None,
) -> str:
    job_id = str(uuid4())
    snap_id = str(uuid4())
    now = time.time()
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
                status=status,
                inputs={},
                versions={"current_search": 0, "persistent": 0},
                report={"leads": leads or [], "uncertain": [], "sources": []},
                deadline=now + 3600,
                expires_at=expires_at if expires_at is not None else now + 3600,
                created_at=now,
            )
        )
    return job_id


def test_patch_null_on_required_columns_returns_422_not_503(clients):
    """Explicit JSON null on NOT NULL columns must fail validation (422), never crash DB (503)."""
    alice, _, _ = clients
    search_id = create_conversation(alice, "Adversarial PATCH null")["search_id"]
    created = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={"origin": "MANUAL", "title": "Phòng hợp lệ", "rent_vnd": 3_500_000},
    )
    assert created.status_code == 201
    saved_id = created.json()["id"]

    for bad_body in (
        {"title": None},
        {"room_fee_vnd": None},
        {"person_fee_vnd": None},
        {"note": None},
        {"status": None},
        {"source_text": None},
        {"title": "   "},
        {},
    ):
        resp = alice.patch(f"/v1/saved-offers/{saved_id}", json=bad_body)
        assert resp.status_code == 422, (
            f"Expected 422 for {bad_body}, got {resp.status_code}: {resp.text}"
        )

    # Nullable optional fields on MANUAL offers CAN be explicitly cleared with null.
    cleared = alice.patch(
        f"/v1/saved-offers/{saved_id}",
        json={"address": None, "url": None, "rent_vnd": None, "floor_area_m2": None},
    )
    assert cleared.status_code == 200
    body = cleared.json()
    assert body["address"] is None
    assert body["url"] is None
    assert body["rent_vnd"] is None
    assert body["floor_area_m2"] is None


def test_record_and_undo_answer_rejected_on_dismissed_or_expired_offers(clients):
    """Dismissed or expired offers must not accept F04 answers or return rank '#None'."""
    alice, _, engine = clients
    sessions = make_session_factory(engine)
    owner = alice.get("/v1/auth/session").json()["account"]
    search_id = create_conversation(alice, "Adversarial dismissed & expired")["search_id"]

    # 1. Dismissed manual offer.
    created = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={"origin": "MANUAL", "title": "Phòng bị loại tạm", "rent_vnd": 3_500_000},
    ).json()
    saved_id = created["id"]
    assert (
        alice.post(
            f"/v1/saved-offers/{saved_id}/answers",
            json={"field": "utilities_vnd", "value": 250_000, "source": "LANDLORD_REPLY"},
        ).status_code
        == 200
    )
    assert (
        alice.patch(f"/v1/saved-offers/{saved_id}", json={"status": "DISMISSED"}).status_code == 200
    )

    dismissed_ans = alice.post(
        f"/v1/saved-offers/{saved_id}/answers",
        json={"field": "parking_fee_vnd", "value": 100_000, "source": "LANDLORD_REPLY"},
    )
    assert dismissed_ans.status_code == 409
    assert dismissed_ans.json()["status"] == "OFFER_DISMISSED"

    dismissed_undo = alice.post(f"/v1/saved-offers/{saved_id}/answers:undo")
    assert dismissed_undo.status_code == 409
    assert dismissed_undo.json()["status"] == "OFFER_DISMISSED"

    # 2. Expired research offer.
    now = time.time()
    job_id = _seed_research_job(
        sessions,
        owner=owner,
        search_id=search_id,
        expires_at=now + 3600,
        leads=[
            {
                "offer_id": "offer-exp-1",
                "url": "https://example.com/room-exp",
                "title": "Phòng sắp hết TTL",
                "source": "TestSource",
                "price_quote": "3.8 triệu/tháng",
                "rent_vnd": 3_800_000,
                "evidence": "MONTHLY_MENTION",
            }
        ],
    )
    saved_res = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={"origin": "RESEARCH", "job_id": job_id, "offer_key": "offer-exp-1"},
    )
    assert saved_res.status_code == 201
    exp_id = saved_res.json()["id"]
    with sessions.begin() as db:
        row = db.get(SavedOffer, exp_id)
        row.expires_at = now - 10

    exp_ans = alice.post(
        f"/v1/saved-offers/{exp_id}/answers",
        json={"field": "utilities_vnd", "value": 200_000, "source": "LANDLORD_REPLY"},
    )
    assert exp_ans.status_code == 410
    assert exp_ans.json()["status"] == "REPORT_EXPIRED"

    exp_undo = alice.post(f"/v1/saved-offers/{exp_id}/answers:undo")
    assert exp_undo.status_code == 410
    assert exp_undo.json()["status"] == "REPORT_EXPIRED"


def test_type_confusion_injection_and_malformed_requests(clients):
    """Type confusion, URL credentials/schemes, malformed JSON, bad Origin, and oversized dicts fail safely."""
    alice, bob, _ = clients
    search_id = create_conversation(alice, "Adversarial validation & security")["search_id"]
    room = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={"origin": "MANUAL", "title": "Phòng kiểm thử biên", "rent_vnd": 3_800_000},
    ).json()
    saved_id = room["id"]

    # Strict type confusion on RecordAnswerInput (no bool->int, no str->int, no float->int, no int->bool).
    for bad_answer in (
        {"field": "utilities_vnd", "value": True, "source": "LANDLORD_REPLY"},
        {"field": "utilities_vnd", "value": False, "source": "LANDLORD_REPLY"},
        {"field": "utilities_vnd", "value": "300000", "source": "LANDLORD_REPLY"},
        {"field": "utilities_vnd", "value": 300000.9, "source": "LANDLORD_REPLY"},
        {"field": "utilities_vnd", "value": -1, "source": "LANDLORD_REPLY"},
        {"field": "utilities_vnd", "value": 1_000_000_001, "source": "LANDLORD_REPLY"},
        {"field": "amenities.air_conditioning", "value": 1, "source": "LANDLORD_REPLY"},
        {"field": "amenities.air_conditioning", "value": "true", "source": "LANDLORD_REPLY"},
        {"field": "nonexistent.field", "value": 100, "source": "LANDLORD_REPLY"},
        {"field": "utilities_vnd", "value": 100, "source": "FAKE_SOURCE"},
        {"field": "utilities_vnd", "value": 100, "extra": "forbidden"},
    ):
        resp = alice.post(f"/v1/saved-offers/{saved_id}/answers", json=bad_answer)
        assert resp.status_code == 422, (
            f"Expected 422 for {bad_answer}, got {resp.status_code}: {resp.text}"
        )

    # Dangerous URL schemes & credentials.
    for bad_url in (
        "javascript:alert(1)",
        "ftp://example.com/room",
        "https://user:secret@example.com/room",
        "data:text/html,<script>alert(1)</script>",
    ):
        resp = alice.post(
            f"/v1/saved-offers?search_id={search_id}",
            json={"origin": "MANUAL", "title": "URL xấu", "url": bad_url},
        )
        assert resp.status_code == 422, (
            f"Bad URL {bad_url} should be rejected, got {resp.status_code}"
        )

    # Unbounded simulated_fees dictionary (> 50 entries) rejected with 422.
    huge_fees = {f"id-{i}": {"utilities_vnd": 100_000} for i in range(60)}
    resp_huge = alice.post(
        f"/v1/saved-offers/decision?search_id={search_id}",
        json={"simulated_fees": huge_fees},
    )
    assert resp_huge.status_code == 422

    # Malformed JSON & invalid UUIDs never cause 500.
    raw_bad = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        content=b"{not valid json",
        headers={"Content-Type": "application/json"},
    )
    assert raw_bad.status_code == 422
    assert alice.get("/v1/saved-offers?search_id=not-a-uuid").status_code == 422
    assert alice.delete("/v1/saved-offers/not-a-uuid").status_code == 422
    assert alice.delete(f"/v1/saved-offers/{uuid4()}").status_code == 404

    # Forged Origin CSRF check + X-HomeMatch-Account mismatch check.
    csrf = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={"origin": "MANUAL", "title": "CSRF test"},
        headers={"Origin": "https://evil.example"},
    )
    assert csrf.status_code == 403
    acct_mismatch = alice.get(
        f"/v1/saved-offers?search_id={search_id}",
        headers={"X-HomeMatch-Account": "bob"},
    )
    assert acct_mismatch.status_code == 409

    # Cross-account IDOR across all F03/F04 endpoints.
    assert bob.get(f"/v1/saved-offers?search_id={search_id}").status_code == 403
    assert (
        bob.post(
            f"/v1/saved-offers?search_id={search_id}",
            json={"origin": "MANUAL", "title": "Steal"},
        ).status_code
        == 403
    )
    assert bob.patch(f"/v1/saved-offers/{saved_id}", json={"note": "hacked"}).status_code == 404
    assert bob.delete(f"/v1/saved-offers/{saved_id}").status_code == 404
    assert bob.post(f"/v1/saved-offers/{saved_id}/answers:undo").status_code == 404


def test_corrupted_snapshot_history_cap_capacity_limit_and_rent_only_scope(clients):
    """Corrupt DB snapshots, 25-step undo cap, 100-room limit, and RENT_ONLY scope behave safely."""
    alice, _, engine = clients
    sessions = make_session_factory(engine)
    owner = alice.get("/v1/auth/session").json()["account"]
    search_id = create_conversation(alice, "Adversarial corruption & limits")["search_id"]

    # Set profile to RENT_ONLY 4.0M.
    assert (
        alice.patch(
            f"/v1/preferences?search_id={search_id}",
            json={
                "operation_id": str(uuid4()),
                "scope": "CURRENT_SEARCH",
                "expected_versions": {"current_search": 0, "persistent": 0},
                "operations": [
                    {"op": "SET", "field": "budget.max", "value": 4_000_000, "strength": "HARD"},
                    {
                        "op": "SET",
                        "field": "budget.cost_scope",
                        "value": "RENT_ONLY",
                        "strength": "HARD",
                    },
                ],
            },
        ).status_code
        == 200
    )

    room = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={"origin": "MANUAL", "title": "Phòng riêng tiền thuê", "rent_vnd": 3_700_000},
    ).json()
    saved_id = room["id"]

    # Under RENT_ONLY, a room with known rent <= cap must NOT be forced to NEEDS_VERIFICATION
    # solely because utilities/parking are missing.
    rent_only = alice.post(
        f"/v1/saved-offers/decision?search_id={search_id}",
        json={"cost_scope": "RENT_ONLY"},
    ).json()
    entry = rent_only["ranked_offers"][0]
    assert entry["effective_group"] == "MATCHES_LISTING"
    assert rent_only["questions"] == []

    # 25 consecutive answers exceed _MAX_ANSWER_HISTORY=20 -> 20 undos succeed, 21st gives 409.
    for idx in range(25):
        r = alice.post(
            f"/v1/saved-offers/{saved_id}/answers",
            json={
                "field": "utilities_vnd",
                "value": 100_000 + idx * 1000,
                "source": "USER_CHECKED",
            },
        )
        assert r.status_code == 200
    for _ in range(20):
        assert alice.post(f"/v1/saved-offers/{saved_id}/answers:undo").status_code == 200
    assert alice.post(f"/v1/saved-offers/{saved_id}/answers:undo").status_code == 409

    # Corrupt lead_snapshot in DB on a RESEARCH offer must not cause 500 on list or decision.
    bad_job_id = _seed_research_job(
        sessions,
        owner=owner,
        search_id=search_id,
        leads=[
            {
                "offer_id": "corrupt-1",
                "url": "https://example.com/corrupt",
                "title": "Phòng snapshot hỏng",
                "source": "TestSource",
                "price_quote": "3.5 triệu",
                "rent_vnd": 3_500_000,
                "evidence": "MONTHLY_MENTION",
            }
        ],
    )
    saved_corrupt = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={"origin": "RESEARCH", "job_id": bad_job_id, "offer_key": "corrupt-1"},
    ).json()
    with sessions.begin() as db:
        row = db.get(SavedOffer, saved_corrupt["id"])
        row.lead_snapshot = {
            "broken": "not-a-lead",
            "decision_answers": "corrupt",
            "decision_history": "bad",
        }

    list_resp = alice.get(f"/v1/saved-offers?search_id={search_id}")
    assert list_resp.status_code == 200
    dec_resp = alice.post(f"/v1/saved-offers/decision?search_id={search_id}", json={})
    assert dec_resp.status_code == 200

    # Saving an expired research job returns 410 REPORT_EXPIRED.
    expired_job_id = _seed_research_job(
        sessions,
        owner=owner,
        search_id=search_id,
        status="EXPIRED",
        expires_at=time.time() - 5,
        leads=[
            {
                "offer_id": "expired-lead",
                "url": "https://example.com/expired",
                "title": "Tin hết hạn",
                "source": "TestSource",
                "price_quote": "3 triệu",
                "rent_vnd": 3_000_000,
                "evidence": "MONTHLY_MENTION",
            }
        ],
    )
    assert (
        alice.post(
            f"/v1/saved-offers?search_id={search_id}",
            json={"origin": "RESEARCH", "job_id": expired_job_id, "offer_key": "expired-lead"},
        ).status_code
        == 410
    )

    # Capacity limit MAX_SAVED_PER_SEARCH=100 blocks the 101st room with 409 SAVED_LIMIT_REACHED.
    cap_search = create_conversation(alice, "Capacity limit")["search_id"]
    now = time.time()
    with sessions.begin() as db:
        for i in range(MAX_SAVED_PER_SEARCH):
            db.add(
                SavedOffer(
                    id=str(uuid4()),
                    owner_id=owner,
                    search_id=cap_search,
                    origin="MANUAL",
                    status="SAVED",
                    offer_key=f"manual:seed-{i}",
                    fingerprint=f"seed-{i}",
                    title=f"Phòng {i}",
                    source="Tự nhập",
                    rent_vnd=3_000_000,
                    room_fee_vnd=0,
                    person_fee_vnd=0,
                    lead_snapshot={"source_text": ""},
                    note="",
                    created_at=now,
                    updated_at=now,
                )
            )
    over = alice.post(
        f"/v1/saved-offers?search_id={cap_search}",
        json={"origin": "MANUAL", "title": "Phòng thứ 101", "rent_vnd": 3_000_000},
    )
    assert over.status_code == 409
    assert over.json()["status"] == "SAVED_LIMIT_REACHED"


def test_decision_engine_extreme_degenerate_inputs():
    """Empty offers, all expired/missing-rent/withdrawn rooms, and extreme boundaries never crash."""
    profile = {"versions": {"current_search": 0, "persistent": 0}, "profile": {"items": {}}}
    assert analyze_decision([], profile)["ranked_offers"] == []

    degenerate = [
        OfferFacts(
            saved_id="exp-1",
            title="Hết hạn",
            rent_vnd=None,
            room_fee_vnd=0,
            person_fee_vnd=0,
            floor_area_m2=None,
            source_expired=True,
            match_group=None,
            criteria_gaps=[],
            fee_coverage_quote=None,
            recorded_answers={},
            answer_history_depth=0,
        ),
        OfferFacts(
            saved_id="no-rent",
            title="Không giá",
            rent_vnd=None,
            room_fee_vnd=0,
            person_fee_vnd=0,
            floor_area_m2=None,
            source_expired=False,
            match_group="NEEDS_VERIFICATION",
            criteria_gaps=[],
            fee_coverage_quote=None,
            recorded_answers={},
            answer_history_depth=0,
        ),
        OfferFacts(
            saved_id="withdrawn",
            title="Đã cho thuê",
            rent_vnd=3_000_000,
            room_fee_vnd=0,
            person_fee_vnd=0,
            floor_area_m2=20.0,
            source_expired=False,
            match_group="EXCLUDED",
            criteria_gaps=[],
            fee_coverage_quote=None,
            recorded_answers={},
            answer_history_depth=0,
            availability="WITHDRAWN",
        ),
    ]
    res = analyze_decision(
        degenerate,
        profile,
        DecisionScenario(occupants=20, budget_cap_vnd=1_000_000_000, cost_scope="TOTAL_COST"),
    )
    by_id = {r["saved_id"]: r for r in res["ranked_offers"]}
    assert by_id["exp-1"]["effective_group"] == "EXPIRED"
    assert by_id["withdrawn"]["effective_group"] == "EXCLUDED"
    assert by_id["no-rent"]["cashflow"]["monthly_floor_vnd"] is None
    assert res["questions"] == []

    # Single room without a budget cap must NEVER falsely claim FLIPS_TOP2 when resolving its last fee.
    single = OfferFacts(
        saved_id="only-room",
        title="Phòng duy nhất",
        rent_vnd=3_800_000,
        room_fee_vnd=0,
        person_fee_vnd=0,
        floor_area_m2=25.0,
        source_expired=False,
        match_group="NEEDS_VERIFICATION",
        criteria_gaps=[],
        fee_coverage_quote=None,
        recorded_answers={
            "utilities_vnd": {
                "field": "utilities_vnd",
                "value": 300_000,
                "source": "LANDLORD_REPLY",
                "quote": "",
                "recorded_at": 1.0,
            }
        },
        answer_history_depth=1,
    )
    single_res = analyze_decision(
        [single],
        profile,
        DecisionScenario(occupants=1, budget_cap_vnd=None, cost_scope="TOTAL_COST"),
    )
    assert len(single_res["questions"]) == 1
    assert single_res["questions"][0]["can_flip_top2"] is False
    assert single_res["questions"][0]["impact"] == "CLARIFIES_COST"


@pytest.mark.postgres
def test_postgres_concurrent_saved_offers_idempotency_and_answer_races():
    """Real PostgreSQL 17 parallel writes: same request_id, conflicting payload, same offer_key, answer races."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a dedicated PostgreSQL test database")
    if not url.split("?")[0].endswith("/homematch_test"):
        pytest.fail("TEST_DATABASE_URL must name the dedicated homematch_test database")

    engine = build_engine(url)
    Base.metadata.create_all(engine)
    sessions = make_session_factory(engine)
    prefs = PreferenceService(sessions)
    svc = SavedOfferService(sessions, prefs)
    owner, search_id = str(uuid4()), str(uuid4())
    with sessions.begin() as db:
        db.add(Account(id=owner, password_hash="fixture"))
        db.flush()
        db.add(Search(id=search_id, owner_id=owner))
    job_id = _seed_research_job(
        sessions,
        owner=owner,
        search_id=search_id,
        leads=[
            {
                "offer_id": "race-offer-1",
                "url": "https://example.com/race-1",
                "title": "Phòng đua luồng",
                "source": "RaceSource",
                "price_quote": "3.6 triệu/tháng",
                "rent_vnd": 3_600_000,
                "evidence": "MONTHLY_MENTION",
            }
        ],
    )

    try:
        # 1. 6 threads racing with the SAME request_id + SAME manual payload -> 1 row, identical id.
        shared_req = uuid4()
        barrier1 = Barrier(6)

        def save_same():
            barrier1.wait()
            return svc.save(
                owner,
                search_id,
                SaveManualOfferInput(
                    request_id=shared_req,
                    title="Phòng trùng khóa",
                    rent_vnd=3_500_000,
                ),
            )["id"]

        with ThreadPoolExecutor(max_workers=6) as pool:
            ids = list(pool.map(lambda _: save_same(), range(6)))
        assert len(set(ids)) == 1

        # 2. 6 threads racing to save the SAME research offer_key with distinct request_ids -> 1 row, 0 errors.
        barrier2 = Barrier(6)

        def save_research_race(_):
            barrier2.wait()
            return svc.save(
                owner,
                search_id,
                SaveResearchOfferInput(
                    request_id=uuid4(),
                    job_id=job_id,
                    offer_key="race-offer-1",
                ),
            )["id"]

        with ThreadPoolExecutor(max_workers=6) as pool:
            r_ids = list(pool.map(save_research_race, range(6)))
        assert len(set(r_ids)) == 1
        target_id = r_ids[0]

        # 3. 6 threads racing to record different answers on the same offer -> all succeed, history depth == 6.
        barrier3 = Barrier(6)

        def answer_race(i):
            barrier3.wait()
            return svc.record_answer(
                owner,
                target_id,
                RecordAnswerInput(
                    field="utilities_vnd",
                    value=200_000 + i * 10_000,
                    source="LANDLORD_REPLY",
                    quote=f"Reply {i}",
                ),
            )

        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(answer_race, range(6)))
        assert len(results) == 6
        with sessions() as db:
            row = db.get(SavedOffer, target_id)
            assert len(row.lead_snapshot["decision_history"]) == 6
            total = len(
                list(db.scalars(select(SavedOffer.id).where(SavedOffer.search_id == search_id)))
            )
            assert total == 2
    finally:
        engine.dispose()
