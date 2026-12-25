"""Use the pre-existing blind pool. Never impute changed publications as useful."""

import json
from pathlib import Path

from f02_pilot_score import exclude_seen, summarize
from f02_source_trial import sha, write
from probe import HOLDOUT


def read(path):
    return json.loads(path.read_text("utf-8"))


def main():
    folder = Path(__file__).parent / "market"
    manifest = read(folder / "manifest.json")
    for tag in ("queries", "labels"):
        if sha(HOLDOUT / (tag + ".json")) != manifest[tag]:
            raise ValueError("changed blind pool")
    if sha(HOLDOUT.parents[2] / "tools/f02_pilot_score.py") != manifest["scorer"]:
        raise ValueError("changed scorer")
    labels = read(HOLDOUT / "labels.json")
    queries = read(HOLDOUT / "queries.json")
    prior = read(HOLDOUT / "results.json")
    new = read(folder / "candidate.json")
    combined = [row for row in prior if row["arm"] != "prior"]
    for row in combined:
        if row["arm"] == "candidate":
            row["arm"] = "prior"
    old = {row["case"]: row for row in combined if row["arm"] == "prior"}
    changed = []
    unjudged = []
    for row in new:
        key = row["case"]
        prev = old[key]
        for k in row["top"] + row.get("extra", []):
            if k not in labels:
                labels[k] = {"cluster": k, "status": "M", "case": key}
                unjudged.append(k)
        if prev["top"] != row["top"] or prev["asserted"] != row["asserted"]:
            changed.append(
                {
                    "case": key,
                    "added": sorted(set(row["top"]) - set(prev["top"])),
                    "lost": sorted(set(prev["top"]) - set(row["top"])),
                    "claims_before": len(prev["asserted"]),
                    "claims_after": len(row["asserted"]),
                }
            )
    combined.extend(new)
    exclusions = read(HOLDOUT.parent / "exclusions.json")
    groups = read(HOLDOUT / "sensitivity.json")
    write(
        folder,
        "summary",
        {
            "unjudged": unjudged,
            "changes": changed,
            "all": summarize(combined, labels, queries, groups),
            "filtered": summarize(
                exclude_seen(combined, labels, exclusions), labels, queries, groups
            ),
        },
    )


if __name__ == "__main__":
    main()
