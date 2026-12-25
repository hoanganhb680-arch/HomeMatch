"""Reduce transient portal observations to counts. Don't persist ads or user content."""

import argparse
import json
from collections import Counter
from pathlib import Path


def aggregate(rows, labels):
    observations = rows[0]["observations"]
    observed = {r["url"] for r in observations}

    # These IDs name publications in the manually reviewed pool, never premises.
    def label(url):
        if url not in observed:
            raise ValueError("unobserved publication")
        return labels.get(url.rsplit(".", 1)[-1], "unjudged")

    counts = Counter(map(label, observed))
    grouped = {}
    for run in rows[1:]:
        group = "loss" if run["loss"] else "clean"
        bucket = grouped.setdefault(run["policy"], {}).setdefault(group, Counter())
        bucket["runs"] += 1
        bucket["slots"] += min(5, counts["whole"])
        bucket["injected"] += sum(action[1] == "drop" for action in run["actions"])
        bucket["unexpected"] += sum(
            action[1] != "drop" and action[2] != "OK" for action in run["actions"]
        )
        seen = set()
        for result in run["results"]:
            url = result["url"]
            if url in seen:
                raise ValueError("duplicate in Top 5")
            seen.add(url)
            category = label(url)
            bucket[category] += 1
            if result["group"] == "MATCHES_LISTING":
                bucket[category + "_hard"] += 1
        assert len(seen) <= 5 and len(run["actions"]) <= 3
    return {
        "observed": counts,
        "source": rows[0]["source"],
        "area": rows[0]["area"],
        "scores": grouped,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("labels", type=Path)
    args = parser.parse_args()
    rows = [
        json.loads(line) for line in args.run.read_text(encoding="utf8").splitlines()
    ]
    print(
        json.dumps(
            aggregate(rows, json.loads(args.labels.read_text(encoding="utf8"))),
            indent=2,
        )
    )
