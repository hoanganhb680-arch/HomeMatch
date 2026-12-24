"""Cross-boundary price and explicit choice-order invariants."""

import json
from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_api import create_conversation

from app.chat_model import profile_data
from app.db import Outbox
from app.domain import Operation
from app.gemini_wire import GeminiTurnPatch
from app.listing_evidence import Lead
from app.research_eno import read_eno
from app.research_pilot import assess_leads, shortlists
from app.research_scheduler import Search

pytest_plugins = ["test_api"]


def preference(value, strength="HARD", **extra):
    return {"value": value, "state": "KNOWN", "strength": strength, **extra}


async def read_one(body, title="Căn hộ riêng", **change):
    card = {
        "id": "listing",
        "url": "https://eno.vn/listings/listing",
        "title": title,
        "price": 4200000,
        "price_unit": "VND/month",
        "subcategory": "apartment-rental",
        "listing_type": "rent",
        "city": "City",
        "district": "District",
    }

    def respond(req):
        action = json.loads(req.content)["params"]["name"]
        detail = {**card, "description": body, "status": "active", **change}
        payload = {"listings": [card]} if action == "search_listings" else {"listing": detail}
        return httpx.Response(200, json={"result": {"structuredContent": payload}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as c:
        _, rows = await read_eno(c, None)
    return rows[0]


def budget_finding(row):
    doc = {"items": {"budget.max": preference(5000000, cost_scope="RENT_ONLY")}}
    return assess_leads([row], doc, None)[0].criteria_findings[0]


@pytest.mark.parametrize(
    "title,body",
    [
        (
            "Căn hộ có gác – Giá 4,2 triệu/tháng, ban công",
            "Tiện nghi đầy đủ\n- Giá thuê: 4.200.000 VNĐ/tháng.\n- Điện: 4.500đ/kWh.\n- Phí quản lý: 150.000đ/phòng/tháng.\n- Phí xe: 80.000đ/xe/tháng.",
        ),
        (
            "Studio",
            "4.200.000Đ/THÁNG\nTiện nghi\n💰 Giá thuê: 4.200.000đ/tháng\nGiảm 10% tiền cọc.",
        ),
        (
            "Apartment",
            "Not included: management fee (190,000 VND/person/month).\nPrice\n- Rent: 4,200,000 đ a month",
        ),
    ],
)
async def test_separate_labeled_rent_and_extra_costs(title, body):
    r = await read_one(body, title)
    assert r.evidence == "MONTHLY_MENTION"
    finding = budget_finding(r)
    assert finding.status == "PASS" and finding.excerpt and finding.excerpt in body
    assert "description" in finding.locator


async def test_monthly_publication_is_visible_without_claiming_whole_unit():
    r = await read_one("Duplex 24 m², second floor. Viewings by appointment.")
    assert r.published_monthly_vnd == 4200000 and r.detail_price_quote is None
    assert budget_finding(r).status == "UNKNOWN"
    assert budget_finding(r).reason == "RENT_BASIS"


@pytest.mark.parametrize(
    "change",
    [
        {"price": 3900000},
        {"price_unit": "VND/day"},
        {"id": "another"},
        {"subcategory": "room-rental"},
        {"url": "https://eno.vn/listings/other"},
        {"city": "Other City"},
    ],
)
async def test_changed_publication_cannot_confirm_rent(change):
    row = await read_one("Giá thuê: 4,2 triệu/tháng", **change)
    assert not getattr(row, "published_monthly_vnd", None)
    assert budget_finding(row).status != "PASS"


@pytest.mark.parametrize(
    "other",
    [
        "Giá thuê: 4,2 triệu/tháng/người",
        "Mỗi người trả 4,2 triệu/tháng",
        "4,2 triệu/tháng chỉ áp dụng tuần đầu",
        "Từ 4,2 triệu/tháng",
        "Giá thuê: 8 triệu/tháng",
        "Giá thuê khác: 6 triệu/tháng",
    ],
)
async def test_positive_rent_line_does_not_erase_conflicting_scope(other):
    r = await read_one("💰 Giá thuê: 4,2 triệu/tháng\n" + other)
    assert budget_finding(r).status != "PASS"


def choice(order):
    return {
        "field": "property_type",
        "op": "SET",
        "value": ["ROOM", "APARTMENT"],
        "option_order": order,
    }


@pytest.mark.parametrize(
    "patch",
    [
        dict(choice(["ROOM", "ROOM"])),
        choice(["HOUSE"]),
        {**choice(["ROOM"]), "op": "CLEAR", "value": None},
        {"field": "budget.max", "op": "SET", "value": 3000000, "option_order": ["APARTMENT"]},
    ],
)
def test_invalid_order_cannot_overwrite_fields(patch):
    with pytest.raises(ValidationError):
        Operation.model_validate(patch)


def test_order_round_trip_and_clear_without_changing_selection(clients):
    client, _, engine = clients
    sid = create_conversation(client, "ordering")["search_id"]

    def write(order, version):
        body = {
            "scope": "CURRENT_SEARCH",
            "operation_id": str(uuid4()),
            "expected_versions": {"persistent": 0, "current_search": version},
            "operations": [choice(order)],
        }

        def send():
            return client.patch("/v1/preferences", params={"search_id": sid}, json=body)

        r = send()
        assert r.status_code == 200, r.text
        assert send().json() == r.json()
        return r.json()["committed_changes"][0]["new"]

    first = write(["APARTMENT", "ROOM"], 0)
    assert first["option_order"] == ["APARTMENT", "ROOM"]
    assert write(["ROOM", "APARTMENT"], 1)["value"] == first["value"]
    assert not write(None, 2).get("option_order")
    with Session(engine) as db:
        assert len(db.scalars(select(Outbox).where(Outbox.kind == "PRIORITY_FEEDBACK")).all()) == 3


@pytest.mark.parametrize("engine", ["baseline", "round_robin", "adaptive"])
@pytest.mark.parametrize("strength", ["HARD", "SOFT", None])
def test_preferred_alternative_survives_gemini_and_ranking(engine, strength):
    order = ["APARTMENT", "ROOM"]
    patch = GeminiTurnPatch.model_validate(
        {
            "criteria": [
                dict(
                    choice(order),
                    basis="STATED",
                    strength=strength,
                    evidence_text="Ưu tiên căn hộ, trọ cũng được",
                )
            ]
        }
    )
    op = patch.stated_batches()[0]["operations"][0]
    assert op["option_order"] == order
    doc = {
        "items": {
            "property_type": preference(op["value"], strength, option_order=op["option_order"])
        }
    }
    assert (
        profile_data({"versions": {}, "profile": doc})["items"]["property_type"]["option_order"]
        == order
    )
    s = Search(None, "", doc, engine, None, None)
    for i, kind in enumerate(["ROOM"] * 5 + ["APARTMENT", "HOUSE"]):
        row = Lead(
            title=kind,
            url=f"https://example.org/{i}",
            price_quote="3 triệu/tháng",
            rent_vnd=3000000 + i,
            published_property_type=kind,
            property_type_locator="listing.type",
            evidence="MONTHLY_MENTION",
            source="unit",
        )
        s.rows[row.url] = row
    result = s.snapshot()[0]["leads"]
    assert result[0].title == "APARTMENT"
    assert [r.title for r in result[1:]] == ["ROOM"] * 4
    assert all(not r.criteria_gaps for r in result)
    doc["items"]["property_type"]["option_order"] = list(reversed(order))
    assert s.snapshot()[0]["leads"][0].title == "ROOM"
    doc["items"]["property_type"].pop("option_order")
    assert (
        shortlists(assess_leads(list(s.rows.values()), doc, None), citywide=False, min_m2=None)[0][
            0
        ].title
        == "ROOM"
    )


@pytest.mark.parametrize("engine", ["baseline", "round_robin", "adaptive"])
async def test_qualified_area_keeps_city_boundary_and_does_not_spend_reads_on_sibling_district(
    monkeypatch, engine
):
    client = httpx.AsyncClient
    area = "Quận 3, Thành phố Hồ Chí Minh"
    sent = []
    data = {
        str(i): {
            "id": str(i),
            "title": "Duplex",
            "url": f"https://eno.vn/listings/{i}",
            "price_unit": "VND/month",
            "status": "active",
            "price": 4200000,
            "listing_type": "rent",
            "subcategory": "apartment-rental",
            "city": city,
            "district": district,
            "description": "4,2 triệu/tháng",
        }
        for i, (city, district) in enumerate(
            [("Hồ Chí Minh", "Quận 3"), ("Hồ Chí Minh", "Quận 30"), ("Hà Nội", "Quận 3")]
        )
    }

    def respond(req):
        p = json.loads(req.content)["params"]
        sent.append(p["arguments"])
        payload = (
            {"listings": list(data.values())}
            if p["name"] == "search_listings"
            else {"listing": data[p["arguments"]["id"]]}
        )
        return httpx.Response(200, json={"result": {"structuredContent": payload}})

    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(respond))
    )
    from app.research_pilot import discover

    result = await discover(
        None, area, document={"items": {"location.area": preference(area)}}, engine=engine
    )
    assert sent[0]["province"] == "Quận 3"
    assert sent[1:] == [{"id": "0"}]
    assert [r.publication_id for r in result["leads"]] == ["0"]


async def test_price_provenance_does_not_quote_same_amount_fee_or_headline():
    row = await read_one("Phí: 4200k/tháng.\n💰 Giá thuê: 4.200.000đ/tháng")
    assert budget_finding(row).excerpt == "4.200.000đ/tháng"


@pytest.mark.parametrize(
    "extra", ["Hỗ trợ: 3 triệu/tháng", "Phí: 250k/tháng + 8 triệu/tháng", "4,2 triệu/người"]
)
async def test_uncertain_monetary_prose_blocks_positive_hard_verdict(extra):
    row = await read_one("Giá thuê: 4,2 triệu/tháng\n" + extra)
    assert budget_finding(row).status != "PASS"


@pytest.mark.parametrize("engine", ["baseline", "round_robin", "adaptive"])
@pytest.mark.parametrize("order", [["ROOM", "APARTMENT"], ["APARTMENT", "ROOM"], []])
async def test_preferred_kind_has_a_discovery_path_outside_first_page(monkeypatch, engine, order):
    from app.research_pilot import discover

    client = httpx.AsyncClient
    kinds = {"ROOM": "room-rental", "APARTMENT": "apartment-rental"}
    listings = {
        code: {
            "id": code,
            "title": code,
            "url": f"https://eno.vn/listings/{code}",
            "price_unit": "VND/month",
            "status": "active",
            "price": 4200000,
            "listing_type": "rent",
            "subcategory": kind,
            "city": "Hồ Chí Minh",
            "district": "Quận 3",
            "description": "Giá thuê: 4,2 triệu/tháng",
        }
        for code, kind in kinds.items()
    }
    searches, details = [], []

    def respond(req):
        p = json.loads(req.content)["params"]
        args = p["arguments"]
        if p["name"] == "search_listings":
            searches.append(args.get("subcategory"))
            rows = [
                r
                for r in listings.values()
                if r["subcategory"] == args.get("subcategory", "apartment-rental")
            ]
            payload = {"listings": rows}
        else:
            details.append(args["id"])
            payload = {"listing": listings[args["id"]]}
        return httpx.Response(200, json={"result": {"structuredContent": payload}})

    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(respond))
    )
    item = preference(list(kinds), "SOFT", option_order=order or None)
    result = await discover(
        None, "Hồ Chí Minh", document={"items": {"property_type": item}}, engine=engine
    )
    assert searches == ([kinds[order[0]], None] if order else [None])
    assert len(details) == len(set(details))
    assert [r.publication_id for r in result["leads"]] == (
        ["ROOM", "APARTMENT"] if order and order[0] == "ROOM" else ["APARTMENT"]
    )
