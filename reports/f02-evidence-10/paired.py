"""Freeze publications before scoring. Store hashes and IDs, no bodies."""

import argparse
import asyncio
import contextlib
import hashlib
import io
import json
import os
import sys
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "f02-lease-1225"))
from f02_trial_setup import schedulers
from live import measure, portal


async def run(a):
    old, current = schedulers(a.before.resolve())
    os.environ["F02_PORTAL_LOCAL_PORT"] = str(a.port)
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as c:
        docs, stats = await portal(c, a.area, a.ceiling, 10)
    ids = {r["url"]: r["url"].split(".")[-1] for r, *_ in docs}
    digest = {
        ids[r["url"]]: hashlib.sha256(
            json.dumps([r["title"], b, r["rent_vnd"]]).encode()
        ).hexdigest()
        for r, b, *_ in docs
    }
    lock = a.labels / (a.name + ".json")
    if a.inspect:
        with lock.open("x", encoding="utf8") as f:
            json.dump(
                {
                    "digest": digest,
                    "counts": stats,
                    "observations": {r["url"]: r["observed_at"] for r, *_ in docs},
                },
                f,
                indent=2,
            )
        print(stats)
        for r, b, *_ in docs:
            print(ids[r["url"]], r["title"], b)
        return
    frozen = json.loads(lock.read_text(encoding="utf8"))
    if (
        list(digest.items()) != list(frozen["digest"].items())
        or set(frozen["labels"]) != set(digest)
        or len(docs) != len(ids)
        or len(ids) != len(digest)
    ):
        raise ValueError("Source changed, duplicate ID or unlabeled publication")
    if not docs:
        raise ValueError("Empty sample cannot establish a score")
    a.area += ", Hà Nội"
    for label, api in [("before", old), ("after", current)]:
        if a.variant not in ("both", label):
            continue
        cache = {}
        for rev in [False, True]:
            for loss in range(4):
                stream = io.StringIO()
                with contextlib.redirect_stdout(stream):
                    await measure(api, "linked", docs, a, rev, loss, cache)
                result = json.loads(stream.getvalue())
                result["variant"] = label
                result["by_ad"] = {ids[k]: v for k, v in result["by_ad"].items()}
                for row in result["results"]:
                    row["id"] = ids[row.pop("url")]
                print(json.dumps(result), flush=True)


p = argparse.ArgumentParser()
p.add_argument("before", type=Path)
p.add_argument("name")
p.add_argument("area")
p.add_argument("ceiling", type=int)
p.add_argument("--labels", type=Path, default=HERE)
p.add_argument("--port", type=int, default=17827)
p.add_argument("--inspect", action="store_true")
p.add_argument("--variant", default="both", choices=["before", "after", "both"])
asyncio.run(run(p.parse_args()))
