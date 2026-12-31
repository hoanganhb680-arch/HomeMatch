"""User-initiated place and route lookups for journey estimates."""

import asyncio
import json
import os
from math import asin, cos, radians, sin, sqrt
from sys import float_info
from time import monotonic
from typing import Any, Literal

import httpx
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from .domain import InputModel

COSTING = {"WALK": "pedestrian", "BICYCLE": "bicycle", "MOTORBIKE": "motorcycle", "CAR": "auto"}


def photon_url() -> str:
    return os.getenv("F02_PHOTON_URL", "https://photon.komoot.io").rstrip("/")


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


class IsochroneQuery(InputModel):
    origin: Point
    mode: TravelMode = "MOTORBIKE"
    contours_minutes: list[int] = Field(
        default_factory=lambda: [10, 15], min_length=1, max_length=3
    )


class IsochroneResponse(BaseModel):
    mode: TravelMode
    origin: Point
    contours_minutes: list[int]
    features: list[dict[str, Any]]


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


def _valid_ring(ring: Any) -> bool:
    if not isinstance(ring, list) or len(ring) < 4:
        return False
    for pair in ring:
        if not isinstance(pair, list) or len(pair) < 2:
            return False
        lon, lat = pair[0], pair[1]
        if type(lon) not in (int, float) or type(lat) not in (int, float):
            return False
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            return False
    return True


async def measure_isochrone(client: httpx.AsyncClient, body: IsochroneQuery) -> IsochroneResponse:
    minutes = sorted({m for m in body.contours_minutes if type(m) is int and 1 <= m <= 45})
    if not minutes:
        raise HTTPException(422, "Thời gian đa giác phải nằm trong khoảng 1–45 phút.")
    params = {
        "locations": [body.origin.model_dump()],
        "costing": COSTING[body.mode],
        "contours": [{"time": m} for m in minutes],
        "polygons": True,
        "denoise": 0.4,
        "generalize": 120,
    }
    url = valhalla_url()
    res = await client.get(
        url + "/isochrone",
        params={"json": json.dumps(params, separators=(",", ":"))},
    )
    if res.status_code in (400, 404, 422):
        raise HTTPException(422, "Không dựng được vùng di chuyển tại vị trí này.")
    res.raise_for_status()
    payload = res.json()
    raw_features = payload.get("features")
    if not isinstance(raw_features, list):
        raise TypeError("missing isochrone features")
    features: list[dict[str, Any]] = []
    for item in raw_features:
        if not isinstance(item, dict):
            continue
        geom = item.get("geometry")
        props = item.get("properties") if isinstance(item.get("properties"), dict) else {}
        if not isinstance(geom, dict):
            continue
        gtype = geom.get("type")
        coords = geom.get("coordinates")
        is_polygon = (
            gtype == "Polygon"
            and isinstance(coords, list)
            and bool(coords)
            and all(_valid_ring(r) for r in coords)
        )
        is_multi = (
            gtype == "MultiPolygon"
            and isinstance(coords, list)
            and bool(coords)
            and all(
                isinstance(poly, list) and bool(poly) and all(_valid_ring(r) for r in poly)
                for poly in coords
            )
        )
        if is_polygon or is_multi:
            features.append(
                {
                    "type": "Feature",
                    "properties": {"contour": props.get("contour")},
                    "geometry": geom,
                }
            )
    if not features:
        raise ValueError("empty isochrone geometry")
    return IsochroneResponse(
        mode=body.mode,
        origin=body.origin,
        contours_minutes=minutes,
        features=features,
    )


def mount_geo(app: FastAPI, principal, settings=None):
    from .rate_limit import SharedJsonCache

    # Local or Valkey-backed shared cache. No bulk lookups, background traffic or location logs.
    next_allowed: dict[str, float] = {}
    isochrone_cache = SharedJsonCache(
        namespace="isochrone",
        ttl_seconds=300.0,
        max_local_entries=128,
        redis_url=getattr(settings, "redis_url", None) if settings is not None else None,
    )
    app.state.isochrone_cache = isochrone_cache

    async def run(provider, fn, body):
        now = monotonic()
        slot = max(now, next_allowed.get(provider, 0))
        if slot - now > 2:
            raise HTTPException(429, "Dịch vụ bản đồ đang bận. Vui lòng thử lại.")
        next_allowed[provider] = slot + 1
        if slot > now:
            await asyncio.sleep(slot - now)
        headers = {"User-Agent": "HomeMatch-local/1.0", "X-Client-Id": "homematch-local-research"}
        from .outbound_http import extract_host, safe_async_client

        allowed_hosts = frozenset(
            host
            for host in (
                extract_host(photon_url()),
                extract_host(valhalla_url()),
                extract_host(os.getenv("F02_LOCAL_MATRIX_URL")),
            )
            if host
        )
        allow_loopback = provider == "local_matrix" and bool(os.getenv("F02_LOCAL_MATRIX_URL"))
        try:
            async with safe_async_client(
                timeout=10,
                headers=headers,
                allowed_hosts=allowed_hosts or None,
                allow_loopback=allow_loopback,
            ) as client:
                return await fn(client, body)
        except HTTPException:
            raise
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

    @app.post(
        "/v1/research/map/isochrone",
        response_model=IsochroneResponse,
        dependencies=[Depends(principal)],
    )
    async def isochrone(body: IsochroneQuery):
        minutes = tuple(
            sorted({m for m in body.contours_minutes if type(m) is int and 1 <= m <= 45})
        )
        if not minutes:
            raise HTTPException(422, "Thời gian đa giác phải nằm trong khoảng 1–45 phút.")
        key = (
            f"{round(body.origin.lat, 3)}:{round(body.origin.lon, 3)}:"
            f"{body.mode}:{','.join(str(m) for m in minutes)}"
        )
        cached = isochrone_cache.get(key)
        if cached is not None:
            return IsochroneResponse.model_validate(cached)
        result = await run("valhalla_isochrone", measure_isochrone, body)
        isochrone_cache.set(key, result.model_dump(mode="json"))
        return result
