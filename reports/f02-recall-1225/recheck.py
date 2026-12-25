"""Re-run one arm against existing blind labels. Keep new evidence unjudged."""

import argparse
import asyncio
import json
import os
from pathlib import Path

import httpx
from f02_source_trial import Live, SourceObserver, run, sha, write
from probe import HOLDOUT

from app import research_scheduler as api


async def run_recheck(args):
    for k in list(os.environ):
        if k.startswith(("F02_", "GOOGLE_", "GEMINI_", "GIAYTONHA_")):
            del os.environ[k]
    os.environ["F02_READER_POLICY"] = "compact"
    queries = json.loads((HOLDOUT / "queries.json").read_text("utf8"))
    args.out.mkdir(exist_ok=False)
    write(
        args.out,
        "manifest",
        {
            "files": {f.name: sha(f) for f in Path(api.__file__).parent.glob("*.py")},
            "labels": sha(HOLDOUT / "labels.json"),
            "queries": sha(HOLDOUT / "queries.json"),
            "scorer": sha(HOLDOUT.parents[2] / "tools/f02_pilot_score.py"),
            "script": sha(Path(__file__)),
        },
    )
    obs = SourceObserver()
    rows = []
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as upstream:
        live = Live(upstream)
        live.limited.update(args.skip_host)
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(live), event_hooks={"response": [obs.capture]}
        ) as shared:
            for n, criteria in enumerate(queries, 1):
                live.cache.clear()
                r = await run(
                    api,
                    "candidate",
                    "normalized",
                    None,
                    str(n),
                    criteria,
                    shared,
                    {},
                    args.port,
                    observer=obs,
                )
                r["timings"] = [
                    {
                        k: v
                        for k, v in e.items()
                        if k in {"task", "tokens", "status", "elapsed_ms", "failure"}
                    }
                    for e in obs.search.model.events
                ]
                rows.append(r)
                write(args.out, "candidate", rows)
                write(args.out, "wire", {"limited": sorted(live.limited), "requests": live.count})
                print(n, len(r["top"]), r["model"], flush=True)
                await asyncio.sleep(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", required=True, type=int)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--live", required=True, action="store_true")
    p.add_argument("--skip-host", action="append", default=[])
    asyncio.run(run_recheck(p.parse_args()))
