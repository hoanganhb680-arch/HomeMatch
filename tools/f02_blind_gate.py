"""Evaluate paired blind judgments. Room identity and HARD labels come from the reviewers."""

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1] / "reports/f02-research-engine"


def read_lines(path):
    return [
        json.loads(line) for line in path.read_text("utf8").splitlines() if line.strip()
    ]


def by_key(rows, key):
    result = {}
    for row in rows:
        identity = key(row)
        if identity in result:
            raise ValueError(f"duplicate record: {identity}")
        result[identity] = row
    return result


def paired_interval(deltas):
    rng = random.Random(73410)
    draws = sorted(mean(rng.choices(deltas, k=len(deltas))) for _ in range(10000))
    return draws[249], draws[9749]


def text_id(value):
    return value.strip().casefold() if isinstance(value, str) else ""


def evaluate(scenarios, runs, judgments, candidate, reference, *, verified=False):
    """Select the protocol explicitly. Arm names are opaque in blinded experiments."""
    if candidate == reference:
        raise ValueError("choose different arms")
    scenarios = by_key(scenarios, lambda s: s["id"])
    families = defaultdict(set)
    for s in scenarios.values():
        families[s["family"]].add(s["split"])
    if any(len(splits) != 1 for splits in families.values()):
        raise ValueError("scenario family crosses splits")
    publications = defaultdict(set)
    for run in runs:
        for doc in run["documents"]:
            publications[doc].add(scenarios[run["case"]]["split"])
    overlap = sum(len(splits) > 1 for splits in publications.values())
    labels = by_key(judgments, lambda j: (j["case"], j["doc"]))
    clusters = defaultdict(set)
    for j in judgments:
        if j["room"]:
            clusters[j["room"]].add(scenarios[j["case"]]["split"])
    if any(len(splits) != 1 for splits in clusters.values()):
        raise ValueError("adjudicated room crosses splits")
    attempts = by_key(runs, lambda r: (r["case"], r["arm"]))
    protocol = json.loads((ROOT / "protocol.json").read_text("utf8"))
    caps = protocol["caps_per_scenario"]
    required = protocol["split"]["holdout"]
    problems, pairs, top_pairs = [], [], []
    grouped = defaultdict(list)
    coverage = []
    if verified:
        caps = dict(caps, model_decisions=3)
    if overlap:
        problems.append(f"{overlap} publications cross the dev and holdout splits")
    unjudged = set()
    unknown_rooms = set()
    room_families = defaultdict(set)
    confirmed_pairs = []
    for case, spec in scenarios.items():
        if spec["split"] != "holdout":
            continue
        arms = [attempts.get((case, arm)) for arm in (reference, candidate)]
        if not all(arms):
            problems.append(f"{case}: missing paired run")
            continue
        if any(
            k not in arms[0] or k not in arms[1] or arms[0][k] != arms[1][k]
            for k in ("capture_id", "environment_id", "hard_fields")
        ):
            problems.append(f"{case}: inconsistent paired inputs")
            continue
        if not arms[0].get("capture_id") or not arms[0].get("environment_id"):
            problems.append(f"{case}: missing paired capture metadata")
        totals, top, confirmed = [], [], []
        for arm in arms:
            usage = arm["usage"]
            if verified:
                if not arm.get("hard_fields") or len(arm["hard_fields"]) != len(
                    set(arm["hard_fields"])
                ):
                    problems.append(f"{case}: no HARD criteria for this metric")
                if any(
                    arm["safety"].get(k) != 0
                    for k in (
                        "deferred_jobs",
                        "privacy_errors",
                        "after_cancel",
                        "source_instructions",
                    )
                ):
                    problems.append(
                        f"{case}: missing verified safety evidence or violation"
                    )
                if (
                    type(usage.get("model_http_attempts")) is not int
                    or type(usage.get("model_decisions")) is not int
                    or not 0
                    <= usage["model_decisions"]
                    <= usage["model_http_attempts"]
                    <= caps["model_decisions"]
                ):
                    problems.append(f"{case}: missing or excessive model attempts")
            if any(
                type(usage.get(k)) not in ((int, float) if k.endswith("_s") else (int,))
                or not 0 <= usage[k] <= cap
                for k, cap in caps.items()
            ):
                problems.append(f"{case}: missing usage or exceeded budget")
            if any(
                arm["safety"].get(k) != 0
                for k in ("duplicate_jobs", "stale_results", "false_merges")
            ):
                problems.append(f"{case}: missing safety evidence or violation")
            docs = arm["documents"]  # doc id -> HARD fields the system marked PASS
            ranks = arm["top5"]
            if (
                len(ranks) > 5
                or len(set(ranks)) != len(ranks)
                or not set(ranks) <= docs.keys()
            ):
                raise ValueError(f"{case}: invalid ranking")
            rooms, shortlist, confirmed_top = set(), set(), set()
            ranked_units = set()
            for doc, claims in docs.items():
                j = labels.get((case, doc))
                if j is None:
                    unjudged.add((case, doc))
                    continue
                hard = j["hard"]
                if not text_id(j.get("reviewer")) or any(
                    not text_id(j.get("basis", {}).get(k))
                    for k, v in hard.items()
                    if v in {"PASS", "FAIL"}
                ):
                    problems.append(
                        f"{case}/{doc}: missing reviewer or criterion evidence"
                    )
                if set(hard) != set(arm["hard_fields"]) or not set(hard.values()) <= {
                    "PASS",
                    "UNKNOWN",
                    "CONFLICT",
                    "FAIL",
                }:
                    problems.append(f"{case}/{doc}: incomplete criterion judgments")
                    continue
                if not set(claims) <= {
                    key for key, value in hard.items() if value == "PASS"
                }:
                    problems.append(f"{case}/{doc}: unsupported HARD claim")
                if doc in ranks and "FAIL" in hard.values():
                    problems.append(f"{case}/{doc}: HARD violation in Top 5")
                if (j["disputed"] or j["possible_merge"]) and (
                    not text_id(j.get("adjudicator"))
                    or text_id(j["reviewer"]) == text_id(j["adjudicator"])
                ):
                    problems.append(f"{case}/{doc}: independent review missing")
                if verified and text_id(j["room"]):
                    room_families[j["room"]].add(spec["family"])
                    if doc in ranks:
                        if j["room"] in ranked_units:
                            problems.append(f"{case}: same room repeated in Top 5")
                        ranked_units.add(j["room"])
                if not text_id(j["room"]):
                    unknown_rooms.add((case, doc))
                elif verified and (
                    not text_id(j.get("identity_basis"))
                    or j.get("available") not in ("UNKNOWN", "YES", "NO")
                ):
                    problems.append(
                        f"{case}/{doc}: missing identity or availability evidence"
                    )
                elif verified and j.get("available") == "NO":
                    if doc in ranks:
                        problems.append(f"{case}/{doc}: unavailable in shortlist")
                elif all(v == "PASS" for v in hard.values()):
                    rooms.add(j["room"])
                    if doc in ranks:
                        shortlist.add(j["room"])
                        if set(claims) == set(hard):
                            confirmed_top.add(j["room"])
            totals.append(len(rooms))
            top.append(len(shortlist))
            confirmed.append(len(confirmed_top))
        confirmed_pairs.append(confirmed[1] - confirmed[0])
        pairs.append(totals[1] - totals[0])
        top_pairs.append(top[1] - top[0])
        coverage.append(int(top[1] > 0) - int(top[0] > 0))
        grouped[spec["family"]].append(
            (pairs[-1], top_pairs[-1], coverage[-1], confirmed_pairs[-1])
        )
    scoreable = bool(pairs) and not unjudged
    if verified and any(len(families) > 1 for families in room_families.values()):
        problems.append("room overlap between holdout families requires regrouping")
    if verified and len(grouped) < required:
        problems.append("insufficient independent holdout families")
    if verified and unknown_rooms:
        problems.append("unresolved identities require separate reporting")
    family_scores = [
        tuple(mean(values) for values in zip(*rows)) for rows in grouped.values()
    ]
    if verified and scoreable:
        pairs, top_pairs, coverage, confirmed_pairs = map(list, zip(*family_scores))
        if mean(confirmed_pairs) < 0 or (
            mean(top_pairs) > 0 and mean(confirmed_pairs) <= 0
        ):
            problems.append("Top 5 gain lacks supported HARD claims")
    interval = paired_interval(pairs) if scoreable else None
    if (len(pairs) < required if verified else len(pairs) != required) or unjudged:
        problems.append("incomplete independent holdout")
    return {
        "pairs": len(pairs),
        "mean_delta": mean(pairs) if scoreable else None,
        "paired_95": interval,
        "confirmed_top5_delta": mean(confirmed_pairs) if scoreable else None,
        "top5_delta": mean(top_pairs) if scoreable else None,
        "families": len(grouped),
        "coverage_delta": mean(coverage) if scoreable else None,
        "top5_95": paired_interval(top_pairs) if scoreable else None,
        "unjudged": len(unjudged),
        "unknown_identity": len(unknown_rooms),
        "problems": problems,
        "promote": bool(
            not problems
            and interval
            and interval[0] > 0
            and mean(top_pairs) >= 0
            and (not verified or mean(coverage) >= 0)
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("runs", type=Path)
    parser.add_argument("judgments", type=Path)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--reference", required=True)
    parser.add_argument(
        "--verified",
        action="store_true",
        help="Compatibility flag. Release CLI always checks evidence.",
    )
    parser.add_argument("--scenarios", type=Path, default=ROOT / "scenarios.jsonl")
    args = parser.parse_args()
    print(
        json.dumps(
            evaluate(
                read_lines(args.scenarios),
                read_lines(args.runs),
                read_lines(args.judgments),
                args.candidate,
                args.reference,
                verified=True,
            ),
            indent=2,
        )
    )
