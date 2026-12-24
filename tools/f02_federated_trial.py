"""Replay one in-memory union of real public responses through a frozen and candidate scheduler."""

import argparse
import asyncio
import hashlib
import importlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports" / "f02-multisource"


def load_frozen(parent):
    for line in (REPORT / "before.sha256").read_text().splitlines():
        expected, path = line.split()
        data = (parent / "old" / "app" / Path(path).name).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected.lower():
            raise ValueError("baseline changed: " + path)
    sys.path[:0] = [str(parent), str(ROOT / "backend")]
    return (
        importlib.import_module("old.app.research_scheduler"),
        importlib.import_module("app.research_scheduler"),
    )


async def run_case(api, engine, case, client, limits):
    area, ceiling, minimum = case
    doc = api.pilot.form_search_document({"items": {}}, area=area, max_rent_vnd=ceiling)
    doc["items"]["floor_area.min"] = {"state": "KNOWN", "value": minimum, "strength": "HARD"}
    search = api.Search(ceiling, area, doc, engine, None, None)
    reads = api.PublisherReads(client, discovery_budget=limits[0], detail_budget=limits[1])
    async with asyncio.timeout(45):
        report = await search.run(reads, None)
    assert not report.get("model_actions")
    assert all(reads.remaining[kind] >= 0 for kind in reads.remaining)
    return {
        "engine": engine,
        "case": case,
        "reads": report["activity"],
        "sources": report["sources"],
        "stop": report["stop_reason"],
        "summary": report["summary"],
        "steps": [[a["operation"], a["status"], a["wire_attempts"]] for a in search.steps],
        "top": [
            {
                "source": l.source,
                "url": l.url,
                "verdict": l.match_group,
                "origin": l.publisher_origin,
                "area": l.floor_area_m2,
                "price": l.rent_vnd,
                "physical": bool(l.physical_unit),
                "findings": {f.field: f.status for f in l.criteria_findings},
            }
            for l in report["leads"]
        ],
    }


async def main(args):
    for key in list(os.environ):
        if key.startswith("F02_") or key == "GEMINI_API_KEY":
            os.environ.pop(key)
    old, new = load_frozen(args.snapshot)
    cases = json.loads(args.cases.read_text("utf8"))
    output = {"at": datetime.now(UTC).isoformat(), "limits": [5, 6], "cases": []}
    cache = {}
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as live:

        async def replay(req):
            key = (req.method, str(req.url), req.content, req.headers.get("accept"))
            if key not in cache:
                cache[key] = asyncio.create_task(live.send(req))
            resp = await cache[key]
            return httpx.Response(
                resp.status_code,
                content=resp.content,
                headers={"content-type": resp.headers.get("content-type", "")},
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(replay)) as client:
            for case in cases:
                row = []
                for api, engine in ((old, "baseline"), (old, "adaptive"), (new, "federated")):
                    result = await run_case(api, engine, case, client, output["limits"])
                    row.append(result)
                    print(
                        case[0],
                        engine,
                        len(result["top"]),
                        result["summary"]["matched"],
                        result["reads"]["attempted"],
                        flush=True,
                    )
                output["cases"].append(row)
                output["http_requests"] = len(cache)
                args.output.write_text(
                    json.dumps(output, ensure_ascii=False, indent=2) + "\n", "utf8"
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--cases", type=Path, default=REPORT / "cases.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--live", action="store_true", required=True)
    opts = parser.parse_args()
    if opts.output.exists():
        parser.error("Use a new output path")
    asyncio.run(main(opts))
