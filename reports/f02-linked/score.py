"""Summarize repeated synthetic opportunities, failures and order sensitivity."""

import json
import sys
from collections import Counter
from pathlib import Path


def summarize(path):
    raw = [json.loads(s) for s in path.read_text(encoding="utf8").splitlines()]
    rows = {(r["pool"], r["reverse"], r["loss"]): r for r in raw}
    assert len(rows) == len(raw)
    for failed in (False, True):
        counts = Counter()
        for (name, reverse, loss), r in rows.items():
            if bool(loss) != failed:
                continue
            expected, top, hard = (set(r[k]) for k in ("expected", "top", "hard"))
            assert hard <= top and len(top) <= 5 and len(r["tasks"]) <= 3
            if not reverse:
                other = rows[name, True, loss]
                counts["pairs"] += 1
                counts["changed"] += int(set(other["top"]) != top)
            counts.update(
                slots=min(5, len(expected)),
                correct=len(top & expected),
                unsafe=len(top - expected),
                hard=len(hard & expected),
                false_hard=len(hard - expected),
                faults=sum(t[2] == "drop" for t in r["tasks"]),
                unexpected=sum(t[2] != "drop" and t[1] != "OK" for t in r["tasks"]),
            )
        print(path.name, "loss" if failed else "clean", dict(counts))


if __name__ == "__main__":
    for name in sys.argv[1:]:
        summarize(Path(name))
