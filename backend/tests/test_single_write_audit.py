"""Paired P01 smoke test with actual MCP, scope receipts and persisted A2A jobs."""

import asyncio
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select
from sqlalchemy.engine import make_url
from test_mixed_holdout import CappedTransport

from app.chat import ChatRuntime
from app.chat_model import LiveAgent
from app.db import (
    Account,
    Base,
    ResearchJob,
    Search,
    Snapshot,
    Thread,
    build_engine,
    make_session_factory,
)
from app.memory import MemoryService
from app.preferences import PreferenceService
from app.settings import Settings

GOLD = Path(__file__).resolve().parents[2] / "tests/agent_evals/f01_single_write.json"
COST_SCOPE_GOLD = GOLD.with_name("f01_single_write_cost_scope.json")
HOUSING_GOLD = GOLD.with_name("f01_pending_housing.json")


def test_cost_scope_contract_only_adds_the_explicit_rent_basis():
    """Keep the original transcripts and all prior receipt and dispatch requirements."""
    baseline = json.loads(GOLD.read_text(encoding="utf-8"))
    current = json.loads(COST_SCOPE_GOLD.read_text(encoding="utf-8"))
    for case in baseline:
        if case["id"] in {"continue", "postpone"}:
            case["turns"][0]["changes"].append(["CURRENT_SEARCH", "budget.cost_scope", "RENT_ONLY"])
    assert current == baseline


async def exercise(runtime, cases, wire):
    # The background worker may claim during the stream, before the test consumer.
    observed_by_job = {}

    async def source_reader(_max, _area, *, document, hooks, **options):
        observed_by_job.setdefault(hooks.job_id, []).append(document)
        return {"sources": [{"status": "OK", "name": "eval", "read": 0}], "leads": []}

    with patch("app.chat_research.discover", source_reader):
        return await exercise_turns(runtime, cases, wire, observed_by_job)


async def exercise_turns(runtime, cases, wire, observed_by_job):
    results = []
    for case in cases:
        owner, search, thread = (str(uuid4()) for _ in range(3))
        with runtime.sessions.begin() as db:
            db.add(Account(id=owner, password_hash="synthetic"))
            db.flush()
            db.add(Search(id=search, owner_id=owner))
            db.flush()
            db.add(Thread(id=thread, owner_id=owner, search_id=search))
        previous_jobs = set()
        expected_profile = {}
        for i, expected in enumerate(case["turns"]):
            issues = []
            wire.case = f"{case['id']}:{i + 1}"
            wire.limit = min(wire.request_cap, len(wire.requests) + 1)
            key = str(uuid4())
            run_id = await runtime.start(
                owner, thread, key, expected["text"], parent_usage={"model_transport_retries": 1}
            )
            events = [
                json.loads(frame.split("data: ", 1)[1]) async for frame in runtime.stream(run_id)
            ]
            state = (await runtime.conversation(owner, thread))["state"]
            run = await runtime.status(owner, run_id)
            result = run["result"]
            replay = await runtime.start(owner, thread, key, expected["text"])
            receipts = result["receipts"]
            expected_fields = {(scope, field): value for scope, field, value in expected["changes"]}
            changes = {
                (item["scope"], item["field"]): item["new"]["value"]
                for receipt in receipts
                for item in receipt["committed_changes"]
                if item["field"] != "unresolved_notes"
            }
            if (
                changes != expected_fields
                or len(receipts) != len({scope for scope, _ in expected_fields})
                or any(r["status"] != "SUCCESS" for r in receipts)
            ):
                issues.append("receipts")
            published = [e["receipt"] for e in events if e["type"] == "profile.updated"]
            if {r["operation_id"]: r for r in published} != {
                r["operation_id"]: r for r in receipts
            }:
                issues.append("receipt_events")
            scopes = {
                scope: runtime.preferences.read(owner, search, scope)["profile"]
                for scope in ("CURRENT_SEARCH", "PERSISTENT")
            }
            expected_profile.update(expected_fields)
            actual_profile = {
                (scope, field): item["value"]
                for scope, document in scopes.items()
                for field, item in document["items"].items()
            }
            if actual_profile != expected_profile or any(
                doc["unresolved_notes"] for doc in scopes.values()
            ):
                issues.append("saved_scope")
            claimed = {r["operation_id"]: r["committed_changes"] for r in receipts}
            revisions = {
                r["operation_id"]: r["changes"]
                for r in runtime.preferences.history(owner, search)
                if r["operation_id"] in claimed
            }
            if claimed != revisions:
                issues.append("revision_receipt")
            with runtime.sessions() as db:
                jobs = {
                    r.id: r.snapshot_id
                    for r in db.scalars(select(ResearchJob).where(ResearchJob.search_id == search))
                }
                new_jobs = jobs.keys() - previous_jobs
                documents = {job: db.get(Snapshot, jobs[job]).document for job in new_jobs}
            pending = bool((state or {}).get("pending_search"))
            if (
                replay != run_id
                or len(new_jobs) != expected["jobs"]
                or pending != (expected["state"] == "WAITING")
            ):
                issues.append("search_timing_or_count")
            if bool(result.get("research_job_id")) != bool(new_jobs):
                issues.append("terminal_job_ref")
            if run["status"] != "COMPLETED" or run["counters"]["fallback"]:
                issues.append("fallback_or_error")
            if new_jobs:
                await runtime.research.process_one(run_id)
                async with asyncio.timeout(2):
                    while not observed_by_job.get(run_id):
                        await asyncio.sleep(0.01)
                observed = observed_by_job[run_id]
                effective = runtime.preferences.read(owner, search)
                if (
                    new_jobs != {run_id}
                    or observed != [effective["profile"]]
                    or documents[run_id] != effective
                ):
                    issues.append("p02_input")
            previous_jobs = set(jobs)
            results.append(
                {
                    "id": wire.case,
                    "issues": issues,
                    "state": expected["state"],
                    "pending": pending,
                    "jobs": sorted(new_jobs),
                    "versions": result["versions"],
                    "receipts": receipts,
                    "profiles": scopes,
                    "p02": documents,
                    "counters": run["counters"],
                }
            )
    return results


async def run(settings, cases, wire, api_key):
    url = make_url(settings.database_url)
    assert url.database == "homematch_test"
    engine = build_engine(settings.database_url)
    try:
        Base.metadata.create_all(engine)
        sessions = make_session_factory(engine)
        runtime = ChatRuntime(
            sessions,
            PreferenceService(sessions),
            MemoryService(sessions, engine, settings),
            settings,
        )
        agent = LiveAgent(settings, InMemorySaver(), api_key=api_key, gemini_transport=wire)
        runtime.model = agent
        try:
            async with runtime.mcp.lifespan():
                outcomes = await exercise(runtime, cases, wire)
        finally:
            await agent.model.aclose()
        return {"cases": outcomes, "requests": wire.requests, "blocked_by_cap": wire.blocked}
    finally:
        await wire.aclose()
        engine.dispose()


@pytest.mark.live
@pytest.mark.skipif(os.getenv("LIVE_SINGLE_WRITE") != "1", reason="Requires live Gemini")
def test_live_single_write_audit():
    # Explicit opt-in to additional contracts. All require the caller's
    # preselected checksum and compare complete profiles, with the same per-turn cap.
    contract = os.getenv("F01_SINGLE_WRITE_CONTRACT", "original")
    contracts = {"original": GOLD, "cost_scope": COST_SCOPE_GOLD, "housing": HOUSING_GOLD}
    contents = contracts[contract].read_text(encoding="utf-8")
    digest = hashlib.sha256(contents.encode()).hexdigest()
    assert digest == os.environ["F01_SINGLE_WRITE_GOLD_SHA256"]
    settings = Settings(
        database_url=os.environ["TEST_DATABASE_URL"],
        model_provider="gemini",
        model_mode="live",
        memory_provider="none",
    )
    cases = json.loads(contents)
    selection = os.getenv("F01_SINGLE_WRITE_CASE")
    if selection:
        cases = [case for case in cases if case["id"] == selection]
    assert cases
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        wire = CappedTransport(
            httpx.AsyncHTTPTransport(retries=0),
            request_cap=int(os.environ["F01_CASE_REQUEST_CAP"]),
            capture_decisions=True,
        )
        report = runner.run(run(settings, cases, wire, os.environ["GEMINI_API_KEY"]))
    print("SINGLE_WRITE_JSON " + json.dumps({"gold_sha256": digest, **report}, ensure_ascii=True))
    assert all(not row["issues"] for row in report["cases"])


pytest_plugins = ["test_chat"]


def continue_from_current_message(call, text):
    # Explicit model decision for the new contract, reusing the captured typed mutation.
    call["args"].update(search_decision="CONTINUE", listing_request_quote=text, questions=[])


@pytest.mark.parametrize("mode", ["continue", "postpone", "old_quote"])
async def test_replay_pending_search(runtime, mode):
    cases = json.loads(GOLD.read_text(encoding="utf-8"))
    report_path = GOLD.parents[2] / "reports/f01-single-write-final.json"
    recorded = json.loads(report_path.read_text(encoding="utf-8-sig"))
    calls = [request["calls"][0] for request in recorded["requests"]]
    if mode == "postpone":
        postponed = next(case for case in cases if case["id"] == "postpone")
        calls[0]["args"]["listing_request_quote"] = postponed["turns"][0]["text"]
        calls[1]["args"] = {
            "search_decision": "POSTPONE",
            "listing_request_quote": postponed["turns"][1]["text"],
            "reply_text": "Mình sẽ chờ.",
            "questions": [],
        }

    else:
        opening = next(case for case in cases if case["id"] == "continue")
        if mode == "continue":
            continue_from_current_message(calls[1], opening["turns"][1]["text"])
        else:
            opening["turns"][1].update(state="WAITING", jobs=0)

    case_id = "postpone" if mode == "postpone" else "continue"
    await replay_pair(runtime, next(case for case in cases if case["id"] == case_id), calls)


@pytest.mark.parametrize("index", [0, 1])
async def test_replay_change_of_housing_while_waiting(runtime, index):
    case = json.loads(HOUSING_GOLD.read_text(encoding="utf-8"))[index]
    path = HOUSING_GOLD.with_name("f01_pending_housing_calls.json")
    calls = json.loads(path.read_text(encoding="utf-8"))[2 * index : 2 * index + 2]
    if index == 1:
        # The recorded partial quote still requires independent review. Simulate
        # the new full-sentence contract without changing either recorded file.
        from app.gemini_wire import GeminiReply, message_segments

        message = case["turns"][1]["text"]
        args = calls[1]["args"]
        assert GeminiReply.model_validate(args).needs_edit_review(message)
        args["preference_patch"][0]["evidence_text"] = message_segments(message)[0]
    await replay_pair(runtime, case, calls)


async def replay_pair(runtime, case, calls):
    def respond(_request):
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {"role": "model", "parts": [{"functionCall": calls.pop(0)}]},
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    wire = CappedTransport(httpx.MockTransport(respond), request_cap=2)
    agent = LiveAgent(
        Settings(model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=wire,
    )
    runtime.model = agent
    try:
        outcomes = await exercise(runtime, [case], wire)
    finally:
        await agent.model.aclose()
        await wire.aclose()
    assert not any(row["issues"] for row in outcomes), [row["issues"] for row in outcomes]


def test_recorded_scope_and_one_job_in_postgres():
    database = os.environ.get("TEST_DATABASE_URL")
    if not database:
        pytest.skip("Requires an isolated PostgreSQL database")
    root = GOLD.parents[2]
    cases = json.loads(GOLD.read_text(encoding="utf-8"))
    trace = []
    for label in ("final", "baseline"):
        report = json.loads(
            (root / f"reports/f01-single-write-{label}.json").read_text(encoding="utf-8-sig")
        )
        trace.extend(
            req["calls"][0]
            for req in report["requests"]
            if label == "final" or req["case"] == "scopes:1"
        )
    cases = [row for row in cases if row["id"] in {"continue", "scopes"}]
    opening = next(case for case in cases if case["id"] == "continue")
    continue_from_current_message(trace[1], opening["turns"][1]["text"])

    def respond(_request):
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {"role": "model", "parts": [{"functionCall": trace.pop(0)}]},
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    wire = CappedTransport(httpx.MockTransport(respond), request_cap=3)
    settings = Settings(
        database_url=database, model_provider="gemini", model_mode="live", memory_provider="none"
    )
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        outcome = runner.run(run(settings, cases, wire, "test-only"))
    assert not trace and not any(row["issues"] for row in outcome["cases"]), outcome


async def test_pending_replay_with_worker_claiming_before_stream_completes(runtime, monkeypatch):
    stream = runtime.stream

    async def drain(run_id):
        async for frame in stream(run_id):
            yield frame
        await runtime.research.process_one(run_id)

    monkeypatch.setattr(runtime, "stream", drain)
    await test_replay_pending_search(runtime, "continue")
