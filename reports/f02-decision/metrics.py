"""No inference. Check sealed pairs and report observed article positions, never rooms."""

import json
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import median

ROOT = Path(__file__).parent


def records(name):
    return [
        json.loads(line)
        for line in (ROOT / (name + ".jsonl")).read_text("utf8").splitlines()
    ]


def reader(reference, candidate):
    left = records(reference)
    right = records(candidate)
    assert len(left) == len(right) == 16
    for a, b in zip(left, right, strict=True):
        for field in ("pool", "seal", "reverse", "loss", "expected"):
            assert a[field] == b[field]
        assert max(len(a["calls"]), len(b["calls"])) <= 3
    for arm, rows in [(reference, left), (candidate, right)]:
        live = sorted(row["ms"] for row in rows if not row["loss"])
        print(
            arm,
            "n",
            len(live),
            "uninterrupted packet ms p50",
            median(live),
            "p95",
            live[ceil(len(live) * 0.95) - 1],
        )
        for loss in (False, True):
            selected = [r for r in rows if bool(r["loss"]) == loss]
            hits = sum(len(set(r["expected"]) & set(r["hard"])) for r in selected)
            leaks = sum(len(set(r["top"]) - set(r["expected"])) for r in selected)
            total = sum(len(r["expected"]) for r in selected)
            applied = sum(any(c[1] == "drop" for c in r["calls"]) for r in selected)
            print(
                arm,
                "requested loss" if loss else "normal",
                hits,
                total,
                "leaks",
                leaks,
                "drops",
                applied,
                "/",
                len(selected),
            )


def market(name, labels):
    rows = records(name)
    gold = json.loads((ROOT / labels).read_text("utf8"))
    for a, b in zip(rows[::2], rows[1::2], strict=True):
        assert a["seal"] == b["seal"] and a["area"] == b["area"]
        assert not a["arm"] and b["arm"]
        assert {url.rsplit(".", 1)[-1] for url in a["seal"]} <= gold.keys()
        assert a["stats"] == b["stats"]
        print(name, a["area"], len(a["seal"]), a["stats"].get("detail"))
        for r in (a, b):
            if "error" in r:
                print(r["error"])
                continue
            assert len(r["actions"]) <= 3
            urls = [result["url"] for result in r["results"]]
            assert len(urls) == len(set(urls)) <= 5 and set(urls) <= a["seal"].keys()
            matches = [
                gold[x["url"].rsplit(".", 1)[-1]]
                for x in r["results"]
                if x["group"] == "MATCHES_LISTING"
            ]
            print(
                "candidate" if r["arm"] else "baseline",
                matches,
                len(r["actions"]),
                [a[-1] for a in r["actions"]],
            )


def stress():
    rows = records("stress")
    gold = json.loads((ROOT / "market-labels.json").read_text("utf8"))
    original = {r["area"]: r["seal"] for r in records("market")}
    scores = {}
    for a, b in zip(rows[::2], rows[1::2], strict=True):
        assert not a["arm"] and b["arm"]
        for field in ["area", "seal", "reverse", "loss"]:
            assert a[field] == b[field]
        assert a["seal"] == original[a["area"]]
        for r in [a, b]:
            assert len(r["actions"]) <= 3
            key = ("candidate" if r["arm"] else "baseline", bool(r["loss"]))
            counts = scores.setdefault(key, Counter())
            counts["packets"] += 1
            counts["drops"] += int(any(act[1] == "drop" for act in r["actions"]))
            counts["timeouts"] += sum(
                act[1] == "live" and act[2] != "OK" for act in r["actions"]
            )
            assert len({x["url"] for x in r["results"]}) == len(r["results"]) <= 5
            for offer in r["results"]:
                assert offer["url"] in r["seal"]
                label = gold[offer["url"].rsplit(".", 1)[-1]]
                counts["top_" + label] += 1
                if offer["group"] == "MATCHES_LISTING":
                    counts["hard_" + label] += 1
    print("stress", len(rows), "records")
    for k, v in scores.items():
        print(k, dict(v))


if __name__ == "__main__":
    reader("baseline", "final")
    reader("hold-v10", "hold-candidate")
    reader("hold-v10", "recovery")
    reader("third-baseline", "third-candidate")
    market("market", "market-labels.json")
    for group, labels in [
        ("held-market", "held-labels.json"),
        ("rerun-market", "market-labels.json"),
    ]:
        if (ROOT / labels).exists() and (ROOT / (group + ".jsonl")).exists():
            market(group, labels)

    if (ROOT / "stress.jsonl").exists():
        stress()
