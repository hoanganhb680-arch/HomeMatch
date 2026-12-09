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
from app.domain import Mutation
from app.gemini_wire import GeminiReply, message_segments
from app.settings import Settings

pytest_plugins = ["test_chat"]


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


def test_unfounded_search_goal_is_rejected():
    with pytest.raises(ValueError, match="evidence"):
        GeminiReply.model_validate(
            {"search_decision": "START", "search_evidence_segment": 2, "reply_text": "Đã rõ."}
        ).envelope(["Tôi từng sống ở Hoàng Mai."])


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
        with pytest.raises(ValueError, match="evidence"):
            reply.envelope(ambiguous)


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
    assert run["counters"]["model_http_trace"] == [{"status": None, "duration_ms": None}]
    assert run["counters"]["model_http_attempts"] == 1
    assert "research" not in run["result"]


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
            "preference_patch": {
                "operations": [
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
    assert schema["propertyOrdering"][:5] == [
        "listing_request_quote",
        "search_decision",
        "search_timing",
        "search_evidence_segment",
        "preference_patch",
    ]
    validator = Draft202012Validator(schema)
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
                "reply_text": "Mình hiểu.",
                "search_decision": "KEEP_SEARCH_STATE",
                "listing_request_quote": None,
                "preference_patch": {
                    "operations": [{"op": "SET", "field": field, "value": value, "basis": "STATED"}]
                },
            }
        )
    assert not run["counters"]["fallback"]
    assert run["counters"]["model_http_attempts"] == run["counters"]["update_preferences"] == 1
    assert run["result"]["receipts"][0]["status"] == "SUCCESS"
    thread = await runtime.conversation("alice", "thread")
    assert thread["state"]["pending_search"]["waiting_for"] == "budget.max"


@pytest.mark.parametrize("basis", [None, "EXPLORATORY"])
@pytest.mark.parametrize("direct_tool", [False, True])
async def test_gemini_needs_profile_intent_before_either_write_path(runtime, basis, direct_tool):
    source = "Thêm hai triệu thì thường xem được những lựa chọn gì?"
    operation = {"op": "SET", "field": "budget.max", "value": 2_000_000, "evidence_text": source}
    if basis is not None:
        operation["basis"] = basis
    patch = {"operations": [operation]}
    reply = {"reply_text": "Mình có thể giải thích.", "search_decision": "KEEP_SEARCH_STATE"}
    if not direct_tool:
        reply["preference_patch"] = patch
    responses = [{"name": "GeminiReply", "args": reply}]
    if direct_tool:
        responses.insert(
            0, {"name": "update_preferences", "args": {"payload_json": json.dumps(patch)}}
        )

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


def test_gemini_patch_keeps_only_adopted_criteria_in_a_mixed_turn():
    from app.gemini_wire import GeminiTurnPatch

    patch = GeminiTurnPatch.model_validate(
        {
            "operations": [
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
    assert [op["field"] for op in patch.stated_changes()["operations"]] == ["amenities.parking"]


@pytest.mark.live
@pytest.mark.skipif(
    os.getenv("LIVE_PENDING_ANSWER") != "1", reason="Calls Gemini and public rental sources"
)
@pytest.mark.parametrize("answer,search", [("4 triệu nhé", True), ("để mai tìm", False)])
async def test_live_short_answer_from_seeded_pending_turn(runtime, monkeypatch, answer, search):
    from app.elicitation import Envelope, UserDirective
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
                reply_text="Đã hiểu.",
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


@pytest.mark.parametrize("combined", [False, True])
async def test_native_gemini_round_trip_preserves_signature_and_grounds_stop(runtime, combined):
    requests = []
    source = (
        "Cho tất cả đợt thuê về sau, chỗ ở phải có nhà vệ sinh dùng riêng. "
        "Mình muốn để cuộc trao đổi lại đây."
    )
    patch = {
        "scope": "PERSISTENT",
        "expected_versions": {"current_search": 0}
        if combined
        else {"current_search": 0, "persistent": 0},
        "operations": [
            {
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
        assert set(functions) == {"get_preferences", "update_preferences", "GeminiReply"}
        reply_schema = (
            functions["GeminiReply"].get("parameters_json_schema")
            or functions["GeminiReply"]["parameters"]
        )
        assert "search_decision" in reply_schema["required"]
        write_schema = (
            functions["update_preferences"].get("parameters_json_schema")
            or functions["update_preferences"]["parameters"]
        )
        assert write_schema["required"] == ["payload_json"]
        assert "amenities.private_bathroom" in json.dumps(payload["systemInstruction"])
        parts = []
        if len(requests) == 1:
            parts.append(
                {
                    "functionCall": {
                        "name": "update_preferences",
                        "args": {
                            "payload_json": json.dumps(patch),
                        },
                    },
                    "thoughtSignature": "c2ln",
                }
            )
        else:
            contents = [part for message in payload["contents"] for part in message["parts"]]
            assert any(part.get("thoughtSignature") == "c2ln" for part in contents)
            assert any("SUCCESS" in str(part.get("functionResponse")) for part in contents)
        if combined or len(requests) > 1:
            parts.append(
                {
                    "functionCall": {
                        "name": "GeminiReply",
                        "args": {
                            "reply_text": "Mình sẽ dừng ở đây.",
                            "search_decision": "NONE",
                            "directive": "STOP_QUESTIONS",
                            "evidence_segment": 2,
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
    assert run["counters"]["model_http_attempts"] == len(requests) == (1 if combined else 2)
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
    assert ("location.area" in context["eligible_fields"]) == during_call
    assert bool(context["state"]["pending_questions"]) == (during_call and previous_question)
    if not during_call:
        assert context["effective_profile"]["items"]["location.area"]["value"] == "Phường Hoa Giấy"
    state = (await runtime.conversation("alice", "thread"))["state"]
    assert state["pending_questions"] == [] and state["mode"] == "ACTIVE"


async def test_native_gemini_cannot_handoff_after_rejected_patch_payload(runtime):
    requests = 0

    async def respond(request):
        nonlocal requests
        requests += 1
        if requests == 1:
            calls = [
                {
                    "functionCall": {
                        "name": "update_preferences",
                        "args": {
                            "payload_json": json.dumps({"scope": "CURRENT_SEARCH"}),
                        },
                    }
                }
            ]
        else:
            calls = [
                {
                    "functionCall": {
                        "name": "GeminiReply",
                        "args": {
                            "reply_text": "Mình đã nhận yêu cầu.",
                            "search_decision": "SEARCH_NOW",
                            "listing_request_quote": "tìm giúp mình",
                            "search_evidence_segment": 1,
                        },
                    }
                }
            ]
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": calls}, "finishReason": "STOP"}
                ],
            },
        )

    settings = replace(Settings(), model_provider="gemini")
    async with httpx.MockTransport(respond) as transport:
        runtime.model = LiveAgent(
            settings, InMemorySaver(), api_key="test-only", gemini_transport=transport
        )
        run, _ = await turn(runtime, "Hạ ngân sách xuống còn 3,8 triệu rồi tìm giúp mình.")
    assert requests == 2
    assert run["status"] == "COMPLETED"
    assert not run["result"]["handoff_requested"]
    assert run["result"]["handoff_blocked_reason"] == "UNCONFIRMED_PROFILE_WRITE"
    assert run["result"]["receipts"] == []
    assert (await runtime.conversation("alice", "thread"))["state"]["mode"] == "ACTIVE"
