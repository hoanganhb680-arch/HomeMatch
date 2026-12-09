"""Build the offline preview basemap from an OpenStreetMap Overpass JSON extract."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from shapely.geometry import LineString, Polygon, box
from shapely.ops import linemerge

WEST, SOUTH, EAST, NORTH = 105.724, 20.967, 105.892, 21.094
REGION = box(WEST, SOUTH, EAST, NORTH)
ROADS = ("tertiary", "secondary", "primary", "trunk", "motorway")
AREA_QUERY = f"""[out:json][timeout:20][bbox:{SOUTH},{WEST},{NORTH},{EAST}];
(
  way["highway"~"^({"|".join(reversed(ROADS))})$"];
  way["waterway"~"^(river|canal)$"];
  way["natural"="water"]["name"];
  way["leisure"="park"]["name"];
  node["place"~"^(city|town|suburb)$"]["name"];
);
out geom;"""


def coordinates(points):
    return [[round(lon, 5), round(lat, 5)] for lon, lat in points]


def parts(geometry, kind):
    if geometry.geom_type == kind:
        yield geometry
    elif hasattr(geometry, "geoms"):
        for shape in geometry.geoms:
            yield from parts(shape, kind)


def feature(layer, kind, coords, name=None):
    properties = {"layer": layer}
    if name:
        properties["name"] = name
    return {
        "type": "Feature",
        "geometry": {"type": kind, "coordinates": coords},
        "properties": properties,
    }


def export(raw):
    areas = []
    lines = defaultdict(list)
    labels = []
    for item in raw["elements"]:
        tags = item.get("tags", {})
        name = tags.get("name:vi") or tags.get("name")
        if item["type"] == "node":
            if name and tags.get("place") in {"city", "town", "suburb"}:
                labels.append((tags["place"], name, (item["lon"], item["lat"])))
            continue
        highway = tags.get("highway")
        if highway in ROADS:
            layer = highway
        elif tags.get("waterway") in {"river", "canal"}:
            layer = "river"
        elif tags.get("natural") == "water":
            layer = "water"
        elif tags.get("leisure") == "park":
            layer = "park"
        else:
            continue

        points = [(point["lon"], point["lat"]) for point in item.get("geometry", ())]
        if len(points) < 2:
            continue
        if layer in {"park", "water"}:
            if len(points) < 4 or points[0] != points[-1]:
                continue
            polygon = Polygon(points)
            if not polygon.is_valid or polygon.area < 6e-7:
                continue
            for part in parts(
                polygon.intersection(REGION).simplify(0.000055), "Polygon"
            ):
                areas.append(
                    feature(
                        layer,
                        "Polygon",
                        [
                            coordinates(part.exterior.coords),
                            *(coordinates(ring.coords) for ring in part.interiors),
                        ],
                    )
                )
                if part.area > 4e-5 and name and layer == "water":
                    point = part.representative_point()
                    labels.append(("water", name, (point.x, point.y)))
        else:
            lines[layer].extend(
                parts(LineString(points).intersection(REGION), "LineString")
            )

    output = list(areas)
    for layer in ("river", *ROADS):
        if lines[layer]:
            merged = linemerge(lines[layer]).simplify(0.000065)
            output.append(
                feature(
                    layer,
                    "MultiLineString",
                    [coordinates(part.coords) for part in parts(merged, "LineString")],
                )
            )
    placed = []
    order = ("city", "town", "water", "suburb", "quarter")
    for kind, name, (lon, lat) in sorted(
        labels, key=lambda label: (order.index(label[0]), label[1])
    ):
        if any(
            (other_lon - lon) ** 2 + (other_lat - lat) ** 2 < 0.014**2
            for other_lon, other_lat in placed
        ):
            continue
        placed.append((lon, lat))
        output.append(feature("label", "Point", coordinates([(lon, lat)])[0], name))

    if not lines["primary"] or not any(
        item["properties"]["layer"] == "water" for item in areas
    ):
        raise ValueError("Expected Hanoi roads and water in map extract")
    return {
        "type": "FeatureCollection",
        "bbox": [WEST, SOUTH, EAST, NORTH],
        "source": "© OpenStreetMap contributors",
        "license": "https://www.openstreetmap.org/copyright",
        "snapshot": raw["osm3s"]["timestamp_osm_base"],
        "features": output,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument(
        "--query", action="store_true", help="Print the Overpass QL for this map"
    )
    inputs.add_argument("--input", type=Path, help="The raw Overpass JSON response")
    args = parser.parse_args()
    if args.query:
        print(AREA_QUERY)
        raise SystemExit
    raw = json.loads(args.input.read_text(encoding="utf-8"))
    if raw.get("remark"):
        raise ValueError("Expected a complete Overpass response")
    result = export(raw)
    target = Path(__file__).resolve().parents[1] / "web" / "app" / "hanoi-overview.json"
    target.write_text(
        json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    print(f"{len(result['features'])} map features, {target.stat().st_size} bytes")
