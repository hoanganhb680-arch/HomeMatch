"""Paired live reads with request-level reuse in RAM. No raw responses persisted."""

import argparse
import asyncio
import importlib
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

import httpx


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, Path(path) / "app/__init__.py")
    pkg = importlib.util.module_from_spec(spec)
    sys.modules[name] = pkg
    spec.loader.exec_module(pkg)
    return importlib.import_module(name + ".research_scheduler")


parser = argparse.ArgumentParser()
parser.add_argument("--before", type=Path, required=True)
parser.add_argument(
    "--verify",
    action="store_true",
    help="Run the candidate without sending publisher text to any model",
)
parser.add_argument(
    "--cases", type=Path, help="Optional JSON array of [place, ceiling VND, minimum m2]"
)
parser.add_argument(
    "--masked", type=Path, help="New folder for anonymous ranking review"
)
parser.add_argument(
    "--approved-eno",
    type=Path,
    help="Explicitly allow reviewed title/body SHA-256 pairs for up to three Gemini calls",
)
parser.add_argument(
    "--review-only",
    action="store_true",
    help="Limit opt-in live reads to one indexed verification",
)
parser.add_argument(
    "--preview",
    action="store_true",
    help="Display short source snippets locally for the rank-blind reviewer. Do not log.",
)
parser.add_argument(
    "--local-port",
    type=int,
    help="Test the attributed portal reader with a trusted local llama.cpp server, no Gemini calls",
)
args = parser.parse_args()
os.environ.pop("F02_PORTAL_LOCAL_PORT", None)
if args.local_port is not None:
    if (
        not args.verify
        or args.approved_eno
        or not args.masked
        or not 1 <= args.local_port <= 65535
    ):
        parser.error("--local-port requires --verify --masked and no cloud approvals")
    os.environ.pop("GEMINI_API_KEY", None)
    os.environ["F02_PORTAL_LOCAL_PORT"] = str(args.local_port)
if args.approved_eno and not (
    args.masked and args.verify and os.getenv("GEMINI_API_KEY")
):
    parser.error(
        "--approved-eno requires --masked, --verify and a configured Gemini key"
    )
masked = None
if args.masked:
    from f02_masked import Masked

    masked = Masked(args.masked, args.approved_eno, args.review_only)
if args.verify:
    os.environ["F02_MODEL_SOURCES"] = ""
    os.environ["F02_MODEL_PLANNER"] = "0"
old = load(args.before, "before")
now = load(Path(__file__).resolve().parents[1] / "backend", "after")
os.environ.pop("F02_CANTHOLAND_LOCAL_REFERENCES", None)
os.environ.pop("GIAYTONHA_API_KEY", None)
os.environ.pop("F02_WEB_SEARCH_URL", None)


async def main():
    async with httpx.AsyncClient(timeout=7) as real:
        print(
            "area engine version shown all_hard area_evidence rent_evidence published_month http sources stop"
        )
        cache = {}

        async def replay(req):
            if req.url.host not in {"eno.vn", "trohanoi.com"}:
                raise httpx.RequestError("outside paired publisher set")
            key = req.method, str(req.url), req.content
            if key not in cache:
                try:
                    res = await real.send(req)
                    cache[key] = (res.status_code, res.content)
                except httpx.HTTPError as exc:
                    cache[key] = exc
            if isinstance(cache[key], Exception):
                raise cache[key]
            status, body = cache[key]
            return httpx.Response(status, content=body)

        cases = (
            json.loads(args.cases.read_text("utf-8-sig"))
            if args.cases
            else [
                ("Hà Nội", 5000000, 20),
                ("Hồ Chí Minh", 7000000, 18),
                ("Hà Đông, Hà Nội", 4800000, 18),
            ]
        )
        for case, (city, cap, area) in enumerate(cases, 1):
            item = lambda v: {"value": v, "strength": "HARD", "state": "KNOWN"}
            doc = {
                "items": {
                    "location.area": item(city),
                    "budget.max": dict(item(cap), cost_scope="RENT_ONLY"),
                    "floor_area.min": item(area),
                }
            }
            for mod, engine in [
                (old, "baseline"),
                (old if args.local_port else now, "adaptive"),
                *([] if args.local_port else [(now, "baseline")]),
                *([(now, "verified")] if args.verify else []),
            ]:
                async with httpx.AsyncClient(
                    transport=httpx.MockTransport(replay)
                ) as cl:
                    s = mod.Search(cap, city, doc, engine, None, None)
                    if masked:
                        masked.attach(s)
                    started = time.monotonic()
                    r = await s.run(
                        mod.PublisherReads(cl, discovery_budget=4, detail_budget=5),
                        None,
                    )
                    if masked:
                        masked.collect(
                            s, r, mod.__name__.split(".")[0] + "-" + engine, case
                        )
                        continue
                    leads = r["leads"]
                    if args.verify:
                        print(
                            json.dumps(
                                {
                                    "case": city,
                                    "code": mod.__name__,
                                    "arm": engine,
                                    "replay_ms": round(
                                        (time.monotonic() - started) * 1000
                                    ),
                                    "usage": r["activity"],
                                    "audit": r.get("audit"),
                                    "summary": r["summary"],
                                    "model_attempts": len(r.get("model_actions", [])),
                                },
                                ensure_ascii=False,
                            )
                        )
                    print(
                        city,
                        mod.__name__,
                        engine,
                        len(leads),
                        sum(
                            all(f.status == "PASS" for f in l.criteria_findings)
                            for l in leads
                        ),
                        sum(l.floor_area_m2 is not None for l in leads),
                        sum(l.evidence == "MONTHLY_MENTION" for l in leads),
                        sum(
                            l.published_monthly_vnd is not None
                            or l.evidence == "MONTHLY_MENTION"
                            for l in leads
                        ),
                        len(r["publisher_actions"]),
                        [x["status"] for x in r["sources"]],
                        r["scheduler"]["stop_reason"],
                        flush=True,
                    )
        if masked:
            masked.finish(cache, now.pilot, preview_enabled=args.preview)
        print("unique", len(cache))


asyncio.run(main())
