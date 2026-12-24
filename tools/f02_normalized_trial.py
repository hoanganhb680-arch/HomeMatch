"""One live response per request per case. Blind review packets are temporary."""

import argparse
import asyncio
import hashlib
import importlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import httpx
from f02_evidence_trial import ROOT, frozen, run, write

REPORT = ROOT / "reports/f02-norm-1224"


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:16]


def verify(snapshot, report=REPORT):
    for name, sha in json.loads((report / "lock.json").read_text("utf8")).items():
        root = {
            "f02_normalized_score.py": ROOT / "tools",
            "f02_evidence_score.py": ROOT / "tools",
            "f02-source-permissions.md": ROOT / "docs",
        }.get(name, snapshot / "prior/app" if name.endswith(".py") else report)
        if name == "protocol.md":
            sha = (report / "protocol-before-run.sha256").read_text().split()[0]
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != sha:
            raise ValueError(f"Lock mismatch {name}")


class Observer:
    def __init__(self):
        self.material = {}
        self.views = {}

    def watch(self, search, result):
        from app.research_intelligence import sensitive

        self.material.clear()
        self.result = result
        result["price_proof"] = []
        self.sensitive = sensitive
        if not hasattr(search, "read_document"):
            return
        original = search.read_document

        async def capture(row, body, **kw):
            if body and not sensitive(body):
                version = (row.source, row.publication_id, row.url, row.observed_at)
                self.material.setdefault(version, {})[digest(body)] = (
                    body[:180],
                    len(body) > 180,
                )
            return await original(row, body, **kw)

        search.read_document = capture

    def packet(self, pool, case, criteria, row):
        cluster = digest([row.url, row.room_code])
        # Never borrow a newer text from another arm or silently overwrite a conflicting view.
        version = (row.source, row.publication_id, row.url, row.observed_at)
        bodies = self.material.get(version, {})
        facts = {
            k: v
            for k, v in row.model_dump().items()
            if v is not None
            and k
            in {
                "source",
                "published_ward",
                "published_district",
                "published_region",
                "published_locality",
                "floor_area_m2",
                "published_monthly_vnd",
                "price_quote",
                "area_excerpt",
                "title",
                "detail_price_quote",
                "range_card",
            }
            and (not isinstance(v, str) or len(v) <= 180 and not self.sensitive(v))
        }
        key = digest([case, cluster, facts, sorted(bodies)])
        if row.evidence == "MONTHLY_MENTION" and row.detail_price_quote:
            self.result["price_proof"].append(key)
        pool[key] = {
            "case": case,
            "cluster": cluster,
            "criteria": criteria,
            "facts": facts,
        }
        if len(bodies) == 1:
            self.views[key] = next(iter(bodies.values()))
        return key

    def complete(self, pool):
        for key, material in self.views.items():
            pool[key]["context"], pool[key]["partial"] = material


class Live:
    def __init__(self, client):
        self.client = client
        self.limited = set()
        self.count = 0
        self.cache = {}

    async def __call__(self, request):
        host = request.url.host
        key = (
            request.method,
            str(request.url),
            request.content,
            request.headers.get("accept"),
        )
        if key not in self.cache:
            if host in self.limited:
                return httpx.Response(429)
            self.count += 1
            self.cache[key] = asyncio.create_task(self.client.send(request))
        resp = await self.cache[key]
        if resp.status_code in {402, 429}:
            self.limited.add(host)
        return httpx.Response(
            resp.status_code,
            content=resp.content,
            headers={
                k: v
                for k, v in resp.headers.items()
                if k in {"content-type", "cache-control"}
            },
        )


async def main(args):
    for k in list(os.environ):
        if k.startswith(("F02_", "GOOGLE_", "GEMINI_", "GIAYTONHA_")):
            del os.environ[k]
    report = REPORT / "followup" if args.followup else REPORT
    verify(args.snapshot, report)
    old, _ = frozen(args.snapshot)
    revision = "followup" if args.followup else "first"
    new = importlib.import_module(f"{revision}.app.research_scheduler")
    expected = json.loads((report / "freeze.json").read_text("utf8"))["files"]
    for name, sha in expected.items():
        if name.startswith("f02_"):
            continue
        if (
            hashlib.sha256((Path(new.__file__).parent / name).read_bytes()).hexdigest()
            != sha
        ):
            raise ValueError("Reader mismatch " + name)
    prior = importlib.import_module("prior.app.research_scheduler")
    arms = [(old, "baseline"), (prior, "evidence"), (new, "normalized")]
    cases = json.loads((report / "holdout.json").read_text("utf8"))
    args.output.mkdir(exist_ok=False)
    write(
        args.output,
        "freeze",
        {
            "at": datetime.now(UTC).isoformat(),
            "files": {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in [
                    *Path(new.__file__).parent.glob("*.py"),
                    Path(__file__),
                    ROOT / "tools/f02_evidence_trial.py",
                ]
            },
        },
    )
    pool, rows = {}, []
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as upstream:
        live = Live(upstream)
        async with httpx.AsyncClient(transport=httpx.MockTransport(live)) as client:
            for i, criteria in enumerate(cases, 1):
                observer = Observer()
                case = f"new-{i:02}"
                live.cache.clear()
                for api, engine in arms:
                    rows.append(
                        await run(
                            api,
                            engine,
                            engine,
                            None,
                            case,
                            criteria,
                            client,
                            pool,
                            args.port,
                            observer=observer,
                        )
                    )
                observer.complete(pool)
                arms = arms[1:] + arms[:1]
                write(args.output, "key", rows)
                write(args.output, "pool", pool)
                write(
                    args.output,
                    "wire",
                    {"requests": live.count, "limited": sorted(live.limited)},
                )
                print(case, len(pool), live.count, flush=True)
                await asyncio.sleep(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--followup", action="store_true")
    parser.add_argument("--live", action="store_true", required=True)
    asyncio.run(main(parser.parse_args()))
