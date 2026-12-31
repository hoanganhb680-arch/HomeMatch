"""Run separately in each checkout. The grader never imports production code."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

from f02_trial_setup import is_candidate
from pool import pools

from app import research_scheduler as api

ROOT = Path(__file__).parent


def run(case):
    def known(n):
        return {"state": "KNOWN", "value": n, "strength": "HARD"}

    items = {
        "budget.max": {
            **known(case["max_rent"]),
            "cost_scope": "TOTAL_COST" if case["total"] else "RENT_ONLY",
        },
        "floor_area.min": known(case["size"]),
        "occupant_count": {"state": "KNOWN", "value": case["occupants"]},
    }
    search = api.Search(
        case["max_rent"], "", {"items": items}, "normalized", None, None
    )
    for item in case["items"]:
        key = item["key"]
        row = api.pilot.Lead(
            url="https://example.org/" + key,
            source="inventory",
            title=key,
            price_quote=str(item["rent"]),
            physical_unit={"provider": "test", "workspace": "s", "unit_id": key},
            observed_at=datetime(2026, 1, 1, tzinfo=UTC),
            rent_vnd=item["rent"],
            detail_price_quote=str(item["rent"]),
            evidence="MONTHLY_MENTION",
            floor_area_m2=item["area"],
            room_fee_vnd=item["unit"],
            person_fee_vnd=item["person"],
            monthly_peak_vnd=item["peak"],
            peak_quote=str(item["peak"]),
            fee_coverage_quote="all" if item["complete"] else None,
            review_reason="UNVERIFIED" if item["closed"] else None,
            unit_scope_pending=item["closed"],
            # Frozen v10 observation format. The grader alone knows the oracle.
            availability="UNCONFIRMED",
        )
        search.rows[row.key] = row
    report = search.snapshot()[0]
    return [(r.physical_unit.unit_id, r.match_group) for r in report["leads"]]


if __name__ == "__main__":
    os.environ["F02_DECISION_SUPPORT"] = str(int(is_candidate(api.__file__)))
    name = os.environ.get("RESULT_NAME", os.environ["TRIAL"])
    with (ROOT / (name + "-pool.json")).open("x") as f:
        json.dump([run(case) for case in pools()], f)
