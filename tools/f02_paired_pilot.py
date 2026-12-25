"""Local-only paired discovery trial. Blind evidence goes to the reviewer on stdout only."""

import argparse
import asyncio
import importlib
import json
import os
import sys
from pathlib import Path

import httpx
from f02_source_trial import ROOT, Live, SourceObserver, run, write
from f02_trial_setup import schedulers, sha


async def compare(args):
    old, new = schedulers(args.old)
    arms = [
        (old, "frozen", "standard", None),
        (new, "safety", "standard", None),
        (new, "rotation", "compact", "schedule"),
        (new, "candidate", "compact", None),
    ]
    folders = {"old": args.old / "app", "trial": ROOT / "backend/app"}
    if args.prior:
        sys.path.insert(0, str(args.prior.parent))
        prior = importlib.import_module(args.prior.name + ".app.research_scheduler")
        assert Path(prior.__file__).resolve().parent == args.prior / "app"
        arms[1:3] = [(prior, "prior", "compact", None)]
        folders["prior"] = args.prior / "app"
    queries = json.loads(args.queries.read_text("utf8"))
    args.out.mkdir(exist_ok=False)
    write(
        args.out,
        "manifest",
        {
            "queries": sha(args.queries),
            "protocol": sha(Path(__file__)),
            "setup": sha(ROOT / "tools/f02_trial_setup.py"),
            "scorer": sha(ROOT / "tools/f02_pilot_score.py"),
            "arms": [a[1] for a in arms],
            "disabled_hosts": args.skip_host,
            "apps": {
                name: {f.name: sha(f) for f in folder.glob("*.py")}
                for name, folder in folders.items()
            },
            "limits": {"discovery": 5, "detail": 6, "model": 3, "deadline_s": 45},
        },
    )
    obs = SourceObserver()
    results = []
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as upstream:
        live = Live(upstream)
        live.limited.update(args.skip_host)
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(live), event_hooks={"response": [obs.capture]}
        ) as client:
            for i, criteria in enumerate(queries, 1):
                live.cache.clear()
                pool = {}
                for api, arm, policy, ablate in arms:
                    os.environ["F02_READER_POLICY"] = policy
                    result = await run(
                        api,
                        arm,
                        "normalized",
                        ablate,
                        str(i),
                        criteria,
                        client,
                        pool,
                        args.port,
                        observer=obs,
                    )
                    result["timings"] = [
                        {
                            k: v
                            for k, v in e.items()
                            if k
                            in {
                                "task",
                                "tokens",
                                "status",
                                "elapsed_ms",
                                "prompt_ms",
                                "predicted_ms",
                                "failure",
                            }
                        }
                        for e in obs.search.model.events
                    ]
                    results.append(result)
                # Only hashes and measurements persist. Exclude method, rank and model outcomes.
                write(args.out, "results", results)
                write(
                    args.out,
                    "wire",
                    {"requests": live.count, "limited": sorted(live.limited)},
                )
                print(
                    json.dumps(
                        [i, criteria, dict(sorted(pool.items()))], ensure_ascii=False
                    ),
                    flush=True,
                )
                arms = arms[1:] + arms[:1]
                await asyncio.sleep(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("old", "queries", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--prior", type=Path)
    p.add_argument("--skip-host", action="append", default=[])
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--live", action="store_true", required=True)
    asyncio.run(compare(p.parse_args()))
