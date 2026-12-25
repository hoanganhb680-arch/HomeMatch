"""Micro precision and recall over unique displayed positions within a labelled batch."""

import json
import sys
from pathlib import Path


def measure(path):
    labels = {}
    tp = fp = fn = calls = matched = 0
    for line in path.read_text("utf-8-sig").splitlines():
        row = json.loads(line)
        truth, shown = set(row["expected"]), set(row["shown"])
        ids = set(range(len(row["reasons"])))
        if not truth | shown <= ids or row["batch"] in labels:
            raise ValueError("unknown offer or repeated batch")
        if len(shown) != len(row["shown"]) or len(shown) > 5 or len(row["calls"]) > 3:
            raise ValueError("duplicate, overlong list or call overrun")
        labels[row["batch"]] = (truth, len(ids))
        tp += len(shown & truth)
        fp += len(shown - truth)
        fn += len(truth - shown)
        calls += len(row["calls"])
        matched += row["confirmed"]
    if not labels:
        raise ValueError("empty run")
    print(
        path.name,
        f"TP={tp} FP={fp} FN={fn} calls={calls} claimed_matches={matched}",
        f"precision={tp / (tp + fp):.2%}" if tp + fp else "precision=n/a",
        f"recall={tp / (tp + fn):.2%}" if tp + fn else "recall=n/a",
    )
    return labels


if __name__ == "__main__":
    before, after = map(Path, sys.argv[1:])
    if measure(before) != measure(after):
        raise ValueError("different label pools")
