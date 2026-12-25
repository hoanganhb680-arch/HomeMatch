"""Paired read-only public-source comparison. Shared per-case HTTP responses, aggregate output only."""

import argparse
import asyncio
import json
import os
import time
from collections import Counter
from pathlib import Path

import httpx
from f02_normalized_trial import Live
from f02_trial_setup import schedulers


async def trial(api, arm, client, area, ceiling):
    os.environ["F02_READER_POLICY"] = arm
    api.helprent._cache.clear()
    document = api.pilot.form_search_document(
        {"items": {}}, area=area, max_rent_vnd=ceiling
    )
    search = api.Search(ceiling, area, document, "normalized", None, None)
    reads = api.PublisherReads(client, discovery_budget=8, detail_budget=20)
    start = time.monotonic()
    try:
        async with asyncio.timeout(45):
            result = await search.run(reads, None)
    except TimeoutError:
        print(json.dumps({"arm": arm, "area": area, "error": "deadline"}), flush=True)
        return
    print(
        json.dumps(
            {
                "arm": arm,
                "area": area,
                "n": len(result["leads"]),
                "matched": result["summary"]["matched"],
                "tokens": sum(e.get("tokens", 0) for e in search.model.events),
                "gaps": Counter(
                    g.reason or g.field
                    for r in result["leads"]
                    for g in r.criteria_gaps
                ),
                "ms": round((time.monotonic() - start) * 1000),
                "reads": len(reads.actions),
                "sources": {s["name"]: s["status"] for s in result["sources"]},
                "reasons": Counter(search.model.outcomes.values()),
                "events": [
                    [e["task"], e["status"], e.get("documents"), e["elapsed_ms"]]
                    for e in search.model.events
                ],
            }
        ),
        flush=True,
    )


async def main(args):
    old, new = schedulers(args.before.resolve())
    os.environ["F02_PORTAL_LOCAL_PORT"] = str(args.port)
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as upstream:
        wire = Live(upstream)
        async with httpx.AsyncClient(transport=httpx.MockTransport(wire)) as client:
            arms = [(old, "compact"), (new, "coverage"), (new, "hybrid")]
            for area in args.area:
                wire.cache.clear()
                for api, arm in arms:
                    await trial(
                        api, arm, client, area if area != "-" else "", args.ceiling
                    )
                arms.append(arms.pop(0))
                wire.cache.clear()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument(
        "--area", action="append", required=True, help="Use - for a removed filter"
    )
    parser.add_argument("--ceiling", type=int, required=True)
    parser.add_argument("--before", type=Path, required=True)
    asyncio.run(main(parser.parse_args()))
