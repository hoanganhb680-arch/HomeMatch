"""Offline A/B benchmark. Supply --backend with the directory containing the app under test."""

import argparse
import asyncio
import json
import os
import random
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

import httpx


def fixture(seed):
    rng = random.Random(seed)
    sizes = [15, 18, 20, 23, 27, 32]
    floor = rng.choice(sizes[1:-1])
    cap = rng.choice([3500000, 4500000, 5000000])
    truth, pages, cards = {}, {}, []

    def add(slug, title, price, lines):
        path = "/ha-noi/bench/" + slug
        cards.append(
            f'<article class="listing"><h3><a href="{path}">{title}</a></h3><span class="ink-price-value">{price}</span></article>'
        )
        pages[path] = '<p class="detail-copy">' + "<br>".join(lines) + "</p>"

    for i in range(12):
        size = rng.choice(sizes)
        price = rng.randrange(25, 53) * 100000
        slug = f"single-{i}"
        rent = f"{price} VND/month"
        add(slug, f"Studio {size} m²", rent, [rent, f"Area: {size} m²"])
        if i % 2 == 0:
            path = "/ha-noi/bench/" + slug
            payload = {
                "@type": "RealEstateListing",
                "url": "https://trohanoi.com" + path,
                "about": {
                    "@type": "Room",
                    "floorSize": {"unitCode": "MTK", "value": size},
                },
            }
            pages[path] = (
                '<script type="application/ld+json">'
                + json.dumps(payload)
                + '</script><p class="detail-copy">'
                + rent
                + "</p>"
            )
        truth[slug, None] = (size, price)
    for i in range(4):
        units = [
            (f"K{seed + 10}{i}{j}", rng.choice(sizes), rng.randrange(27, 55) * 100000)
            for j in range(3)
        ]
        slug = f"multi-{i}"
        for code, size, price in units:
            truth[slug, code] = (size, price)
        prices = [p for _, _, p in units]
        add(
            slug,
            "Studios",
            f"{min(prices)}–{max(prices)} VND/month",
            [f"{k} | {s} m² | {p} VND/month" for k, s, p in units],
        )
    add("ambiguous", "Studios", "3–6 triệu/tháng", ["18–35 m² / 3–6 triệu/tháng"])
    cards.append(cards[0])
    rng.shuffle(cards)
    pages["/ha-noi"] = "".join(cards)
    return pages, truth, floor, cap


async def run(api, seed, engine, budget):
    pages, truth, floor, cap = fixture(seed)
    reads = []

    def respond(req):
        reads.append(req.url.path)
        if req.url.path == "/api/mcp/search":
            return httpx.Response(200, json={"result": {"structuredContent": {"listings": []}}})
        return httpx.Response(200, text=pages[req.url.path])

    item = lambda v: {"state": "KNOWN", "value": v, "strength": "HARD"}
    doc = {
        "items": {
            "floor_area.min": item(floor),
            "budget.max": dict(item(cap), cost_scope="RENT_ONLY"),
        }
    }
    started = time.perf_counter()
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        search = api.Search(cap, "Hà Nội", doc, engine, None, None)
        result = await search.run(
            api.PublisherReads(client, discovery_budget=3, detail_budget=budget), None
        )
    metrics = Counter()
    metrics["ms"] = (time.perf_counter() - started) * 1000
    metrics["http"] = len(reads)
    metrics["detail"] = sum(path.startswith("/ha-noi/") for path in reads)
    assert metrics["detail"] <= budget
    seen = set()
    for lead in result["leads"]:
        key = (lead.url.rsplit("/", 1)[1], getattr(lead, "room_code", None))
        metrics["shown"] += 1
        metrics["duplicate"] += key in seen
        seen.add(key)
        hard = {f.field for f in lead.criteria_findings if f.status == "PASS"}
        if key not in truth:
            metrics["false_pass"] += bool(hard)
            continue
        area, rent = truth[key]
        valid = area >= floor and rent <= cap
        metrics["violation"] += not valid
        supported = {"floor_area.min", "budget.max"} <= hard
        exact = lead.floor_area_m2 == area and lead.rent_vnd == rent
        metrics["false_pass"] += supported and not (valid and exact)
        metrics["supported"] += valid and supported and exact
    return metrics


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--backend", type=Path, default=Path(__file__).resolve().parents[1] / "backend"
    )
    parser.add_argument("--engine", default="baseline")
    parser.add_argument(
        "--spend", type=Path, help="Per-profile limits recorded by the reference run"
    )
    parser.add_argument("--record", type=Path, help="Save per-profile spend and scores")
    args = parser.parse_args()
    spend = json.loads(args.spend.read_text()) if args.spend else {}
    record = {}
    os.environ.pop("GIAYTONHA_API_KEY", None)
    os.environ.pop("F02_WEB_SEARCH_URL", None)
    sys.path.insert(0, str(args.backend.resolve()))
    from app import research_scheduler as api

    for budget in (5, 12):
        limits = spend.get(str(budget))
        samples = [
            await run(api, i, args.engine, limits[i]["detail"] if limits else budget)
            for i in range(24)
        ]
        record[str(budget)] = [
            {"detail": s["detail"], "supported": s["supported"]} for s in samples
        ]
        totals = sum(samples, Counter())
        times = [r["ms"] for r in samples]
        print(
            json.dumps(
                {
                    "budget": budget,
                    "profiles": len(samples),
                    "shown": totals["shown"],
                    "supported": totals["supported"],
                    "violation": totals["violation"],
                    "false_pass": totals["false_pass"],
                    "duplicate": totals["duplicate"],
                    "reads": totals["detail"],
                    "http": totals["http"],
                    "p50": round(statistics.median(times), 1),
                    "p95": round(sorted(times)[22], 1),
                }
            )
        )

    if args.record:
        args.record.write_text(json.dumps(record, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    asyncio.run(main())
