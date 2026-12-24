"""Separate the blinded verdicts from arm keys. No raw ad text in durable outputs."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from f02_normalized_score import funnel, paired, processed, read

REPORT = Path(__file__).resolve().parents[1] / "reports/f02-offer-harness"


def score(folder):
    label_path = folder / "labels.json"
    if (
        hashlib.sha256(label_path.read_bytes()).hexdigest()
        != (folder / "labels.sha256").read_text().strip()
    ):
        raise ValueError("Changed adjudication")
    labels = read(label_path)
    rows = read(folder / "key.json")
    cases = {f"new-{i:02}": c for i, c in enumerate(read(folder / "holdout.json"), 1)}
    arms = {r["arm"] for r in rows}
    if len(rows) != len(cases) * len(arms) or any(
        set(cases) != {r["case"] for r in rows if r["arm"] == arm} for arm in arms
    ):
        raise ValueError("Incomplete arms")
    if set(labels) != {k for r in rows for k in r["top"] + r.get("extra", [])}:
        raise ValueError("Incomplete labels")
    if any(
        r["calls"] > 3 or r["details"] > 6 or r["reads"] - r["details"] > 5
        for r in rows
    ):
        raise ValueError("Trial out of budget")
    registry = folder / "history.json"
    if registry.exists():
        old_files = []
        for name, expected in read(registry).items():
            path = (folder.parent / name).resolve()
            if (
                not path.is_relative_to(folder.parent.resolve())
                or path.suffix != ".json"
            ):
                raise ValueError("Invalid history reference")
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError("Changed historical labels")
            old_files.append(path)
    else:
        # Preserve the comparison set for reports made before a manifest existed.
        old_files = [
            *(folder.parent / "f02-evidence-1224").glob("*labels.json"),
            *(folder.parent / "f02-norm-1224").rglob("labels.json"),
        ]
    old = {v["cluster"] for f in old_files for v in read(f).values() if "cluster" in v}
    first = {}
    drops = set()
    for row in sorted(rows, key=lambda r: r["case"]):
        for key in row["top"] + row.get("extra", []):
            cluster = labels[key]["cluster"]
            if cluster in old or first.setdefault(cluster, row["case"]) != row["case"]:
                drops.add(key)
    fresh = [
        r
        | {
            field: [k for k in r[field] if k not in drops]
            for field in ("top", "asserted", "price_proof")
        }
        for r in rows
    ]
    groups = {arm: [r for r in rows if r["arm"] == arm] for arm in arms}
    clusters = {v["cluster"] for v in labels.values()}
    return {
        "views": len(labels),
        "clusters": len(clusters),
        "history_overlap": len(clusters & old),
        "labels": Counter(v["status"] for v in labels.values()),
        "full": processed(rows, labels),
        "fresh": processed(fresh, labels),
        "area_required": processed(
            [r for r in rows if cases[r["case"]][2] is not None], labels
        ),
        "no_area_limit": processed(
            [r for r in rows if cases[r["case"]][2] is None], labels
        ),
        "contrasts": {
            f"vs_{ref}_{metric}": paired(rows, labels, ref, metric)
            for ref in arms - {"normalized"}
            for metric in ("source", "confirmed")
        },
        "funnel": funnel(rows),
        "identified": {
            arm: sum(r.get("audit", {}).get("hard_units", 0) for r in group)
            if all("hard_units" in r.get("audit", {}) for r in group)
            else None
            for arm, group in groups.items()
        },
        "unjudged_assertions": {
            arm: sum(
                labels[k]["status"] == "UNJUDGED" for r in group for k in r["asserted"]
            )
            for arm, group in groups.items()
        },
        "p95_ms": {
            arm: sorted(r["ms"] for r in group)[(95 * len(group) - 1) // 100]
            for arm, group in groups.items()
        },
    }


if __name__ == "__main__":
    print(
        json.dumps(
            score(Path(sys.argv[1]) if len(sys.argv) > 1 else REPORT),
            sort_keys=True,
            indent=2,
        )
    )
