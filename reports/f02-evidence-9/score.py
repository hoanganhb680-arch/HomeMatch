"""Score by publication, not by the number of model facts or distinct rooms."""

import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent


def evaluate(area, paths):
    labels = json.loads((HERE / f"{area}.json").read_text(encoding="utf8"))["labels"]
    expected = {k for k, v in labels.items() if v == "whole"}
    trials = {}
    for name in paths:
        for line in (HERE / name).read_text(encoding="utf8").splitlines():
            d = json.loads(line)
            assert set(d["by_ad"]) == set(labels)
            key = (d["variant"], d["reverse"], d["loss"])
            assert key not in trials
            trials[key] = d
    assert len(trials) == 16
    for variant in ("before", "after"):
        for loss_set in ([0], [1, 2, 3]):
            c = Counter()
            for loss in loss_set:
                orders = []
                for rev in (False, True):
                    d = trials[variant, rev, loss]
                    order = [r["id"] for r in d["results"]]
                    top = set(order)
                    orders.append(order)
                    hard = {
                        r["id"] for r in d["results"] if r["group"] == "MATCHES_LISTING"
                    }
                    assert len(order) == len(top) <= 5 and top <= set(labels)
                    assert len(d["actions"]) <= 3
                    drops = [
                        i
                        for i, (_, mode, _) in enumerate(d["actions"], 1)
                        if mode == "drop"
                    ]
                    assert drops == ([loss] if 0 < loss <= len(d["actions"]) else [])
                    c.update(
                        slots=min(5, len(expected)),
                        correct=len(hard & expected),
                        false_hard=len(hard - expected),
                        unsafe=sum(
                            labels[k] != "area_uncertain" or k in hard
                            for k in top - expected
                        ),
                        verified=sum(d["by_ad"][k] == "RENT_ONLY" for k in expected),
                        attempts=len(d["actions"]),
                        drops=len(drops),
                        errors=sum(
                            mode != "drop" and status != "OK"
                            for _, mode, status in d["actions"]
                        ),
                    )
                c.update(
                    membership_changes=int(set(orders[0]) != set(orders[1])),
                    order_changes=int(orders[0] != orders[1]),
                )
            print(area, variant, "loss" if loss_set[0] else "normal", dict(c))


if __name__ == "__main__":
    for name, stem in (
        ("thanhxuan", "tx"),
        ("caugiay", "cg"),
        ("badinh", "bd"),
        ("haiba", "hb"),
        ("tayho", "th"),
        ("hoangmai", "hm"),
    ):
        evaluate(name, [f"{stem}-{side}.jsonl" for side in ("before", "after")])
