"""Score Decision-7 on the old post-read regression pool, without contacting providers."""

import json
import os
import statistics
import sys
import time
from pathlib import Path

from baseline import verify

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [
    str(root / "reports/f02-decision"),
    str(root / "backend"),
    str(root / "tools"),
]
os.environ.update(
    F02_DECISION_SUPPORT="1", F02_DECISION_READER="1", F02_DECISION_RANKING="1"
)


def run():
    baseline = verify()
    import grade
    import replay

    from app import research_runtime
    from app.chat_research import JOB_DEADLINE

    measured = {
        "engine": research_runtime.DECISION_REVISION,
        **research_runtime.LIMITS,
        "reader_calls": research_runtime.MODEL_LIMIT,
        "reader_total_s": research_runtime.LOCAL_INFERENCE_SECONDS,
        "job_s": JOB_DEADLINE,
    }
    if any(baseline[k] != v for k, v in measured.items()):
        raise SystemExit("Decision-7 budget mismatch")

    by_split = {}
    for case in replay.pools():
        start = time.perf_counter()
        output = replay.run(case)
        elapsed = (time.perf_counter() - start) * 1000
        score = grade.score(case, output)
        by_split.setdefault(case["split"], []).append({**score, "elapsed": elapsed})
    for name, rows in by_split.items():
        summary = {
            k: sum(r[k] for r in rows) for k in ("verified", "false_hard", "violations")
        }
        summary.update(
            {
                k: round(statistics.mean(r[k] for r in rows if r[k] is not None), 4)
                for k in ("ndcg", "recall")
            }
        )
        times = [r["elapsed"] for r in rows]
        print(
            name,
            len(rows),
            json.dumps(summary),
            "p50/p95 ms",
            round(statistics.median(times), 2),
            round(statistics.quantiles(times, n=20, method="inclusive")[-1], 2),
        )


if __name__ == "__main__":
    run()
