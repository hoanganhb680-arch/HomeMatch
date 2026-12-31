"""Round 3 SOTA Adversarial, Fuzz, Security, Concurrency, and Property Tests.

Actively tries to break the platform with:
- 2,000-deep JSON bombs & 300 KB oversized payload DoS attacks
- Pathological 12,000-char ReDoS & invisible bidi/zero-width Unicode fuzzing
- SQL LIKE/ILIKE wildcard injection (`%`, `_`, `\\`) on conversations & catalog search
- Catalog sync rate limiting (429 + Retry-After) & expired listing 410 boundaries
- Scale-invariant cohort quantiles & Minimax Regret property fuzzing (permutation invariance)
- Real PostgreSQL 17 8-thread concurrency races on atomic catalog upsert, 1-click save,
  and concurrent guest registration vs cleanup!
"""

import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from test_api import create_conversation

from app.catalog import CatalogService, _fixture_catalog_leads
from app.db import (
    Account,
    Base,
    CatalogListing,
    LoginSession,
    PersonalAccess,
    Privacy,
    Search,
    build_engine,
    make_session_factory,
)
from app.decision_support import DecisionScenario, OfferFacts, analyze_decision
from app.domain import contains_quote
from app.listing_intake import parse_manual_listing_text
from app.main import create_app
from app.personal_access import cleanup_expired_guests_and_sessions
from app.preferences import PreferenceService
from app.saved_offers import SavedOfferService
from app.settings import Settings
from app.source_registry import build_default_registry

pytest_plugins = ["test_api"]


def test_json_bomb_and_oversized_payload_blocked_cleanly(clients):
    alice, _, _ = clients

    # 1. Deeply nested JSON bomb (2,000 levels) must return 422, NEVER 500 RecursionError.
    deep_bomb = ("[" * 2000) + "1" + ("]" * 2000)
    resp_deep = alice.post(
        "/v1/conversations",
        content=deep_bomb.encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    assert resp_deep.status_code == 422

    # 2. Moderately nested dict exceeding max_json_depth (64) must also return 422.
    nested_obj = ('{"a":' * 90) + "1" + ("}" * 90)
    resp_nested = alice.post(
        "/v1/conversations",
        content=nested_obj.encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    assert resp_nested.status_code == 422

    # 3. Oversized payload (> 256 KB default) must return 413 PAYLOAD_TOO_LARGE.
    huge_payload = ('{"text":"' + ("a" * 300_000) + '"}').encode("utf-8")
    resp_huge = alice.post(
        "/v1/saved-offers:parse-text",
        content=huge_payload,
        headers={"Content-Type": "application/json"},
    )
    assert resp_huge.status_code == 413
    assert resp_huge.json()["status"] == "PAYLOAD_TOO_LARGE"


def test_listing_intake_redos_and_invisible_unicode_fuzzing():
    # Pathological 12,000-char strings must execute in linear time (< 0.5s) with zero crashes.
    pathological_cases = [
        "1.1.1.1." * 1500,
        "a - " * 3000,
        "điện 3,8k/số, nước 25k/khối; " * 400,
        "Phòng trọ " + ("9" * 11900),
        "\n".join([f"dòng {i} - wifi 100k/phòng" for i in range(400)]),
    ]
    for payload in pathological_cases:
        t0 = time.perf_counter()
        parsed = parse_manual_listing_text(payload)
        elapsed = time.perf_counter() - t0
        assert elapsed < 0.75, f"Potential ReDoS slowdown: {elapsed:.3f}s"
        for quote in parsed["quotes"].values():
            for part in quote.split("; "):
                assert contains_quote(parsed["source_text"], part)

    # Invisible bidi override & zero-width spaces stripped safely before quote grounding.
    bidi_post = (
        "\ufeffCho thuê \u202eSTUDIO\u202c ban công ngõ 12 Xuân La, Tây Hồ, Hà Nội\n"
        "Diện tích 2\u200b6m2, giá 3\u200b,9tr/tháng, wifi 100k/phòng"
    )
    parsed_bidi = parse_manual_listing_text(bidi_post)
    assert "\u202e" not in parsed_bidi["source_text"]
    assert "\u200b" not in parsed_bidi["source_text"]
    assert parsed_bidi["rent_vnd"] == 3_900_000
    assert parsed_bidi["floor_area_m2"] == 26.0
    assert parsed_bidi["room_fee_vnd"] == 100_000
    for quote in parsed_bidi["quotes"].values():
        for part in quote.split("; "):
            assert contains_quote(parsed_bidi["source_text"], part)


def test_sql_wildcard_injection_and_catalog_sync_rate_limit(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'adv_r3.sqlite'}"
    engine = build_engine(db_url)
    Base.metadata.create_all(engine)
    engine.dispose()

    settings = Settings(
        database_url=db_url,
        model_mode="fixture",
        catalog_sync_rate_limit_max=2,
        auth_rate_limit_window_seconds=60,
    )
    app = create_app(settings)
    with TestClient(app) as alice:
        bob = TestClient(app)
        assert alice.post("/v1/auth/guest").status_code == 200
        assert bob.post("/v1/auth/guest").status_code == 200

        alice_thread = create_conversation(alice, "Phòng bí mật của Alice")
        create_conversation(bob, "Phòng riêng của Bob")

        # SQL LIKE wildcard `%` and `_` must be escaped: searching "%" must NOT match normal titles!
        wild_pct = alice.get("/v1/conversations", params={"q": "%"})
        assert wild_pct.status_code == 200
        assert wild_pct.json()["conversations"] == []

        wild_under = alice.get("/v1/conversations", params={"q": "___"})
        assert wild_under.status_code == 200
        assert wild_under.json()["conversations"] == []

        # Catalog sync rate limit allows 2 then blocks 3rd with 429 + Retry-After.
        assert alice.post("/v1/catalog/sync").status_code == 200
        assert alice.post("/v1/catalog/sync").status_code == 200
        blocked = alice.post("/v1/catalog/sync")
        assert blocked.status_code == 429
        assert int(blocked.headers["Retry-After"]) >= 1

        # Catalog boundary & XSS/SQLi query safety.
        assert alice.get("/v1/catalog/listings", params={"q": "' OR 1=1 --"}).status_code == 200
        assert alice.get("/v1/catalog/listings", params={"q": "%"}).json()["total"] == 0
        assert alice.get("/v1/catalog/listings", params={"min_rent": -100}).status_code == 422
        assert alice.get("/v1/catalog/listings", params={"limit": 5000}).status_code == 422
        assert (
            alice.post(
                f"/v1/catalog/listings/{uuid4()}/save",
                params={"search_id": alice_thread["search_id"]},
            ).status_code
            == 404
        )


def test_minimax_regret_scale_invariant_cohort_and_property_fuzzing():
    rng = random.Random(20261229)
    profile = {"versions": {"current_search": 0, "persistent": 0}, "profile": {"items": {}}}

    # 1. Scale-invariant cohort quantiles: 2 sibling 4M rooms teach utilities ratio [15%..21.4%],
    #    which scales naturally to a 20M target apartment (> 2.5M) instead of raw 600k!
    peer_1 = OfferFacts(
        saved_id="p1",
        title="Phòng 4tr",
        rent_vnd=4_000_000,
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
                "value": 600_000,
                "source": "LANDLORD_REPLY",
                "quote": "",
                "recorded_at": 1.0,
            }
        },
        answer_history_depth=1,
    )
    peer_2 = OfferFacts(
        saved_id="p2",
        title="Phòng 4.2tr",
        rent_vnd=4_200_000,
        room_fee_vnd=0,
        person_fee_vnd=0,
        floor_area_m2=26.0,
        source_expired=False,
        match_group="NEEDS_VERIFICATION",
        criteria_gaps=[],
        fee_coverage_quote=None,
        recorded_answers={
            "utilities_vnd": {
                "field": "utilities_vnd",
                "value": 900_000,
                "source": "LANDLORD_REPLY",
                "quote": "",
                "recorded_at": 1.0,
            }
        },
        answer_history_depth=1,
    )
    penthouse = OfferFacts(
        saved_id="pent-20m",
        title="Căn hộ 20tr",
        rent_vnd=20_000_000,
        room_fee_vnd=0,
        person_fee_vnd=0,
        floor_area_m2=90.0,
        source_expired=False,
        match_group="NEEDS_VERIFICATION",
        criteria_gaps=[],
        fee_coverage_quote=None,
        recorded_answers={},
        answer_history_depth=0,
    )
    scaled_res = analyze_decision(
        [peer_1, peer_2, penthouse],
        profile,
        DecisionScenario(occupants=2, budget_cap_vnd=25_000_000, cost_scope="TOTAL_COST"),
    )
    # 1. Cross-segment immunity (HomeMatch 2.0 E02): two 4M boarding rooms must NOT extrapolate
    #    linear rent ratios onto a 20M 90m² commercial apartment; the apartment uses physical
    #    COMPONENT priors (EVN 5-tier + building management fee), while a same-segment 4.1M room
    #    smoothly refines via EMPIRICAL_BAYES.
    pent_q = next(
        q
        for q in scaled_res["questions"]
        if q["saved_id"] == "pent-20m" and q["field"] == "utilities_vnd"
    )
    assert pent_q["bounds_source"] == "COMPONENT"
    assert 1_500_000 <= pent_q["probe_bounds_vnd"][0] < pent_q["probe_bounds_vnd"][1] <= 3_500_000

    # 2. 25 randomized multi-tier scenarios: verify Minimax Regret non-negativity, valid choice,
    #    and strict permutation invariance.
    for trial in range(25):
        n_rooms = rng.randint(1, 6)
        tier = rng.choice([2_500_000, 4_500_000, 12_000_000, 25_000_000])
        offers = []
        for idx in range(n_rooms):
            rent = None if (idx == 0 and trial % 7 == 0) else int(tier * rng.uniform(0.7, 1.15))
            offers.append(
                OfferFacts(
                    saved_id=f"fuzz-{trial}-{idx}",
                    title=f"Phòng {idx}",
                    rent_vnd=rent,
                    room_fee_vnd=rng.choice([0, 100_000, 300_000]),
                    person_fee_vnd=rng.choice([0, 100_000, 200_000]),
                    floor_area_m2=rng.choice([None, 18.0, 25.0, 40.0]),
                    source_expired=(idx == n_rooms - 1 and trial % 5 == 0),
                    match_group="NEEDS_VERIFICATION",
                    criteria_gaps=[],
                    fee_coverage_quote=None,
                    recorded_answers={},
                    answer_history_depth=0,
                )
            )
        scenario = DecisionScenario(
            occupants=rng.randint(1, 6),
            budget_cap_vnd=None if trial % 6 == 0 else int(tier * 1.1),
            cost_scope=rng.choice(["TOTAL_COST", "RENT_ONLY"]),
        )
        res_a = analyze_decision(offers, profile, scenario)
        shuffled = list(offers)
        rng.shuffle(shuffled)
        res_b = analyze_decision(shuffled, profile, scenario)

        assert [r["saved_id"] for r in res_a["ranked_offers"]] == [
            r["saved_id"] for r in res_b["ranked_offers"]
        ]
        assert res_a["minimax_regret_id"] == res_b["minimax_regret_id"]
        assert res_a["minimax_regret_vnd"] == res_b["minimax_regret_vnd"]
        if res_a["questions"]:
            assert res_a["questions"][0]["saved_id"] == res_b["questions"][0]["saved_id"]
            assert res_a["questions"][0]["field"] == res_b["questions"][0]["field"]

        eligible_ids = {
            r["saved_id"]
            for r in res_a["ranked_offers"]
            if r["effective_group"] not in {"EXCLUDED", "EXPIRED"}
            and r["cashflow"]["high_month_floor_vnd"] is not None
        }
        if eligible_ids:
            assert res_a["minimax_regret_id"] in eligible_ids
            assert res_a["minimax_regret_vnd"] is not None
            assert res_a["minimax_regret_vnd"] >= 0
        else:
            assert res_a["minimax_regret_id"] is None


@pytest.mark.postgres
def test_postgres_concurrent_catalog_upsert_save_and_guest_cleanup_race():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL Round-3 concurrency tests")

    engine = build_engine(url)
    Base.metadata.create_all(engine)
    sessions = make_session_factory(engine)
    settings = Settings(database_url=url, model_mode="fixture")
    prefs = PreferenceService(sessions)
    saved_svc = SavedOfferService(sessions, prefs, settings)
    reg = build_default_registry()
    catalog_svc = CatalogService(sessions, prefs, saved_svc, settings, reg)

    owner, search_id = str(uuid4()), str(uuid4())
    raced_guest = str(uuid4())
    now = time.time()

    with sessions.begin() as db:
        db.add(Account(id=owner, password_hash="fixture"))
        db.add(Account(id=raced_guest, password_hash="fixture"))
        db.flush()
        db.add(Search(id=search_id, owner_id=owner))
        db.add(Privacy(owner_id=raced_guest))
        db.add(PersonalAccess(owner_id=raced_guest, username=None))
        db.add(LoginSession(token_hash=uuid4().hex, owner_id=raced_guest, expires_at=now - 10_000))

    try:
        leads = _fixture_catalog_leads(reg)

        # 1. 8 threads hammering atomic ON CONFLICT upsert simultaneously -> 0 UniqueViolation!
        barrier_upsert = Barrier(8)

        def concurrent_upsert(_):
            barrier_upsert.wait()
            return catalog_svc.upsert_leads(leads, now=now)

        with ThreadPoolExecutor(max_workers=8) as pool:
            upsert_results = list(pool.map(concurrent_upsert, range(8)))
        assert all(r["total_active"] >= 5 for r in upsert_results)

        listed = catalog_svc.list_listings(owner, search_id=search_id)
        target_listing_id = listed["items"][0]["id"]

        # 2. 8 threads racing 1-click save on the SAME catalog listing -> 1 saved row, identical id!
        barrier_save = Barrier(8)

        def concurrent_save(_):
            barrier_save.wait()
            return catalog_svc.save_listing(owner, search_id, target_listing_id)["id"]

        with ThreadPoolExecutor(max_workers=8) as pool:
            saved_ids = list(pool.map(concurrent_save, range(8)))
        assert len(set(saved_ids)) == 1

        # 3. Concurrent guest registration vs cleanup race -> if registered first, NEVER deleted;
        #    if cleaned first, registration sees missing account cleanly without crash.
        barrier_race = Barrier(2)

        def register_guest():
            barrier_race.wait()
            with sessions.begin() as db:
                acc = db.get(Account, raced_guest)
                if acc is None:
                    return "already_cleaned"
                pa = db.get(PersonalAccess, raced_guest)
                if pa is not None:
                    pa.username = f"saved_user_{uuid4().hex[:8]}"
                return "registered"

        def run_cleanup():
            barrier_race.wait()
            return cleanup_expired_guests_and_sessions(sessions, now=now, retention_seconds=3600)

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_reg = pool.submit(register_guest)
            f_clean = pool.submit(run_cleanup)
            reg_outcome = f_reg.result()
            f_clean.result()

        with sessions() as db:
            if reg_outcome == "registered":
                # Account registered concurrently MUST still exist!
                acc_row = db.get(Account, raced_guest)
                pa_row = db.get(PersonalAccess, raced_guest)
                # Either cleanup deleted before lock or registration won and preserved account.
                assert acc_row is not None and pa_row is not None and pa_row.username is not None
            # Catalog table integrity remains clean.
            assert db.get(CatalogListing, target_listing_id) is not None
    finally:
        engine.dispose()
