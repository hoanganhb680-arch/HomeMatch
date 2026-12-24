"""Local-only reader diagnostics on synthetic offers, never run this on live text."""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.listing_evidence import Lead
from app.research_intelligence import ResearchModel
from app.research_local import Loopback
from app.research_matching import assess_leads

FIXTURES = ROOT / "reports/f02-multisource/final-review-2026-12-24.json"
# Synthetic card inputs, distinct from the final amount in a correction or promotion.
PUBLISHED = [
    3850000,
    4300000,
    3500000,
    3700000,
    4000000,
    2000000,
    3200000,
    3000000,
    3600000,
    4000000,
    3900000,
    3800000,
]


async def run(port, normalized=False):
    cases = json.loads(FIXTURES.read_text("utf8"))["inputs"]["cases"]
    local = Loopback(port)
    for idx, (price, (body, count, limit, rent, total, _)) in enumerate(
        zip(PUBLISHED, cases, strict=True), 1
    ):
        decisions = []

        async def record(task, data, schema, store=decisions):
            raw, usage = await local(task, data, schema)
            store.append(
                raw
                if normalized
                else {k: v for k, v in raw.items() if k not in {"completeness", "fees"}}
            )
            return raw, usage

        row = Lead(
            source="Trọ Hà Nội",
            title="Tin tổng hợp để thử",
            price_quote=str(price),
            rent_vnd=price,
            published_monthly_vnd=price,
            observed_at=datetime.now(UTC),
            url="https://trohanoi.com/ha-noi/area/room.abc",
            price_locator="offers.priceSpecification",
            evidence="UNCERTAIN_DETAIL",
        )
        model = ResearchModel(None, local=record)
        reader = model.normalize if normalized else model.read_terms
        rows = await reader(row, body)
        comparisons = []
        for scope, want in [("RENT_ONLY", rent), ("TOTAL_COST", total)]:
            doc = {
                "items": {
                    "budget.max": {
                        "state": "KNOWN",
                        "value": limit * 1000,
                        "strength": "HARD",
                        "cost_scope": scope,
                    },
                    "occupant_count": {"state": "KNOWN", "value": count},
                }
            }
            status = (
                assess_leads(rows, doc, "")[0].criteria_findings[0].status
                if rows
                else "UNKNOWN"
            )
            expected = (
                "UNKNOWN"
                if want is None
                else "DIFFERS"
                if want == "above" or want > limit
                else "PASS"
            )
            comparisons.append([scope, expected, status])
        yield {
            "id": idx,
            "reason": model.outcomes.get(row.key),
            "results": comparisons,
            "outputs": decisions,
            "events": [
                {k: v for k, v in e.items() if k != "key"} for e in model.events
            ],
        }


async def main(args):
    results = []
    async for row in run(args.port, args.normalized):
        results.append(row)
        print(row["id"], [v[2] for v in row["results"]], flush=True)
    with args.output.open("x", encoding="utf8") as f:
        json.dump(results, f, indent=2)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--normalized", action="store_true")
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--output", type=Path, required=True)
    asyncio.run(main(p.parse_args()))
