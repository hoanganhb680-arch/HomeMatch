"""User-initiated place and route lookups for journey estimates."""

import asyncio
import json
import os
from math import asin, cos, radians, sin, sqrt
from sys import float_info
from time import monotonic
from typing import Literal

import httpx
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from .domain import InputModel

COSTING = {"WALK": "pedestrian", "BICYCLE": "bicycle", "MOTORBIKE": "motorcycle", "CAR": "auto"}


def valhalla_url() -> str:
    return os.getenv("F02_VALHALLA_URL", "https://valhalla1.openstreetmap.de").rstrip("/")


class Point(InputModel):
    lat: float = Field(strict=True, ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(strict=True, ge=-180, le=180, allow_inf_nan=False)


class PlaceQuery(InputModel):
    query: str = Field(min_length=2, max_length=320)


class Place(Point):
    label: str
    kind: str


class PlaceHit(Place):
    name: str | None = None
    city: str | None = None
    country_code: str | None = None


TravelMode = Literal["WALK", "BICYCLE", "MOTORBIKE", "CAR"]


class RouteQuery(InputModel):
    origin: Point
    destination: Point
    mode: TravelMode


class Journey(BaseModel):
    km: float = Field(ge=0, allow_inf_nan=False)
    seconds: float = Field(ge=0, allow_inf_nan=False)
    path: list[tuple[float, float]]
    origin_offset_m: int
    destination_offset_m: int


async def lookup_places(client: httpx.AsyncClient, body: PlaceQuery) -> list[PlaceHit]:
    url = os.getenv("F02_PHOTON_URL", "https://photon.komoot.io").rstrip("/")
    response = await client.get(
        url + "/api/",
        headers={"User-Agent": "HomeMatch/1.0 (+https://github.com/hoanganhb680-arch/HomeMatch)"},
        params={
            "q": body.query,
            "limit": 5,
        },
    )
    response.raise_for_status()
    places = []
    for feature in response.json()["features"]:
        if not isinstance(feature, dict):
            continue
        props, geometry = feature.get("properties"), feature.get("geometry")
        if (
            not isinstance(props, dict)
            or not isinstance(geometry, dict)
            or geometry.get("type") != "Point"
        ):
            continue
        coordinates = geometry.get("coordinates")
        if (
            not isinstance(coordinates, list)
            or len(coordinates) != 2
            or any(type(c) not in (float, int) for c in coordinates)
        ):
            continue
        if any(
            props.get(k) is not None and not isinstance(props[k], str)
            for k in ("name", "city", "countrycode", "type")
        ):
            continue
        lon, lat = coordinates
        street = " ".join(str(props.get(k) or "") for k in ("housenumber", "street")).strip()
        parts = [
            props.get("name"),
            street,
            props.get("district"),
            props.get("city"),
            props.get("country"),
        ]
        label = ", ".join(dict.fromkeys(part for part in parts if isinstance(part, str) and part))
        if label and -180 <= lon <= 180 and -90 <= lat <= 90:
            places.append(
                PlaceHit(
                    lat=lat,
                    lon=lon,
                    label=label,
                    kind=props.get("type") or "other",
                    name=props.get("name"),
                    city=props.get("city"),
                    country_code=props.get("countrycode"),
                )
            )
    return places


def decode_shape(shape: str) -> list[tuple[float, float]]:
    """Valhalla native trip.legs[].shape uses encoded polyline with 6 decimal places."""
    values = []
    number = shift = 0
    for char in shape:
        digit = ord(char) - 63
        if not 0 <= digit <= 63 or shift > 30:
            raise ValueError("invalid shape")
        number |= (digit & 31) << shift
        if digit >= 32:
            shift += 5
        else:
            values.append(~(number >> 1) if number & 1 else number >> 1)
            number = shift = 0
    if shift or len(values) < 4 or len(values) % 2:
        raise ValueError("incomplete shape")
    lat = lon = 0
    path = []
    for dlat, dlon in zip(values[::2], values[1::2], strict=True):
        lat += dlat
        lon += dlon
        if abs(lat) > 90_000_000 or abs(lon) > 180_000_000:
            raise ValueError("invalid coordinate")
        path.append((lat / 1e6, lon / 1e6))
    return path


def offset_metres(point: Point, road: tuple[float, float]) -> int:
    lat, lon = map(radians, road)
    start = radians(point.lat)
    a = (
        sin((lat - start) / 2) ** 2
        + cos(start) * cos(lat) * sin((lon - radians(point.lon)) / 2) ** 2
    )
    return round(12_742_000 * asin(sqrt(min(1, a))))


def validate_travel(distance, seconds, *, same_point: bool) -> None:
    """A zero-cost path is valid only for identical endpoints."""
    if not all(type(v) in (int, float) and 0 <= v <= float_info.max for v in (distance, seconds)):
        raise ValueError("invalid travel estimate")
    if (not distance or not seconds) and not (same_point and distance == seconds == 0):
        raise ValueError("inconsistent zero-cost route")


async def measure_route(client: httpx.AsyncClient, body: RouteQuery) -> Journey:
    params = {
        "locations": [body.origin.model_dump(), body.destination.model_dump()],
        "costing": COSTING[body.mode],
        "units": "kilometers",
        "shape_format": "polyline6",
        "directions_type": "none",
    }
    url = valhalla_url()
    res = await client.get(
        url + "/route", params={"json": json.dumps(params, separators=(",", ":"))}
    )
    if res.status_code in (400, 404) and res.json().get("error_code") in (171, 170, 442, 443):
        raise HTTPException(422, "Không tìm được đường nối hai điểm bằng phương tiện này.")
    res.raise_for_status()
    trip = res.json()["trip"]
    if (
        type(trip["status"]) is not int
        or trip["status"] != 0
        or trip["units"] != "kilometers"
        or len(trip["legs"]) != 1
    ):
        raise ValueError("unexpected itinerary")
    summary = trip["summary"]
    validate_travel(summary["length"], summary["time"], same_point=body.origin == body.destination)
    path = decode_shape(trip["legs"][0]["shape"])
    start = offset_metres(body.origin, path[0])
    end = offset_metres(body.destination, path[-1])
    if start > offset_metres(body.origin, path[-1]) and end > offset_metres(
        body.destination, path[0]
    ):
        raise ValueError("reversed route geometry")
    return Journey(
        km=trip["summary"]["length"],
        seconds=trip["summary"]["time"],
        path=path,
        origin_offset_m=start,
        destination_offset_m=end,
    )


def mount_geo(app: FastAPI, principal):
    # Local single-process deployment. No bulk lookups, background traffic or location logs.
    next_allowed: dict[str, float] = {}

    async def run(provider, fn, body):
        now = monotonic()
        slot = max(now, next_allowed.get(provider, 0))
        if slot - now > 2:
            raise HTTPException(429, "Dịch vụ bản đồ đang bận. Vui lòng thử lại.")
        next_allowed[provider] = slot + 1
        if slot > now:
            await asyncio.sleep(slot - now)
        headers = {"User-Agent": "HomeMatch-local/1.0", "X-Client-Id": "homematch-local-research"}
        try:
            async with httpx.AsyncClient(timeout=10, headers=headers, trust_env=False) as client:
                return await fn(client, body)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError, AttributeError):
            raise HTTPException(503, "Dịch vụ bản đồ chưa phản hồi hợp lệ. Hãy thử lại.") from None

    from .research_matrix import MatrixRequest, measure_many

    @app.post("/v1/research/map/matrix", dependencies=[Depends(principal)])
    async def matrix(body: MatrixRequest):
        return await run("local_matrix", measure_many, body)

    @app.post(
        "/v1/research/map/places", response_model=list[Place], dependencies=[Depends(principal)]
    )
    async def places(body: PlaceQuery):
        return await run("photon", lookup_places, body)

    @app.post("/v1/research/map/route", response_model=Journey, dependencies=[Depends(principal)])
    async def route(body: RouteQuery):
        return await run("valhalla", measure_route, body)
