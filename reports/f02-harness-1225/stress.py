"""Isolated failure experiment on prior blind labels. Never store the evidence pool."""

import argparse
import asyncio
import importlib
import json
import os
import sys
from collections import Counter
from pathlib import Path

import httpx
from f02_source_trial import Live, SourceObserver, run

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "holdout"


class LostReply(SourceObserver):
    def watch(self, search, result):
        super().watch(search, result)
        invoke = search.model.local
        assert invoke is not None
        first = True

        async def drop(task, data, schema):
            nonlocal first
            if first:
                first = False
                raise httpx.ReadTimeout("controlled first lost reply")
            return await invoke(task, data, schema)

        search.model.local = drop


def sample(results):
    # Equal count per first task in original query order, regardless of scores.
    groups = {}
    for row in results:
        if row["arm"] == "prior" and row["timings"]:
            task = row["timings"][0]["task"]
            if task in {"local_screen", "local_tenure"}:
                groups.setdefault(task, []).append(row["case"])
    n = min(map(len, groups.values()))
    return sorted((c for g in groups.values() for c in g[:n]), key=int)


async def main(args):
    for k in list(os.environ):
        if k.startswith(("F02_", "GOOGLE_", "GEMINI_", "GIAYTONHA_")):
            del os.environ[k]
    os.environ["F02_READER_POLICY"] = "compact"
    sys.path.insert(0, str(args.prior.parent))
    prior = importlib.import_module(args.prior.name + ".app.research_scheduler")
    new = importlib.import_module("app.research_scheduler")
    assert Path(prior.__file__).resolve().parent == args.prior / "app"
    assert Path(new.__file__).resolve().parent == ROOT.parents[1] / "backend/app"
    arms = [(prior, "prior"), (new, "candidate")]
    labels = json.loads((DATA / "labels.json").read_text())
    queries = json.loads((DATA / "queries.json").read_text("utf8"))
    cases = sample(json.loads((DATA / "results.json").read_text("utf8")))
    obs = LostReply()
    results = []
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as client:
        live = Live(client)
        live.limited.update(args.skip_host)
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(live), event_hooks={"response": [obs.capture]}
        ) as shared:
            for case in cases:
                live.cache.clear()
                for api, arm in arms:
                    r = await run(
                        api,
                        arm,
                        "normalized",
                        None,
                        case,
                        queries[int(case) - 1],
                        shared,
                        {},
                        args.port,
                        observer=obs,
                    )
                    events = obs.search.model.events
                    assert len(events) <= 3
                    results.append(
                        {
                            "case": case,
                            "arm": arm,
                            "top": r["top"],
                            "asserted": r["asserted"],
                            "calls": [[e["task"], e["status"], e.get("failure")] for e in events],
                            "codes": dict(
                                Counter(labels.get(k, {}).get("status", "M") for k in r["top"])
                            ),
                            "error": r.get("error"),
                            "reads": r["reads"],
                        }
                    )
                arms.reverse()
                print(case, flush=True)
                await asyncio.sleep(1)
    print("requests", live.count)
    (ROOT / "stress.json").write_text(
        json.dumps({"requests": live.count, "results": results}, indent=1), encoding="utf8"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--prior", type=Path, required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--skip-host", action="append", default=[])
    p.add_argument("--live", action="store_true", required=True)
    asyncio.run(main(p.parse_args()))
