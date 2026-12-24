"""Keep the locked scoring rules, count overlap with BOTH older rounds."""

import json
from pathlib import Path

from f02_normalized_score import processed, read, score


def followup(parent):
    folder = parent / "followup"
    results = score(folder)
    rows = read(folder / "key.json")
    labels = read(folder / "labels.json")
    prior = {
        v["cluster"]
        for p in [
            parent / "labels.json",
            *(parent.parent / "f02-evidence-1224").glob("*labels.json"),
        ]
        for v in read(p).values()
        if "cluster" in v
    }
    first = {}
    repeats = set()
    for row in sorted(rows, key=lambda r: r["case"]):
        for k in row["top"] + row.get("extra", []):
            cluster = labels[k]["cluster"]
            if (
                cluster in prior
                or first.setdefault(cluster, row["case"]) != row["case"]
            ):
                repeats.add(k)
    results["repeat_views"] = len(repeats)
    results["old_clusters"] = len(prior & {v["cluster"] for v in labels.values()})
    fresh = [
        r
        | {
            field: [k for k in r[field] if k not in repeats]
            for field in ("top", "asserted")
        }
        for r in rows
    ]
    results["without_repeats"] = processed(fresh, labels)
    return results


if __name__ == "__main__":
    print(
        json.dumps(
            followup(Path(__file__).resolve().parents[1] / "reports/f02-norm-1224"),
            indent=2,
            sort_keys=True,
        )
    )
