"""Collect paired arms and blinded observations on predeclared snapshots, with an ephemeral shared capture."""

import argparse
import asyncio
import json
import tempfile
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from f02_blind_gate import ROOT, evaluate, read_lines
from f02_blind_pool import packet
from f02_discovery_trial import trial


def write_lines(path, rows):
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), "utf8"
    )


def release_report(out, judgments):
    cases = read_lines(ROOT / "scenarios.jsonl")
    runs = read_lines(out / "runs.jsonl")
    rows = read_lines(out / "packet.jsonl")
    split = {s["id"]: s["split"] for s in cases}
    documents = {
        part: {r["doc"] for r in rows if split[r["case"]] == part}
        for part in ("dev", "holdout")
    }
    overlap = documents["dev"] & documents["holdout"]
    # Keep the original ranked pool intact. This subset is for blind review only.
    unseen = [
        r
        for r in rows
        if split[r["case"]] == "holdout" and r["doc"] not in documents["dev"]
    ]
    write_lines(out / "holdout-unseen.jsonl", unseen)
    comparisons = {}
    serving_comparison = any(row["arm"] == "serving" for row in runs)
    primary = ["frozen", "round_robin"]
    if serving_comparison:
        primary.append("serving")
    ablations = (
        []
        if serving_comparison
        else ["without_geo", "without_unit_resolution", "without_adaptive_schedule"]
    )
    for reference in [*primary, *ablations]:
        result = evaluate(cases, runs, judgments, "adaptive", reference)
        comparisons[reference] = {k: v for k, v in result.items() if k != "problems"}
        comparisons[reference]["blockers"] = sorted(set(result["problems"]))
    indexed = {(r["case"], r["arm"]): r for r in runs}
    dev_comparisons = []
    for case in cases:
        if case["split"] != "dev":
            continue
        before, after = [indexed[case["id"], arm] for arm in ("frozen", "adaptive")]
        dev_comparisons.append(
            {
                "case": case["id"],
                "frozen_top": len(before["top5"]),
                "adaptive_top": len(after["top5"]),
                "additional_top_urls": len(set(after["top5"]) - set(before["top5"])),
            }
        )
    report = {
        "runs": len(runs),
        "pool_case_documents": len(rows),
        "distinct_publications": len(set.union(*documents.values())),
        "cross_split_publications": len(overlap),
        "unseen_holdout_publications": len({r["doc"] for r in unseen}),
        "unseen_holdout_case_documents": len(unseen),
        "unseen_holdout_cases": len({r["case"] for r in unseen}),
        "independent_judgments": len(judgments),
        "source_counts_by_case_document": dict(Counter(r["source"] for r in rows)),
        "case_documents_with_source_unit_id": sum(
            bool(r["facts"].get("physical_unit")) for r in rows
        ),
        "model_decisions": sum(r["usage"]["model_decisions"] for r in runs),
        "dev_comparisons": dev_comparisons,
        "paired": comparisons,
        "promote": all(comparisons[name]["promote"] for name in primary),
    }
    (out / "release.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf8"
    )


async def collect(
    out, profiles, endpoint, serving_comparison=False, authorized_inventory=False
):
    if authorized_inventory and out.resolve().is_relative_to(ROOT.parents[1]):
        raise ValueError(
            "Store authorized workspace evaluation artifacts outside the repository"
        )
    runs, observations, summaries = [], [], []
    saved = {}
    with tempfile.TemporaryDirectory() as temp:
        for entry in profiles:
            document = entry["profile"]
            items = document["items"]
            area = (
                items.get("location.area") or items.get("location.anchor") or {}
            ).get("value", "")
            cap = items.get("budget.max", {}).get("value")
            args = SimpleNamespace(
                case=entry["case"],
                area=area,
                ceiling=cap,
                schedulers=True,
                serving_comparison=serving_comparison,
                authorized_inventory=authorized_inventory,
                endpoint=endpoint,
                blind_dir=Path(temp),
            )
            report = await trial(args, document, saved)
            runs.extend(read_lines(Path(temp) / "runs.jsonl"))
            observations.extend(read_lines(Path(temp) / "observations.jsonl"))
            summaries.append(
                {
                    "case": args.case,
                    "arms": {
                        k: {
                            "returned": len(v["top"]),
                            "usage": v["usage"],
                            "sources": v["sources"],
                            "elapsed_s_including_replay": v["seconds_including_replay"],
                            "first_result_s_including_replay": v[
                                "first_result_s_including_replay"
                            ],
                            "blocked": v["blocked_by_budget"],
                        }
                        for k, v in report["arms"].items()
                    },
                }
            )
            print(args.case, flush=True)
    out.mkdir(parents=True, exist_ok=True)
    write_lines(out / "runs.jsonl", runs)
    write_lines(
        out / "packet.jsonl",
        packet(runs, observations, read_lines(ROOT / "scenarios.jsonl"), "m5-pool-1"),
    )
    write_lines(out / "collection.jsonl", summaries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--endpoint", default="")
    parser.add_argument(
        "--serving-comparison",
        action="store_true",
        help="Compare frozen, serving baseline, round robin and adaptive on one capture.",
    )
    parser.add_argument(
        "--authorized-inventory",
        action="store_true",
        help="Include a workspace licensed for benchmark collection and retention; choose a private output directory.",
    )
    parser.add_argument("--score-only", action="store_true")
    parser.add_argument("--judgments", type=Path)
    args = parser.parse_args()
    if not args.score_only:
        asyncio.run(
            collect(
                args.output,
                read_lines(ROOT / "eval-profiles.jsonl"),
                args.endpoint,
                args.serving_comparison,
                args.authorized_inventory,
            )
        )
    release_report(
        args.output,
        read_lines(args.judgments) if args.judgments else [],
    )
