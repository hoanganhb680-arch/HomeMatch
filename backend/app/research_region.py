"""Use inbound contours only for source discovery, with a broad branch kept by the caller."""

import itertools
import json
import os
from functools import lru_cache
from pathlib import Path

from .publisher_locality import area_key
from .research_geo import COSTING, PlaceQuery, lookup_places


def inside_ring(point, ring):
    x, y = point
    inside = False
    for (x1, y1), (x2, y2) in itertools.pairwise(ring):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


@lru_cache(maxsize=1)
def locality_samples():
    return json.loads(Path(__file__).with_name("hanoi_discovery_points.json").read_text("utf-8"))[
        "localities"
    ]


async def discovery_areas(reads, document):
    def known(field):
        item = document["items"].get(field, {})
        return item.get("value") if item.get("state") == "KNOWN" else None

    anchor = known("location.anchor")
    modes = known("commute.mode") or []
    minutes = known("commute.max") or known("commute.target")
    if not anchor or len(modes) != 1 or modes[0] not in COSTING or not minutes:
        return []
    places = await lookup_places(reads, PlaceQuery(query=anchor))
    if len(places) != 1:
        return []
    place = places[0]
    params = {
        "locations": [{"lat": place.lat, "lon": place.lon}],
        "reverse": True,
        "costing": COSTING[modes[0]],
        "contours": [{"time": minutes}],
        "polygons": True,
    }
    endpoint = os.getenv("F02_VALHALLA_URL", "https://valhalla1.openstreetmap.de").rstrip("/")
    response = await reads.get(endpoint + "/isochrone", params={"json": json.dumps(params)})
    response.raise_for_status()
    polygons = []
    for feature in response.json()["features"]:
        geom = feature["geometry"]
        if geom["type"] == "Polygon":
            polygons.append(geom["coordinates"])
        elif geom["type"] == "MultiPolygon":
            polygons.extend(geom["coordinates"])
    hits = []
    for name, points in locality_samples().items():
        count = sum(
            any(
                p and inside_ring(point, p[0]) and not any(inside_ring(point, h) for h in p[1:])
                for p in polygons
            )
            for point in points
        )
        if count:
            hits.append((-count, area_key(name)))
    return [name for _, name in sorted(hits)[:3]]
