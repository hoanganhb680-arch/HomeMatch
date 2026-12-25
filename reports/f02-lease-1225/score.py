"""Recompute paired scores from raw result sets, counting actual failures separately."""

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OLD = ROOT.parent / "f02-tenure-1225"


def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]


def score(rows, actual, fault):
    totals = Counter()
    for row in rows:
        if bool(row["loss"]) != fault:
            continue
        events = row["tasks"]
        assert len(events) <= 3
        dropped = [
            i
            for i, (_, status, kind, *_) in enumerate(events, 1)
            if kind == "drop" and status == "UNAVAILABLE"
        ]
        assert dropped == ([row["loss"]] if 0 < row["loss"] <= len(events) else [])
        if actual and not dropped:
            continue
        valid, found, hard = (set(row[k]) for k in ("expected", "top", "hard"))
        assert hard <= found and len(found) == len(row["top"]) <= 5
        totals.update(
            rows=1,
            dropped=int(bool(dropped)),
            valid=len(valid),
            capacity=min(len(valid), 5),
            hits=len(found & valid),
            unsafe=len(found - valid),
            hard=len(hard & valid),
            wrong=len(hard - valid),
            other_fail=sum(
                status != "OK" and kind != "drop" for _, status, kind, *_ in events
            ),
        )
    return dict(totals)


def pair(name, old, new, labels):
    def key(row):
        return row["pool"], row["reverse"], row["loss"]

    expected = {(k, r, l) for k in labels for r in (False, True) for l in range(4)}
    for side, rows in (("before", old), ("after", new)):
        assert set(map(key, rows)) == expected and len(rows) == len(expected)
        for row in rows:
            assert sorted(row["expected"]) == sorted(labels[row["pool"]])
        for group, actual, fault in (
            ("clean", False, False),
            ("requested", False, True),
            ("dropped", True, True),
        ):
            print(name, side, group, score(rows, actual, fault))


def matrix():
    for dataset, before, after in [
        (OLD / "transfer.json", OLD / "transfer_final.jsonl", "transferb"),
        (ROOT / "holdout.json", ROOT / "before.jsonl", "holdoutb"),
        (ROOT / "final.json", ROOT / "prev.jsonl", "roleb"),
        (ROOT / "sealed.json", ROOT / "blindbase.jsonl", "blind"),
    ]:
        cases = json.loads(dataset.read_text(encoding="utf8"))
        labels = {
            k: [i for i, (valid, _) in enumerate(group) if valid]
            for k, group in cases.items()
        }
        pair(dataset.stem, records(before), records(ROOT / (after + ".jsonl")), labels)


def portal():
    labels = json.loads((ROOT / "labels.json").read_text(encoding="utf8"))
    seen = set()
    for name in ("portal", "portal2"):
        first, *rows = records(ROOT / (name + ".jsonl"))
        ids = {ob["url"]: ob["url"].rsplit(".", 1)[1] for ob in first["observations"]}
        assert len(ids) == first["counts"]["eligible"] <= 6
        assert first["counts"]["detail"] <= 20
        seen.update(ids.values())
        valid = [i for i in ids.values() if labels[i] == "whole"]
        methods = {"standard": [], "corroborated": []}
        for r in rows:
            offers = r["results"]
            top = [ids[o["url"]] for o in offers]
            # Report promotions independently rather than count them as either class.
            promo = [i for i in top if labels[i] == "promo"]
            hard = [ids[o["url"]] for o in offers if o["group"] == "MATCHES_LISTING"]
            if promo:
                print(
                    "promotion",
                    name,
                    r["policy"],
                    r["reverse"],
                    r["loss"],
                    "hard",
                    bool(set(hard) & set(promo)),
                )
            methods[r["policy"]].append(
                {
                    "pool": name,
                    "reverse": r["reverse"],
                    "loss": r["loss"],
                    "expected": valid,
                    "top": [i for i in top if i not in promo],
                    "hard": [i for i in hard if i not in promo],
                    "tasks": [
                        (task, status, kind) for task, kind, status in r["actions"]
                    ],
                }
            )
        pair(name, *methods.values(), {name: valid})
    assert seen == set(labels)


if __name__ == "__main__":
    matrix()
    portal()
