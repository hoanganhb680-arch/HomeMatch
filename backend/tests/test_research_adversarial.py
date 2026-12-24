"""Regression cases for contradictory source records and interrupted searches."""

import json
import time

import httpx
import pytest
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session
from test_api import create_conversation, patch_profile
from test_research_jobs import create_job

from app.db import ResearchJob
from app.listing_evidence import Lead, price_observation
from app.research_matching import assess_leads
from app.research_offers import area_evidence
from app.research_pilot import portal_observation
from app.research_reads import PublisherReads
from app.research_runtime import JobResearchHooks, ResearchStopped
from app.research_scheduler import Search

pytest_plugins = ["test_api"]


def hard(v):
    return {"state": "KNOWN", "strength": "HARD", "value": v}


def listing(**details):
    return Lead(
        url="https://trohanoi.com/ha-noi/x/flat",
        source="test",
        rent_vnd=3000000,
        price_quote="3 triệu/tháng",
        title="Studio 23 m²",
        **details,
    )


@pytest.mark.parametrize(
    "text",
    [
        "Tiền cọc:\n3 triệu/tháng",
        "Mức đóng của mỗi người:\n3 triệu/tháng",
        "Tính cho mỗi người\n3 triệu/tháng",
        "3 triệu/tháng\n/người",
        "Giá thuê: 3 triệu/tháng.\n(chỉ áp dụng tuần đầu)",
        "3 triệu/tháng\nmỗi người",
        "Giá thuê: 3 triệu/tháng\nper bed",
        "Giá thuê:\n3 triệu/tháng\nper person",
        "3 triệu/tháng\n×2",
        "3 triệu/tháng\ncho 1 người",
        "3 triệu/tháng/tháng",
        "3 triệu/phòng/căn/tháng",
        "3 triệu/tháng / month",
        "3 triệu/tháng\n+",
        "Giá thuê: 3 triệu/tháng\n/ 2 người",
    ],
)
def test_fragmented_price_cannot_clear_hard_rent(text):
    row = listing(**price_observation(text, 3000000))
    criteria = {"budget.max": hard(3500000), "budget.cost_scope": hard("RENT_ONLY")}
    checked = assess_leads([row], {"items": criteria}, None)[0]
    assert checked.match_group == "NEEDS_VERIFICATION"
    assert all(f.status != "PASS" for f in checked.criteria_findings)


@pytest.mark.parametrize(
    "text",
    [
        "Giá thuê:\n3 triệu/tháng",
        "Giá thuê: 3 triệu/phòng/tháng\nĐiện: 4.000 đồng/kWh",
        "Rent: 3,000,000 VND/unit/month",
        "3 triệu/tháng\nDiện tích: 23 m²",
    ],
)
def test_unambiguous_price_still_has_a_verbatim_quote(text):
    result = price_observation(text, 3000000)
    assert result["evidence"] == "MONTHLY_MENTION"
    assert result["detail_price_quote"] in text


@pytest.mark.parametrize(
    "fragment",
    [
        "<strong>Mỗi người:</strong> 3 triệu/tháng",
        "3 triệu/tháng<span>/người</span>",
        "<span>Tiền cọc</span><br>3 triệu/tháng",
        "<span>3 triệu/tháng</span><small> chỉ áp dụng tuần đầu</small>",
    ],
)
def test_inline_markup_must_not_hide_price_basis(fragment):
    page = BeautifulSoup(f'<p class="detail-copy">{fragment}</p>', "html.parser")
    assert portal_observation(page, {}, listing()).evidence != "MONTHLY_MENTION"


@pytest.mark.parametrize(
    "body,title",
    [
        ("Area: 23 m²\nArea: 18–23 m²", "Studio 23 m²"),
        ("Diện tích: 23 m²\nDiện tích: 23 m² + 10 m² gác", "Studio 23 m²"),
        ("Diện tích: 23 m²", "Studio 23 m²–32"),
        ("Area: 23 m²", "Studio 23 m² / 2 rooms"),
        ("Area: 23 m²", "Studio 23 m² + 5 m²"),
    ],
)
def test_ranges_and_incompatible_dimensions_are_not_exact(body, title):
    assert area_evidence(body, title).get("floor_area_m2") is None


def test_structured_area_with_a_conflicting_room_label_is_not_published_as_fact():
    page = BeautifulSoup(
        '<p class="detail-copy">Diện tích: 17 m²<br>3 triệu/tháng</p>', "html.parser"
    )
    data = {"about": {"@type": "Apartment", "floorSize": {"unitCode": "MTK", "value": 23}}}
    row = portal_observation(page, data, listing())
    assert "floor_area.min" in row.conflicting_fields
    assert row.floor_area_m2 is None


def eno_card(uid, **change):
    return {
        "id": uid,
        "title": "Studio",
        "subcategory": "apartment-rental",
        "listing_type": "rent",
        "url": f"https://eno.vn/listings/{uid}",
        "price": 3000000,
        "price_unit": "VND/month",
        "city": "Hồ Chí Minh",
        "district": "Quận 3",
        **change,
    }


async def eno_run(cards, detail, engine="baseline", *, next_page=None, cap=None):
    calls = []

    def respond(req):
        args = json.loads(req.content)["params"]["arguments"]
        calls.append(args)
        if "id" not in args:
            if "offset" in args:
                content = {"listings": next_page}
            else:
                content = {"listings": cards}
                if next_page:
                    content["next_offset"] = len(cards)
        elif args["id"] == "other":
            content = {"listing": eno_card("other", status="active", description="3 triệu/tháng")}
        else:
            content = detail
        return httpx.Response(200, json={"result": {"structuredContent": content}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        reads = PublisherReads(client, discovery_budget=3, detail_budget=5)
        state = Search(
            cap,
            "Hồ Chí Minh",
            {"items": {"location.area": hard("Hồ Chí Minh")}},
            engine,
            None,
            None,
        )
        return await state.run(reads, None), calls


@pytest.mark.parametrize(
    "broken",
    [
        None,
        {},
        {"listing": None},
        {"listing": eno_card("wrong", status="active")},
        {"listing": eno_card("x", status="active", price="3")},
    ],
)
async def test_unreadable_detail_does_not_turn_into_an_empty_success(broken):
    report, _ = await eno_run([eno_card("x"), eno_card("other")], broken)
    assert [l.publication_id for l in report["leads"]] == ["other"]
    assert report["sources"][0]["status"] == "PARTIAL"
    assert report["incomplete"]


@pytest.mark.parametrize("order", [False, True])
async def test_same_publication_ambiguous_price_cannot_depend_on_card_order(order):
    cards = [eno_card("x"), eno_card("x", price=6000000)]
    payload = {"listing": eno_card("x", status="active", description="3 triệu/tháng")}
    report, _ = await eno_run(cards[::-1] if order else cards, payload)
    assert all(r.evidence != "MONTHLY_MENTION" for r in report["leads"])
    assert report["incomplete"]


@pytest.mark.parametrize("via", ["read", "worker"])
@pytest.mark.parametrize("changed", [False, True])
def test_job_deadline_preserves_verified_partial_but_never_crosses_versions(clients, via, changed):
    alice, _, engine = clients
    service = alice.app.state.chat.research
    search = create_conversation(alice, "interrupt")["search_id"]
    job_id = create_job(alice, search).json()["id"]
    claim = service.claim(job_id)
    hooks = JobResearchHooks(service, job_id, "an", claim[2])
    reserved = hooks.reserve({"kind": "detail", "operation": "GET", "url": "https://example.org"})
    hooks.partial(
        {
            "sources": [{"name": "test", "status": "PARTIAL", "read": 1}],
            "leads": [listing().model_dump(mode="json")],
            "uncertain": [],
        }
    )
    if changed:
        patch_profile(
            alice,
            search,
            0,
            0,
            "CURRENT_SEARCH",
            {"op": "SET", "field": "budget.max", "value": 2135000},
        )
    with Session(engine) as db, db.begin():
        job = db.get(ResearchJob, job_id)
        job.deadline = time.time() - 1
        job.lease_until = time.time() - 1
    if via == "worker":
        assert service.claim(job_id) is None
    result = alice.get("/v1/research/jobs/" + job_id).json()
    with pytest.raises(ResearchStopped):
        hooks.complete({"status": 200}, reserved)
    if changed:
        assert result["status"] == "STALE" and "report" not in result
    else:
        assert result["status"] == "COMPLETED"
        assert result["report"]["leads"][0]["url"] == listing().url
        assert result["report"]["incomplete"] and result["report"]["activity"]["attempted"] == 1
        assert result["report"]["stop_reason"] == "DEADLINE"
        assert "publisher_actions" not in result["report"]


@pytest.mark.parametrize("engine", ["baseline", "round_robin", "adaptive"])
@pytest.mark.parametrize(
    "change",
    [
        {"price": 7_000_000},
        {"city": "Huế"},
        {"district": "Quận 5"},
        {"id": "collision"},
    ],
)
async def test_disagreement_on_later_page_survives_filtering(engine, change):
    report, _ = await eno_run(
        [eno_card("x"), eno_card("other")],
        {"listing": eno_card("x", status="active", description="3 triệu/tháng")},
        engine,
        next_page=[eno_card("x", **change)],
        cap=4_000_000,
    )
    assert [r.publication_id for r in report["leads"]] == ["other"]
    assert not report["uncertain"]
    assert report["incomplete"]


@pytest.mark.parametrize("price", ["3 triệu/tháng/người", "7 triệu/tháng"])
def test_all_description_paragraphs_contribute_evidence(price):
    page = BeautifulSoup(
        f'<p class="detail-copy">3 triệu/tháng</p><p class="detail-copy">{price}</p>', "html.parser"
    )
    assert portal_observation(page, {}, listing()).evidence != "MONTHLY_MENTION"


@pytest.mark.parametrize("override", [None, 5_500_000])
def test_manual_rent_cannot_remove_an_ungraded_total_limit(override):
    from app.research_plan import compile_search

    profile = {
        "profile": {
            "items": {
                "budget.max": {**hard(4_000_000), "strength": None},
                "budget.cost_scope": hard("TOTAL_COST"),
            }
        }
    }
    before = compile_search(profile, "CHAT", {})
    after = compile_search(profile, "FORM", {"max_rent_vnd": override})
    assert before.ceiling == after.ceiling == 4_000_000
    assert after.document["items"]["budget.total_max"]["value"] == 4_000_000


def test_mandatory_person_charge_has_at_least_one_payer():
    row = listing(
        evidence="MONTHLY_MENTION",
        person_fee_vnd=400000,
        detail_price_quote="3 triệu/tháng + 400k/người/tháng",
    )
    criteria = {"budget.max": hard(3_200_000), "budget.cost_scope": hard("TOTAL_COST")}
    assessed = assess_leads([row], {"items": criteria}, None)[0]
    assert assessed.monthly_min_vnd == 3_400_000
    assert assessed.match_group == "EXCLUDED"


@pytest.mark.parametrize("inputs", [None, {"max_rent_vnd": None}, {"max_rent_vnd": 3_150_000}])
@pytest.mark.parametrize("strength", [None, "HARD", "SOFT"])
def test_fee_overflow_respects_compiled_total_cap_in_top_five(inputs, strength):
    from app.research_plan import compile_search
    from app.research_ranking import shortlists

    profile = {
        "profile": {
            "items": {
                "budget.max": {**hard(3_200_000), "strength": strength},
                "budget.cost_scope": hard("TOTAL_COST"),
            }
        }
    }
    plan = compile_search(profile, "CHAT" if inputs is None else "FORM", inputs or {})
    row = listing(
        evidence="MONTHLY_MENTION",
        room_fee_vnd=250000,
        detail_price_quote="3 triệu/tháng + 250k/phòng/tháng",
    )
    assessed = assess_leads([row], plan.document, None)
    top, _ = shortlists(assessed, citywide=False, min_m2=None)
    assert bool(top) is (strength == "SOFT")
    assert (assessed[0].match_group == "EXCLUDED") is (strength != "SOFT")
    assert profile["profile"]["items"]["budget.max"]["strength"] == strength


@pytest.mark.parametrize(
    "bad",
    [
        "Phòng 23m², mỗi người",
        "Phòng 23m² thuộc nhóm",
        "Phòng 23m² / 2 người",
        "Phòng 23m² + 17m²",
        "Mỗi giường 23m²",
        "Phòng 25m²",
        "Phòng 23m², tiền cọc",
        "Phòng 23m², giá từ 2 triệu",
        "Phòng 23m² – 26",
        "Phòng 23m² (giá thử)",
        None,
    ],
)
def test_structured_unit_price_requires_complete_bound_observation(bad):
    row = listing().model_copy(update={"title": "Phòng 23 m², Atlas"})
    body = f"{bad or 'Phòng 23m², Atlas'}, giá 3 triệu đồng/tháng."
    page = BeautifulSoup(f'<p class="detail-copy">{body}</p>', "html.parser")
    subject = {
        "about": {
            "@type": "Accommodation",
            "floorSize": {"unitCode": "MTK", "value": 23},
            "address": {
                "@type": "PostalAddress",
                "streetAddress": "Atlas",
                "addressCountry": "VN",
                "addressRegion": "Metro",
                "addressLocality": "Ward",
            },
        },
        "offers": {
            "price": 3000000,
            "priceCurrency": "VND",
            "priceSpecification": {"price": 3000000, "priceCurrency": "VND", "unitCode": "MON"},
        },
    }
    result = portal_observation(page, subject, row)
    if bad:
        assert result.evidence != "MONTHLY_MENTION"
    else:
        assert result.evidence == "MONTHLY_MENTION"
        assert result.detail_price_quote in body
        for other_name in ("Từ 3 triệu", "3 triệu/tháng/người", "8 triệu/tháng"):
            assert (
                portal_observation(page, {**subject, "name": other_name}, row).evidence
                != "MONTHLY_MENTION"
            )
        for extra in ("/người", " + 200k", " only for first week", ". 5 triệu/tháng"):
            other = BeautifulSoup(f'<p class="detail-copy">{body[:-1]}{extra}</p>', "html.parser")
            assert portal_observation(other, subject, row).evidence != "MONTHLY_MENTION"


def test_area_corroboration_checks_the_described_subject_and_all_dimensions():
    assert area_evidence("Duplex of 29 m² on Rue A.", "Duplex 29 m²")["floor_area_m2"] == 29
    for body in ("Lobby 29 m²", "Duplex 19–29 m²", "Duplex 29m² + 8m²", "Duplex 29m² / 2"):
        assert area_evidence(body, "Duplex 29 m²").get("floor_area_m2") is None
    assert "floor_area.min" in area_evidence("Duplex 28m²", "Duplex 29m²")["conflicting_fields"]
    assert not area_evidence("Duplex 29 m²", "Duplex").get("floor_area_m2")


@pytest.mark.parametrize("kind", ["office-rental", "vehicle-rental", "equipment"])
async def test_unrelated_catalog_categories_do_not_degrade_valid_publications(kind):
    out_of_scope = eno_card("skip", subcategory=kind, price_unit="VND/day")
    report, calls = await eno_run([out_of_scope, eno_card("other")], None)
    assert report["sources"][0]["status"] == "OK"
    assert [c["id"] for c in calls if "id" in c] == ["other"]
    assert [row.publication_id for row in report["leads"]] == ["other"]


@pytest.mark.parametrize(
    "broken", [None, {}, {"subcategory": None}, {"subcategory": "house-rental", "price": "?"}]
)
async def test_malformed_catalog_record_still_degrades_coverage(broken):
    report, _ = await eno_run([broken, eno_card("other")], None)
    assert report["sources"][0]["status"] == "PARTIAL"


async def test_daily_housing_is_not_a_failed_monthly_read():
    daily = eno_card("night", price_unit="VND/day")
    report, calls = await eno_run([daily, eno_card("other")], None)
    assert report["sources"][0]["status"] == "OK"
    assert [c["id"] for c in calls if "id" in c] == ["other"]
    for cards in ([daily, eno_card("night")], [eno_card("night"), daily]):
        mixed, requests = await eno_run([*cards, eno_card("other")], None)
        assert mixed["sources"][0]["status"] == "PARTIAL"
        assert [c["id"] for c in requests if "id" in c] == ["other"]
