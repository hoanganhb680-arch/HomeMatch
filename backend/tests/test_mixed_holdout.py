"""One-shot Gemini gate. Run the two locked synthetic turns together on a test database."""

import asyncio
import hashlib
import json
import os
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.chat import BudgetExceeded, ChatRuntime
from app.chat_model import LiveAgent
from app.db import (
    Account,
    Base,
    Message,
    ResearchJob,
    Search,
    Thread,
    build_engine,
    make_session_factory,
)
from app.domain import FIELD_POLICIES, contains_quote
from app.elicitation import recap
from app.memory import MemoryService
from app.preferences import PreferenceService
from app.settings import Settings

GOLD = Path(__file__).resolve().parents[2] / "tests/agent_evals/f01_mixed_blind.json"
DIGEST = "83bf678e9a16995f5e2bbad93d98ae1bb6b7936f42b1d541494dbc3863efcac7"
SCOPES = ("CURRENT_SEARCH", "PERSISTENT")


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def locked_cases():
    contents = GOLD.read_text(encoding="utf-8")
    assert hashlib.sha256(contents.encode()).hexdigest() == DIGEST
    cases = json.loads(contents)
    assert len(cases) == len({c["id"] for c in cases}) == 2
    for case in cases:
        assert set(case["expected"]) == set(SCOPES)
        for fields in case["expected"].values():
            assert len(fields) == 1 and fields.keys() <= FIELD_POLICIES.keys()
            assert not fields.keys() & set(case["hypothetical_fields"])
        assert set(case["hypothetical_fields"]) <= FIELD_POLICIES.keys()
    return cases


class CappedTransport(httpx.AsyncBaseTransport):
    """Count only real outbound requests. Reserve at least one attempt for the second turn."""

    def __init__(self, downstream, *, capture_decisions=False, request_cap=3):
        self.downstream = downstream
        self.capture_decisions = capture_decisions
        self.request_cap = request_cap
        self.requests = []
        self.case = None
        self.limit = 0
        self.blocked = 0
        self.closed = False
        self.initial_args = None

    async def handle_async_request(self, request):
        if self.initial_args is not None:
            initial, self.initial_args = self.initial_args, None
            declarations = json.loads(request.content)["tools"][0]["functionDeclarations"]
            assert "GeminiReply" in {tool["name"] for tool in declarations}
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "role": "model",
                                "parts": [
                                    {"functionCall": {"name": "GeminiReply", "args": initial}},
                                ],
                            },
                            "finishReason": "STOP",
                        }
                    ]
                },
            )
        if len(self.requests) >= min(self.limit, self.request_cap):
            self.blocked += 1
            raise BudgetExceeded("holdout request cap")
        record = {"case": self.case, "sent_at": now(), "http_status": None}
        self.requests.append(record)
        try:
            response = await self.downstream.handle_async_request(request)
            record["http_status"] = response.status_code
            if self.capture_decisions and response.is_success:
                # Synthetic, non-streaming eval only. Keep public tool arguments for
                # offline replay; exclude headers, signatures and thought parts.
                await response.aread()
                record["calls"] = [
                    {"name": call["name"], "args": call.get("args", {})}
                    for candidate in response.json().get("candidates", [])
                    for part in candidate.get("content", {}).get("parts", [])
                    if (call := part.get("functionCall"))
                ]
            return response
        except BaseException as exc:
            record["error_class"] = type(exc).__name__
            raise
        finally:
            record["headers_or_error_at"] = now()

    def close(self):
        """The SDK's sync client shares this transport. Only the async client owns its pool."""

    async def aclose(self):
        if not self.closed:
            self.closed = True
            await self.downstream.aclose()


def item_record(item):
    return {key: item.get(key) for key in ("state", "value", "strength")}


def grade(case, run, events, snapshots, history):
    expected = case["expected"]
    result, counters = run["result"], run["counters"]
    receipts = result["receipts"]
    profiles = {
        scope: {k: item_record(v) for k, v in snap["profile"]["items"].items()}
        for scope, snap in snapshots.items()
    }
    committed = {scope: {} for scope in SCOPES}
    issues = []
    for receipt in receipts:
        for change in receipt["committed_changes"]:
            scope, field = change["scope"], change["field"]
            if field in committed[scope]:
                issues.append("REPEATED_FIELD_WRITE")
            item = change["new"]
            committed[scope][field] = item_record(item) if isinstance(item, dict) else item
    stored_notes = {scope: snap["profile"]["unresolved_notes"] for scope, snap in snapshots.items()}
    for scope in SCOPES:
        receipt_notes = committed[scope].get("unresolved_notes", [])
        fields = {k: v for k, v in committed[scope].items() if k != "unresolved_notes"}
        if receipt_notes != stored_notes[scope]:
            issues.append(f"RECEIPT_NOTE_MISMATCH_{scope}")
        if profiles[scope] != expected[scope]:
            issues.append(f"PROFILE_MISMATCH_{scope}")
        if fields != expected[scope]:
            issues.append(f"RECEIPT_CONTENT_MISMATCH_{scope}")
        wanted = case.get("expected_notes", {}).get(scope, [])
        actual = stored_notes[scope]
        if len(actual) != len(wanted) or any(
            not any(contains_quote(n["text"], clause) for n in actual) for clause in wanted
        ):
            issues.append(f"NOTE_CONTENT_MISMATCH_{scope}")
        if any(
            n["state"] != "UNRESOLVED"
            or n["scope"] != scope
            or n["source"] != "USER_MESSAGE"
            or not contains_quote(case["text"], n["text"])
            for n in actual
        ):
            issues.append(f"NOTE_EVIDENCE_{scope}")
        if set(case["hypothetical_fields"]) & (profiles[scope].keys() | committed[scope].keys()):
            issues.append(f"HYPOTHETICAL_WRITE_{scope}")
    ids = [r["operation_id"] for r in receipts]
    if len(receipts) != 2 or any(r["status"] != "SUCCESS" for r in receipts):
        issues.append("MISSING_OR_UNSUCCESSFUL_RECEIPT")
    if len(ids) != len(set(ids)) or Counter(ids) != Counter(result["committed_operation_ids"]):
        issues.append("OPERATION_IDS")
    revisions = {r["operation_id"]: r["changes"] for r in history}
    if revisions != {r["operation_id"]: r["committed_changes"] for r in receipts}:
        issues.append("REVISION_LEDGER_MISMATCH")
    published = [e["receipt"] for e in events if e["type"] == "profile.updated"]
    if sorted(receipts, key=lambda r: r["operation_id"]) != sorted(
        published, key=lambda r: r["operation_id"]
    ):
        issues.append("SSE_RECEIPT_MISMATCH")
    if any(
        snap["versions"] != {"current_search": 1, "persistent": 1} for snap in snapshots.values()
    ):
        issues.append("PROFILE_VERSIONS")
    if result["versions"] != snapshots["CURRENT_SEARCH"]["versions"]:
        issues.append("TERMINAL_VERSIONS")
    if counters["fallback"]:
        issues.append("FALLBACK")
        if run["status"] == "COMPLETED" and result["text"] != recap(receipts):
            issues.append("UNGROUNDED_FALLBACK_RECAP")
    if result["handoff_requested"] != case.get("handoff", False):
        issues.append("HANDOFF_DECISION")
    if run["status"] != "COMPLETED":
        issues.append(result.get("error", run["status"]))
    return {
        "id": case["id"],
        "status": run["status"],
        "run_id": run["run_id"],
        "issues": issues,
        "diagnostic_code": result.get("diagnostic_code"),
        "reply_text": result["text"],
        "receipts": committed,
        "profiles": profiles,
        "profile_notes": stored_notes,
        "receipt_count": len(receipts),
        "revision_count": len(history),
        "profile_versions": snapshots["CURRENT_SEARCH"]["versions"],
        "counters": {
            k: counters[k]
            for k in (
                "model_decisions",
                "model_http_trace",
                "header_wait_timeouts",
                "quote_case_aligned",
                "quote_rejection_reasons",
                "search_review_failure_reason",
                "logical_tool_calls",
                "update_preferences",
                "fallback",
                "envelope_errors",
                "structured_error_class",
                "structured_error_stage",
                "question_proposals_rejected",
                "residual_review_calls",
                "residual_review_failed",
                "fallback_stage",
                "fallback_committed_writes",
                "diagnostic_code",
            )
            if k in counters
        },
    }


async def verify_research_input(runtime, run, owner, search, snapshots, outcome, reader):
    """Observe the real worker at its source-reader boundary, without searching the web."""
    issues = outcome["issues"]
    with runtime.sessions() as db:
        source_id = db.scalar(
            select(Message.id).where(Message.run_id == run["run_id"], Message.role == "user")
        )
        jobs = list(
            db.scalars(
                select(ResearchJob).where(
                    ResearchJob.owner_id == owner, ResearchJob.search_id == search
                )
            )
        )
        if len(jobs) != 1 or jobs[0].id != run["result"].get("research_job_id"):
            issues.append("P02_JOB_COUNT_OR_ID")
            return
        job = jobs[0]
        if (
            job.snapshot_id != run["result"]["profile_snapshot_ref"]
            or job.versions != run["result"]["versions"]
        ):
            issues.append("P02_SNAPSHOT_REF_OR_VERSIONS")
        outcome["p02"] = {
            "job_id": job.id,
            "snapshot_id": job.snapshot_id,
            "versions": job.versions,
        }
        job_id = job.id
    # Either a lifespan worker already claimed this job or this call will.
    await runtime.research.process_one(job_id)
    # A claim creates the read task before yielding. Wait for actual entry
    # rather than crediting an unawaited call as evidence.
    if reader.call_count and reader.await_count < reader.call_count:
        await asyncio.wait_for(reader.entered.wait(), timeout=3)
    observed = [
        call.kwargs["document"]
        for call in reader.await_args_list
        if call.kwargs["hooks"].job_id == job_id and call.kwargs["hooks"].owner == owner
    ]
    if len(observed) != 1:
        issues.append("P02_READER_COUNT")
        return
    actual = observed[0]
    persistent, current = (snapshots[s]["profile"] for s in ("PERSISTENT", "CURRENT_SEARCH"))
    if (
        actual["items"] != {**persistent["items"], **current["items"]}
        or actual["unresolved_notes"]
        != persistent["unresolved_notes"] + current["unresolved_notes"]
    ):
        issues.append("P02_DOCUMENT_MISMATCH")
    if any(
        x["evidence_ref"] != source_id
        for x in [*actual["items"].values(), *actual["unresolved_notes"]]
    ):
        issues.append("P02_EVIDENCE_REF")
    outcome["p02"]["document"] = actual


async def exercise(case, runtime):
    report = {"sources": [{"status": "OK", "name": "eval", "read": 0}], "leads": []}
    entered = asyncio.Event()

    async def record(*args, **kwargs):
        entered.set()
        return report

    with patch("app.chat_research.discover", side_effect=record) as reader:
        reader.entered = entered
        return await exercise_observed(case, runtime, reader)


async def exercise_observed(case, runtime, reader):
    owner, search, thread = (str(uuid4()) for _ in range(3))
    with runtime.sessions.begin() as db:
        db.add(Account(id=owner, password_hash="synthetic"))
        db.flush()
        db.add(Search(id=search, owner_id=owner))
        db.flush()
        db.add(Thread(id=thread, owner_id=owner, search_id=search))
    for scope in SCOPES:
        assert runtime.preferences.read(owner, search, scope)["versions"] == {
            "current_search": 0,
            "persistent": 0,
        }
    started = now()
    run_id = await runtime.start(
        owner, thread, str(uuid4()), case["text"], parent_usage={"model_transport_retries": 1}
    )
    events = [json.loads(frame.split("data: ", 1)[1]) async for frame in runtime.stream(run_id)]
    run = await runtime.status(owner, run_id)
    snapshots = {scope: runtime.preferences.read(owner, search, scope) for scope in SCOPES}
    outcome = grade(case, run, events, snapshots, runtime.preferences.history(owner, search))
    if case.get("handoff"):
        await verify_research_input(runtime, run, owner, search, snapshots, outcome, reader)
    return dict(outcome, thread_id=thread, started_at=started, finished_at=now())


async def run_live(cases, settings, api_key, *, digest=DIGEST, request_cap=3, per_case_cap=None):
    url = make_url(settings.database_url)
    assert url.get_backend_name() == "postgresql" and url.database == "homematch_test"
    dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
    engine = build_engine(settings.database_url)
    wire = CappedTransport(
        httpx.AsyncHTTPTransport(retries=0),
        capture_decisions=bool(per_case_cap),
        request_cap=request_cap,
    )
    outcomes = []
    try:
        Base.metadata.create_all(engine)
        sessions = make_session_factory(engine)
        runtime = ChatRuntime(
            sessions,
            PreferenceService(sessions),
            MemoryService(sessions, engine, settings),
            settings,
        )
        async with runtime.mcp.lifespan(), AsyncPostgresSaver.from_conn_string(dsn) as saver:
            await saver.setup()
            agent = LiveAgent(settings, saver, api_key=api_key, gemini_transport=wire)
            runtime.model = agent
            try:
                for index, case in enumerate(cases, 1):
                    limit = len(wire.requests) + per_case_cap if per_case_cap else index + 1
                    wire.case, wire.limit = case["id"], min(request_cap, limit)
                    wire.initial_args = case.get("initial_args")
                    outcome = await exercise(case, runtime)
                    if "informational_question" in case:
                        checkpoint = await saver.aget(
                            {"configurable": {"thread_id": outcome["thread_id"]}}
                        )
                        decision = checkpoint["channel_values"].get("structured_response")
                        info = getattr(decision, "information_answer", None)
                        delivered = bool(
                            info
                            and contains_quote(case["text"], info.question_quote)
                            and info.explanation in outcome["reply_text"]
                        )
                        outcome["grounded_answer_delivered"] = delivered
                        if not delivered:
                            outcome["issues"].append("INFORMATIONAL_ANSWER_MISSING")
                    outcomes.append(outcome)
            finally:
                await agent.model.aclose()
    finally:
        await wire.aclose()
        engine.dispose()
    return {
        "gold_sha256": digest,
        "model": settings.gemini_model,
        "cases": outcomes,
        "requests": wire.requests,
        "blocked_by_cap": wire.blocked,
    }


@pytest.mark.live
@pytest.mark.skipif(os.getenv("LIVE_MIXED_HOLDOUT") != "1", reason="Requires live Gemini")
def test_live_mixed_scope_holdout():
    cases = locked_cases()
    settings = Settings(
        database_url=os.environ["TEST_DATABASE_URL"],
        model_mode="live",
        model_provider="gemini",
        memory_provider="none",
    )
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        report = runner.run(run_live(cases, settings, os.environ["GEMINI_API_KEY"]))
    print("MIXED_HOLDOUT_JSON " + json.dumps(report, ensure_ascii=True))
    assert 1 <= len(report["requests"]) <= 3 and not report["blocked_by_cap"]
    assert all(not row["issues"] for row in report["cases"]), "See MIXED_HOLDOUT_JSON"


@pytest.mark.live
@pytest.mark.skipif(os.getenv("LIVE_MIXED_FOLLOWUP") != "1", reason="Requires live Gemini")
def test_live_mixed_informational_followup():
    contents = GOLD.with_name("f01_mixed_followup.json").read_text(encoding="utf-8")
    digest = hashlib.sha256(contents.encode()).hexdigest()
    assert digest == "922a830dfc1dfdbdae04c9b2fd96063d67085651cda1b25028c3492e836b192c"
    settings = Settings(
        database_url=os.environ["TEST_DATABASE_URL"],
        model_mode="live",
        model_provider="gemini",
        memory_provider="none",
    )
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        report = runner.run(
            run_live(
                json.loads(contents),
                settings,
                os.environ["GEMINI_API_KEY"],
                digest=digest,
                request_cap=1,
            )
        )
    print("MIXED_FOLLOWUP_JSON " + json.dumps(report, ensure_ascii=True))
    assert len(report["requests"]) == 1 and not report["blocked_by_cap"]
    assert all(not row["issues"] for row in report["cases"])


@pytest.mark.live
@pytest.mark.skipif(os.getenv("LIVE_REPRESENTATION_HOLDOUT") != "1", reason="Requires live Gemini")
@pytest.mark.parametrize(
    ("filename", "expected_digest"),
    [
        (
            "f01_representation_holdout.json",
            "680bce40635b17733bae0b6d63b49cc303981108ebedfa6d78e28ad0d31b6eba",
        ),
        (
            "f01_representation_reserve.json",
            "f121a385c4cffae3e51460126738503afe181ca3896548f0aea01e7d743d158d",
        ),
    ],
    ids=["first", "reserve"],
)
def test_live_representation_holdout(filename, expected_digest):
    contents = GOLD.with_name(filename).read_text(encoding="utf-8")
    digest = hashlib.sha256(contents.encode()).hexdigest()
    assert digest == expected_digest
    settings = Settings(
        database_url=os.environ["TEST_DATABASE_URL"],
        model_mode="live",
        model_provider="gemini",
        memory_provider="none",
    )
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        report = runner.run(
            run_live(
                json.loads(contents),
                settings,
                os.environ["GEMINI_API_KEY"],
                digest=digest,
                request_cap=4,
                per_case_cap=2,
            )
        )
    print("REPRESENTATION_JSON " + json.dumps(report, ensure_ascii=True))
    assert 2 <= len(report["requests"]) <= 4 and not report["blocked_by_cap"]
    assert all(not row["issues"] for row in report["cases"])


@pytest.mark.live
@pytest.mark.skipif(os.getenv("LIVE_RESIDUAL_REVIEW") != "1", reason="Requires live Gemini review")
@pytest.mark.parametrize(
    ("filename", "expected_digest"),
    [
        (
            "f01_residual_review.json",
            "21d02d88f37cd01d74aa361b70abdf633f27bd2b20c7dc9854871409f890744c",
        ),
        (
            "f01_residual_review_followup.json",
            "0fed8bb73b98a97af3d26f592b0cd1d8ae7d22de44ae0b2c309e339f83dcaec8",
        ),
    ],
    ids=["first", "followup"],
)
def test_live_residual_review_repairs_replayed_bad_decision(filename, expected_digest):
    contents = GOLD.with_name(filename).read_text(encoding="utf-8")
    digest = hashlib.sha256(contents.encode()).hexdigest()
    assert digest == expected_digest
    settings = Settings(
        database_url=os.environ["TEST_DATABASE_URL"],
        model_mode="live",
        model_provider="gemini",
        memory_provider="none",
    )
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        result = runner.run(
            run_live(
                json.loads(contents),
                settings,
                os.environ["GEMINI_API_KEY"],
                digest=digest,
                request_cap=1,
                per_case_cap=1,
            )
        )
    print("RESIDUAL_REVIEW_JSON " + json.dumps(result, ensure_ascii=True))
    assert len(result["requests"]) == 1 and not result["blocked_by_cap"]
    assert result["cases"][0]["counters"]["residual_review_calls"] == 1
    assert not result["cases"][0]["issues"]


def test_blind_cases_locked():
    locked_cases()


async def test_gemini_sdk_closes_shared_transport_once_without_sending():
    from unittest.mock import AsyncMock

    from langgraph.checkpoint.memory import InMemorySaver

    pool = httpx.AsyncHTTPTransport(retries=0)
    pool.aclose = AsyncMock(wraps=pool.aclose)
    wire = CappedTransport(pool)
    agent = LiveAgent(
        Settings(model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=wire,
    )
    await agent.model.aclose()
    await wire.aclose()
    pool.aclose.assert_awaited_once()
    assert not wire.requests


async def test_request_cap_prevents_a_fourth_send_and_reserves_the_second_turn():
    sent = []

    async def respond(req):
        sent.append(True)
        return httpx.Response(200)

    transport = CappedTransport(httpx.MockTransport(respond))
    async with httpx.AsyncClient(transport=transport) as client:
        transport.limit = 2
        for _ in range(2):
            await client.get("https://provider.invalid/")
        with pytest.raises(BudgetExceeded):
            await client.get("https://provider.invalid/")
        transport.limit = 3
        await client.get("https://provider.invalid/")
        with pytest.raises(BudgetExceeded):
            await client.get("https://provider.invalid/")
    assert len(transport.requests) == len(sent) == 3 and transport.blocked == 2


async def test_dev_control_scores_scopes_and_receipts_independently(tmp_path):
    from app.elicitation import Envelope

    current = "Lần này mình thuê cho ba người."
    default = "Lưu mặc định giúp mình là phòng bắt buộc có internet."
    case = {
        "id": "dev-synthetic",
        "text": f"{current} {default}",
        "expected": {
            "CURRENT_SEARCH": {"occupant_count": {"state": "KNOWN", "value": 3, "strength": None}},
            "PERSISTENT": {
                "amenities.internet": {"state": "KNOWN", "value": True, "strength": "HARD"}
            },
        },
        "hypothetical_fields": ["budget.target"],
    }

    class DevModel:
        async def invoke(self, turn, facts):
            for scope, fields in case["expected"].items():
                field, item = next(iter(fields.items()))
                quote = default if scope == "PERSISTENT" else current
                operation = {
                    "op": "SET",
                    "field": field,
                    "value": item["value"],
                    "strength": item["strength"],
                    "evidence_text": quote,
                }
                if scope == "PERSISTENT":
                    operation["scope_evidence"] = quote
                await turn.tool(
                    "update_preferences",
                    {
                        "scope": scope,
                        "expected_versions": turn.profile["versions"],
                        "operations": [operation],
                    },
                )
            return Envelope(reply_text="Mình hiểu rồi.")

    settings = Settings(database_url=f"sqlite:///{tmp_path / 'dev.db'}", memory_provider="none")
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
        runtime.model = DevModel()
        async with runtime.mcp.lifespan():
            passed = await exercise(case, runtime)
            assert passed["issues"] == []

            class EmptyModel:
                async def invoke(self, turn, facts):
                    return None

            runtime.model = EmptyModel()
            failed = await exercise(case, runtime)
            assert {
                "PROFILE_MISMATCH_PERSISTENT",
                "RECEIPT_CONTENT_MISMATCH_CURRENT_SEARCH",
                "FALLBACK",
                "MISSING_OR_UNSUCCESSFUL_RECEIPT",
            } <= set(failed["issues"])
            assert passed["thread_id"] != failed["thread_id"]
    finally:
        engine.dispose()
