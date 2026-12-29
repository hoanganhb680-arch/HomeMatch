"""Tests for SourceRegistry extensibility and F05 Scheduled Rental Catalog."""

import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from test_api import create_conversation

from app.catalog import unit_fingerprint_for_lead
from app.listing_evidence import Lead
from app.research_actions import Action
from app.source_registry import (
    SeedResult,
    SourceAdapter,
    SourceContext,
    build_default_registry,
)

pytest_plugins = ["test_api"]


def test_source_registry_extensibility_and_phase_order():
    reg = build_default_registry()
    assert reg.supports_local_rent_audit("Trọ Hà Nội") is True
    assert reg.supports_local_rent_audit("eno.vn") is False

    # Adding a brand-new plugin requires zero changes to core scheduler code.
    reg.register(
        SourceAdapter(
            id="partner_api",
            display_name="PartnerFeed",
            phase="regional",
            supports_catalog_sync=True,
            default_regions=("Đà Nẵng",),
            build_seed=lambda ctx: (
                SeedResult((Action("feed", "partner", ctx.query, "PartnerFeed"),))
                if "đà nẵng" in ctx.city.casefold()
                else SeedResult()
            ),
        )
    )
    ctx = SourceContext(
        area="Hải Châu, Đà Nẵng",
        locality="Hải Châu",
        city="Đà Nẵng",
        possible_regions=frozenset({"Đà Nẵng"}),
        document={"items": {}},
        federated=True,
        evidence=True,
        resolve_anchor=False,
        web_endpoint=None,
        engines=(),
        ablate=None,
    )
    actions, _ = reg.seed_actions(ctx)
    assert any(a.source == "PartnerFeed" for a in actions)
    assert any(c["id"] == "partner_api" for c in reg.list_capabilities())


def test_catalog_sync_dedup_facets_live_profile_matching_and_save_to_f03(clients):
    alice, bob, _ = clients
    anon = TestClient(alice.app)

    # Unauthenticated requests blocked.
    assert anon.get("/v1/catalog/listings").status_code == 401
    assert anon.post("/v1/catalog/sync").status_code == 401

    # Sync fixture corpus twice -> second run updates instead of duplicating rows.
    first = alice.post("/v1/catalog/sync")
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["inserted"] == 5
    assert first_body["updated"] == 0
    assert first_body["total_active"] == 5

    second = alice.post("/v1/catalog/sync")
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["inserted"] == 0
    assert second_body["updated"] == 5
    assert second_body["total_active"] == 5

    # Check source capabilities endpoint.
    sources_resp = alice.get("/v1/catalog/sources")
    assert sources_resp.status_code == 200
    assert sources_resp.json()["total_active"] == 5
    assert len(sources_resp.json()["sources"]) >= 4

    # Create search context with a strict 4.0M budget cap to verify live F01 matching.
    search_id = create_conversation(alice, "Xem kho phòng sẵn có")["search_id"]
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
                        "value": "TOTAL_COST",
                        "strength": "HARD",
                    },
                    {"op": "SET", "field": "occupant_count", "value": 1, "strength": "HARD"},
                ],
            },
        ).status_code
        == 200
    )

    # Cross-account search_id access forbidden.
    assert bob.get(f"/v1/catalog/listings?search_id={search_id}").status_code == 403

    # Query catalog with live matching + dynamic facets.
    listed = alice.get(f"/v1/catalog/listings?search_id={search_id}&region=Hà Nội")
    assert listed.status_code == 200
    body = listed.json()
    assert body["total"] == 4
    assert "Hà Nội" in body["facets"]["regions"]
    assert "TP. Hồ Chí Minh" in body["facets"]["regions"]
    assert body["facets"]["price_min_vnd"] == 2_900_000
    assert body["facets"]["price_max_vnd"] == 5_200_000

    # Listings exceeding 4.0M cap are marked EXCLUDED live, cheaper ones are NOT excluded.
    by_offer = {item["offer_key"]: item for item in body["items"]}
    assert by_offer["cat-hn-xuanla-1"]["match_group"] != "EXCLUDED"
    assert by_offer["cat-hn-dongda-3"]["match_group"] == "EXCLUDED"

    # 1-click save to F03 SavedOffers is idempotent and appears in SavedOffers + F04 Decision.
    target_id = by_offer["cat-hn-xuanla-1"]["id"]
    assert (
        bob.post(f"/v1/catalog/listings/{target_id}/save?search_id={search_id}").status_code == 403
    )

    save_1 = alice.post(f"/v1/catalog/listings/{target_id}/save?search_id={search_id}")
    assert save_1.status_code == 200
    saved_offer = save_1.json()
    assert saved_offer["rent_vnd"] == 3_600_000

    save_2 = alice.post(f"/v1/catalog/listings/{target_id}/save?search_id={search_id}")
    assert save_2.status_code == 200
    assert save_2.json()["id"] == saved_offer["id"]

    # Re-listing marks `saved_offer_id` on that catalog row.
    after_save = alice.get(f"/v1/catalog/listings?search_id={search_id}").json()
    saved_row = next(i for i in after_save["items"] if i["id"] == target_id)
    assert saved_row["saved_offer_id"] == saved_offer["id"]

    # TTL expiration removes stale listings cleanly on upsert.
    catalog_svc = alice.app.state.catalog
    stale_lead = Lead(
        offer_id="stale-unit-1",
        url="https://example.com/stale-1",
        title="Phòng cũ hết hạn",
        source="eno.vn",
        price_quote="3 triệu/tháng",
        rent_vnd=3_000_000,
        evidence="MONTHLY_MENTION",
    )
    assert unit_fingerprint_for_lead(stale_lead) == unit_fingerprint_for_lead(stale_lead)
    past = time.time() - 10_000
    catalog_svc.upsert_leads([stale_lead], now=past, ttl_seconds=60)
    pruned = catalog_svc.upsert_leads([], now=time.time())
    assert pruned["expired_removed"] >= 1


@pytest.mark.postgres
def test_catalog_postgresql_upsert_and_save_roundtrip():
    import asyncio
    import os

    from app.catalog import CatalogService
    from app.db import Account, Base, Search, build_engine, make_session_factory
    from app.preferences import PreferenceService
    from app.saved_offers import SavedOfferService
    from app.settings import Settings

    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL catalog tests")

    engine = build_engine(url)
    Base.metadata.create_all(engine)
    sessions = make_session_factory(engine)
    settings = Settings(database_url=url, model_mode="fixture")
    prefs = PreferenceService(sessions)
    saved_svc = SavedOfferService(sessions, prefs, settings)
    catalog_svc = CatalogService(sessions, prefs, saved_svc, settings)

    owner, search_id = str(uuid4()), str(uuid4())
    with sessions.begin() as db:
        db.add(Account(id=owner, password_hash="fixture"))
        db.flush()
        db.add(Search(id=search_id, owner_id=owner))

    try:
        synced = asyncio.run(catalog_svc.sync_now())
        assert synced["total_active"] >= 5

        listed = catalog_svc.list_listings(owner, search_id=search_id, sort="price_asc")
        items = listed["items"]
        rents = [i["rent_vnd"] for i in items if i["rent_vnd"] is not None]
        assert rents == sorted(rents)

        first_id = items[0]["id"]
        saved = catalog_svc.save_listing(owner, search_id, first_id)
        assert saved["title"] == items[0]["title"]
        saved_again = catalog_svc.save_listing(owner, search_id, first_id)
        assert saved_again["id"] == saved["id"]
    finally:
        engine.dispose()
