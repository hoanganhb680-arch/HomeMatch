"""Score published trial results without downloading listings or invoking models."""

import json
import sys
from collections import Counter
from pathlib import Path


def summarize(files):
    stats = {}
    seen = {}
    for path in files:
        packet = json.loads(path.read_text("utf8"))
        limits = dict(zip(("discovery", "detail"), packet["limits"], strict=True))
        for group in packet["cases"]:
            if len({tuple(run["case"]) for run in group}) != 1:
                raise ValueError("unpaired needs")
            if sorted(run["engine"] for run in group) != [
                "adaptive",
                "baseline",
                "federated",
            ]:
                raise ValueError("missing or repeated arm")
            for run in group:
                arm = run["engine"]
                counts = stats.setdefault(arm, Counter())
                urls = seen.setdefault(arm, set())
                if any(run["reads"][k] > limit for k, limit in limits.items()):
                    raise ValueError("unfair budget")
                top = run["top"]
                if len(top) > 5 or len({r["url"] for r in top}) != len(top):
                    raise ValueError("invalid shortlist")
                counts.update(
                    cases=1, slots=len(top), **{k: run["reads"][k] for k in limits}
                )
                for row in top:
                    urls.add(row["url"])
                    f = row["findings"]
                    if "DIFFERS" in f.values():
                        raise ValueError("known violation in recommendations")
                    area_size = f["location.area"] == f["floor_area.min"] == "PASS"
                    passed = area_size and f["budget.max"] == "PASS"
                    if passed != (row["verdict"] == "MATCHES_LISTING"):
                        raise ValueError("evidence does not match verdict")
                    counts.update(
                        area_and_size=area_size,
                        all_three=passed,
                        unknown_budget=f["budget.max"] == "UNKNOWN",
                        authoritative_id=bool(row["physical"]),
                        facebook_origin=row["origin"] == "Facebook",
                    )
    for arm, counts in stats.items():
        counts.update(
            urls=len(seen[arm]),
            added_vs_adaptive=len(seen[arm] - seen["adaptive"]),
            lost_vs_adaptive=len(seen["adaptive"] - seen[arm]),
        )
    return stats


if __name__ == "__main__":
    print(json.dumps(summarize(map(Path, sys.argv[1:])), indent=2))
