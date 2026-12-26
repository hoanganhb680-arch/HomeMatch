"""Pair by document fingerprints. Gold comes only from prelabelled input, never output."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import mean

ROOT = Path(__file__).parent


def read(name):
    return [
        json.loads(x) for x in (ROOT / (name + ".jsonl")).read_text("utf8").splitlines()
    ]


def market():
    # Mask the engines before joining the independently recorded labels.
    rng = Random(3011)
    for source, labels in [("market-final", "labels"), ("eno-fixed", "eno-labels")]:
        rows = read(source)
        if source == "market-final":
            assert [p["seal"] for p in rows] == [
                p["seal"] for p in read("market") if p["source"] == "portal"
            ]
        if source == "eno-fixed":
            assert all(
                a["seal"] == b["seal"]
                for a, b in zip(rows, read("eno-full"), strict=True)
            )
        gold = json.loads((ROOT / (labels + ".json")).read_text("utf8"))
        seen = set()
        results = {"v10": Counter(), "candidate": Counter()}
        for row in rows:
            if not row["seal"]:
                continue
            keys = row["seal"]
            assert row["stats"]["detail"] <= 20
            for k in keys:
                assert k[:12] not in seen
                seen.add(k[:12])
            order = list(results)
            rng.shuffle(order)
            masked = [row[k] for k in order]
            scores = []
            for trial in masked:
                assert len(trial["actions"]) <= 3
                ids = [x["id"] for x in trial["results"]]
                assert len(ids) == len(set(ids)) <= 5 and set(ids) <= set(keys)
                score = Counter(
                    (x["group"], gold[x["id"][:12]]) for x in trial["results"]
                )
                score["calls"] = len(trial["actions"])
                scores.append(score)
            for arm, score in zip(order, scores, strict=True):
                results[arm].update(score)
        assert seen == gold.keys()
        print(source, Counter(gold.values()), results)


def regression():
    before = [
        r
        for f in ["baseline", "hold-v10", "third-baseline"]
        for r in read("../f02-decision/" + f)
    ]
    for trials in [before, read("regression-final")]:

        def key(r):
            return (r["pool"], r["reverse"], r["loss"], r["seal"])

        assert len(trials) == len(before) and set(map(key, trials)) == set(
            map(key, before)
        )
        for fault in [False, True]:
            counts = Counter()
            for t in trials:
                if bool(t["loss"]) != fault:
                    continue
                assert len(t["calls"]) <= 3
                gold = set(t["expected"])
                hits = set(t["hard"])
                counts.update(
                    expected=len(gold),
                    tp=len(hits & gold),
                    wrong=len(hits - gold),
                    leaks=len(set(t["top"]) - gold),
                    errors=sum(c[1] == "live" and c[2] != "OK" for c in t["calls"]),
                )
            print(
                "regression", "v10" if trials is before else "candidate", fault, counts
            )


def compare(cases, old, new):
    print(cases, old, new)
    data = json.loads((ROOT / cases).read_text("utf8"))
    reference, candidate = map(read, [old, new])
    pairs = {}
    for a, b in zip(reference, candidate, strict=True):
        assert all(
            a[k] == b[k] for k in ("pool", "reverse", "loss", "seal", "expected")
        )
        key = a["pool"], a["reverse"], a["loss"]
        assert key not in pairs
        assert sha256(json.dumps(data[a["pool"]]).encode()).hexdigest() == a["seal"]
        pairs[key] = a, b
    assert len(pairs) == 8 * len(data)
    for arm in [0, 1]:
        for drop in [False, True]:
            counts = Counter()
            for (group, reverse, loss), rows in pairs.items():
                if bool(loss) != drop:
                    continue
                r = rows[arm]
                gold = {i for i, entry in enumerate(data[group]) if entry[0]}
                hits = set(r["hard"])
                assert len(r["calls"]) <= 3 and set(r["expected"]) == gold
                assert len(r["top"]) == len(set(r["top"])) <= 5
                assert hits <= set(r["top"])
                counts.update(
                    expected=len(gold),
                    tp=len(hits & gold),
                    leaks=len(set(r["top"]) - gold),
                    wrong=len(hits - gold),
                    dropped=sum(c[1] == "drop" for c in r["calls"]),
                    errors=sum(c[1] == "live" and c[2] != "OK" for c in r["calls"]),
                )
                if not reverse:
                    alt = pairs[group, True, loss][arm]
                    counts["flips"] += len(set(alt["hard"]) ^ hits)
                    counts["decision_changes"] += sum(
                        x != y
                        for x, y in zip(r["outcomes"], alt["outcomes"], strict=True)
                    )
            print(arm, "loss" if drop else "normal", dict(counts))
    gains = [
        mean(
            len(set(b["hard"]) & set(b["expected"]))
            - len(set(a["hard"]) & set(a["expected"]))
            for (pool, _, loss), (a, b) in pairs.items()
            if pool == group and loss == 0
        )
        for group in data
    ]
    bootstrap = Random(3011)
    samples = sorted(mean(bootstrap.choices(gains, k=len(gains))) for _ in range(10000))
    print("normal delta per group", gains, "paired CI", samples[249], samples[9749])


if __name__ == "__main__":
    compare("unseen.json", "sealed-baseline", "sealed-candidate")
    compare("cases.json", "blind-baseline", "recheck")
    market()
    regression()
