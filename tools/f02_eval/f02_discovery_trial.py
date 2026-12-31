"""Paired live M1 source trial with the pre-change reader and an in-memory HTTP capture."""

import argparse
import asyncio
import hashlib
import importlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from collections import Counter
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.research_pilot import discover
from app.research_scheduler import Search
from app.research_unit_feed import feed_settings
from app.research_web import publisher_url


@contextmanager
def trial_sources(endpoint, *, authorized_inventory=False):
    # Restore just the overrides; clearing the full process environment loses empty Git config
    # values on Windows and invalidates the frozen reader on the next scenario.
    overrides = {"F02_WEB_SEARCH_URL": endpoint}
    if not authorized_inventory:
        overrides["GIAYTONHA_API_KEY"] = ""
    elif not feed_settings():
        raise ValueError(
            "Authorized inventory requires a workspace read key and public unit link template"
        )
    previous = {key: os.environ.get(key) for key in overrides}
    try:
        os.environ.update(overrides)
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


class Capture:
    def __init__(self, wire, caps):
        self.wire = wire
        self.caps = caps
        self.saved = {}
        self.counts = Counter()
        self.blocked = 0

    async def read(self, request):
        body = await request.aread()
        key = request.method, str(request.url), body
        rpc = json.loads(body) if body else {}
        category = (
            "detail"
            if (
                publisher_url(str(request.url))
                or (
                    request.url.host == "api.giaytonha.com"
                    and request.url.path.startswith("/public/v1/listings/")
                )
                or rpc.get("params", {}).get("name") == "get_listing_details"
            )
            else "discovery"
        )
        if self.counts[category] >= self.caps[category + "_http_attempts"]:
            self.blocked += 1
            raise httpx.RequestError("trial budget exhausted", request=request)
        self.counts[category] += 1
        if key not in self.saved:
            try:
                response = await self.wire.send(request)
            except httpx.RequestError as error:
                self.saved[key] = type(error).__name__
            else:
                self.saved[key] = (
                    response.status_code,
                    response.content,
                    response.headers.get("content-type", ""),
                )
        record = self.saved[key]
        if isinstance(record, str):
            raise httpx.RequestError(record, request=request)
        status, content, media = record
        return httpx.Response(status, content=content, headers={"content-type": media})


def frozen_reader(commit, temp):
    archive = subprocess.check_output(
        ["git", "archive", "--format=zip", commit, "backend/app"], cwd=ROOT
    )
    pkg = Path(temp) / "frozen_p02"
    pkg.mkdir()
    with zipfile.ZipFile(io.BytesIO(archive)) as files:
        for path in files.namelist():
            if (
                path.startswith("backend/app/")
                and path.count("/") == 2
                and path.endswith(".py")
            ):
                (pkg / Path(path).name).write_bytes(files.read(path))
    sys.path.insert(0, temp)
    return importlib.import_module("frozen_p02.research_pilot").discover


async def trial(args, snapshot=None, shared_capture=None):
    protocol = json.loads(
        (ROOT / "reports/f02-research-engine/protocol.json").read_text("utf8")
    )
    budget = protocol["caps_per_scenario"]
    doc = {
        "items": {
            "location.area": {"value": args.area, "state": "KNOWN", "strength": "HARD"},
            "budget.max": {
                "value": args.ceiling,
                "state": "KNOWN",
                "strength": "HARD",
                "cost_scope": "RENT_ONLY",
            },
        },
        "unresolved_notes": [],
    }
    doc = snapshot or doc
    client = httpx.AsyncClient
    results = {}
    runs, observations = [], {}
    capture_id = uuid4().hex
    captured_at = datetime.now(UTC).isoformat()
    environment_id = hashlib.sha256(
        json.dumps(budget, sort_keys=True).encode()
    ).hexdigest()

    def doc_id(url):
        return hashlib.sha256(url.encode()).hexdigest()[:24]

    async with client(timeout=7) as wire:
        tape = Capture(wire, budget)
        if shared_capture is not None:
            tape.saved = shared_capture

        def routed(**kwargs):
            return client(**dict(kwargs, transport=httpx.MockTransport(tape.read)))

        with tempfile.TemporaryDirectory() as temp:
            previous = frozen_reader(protocol["baseline_commit"], temp)
            arms = [("frozen", previous, {})]
            if getattr(args, "serving_comparison", False):
                arms.extend(
                    (name, discover, {"engine": engine})
                    for name, engine in (
                        ("serving", "baseline"),
                        ("round_robin", "round_robin"),
                        ("adaptive", "adaptive"),
                    )
                )
            elif getattr(args, "schedulers", False):
                arms += [
                    (arm, discover, {"engine": eng, "ablate": off})
                    for arm, eng, off in (
                        ("round_robin", "round_robin", None),
                        ("adaptive", "adaptive", None),
                        ("without_geo", "adaptive", "geo"),
                        ("without_unit_resolution", "adaptive", "identity"),
                        ("without_adaptive_schedule", "adaptive", "schedule"),
                    )
                ]
            else:
                arms.append(("web_trial", discover, {}))
            for name, reader, options in arms:
                tape.counts.clear()
                tape.blocked = 0
                start = time.monotonic()
                module = sys.modules[reader.__module__]
                assess = module.assess_leads
                candidates = []
                first_result = None
                snapshot_results = Search.snapshot

                def timed_snapshot(
                    search, snapshot_results=snapshot_results, start=start
                ):
                    nonlocal first_result
                    result = snapshot_results(search)
                    if first_result is None and result[0]["leads"]:
                        first_result = time.monotonic() - start
                    return result

                def collect(*inputs, assess=assess, candidates=candidates, **kwargs):
                    assessed = assess(*inputs, **kwargs)
                    candidates[:] = assessed
                    return assessed

                with (
                    patch.object(httpx, "AsyncClient", routed),
                    patch.object(Search, "snapshot", timed_snapshot),
                    patch.object(module, "assess_leads", collect),
                    trial_sources(
                        args.endpoint,
                        authorized_inventory=getattr(
                            args, "authorized_inventory", False
                        ),
                    ),
                ):
                    try:
                        async with asyncio.timeout(budget["read_phase_s"]):
                            report = await reader(
                                args.ceiling, args.area, document=doc, **options
                            )
                    except TimeoutError:
                        report = {
                            "sources": [{"name": "capture", "status": "DEADLINE"}],
                            "leads": [],
                            "uncertain": [],
                        }
                if first_result is None and report["leads"]:
                    first_result = time.monotonic() - start
                results[name] = {
                    "sources": report["sources"],
                    "top": [row.url for row in report["leads"]],
                    "uncertain": len(report["uncertain"]),
                    "usage": dict(tape.counts),
                    "seconds_including_replay": round(time.monotonic() - start, 2),
                    "first_result_s_including_replay": first_result,
                    "blocked_by_budget": tape.blocked,
                }
                if args.blind_dir:
                    hard = [
                        k
                        for k, v in doc["items"].items()
                        if v.get("strength") == "HARD"
                    ]
                    notes = [
                        f"note:{i}"
                        for i, n in enumerate(doc.get("unresolved_notes", []))
                        if n.get("strength") == "HARD"
                    ]
                    claims = {}
                    for row in candidates:
                        key = doc_id(row.url)
                        findings = getattr(row, "criteria_findings", None)
                        claims[key] = sorted(
                            {
                                f.field
                                for f in findings
                                if f.strength == "HARD" and f.status == "PASS"
                            }
                            if findings
                            else set(hard) - {gap.field for gap in row.criteria_gaps}
                        )
                        if key in observations and not row.observed_at:
                            continue
                        observations[key] = {
                            "case": args.case,
                            "doc": key,
                            "url": row.url,
                            "source": row.source,
                            "observed_at": captured_at,
                            "facts": {
                                "card_price": row.price_quote,
                                "detail_price": row.detail_price_quote,
                                "locality": row.published_locality,
                                "district": row.published_district,
                                "ward": getattr(row, "published_ward", None),
                                "region": row.published_region,
                                "street": row.street_address,
                                "floor_m2": row.floor_area_m2,
                                "amenities": {
                                    k: v.model_dump()
                                    for k, v in getattr(
                                        row, "amenity_facts", {}
                                    ).items()
                                },
                                "physical_unit": row.physical_unit.model_dump()
                                if getattr(row, "physical_unit", None)
                                else None,
                            },
                        }
                    elapsed = time.monotonic() - start
                    runs.append(
                        {
                            "case": args.case,
                            "arm": name,
                            "capture_id": capture_id,
                            "environment_id": environment_id,
                            "hard_fields": hard + notes,
                            "safety": {},
                            "usage": {
                                "model_decisions": 0,
                                "discovery_http_attempts": tape.counts["discovery"],
                                "detail_http_attempts": tape.counts["detail"],
                                "read_phase_s": elapsed,
                                "deadline_s": elapsed,
                            },
                            "documents": claims,
                            "top5": [doc_id(row.url) for row in report["leads"]],
                        }
                    )
                if name == "web_trial":
                    results[name]["publisher_actions"] = report["publisher_actions"]
                    results[name]["sample_evidence"] = [
                        {
                            "url": row.url,
                            "source": row.source,
                            "observed_at": row.observed_at,
                            "findings": [
                                {
                                    k: v
                                    for k, v in f.model_dump().items()
                                    if k in ("field", "status", "locator", "observed")
                                }
                                for f in row.criteria_findings
                            ],
                        }
                        for row in report["leads"][:1]
                    ]
    if args.blind_dir:
        args.blind_dir.mkdir(parents=True, exist_ok=True)
        for label, rows in [("runs", runs), ("observations", observations.values())]:
            path = args.blind_dir / (label + ".jsonl")
            path.write_text(
                "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
                "utf8",
            )
    return {
        "checked_at": datetime.now(UTC),
        "need": doc,
        "arms": results,
        "new_top_urls": len(
            set(results.get("web_trial", results.get("adaptive"))["top"])
            - set(results["frozen"]["top"])
        ),
        "physical_room_count": None,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--area", required=True)
    parser.add_argument("--ceiling", type=int, required=True)
    parser.add_argument("--endpoint", default="http://127.0.0.1:18888")
    parser.add_argument("--schedulers", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--case")
    parser.add_argument("--blind-dir", type=Path)
    args = parser.parse_args()
    if args.blind_dir and not args.case:
        parser.error("--blind-dir requires a predeclared --case")
    result = json.dumps(
        asyncio.run(trial(args)), indent=2, ensure_ascii=False, default=str
    )
    if args.output:
        args.output.write_text(result + "\n", encoding="utf8")
    else:
        print(result)
