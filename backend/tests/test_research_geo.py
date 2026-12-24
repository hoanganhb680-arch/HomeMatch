import httpx
import pytest
from pydantic import ValidationError

from app.listing_evidence import published_point
from app.research_geo import PlaceQuery, RouteQuery, lookup_places, measure_route


def test_coordinates_belong_to_advertised_unit_and_stay_approximate():
    geo = {"@type": "GeoCoordinates", "latitude": "21.007", "longitude": 105.81}
    assert published_point({"@type": "Room", "geo": geo}).model_dump() == {
        "lat": 21.007,
        "lon": 105.81,
    }
    assert published_point({"@type": "Organization", "geo": geo}) is None
    assert published_point({"@type": "Room", "geo": {**geo, "latitude": True}}) is None
    assert published_point({"@type": "Room", "geo": {**geo, "longitude": "nan"}}) is None


async def test_lookup_preserves_ambiguous_street_and_building():
    def respond(request):
        assert request.url.params["q"] == "Đường A"
        assert "bbox" not in request.url.params
        assert request.headers["User-Agent"].startswith("HomeMatch/")
        features = [
            {
                "geometry": {"type": "Point", "coordinates": [105.82, 21.03]},
                "properties": {"name": "A", "type": kind, "countrycode": cc},
            }
            for kind, cc in [("street", "VN"), ("house", "VN"), ("house", "US")]
        ]
        return httpx.Response(200, json={"features": features})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        places = await lookup_places(client, PlaceQuery(query="Đường A"))
    assert [p.kind for p in places] == ["street", "house", "house"]


def request(mode="WALK"):
    return RouteQuery(
        origin={"lat": 21.0090928, "lon": 105.8250232},
        destination={"lat": 21.0095119, "lon": 105.8290569},
        mode=mode,
    )


async def test_route_uses_network_geometry_and_summary():
    import json

    def respond(req):
        args = json.loads(req.url.params["json"])
        assert args["costing"] == "motorcycle"
        assert args["locations"][0]["lat"] == request().origin.lat
        return httpx.Response(
            200,
            json={
                "trip": {
                    "status": 0,
                    "units": "kilometers",
                    "summary": {"length": 0.605, "time": 481.21},
                    "legs": [{"shape": "ikhag@}n`zhEfB_FnXgu@"}],
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        route = await measure_route(client, request("MOTORBIKE"))
    assert route.km == 0.605 and route.seconds == 481.21
    assert route.path[0] == pytest.approx([21.009093, 105.825023], abs=0.00001)
    assert len(route.path) == 3


@pytest.mark.parametrize("shape", ["", "_", "????_", "?????", "\u0001"])
def test_incomplete_shapes_are_not_displayed_as_network_routes(shape):
    from app.research_geo import decode_shape

    with pytest.raises(ValueError):
        decode_shape(shape)


def test_coordinates_outside_hanoi_work_and_invalid_inputs_cannot_route():
    with pytest.raises(ValidationError):
        request("PUBLIC_TRANSIT")
    route = RouteQuery(
        origin={"lat": 16.05, "lon": 108.2}, destination=request().destination, mode="CAR"
    )
    assert route.origin.lat == 16.05
    with pytest.raises(ValidationError):
        RouteQuery(origin={"lat": 91, "lon": 0}, destination=request().destination, mode="CAR")
