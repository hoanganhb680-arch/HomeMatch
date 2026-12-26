"""Bounded interactive travel comparison. No third-party demo traffic or ranking."""

import asyncio
import os
import time
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from pydantic import Field

from .domain import InputModel
from .research_geo import COSTING, Point, TravelMode, validate_travel
from .research_runtime import JOURNAL_RESERVE_SECONDS


class MatrixRequest(InputModel):
    origins: list[Point] = Field(min_length=1, max_length=20)
    destination: Point
    mode: TravelMode


def local_endpoint(variable, service):
    raw = os.getenv(variable, "").rstrip("/")
    try:
        parsed = urlsplit(raw)
        if (
            parsed.scheme in {"http", "https"}
            and parsed.hostname
            in {"127.0.0.1", "::1", "localhost", "host.docker.internal", service}
            and parsed.port != 0
            and parsed.username is None
            and not parsed.query
            and not parsed.fragment
        ):
            return raw
    except ValueError:
        return None
    return None


def matrix_endpoint():
    url = local_endpoint("F02_LOCAL_MATRIX_URL", "valhalla")
    return url + "/sources_to_targets" if url else None


async def measure_many(client: httpx.AsyncClient, body: MatrixRequest):
    endpoint = matrix_endpoint()
    if not endpoint:
        raise HTTPException(503, "Chưa cấu hình máy tính tuyến cục bộ.")
    coords = [(p.lat, p.lon) for p in body.origins]
    unique = list(dict.fromkeys(coords))
    response = await client.post(
        endpoint,
        headers={},
        json={
            "sources": [{"lat": lat, "lon": lon} for lat, lon in unique],
            "targets": [body.destination.model_dump()],
            "costing": COSTING[body.mode],
            "units": "kilometers",
        },
    )
    response.raise_for_status()
    data = response.json()
    rows = data["sources_to_targets"]
    if data.get("units") != "kilometers" or not isinstance(rows, list) or len(rows) != len(unique):
        raise ValueError("unexpected matrix")
    results = {}
    for i, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != 1 or not isinstance(row[0], dict):
            raise ValueError("invalid matrix cell")
        cell = row[0]
        if (
            any(type(cell.get(k)) is not int for k in ("from_index", "to_index"))
            or cell["from_index"] != i
            or cell["to_index"] != 0
        ):
            raise ValueError("misbound origin")
        dist, secs = cell["distance"], cell["time"]
        if dist is None and secs is None:
            results[unique[i]] = None
        else:
            validate_travel(
                dist, secs, same_point=unique[i] == (body.destination.lat, body.destination.lon)
            )
            results[unique[i]] = {"seconds": secs, "km": dist}
    return [results[key] for key in coords]


async def enrich_commutes(reads, document, report):
    """Spend only remaining discovery slots. Geocoding and routing must both be local."""
    from .research_plan import known_value

    items = document["items"]
    anchor = known_value(items, "location.anchor")
    modes = known_value(items, "commute.mode") or []
    if not anchor or len(modes) != 1 or modes[0] not in COSTING:
        return
    deadline = getattr(reads.hooks, "read_deadline", None)
    seconds = None if deadline is None else deadline - time.time() - JOURNAL_RESERVE_SECONDS
    if seconds is not None and seconds <= 0:
        report["decision"]["journey"] = "BUDGET"
        return
    try:
        async with asyncio.timeout(seconds):
            await _enrich(reads, anchor, known_value(items, "location.area"), modes[0], report)
    except TimeoutError:
        report["decision"]["journey"] = "BUDGET"


async def _enrich(reads, anchor, area, mode, report):
    from .publisher_locality import area_key, region_key, region_name, split_area
    from .research_geo import PlaceQuery, lookup_places

    decision = report["decision"]
    decision["journey"] = "NOT_CONFIGURED"
    if not matrix_endpoint() or not local_endpoint("F02_PHOTON_URL", "photon"):
        return
    if reads.remaining["discovery"] < 2:
        decision["journey"] = "BUDGET"
        return
    pinned = [r for r in report["leads"] if r.published_point and not r.conflicting_fields]
    if not pinned:
        decision["journey"] = "NO_PINS"
        return
    try:
        places = await lookup_places(reads, PlaceQuery(query=anchor))
        _, city = split_area(area)
        # A publisher's registered region is geographic evidence even when
        # the renter named only an anchor. Never infer a city from the query text alone.
        registered = {region_name(row.published_region) for row in pinned}
        if not city and len(registered) == 1:
            city = next(iter(registered))
        anchor_key = area_key(anchor)
        exact = [
            p
            for p in places
            if anchor_key
            and area_key(p.name or "") == anchor_key
            and (
                not city
                or (
                    (not p.country_code or p.country_code.upper() == "VN")
                    and region_key(p.city) == region_key(city)
                )
            )
        ]
        if len(exact) != 1:
            decision["journey"] = "AMBIGUOUS"
            return
        destination = Point(lat=exact[0].lat, lon=exact[0].lon)
        estimates = await measure_many(
            reads,
            MatrixRequest(
                origins=[r.published_point for r in pinned], destination=destination, mode=mode
            ),
        )
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        decision["journey"] = "UNAVAILABLE"
        return
    decision["matrix_cells"] = len({(r.published_point.lat, r.published_point.lon) for r in pinned})
    decision["routes"] = [
        {"key": r.key, "destination": exact[0].label, "mode": mode, **estimate}
        for r, estimate in zip(pinned, estimates, strict=True)
        if estimate
    ]
    decision["journey"] = "ESTIMATE" if decision["routes"] else "NO_ROUTE"
