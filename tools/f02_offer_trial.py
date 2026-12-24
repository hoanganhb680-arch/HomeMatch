"""Paired public-source benchmark. Only anonymous result keys persist after adjudication."""

import argparse
import asyncio
import hashlib
import importlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx
from f02_evidence_trial import ROOT, run, write
from f02_normalized_trial import Live, Observer

REPORT = ROOT / "reports/f02-offer-harness"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


async def collect(old, out, port):
    for key in list(os.environ):
        if key.startswith(("F02_", "GEMINI_", "GOOGLE_", "GIAYTONHA_")):
            del os.environ[key]
    out.mkdir(exist_ok=False)
    sys.path[:0] = [str(old.parent), str(ROOT / "backend")]
    previous = importlib.import_module(old.name + ".app.research_scheduler")
    current = importlib.import_module("app.research_scheduler")
    assert Path(previous.__file__).resolve().parent == old / "app"
    cases = json.loads((REPORT / "holdout.json").read_text("utf8"))
    arms = [
        (previous, "baseline", "baseline", None),
        (previous, "prior", "normalized", None),
        (current, "normalized", "normalized", None),
        (current, "rotation", "normalized", "schedule"),
    ]
    paths = {"before": old / "app", "after": ROOT / "backend/app"}
    lock = {
        name: {p.name: sha(p) for p in folder.glob("*") if p.suffix in {".py", ".json"}}
        for name, folder in paths.items()
    }
    lock["protocol"] = {
        p.name: sha(p)
        for p in [
            Path(__file__),
            REPORT / "protocol.md",
            REPORT / "holdout.json",
            *Path(__file__).parent.glob("f02_*score.py"),
            ROOT / "tools/f02_normalized_trial.py",
            ROOT / "tools/f02_evidence_trial.py",
            ROOT / "docs/f02-source-permissions.md",
        ]
    }
    lock["started"] = datetime.now(UTC).isoformat()
    write(out, "lock", lock)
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
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--live", required=True, action="store_true")
    args = parser.parse_args()
    asyncio.run(collect(args.before.resolve(), args.output, args.port))
