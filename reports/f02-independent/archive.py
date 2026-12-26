"""Masked post-read comparison on an expired official rental schedule, never a live listing feed."""

import json
import os
import random
import sys
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path

from app.research_options import options
from f02_trial_setup import baseline_backend, schedulers

ROOT = Path(__file__).parent
meta = json.loads((ROOT / "notice.json").read_text("utf8"))
units = json.loads(Path(sys.argv[1]).read_text("utf8"))
before, after = schedulers(baseline_backend())
assert date.fromisoformat(meta["apply_through"]) < date.today()
seed = int(os.getenv("TRIAL_SEED", "3011"))
rng = random.Random(seed)
keys = sorted(units)
rng.shuffle(keys)
tallies = [Counter(), Counter()]
records = []


def replay(api, pool, doc, cap, repeat):
    os.environ["F02_DECISION_SUPPORT"] = str(int(api is after))
    search = api.Search(cap, "", doc, "normalized", None, None)
    for k in pool + sorted(pool)[:repeat]:
        item = units[k]
        n = len(search.rows)
        raw = api.pilot.Lead(
            physical_unit={
                "provider": meta["source"],
                "workspace": meta["workspace"],
                "unit_id": k,
            },
            url=meta["document"] + "#page=" + str(item["page"]),
            offer_id=str(n),
            source=meta["source"],
            observed_at=datetime.fromisoformat(meta["valid_from"]).replace(tzinfo=UTC),
            title=k,
            rent_vnd=item["rent"],
            price_quote=str(item["rent"]),
            detail_price_quote=str(item["rent"]),
            evidence="MONTHLY_MENTION",
            floor_area_m2=item["area"],
        )
        search.rows[raw.key] = raw
    result = search.snapshot()[0]["leads"]
    return [
        (r.physical_unit.unit_id, r.match_group) for r in result
    ], search._assess_inventory()


def qualify(group, cap, area):
    return {k for k in group if units[k]["rent"] <= cap and units[k]["area"] >= area}


for i in range(36):
    pool = keys[i::36]
    cap = rng.randrange(33, 56) * 100000
    size = rng.randrange(40, 70)
    doc = {
        "items": {
            "budget.max": {
                "state": "KNOWN",
                "strength": "HARD",
                "value": cap,
                "cost_scope": "RENT_ONLY",
            },
            "floor_area.min": {"state": "KNOWN", "strength": "HARD", "value": size},
        }
    }
    allowed = qualify(pool, cap, size)
    order = [0, 1]
    rng.shuffle(order)
    masked = []
    for j in order:
        api = [before, after][j]
        top, rows = replay(api, pool, doc, cap, 2)
        rev, _ = replay(api, pool[::-1], doc, cap, 2)
        assert len(rows) == len(pool)
        tallies[j]["unstable_order"] += int(top != rev)
        tallies[j]["unstable_members"] += int(set(top) != set(rev))
        masked.append(top)
        if api is after and not allowed:
            for choice in options(rows, doc, None):
                changes = choice["changes"]
                target = qualify(
                    pool,
                    changes.get("budget.max", cap),
                    changes.get("floor_area.min", size),
                )
                assert len(target - allowed) == choice["units"] and not choice["offers"]
                tallies[j]["verified_previews"] += 1
    for n, top in enumerate(masked):
        j = order[n]
        hits = {key for key, group in top if group == "MATCHES_LISTING"}
        assert len(top) <= 5 and len(top) == len({k for k, _ in top})
        tallies[j].update(
            valid=len(hits & allowed),
            false_hard=len(hits - allowed),
            violations=len({k for k, _ in top} - allowed),
            eligible=len(allowed),
            evaluated=len(pool),
            empty=int(not allowed),
        )
    records.append(
        {
            "size": size,
            "cap": cap,
            "pool_size": len(pool),
            "eligible": len(allowed),
            "counts": [len(t) for t in masked],
        }
    )
print(tallies)
with (ROOT / os.getenv("ARCHIVE_RESULT", "archive-results.json")).open(
    "x", encoding="utf8"
) as output:
    json.dump({"seed": seed, "summary": tallies, "cases": records}, output, indent=2)
    output.write("\n")
