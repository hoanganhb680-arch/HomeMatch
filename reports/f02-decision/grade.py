"""Paired masked scoring. Group reader replicates separately from room counts."""

import json
import math
import random
import statistics
from pathlib import Path

from pool import pools

ROOT = Path(__file__).parent


def load(name):
    return json.loads((ROOT / (name + "-pool.json")).read_text())


def score(case, output):
    grades = {x["key"]: x["grade"] for x in case["items"]}
    assert len(output) <= 5 and len({k for k, _ in output}) == len(output)
    hard = {k for k, m in output if m == "MATCHES_LISTING"}
    valid = {k for k, g in grades.items() if g == 2}

    def dcg(seq):
        return sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(seq))

    best = dcg(sorted(grades.values(), reverse=True)[:5])
    return {
        "verified": len(hard & valid),
        "false_hard": len(hard - valid),
        "violations": sum(grades[k] == 0 for k, _ in output),
        "recall": len({k for k, _ in output} & valid) / len(valid) if valid else None,
        "ndcg": dcg([grades[k] for k, _ in output]) / best if best else None,
    }


def compare():
    rng = random.Random(456)
    a, b = load("baseline"), load("candidate")
    cases = list(pools())
    assert len(a) == len(b) == len(cases)
    pairs = []
    for case, x, y in zip(cases, a, b):
        order = [0, 1]
        rng.shuffle(order)
        masked = [score(case, [x, y][i]) for i in order]
        pairs.append((case["split"], masked[order.index(0)], masked[order.index(1)]))
    for split in ("dev", "holdout"):
        rows = [(x, y) for name, x, y in pairs if name == split]
        diff = [y["verified"] - x["verified"] for x, y in rows]
        samples = sorted(
            statistics.mean(rng.choices(diff, k=len(rows))) for _ in range(10000)
        )
        print(
            split,
            len(rows),
            "mean delta 95% CI",
            statistics.mean(diff),
            samples[249],
            samples[9749],
        )
        for arm in zip(*rows):
            print(
                {
                    k: round(
                        (statistics.mean if k in {"ndcg", "recall"} else sum)(
                            x[k] for x in arm if x[k] is not None
                        ),
                        4,
                    )
                    for k in arm[0]
                }
            )


if __name__ == "__main__":
    compare()
