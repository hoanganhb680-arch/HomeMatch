import json
from uuid import uuid4

import httpx

from app.research_identity import consolidate
from app.research_region import discovery_areas
from app.research_unit_feed import inventory_rows


def test_workspace_inventory_requires_unit_rent_and_preserves_two_rooms_in_one_ad():
    listing, a, b = (str(uuid4()) for _ in range(3))

    def unit(unit_id, price, **extra):
        return {
            "id": unit_id,
            "availability": "VACANT",
            "rentPrice": price,
            "billingCycle": "MONTH",
            **extra,
        }

    ad = {
        "id": listing,
        "province": "Hà Nội",
        "address": "A",
        "units": [
            unit(a, 3100000),
            unit(a, 3100000),
            unit(b, 4700000),
            unit(str(uuid4()), 150000, billingCycle="DAY"),
            unit(str(uuid4()), 3000000, availability="OCCUPIED"),
        ],
    }
    rows = consolidate(inventory_rows(ad, "owner", "https://example.org/{listing_id}", listing))
    assert {r.physical_unit.unit_id for r in rows} == {a, b}
    assert len({r.url for r in rows}) == 2 and all(not r.possible_duplicate_urls for r in rows)
    assert [r.rent_vnd for r in rows] == [3100000, 4700000]
    assert inventory_rows(ad, "owner", "https://example.org/{listing_id}", b) == []


async def test_inbound_contour_only_for_unambiguous_destination(monkeypatch):
    import app.research_region as region

    monkeypatch.setattr(
        region, "locality_samples", lambda: {"Inside": [[105.8, 21]], "Outside": [[106, 21]]}
    )
    place = {
        "properties": {"countrycode": "VN", "name": "Campus"},
        "geometry": {"type": "Point", "coordinates": [105.8, 21]},
    }
    places = [place, place]
    contours = []

    def respond(request):
        if request.url.path == "/api/":
            return httpx.Response(200, json={"features": places})
        contours.append(json.loads(request.url.params["json"]))
        ring = [[105.7, 20.9], [105.9, 20.9], [105.9, 21.1], [105.7, 21.1], [105.7, 20.9]]
        return httpx.Response(
            200, json={"features": [{"geometry": {"type": "Polygon", "coordinates": [ring]}}]}
        )

    doc = {
        "items": {
            k: {"state": "KNOWN", "value": v}
            for k, v in [
                ("location.anchor", "Campus"),
                ("commute.mode", ["WALK"]),
                ("commute.max", 18),
            ]
        }
    }
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        assert await discovery_areas(client, doc) == [] and not contours
        places.pop()
        assert await discovery_areas(client, doc) == ["inside"]
        assert contours[0]["reverse"] and contours[0]["costing"] == "pedestrian"


def test_unit_disputes_are_checked_before_vacancy_filter_or_url_dedup():
    listing, a, b = (str(uuid4()) for _ in range(3))
    unit = {
        "id": a,
        "availability": "VACANT",
        "billingCycle": "MONTH",
        "rentPrice": 3400000,
        "area": 22,
    }
    for delta in (
        {"availability": "OCCUPIED"},
        {"rentPrice": 4800000},
        {"area": 12},
        {"billingCycle": "QUARTER"},
    ):
        twins = [unit, unit | delta | {"id": a.upper()}]
        for order in (twins, twins[::-1]):
            ad = {"id": listing, "units": [*order, unit | {"id": b}, unit | {"id": b}]}
            rows = inventory_rows(ad, "owner", "https://example.org/{listing_id}", listing)
            assert [r.physical_unit.unit_id for r in rows] == [b]
