"""Break down paired gains and losses after blind labels have been locked."""

import argparse
import json
from collections import Counter
from pathlib import Path


def compare(rows, labels, target, reference, unseen):
    """Compare on query/publication pairs. Never infer causes from a missing trace."""

    def displayed(arm):
        shown = {}
        for row in rows:
            if row["arm"] != arm:
                continue
            for key in row["top"]:
                label = labels[key]
                pair = row["case"], label["cluster"]
                if label["status"] in {"P", "A"} and pair[1] not in unseen:
                    shown.setdefault(pair, row["trace"][key])
        return shown

    old, new = displayed(reference), displayed(target)
    results = {"common": len(old.keys() & new.keys())}
    for group, src, dst in (("lost", old, new), ("added", new, old)):
        missing = [src[key] for key in src.keys() - dst.keys()]
        results[group] = {
            "n": len(missing),
            "sources": dict(Counter(t["source"] for t in missing)),
            "displaying_arm_reader": dict(Counter(t["reader"] for t in missing)),
        }
    return results


def measure(root, exclusions):
    def read(name):
        return json.loads((root / f"{name}.json").read_text("utf-8"))

    rows, labels = read("results"), read("labels")
    arms = {r["arm"] for r in rows}
    paired = {
        ref: compare(rows, labels, "candidate", ref, exclusions)
        for ref in sorted(arms - {"candidate"})
    }
    counts = {}
    for arm in sorted(arms):
        sample = [r for r in rows if r["arm"] == arm]
        events = [e for r in sample for e in r["timings"]]
        provisional = [
            (key, row)
            for row in sample
            for key in row["top"]
            if row["trace"][key]["reader"] == "PUBLISHED_ONLY"
            and labels[key]["cluster"] not in exclusions
        ]
        counts[arm] = {
            "calls": dict(Counter(e["task"] for e in events)),
            "provider_errors": dict(Counter(e["status"] for e in events if e["status"] != "OK")),
            "published_only": dict(Counter(labels[key]["status"] for key, row in provisional)),
            "published_only_assertions": sum(k in row["asserted"] for k, row in provisional),
        }
    return {"delta": paired, "readers": counts}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("folder", type=Path)
    cli.add_argument("--exclude", type=Path)
    args = cli.parse_args()
    seen = set()
    if args.exclude:
        seen = {v["cluster"] for v in json.loads(args.exclude.read_text("utf-8")).values()}
    print(json.dumps(measure(args.folder, seen), indent=2, ensure_ascii=False, sort_keys=True))
