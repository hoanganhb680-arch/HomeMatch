"""Make a ranking-blind packet from the union of discoveries and outside-pool samples."""

import argparse
import hashlib
import json
from pathlib import Path

from f02_blind_gate import ROOT, by_key, read_lines


def packet(runs, evidence, scenarios, seed):
    documents = by_key(evidence, lambda row: (row["case"], row["doc"]))
    cases = by_key(scenarios, lambda row: row["id"])
    required = {(run["case"], doc) for run in runs for doc in run["documents"]}
    missing = required - documents.keys()
    if missing:
        raise ValueError(f"{len(missing)} discovered listings lack source records")
    rows = []
    # Include every supplied non-top or sampled outside document. Strip system conclusions.
    for (case, doc), observation in documents.items():
        if (
            not observation["source"]
            or not observation["url"]
            or not observation["observed_at"]
        ):
            raise ValueError("source, URL and observation time are required")
        rows.append(
            {
                "case": case,
                "doc": doc,
                "need": cases[case]["need"],
                **{
                    key: observation[key]
                    for key in ("source", "url", "observed_at", "facts")
                },
            }
        )
    return sorted(
        rows,
        key=lambda r: hashlib.sha256(
            json.dumps([seed, r["case"], r["doc"]]).encode()
        ).digest(),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("runs", type=Path)
    p.add_argument("observations", type=Path)
    p.add_argument("--seed", required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    rows = packet(
        read_lines(args.runs),
        read_lines(args.observations),
        read_lines(ROOT / "scenarios.jsonl"),
        args.seed,
    )
    args.output.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), "utf8"
    )
