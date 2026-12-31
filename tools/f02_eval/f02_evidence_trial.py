"""Paired live trial. Only temporary minimal, rank-blinded review packets leave memory."""

import argparse
import asyncio
import hashlib
import importlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic

import httpx

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "reports/f02-evidence-1224"


def frozen(parent, trial=False, fresh=False):
    for manifest in ("lock", "before", "assets"):
        for line in (REPORT / f"{manifest}.sha256").read_text().splitlines():
            expected, path = line.split()
            file = (
                parent / "old/app" / Path(path).name
                if path.startswith("backend/app/")
                else ROOT / path
            )
            if hashlib.sha256(file.read_bytes()).hexdigest() != expected:
                raise ValueError(f"lock failed for {path}")
    sys.path[:0] = [str(parent), str(ROOT / "backend")]
    module = "fresh.app" if fresh else "trial.app" if trial else "app"
    return importlib.import_module(
        "old.app.research_scheduler"
    ), importlib.import_module(module + ".research_scheduler")


def write(folder, name, obj):
    (folder / (name + ".json")).write_text(
        json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1) + "\n", "utf8"
    )


def packet(pool, case, criteria, row):
    # Different excerpts of one offer may justify different conclusions.
    facts = {
        k: v
        for k, v in row.model_dump().items()
        if v is not None
        and k
        in {
            "published_ward",
            "published_district",
            "published_region",
            "published_locality",
            "source",
            "price_quote",
            "published_monthly_vnd",
            "floor_area_m2",
            "detail_price_quote",
            "area_excerpt",
            "area_locator",
            "price_locator",
            "publisher_origin",
            "range_card",
        }
    }
    for k, v in list(facts.items()):
        if isinstance(v, str) and (
            len(v) > 180
            or any(len(group) >= 9 and group.isdigit() for group in v.split())
        ):
            del facts[k]
    cluster = hashlib.sha256(json.dumps([row.url, row.room_code]).encode()).hexdigest()[
        :16
    ]
    doc = {"case": case, "criteria": criteria, "cluster": cluster, "facts": facts}
    key = hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()[:16]
    pool[key] = doc
    return key


async def run(
    api, arm, engine, ablate, case, criteria, client, pool, port, *, observer=None
):
    os.environ["F02_PORTAL_LOCAL_PORT"] = (
        str(port) if engine in {"evidence", "normalized"} and arm != "no_model" else ""
    )
    area, ceiling, minimum, *orders = criteria
    doc = api.pilot.form_search_document({"items": {}}, area=area, max_rent_vnd=ceiling)
    if minimum is not None:
        doc["items"]["floor_area.min"] = {
            "state": "KNOWN",
            "value": minimum,
            "strength": "HARD",
        }
    if orders:
        doc["items"]["property_type"] = {
            "state": "KNOWN",
            "strength": "SOFT",
            "value": orders[0],
            "option_order": orders[0],
        }
    api.helprent._cache.clear()
    search = api.Search(ceiling, area, doc, engine, None, ablate)
    if arm == "no_route":
        search.routed = True
    reads = api.PublisherReads(client, discovery_budget=5, detail_budget=6)
    start = monotonic()
    result = {"case": case, "arm": arm, "top": [], "asserted": []}
    if observer:
        observer.watch(search, result)
    capture = observer.packet if observer else packet
    try:
        async with asyncio.timeout(45):
            report = await search.run(reads, None)
        if observer:
            result["audit"] = report.get("audit", {})
        selected = set()
        for row in report["leads"][:5]:
            key = capture(pool, case, criteria, row)
            selected.add(row.key)
            result["top"].append(key)
            if row.match_group == "MATCHES_LISTING":
                result["asserted"].append(key)
        sample = sorted(
            (
                x
                for x in search.rows.values()
                if x.observed_at and x.key not in selected
            ),
            key=lambda x: hashlib.sha256(x.key.encode()).digest(),
        )
        result["extra"] = [capture(pool, case, criteria, x) for x in sample[:2]]
        result.update(stop=report["stop_reason"], cards=len(search.rows))
    except (TimeoutError, httpx.HTTPError) as ex:
        result["error"] = type(ex).__name__
    if orders:
        result["refined_reads"] = sum(a["branch"] == "refine" for a in reads.actions)
    events = search.model.events if search.model else []
    assert all(n >= 0 for n in reads.remaining.values()) and len(events) <= 3
    result.update(
        ms=round((monotonic() - start) * 1000),
        **(
            {"details": sum(a["kind"] == "detail" for a in reads.actions)}
            if observer
            else {}
        ),
        reads=len(reads.actions),
        calls=len(events),
        model=[[x.get("task"), x.get("status"), x.get("tokens")] for x in events],
        actions=[
            [s["operation"], s["status"], s["wire_attempts"]] for s in search.steps
        ],
    )
    return result


async def main(args):
    for k in list(os.environ):
        if k.startswith(("F02_", "GOOGLE_", "GEMINI_", "GIAYTONHA_")):
            del os.environ[k]
    old, new = frozen(args.snapshot, args.frozen_trial, args.frozen_fresh)
    arms = [
        (old, "baseline", "baseline", None),
        (old, "adaptive", "adaptive", None),
        (old, "federated", "federated", None),
        (new, "rotation", "evidence", "schedule"),
        (new, "no_model", "evidence", None),
        (new, "evidence", "evidence", None),
    ]
    if args.split in {"route", "fresh"}:
        arms = [
            (old, "baseline", "baseline", None),
            (new, "no_route", "evidence", None),
            (new, "evidence", "evidence", None),
        ]
        cases = json.loads((REPORT / f"{args.split}.json").read_text("utf8"))
    else:
        cases = json.loads((REPORT / "cases.json").read_text("utf8"))[args.split]
    args.output.mkdir(exist_ok=False)
    write(
        args.output,
        "freeze",
        {
            "at": datetime.now(UTC).isoformat(),
            "files": {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in Path(new.__file__).parent.glob("*.py")
            },
        },
    )
    pool, rows, limited = {}, [], set()
    count = 0
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as live:

        async def replay(req):
            nonlocal count
            host = req.url.host
            key = (req.method, str(req.url), req.content, req.headers.get("accept"))
            if key not in cache:
                if host in limited:
                    return httpx.Response(429)
                count += 1
                cache[key] = asyncio.create_task(live.send(req))
            resp = await cache[key]
            if resp.status_code == 429:
                limited.add(host)
            return httpx.Response(
                resp.status_code,
                content=resp.content,
                headers={
                    k: v
                    for k, v in resp.headers.items()
                    if k in {"content-type", "cache-control"}
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(replay)) as client:
            for i, criteria in enumerate(cases):
                cache = {}
                case = f"{args.split}-{i + 1:02}"
                for api, name, engine, ablate in arms:
                    rows.append(
                        await run(
                            api,
                            name,
                            engine,
                            ablate,
                            case,
                            criteria,
                            client,
                            pool,
                            args.port,
                        )
                    )
                arms = arms[1:] + arms[:1]
                write(args.output, "key", rows)
                write(args.output, "pool", pool)
                write(
                    args.output, "wire", {"requests": count, "limited": sorted(limited)}
                )
                print(case, len(pool), count, flush=True)
                await asyncio.sleep(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    release = parser.add_mutually_exclusive_group()
    release.add_argument("--frozen-trial", action="store_true")
    release.add_argument("--frozen-fresh", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--split", choices=["dev", "holdout", "route", "fresh"], required=True
    )
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--live", action="store_true", required=True)
    asyncio.run(main(parser.parse_args()))
