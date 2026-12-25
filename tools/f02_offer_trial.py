"""Paired public-source benchmark. Only anonymous result keys persist after adjudication."""

import asyncio
import json
from pathlib import Path

import httpx
from f02_evidence_trial import ROOT, run, write
from f02_normalized_trial import Live, Observer
from f02_trial_setup import lock_trial, run_trial, schedulers

REPORT = ROOT / "reports/f02-offer-harness"


async def collect(old, out, port):
    out.mkdir(exist_ok=False)
    previous, current = schedulers(old)
    cases = json.loads((REPORT / "holdout.json").read_text("utf8"))
    arms = [
        (previous, "baseline", "baseline", None),
        (previous, "prior", "normalized", None),
        (current, "normalized", "normalized", None),
        (current, "rotation", "normalized", "schedule"),
    ]
    lock_trial(
        old, out, REPORT, __file__, list(Path(__file__).parent.glob("f02_*score.py"))
    )
    pool = {}
    rows = []
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as upstream:
        live = Live(upstream)
        async with httpx.AsyncClient(transport=httpx.MockTransport(live)) as client:
            for i, criteria in enumerate(cases, 1):
                live.cache.clear()
                observer = Observer()
                for api, arm, engine, ablate in arms:
                    result = await run(
                        api,
                        arm,
                        engine,
                        ablate,
                        f"new-{i:02}",
                        criteria,
                        client,
                        pool,
                        port,
                        observer=observer,
                    )
                    rows.append(result)
                observer.complete(pool)
                write(out, "key", rows)
                write(out, "pool", pool)
                write(
                    out,
                    "wire",
                    {"requests": live.count, "limited": sorted(live.limited)},
                )
                print(i, len(pool), live.count, flush=True)
                arms = arms[1:] + arms[:1]
                await asyncio.sleep(1)


if __name__ == "__main__":
    run_trial(collect)
