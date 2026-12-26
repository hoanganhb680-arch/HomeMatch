"""Negative checks at publisher, geocoder and routing boundaries."""

import httpx
import pytest
from pydantic import ValidationError
from test_decision_support import known, unit
from test_research_geo import request

from app.research_geo import PlaceQuery, Point, lookup_places, measure_route
from app.research_matching import assess_leads
from app.research_matrix import MatrixRequest, enrich_commutes, measure_many
from app.research_reads import PublisherReads


@pytest.mark.parametrize("bad", [True, False, "12.3"])
def test_untrusted_coordinate_type(bad):
    with pytest.raises(ValidationError):
        Point(lat=bad, lon=10)


@pytest.mark.parametrize(
    "region,expected", [("Đà Nẵng", "MATCHES_LISTING"), ("Hà Nội", "EXCLUDED")]
)
def test_ward_and_region_must_both_be_respected(region, expected):
    row = unit(published_region=region, published_ward="Phường An Hải", published_district=None)
    doc = {"items": {"location.area": known("Phường An Hải, Đà Nẵng", strength="HARD")}}
    assert assess_leads([row], doc, None, strict_region=True)[0].match_group == expected


async def test_malformed_first_result_does_not_hide_real_place():
    places = [
        {"geometry": {"type": "Point", "coordinates": coords}, "properties": {"name": "School"}}
        for coords in [[102, True], None, [102, 16]]
    ]
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"features": places}))
    ) as client:
        result = await lookup_places(client, PlaceQuery(query="School"))
        assert [(p.lon, p.lat) for p in result] == [(102, 16)]


@pytest.mark.parametrize(
    "area,city,country",
    [("Hà Nội", "Hải Phòng", "VN"), ("Hà Nội", "Hà Nội", "US"), (None, "Other", "US")],
)
async def test_foreign_namesake_does_not_get_a_route(monkeypatch, area, city, country):
    monkeypatch.setenv("F02_LOCAL_MATRIX_URL", "http://valhalla")
    monkeypatch.setenv("F02_PHOTON_URL", "http://photon")
    doc = {
        "items": {
            "location.anchor": known("Central Library"),
            "commute.mode": known(["WALK"]),
        }
    }
    if area:
        doc["items"]["location.area"] = known(area)
    row = unit(published_point={"lat": 21, "lon": 105}, published_region="Hà Nội")
    report = {"decision": {}, "leads": [row]}

    def respond(req):
        if req.url.host == "photon":
            return httpx.Response(
                200,
                json={
                    "features": [
                        {
                            "geometry": {"type": "Point", "coordinates": [106, 20]},
                            "properties": {
                                "name": "Central Library",
                                "city": city,
                                "countrycode": country,
                            },
                        }
                    ]
                },
            )
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        reads = PublisherReads(client, discovery_budget=2, detail_budget=0)
        await enrich_commutes(reads, doc, report)
        assert len(reads.actions) == 1 and report["decision"]["journey"] == "AMBIGUOUS"


async def test_route_geometry_in_the_opposite_direction_is_not_an_estimate():
    route = request()
    swapped = route.model_copy(update={"origin": route.destination, "destination": route.origin})
    data = {
        "trip": {
            "status": 0,
            "units": "kilometers",
            "summary": {"length": 0.605, "time": 481.21},
            "legs": [{"shape": "ikhag@}n`zhEfB_FnXgu@"}],
        }
    }
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json=data))
    ) as client:
        with pytest.raises(ValueError):
            await measure_route(client, swapped)


@pytest.mark.parametrize(
    "patch",
    [
        {"time": 10**400},
        {"from_index": False},
        {"to_index": 0.0},
        {"distance": None},
        {"time": 0, "distance": 0},
    ],
)
async def test_invalid_matrix_cells_are_not_valid_journeys(monkeypatch, patch):
    monkeypatch.setenv("F02_LOCAL_MATRIX_URL", "http://valhalla")
    r = request()
    body = MatrixRequest(origins=[r.origin], destination=r.destination, mode=r.mode)
    data = {
        "units": "kilometers",
        "sources_to_targets": [
            [{"from_index": 0, "to_index": 0, "distance": 0.6, "time": 481, **patch}]
        ],
    }
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json=data))
    ) as client:
        with pytest.raises(ValueError):
            await measure_many(client, body)


async def test_hidden_inventory_cannot_trigger_a_journey_for_a_pinless_shortlist(monkeypatch):
    monkeypatch.setenv("F02_LOCAL_MATRIX_URL", "http://valhalla")
    monkeypatch.setenv("F02_PHOTON_URL", "http://photon")
    doc = {"items": {"location.anchor": known("City Library"), "commute.mode": known(["WALK"])}}
    visible = unit(published_point=None)
    hidden = unit("unlisted", published_point={"lat": 17.2, "lon": 101.4})
    report = {"decision": {}, "leads": [visible], "uncertain": [hidden]}
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(503))
    ) as client:
        reads = PublisherReads(client, discovery_budget=2, detail_budget=0)
        await enrich_commutes(reads, doc, report)
        assert not reads.actions and report["decision"]["journey"] == "NO_PINS"
