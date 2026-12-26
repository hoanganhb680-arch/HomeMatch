import asyncio
import json
import os
from dataclasses import replace
from uuid import uuid4

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from test_chat import turn

from app.chat_model import LiveAgent
from app.db import Search, Snapshot, Thread
from app.domain import Mutation
from app.gemini_wire import GeminiReply, message_segments
from app.settings import Settings

pytest_plugins = ["test_chat"]


def test_gemini_decodes_an_unambiguous_integer_string_without_changing_domain_validation():
    from app.domain import Operation
    from app.gemini_wire import GeminiCatalogCriterion

    wire = {
        "op": "SET",
        "field": "budget.max",
        "value": "4000000",
        "evidence_text": "tối đa 4 triệu",
        "basis": "STATED",
    }
    parsed = GeminiCatalogCriterion.model_validate(wire)
    assert parsed.value == 4_000_000 and type(parsed.value) is int
    with pytest.raises(ValueError):
        Operation.model_validate({key: value for key, value in wire.items() if key != "basis"})
    with pytest.raises(ValueError):
        GeminiCatalogCriterion.model_validate(dict(wire, value="4 triệu"))


def test_idle_defer_does_not_require_a_segment_or_authorize_changes():
    text = "Someone else requested a search. I’m postponing mine."
    reply = GeminiReply(search_decision="POSTPONE", reply_text="OK")
    assert (
        reply.for_turn(text, pending=False).envelope(message_segments(text)).user_directive is None
    )
    with pytest.raises(ValueError):
        reply.for_turn(text, pending=True).envelope(message_segments(text))
    with pytest.raises(ValueError):
        GeminiReply(search_decision="CONTINUE", reply_text="OK").envelope(message_segments(text))


def test_wire_distinguishes_launch_from_wait_and_accepts_legacy_wait():
    choices = GeminiReply.model_json_schema()["properties"]["search_decision"]["enum"]
    assert "REQUEST_LISTINGS" not in choices
    for name, kind in [
        ("REQUEST_LISTINGS_NOW", "HANDOFF"),
        ("WAIT_FOR_CLARIFICATION", "REQUEST_SEARCH"),
        ("REQUEST_LISTINGS", "REQUEST_SEARCH"),
    ]:
        reply = GeminiReply.model_validate(
            {"search_decision": name, "listing_request_quote": "Show options", "reply_text": "OK"}
        )
        assert reply.envelope(["Show options"]).user_directive.kind == kind


def test_gemini_reply_requires_explicit_search_decision_at_wire_boundary():
    schema = GeminiReply.model_json_schema()
    assert "search_decision" in schema["required"]
    with pytest.raises(ValueError):
        GeminiReply.model_validate({"reply_text": "Bạn muốn chi bao nhiêu?"})


@pytest.mark.parametrize("quote", [None, "show me listings"])
def test_new_search_needs_its_own_current_request_evidence(quote):
    data = {"search_decision": "REQUEST_LISTINGS", "reply_text": "Mình sẽ tìm ngay."}
    if quote:
        data["listing_request_quote"] = quote
    reply = GeminiReply.model_validate(data).envelope(["My monthly limit is 4300000."])
    assert reply.user_directive is None and reply.reply_text != data["reply_text"]


def test_search_clarification_uses_grounded_search_goal_without_a_second_directive():
    parsed = GeminiReply.model_validate(
        {
            "search_decision": "START",
            "listing_request_quote": "Cho mình vài chỗ để xem ở Hoàng Mai.",
            "search_evidence_segment": 1,
            "reply_text": "Bạn dự tính chi bao nhiêu?",
        }
    ).envelope(["Cho mình vài chỗ để xem ở Hoàng Mai."])
    assert parsed.user_directive.kind == "REQUEST_SEARCH"
    assert parsed.user_directive.evidence_text == "Cho mình vài chỗ để xem ở Hoàng Mai."
    assert not parsed.questions


def test_keeping_pending_search_is_explicit_and_old_checkpoints_still_load():
    data = {"reply_text": "Mình hiểu.", "search_decision": "KEEP_SEARCH_STATE"}
    current = GeminiReply.model_validate(data)
    old = GeminiReply.model_validate(dict(data, search_decision="NONE"))
    assert current == old
    assert current.envelope(["Cảm ơn."]).user_directive is None
    postponement = GeminiReply.model_validate(
        dict(data, search_decision="POSTPONE", search_evidence_segment=1)
    )
    assert postponement.envelope(["Lúc khác xem tiếp."]).user_directive.kind == "DEFER_SEARCH"


@pytest.mark.parametrize(
    "search_decision,expected_kind,handoff",
    [
        ("REQUEST_LISTINGS_NOW", "HANDOFF", True),
        ("REQUEST_LISTINGS", "REQUEST_SEARCH", False),
    ],
)
def test_invalid_optional_asking_state_does_not_override_grounded_search(
    search_decision, expected_kind, handoff
):
    reply = GeminiReply.model_validate(
        {
            "reply_text": "I'll look.",
            "search_decision": search_decision,
            "listing_request_quote": "Please look.",
            "elicitation_action": "DISCOVERY",
        }
    )
    envelope = reply.envelope(["Please look."])
    assert envelope.user_directive.kind == expected_kind
    assert envelope.handoff_requested is handoff
    assert envelope.elicitation_update.action == "UNCHANGED"


def test_unfounded_search_goal_is_rejected():
    reply = GeminiReply.model_validate(
        {"search_decision": "START", "search_evidence_segment": 2, "reply_text": "Đã rõ."}
    ).envelope(["Tôi từng sống ở Hoàng Mai."])
    assert reply.user_directive is None and not reply.handoff_requested


def test_listing_request_with_immediate_timing_bypasses_clarification():
    reply = GeminiReply.model_validate(
        {
            "reply_text": "Mình hiểu.",
            "search_decision": "REQUEST_LISTINGS",
            "listing_request_quote": "Xem giúp mình",
            "search_timing": "USE_AVAILABLE_CRITERIA",
        }
    ).envelope(["Xem giúp mình những phòng đang có."])
    assert reply.user_directive.kind == "HANDOFF" and reply.handoff_requested


@pytest.mark.parametrize(
    ("decision", "message"),
    [
        ("START", "Mình muốn xem những phòng đang cho thuê."),
        ("CONTINUE", "Giới hạn của mình là bốn triệu."),
        ("POSTPONE", "Hẹn dịp khác."),
        ("SEARCH_NOW", "Cho mình xem các lựa chọn hiện có luôn."),
    ],
)
def test_search_decision_can_reference_an_unambiguous_current_message(decision, message):
    reply = GeminiReply(
        search_decision=decision,
        reply_text="Mình hiểu.",
        listing_request_quote=message if decision in {"START", "SEARCH_NOW"} else None,
    )
    assert reply.envelope([message]).user_directive.evidence_text == message
    for ambiguous in ([], ["Cô ấy vừa nhắc.", "Tôi muốn chờ."]):
        if reply.listing_request_quote:
            assert reply.envelope(ambiguous).user_directive is None
        else:
            with pytest.raises(ValueError, match="evidence"):
                reply.envelope(ambiguous)


def test_only_typed_current_reference_or_verbatim_legacy_quote_can_authorize_search():
    message = "Tôi đổi ý. Xem các căn đang đăng đi."

    def evidence(value):
        reply = GeminiReply(
            search_decision="REQUEST_LISTINGS_NOW",
            listing_request_quote=value,
            preference_patch=None,
            reply_text="",
        )
        return reply.search_trace(message_segments(message))["evidence"]

    assert evidence({"turn": "CURRENT"}) == "GROUNDED"
    assert evidence("Xem các căn đang đăng đi.") == "GROUNDED"
    assert evidence('{"turn":"CURRENT"}') == "UNBOUND"
    assert evidence("Hôm trước muốn xem căn hộ") == "UNBOUND"


async def test_first_gemini_request_keeps_catalog_without_repeating_openai_policy(runtime):
    from app.domain import FIELD_POLICIES

    sent = []

    def respond(request):
        payload = json.loads(request.content)
        sent.append(payload)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [
                                {
                                    "functionCall": {
                                        "name": "GeminiReply",
                                        "args": {
                                            "reply_text": "Mình hiểu.",
                                            "search_decision": "KEEP_SEARCH_STATE",
                                        },
                                    }
                                }
                            ],
                        },
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        run, _ = await turn(runtime, "Mình chỉ ghé xem qua.")
    finally:
        await agent.model.aclose()
    (payload,) = sent
    instruction = "".join(p["text"] for p in payload["systemInstruction"]["parts"])
    assert all(f"{field} (" in instruction for field in FIELD_POLICIES)
    assert len(instruction.encode()) < 16_000
    for policy in FIELD_POLICIES.values():
        assert f"{policy.priority}/{policy.impact}" in instruction
        assert all(item in instruction for item in policy.activation_context)
        assert all(item in instruction for item in (policy.options or ()))
    tool = next(
        d
        for tool in payload["tools"]
        for d in tool["functionDeclarations"]
        if d["name"] == "GeminiReply"
    )
    schema = tool["parameters_json_schema"]
    evidence = schema["properties"]["listing_request_quote"]["anyOf"]
    assert evidence == [{"$ref": "#/$defs/CurrentRequest"}, {"type": "null"}]
    operation = schema["$defs"]["GeminiCatalogCriterion"]
    assert "value" in operation["required"]
    assert {"type": "null"} in operation["properties"]["value"]["anyOf"]
    assert run["counters"]["model_http_trace"][0]["request_bytes"] > len(instruction.encode())
    assert run["status"] == "COMPLETED"


@pytest.mark.parametrize("include_grounded", [True, False])
async def test_chat_never_submits_stale_quotes_with_grounded_criteria(runtime, include_grounded):
    from sqlalchemy import select

    from app.db import ResearchJob

    old = "Trước đây mình dự tính tầm 8 triệu một tháng."
    request = "Đợt này nhà ở Phủ Lý. Tìm giúp mình luôn."
    await turn(runtime, old)
    stale = [
        {
            "field": "budget.target",
            "basis": "STATED",
            "op": "SET",
            "value": 8_000_000,
            "evidence_text": old,
        },
        {"field": "OUTSIDE_CATALOG", "basis": "STATED", "evidence_text": old},
        {
            "field": "location.area",
            "basis": "STATED",
            "op": "SET",
            "value": "Phủ Lý",
            "scope": "PERSISTENT",
            "scope_evidence": old,
            "evidence_text": "nhà ở Phủ Lý",
        },
    ]
    correct = {
        "field": "location.area",
        "basis": "STATED",
        "op": "SET",
        "value": "Phủ Lý",
        "evidence_text": "nhà ở Phủ Lý",
    }

    def respond(wire):
        assert "GeminiReply" in wire.content.decode()
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [
                                {
                                    "functionCall": {
                                        "name": "GeminiReply",
                                        "args": {
                                            "reply_text": "Mình hiểu.",
                                            "search_decision": "REQUEST_LISTINGS_NOW",
                                            "listing_request_quote": "Tìm giúp mình luôn.",
                                            "preference_patch": {
                                                "criteria": [*stale, correct]
                                                if include_grounded
                                                else stale
                                            },
                                        },
                                    }
                                }
                            ],
                        },
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    runtime.model = agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    key = str(uuid4())
    try:
        run, _ = await turn(runtime, request, key)
        replay, _ = await turn(runtime, request, key)
    finally:
        await agent.model.aclose()
    assert replay == run
    assert run["counters"]["model_http_attempts"] == 1
    receipts = run["result"]["receipts"]
    with runtime.sessions() as db:
        jobs = list(db.scalars(select(ResearchJob)))
        assert len(jobs) == int(include_grounded)
        assert len(receipts) == int(include_grounded)
        if include_grounded:
            assert receipts[0]["status"] == "SUCCESS"
            assert [item["field"] for item in receipts[0]["committed_changes"]] == ["location.area"]
            document = db.get(Snapshot, jobs[0].snapshot_id).document["profile"]
            assert document["items"]["location.area"]["value"] == "Phủ Lý"
            assert "budget.target" not in document["items"] and document["unresolved_notes"] == []
    assert runtime.preferences.read("alice", "search", "PERSISTENT")["profile"]["items"] == {}
    assert run["counters"]["rejected_ungrounded_criteria"] == len(stale)
    assert run["counters"]["update_preferences"] == int(include_grounded)
    assert not run["counters"].get("residual_review_calls")


@pytest.mark.parametrize("recovers", [True, False])
async def test_gemini_unavailable_uses_one_runtime_retry_and_records_http_outcome(
    runtime, recovers
):
    calls = 0

    async def respond(_request):
        nonlocal calls
        calls += 1
        if calls == 1 or not recovers:
            return httpx.Response(
                503, json={"error": {"code": 503, "status": "UNAVAILABLE", "message": "Overloaded"}}
            )
        parts = [
            {
                "functionCall": {
                    "name": "GeminiReply",
                    "args": {"reply_text": "Mình hiểu rồi.", "search_decision": "NONE"},
                }
            }
        ]
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": parts}, "finishReason": "STOP"}
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        run, _ = await turn(runtime, "Hôm nay mình chỉ ghé xem qua.")
    finally:
        await agent.model.aclose()
    assert calls == run["counters"]["model_http_attempts"] == 2
    assert run["counters"]["model_transport_retries"] == 1
    assert [attempt["status"] for attempt in run["counters"]["model_http_trace"]] == [
        503,
        200 if recovers else 503,
    ]
    assert run["status"] == ("COMPLETED" if recovers else "FAILED")
    if not recovers:
        assert run["result"]["error"] == "MODEL_UNAVAILABLE"
        assert "research" not in run["result"]


@pytest.mark.parametrize("headers_arrived", [False, True])
async def test_gemini_deadline_tracks_transport_boundary_without_recording_payload(
    runtime, headers_arrived
):
    import time

    async def stalled(request):
        callback = request.extensions["trace"]
        await callback("connection.connect_tcp.complete", {"host": "never-persist-connection"})
        await callback("http11.send_request_body.complete", {"request": "never-persist-body"})
        await callback("http11.receive_response_headers.started", {})
        if headers_arrived:
            await LiveAgent.http_response(httpx.Response(200, request=request))
            await callback("http11.receive_response_body.started", {})
        await asyncio.sleep(8)
        raise AssertionError("deadline not enforced")

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(stalled),
    )
    runtime.model = agent
    try:
        run_id = await runtime.start(
            "alice",
            "thread",
            str(uuid4()),
            "Xem giúp các lựa chọn.",
            parent_deadline=time.time() + 2.5,
        )
        async for _ in runtime.stream(run_id):
            pass
        run = await runtime.status("alice", run_id)
    finally:
        await agent.model.aclose()
    assert run["result"]["error"] == "MODEL_DEADLINE"
    (attempt,) = run["counters"]["model_http_trace"]
    assert attempt["phase"] == (
        "receive_response_body" if headers_arrived else "receive_response_headers"
    )
    assert attempt["status"] == (200 if headers_arrived else None)
    assert (
        0 <= attempt["connect_tcp_ms"] <= attempt["send_request_body_ms"] <= attempt["elapsed_ms"]
    )
    assert "never-persist" not in str(run["counters"])
    assert not run["result"].get("receipts") and not run["result"].get("research")


async def test_gemini_deadline_before_http_response_never_requeues_a_search(runtime):
    import time

    async def respond(_request):
        await asyncio.sleep(8)
        raise AssertionError("the parent deadline must cancel the request")

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        run_id = await runtime.start(
            "alice",
            "thread",
            str(uuid4()),
            "Mình muốn xem phòng.",
            parent_deadline=time.time() + 2.5,
        )
        async for _ in runtime.stream(run_id):
            pass
        run = await runtime.status("alice", run_id)
    finally:
        await agent.model.aclose()
    assert run["status"] == "FAILED" and run["result"]["error"] == "MODEL_DEADLINE"
    (attempt,) = run["counters"]["model_http_trace"]
    assert attempt["status"] is None and attempt["duration_ms"] is None
    assert 0 < attempt["elapsed_ms"] < 2500
    assert attempt["phase"] == "dispatch"
    assert attempt["request_bytes"] > 0
    assert run["counters"]["model_http_attempts"] == 1
    assert "research" not in run["result"]


@pytest.mark.parametrize("status", [429, 503])
async def test_gemini_retry_after_prevents_duplicate_spend_or_jobs(runtime, status):
    calls = []

    async def busy(request):
        calls.append(request.method)
        return httpx.Response(
            status,
            headers={"retry-after": "45"},
            json={"error": {"code": status, "message": "temporarily busy"}},
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(busy),
    )
    runtime.model = agent
    try:
        first, _ = await turn(runtime, "Chào bạn.")
        second, _ = await turn(runtime, "Mình thử lại.")
        assert len(calls) == 1
        assert first["counters"]["model_http_attempts"] == 1
        assert second["counters"]["model_http_attempts"] == 0
        for run in (first, second):
            assert run["result"]["error"] == "MODEL_UNAVAILABLE"
            assert "research" not in run["result"]
    finally:
        await agent.model.aclose()


async def test_gemini_cooldown_skips_paid_attempts_and_recovers_on_one_provider_probe(runtime):
    calls = 0

    async def respond(_request):
        nonlocal calls
        calls += 1
        if calls <= 2:
            return httpx.Response(503, json={"error": {"code": 503, "status": "UNAVAILABLE"}})
        call = {
            "name": "GeminiReply",
            "args": {"search_decision": "NONE", "reply_text": "Mình hiểu."},
        }
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {"role": "model", "parts": [{"functionCall": call}]},
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        await turn(runtime, "Chào bạn.")
        blocked, _ = await turn(runtime, "Mình thử lại.")
        assert blocked["result"]["error"] == "MODEL_UNAVAILABLE"
        assert blocked["counters"]["model_http_attempts"] == 0 and calls == 2
        assert "research" not in blocked["result"]
        agent.gemini_retry_after = 0
        recovered, _ = await turn(runtime, "Bạn nghe mình nói không?")
        assert recovered["status"] == "COMPLETED" and calls == 3
        after, _ = await turn(runtime, "Cảm ơn.")
        assert after["status"] == "COMPLETED" and calls == 4
    finally:
        await agent.model.aclose()


async def test_gemini_commits_typed_patch_and_stores_search_goal_in_one_decision(runtime):
    source = "Cho mình xem vài chỗ ở Hoàng Mai nhé."
    declarations = []

    async def respond(request):
        declarations.extend(json.loads(request.content)["tools"][0]["functionDeclarations"])
        reply = {
            "reply_text": "Mình hiểu.",
            "search_decision": "START",
            "listing_request_quote": "Cho mình xem vài chỗ",
            "search_evidence_segment": 1,
            "questions": [
                {"text": "Bạn muốn chi tối đa bao nhiêu?", "kind": "CLARIFY", "field": "budget.max"}
            ],
            "preference_patch": {
                "criteria": [
                    {
                        "op": "SET",
                        "field": "location.area",
                        "value": "Hoàng Mai",
                        "evidence_text": "Hoàng Mai",
                        "basis": "STATED",
                    }
                ]
            },
        }
        parts = [{"functionCall": {"name": "GeminiReply", "args": reply}}]
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": parts}, "finishReason": "STOP"}
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        run, _ = await turn(runtime, source)
    finally:
        await agent.model.aclose()
    # Check what actually crossed the SDK boundary, including every allowed value type.
    # A mock Gemini can return valid arguments even if its declared schema forbids them.
    decl = next(d for d in declarations if d["name"] == "GeminiReply")
    from jsonschema import Draft202012Validator

    schema = decl["parameters_json_schema"]
    # A search can reuse an unchanged profile, but silence about edits is ambiguous.
    assert schema["propertyOrdering"][:3] == [
        "preference_patch",
        "search_decision",
        "listing_request_quote",
    ]
    unchanged = {
        "search_decision": "REQUEST_LISTINGS_NOW",
        "listing_request_quote": {"turn": "CURRENT"},
        "reply_text": "Đang tìm",
        "information_answer": None,
    }
    validator = Draft202012Validator(schema)
    assert not validator.is_valid(unchanged)
    validator.validate({**unchanged, "preference_patch": None})
    for invalid in (
        '{"turn":"CURRENT"}',
        {"turn": "PAST"},
        {"turn": "CURRENT", "message_id": "other"},
    ):
        assert not validator.is_valid(
            {**unchanged, "preference_patch": None, "listing_request_quote": invalid}
        )
    assert "evidence_segment" not in schema["properties"]
    assert "search_evidence_segment" not in schema["properties"]
    residual = schema["$defs"]["GeminiResidualCriterion"]["properties"]
    assert "op" not in residual
    assert "strength" in residual
    for field, value in [
        ("location.area", "Hoàng Mai"),
        ("budget.max", 6_500_000),
        ("amenities.internet", True),
        ("property_type", ["STUDIO"]),
        ("move_in_date", {"start": "2027-02-08", "precision": "DAY"}),
        ("lease_duration", {"min_months": 3, "max_months": 8}),
        ("priorities", {"weights": {"location.area": 80}}),
    ]:
        validator.validate(
            {
                "information_answer": None,
                "reply_text": "Mình hiểu.",
                "search_decision": "KEEP_SEARCH_STATE",
                "listing_request_quote": None,
                "preference_patch": {
                    "criteria": [
                        {
                            "op": "SET",
                            "field": field,
                            "value": value,
                            "basis": "STATED",
                            "evidence_text": "fixture",
                        }
                    ]
                },
            }
        )
    assert not run["counters"]["fallback"]
    assert run["counters"]["model_http_attempts"] == run["counters"]["update_preferences"] == 1
    assert run["result"]["receipts"][0]["status"] == "SUCCESS"
    thread = await runtime.conversation("alice", "thread")
    assert thread["state"]["pending_search"]["waiting_for"] == "budget.max"


@pytest.mark.parametrize("basis", [None, "EXPLORATORY"])
async def test_gemini_needs_profile_intent_before_either_write_path(runtime, basis, caplog):
    source = "Thêm hai triệu thì thường xem được những lựa chọn gì?"
    operation = {"op": "SET", "field": "budget.max", "value": 2_000_000, "evidence_text": source}
    if basis is not None:
        operation["basis"] = basis
    patch = {"criteria": [operation]}
    reply = {"reply_text": "Mình có thể giải thích.", "search_decision": "KEEP_SEARCH_STATE"}
    reply["preference_patch"] = patch
    responses = [{"name": "GeminiReply", "args": reply}]

    async def respond(_request):
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {"role": "model", "parts": [{"functionCall": responses.pop(0)}]},
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        run, _ = await turn(runtime, source)
    finally:
        await agent.model.aclose()
    assert run["status"] == "COMPLETED"
    assert not run["result"]["receipts"]
    assert runtime.preferences.history("alice", "search") == []
    assert "budget.max" not in runtime.preferences.read("alice", "search")["profile"]["items"]
    if basis is None:
        messages = [
            record.getMessage()
            for record in caplog.records
            if record.name == "homematch.chat_model"
        ]
        assert any("provider_reply_rejected provider=gemini stage=graph" in m for m in messages)
        assert all(source not in m and "evidence_text" not in m for m in messages)


def test_gemini_patch_keeps_only_adopted_criteria_in_a_mixed_turn():
    from app.gemini_wire import GeminiTurnPatch

    patch = GeminiTurnPatch.model_validate(
        {
            "criteria": [
                {
                    "op": "SET",
                    "field": "amenities.parking",
                    "value": True,
                    "evidence_text": "Cần có chỗ để xe.",
                    "basis": "STATED",
                },
                {
                    "op": "SET",
                    "field": "budget.max",
                    "value": 5_500_000,
                    "evidence_text": "Thử tính với 5,5 triệu thì sao?",
                    "basis": "EXPLORATORY",
                },
            ]
        }
    )
    (batch,) = patch.stated_batches()
    assert [op["field"] for op in batch["operations"]] == ["amenities.parking"]


@pytest.mark.parametrize("concurrent_edit", [False, True])
async def test_gemini_mixed_scope_and_basis_use_receipts(runtime, concurrent_edit):
    current = "Đợt này mình chọn Hoàng Mai."
    consent = "Cho các lần thuê sau, mình cần chỗ để xe."
    note = "Về sau, nếu ở tầng cao thì cần chỗ để xe trong nhà."
    question = "Nếu tăng ngân sách lên 5 triệu thì sao?"
    source = f"{current} {consent} {note} {question}"
    patch = {
        "criteria": [
            {
                "op": "SET",
                "field": "location.area",
                "value": "Hoàng Mai",
                "basis": "STATED",
                "evidence_text": current,
            },
            {
                "op": "SET",
                "field": "amenities.parking",
                "value": True,
                "basis": "STATED",
                "scope": "PERSISTENT",
                "evidence_text": consent,
                "scope_evidence": consent,
            },
            {
                "op": "SET",
                "field": "budget.max",
                "value": 5_000_000,
                "basis": "EXPLORATORY",
                "evidence_text": question,
            },
            {
                "field": "CONDITIONAL_RELATION",
                "basis": "STATED",
                "scope": "PERSISTENT",
                "evidence_text": note,
                "scope_evidence": note,
            },
            {"field": "OUTSIDE_CATALOG", "basis": "EXPLORATORY", "evidence_text": question},
        ],
    }
    if concurrent_edit:
        original = runtime.mcp.call

        async def edit_after_first_write(*args):
            result = await original(*args)
            if args[2] == "update_preferences" and result.get("status") == "SUCCESS":
                form = Mutation.model_validate(
                    {
                        "operation_id": str(uuid4()),
                        "expected_versions": result["versions"],
                        "scope": "PERSISTENT",
                        "operations": [{"op": "SET", "field": "property_type", "value": ["ROOM"]}],
                    }
                )
                assert runtime.preferences.update("alice", "search", form).status == "SUCCESS"
            return result

        runtime.mcp.call = edit_after_first_write

    answer = "Ngân sách cao hơn có thể mở rộng lựa chọn, tùy giá thuê thực tế."
    reply = {
        "reply_text": "Đã lưu mức 5 triệu.",
        "search_decision": "KEEP_SEARCH_STATE",
        "information_answer": {"question_quote": question, "explanation": answer},
    }
    reply["preference_patch"] = patch
    calls = [{"name": "GeminiReply", "args": reply}]

    async def respond(request):
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [
                                {"functionCall": residual_keep_reply(request, 3) or calls.pop(0)}
                            ],
                        },
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        run, _ = await turn(runtime, source)
    finally:
        await agent.model.aclose()
    assert run["status"] == "COMPLETED"
    assert run["counters"]["model_decisions"] == 2
    assert run["counters"]["logical_tool_calls"] == run["counters"]["update_preferences"] == 2
    assert len(run["result"]["receipts"]) == (1 if concurrent_edit else 2)
    current_profile = runtime.preferences.read("alice", "search", "CURRENT_SEARCH")["profile"]
    defaults = runtime.preferences.read("alice", "search", "PERSISTENT")["profile"]
    assert set(current_profile["items"]) == {"location.area"}
    assert not current_profile["unresolved_notes"]
    assert "5 triệu" not in run["result"]["text"]
    if concurrent_edit:
        assert set(defaults["items"]) == {"property_type"}
        assert not defaults["unresolved_notes"]
        assert "chưa cập nhật" in run["result"]["text"]
    else:
        assert answer in run["result"]["text"]
        assert set(defaults["items"]) == {"amenities.parking"}
        assert [entry["text"] for entry in defaults["unresolved_notes"]] == [note]
        assert defaults["items"]["amenities.parking"]["source"] == "USER_MESSAGE"


def test_information_answer_requires_current_question_and_discards_write_prose():
    reply = GeminiReply.model_validate(
        {
            "search_decision": "KEEP_SEARCH_STATE",
            "reply_text": "Đã lưu studio.",
            "claims_profile_write": True,
            "information_answer": {
                "question_quote": "Studio là gì?",
                "explanation": "Studio có khu ngủ và sinh hoạt chung.",
            },
        }
    )
    assert reply.filtered_reply("Ngân sách 4 triệu. Studio là gì?").reply_text == (
        "Studio có khu ngủ và sinh hoạt chung."
    )
    ungrounded = reply.filtered_reply("Ngân sách 4 triệu. Cho mình biết về tiền cọc.")
    assert "studio" not in ungrounded.reply_text.lower() and not ungrounded.claims_profile_write


@pytest.mark.live
@pytest.mark.skipif(
    os.getenv("LIVE_PENDING_ANSWER") != "1", reason="Calls Gemini and public rental sources"
)
@pytest.mark.parametrize("answer,search", [("4 triệu nhé", True), ("để mai tìm", False)])
async def test_live_short_answer_from_seeded_pending_turn(runtime, monkeypatch, answer, search):
    from app.elicitation import Envelope, Question, UserDirective
    from app.research_pilot import discover

    class OpeningTurn:
        async def invoke(self, current, facts):
            receipt = await current.tool(
                "update_preferences",
                {
                    "scope": "CURRENT_SEARCH",
                    "expected_versions": current.profile["versions"],
                    "operations": [
                        {
                            "op": "SET",
                            "field": "location.area",
                            "value": "Đống Đa",
                            "evidence_text": "Đống Đa",
                        }
                    ],
                },
            )
            assert receipt["status"] == "SUCCESS"
            return Envelope(
                reply_text="Bạn muốn chi tối đa bao nhiêu?",
                questions=[Question(kind="CLARIFY", field="budget.max")],
                question_fields=["budget.max"],
                user_directive=UserDirective(
                    kind="REQUEST_SEARCH", evidence_text=current.message.text
                ),
            )

    runtime.model = OpeningTurn()
    opened, _ = await turn(runtime, "Tìm giúp mình phòng trọ ở Đống Đa.")
    thread = await runtime.conversation("alice", "thread")
    assert thread["state"]["pending_search"]["waiting_for"] == "budget.max"
    monkeypatch.setattr("app.chat_research.discover", discover)
    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key=os.environ["GEMINI_API_KEY"],
    )
    runtime.model = agent
    try:
        # Consume the optional retry allowance up front to avoid repeating an unavailable provider.
        run_id = await runtime.start(
            "alice", "thread", str(uuid4()), answer, parent_usage={"model_transport_retries": 1}
        )
        async for _ in runtime.stream(run_id):
            pass
        run = await runtime.status("alice", run_id)
    finally:
        await agent.model.aclose()
    print(
        "Gemini follow-up",
        repr(answer),
        run["status"],
        run["result"].get("error"),
        run["counters"]["model_http_attempts"],
    )
    assert run["status"] == "COMPLETED" and not run["counters"]["fallback"]
    assert run["result"]["handoff_requested"] is search
    assert "pending_search" not in (await runtime.conversation("alice", "thread"))["state"]
    if search:
        assert run["result"]["search_request_run_id"] == opened["id"]
        async with asyncio.timeout(50):
            while True:
                report = (await runtime.status("alice", run_id))["result"]["research"]
                if report["status"] not in ("QUEUED", "READING"):
                    break
                await asyncio.sleep(0.1)
        assert (report["status"], report["area"], report["max_rent_vnd"]) == (
            "COMPLETED",
            "Đống Đa",
            4000000,
        )
    else:
        assert "research" not in run["result"]


async def test_native_gemini_round_trip_preserves_signature_and_grounds_stop(runtime):
    requests = []
    source = (
        "Cho tất cả đợt thuê về sau, chỗ ở phải có nhà vệ sinh dùng riêng. "
        "Mình muốn để cuộc trao đổi lại đây."
    )
    patch = {
        "criteria": [
            {
                "scope": "PERSISTENT",
                "op": "SET",
                "field": "amenities.private_bathroom",
                "value": True,
                "strength": "HARD",
                "evidence_text": "chỗ ở phải có nhà vệ sinh dùng riêng",
                "scope_evidence": "Cho tất cả đợt thuê về sau",
                "basis": "STATED",
            }
        ],
    }

    async def respond(request):
        assert request.url.host == "generativelanguage.googleapis.com"
        assert request.headers["x-goog-api-key"] == "test-only"
        payload = json.loads(request.content)
        requests.append(payload)
        functions = {
            item["name"]: item
            for group in payload["tools"]
            for item in group["functionDeclarations"]
        }
        assert set(functions) == {"get_preferences", "GeminiReply"}
        reply_schema = (
            functions["GeminiReply"].get("parameters_json_schema")
            or functions["GeminiReply"]["parameters"]
        )
        assert "search_decision" in reply_schema["required"]
        assert "information_answer" in reply_schema["required"]
        ordering = reply_schema["propertyOrdering"]
        assert ordering.index("information_answer") < ordering.index("reply_text")
        assert "amenities.private_bathroom" in json.dumps(payload["systemInstruction"])
        parts = []
        if len(requests) == 1:
            parts.append(
                {
                    "functionCall": {
                        "name": "get_preferences",
                        "args": {"scope": "EFFECTIVE"},
                    },
                    "thoughtSignature": "c2ln",
                }
            )
        else:
            contents = [part for message in payload["contents"] for part in message["parts"]]
            assert any(part.get("thoughtSignature") == "c2ln" for part in contents)
            assert any("versions" in str(part.get("functionResponse")) for part in contents)
            assert runtime.preferences.read("alice", "search")["versions"]["persistent"] == 0
        if len(requests) > 1:
            parts.append(
                {
                    "functionCall": {
                        "name": "GeminiReply",
                        "args": {
                            "reply_text": "Mình sẽ dừng ở đây.",
                            "search_decision": "NONE",
                            "directive": "STOP_QUESTIONS",
                            "directive_evidence_text": "Mình muốn để cuộc trao đổi lại đây.",
                            "preference_patch": patch,
                        },
                    }
                }
            )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": parts}, "finishReason": "STOP"}
                ],
                "usageMetadata": {
                    "promptTokenCount": 100,
                    "candidatesTokenCount": 30,
                    "totalTokenCount": 130,
                },
            },
        )

    settings = replace(Settings(), model_provider="gemini")
    async with httpx.MockTransport(respond) as transport:
        runtime.model = LiveAgent(
            settings, InMemorySaver(), api_key="test-only", gemini_transport=transport
        )
        run, _ = await turn(runtime, source)
    assert run["status"] == "COMPLETED" and not run["counters"]["fallback"]
    assert run["counters"]["model_http_attempts"] == len(requests) == 2
    assert (
        run["result"]["receipts"][0]["committed_changes"][0]["field"]
        == "amenities.private_bathroom"
    )
    state = (await runtime.conversation("alice", "thread"))["state"]
    assert state["stop_reason"] == "USER_REQUESTED_STOP"


def test_gemini_cannot_ground_a_directive_in_a_nonexistent_segment():
    reply = GeminiReply(
        reply_text="Mình sẽ dừng.",
        search_decision="NONE",
        directive="STOP_QUESTIONS",
        evidence_segment=3,
    )
    with pytest.raises(ValueError, match="current message segment"):
        reply.envelope(message_segments("Mình đang hỏi về nhà. Mình vẫn muốn trao đổi."))


@pytest.mark.parametrize(
    ("reply_text", "expected"),
    [
        (
            "Vâng, tôi đã nắm được thông tin này. Bạn muốn bắt đầu tìm kiếm theo các tiêu chí nào không?",
            "Vâng, tôi đã nắm được thông tin này.",
        ),
        (
            (
                "Vâng, tôi đã nắm được thông tin đó chỉ là chuyện cũ. Chúng ta bắt đầu tìm nhà nhé? "
                "Bạn đang tìm kiếm loại hình nhà ở nào tại khu vực nào?"
            ),
            "Vâng, tôi đã nắm được thông tin đó chỉ là chuyện cũ.",
        ),
    ],
)
async def test_native_gemini_preserves_acknowledgment_with_unstructured_questions(
    runtime, reply_text, expected
):
    source = (
        "Trước đây tôi hay tập bơi ở hồ bơi Mây Đồng Hồ vào sáng chủ nhật. "
        "Tôi chỉ đang kể một chuyện cũ, không phải tiêu chí tìm nhà. Bạn chỉ cần đáp ngắn gọn."
    )

    async def respond(_request):
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [
                                {
                                    "functionCall": {
                                        "name": "GeminiReply",
                                        "args": {
                                            "reply_text": reply_text,
                                            "search_decision": "NONE",
                                        },
                                    }
                                }
                            ],
                        },
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    async with httpx.MockTransport(respond) as transport:
        runtime.model = LiveAgent(
            replace(Settings(), model_provider="gemini"),
            InMemorySaver(),
            api_key="test-only",
            gemini_transport=transport,
        )
        run, _ = await turn(runtime, source)

    assert run["result"]["text"] == expected
    assert run["status"] == "COMPLETED"
    assert not run["counters"]["fallback"]
    assert run["counters"]["model_http_attempts"] == 1
    assert run["counters"]["logical_tool_calls"] == 0
    assert run["result"]["committed_operation_ids"] == []
    state = (await runtime.conversation("alice", "thread"))["state"]
    assert state["mode"] == "ACTIVE" and state["pending_questions"] == []


def test_gemini_does_not_publish_a_reply_containing_only_an_unstructured_question():
    reply = GeminiReply(reply_text="Bạn tìm nhà ở đâu？", search_decision="NONE")
    with pytest.raises(ValueError, match="reply_text"):
        reply.envelope(["Mình chỉ đang kể lại chuyện cũ."])


def test_gemini_keeps_the_structured_question_for_server_validation():
    reply = GeminiReply(
        reply_text="Bạn muốn đổi chủ đề? Mình hiểu rồi.",
        search_decision="NONE",
        questions=[{"text": "Bạn muốn thuê ở khu nào？", "kind": "CORE", "field": "location.area"}],
    )
    envelope = reply.envelope(["Bây giờ mình muốn bắt đầu tìm nhà."])
    assert envelope.reply_text == "Mình hiểu rồi. Bạn muốn thuê ở khu nào?"
    assert envelope.question_fields == ["location.area"]


@pytest.mark.parametrize(
    ("during_call", "previous_question"), [(False, True), (True, True), (True, False)]
)
async def test_native_gemini_drops_a_question_resolved_by_the_form(
    runtime, during_call, previous_question
):
    if previous_question:
        await turn(runtime, "Xin chào")
        previous = (await runtime.conversation("alice", "thread"))["state"]
        assert previous["pending_questions"][0]["field"] == "location.area"

    def save_form():
        saved = runtime.preferences.update(
            "alice",
            "search",
            Mutation.model_validate(
                {
                    "scope": "CURRENT_SEARCH",
                    "operation_id": str(uuid4()),
                    "expected_versions": {"persistent": 0, "current_search": 0},
                    "operations": [
                        {"op": "SET", "field": "location.area", "value": "Phường Hoa Giấy"},
                        {"op": "SET", "field": "budget.max", "value": 6_200_000},
                    ],
                }
            ),
        )
        assert saved.status == "SUCCESS"

    if not during_call:
        save_form()
    expected = "Khu vực bạn đang chọn trong hồ sơ là Phường Hoa Giấy."
    contexts = []

    async def respond(request):
        prefix = "Dữ liệu tham khảo của hệ thống: "
        for content in json.loads(request.content)["contents"]:
            for part in content["parts"]:
                text = part.get("text", "")
                if text.startswith(prefix):
                    contexts.append(json.loads(text.removeprefix(prefix)))
        if during_call:
            save_form()
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [
                                {
                                    "functionCall": {
                                        "name": "GeminiReply",
                                        "args": {
                                            "reply_text": expected,
                                            "search_decision": "NONE",
                                            "questions": [
                                                {
                                                    "kind": "CLARIFY",
                                                    "field": "location.area",
                                                    "text": expected
                                                    + " Bạn có muốn tiếp tục tìm nhà ở khu vực này không?",
                                                }
                                            ],
                                        },
                                    }
                                }
                            ],
                        },
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    async with httpx.MockTransport(respond) as transport:
        runtime.model = LiveAgent(
            replace(Settings(), model_provider="gemini"),
            InMemorySaver(),
            api_key="test-only",
            gemini_transport=transport,
        )
        run, events = await turn(
            runtime,
            "Bạn xem giúp khu vực mình đang chọn trong hồ sơ hiện tại. Nói lại tên khu vực giúp mình nhé.",
        )

    assert run["result"]["text"] == expected
    assert run["status"] == "COMPLETED" and not run["counters"]["fallback"]
    assert run["counters"]["model_http_attempts"] == 1
    assert run["result"]["receipts"] == []
    assert run["result"]["versions"]["current_search"] == 1
    assert all("?" not in event.get("text", "") for event in events)
    assert len(contexts) == 1
    context = contexts[0]
    assert ("location.area" in context["eligible_question_fields"]) == during_call
    assert bool(context["state"]["pending_questions"]) == (during_call and previous_question)
    if not during_call:
        assert context["effective_profile"]["items"]["location.area"]["value"] == "Phường Hoa Giấy"
    state = (await runtime.conversation("alice", "thread"))["state"]
    assert state["pending_questions"] == [] and state["mode"] == "ACTIVE"


@pytest.mark.parametrize("shape", ["invalid", "omitted", "empty"])
async def test_native_gemini_cannot_handoff_after_rejected_patch_payload(runtime, shape):
    async def respond(request):
        args = {
            "reply_text": "Mình hiểu.",
            "search_decision": "REQUEST_LISTINGS_NOW",
            "listing_request_quote": "tìm giúp mình",
            "preference_patch": {
                "criteria": [{"field": "budget.max", "op": "SET", "value": 3800000}]
            },
        }
        if shape == "omitted":
            del args["preference_patch"]
        elif shape == "empty":
            args["preference_patch"] = {"criteria": []}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [{"functionCall": {"name": "GeminiReply", "args": args}}],
                        },
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        run, _ = await turn(runtime, "Hạ ngân sách xuống còn 3,8 triệu rồi tìm giúp mình.")
    finally:
        await agent.model.aclose()
    assert run["counters"]["fallback"]
    assert run["result"]["receipts"] == [] and "research_job_id" not in run["result"]


@pytest.mark.parametrize("shape", ["missing_field", "invalid_kind"])
async def test_invalid_question_cannot_erase_valid_mixed_scope_decision(runtime, shape):
    # A Gemini CORE question with no field produced two receipts followed by a fallback.
    text = "Về sau luôn cần có điều hòa. Lượt này chọn Hà Đông. Nếu tăng tiền thuê thì sao?"
    explanation = "Khoảng giá cao hơn có thể mở rộng lựa chọn."
    question = {"kind": "CORE", "text": "Bạn muốn chi bao nhiêu?"}
    if shape == "invalid_kind":
        question.update(kind="BUDGET", field="budget.max")
    args = {
        "search_decision": "KEEP_SEARCH_STATE",
        "listing_request_quote": None,
        "reply_text": "Đã nâng tiền thuê.",
        "claims_profile_write": True,
        "questions": [question],
        "information_answer": {
            "question_quote": "Nếu tăng tiền thuê thì sao?",
            "explanation": explanation,
        },
        "preference_patch": {
            "criteria": [
                {
                    "op": "SET",
                    "basis": "STATED",
                    "field": "amenities.air_conditioning",
                    "value": True,
                    "scope": "PERSISTENT",
                    "evidence_text": "Về sau luôn cần có điều hòa",
                    "scope_evidence": "Về sau luôn cần có điều hòa",
                },
                {
                    "op": "SET",
                    "basis": "STATED",
                    "field": "location.area",
                    "value": "Hà Đông",
                    "evidence_text": "Lượt này chọn Hà Đông",
                },
            ]
        },
    }

    def respond(request):
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [{"functionCall": {"name": "GeminiReply", "args": args}}],
                        },
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    runtime.model = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    try:
        run, _ = await turn(runtime, text)
    finally:
        await runtime.model.model.aclose()
    assert run["result"]["versions"] == {"current_search": 1, "persistent": 1}
    assert [r["status"] for r in run["result"]["receipts"]] == ["SUCCESS", "SUCCESS"]
    assert run["counters"]["model_http_attempts"] == 1 and not run["counters"]["fallback"]
    assert run["counters"]["question_proposals_rejected"] == 1
    assert explanation in run["result"]["text"] and "Đã nâng" not in run["result"]["text"]
    assert "?" not in run["result"]["text"]
    assert (await runtime.conversation("alice", "thread"))["state"]["mode"] == "ACTIVE"


def test_gemini_requires_a_catalog_decision_before_saving_a_note():
    from app.domain import FIELD_POLICIES
    from app.gemini_wire import GeminiTurnPatch

    quote = "Chỉ nhận căn sát đường khi cửa sổ phòng ngủ mở ra phía sân."
    old_free_note = {
        "operations": [],
        "unresolved_notes": [{"text": quote, "evidence_text": quote, "basis": "STATED"}],
    }
    with pytest.raises(ValueError):
        GeminiTurnPatch.model_validate(old_free_note)
    assert GeminiTurnPatch.model_validate({"criteria": []}).stated_batches() == []

    def patch(**item):
        return GeminiTurnPatch.model_validate(
            {"criteria": [{"basis": "STATED", "evidence_text": quote, **item}]}
        )

    note = patch(field="CONDITIONAL_RELATION", op="SET", strength="HARD").stated_batches()[0]
    assert note["operations"] == [] and note["unresolved_notes"][0]["text"] == quote
    with pytest.raises(ValueError):
        patch(field="OUTSIDE_CATALOG", value=True).stated_batches()
    with pytest.raises(ValueError):
        patch(field="unknown.key", value=True).stated_batches()
    for key, policy in FIELD_POLICIES.items():
        if policy.kind == "boolean":
            change = patch(field=key, op="SET", value=True).stated_batches()[0]
            assert change["operations"][0]["field"] == key and not change["unresolved_notes"]


def residual_keep_reply(request, *indices):
    functions = json.loads(request.content)["tools"][0]["functionDeclarations"]
    if {f["name"] for f in functions} != {"ResolveResiduals"}:
        return None
    return {
        "name": "ResolveResiduals",
        "args": {"decisions": [{"index": index, "disposition": "KEEP"} for index in indices]},
    }


@pytest.mark.parametrize("strength", ["HARD", "SOFT"])
async def test_catalog_and_residual_reach_research_reader_after_handoff(runtime, strength):
    from test_mixed_holdout import exercise

    current = "Đợt này bắt buộc có Internet."
    condition = "Chỉ ở cạnh thang bộ nếu cửa phòng có hai lớp."
    consent = "Lưu điều kiện sau cho mọi đợt thuê."
    search = "Tìm tin ngay giúp mình."
    case = {
        "id": "representation-dev",
        "text": f"{current} {consent} {condition} {search}",
        "expected": {
            "CURRENT_SEARCH": {
                "amenities.internet": {"state": "KNOWN", "value": True, "strength": "HARD"}
            },
            "PERSISTENT": {},
        },
        "expected_notes": {"CURRENT_SEARCH": [], "PERSISTENT": [condition]},
        "handoff": True,
        "hypothetical_fields": [],
    }
    args = {
        "search_decision": "REQUEST_LISTINGS",
        "listing_request_quote": search,
        "search_timing": "USE_AVAILABLE_CRITERIA",
        "reply_text": "",
        "information_answer": None,
        "preference_patch": {
            "criteria": [
                {
                    "field": "amenities.internet",
                    "op": "SET",
                    "basis": "STATED",
                    "evidence_text": current,
                    "value": True,
                    "strength": "HARD",
                },
                {
                    "field": "CONDITIONAL_RELATION",
                    "basis": "STATED",
                    "evidence_text": condition,
                    "strength": strength,
                    "scope": "PERSISTENT",
                    "scope_evidence": consent,
                },
            ]
        },
    }

    def respond(request):
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [
                                {
                                    "functionCall": residual_keep_reply(request, 1)
                                    or {"name": "GeminiReply", "args": args}
                                }
                            ],
                        },
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        outcome = await exercise(case, runtime)
    finally:
        await agent.model.aclose()
    assert not outcome["issues"], outcome["issues"]
    assert outcome["p02"]["versions"] == {"persistent": 1, "current_search": 1}
    document = outcome["p02"]["document"]
    (committed,) = outcome["receipts"]["PERSISTENT"]["unresolved_notes"]
    assert committed == document["unresolved_notes"][0] == outcome["profile_notes"]["PERSISTENT"][0]
    assert committed["strength"] == strength and committed["scope"] == "PERSISTENT"

    from app.listing_evidence import Lead, PublishedAmenity
    from app.research_scheduler import Search

    planner = Search(None, "", document, "adaptive", None, None)
    for i in range(6):
        lead = Lead(
            title="Room",
            url=f"https://example.org/{i}",
            source="source",
            rent_vnd=3000000,
            price_quote="3m",
            evidence="MONTHLY_MENTION",
            physical_unit={"provider": "source", "workspace": "w", "unit_id": str(i)},
            amenity_facts={
                "amenities.internet": PublishedAmenity(
                    name="Wi-Fi", value=True, matches_positive_preference=True
                )
            },
        )
        planner.rows[lead.url] = lead
    report, qualified, _ = planner.snapshot()
    assert len(report["leads"]) == 5
    assert report["condition_details"] == [
        {"text": condition, "strength": strength, "scope": "PERSISTENT"}
    ]
    assert len(qualified) == (6 if strength == "SOFT" else 0)


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("early_worker", [True, False])
async def test_recorded_representation_decision_reaches_worker_offline(
    runtime, index, early_worker, monkeypatch
):
    """Replay observed arguments, grading against the pre-existing independent gold."""
    from pathlib import Path

    from test_mixed_holdout import exercise

    root = Path(__file__).resolve().parents[2]
    cases = json.loads(
        (root / "tests/agent_evals/f01_representation_reserve.json").read_text(encoding="utf-8")
    )
    report = json.loads(
        (root / "reports/f01-representation-holdout.json").read_text(encoding="utf-8-sig")
    )
    # Control the order without racing the periodic poller.
    claim = runtime.research.claim
    monkeypatch.setattr(runtime.research, "claim", lambda key: claim(key) if key else None)
    if early_worker:
        status = runtime.status

        async def after_dispatch(*args, **kwargs):
            run = await status(*args, **kwargs)
            assert await runtime.research.process_one(run["result"]["research_job_id"])
            return run

        monkeypatch.setattr(runtime, "status", after_dispatch)
    case = cases[index]
    trace = next(req for req in report["requests"] if req["case"] == case["id"])

    def replay(request):
        calls = trace["calls"]
        decision = residual_keep_reply(request, 1)
        parts = [{"functionCall": call} for call in ([decision] if decision else calls)]
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": parts}, "finishReason": "STOP"}
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(replay),
    )
    runtime.model = agent
    try:
        result = await exercise(case, runtime)
    finally:
        await agent.model.aclose()
    assert not result["issues"], result["issues"]


@pytest.mark.parametrize("disposition", ["MAP", "UNCERTAIN"])
async def test_gemini_corrects_a_misrouted_note_before_committing(runtime, disposition):
    evidence = "Lưu mặc định cho các lần sau: mình loại mọi tòa không có thang máy."
    search = "Tìm tin ngay giúp mình."
    pending = {
        "field": "OUTSIDE_CATALOG",
        "basis": "STATED",
        "scope": "PERSISTENT",
        "evidence_text": evidence,
        "scope_evidence": evidence,
    }
    calls = []

    async def respond(request):
        declarations = json.loads(request.content)["tools"][0]["functionDeclarations"]
        names = {tool["name"] for tool in declarations}
        calls.append(names)
        if "GeminiReply" in names:
            name = "GeminiReply"
            args = {
                "search_decision": "REQUEST_LISTINGS",
                "listing_request_quote": search,
                "search_timing": "USE_AVAILABLE_CRITERIA",
                "reply_text": "Mình hiểu.",
                "preference_patch": {"criteria": [pending]},
            }
        else:
            name = "ResolveResiduals"
            args = {
                "decisions": [
                    {
                        "index": 0,
                        "disposition": disposition,
                        "operation": {
                            "op": "SET",
                            "field": "amenities.elevator",
                            "value": True,
                            "strength": "HARD",
                        }
                        if disposition == "MAP"
                        else None,
                    }
                ]
            }
        parts = [{"functionCall": {"name": name, "args": args}}]
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": parts}, "finishReason": "STOP"}
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        run, _ = await turn(runtime, f"{evidence} {search}")
    finally:
        await agent.model.aclose()
    assert len(calls) == 2
    if disposition == "UNCERTAIN":
        assert not run["result"]["receipts"]
        assert run["result"]["versions"] == {"persistent": 0, "current_search": 0}
        assert run["counters"]["residual_review_failed"]
        assert run["result"]["handoff_blocked_reason"] == "UNCONFIRMED_PROFILE_WRITE"
        assert "research_job_id" not in run["result"]
        return
    assert run["result"]["research_job_id"] == run["run_id"]
    (receipt,) = run["result"]["receipts"]
    assert [c["field"] for c in receipt["committed_changes"]] == ["amenities.elevator"]
    saved = runtime.preferences.read("alice", "search", "PERSISTENT")["profile"]
    assert not saved["unresolved_notes"] and saved["items"]["amenities.elevator"]["value"] is True


@pytest.mark.parametrize(
    ("inherited_limit", "writes"), [(False, True), (True, True), (True, False)]
)
async def test_gemini_receives_the_pending_request_and_actual_question_as_context(
    runtime, inherited_limit, writes
):
    request = "Tìm cho tôi quanh Tây Hồ. Kiểm tra xem tôi đi bộ được tối đa mấy phút trước khi tìm."
    question = "Bạn đi bộ tối đa bao nhiêu phút?"
    answer = "Mười hai phút."
    if inherited_limit:
        result = runtime.preferences.update(
            "alice",
            "search",
            Mutation.model_validate(
                {
                    "scope": "PERSISTENT",
                    "expected_versions": {"persistent": 0, "current_search": 0},
                    "operation_id": str(uuid4()),
                    "operations": [{"op": "SET", "field": "commute.max", "value": 20}],
                }
            ),
        )
        assert result.status == "SUCCESS"
    decisions = iter(
        [
            {
                "search_decision": "REQUEST_LISTINGS",
                "listing_request_quote": request,
                "preference_patch": None,
                "reply_text": "Mình sẽ đợi bạn trả lời.",
                "questions": [{"text": question, "kind": "CLARIFY", "field": "commute.max"}],
            },
            {
                "search_decision": "CONTINUE",
                "reply_text": "Mình hiểu.",
                "claims_profile_write": not writes,
                "preference_patch": {
                    "criteria": [
                        {
                            "op": "SET",
                            "field": "commute.max",
                            "value": 12,
                            "basis": "STATED",
                            "evidence_text": answer,
                        }
                    ]
                }
                if writes
                else None,
            },
        ]
    )
    requests = []

    async def respond(wire_request):
        wire = json.loads(wire_request.content)
        if wire["tools"][0]["functionDeclarations"][0]["name"] == "GeminiTurnPatch":
            reply = {
                "name": "GeminiTurnPatch",
                "args": {
                    "criteria": [
                        {
                            "field": "location.area",
                            "op": "SET",
                            "basis": "STATED",
                            "value": "Tây Hồ",
                            "evidence_text": request,
                        }
                    ]
                },
            }
        else:
            requests.append(wire)
            reply = {"name": "GeminiReply", "args": next(decisions)}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {"role": "model", "parts": [{"functionCall": reply}]},
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        first, _ = await turn(runtime, request)
        second, _ = await turn(runtime, answer)
    finally:
        await agent.model.aclose()
    context = next(
        json.loads(part["text"].split(": ", 1)[1])
        for message in requests[1]["contents"]
        for part in message["parts"]
        if part.get("text", "").startswith("Dữ liệu tham khảo của hệ thống: ")
    )
    pending = context["state"]["pending_search"]
    assert pending["request_text"] == request
    assert question in pending["question_text"]
    assert pending["waiting_for"] == "commute.max"
    if not writes:
        assert second["result"]["handoff_blocked_reason"] == "UNCONFIRMED_PROFILE_WRITE"
        assert not second["result"]["receipts"]
        assert "research_job_id" not in second["result"]
        return
    assert second["result"]["search_request_run_id"] == first["id"]
    assert second["result"]["research_job_id"] == second["id"]
    (receipt,) = second["result"]["receipts"]
    assert receipt["status"] == "SUCCESS"
    with runtime.sessions() as db:
        snapshot = db.get(Snapshot, second["result"]["profile_snapshot_ref"])
        saved = snapshot.document["profile"]["items"]["commute.max"]
        assert saved["value"] == 12 and saved["scope"] == "CURRENT_SEARCH"
    if inherited_limit:
        saved = runtime.preferences.read("alice", "search", "PERSISTENT")["profile"]["items"]
        assert saved["commute.max"]["value"] == 20


async def test_gemini_transmits_the_entire_current_conversation_without_clipping(runtime):
    first = "Chi tiết từ đầu hội thoại. " + "Mình kể thêm một chút. " * 34 + "Mốc cuối ở Ngọc Hà."
    other_chat = "Một chi tiết riêng của cuộc trò chuyện khác."
    before = [first, "Lượt thứ hai.", "Lượt thứ ba.", "Lượt thứ tư."]
    current = "Nhắc lại địa danh mình kể ở đầu chat."
    reply_text = "Mình đã đọc lượt này."
    outbound = []

    async def respond(wire_request):
        payload = json.loads(wire_request.content)
        outbound.append(payload["contents"])
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [
                                {
                                    "functionCall": {
                                        "name": "GeminiReply",
                                        "args": {
                                            "search_decision": "KEEP_SEARCH_STATE",
                                            "reply_text": reply_text,
                                        },
                                    }
                                }
                            ],
                        },
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        for text in before:
            run, _ = await turn(runtime, text)
            assert run["status"] == "COMPLETED"
        with runtime.sessions.begin() as db:
            db.add(Search(id="other-search", owner_id="alice"))
            db.flush()
            db.add(Thread(id="other-thread", search_id="other-search", owner_id="alice"))
        other_run = await runtime.start("alice", "other-thread", str(uuid4()), other_chat)
        async for _ in runtime.stream(other_run):
            pass
        run, _ = await turn(runtime, current)
        assert run["status"] == "COMPLETED"
    finally:
        await agent.model.aclose()

    transcript = [
        (message["role"], part["text"])
        for message in outbound[-1]
        for part in message["parts"]
        if "text" in part and not part["text"].startswith("Dữ liệu tham khảo của hệ thống: ")
    ]
    expected = [item for user in before for item in [("user", user), ("model", reply_text)]]
    assert transcript == [*expected, ("user", current)]


@pytest.mark.parametrize("resolution", ["changes", "reuse", "invalid"])
async def test_search_without_edits_must_resolve_profile_before_dispatch(runtime, resolution):
    text = (
        "Tìm theo hồ sơ cũ."
        if resolution == "reuse"
        else "Tìm ngay, lần này tối đa 6 triệu, thích nhà nguyên căn hơn căn hộ."
    )
    calls = []

    async def respond(request):
        payload = json.loads(request.content)
        name = "GeminiReply" if not calls else "GeminiTurnPatch"
        calls.append(name)
        if name == "GeminiReply":
            args = {
                "search_decision": "REQUEST_LISTINGS_NOW",
                "listing_request_quote": text,
                "preference_patch": None,
                "reply_text": "Mình hiểu.",
            }
        else:
            assert text in json.dumps(payload["contents"], ensure_ascii=False)
            args = {"criteria": []}
            if resolution == "changes":
                args["criteria"] = [
                    {
                        "op": "SET",
                        "field": "budget.max",
                        "value": 6000000,
                        "basis": "STATED",
                        "evidence_text": text,
                    },
                    {
                        "op": "SET",
                        "field": "property_type",
                        "value": ["APARTMENT", "HOUSE"],
                        "option_order": ["HOUSE", "APARTMENT"],
                        "basis": "STATED",
                        "evidence_text": text,
                    },
                ]
            elif resolution == "invalid":
                args = {}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [{"functionCall": {"name": name, "args": args}}],
                        },
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        run, _ = await turn(runtime, text)
    finally:
        await agent.model.aclose()
    assert calls == ["GeminiReply", "GeminiTurnPatch"]
    assert run["counters"]["model_decisions"] == run["counters"]["model_http_attempts"] == 2
    result = run["result"]
    if resolution == "invalid":
        assert "research_job_id" not in result and not result["receipts"]
        return
    assert result["research_job_id"] == run["id"]
    if resolution == "reuse":
        assert not result["receipts"]
        return
    (receipt,) = result["receipts"]
    with runtime.sessions() as db:
        snapshot = db.get(Snapshot, result["profile_snapshot_ref"]).document
        assert receipt["versions"] == snapshot["versions"]
        assert snapshot["profile"]["items"]["budget.max"]["value"] == 6000000
        assert snapshot["profile"]["items"]["property_type"]["option_order"] == [
            "HOUSE",
            "APARTMENT",
        ]


@pytest.mark.parametrize("future", [False, True])
async def test_recovery_cannot_copy_inherited_scope_from_the_profile(runtime, future):
    text = "Show listings. My limit is 3750000." + (
        " Keep this limit for future moves." if future else ""
    )
    calls = []

    async def respond(request):
        payload = json.loads(request.content)
        name = payload["tools"][0]["functionDeclarations"][0]["name"]
        if not calls:
            name = "GeminiReply"
            args = {
                "reply_text": "OK",
                "search_decision": "REQUEST_LISTINGS_NOW",
                "listing_request_quote": "Show listings.",
                "preference_patch": None,
            }
        elif name == "GeminiTurnPatch":
            args = {
                "criteria": [
                    {
                        "field": "budget.max",
                        "op": "SET",
                        "value": 3750000,
                        "basis": "STATED",
                        "evidence_text": "My limit is 3750000.",
                        "scope": "PERSISTENT",
                        "scope_evidence": text,
                    }
                ]
            }
        else:
            assert name == "SearchScopeReview"
            args = {
                "decisions": [
                    {
                        "index": 0,
                        "scope": "PERSISTENT" if future else "CURRENT_SEARCH",
                        "consent": "Keep this limit for future moves." if future else None,
                    }
                ]
            }
        calls.append(name)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [{"functionCall": {"name": name, "args": args}}],
                        },
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        run, _ = await turn(runtime, text)
    finally:
        await agent.model.aclose()
    result = run["result"]
    (receipt,) = result["receipts"]
    assert receipt["committed_changes"][0]["scope"] == (
        "PERSISTENT" if future else "CURRENT_SEARCH"
    )
    assert result["research_job_id"] == run["id"]
    assert run["counters"]["model_decisions"] == len(calls) == 3
    with runtime.sessions() as db:
        snapshot = db.get(Snapshot, result["profile_snapshot_ref"]).document
        assert snapshot["versions"] == receipt["versions"]
        assert snapshot["profile"]["items"]["budget.max"]["value"] == 3750000
    saved = runtime.preferences.read("alice", "search", "PERSISTENT")["profile"]["items"]
    assert ("budget.max" in saved) == future


@pytest.mark.parametrize(
    "decisions",
    [
        [],
        [{"index": 0, "scope": "PERSISTENT", "consent": "from now on"}],
        [{"index": 0, "scope": "CURRENT_SEARCH"}] * 2,
        [{"index": 1, "scope": "CURRENT_SEARCH"}],
    ],
)
def test_scope_review_fails_closed_on_missing_or_ungrounded_decisions(decisions):
    from app.gemini_wire import GeminiTurnPatch, SearchScopeReview

    message = "My cap is 3700000."
    patch = GeminiTurnPatch.model_validate(
        {
            "criteria": [
                {
                    "basis": "STATED",
                    "op": "SET",
                    "field": "budget.max",
                    "value": 3700000,
                    "scope": "PERSISTENT",
                    "evidence_text": message,
                    "scope_evidence": message,
                }
            ]
        }
    )
    with pytest.raises(ValueError):
        SearchScopeReview.model_validate({"decisions": decisions}).apply(patch, message, {0})


@pytest.mark.parametrize("basis", ["RENT_ONLY", "TOTAL_COST", None, "unrelated", "bad_quote"])
async def test_handoff_can_resolve_missing_budget_basis_without_expanding_authority(runtime, basis):
    clause = {
        "RENT_ONLY": "My base rent ceiling is 3600000",
        "TOTAL_COST": "I can pay 3600000 including utilities",
    }.get(basis, "My limit is 3600000")
    text = clause + ". Show options."
    amount = {
        "op": "SET",
        "field": "budget.max",
        "value": 3600000,
        "basis": "STATED",
        "evidence_text": clause,
    }
    calls = []

    async def respond(request):
        payload = json.loads(request.content)
        if not calls:
            name = "GeminiReply"
            args = {
                "reply_text": "OK",
                "search_decision": "REQUEST_LISTINGS_NOW",
                "listing_request_quote": "Show options.",
                "preference_patch": {"criteria": [amount]},
            }
        else:
            name = payload["tools"][0]["functionDeclarations"][0]["name"]
            assert name == "BudgetEvidence"
            if basis == "unrelated":
                args = {"criteria": [dict(amount, value=9000000)]}
            else:
                args = {
                    "component": {
                        "RENT_ONLY": "base rent",
                        "TOTAL_COST": "including utilities",
                        "bad_quote": "other message",
                    }.get(basis),
                    "basis": "TOTAL_COST" if basis == "bad_quote" else basis or "UNSPECIFIED",
                }
        calls.append(name)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [{"functionCall": {"name": name, "args": args}}],
                        },
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        run, _ = await turn(runtime, text)
    finally:
        await agent.model.aclose()
    result = run["result"]
    assert run["counters"]["model_http_attempts"] == len(calls) == 2
    assert result["research_job_id"] == run["id"]
    (receipt,) = result["receipts"]
    with runtime.sessions() as db:
        doc = db.get(Snapshot, result["profile_snapshot_ref"]).document
    assert doc["versions"] == receipt["versions"]
    items = doc["profile"]["items"]
    assert items["budget.max"]["value"] == 3600000
    assert items.get("budget.cost_scope", {}).get("value") == (
        basis if basis in ("TOTAL_COST", "RENT_ONLY") else None
    )
    assert doc["versions"]["persistent"] == 0


@pytest.mark.parametrize("claim", [True, False])
async def test_mixed_question_cannot_replace_receipts_with_an_unstaged_claim(runtime, claim):
    edit = "This trip the rent limit is 3500000."
    question = "What changes if I spend 7000000?"
    answer = "A larger budget can increase options."
    calls = []

    async def respond(request):
        names = {t["name"] for t in json.loads(request.content)["tools"][0]["functionDeclarations"]}
        (name,) = names - {"get_preferences"}
        calls.append(name)
        if name == "GeminiReply":
            args = {
                "search_decision": "KEEP_SEARCH_STATE",
                "reply_text": "I saved that permanently.",
                "claims_profile_write": claim,
                "preference_patch": None,
                "information_answer": {"question_quote": question, "explanation": answer},
            }
        else:
            assert name == "GeminiTurnPatch"
            args = {
                "criteria": [
                    {
                        "field": "budget.max",
                        "value": 3500000,
                        "op": "SET",
                        "basis": "STATED",
                        "evidence_text": edit,
                    },
                    {
                        "field": "budget.max",
                        "value": 7000000,
                        "op": "SET",
                        "basis": "EXPLORATORY",
                        "evidence_text": question,
                    },
                ]
            }
        call = {"functionCall": {"name": name, "args": args}}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": [call]}, "finishReason": "STOP"}
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        run, _ = await turn(runtime, edit + " " + question)
    finally:
        await agent.model.aclose()
    assert calls == ["GeminiReply", "GeminiTurnPatch"]
    result = run["result"]
    assert answer in result["text"] and "permanently" not in result["text"]
    assert len(result["receipts"]) == 1 and not result["handoff_requested"]
    with runtime.sessions() as db:
        snapshot = db.get(Snapshot, result["profile_snapshot_ref"]).document
        assert snapshot["profile"]["items"]["budget.max"]["value"] == 3500000
        assert snapshot["versions"]["persistent"] == 0


@pytest.mark.parametrize("repeat", [False, True])
async def test_gemini_multiple_envelopes_get_one_correction_and_no_early_write(runtime, repeat):
    text = "My rent target is 2150000."
    attempts = 0

    async def respond(request):
        nonlocal attempts
        attempts += 1
        assert not runtime.preferences.history("alice", "search")
        args = {
            "search_decision": "KEEP_SEARCH_STATE",
            "reply_text": "",
            "preference_patch": {
                "criteria": [
                    {
                        "field": "budget.target",
                        "value": 2150000,
                        "op": "SET",
                        "basis": "STATED",
                        "evidence_text": text,
                    }
                ]
            },
        }
        call = {"functionCall": {"name": "GeminiReply", "args": args}}
        parts = [call, call] if attempts == 1 or repeat else [call]
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": parts}, "finishReason": "STOP"}
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        run, _ = await turn(runtime, text)
    finally:
        await agent.model.aclose()
    assert run["counters"]["model_http_attempts"] == attempts == 2
    assert run["counters"]["model_decisions"] == 2
    assert run["counters"]["fallback"] is repeat
    assert (
        len(run["result"]["receipts"])
        == len(runtime.preferences.history("alice", "search"))
        == int(not repeat)
    )
    assert "research_job_id" not in run["result"]


async def test_reject_spurious_launch_without_dropping_two_approved_updates(runtime, monkeypatch):
    from app.db import ResearchJob

    monkeypatch.setenv("F02_DECISION_SUPPORT", "1")
    visit = "My rent must stay under 2750000."
    future = "For future moves I need my own bathroom."
    question = "What would a bigger budget change?"
    text = f"{visit} {future} {question}"
    calls = []

    async def respond(request):
        tools = json.loads(request.content)["tools"][0]["functionDeclarations"]
        (tool,) = [item for item in tools if item["name"] != "get_preferences"]
        calls.append(tool["name"])
        if tool["name"] == "GeminiReply":
            assert "try_alternative" not in tool["parameters_json_schema"]["properties"]
            args = {
                "search_decision": "REQUEST_LISTINGS_NOW",
                "listing_request_quote": {"turn": "CURRENT"},
                "reply_text": "",
                "information_answer": {"question_quote": question, "explanation": "More options."},
                "preference_patch": {
                    "criteria": [
                        {
                            "op": "SET",
                            "field": "budget.max",
                            "value": 2750000,
                            "strength": "HARD",
                            "basis": "STATED",
                            "evidence_text": visit,
                        },
                        {
                            "op": "SET",
                            "field": "amenities.private_bathroom",
                            "value": True,
                            "scope": "PERSISTENT",
                            "scope_evidence": future,
                            "evidence_text": future,
                            "basis": "STATED",
                        },
                    ]
                },
            }
        else:
            assert tool["name"] == "SearchReview"
            args = {"decision": "KEEP_SEARCH_STATE", "evidence": question}
        call = {"functionCall": {"name": tool["name"], "args": args}}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": [call]}, "finishReason": "STOP"}
                ]
            },
        )

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        run, _ = await turn(runtime, text)
    finally:
        await agent.model.aclose()
    assert calls == ["GeminiReply", "SearchReview"]
    result = run["result"]
    assert not run["counters"]["fallback"] and not result["handoff_requested"]
    assert "More options." in result["text"] and len(result["receipts"]) == 2
    assert "pending_search" not in (await runtime.conversation("alice", "thread"))["state"]
    with runtime.sessions() as db:
        assert db.query(ResearchJob).count() == 0
        items = db.get(Snapshot, result["profile_snapshot_ref"]).document["profile"]["items"]
        assert items["budget.max"]["value"] == 2750000 and items["budget.max"]["strength"] == "HARD"
        assert items["amenities.private_bathroom"]["scope"] == "PERSISTENT"
