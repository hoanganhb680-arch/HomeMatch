"""Sample P02's actual shortlist before inspecting coordinates. No Google content is persisted."""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.research_geo import (
    PlaceQuery,
    Point,
    RouteQuery,
    lookup_places,
    measure_route,
    offset_metres,
)
from app.research_pilot import discover, form_search_document


async def audit(args):
    destination = Point(lat=args.destination[0], lon=args.destination[1])
    results = []
    async with httpx.AsyncClient(
        timeout=12,
        headers={
            "User-Agent": "HomeMatch-local/1.0",
            "X-Client-Id": "homematch-local-research",
        },
    ) as client:
        for area in args.area:
            doc = form_search_document(
                {"items": {}, "unresolved_notes": []},
                area=area,
                max_rent_vnd=args.ceiling,
            )
            report = await discover(args.ceiling, area, document=doc)
            rows = []
            sampled = 0
            for rank, lead in enumerate(report["leads"], start=1):
                point = lead.published_point
                row = {
                    "rank": rank,
                    "source": lead.source,
                    "url": lead.url,
                    "address": lead.street_address,
                    "pin": point.model_dump() if point else None,
                }
                rows.append(row)
                if point is None or sampled >= args.routes_per_area:
                    continue
                sampled += 1
                if lead.street_address and len(lead.street_address.strip()) >= 2:
                    try:
                        candidates = await lookup_places(
                            client, PlaceQuery(query=lead.street_address)
                        )
                        row["address_candidates"] = [
                            {
                                "label": p.label,
                                "kind": p.kind,
                                "offset_m": offset_metres(point, (p.lat, p.lon)),
                            }
                            for p in candidates
                        ]
                    except (ValueError, httpx.HTTPError) as err:
                        row["geocoder_error"] = type(err).__name__
                    await asyncio.sleep(1.1)
                row["journeys"] = {}
                for mode in args.mode:
                    try:
                        route = await measure_route(
                            client,
                            RouteQuery(
                                origin=point, destination=destination, mode=mode
                            ),
                        )
                        row["journeys"][mode] = route.model_dump(exclude={"path"})
                    except HTTPException as err:
                        row["journeys"][mode] = {"error": str(err.detail)}
                    except (ValueError, httpx.HTTPError) as err:
                        row["journeys"][mode] = {"error": type(err).__name__}
                    await asyncio.sleep(1.1)
            results.append(
                {
                    "area": area,
                    "checked_at": report["checked_at"].isoformat(),
                    "sources": report["sources"],
                    "leads": rows,
                }
            )
            args.output.write_text(
                json.dumps(
                    {
                        "destination": destination.model_dump(),
                        "ceiling": args.ceiling,
                        "checked_at": datetime.now(UTC).isoformat(),
                        "areas": results,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            print(area, len(rows), sum(bool(r["pin"]) for r in rows), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--area", action="append", required=True)
    parser.add_argument(
        "--destination", type=float, nargs=2, metavar=("LAT", "LON"), required=True
    )
    parser.add_argument("--ceiling", type=int, required=True)
    parser.add_argument(
        "--mode",
        action="append",
        choices=("CAR", "MOTORBIKE", "WALK", "BICYCLE"),
        required=True,
    )
    parser.add_argument("--routes-per-area", type=int, default=2)
    parser.add_argument("--output", type=Path, required=True)
    asyncio.run(audit(parser.parse_args()))
