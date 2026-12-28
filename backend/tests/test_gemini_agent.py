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


@pytest.mark.parametrize("quoted", [True, False])
@pytest.mark.parametrize("stated", [True, False])
@pytest.mark.parametrize(
    "scenario",
    ["en", "vi", "vi-pending", "vi-mixed", "vi-misclassified", "vi-retry", "vi-idle", "vi-busy"],
)
async def test_defer_and_profile_are_independent(runtime, quoted, stated, scenario):
    pause = "Hold off until later."
    clause = "This time I need 32 square meters." if stated else "What if it were 32 square meters?"
    if scenario.startswith("vi"):
        pause = "Khoan tìm phòng nhé."
        clause = "Lần này cần ít nhất 32 mét vuông." if stated else "Nếu lấy 32 mét vuông thì sao?"
    pending = scenario in {"vi-pending", "vi-busy"}
    if pending and quoted:
        clause = clause[:-1] + ","
    hypothetical = "Nếu nâng trần lên 6 triệu thì sao?"
    resumed = scenario in {"vi-retry", "vi-idle", "vi-busy"}
    mixed = scenario in {"vi-mixed", "vi-misclassified"} or resumed
    message = " ".join([clause, hypothetical, pause] if mixed else [clause, pause])
    initial = "Tìm sau khi hỏi mình diện tích nhé."
    calls = []
    starting = pending

    async def respond(request):
        names = [
            d["name"]
            for t in json.loads(request.content)["tools"]
            for d in t["functionDeclarations"]
        ]
        name = next(n for n in names if n in {"GeminiReply", "GeminiTurnPatch", "SearchReview"})
        calls.append(name)
        if starting and name == "GeminiReply":
            args = {
                "search_decision": "WAIT_FOR_CLARIFICATION",
                "listing_request_quote": initial,
                "preference_patch": None,
                "questions": [
                    {
                        "kind": "CLARIFY",
                        "field": "floor_area.min",
                        "text": "Bạn muốn diện tích tối thiểu bao nhiêu?",
                    }
                ],
                "reply_text": "Mình sẽ chờ.",
            }
        elif name == "SearchReview":
            args = {"decision": "POSTPONE", "evidence": pause}
        elif name == "GeminiReply":
            args = {"search_decision": "POSTPONE", "preference_patch": None, "reply_text": "OK"}
            if scenario == "vi-misclassified" or resumed:
                args["preference_patch"] = [
                    {
                        "op": "SET",
                        "field": "budget.max",
                        "value": 6_000_000,
                        "basis": "STATED",
                        "strength": "HARD",
                        "evidence_text": hypothetical,
                    }
                ]
            if quoted:
                args["listing_request_quote"] = pause
            if scenario in {"vi-idle", "vi-busy"}:
                args["search_decision"] = "DEFER_UNTIL_NEW_REQUEST"
                args["listing_request_quote"] = {
                    "turn": "NONE",
                    "instruction": pause if quoted else "Hoãn việc khác.",
                    "adopted_edit": "",
                }
        else:
            args = {
                "criteria": [
                    {
                        "op": "SET",
                        "field": "floor_area.min",
                        "value": 32,
                        "basis": "STATED",
                        "evidence_text": clause,
                    }
                ]
                if stated and not starting
                else []
            }
            if not starting and mixed and (stated or scenario != "vi-misclassified"):
                args["criteria"].append(
                    {
                        "op": "SET",
                        "field": "budget.max",
                        "value": 6_000_000,
                        "basis": "EXPLORATORY",
                        "evidence_text": hypothetical,
                    }
                )
        part = {"functionCall": {"name": name, "args": args}}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}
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
        if pending:
            await turn(runtime, initial)
            assert (await runtime.conversation("alice", "thread"))["state"]["pending_search"]
            calls.clear()
            starting = False
        if resumed:
            run_id = await runtime.start(
                "alice",
                "thread",
                str(uuid4()),
                message,
                parent_usage={"model_decisions": 1, "model_http_attempts": 1},
            )
            async for _ in runtime.stream(run_id):
                pass
            run = await runtime.status("alice", run_id)
        else:
            run, _ = await turn(runtime, message)
    finally:
        await agent.model.aclose()
    if scenario == "vi-busy":
        assert calls == ["GeminiReply"]
        assert run["counters"]["fallback"]
        assert not run["counters"].get("idle_reference_discarded")
        assert not run["result"]["receipts"] and not run["result"]["handoff_requested"]
        state = (await runtime.conversation("alice", "thread"))["state"]
        assert state["pending_search"]["interrupted"]
        return
    expected = ["GeminiReply", "GeminiTurnPatch"]
    if pending and not quoted:
        expected.append("SearchReview")
    assert calls == expected
    assert (
        run["counters"]["model_decisions"]
        == run["counters"]["model_http_attempts"]
        == len(expected) + int(resumed)
    )
    if scenario == "vi-idle":
        assert run["counters"]["idle_reference_discarded"]
        assert run["counters"]["search_trace"]["decision"] == "POSTPONE"
        assert run["counters"]["search_trace"]["evidence"] == "MISSING"
        assert not run["counters"]["search_trace"]["directive"]
    assert not run["counters"]["fallback"]
    result = run["result"]
    assert not result.get("research_job_id")
    assert "pending_search" not in (await runtime.conversation("alice", "thread"))["state"]
    assert len(result["receipts"]) == int(stated)
    with runtime.sessions() as db:
        snapshot = db.get(Snapshot, result["profile_snapshot_ref"]).document
        assert snapshot["versions"] == {"current_search": int(stated), "persistent": 0}
        assert "budget.max" not in snapshot["profile"]["items"]
        if stated:
            assert snapshot["profile"]["items"]["floor_area.min"]["value"] == 32


@pytest.mark.parametrize("scope", ["PERSISTENT", "CURRENT_SEARCH"])
@pytest.mark.parametrize("kind", ["CONDITIONAL_RELATION", "OUTSIDE_CATALOG"])
def test_retained_condition_is_not_also_an_unconditional_requirement(scope, kind):
    from app.gemini_wire import GeminiTurnPatch

    clause = "Chỉ nhận phòng có ban công nếu lắp được lưới chắn."
    condition = {
        "basis": "STATED",
        "scope": scope,
        "field": kind,
        "evidence_text": clause,
    }
    catalog = dict(condition, field="amenities.balcony", op="SET", value=True)
    independent = dict(catalog, field="amenities.internet", evidence_text="Cần mạng.")
    for entries in ([condition, catalog, independent], [independent, catalog, condition]):
        (batch,) = GeminiTurnPatch.model_validate({"criteria": entries}).stated_batches()
        assert [op["field"] for op in batch["operations"]] == ["amenities.internet"]
        assert [note["text"] for note in batch["unresolved_notes"]] == [clause]


def test_standalone_pause_does_not_trigger_profile_resolution():
    reply = GeminiReply(search_decision="POSTPONE", reply_text="OK")
    assert not reply.needs_edit_review("Để hôm khác tìm nhé.")


@pytest.mark.parametrize("proof", [None, "dừng hỏi từ hôm qua", "Thôi hỏi nhé."])
def test_defer_keeps_only_independently_grounded_question_control(proof):
    text = "Để hôm sau tìm phòng."
    if proof == "Thôi hỏi nhé.":
        text += " " + proof
    reply = GeminiReply(
        search_decision="POSTPONE",
        listing_request_quote={"turn": "CURRENT"},
        directive="STOP_QUESTIONS",
        directive_evidence_text=proof,
        reply_text="",
    )
    answer = reply.envelope(message_segments(text))
    assert answer.user_directive.kind == "DEFER_SEARCH"
    assert not answer.handoff_requested
    if proof and proof in text:
        assert answer.question_control.kind == "STOP_QUESTIONS"
    else:
        assert answer.question_control is None


@pytest.mark.parametrize("reference", [None, {"turn": "CURRENT"}])
def test_pause_with_clause_boundary_and_no_separate_quote(reference):
    reply = GeminiReply(
        search_decision="POSTPONE", listing_request_quote=reference, reply_text="OK"
    )
    assert reply.needs_edit_review("Khoan tìm, lần này mình cần phòng 32 m²")
    assert not reply.needs_edit_review("Đợi 1,5 tuần nữa nhé")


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


@pytest.mark.parametrize("separate", [False, True])
async def test_default_cannot_create_an_override_from_an_embedded_quote(separate):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent
    from app.gemini_wire import GeminiTurnPatch

    excerpt = "mình cần thang máy"
    consent = f"Mặc định các lần sau {excerpt}"
    text = f"{consent}. Lần này cần máy giặt."
    if separate:
        text += f" Lần này {excerpt}."
    lift = {"field": "amenities.elevator", "op": "SET", "value": True, "basis": "STATED"}
    patch = GeminiTurnPatch(
        criteria=[
            {**lift, "scope": "PERSISTENT", "evidence_text": consent, "scope_evidence": consent},
            {**lift, "scope": "CURRENT_SEARCH", "evidence_text": excerpt},
            {**lift, "field": "amenities.washing_machine", "evidence_text": "cần máy giặt"},
        ]
    )
    turn = SimpleNamespace(message=SimpleNamespace(text=text), state={}, counters={})
    batches = await LiveAgent.gemini_batches(None, turn, patch)
    fields = {batch["scope"]: {op["field"] for op in batch["operations"]} for batch in batches}
    assert fields["PERSISTENT"] == {lift["field"]}
    assert fields["CURRENT_SEARCH"] == {"amenities.washing_machine"} | (
        {lift["field"]} if separate else set()
    )


def test_gemini_distinguishes_waiting_for_an_answer_from_requiring_a_new_request():
    from app.gemini_wire import gemini_generation_schema

    schema = gemini_generation_schema(GeminiReply.model_json_schema())
    options = schema["properties"]["search_decision"]["enum"]
    assert "POSTPONE" not in options
    for choice, expected in [
        ("WAIT_FOR_CLARIFICATION", "REQUEST_SEARCH"),
        ("DEFER_UNTIL_NEW_REQUEST", "DEFER_SEARCH"),
        ("POSTPONE", "DEFER_SEARCH"),  # already stored decisions
    ]:
        if choice != "POSTPONE":
            assert choice in options
        reply = GeminiReply.model_validate(
            {
                "search_decision": choice,
                "listing_request_quote": {"turn": "CURRENT"},
                "reply_text": "",
            }
        )
        assert reply.envelope(["Đợi mình nhé."]).user_directive.kind == expected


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
    patch = schema["properties"]["preference_patch"]
    assert patch["type"] == "array"
    assert patch["items"] == schema["$defs"]["GeminiTurnPatch"]["properties"]["criteria"]["items"]
    evidence = schema["properties"]["listing_request_quote"]
    assert evidence["type"] == "object" and not evidence["additionalProperties"]
    assert evidence["required"] == ["turn", "adopted_edit"]
    assert evidence["properties"]["turn"]["enum"] == ["CURRENT", "NONE"]
    question = schema["$defs"]["GeminiFieldQuestion"]
    assert "expense" in question["required"]
    assert all(
        set(variant["required"]) == {"basis", "component"}
        for variant in question["properties"]["expense"]["anyOf"]
    )
    from jsonschema import Draft202012Validator

    expense = Draft202012Validator(question["properties"]["expense"])
    assert expense.is_valid({"basis": "UNSPECIFIED", "component": None})
    assert not expense.is_valid({"basis": "UNSPECIFIED", "component": "invented"})
    for basis in ("RENT_ONLY", "TOTAL_COST"):
        assert expense.is_valid({"basis": basis, "component": "quoted expense"})
        assert not expense.is_valid({"basis": basis, "component": None})
        assert not expense.is_valid({"basis": basis, "component": ""})
    operation = schema["$defs"]["GeminiCatalogCriterion"]
    assert "value" in operation["required"]
    assert "strength" in operation["required"]
    assert {"type": "null"} in operation["properties"]["value"]["anyOf"]
    assert run["counters"]["model_http_trace"][0]["request_bytes"] > len(instruction.encode())
    assert run["status"] == "COMPLETED"


@pytest.mark.parametrize("repair", ["grounded", "wrong_value", "missing", "other_scope", "invalid"])
async def test_search_does_not_drop_a_place_when_the_proposed_quote_drifted(runtime, repair):
    from sqlalchemy import select

    from app.db import ResearchJob

    text = "Tôi có 5 triệu. Tìm ngay một nơi ở Cầu Giấy."
    price = {
        "field": "budget.max",
        "op": "SET",
        "value": 5000000,
        "basis": "STATED",
        "evidence_text": "Tôi có 5 triệu.",
    }
    place = {
        "field": "location.area",
        "op": "SET",
        "value": "Cầu Giấy",
        "basis": "STATED",
        "evidence_text": "một nơi tại Cầu Giấy",
    }
    fixed = dict(place, evidence_text="một nơi ở Cầu Giấy")
    if repair == "wrong_value":
        fixed["value"] = "Ba Đình"
    if repair == "other_scope":
        fixed.update(scope="PERSISTENT", scope_evidence=text)
    calls = []

    def respond(request):
        payload = json.loads(request.content)
        tools = payload["tools"][0]["functionDeclarations"]
        name = next(t["name"] for t in tools if t["name"] != "get_preferences")
        calls.append(name)
        level = payload["generationConfig"]["thinkingConfig"]["thinking_level"]
        # The initial request combines two sentences. Both the proposal and
        # the independent evidence check reserve space for structured output.
        assert level == "MINIMAL"
        if name == "GeminiReply":
            args = {
                "search_decision": "REQUEST_LISTINGS_NOW",
                "listing_request_quote": {"turn": "CURRENT"},
                "reply_text": "",
                "preference_patch": [price, place],
            }
        else:
            assert name == "GeminiTurnPatch"
            args = {"criteria": [] if repair == "missing" else [fixed, dict(price, value=9000000)]}
            if repair == "invalid":
                args = {"criteria": [dict(fixed, field="unknown")]}
        part = {"functionCall": {"name": name, "args": args}}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}
                ]
            },
        )

    runtime.model = agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    try:
        run, _ = await turn(runtime, text)
    finally:
        await agent.model.aclose()
    assert calls == ["GeminiReply", "GeminiTurnPatch"]
    assert run["counters"]["model_http_attempts"] == 2
    result = run["result"]
    assert result["versions"] == {"persistent": 0, "current_search": 1}
    with runtime.sessions() as db:
        jobs = db.scalars(select(ResearchJob)).all()
        items = db.get(Snapshot, result["profile_snapshot_ref"]).document["profile"]["items"]
        assert items["budget.max"]["value"] == 5000000
        if repair == "grounded":
            assert items["location.area"]["value"] == "Cầu Giấy"
            assert len(jobs) == 1 and jobs[0].snapshot_id == result["profile_snapshot_ref"]
        else:
            assert "location.area" not in items and not jobs


@pytest.mark.parametrize("missing", ["condition", "consent"])
async def test_unverified_current_condition_cannot_launch_partial_search(runtime, missing):
    from sqlalchemy import select

    from app.db import ResearchJob

    grant = "For every future search"
    clause = "I need a quiet room if it faces the road"
    text = f"Stay in Bristol. {grant}: {clause}. Find listings now."
    reordered = f"{clause}. {grant}"
    args = {
        "reply_text": "",
        "search_decision": "REQUEST_LISTINGS_NOW",
        "listing_request_quote": {"turn": "CURRENT", "instruction": "Find listings now."},
        "preference_patch": [
            {
                "field": "location.area",
                "value": "Bristol",
                "op": "SET",
                "evidence_text": "Stay in Bristol.",
                "basis": "STATED",
            },
            {
                "field": "CONDITIONAL_RELATION",
                "basis": "STATED",
                "scope": "PERSISTENT",
                "evidence_text": reordered if missing == "condition" else clause,
                "scope_evidence": reordered if missing == "consent" else grant,
            },
        ],
    }

    def respond(request):
        part = {"functionCall": {"name": "GeminiReply", "args": args}}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}
                ]
            },
        )

    runtime.model = agent = LiveAgent(
        Settings(model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    try:
        run, _ = await turn(runtime, text)
    finally:
        await agent.model.aclose()
    assert not run["result"].get("research_job_id")
    with runtime.sessions() as db:
        assert not db.scalars(select(ResearchJob)).all()
    assert (
        runtime.preferences.read("alice", "search", "PERSISTENT")["profile"]["unresolved_notes"]
        == []
    )
    assert (
        runtime.preferences.read("alice", "search")["profile"]["items"]["location.area"]["value"]
        == "Bristol"
    )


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


async def test_optional_review_timeout_is_scoped_and_reserves_downstream_time():
    from types import SimpleNamespace

    from app.chat_middleware import optional_review, transport_remaining

    turn = SimpleNamespace(remaining=lambda: 0.4)
    with pytest.raises(TimeoutError):
        async with optional_review(turn):
            assert 0 < transport_remaining(turn) <= turn.remaining() / 2
            await asyncio.sleep(1)
    assert transport_remaining(turn) == turn.remaining()


@pytest.mark.parametrize("stall", [False, True])
async def test_gemini_primary_stall_leaves_time_for_same_work_on_retry(runtime, stall):
    payloads = []

    async def respond(request):
        payloads.append(json.loads(request.content))
        trace = request.extensions["trace"]
        await trace("http11.receive_response_headers.started", {})
        if len(payloads) == 1:
            # A healthy response can arrive just beyond half of the turn.
            await asyncio.sleep(12 if stall else 5)
            assert not stall, "first request was not cancelled"
        else:
            await asyncio.sleep(3)
        await trace("http11.receive_response_headers.complete", {})
        args = {"reply_text": "Mình hiểu rồi.", "search_decision": "NONE"}
        part = {"functionCall": {"name": "GeminiReply", "args": args}}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"finishReason": "STOP", "content": {"role": "model", "parts": [part]}}
                ]
            },
        )

    runtime.model = agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    try:
        run, _ = await turn(runtime, "Hôm nay mình chỉ ghé xem qua.")
    finally:
        await agent.model.aclose()
    assert run["status"] == "COMPLETED"
    assert run["counters"]["model_decisions"] == 1
    assert run["counters"]["model_http_attempts"] == len(payloads) == (2 if stall else 1)
    if stall:
        assert payloads[0] == payloads[1]
    assert not run["result"].get("receipts") and not run["result"].get("research")


@pytest.mark.parametrize("failure", ["headers", "body", "exhausted", "stall"])
async def test_gemini_review_shares_transport_allowance_and_preserves_decisions(runtime, failure):
    requests = []

    async def respond(request):
        payload = json.loads(request.content)
        first = not requests
        requests.append(payload)
        if first:
            name = "GeminiReply"
            args = {"reply_text": "", "search_decision": "POSTPONE", "preference_patch": None}
        elif len(requests) == 2:
            trace = request.extensions["trace"]
            await trace("http11.receive_response_headers.started", {})
            if failure == "stall":
                await asyncio.sleep(12)
                pytest.fail("stalled headers were not interrupted")
            if failure == "body":
                await LiveAgent.http_response(httpx.Response(200, request=request))
                await trace("http11.receive_response_body.started", {})
            raise httpx.ReadTimeout("stalled")
        else:
            name = "GeminiTurnPatch"
            if failure == "stall":
                # A review can take longer than the minimum useful retry.
                # The successful attempt must fit the same turn deadline.
                await asyncio.sleep(3)
            args = {
                "criteria": [
                    {
                        "field": "floor_area.min",
                        "basis": "STATED",
                        "op": "SET",
                        "value": 25,
                        "evidence_text": "Tối thiểu 25 m².",
                    }
                ]
            }
        part = {"functionCall": {"name": name, "args": args}}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"finishReason": "STOP", "content": {"role": "model", "parts": [part]}}
                ]
            },
        )

    runtime.model = agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    try:
        rid = await runtime.start(
            "alice",
            "thread",
            str(uuid4()),
            "Tối thiểu 25 m². Khoan tìm nhé.",
            parent_usage={"model_transport_retries": int(failure == "exhausted")},
        )
        async for _ in runtime.stream(rid):
            pass
        run = await runtime.status("alice", rid)
    finally:
        await agent.model.aclose()
    c = run["counters"]
    assert c["model_decisions"] == 2
    retry = failure in {"headers", "stall"}
    assert c["model_http_attempts"] == len(requests) == (3 if retry else 2)
    if retry:
        assert c["model_transport_retries"] == 1
        assert requests[1] == requests[2]
        trace = c["model_http_trace"][1]
        assert 0 < trace["header_window_ms"] < trace["remaining_ms"]
        assert len(run["result"]["receipts"]) == 1
        assert (
            runtime.preferences.read("alice", "search")["profile"]["items"]["floor_area.min"][
                "value"
            ]
            == 25
        )
    else:
        assert not run["result"]["receipts"]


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


@pytest.mark.parametrize("header,seconds", [("", 3600.5), ("120", 3600.5), ("7200", 7200)])
async def test_gemini_honors_structured_retry_delay_without_recording_error_body(
    runtime, header, seconds
):
    import time

    async def limited(request):
        return httpx.Response(
            429,
            headers={"retry-after": header},
            json={
                "error": {
                    "message": "never-persist-provider-data",
                    "details": [
                        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": []},
                        {
                            "@type": "type.googleapis.com/google.rpc.RetryInfo",
                            "retryDelay": "3600.500s",
                        },
                    ],
                }
            },
        )

    runtime.model = agent = LiveAgent(
        Settings(model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(limited),
    )
    try:
        start = time.monotonic()
        run, _ = await turn(runtime, "Xin chào.")
        assert agent.gemini_backoff_until >= start + seconds
        assert run["result"]["error"] == "MODEL_UNAVAILABLE"
        assert run["counters"]["model_http_trace"][0]["retry_delay_ms"] == seconds * 1000
        assert "never-persist-provider-data" not in str(run)
        assert run["counters"]["model_http_attempts"] == 1
    finally:
        await agent.model.aclose()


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


@pytest.mark.parametrize("field", ["budget.max", "property_type"])
def test_waiting_question_must_ask_only_its_declared_field(field):
    from app.domain import FIELD_POLICIES

    reply = GeminiReply(
        search_decision="WAIT_FOR_CLARIFICATION",
        listing_request_quote={"turn": "CURRENT"},
        questions=[{"field": field, "kind": "CORE", "text": "Bạn cần gì? Có tính cả phí chưa?"}],
        reply_text="",
    )
    text = ["Hỏi lại mình rồi mới tìm."]
    envelope = reply.envelope(text)
    assert envelope.question_fields == [field] and envelope.reply_text.count("?") == 1
    assert FIELD_POLICIES[field].label in envelope.reply_text
    assert "cả phí" not in envelope.reply_text
    assert not envelope.handoff_requested
    reply.questions[0].proposed_value = "ambiguous proposal"
    with pytest.raises(ValueError):
        reply.envelope(text)


@pytest.mark.parametrize("subject", [None, "tiền thuê", "cả phí", "không có trong lời người thuê"])
async def test_gemini_commits_typed_patch_and_stores_search_goal_in_one_decision(runtime, subject):
    source = "Cho mình xem vài chỗ ở Hoàng Mai nhé."
    expected = {"tiền thuê": "RENT_ONLY", "cả phí": "TOTAL_COST"}.get(subject)
    if expected:
        source += f" Hỏi mình mức {subject} tối đa rồi tìm."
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
        if subject:
            reply["questions"][0]["expense"] = {
                "basis": expected or "TOTAL_COST",
                "component": subject,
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
    assert "housing_choices" in schema["required"]
    assert "rental_context" in schema["required"]
    assert schema["propertyOrdering"][:5] == [
        "rental_context",
        "housing_choices",
        "preference_patch",
        "search_decision",
        "listing_request_quote",
    ]
    unchanged = {
        "rental_context": {"noun": "", "action": ""},
        "housing_choices": [],
        "search_decision": "REQUEST_LISTINGS_NOW",
        "listing_request_quote": {"turn": "CURRENT", "adopted_edit": ""},
        "reply_text": "Đang tìm",
        "information_answer": [],
    }
    validator = Draft202012Validator(schema)
    assert not validator.is_valid(unchanged)
    validator.validate({**unchanged, "preference_patch": []})
    base = {**unchanged, "preference_patch": []}
    directive = {"kind": "STOP_QUESTIONS", "evidence_text": "Dừng hỏi nhé."}
    assert not validator.is_valid(dict(base, directive="STOP_QUESTIONS"))
    assert not validator.is_valid(dict(base, directive={"kind": "STOP_QUESTIONS"}))
    assert not validator.is_valid(
        dict(base, directive={"kind": "HANDOFF", "evidence_text": "Tìm ngay."})
    )
    validator.validate(dict(base, directive=directive))
    decoded = GeminiReply.model_validate(dict(base, directive=directive))
    assert decoded.question_directive(["Dừng hỏi nhé."]).kind == "STOP_QUESTIONS"
    with pytest.raises(ValueError):
        decoded.question_directive(["Hãy hỏi mình trước."])
    with pytest.raises(ValueError):
        GeminiReply.model_validate(dict(base, directive=directive, directive_evidence_text="khác"))
    answer = {"question_quote": "Phí là gì?", "explanation": "Khoản phải trả."}
    answered = {**unchanged, "preference_patch": [], "information_answer": [answer]}
    validator.validate(answered)
    assert GeminiReply.model_validate(answered).information_answer.model_dump() == answer
    for invalid in ([answer, answer], [None]):
        malformed = {**answered, "information_answer": invalid}
        assert not validator.is_valid(malformed)
        with pytest.raises(ValueError):
            GeminiReply.model_validate(malformed)
    assert not validator.is_valid({**unchanged, "preference_patch": None})
    for legacy in (None, []):
        assert (
            GeminiReply.model_validate({**unchanged, "preference_patch": legacy}).proposed_changes()
            is None
        )
    for invalid in (
        '{"turn":"CURRENT"}',
        {"turn": "PAST"},
        {"turn": "CURRENT", "message_id": "other"},
    ):
        assert not validator.is_valid(
            {**unchanged, "preference_patch": [], "listing_request_quote": invalid}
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
        wire = {
            "rental_context": {"noun": "", "action": ""},
            "housing_choices": (
                [{"option": "STUDIO", "detail": "fixture"}] if field == "property_type" else []
            ),
            "information_answer": [],
            "reply_text": "Mình hiểu.",
            "search_decision": "KEEP_SEARCH_STATE",
            "listing_request_quote": {"turn": "NONE", "adopted_edit": ""},
            "preference_patch": [
                {
                    "op": "SET",
                    "field": field,
                    "value": value,
                    "basis": "STATED",
                    "strength": None,
                    "evidence_text": "fixture",
                }
            ],
        }
        validator.validate(wire)
        parsed = GeminiReply.model_validate(wire).proposed_changes()
        assert parsed.criteria[0].field == field
    assert not run["counters"]["fallback"]
    assert run["counters"]["model_http_attempts"] == run["counters"]["update_preferences"] == 1
    assert run["result"]["receipts"][0]["status"] == "SUCCESS"
    assert len(run["result"]["receipts"]) == 1
    changes = {
        c["field"]: c["new"]["value"] for c in run["result"]["receipts"][0]["committed_changes"]
    }
    assert changes == {
        "location.area": "Hoàng Mai",
        **({"budget.cost_scope": expected} if expected else {}),
    }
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
                                {
                                    "functionCall": residual_keep_reply(
                                        request,
                                        3,
                                        scopes=[
                                            {"index": 1, "scope": "PERSISTENT", "consent": consent},
                                            {"index": 3, "scope": "PERSISTENT", "consent": note},
                                        ],
                                    )
                                    or calls.pop(0)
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
@pytest.mark.skipif(os.getenv("LIVE_PENDING_ANSWER") != "1", reason="Calls Gemini")
async def test_live_defer_with_confirmed_area_and_hypothetical_price(runtime):
    from sqlalchemy import select

    from app.db import ResearchJob

    agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key=os.environ["GEMINI_API_KEY"],
    )
    runtime.model = agent
    try:
        run, _ = await turn(
            runtime,
            "Lần tìm này phòng phải rộng ít nhất 32 mét vuông. "
            "Nếu tăng trần lên 6 triệu thì sao? Khoan tìm phòng nhé.",
        )
    finally:
        await agent.model.aclose()
    assert run["status"] == "COMPLETED" and not run["counters"]["fallback"]
    result = run["result"]
    assert not result.get("research_job_id")
    assert not result["handoff_requested"]
    assert "pending_search" not in (await runtime.conversation("alice", "thread"))["state"]
    (receipt,) = result["receipts"]
    assert receipt["status"] == "SUCCESS"
    (change,) = receipt["committed_changes"]
    assert change["scope"] == "CURRENT_SEARCH" and change["field"] == "floor_area.min"
    assert change["new"]["value"] == 32
    with runtime.sessions() as db:
        assert not db.scalars(select(ResearchJob)).all()
        snapshot = db.get(Snapshot, result["profile_snapshot_ref"]).document
        assert snapshot["versions"] == {"current_search": 1, "persistent": 0}
        assert set(snapshot["profile"]["items"]) == {"floor_area.min"}
        assert not snapshot["profile"]["unresolved_notes"]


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
        run["counters"].get("search_trace"),
    )
    assert run["status"] == "COMPLETED" and not run["counters"]["fallback"]
    assert run["result"]["handoff_requested"] is search
    assert "pending_search" not in (await runtime.conversation("alice", "thread"))["state"]
    if search:
        assert run["result"]["search_request_run_id"] == opened["id"]
        items = runtime.preferences.read("alice", "search")["profile"]["items"]
        assert items["budget.max"]["value"] == 4000000
        assert "budget.cost_scope" not in items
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
    reviews = []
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
        functions = {
            item["name"]: item
            for group in payload["tools"]
            for item in group["functionDeclarations"]
        }
        if set(functions) == {"SearchScopeReview"}:
            reviews.append(payload)
            assert len(requests) == 2
            assert runtime.preferences.read("alice", "search")["versions"]["persistent"] == 0
            review = {
                "name": "SearchScopeReview",
                "args": {
                    "decisions": [
                        {"index": 0, "scope": "PERSISTENT", "consent": "Cho tất cả đợt thuê về sau"}
                    ]
                },
            }
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {"role": "model", "parts": [{"functionCall": review}]},
                            "finishReason": "STOP",
                        }
                    ]
                },
            )
        requests.append(payload)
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
    assert len(requests) == 2 and len(reviews) == 1
    assert run["counters"]["model_http_attempts"] == len(requests) + len(reviews) == 3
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


def residual_keep_reply(request, *indices, scopes=None):
    functions = json.loads(request.content)["tools"][0]["functionDeclarations"]
    name = "ResolveScopedResiduals" if scopes is not None else "ResolveResiduals"
    if {f["name"] for f in functions} != {name}:
        return None
    return {
        "name": name,
        "args": {
            "decisions": [{"index": index, "disposition": "KEEP"} for index in indices],
            **({"scopes": {"decisions": scopes}} if scopes is not None else {}),
        },
    }


@pytest.mark.parametrize("spill", [False, True])
@pytest.mark.parametrize("strength", ["HARD", "SOFT"])
async def test_catalog_and_residual_reach_research_reader_after_handoff(runtime, strength, spill):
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

    scopes = None
    if spill:
        args["preference_patch"]["criteria"][0].update(scope="PERSISTENT", scope_evidence=consent)
        scopes = [
            {"index": 0, "scope": "CURRENT_SEARCH", "consent": None},
            {"index": 1, "scope": "PERSISTENT", "consent": consent},
        ]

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
                                    "functionCall": residual_keep_reply(request, 1, scopes=scopes)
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
            name = "ResolveScopedResiduals"
            assert names == {name}
            args = {
                "scopes": {"decisions": [{"index": 0, "scope": "PERSISTENT", "consent": evidence}]},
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
                ],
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
                args["housing_choices"] = [
                    {"option": "APARTMENT", "detail": "căn hộ"},
                    {"option": "HOUSE", "detail": "nhà nguyên căn"},
                ]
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


@pytest.mark.parametrize("mixed", [False, True])
@pytest.mark.parametrize("verified", [True, False, None])
@pytest.mark.parametrize(
    "quote,amount",
    [
        ("Đợt này tiền phòng không được quá 3,7 triệu một tháng.", 3_700_000),
        ("Giới hạn là 5.150.000 đồng.", 5_150_000),
        ("My limit is 2.85 million VND.", 2_850_000),
    ],
)
async def test_quoted_budget_cannot_copy_a_different_default(
    runtime, quote, amount, verified, mixed
):
    old = 4_100_000
    runtime.preferences.update(
        "alice",
        "search",
        Mutation.model_validate(
            {
                "scope": "PERSISTENT",
                "expected_versions": {"persistent": 0, "current_search": 0},
                "operation_id": str(uuid4()),
                "operations": [{"op": "SET", "field": "budget.max", "value": old}],
            }
        ),
    )
    request = "Tìm ngay giúp mình."
    grant = "Về sau luôn cần điều hòa." if mixed else ""
    calls = []

    async def respond(req):
        item = {
            "op": "SET",
            "field": "budget.max",
            "basis": "STATED",
            "strength": "HARD",
            "value": old,
            "evidence_text": quote,
        }
        if not calls:
            name = "GeminiReply"
            args = {
                "reply_text": "OK",
                "search_decision": "REQUEST_LISTINGS_NOW",
                "listing_request_quote": request,
                "preference_patch": {"criteria": [item]},
            }
            if mixed:
                args["preference_patch"]["criteria"].append(
                    {
                        "op": "SET",
                        "field": "amenities.air_conditioning",
                        "value": True,
                        "basis": "STATED",
                        "scope": "PERSISTENT",
                        "scope_evidence": grant,
                        "evidence_text": grant,
                    }
                )
        else:
            name = json.loads(req.content)["tools"][0]["functionDeclarations"][0]["name"]
            if name in {"ScopeAmountReview", "SearchScopeReview"}:
                args = {"decisions": [{"index": 0, "scope": "PERSISTENT", "consent": grant}]}
                if name == "ScopeAmountReview":
                    if verified:
                        item["value"] = amount
                    args["amounts"] = {"criteria": [] if verified is None else [item]}
            elif name == "BudgetEvidence":
                args = {"basis": "UNSPECIFIED", "component": None}
            else:
                assert name == "GeminiTurnPatch"
                if verified:
                    item["value"] = amount
                args = {"criteria": [] if verified is None else [item]}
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

    runtime.model = agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    try:
        run, _ = await turn(runtime, " ".join(filter(None, [quote, grant, request])))
    finally:
        await agent.model.aclose()
    result = run["result"]
    assert (
        runtime.preferences.read("alice", "search", "PERSISTENT")["profile"]["items"]["budget.max"][
            "value"
        ]
        == old
    )
    if verified:
        assert len(result["receipts"]) == (2 if mixed else 1)
        receipt = result["receipts"][-1]
        with runtime.sessions() as db:
            snapshot = db.get(Snapshot, result["profile_snapshot_ref"]).document
            assert snapshot["versions"] == receipt["versions"]
            assert snapshot["profile"]["items"]["budget.max"]["value"] == amount
    else:
        assert not result["receipts"] and "research_job_id" not in result
    assert calls == ["GeminiReply", "ScopeAmountReview" if mixed else "GeminiTurnPatch"]


@pytest.mark.parametrize("direct,existing", [(False, False), (True, True), (True, False)])
@pytest.mark.parametrize(
    "future,grant",
    [
        (False, "quoted"),
        (True, "quoted"),
        (False, "missing"),
        (False, "invalid_review"),
        (False, "promotion"),
    ],
)
async def test_recovery_cannot_copy_inherited_scope_from_the_profile(
    runtime, future, direct, existing, grant
):
    if existing:
        runtime.preferences.update(
            "alice",
            "search",
            Mutation.model_validate(
                {
                    "scope": "PERSISTENT",
                    "expected_versions": {"persistent": 0, "current_search": 0},
                    "operation_id": str(uuid4()),
                    "operations": [{"op": "SET", "field": "budget.max", "value": 5000000}],
                }
            ),
        )
    text = "Show listings. My limit is 3750000." + (
        " Keep this limit for future moves." if future else ""
    )
    if grant != "quoted":
        text += " Search in Hue."
    calls = []

    async def respond(request):
        payload = json.loads(request.content)
        name = payload["tools"][0]["functionDeclarations"][0]["name"]
        if not calls:
            name = "GeminiReply"
            args = {
                "reply_text": "OK",
                "search_decision": "REQUEST_LISTINGS_NOW",
                "listing_request_quote": {"turn": "CURRENT"} if direct else "Show listings.",
                "preference_patch": None,
            }
        if name == "GeminiTurnPatch" or (direct and name == "GeminiReply"):
            proposal = {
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
            if grant != "quoted":
                del proposal["criteria"][0]["scope_evidence"]
                proposal["criteria"].append(
                    {
                        "field": "location.area",
                        "op": "SET",
                        "value": "Hue",
                        "basis": "STATED",
                        "evidence_text": "Search in Hue.",
                    }
                )
            if direct:
                args["preference_patch"] = proposal
            else:
                args = proposal
        elif name != "GeminiReply":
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
            if grant == "invalid_review":
                args["decisions"] = []
            elif grant == "promotion":
                args["decisions"] = [{"index": 0, "scope": "PERSISTENT", "consent": text}]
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
    if grant in {"invalid_review", "promotion"}:
        assert "SearchScopeReview" in calls
        assert not result["receipts"] and "research_job_id" not in result
        return
    (receipt,) = result["receipts"]
    assert receipt["committed_changes"][0]["scope"] == (
        "PERSISTENT" if future else "CURRENT_SEARCH"
    )
    assert result["research_job_id"] == run["id"]
    assert "SearchScopeReview" in calls
    assert run["counters"]["model_decisions"] == len(calls) == (2 if direct else 3)
    with runtime.sessions() as db:
        snapshot = db.get(Snapshot, result["profile_snapshot_ref"]).document
        assert snapshot["versions"] == receipt["versions"]
        assert snapshot["profile"]["items"]["budget.max"]["value"] == 3750000
    saved = runtime.preferences.read("alice", "search", "PERSISTENT")["profile"]["items"]
    if existing:
        assert saved["budget.max"]["value"] == (3750000 if future else 5000000)
    else:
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


@pytest.mark.parametrize(
    "waiting_for,interrupted,review",
    [
        ("budget.max", False, False),
        ("budget.target", False, True),
        ("budget.max", True, True),
    ],
)
async def test_pending_amount_does_not_reopen_an_independent_cost_decision(
    waiting_for, interrupted, review
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from app.gemini_wire import BudgetEvidence, GeminiTurnPatch

    text = "Tối đa 3 triệu rưỡi."
    patch = GeminiTurnPatch.model_validate(
        {
            "criteria": [
                {
                    "op": "SET",
                    "field": "budget.max",
                    "basis": "STATED",
                    "value": 3500000,
                    "evidence_text": text,
                }
            ]
        }
    )
    current = SimpleNamespace(
        message=SimpleNamespace(text=text),
        counters={"model_decisions": 1},
        unconfirmed_writes=set(),
        state={"pending_search": {"waiting_for": waiting_for, "interrupted": interrupted}},
        remaining=lambda: 8,
    )
    decide = AsyncMock(return_value=BudgetEvidence(basis="UNSPECIFIED", component=None))
    result = await LiveAgent.complete_budget_basis(
        SimpleNamespace(structured_decision=decide), current, patch
    )
    assert result == patch
    assert decide.await_count == int(review)


@pytest.mark.parametrize(
    "basis,component,valid",
    [
        ("TOTAL_COST", "gồm cả phí", True),
        ("RENT_ONLY", "riêng tiền thuê", False),
        ("TOTAL_COST", "gồm điện nước", False),
        ("TOTAL_COST", "3,8 triệu", False),
        ("TOTAL_COST", None, False),
    ],
)
async def test_pending_expense_needs_a_distinct_confirmed_subject(basis, component, valid):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from app.gemini_wire import BudgetEvidence, GeminiTurnPatch

    text = "3,8 triệu gồm cả phí"
    patch = GeminiTurnPatch(
        criteria=[
            {"field": field, "value": value, "op": "SET", "basis": "STATED", "evidence_text": text}
            for field, value in [("budget.max", 3800000), ("budget.cost_scope", "TOTAL_COST")]
        ]
    )
    current = SimpleNamespace(
        message=SimpleNamespace(text=text),
        counters={},
        remaining=lambda: 8,
        state={"pending_search": {"waiting_for": "budget.max", "request_run_id": "origin"}},
    )
    agent = SimpleNamespace(
        structured_decision=AsyncMock(return_value=BudgetEvidence(basis=basis, component=component))
    )
    if valid:
        checked = await LiveAgent.verify_pending_expense(agent, current, patch)
        assert [(c.field, c.value, c.evidence_text) for c in checked.criteria] == [
            ("budget.max", 3800000, text),
            ("budget.cost_scope", "TOTAL_COST", "gồm cả phí"),
        ]
    else:
        with pytest.raises(ValueError, match="Unconfirmed expense"):
            await LiveAgent.verify_pending_expense(agent, current, patch)
    agent.structured_decision.assert_awaited_once()
    assert agent.structured_decision.await_args.args[-1] == {"quotes": [text]}


@pytest.mark.parametrize(
    "reason", ["interrupted", "changed_version", "new_request", "different_field"]
)
async def test_pending_cost_cannot_escape_the_original_question(reason):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from app.gemini_wire import GeminiTurnPatch

    text = "4 triệu"
    patch = GeminiTurnPatch(
        criteria=[
            {
                "field": "budget.max",
                "op": "SET",
                "basis": "STATED",
                "value": 4000000,
                "evidence_text": text,
            }
        ]
    )
    pending = {
        "waiting_for": "budget.target" if reason == "different_field" else "budget.max",
        "interrupted": reason == "interrupted",
        "budget_answer": {
            "basis": "TOTAL_COST",
            "versions": {"persistent": 1, "current_search": 1},
        },
    }
    current = SimpleNamespace(
        message=SimpleNamespace(text=text),
        counters={"model_decisions": 1},
        unconfirmed_writes=set(),
        state={"pending_search": pending},
        remaining=lambda: 8,
        profile={
            "versions": {"persistent": 2 if reason == "changed_version" else 1, "current_search": 1}
        },
    )
    decide = AsyncMock()
    result = await LiveAgent.complete_budget_basis(
        SimpleNamespace(structured_decision=decide),
        current,
        patch,
        continuing=reason != "new_request",
    )
    assert result == patch
    decide.assert_not_awaited()


@pytest.mark.parametrize("decisions,remaining", [(1, 1.2), (2, 5.0)])
async def test_verified_pending_answer_needs_no_provider_review_budget(decisions, remaining):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from app.gemini_wire import GeminiTurnPatch

    versions = {"persistent": 2, "current_search": 1}
    text = "Tối đa 4 triệu"
    patch = GeminiTurnPatch(
        criteria=[
            {
                "field": "budget.max",
                "op": "SET",
                "basis": "STATED",
                "value": 4000000,
                "evidence_text": text,
            }
        ]
    )
    turn = SimpleNamespace(
        message=SimpleNamespace(text=text),
        counters={"model_decisions": decisions},
        unconfirmed_writes=set(),
        remaining=lambda: remaining,
        profile={"versions": versions},
        state={
            "pending_search": {
                "waiting_for": "budget.max",
                "budget_answer": {"basis": "RENT_ONLY", "versions": versions},
            }
        },
    )
    review = AsyncMock()
    result = await LiveAgent.complete_budget_basis(
        SimpleNamespace(structured_decision=review), turn, patch, continuing=True
    )
    assert {item.field: item.value for item in result.criteria} == {
        "budget.max": 4000000,
        "budget.cost_scope": "RENT_ONLY",
    }
    review.assert_not_awaited()


@pytest.mark.parametrize("decision", ["CONTINUE", "REQUEST_LISTINGS_NOW"])
@pytest.mark.parametrize("basis", ["RENT_ONLY", "TOTAL_COST", "UNSPECIFIED"])
@pytest.mark.parametrize("copied", [None, "RENT_ONLY", "TOTAL_COST"])
async def test_pending_cost_with_inherited_amount_is_bound_only_on_answer(
    runtime, basis, decision, copied
):
    default = Mutation.model_validate(
        {
            "scope": "PERSISTENT",
            "expected_versions": {"persistent": 0, "current_search": 0},
            "operation_id": str(uuid4()),
            "operations": [{"op": "SET", "field": "budget.max", "value": 4100000}],
        }
    )
    assert runtime.preferences.update("alice", "search", default).status == "SUCCESS"
    component = {"RENT_ONLY": "tiền thuê", "TOTAL_COST": "tổng chi phí"}.get(basis)
    opening = f"Tìm giúp ở Đống Đa. Hỏi mình mức {component or 'ngân sách'} tối đa trước nhé."
    answer = "4 triệu nhé"
    replies = [
        {
            "search_decision": "WAIT_FOR_CLARIFICATION",
            "questions": [
                {
                    "field": "budget.max",
                    "kind": "CORE",
                    "text": "Mức tối đa là bao nhiêu?",
                    "expense": {"component": component, "basis": basis},
                }
            ],
            "preference_patch": [
                {
                    "op": "SET",
                    "field": "location.area",
                    "value": "Đống Đa",
                    "basis": "STATED",
                    "evidence_text": "Đống Đa",
                }
            ],
        },
        {
            "search_decision": decision,
            "preference_patch": [
                {
                    "op": "SET",
                    "field": "budget.max",
                    "value": 4000000,
                    "basis": "STATED",
                    "evidence_text": answer,
                }
            ],
        },
    ]

    if copied:
        replies[1]["preference_patch"].append(
            {
                "op": "SET",
                "field": "budget.cost_scope",
                "value": copied,
                "basis": "STATED",
                "evidence_text": component or "ngân sách",
            }
        )

    async def respond(request):
        args = dict(reply_text="", listing_request_quote={"turn": "CURRENT"}, **replies.pop(0))
        part = {"functionCall": {"name": "GeminiReply", "args": args}}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}
                ]
            },
        )

    agent = LiveAgent(
        Settings(model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    runtime.model = agent
    try:
        first, _ = await turn(runtime, opening)
        assert not first["result"].get("research_job_id")
        initial = runtime.preferences.read("alice", "search")["profile"]["items"]
        assert initial["budget.max"]["value"] == 4100000 and "budget.cost_scope" not in initial
        second, _ = await turn(runtime, answer)
    finally:
        await agent.model.aclose()
    assert second["result"]["research_job_id"] and not replies
    (receipt,) = second["result"]["receipts"]
    assert receipt["versions"] == {"persistent": 1, "current_search": 2}
    with runtime.sessions() as db:
        snapshot = db.get(Snapshot, second["result"]["profile_snapshot_ref"]).document
        items = snapshot["profile"]["items"]
        assert items["budget.max"]["value"] == 4000000
        if component:
            assert items["budget.cost_scope"]["value"] == basis
            assert items["budget.cost_scope"]["scope"] == "CURRENT_SEARCH"
        else:
            assert "budget.cost_scope" not in items
    saved = runtime.preferences.read("alice", "search", "PERSISTENT")["profile"]["items"]
    assert saved["budget.max"]["value"] == 4100000 and "budget.cost_scope" not in saved


@pytest.mark.parametrize(
    "fault",
    [
        "timing",
        "amount",
        "expense",
        "uncertain",
        "changed",
        "wrong_quote",
        "explicit",
        "assumed",
        "confirmed",
        "disputed",
        "omitted",
        "foreign",
        "contradictory",
        "timing_generic",
        "timing_omitted",
    ],
)
async def test_handoff_rechecks_only_the_disputed_decision(runtime, fault):
    import time

    from sqlalchemy import select

    from app.db import ResearchJob

    subject = (
        "Riêng tiền thuê"
        if fault in {"timing", "timing_omitted", "explicit", "confirmed", "omitted"}
        else "Ngân sách"
    )
    clause = f"{subject} mỗi tháng tối đa 4,7 triệu."
    instruction = "Có chỗ nào ở Hà Đông để mình xem ngay không?"
    text = f"{clause} {instruction}"
    edits = [
        {"field": "location.area", "value": "Hà Đông", "evidence_text": "Hà Đông"},
        {
            "field": "budget.max",
            "value": 4700000,
            "evidence_text": "tối đa 4.700.000" if fault == "amount" else clause,
        },
    ]
    if fault not in {"amount", "timing_omitted"}:
        edits.append(
            {
                "field": "budget.cost_scope",
                "value": "TOTAL_COST" if fault == "assumed" else "RENT_ONLY",
                "evidence_text": subject
                if fault
                in {
                    "timing",
                    "timing_generic",
                    "assumed",
                    "confirmed",
                    "disputed",
                    "omitted",
                    "foreign",
                    "contradictory",
                }
                else "tiền nhà",
            }
        )
    calls = []

    async def respond(request):
        payload = json.loads(request.content)
        names = {d["name"] for d in payload["tools"][0]["functionDeclarations"]}
        (name,) = names - {"get_preferences"}
        calls.append(name)
        if name == "GeminiReply":
            args = {
                "search_decision": "REQUEST_LISTINGS_NOW",
                "listing_request_quote": {"turn": "CURRENT", "instruction": instruction},
                "reply_text": "",
                "preference_patch": [dict(c, op="SET", basis="STATED") for c in edits],
                "questions": [
                    {"kind": "CORE", "field": "property_type", "text": "Bạn cần loại nhà nào?"}
                ]
                if fault.startswith("timing")
                else [],
            }
        elif name == "SearchBudgetReview":
            if len(calls) == 2 and fault == "timing":
                await request.extensions["trace"]("http11.receive_response_headers.started", {})
                await asyncio.sleep(10)
                pytest.fail("stalled request escaped its deadline")
            args = {
                "decision": "REQUEST_LISTINGS_NOW",
                "evidence": instruction,
                "price_check": {
                    "field": "budget.max",
                    "amount": 4700000,
                    "quote": clause,
                    "basis": "RENT_ONLY" if fault != "timing_generic" else "UNSPECIFIED",
                    "subject": subject,
                },
            }
        elif name == "BudgetRecheck":
            args = {
                "field": None if fault in {"uncertain", "disputed"} else "budget.max",
                "amount": 4800000 if fault == "changed" else 4700000,
                "quote": "Tối đa 4,8 triệu." if fault == "wrong_quote" else clause,
                "basis": "RENT_ONLY"
                if fault in {"explicit", "confirmed"}
                else "UNCERTAIN"
                if fault == "contradictory"
                else "UNSPECIFIED",
                "subject": None
                if fault == "omitted"
                else "Hà Đông"
                if fault == "foreign"
                else subject,
            }
        else:
            args = {"criteria": []}
        part = {"functionCall": {"name": name, "args": args}}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}
                ]
            },
        )

    runtime.model = agent = LiveAgent(
        Settings(model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    try:
        key = str(uuid4())
        rid = await runtime.start("alice", "thread", key, text, parent_deadline=time.time() + 7.6)
        async for _ in runtime.stream(rid):
            pass
        run = await runtime.status("alice", rid)
        replay, _ = await turn(runtime, text, key)
        assert run == replay
    finally:
        await agent.model.aclose()
    success = fault in {
        "timing_generic",
        "timing_omitted",
        "timing",
        "amount",
        "expense",
        "explicit",
        "assumed",
        "confirmed",
    }
    assert run["status"] == "COMPLETED"
    assert bool(run["result"].get("research_job_id")) is success
    assert calls == [
        "GeminiReply",
        *(
            ["SearchBudgetReview"] * (2 if fault == "timing" else 1)
            if fault.startswith("timing")
            else ["BudgetRecheck"]
        ),
    ]
    assert run["counters"]["model_decisions"] == 2
    assert run["counters"]["model_http_attempts"] == len(calls)
    with runtime.sessions() as db:
        jobs = db.scalars(select(ResearchJob)).all()
        assert len(jobs) == int(success)
        if success:
            doc = db.get(Snapshot, jobs[0].snapshot_id).document
            (receipt,) = run["result"]["receipts"]
            assert receipt["versions"] == doc["versions"]
            items = doc["profile"]["items"]
            assert items["budget.max"]["value"] == 4700000
            assert items["location.area"]["value"] == "Hà Đông"
            assert items.get("budget.cost_scope", {}).get("value") == (
                "RENT_ONLY"
                if fault in {"timing", "timing_omitted", "explicit", "confirmed"}
                else None
            )
        else:
            assert (
                "budget.cost_scope"
                not in runtime.preferences.read("alice", "search")["profile"]["items"]
            )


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


@pytest.mark.parametrize("recover", [True, False])
async def test_truncated_first_decision_retries_once_without_dispatch(runtime, recover):
    levels = []

    def respond(request):
        payload = json.loads(request.content)
        levels.append(payload["generationConfig"]["thinkingConfig"]["thinking_level"])
        success = recover and len(levels) == 2
        parts = (
            [
                {
                    "functionCall": {
                        "name": "GeminiReply",
                        "args": {
                            "search_decision": "KEEP_SEARCH_STATE",
                            "preference_patch": None,
                            "reply_text": "Chào bạn.",
                        },
                    }
                }
            ]
            if success
            else [{"text": "unfinished"}]
        )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {"role": "model", "parts": parts},
                        "finishReason": "STOP" if success else "MAX_TOKENS",
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 10,
                    "candidatesTokenCount": 5,
                    "totalTokenCount": 15,
                },
            },
        )

    runtime.model = agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    try:
        run, _ = await turn(runtime, "Chào bạn")
    finally:
        await agent.model.aclose()
    assert levels == ["LOW", "MINIMAL"]
    counters = run["counters"]
    assert counters["model_decisions"] == counters["model_http_attempts"] == 2
    assert counters["input_tokens"] == 20 and counters["output_tokens"] == 10
    assert counters["model_transport_retries"] == counters["logical_tool_calls"] == 0
    assert counters["fallback"] is (not recover)
    assert not run["result"]["receipts"] and not run["result"]["handoff_requested"]


@pytest.mark.parametrize("recover", [True, False])
async def test_invalid_turn_reference_corrected_before_any_dispatch(runtime, recover):
    calls = []

    def respond(request):
        calls.append(None)
        ref = "CURRENT" if len(calls) == 2 and recover else "NONE"
        args = {
            "search_decision": "DEFER_UNTIL_NEW_REQUEST",
            "preference_patch": [],
            "listing_request_quote": {
                "turn": ref,
                "instruction": "Để hôm khác tìm.",
                "adopted_edit": "",
            },
            "reply_text": "Mình sẽ đợi.",
        }
        parts = [{"functionCall": {"name": "GeminiReply", "args": args}}]
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": parts}, "finishReason": "STOP"}
                ],
                "usageMetadata": {
                    "promptTokenCount": 10,
                    "candidatesTokenCount": 5,
                    "totalTokenCount": 15,
                },
            },
        )

    runtime.model = agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    try:
        run, _ = await turn(runtime, "Để hôm khác tìm.")
    finally:
        await agent.model.aclose()
    counters = run["counters"]
    assert len(calls) == counters["model_decisions"] == counters["model_http_attempts"] == 2
    assert counters["input_tokens"] == 20 and counters["output_tokens"] == 10
    assert counters["logical_tool_calls"] == 0
    assert counters["fallback"] is (not recover)
    assert not run["result"]["receipts"] and not run["result"]["handoff_requested"]


@pytest.mark.parametrize(
    "followup",
    [
        None,
        "budget.max",
        "property_type",
        "unsatisfied",
        "defer",
        "no_origin",
        "long_origin",
        "missing_wait_ref",
        "copied_from_origin",
        "answered_without_transition",
        "amount_as_scope",
        "amount_with_history",
    ],
)
@pytest.mark.parametrize(
    "component,basis",
    [("tiền thuê", "RENT_ONLY"), ("tổng chi phí", "TOTAL_COST"), ("ngân sách", None)],
)
async def test_pending_amount_corroboration_preserves_expense_scope(
    runtime, component, basis, followup
):
    opening = f"Tìm nhà ở Long Biên, hỏi {component} tối đa trước."
    if followup == "long_origin":
        opening += " " + ("abc " * 302) + "end."
    answer = "5,25 triệu nhé"
    replies = [
        (
            "GeminiReply",
            {
                "reply_text": "",
                "search_decision": "WAIT_FOR_CLARIFICATION",
                "listing_request_quote": {"turn": "CURRENT"},
                "questions": [
                    {
                        "kind": "CORE",
                        "field": "budget.max",
                        "text": "Bạn chi tối đa bao nhiêu?",
                        "expense": {"basis": basis, "component": component},
                    }
                ],
                "preference_patch": [
                    {
                        "op": "SET",
                        "field": "budget.cost_scope",
                        "value": basis,
                        "basis": "STATED",
                        "evidence_text": component,
                    }
                ],
            },
        ),
        (
            "GeminiReply",
            {
                "reply_text": "",
                "search_decision": "REQUEST_LISTINGS_NOW",
                "preference_patch": [
                    {
                        "op": "SET",
                        "field": "budget.max",
                        "value": 5250000,
                        "basis": "STATED",
                        "evidence_text": "5,25 triệu",
                    }
                ],
            },
        ),
        ("SearchReview", {"decision": "CONTINUE", "evidence": answer}),
    ]

    if basis is None:
        opening_args = replies[0][1]
        opening_args["questions"][0].pop("expense")
        opening_args["preference_patch"] = [
            {
                "op": "SET",
                "field": "location.area",
                "value": "Long Biên",
                "basis": "STATED",
                "evidence_text": "Long Biên",
            }
        ]

    if followup:
        question = followup if followup in ("budget.max", "property_type") else "budget.max"
        replies[1][1].update(
            search_decision="WAIT_FOR_CLARIFICATION",
            listing_request_quote={"turn": "CURRENT"},
            questions=[{"kind": "CLARIFY", "field": question, "text": "Bạn cần bổ sung gì?"}],
        )
        if followup == "answered_without_transition":
            replies[1][1].update(
                search_decision="KEEP_SEARCH_STATE",
                listing_request_quote={"turn": "NONE"},
                questions=[],
            )
        if followup in {"amount_as_scope", "amount_with_history"}:
            replies[1][1]["preference_patch"].append(
                {
                    "field": "budget.cost_scope",
                    "op": "SET",
                    "value": "RENT_ONLY",
                    "basis": "STATED",
                    "evidence_text": answer,
                }
            )
        if followup in {"copied_from_origin", "amount_with_history"}:
            replies[1][1]["preference_patch"].append(
                {
                    "field": "location.area",
                    "op": "SET",
                    "value": "Long Biên",
                    "scope": "CURRENT_SEARCH",
                    "basis": "STATED",
                    "evidence_text": "Long Biên",
                }
            )
        if followup == "missing_wait_ref":
            replies[1][1].pop("listing_request_quote")
            replies[1][1]["questions"][0]["field"] = "budget.cost_scope"
        replies[2] = (
            "PendingAnswerReview",
            {
                "decision": "POSTPONE" if followup == "defer" else "CONTINUE",
                "evidence": answer,
                "all_conditions_met": followup not in ("unsatisfied", "defer"),
                "request_quote": "unrelated" if followup == "no_origin" else opening,
            },
        )

        if followup in {"amount_as_scope", "amount_with_history"}:
            replies.insert(2, ("BudgetEvidence", {"basis": "UNSPECIFIED", "component": None}))

    def respond(request):
        name, args = replies.pop(0)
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

    runtime.model = agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    try:
        first, _ = await turn(runtime, opening)
        assert first["result"]["receipts"] and not first["result"]["handoff_requested"]
        second, _ = await turn(runtime, answer)
    finally:
        await agent.model.aclose()
    assert not replies
    trace = second["counters"]["search_trace"]
    if followup:
        assert trace["waiting_field"] == "budget.max"
        assert trace["decision"] == (
            "KEEP_SEARCH_STATE"
            if followup == "answered_without_transition"
            else "WAIT_FOR_CLARIFICATION"
        )
        assert trace["review"] == ("POSTPONE" if followup == "defer" else "CONTINUE")
        assert trace["written_fields"] == ["budget.max"]
        assert opening not in str(trace) and answer not in str(trace)
        assert second["counters"]["model_http_trace"][1]["remaining_ms"] > 0
        if followup in ("unsatisfied", "defer", "no_origin"):
            assert not second["result"]["handoff_requested"]
            assert trace["pending_active"] is False
            assert not replies
            return
        assert trace["transition"] == "DISPATCH"
        assert not trace["pending_active"]
        assert trace["version_match"]
    assert not replies
    assert second["result"]["handoff_requested"]
    assert second["result"]["search_request_run_id"] == first["id"]
    (receipt,) = second["result"]["receipts"]
    assert [change["field"] for change in receipt["committed_changes"]] == ["budget.max"]
    profile = runtime.preferences.read("alice", "search")["profile"]["items"]
    assert profile["budget.max"]["value"] == 5250000
    if basis:
        assert profile["budget.cost_scope"]["value"] == basis
    else:
        assert "budget.cost_scope" not in profile


@pytest.mark.parametrize("experimental", [False, True])
@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("order", [(0, 2, 1), (1, 0, 2), (2, 1, 0)])
async def test_deferred_clause_order_and_inherited_price(
    runtime, monkeypatch, experimental, existing, order
):
    if experimental:
        monkeypatch.setenv("F01_NARROW_DEFERRED_REVIEW", "1")
    else:
        monkeypatch.delenv("F01_NARROW_DEFERRED_REVIEW", raising=False)
    if existing:
        saved = runtime.preferences.update(
            "alice",
            "search",
            Mutation.model_validate(
                {
                    "scope": "PERSISTENT",
                    "operation_id": str(uuid4()),
                    "expected_versions": {"current_search": 0, "persistent": 0},
                    "operations": [{"op": "SET", "field": "budget.max", "value": 4700000}],
                }
            ),
        )
        assert saved.status == "SUCCESS"
    parts = [
        "Đợt này diện tích tối thiểu là 27 m².",
        "Giả sử nâng trần lên 8 triệu thì sao?",
        "Đừng tìm lúc này.",
    ]
    edit = {
        "field": "floor_area.min",
        "op": "SET",
        "value": 27,
        "basis": "STATED",
        "evidence_text": parts[0],
    }
    calls = []

    def respond(request):
        tools = json.loads(request.content)["tools"]
        name = next(
            d["name"]
            for t in tools
            for d in t["functionDeclarations"]
            if d["name"] in {"GeminiReply", "GeminiTurnPatch", "DeferredEditReview"}
        )
        calls.append(name)
        if name == "GeminiReply":
            args = {
                "reply_text": "",
                "search_decision": "POSTPONE",
                "listing_request_quote": parts[2],
                "preference_patch": [edit],
            }
        elif name == "GeminiTurnPatch":
            args = {"criteria": [edit]}
        else:
            args = {
                "clauses": [
                    {"index": i, "role": ["ADOPTED", "HYPOTHETICAL", "POSTPONE"][k]}
                    for i, k in enumerate(order)
                ],
                "field": edit["field"],
                "value": 27,
                "scope": "CURRENT_SEARCH",
                "quote": parts[0],
            }
        part = {"functionCall": {"name": name, "args": args}}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}
                ]
            },
        )

    runtime.model = agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    try:
        run, _ = await turn(runtime, " ".join(parts[k] for k in order))
    finally:
        await agent.model.aclose()
    assert calls == ["GeminiReply", "DeferredEditReview" if experimental else "GeminiTurnPatch"]
    assert not run["counters"]["fallback"] and not run["result"]["handoff_requested"]
    (receipt,) = run["result"]["receipts"]
    (change,) = receipt["committed_changes"]
    assert change["field"] == edit["field"] and change["new"]["value"] == 27
    assert receipt["versions"] == {"current_search": 1, "persistent": int(existing)}
    profile = runtime.preferences.read("alice", "search")["profile"]["items"]
    assert profile.get("budget.max", {}).get("value") == (4700000 if existing else None)


async def test_two_scopes_preserve_original_sentence_casing(runtime):
    first = "Lưu cho các lần sau là nơi ở cần có thang máy"
    second = "Đợt này cần có ban công"
    text = first + ". " + second + "."
    payloads = []

    def respond(request):
        payloads.append(json.loads(request.content))
        args = {
            "search_decision": "KEEP_SEARCH_STATE",
            "reply_text": "",
            "preference_patch": [
                {
                    "op": "SET",
                    "field": "amenities.elevator",
                    "value": True,
                    "scope": "PERSISTENT",
                    "basis": "STATED",
                    "evidence_text": first.lower(),
                    "scope_evidence": first.lower(),
                },
                {
                    "op": "SET",
                    "field": "amenities.balcony",
                    "value": True,
                    "scope": "CURRENT_SEARCH",
                    "basis": "STATED",
                    "evidence_text": second,
                },
            ],
        }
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

    runtime.model = agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    try:
        run, events = await turn(runtime, text)
    finally:
        await agent.model.aclose()
    assert not run["counters"]["fallback"] and not run["result"]["handoff_requested"]
    assert len(payloads) == 1
    assert [e["receipt"] for e in events if e["type"] == "profile.updated"] == run["result"][
        "receipts"
    ]
    assert len(run["result"]["receipts"]) == 2
    defaults = runtime.preferences.read("alice", "search", "PERSISTENT")
    assert defaults["versions"] == {"persistent": 1, "current_search": 1}
    assert set(defaults["profile"]["items"]) == {"amenities.elevator"}
    assert set(
        runtime.preferences.read("alice", "search", "CURRENT_SEARCH")["profile"]["items"]
    ) == {"amenities.balcony"}
    assert payloads[0]["generationConfig"]["thinkingConfig"]["thinking_level"] == "MINIMAL"


@pytest.mark.parametrize("review", ["KEEP", "MAP", "mismatch", "UNCERTAIN", "no_edit"])
async def test_review_ambiguous_default_before_dispatch_or_claim(runtime, review):
    from sqlalchemy import select

    from app.db import ResearchJob

    default = (
        "Luôn cần ban công."
        if review == "MAP"
        else "Lưu cho các lần sau, mình chỉ nhận ban công nếu có lưới chắn."
    )
    local = "Lần này cần phòng có mạng."
    text = (
        "Nhớ tên quán cà phê này. Mình hay đọc sách ở đó."
        if review == "no_edit"
        else f"{default} {local} Tìm luôn nhé."
    )
    calls = []

    def respond(req):
        tools = json.loads(req.content)["tools"][0]["functionDeclarations"]
        name = next(d["name"] for d in tools if d["name"] != "get_preferences")
        calls.append(name)
        if name == "GeminiReply":
            args = (
                {
                    "reply_text": "Đã lưu vào hồ sơ.",
                    "search_decision": "KEEP_SEARCH_STATE",
                    "claims_profile_write": True,
                    "preference_patch": [],
                }
                if review == "no_edit"
                else {
                    "reply_text": "",
                    "search_decision": "REQUEST_LISTINGS_NOW",
                    "listing_request_quote": {"turn": "CURRENT", "instruction": "Tìm luôn nhé."},
                    "preference_patch": [
                        {
                            "op": "SET",
                            "scope": "PERSISTENT",
                            "field": "amenities.balcony",
                            "value": True,
                            "basis": "STATED",
                            "scope_evidence": default,
                            "evidence_text": default,
                        },
                        {
                            "op": "SET",
                            "field": "amenities.internet",
                            "value": True,
                            "basis": "STATED",
                            "evidence_text": local,
                        },
                    ],
                }
            )
        elif name == "GeminiTurnPatch":
            args = {"criteria": []}
        else:
            decision = {"index": 0, "disposition": "MAP" if review == "mismatch" else review}
            if decision["disposition"] == "MAP":
                decision["operation"] = {
                    "op": "SET",
                    "field": "amenities.balcony",
                    "value": review == "MAP",
                    "strength": "HARD",
                }
            args = {
                "decisions": [decision],
                "scopes": {"decisions": [{"index": 0, "scope": "PERSISTENT", "consent": default}]},
            }
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {
                            "role": "model",
                            "parts": [{"functionCall": {"name": name, "args": args}}],
                        },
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
    try:
        run, _ = await turn(runtime, text)
    finally:
        await agent.model.aclose()
    result = run["result"]
    assert calls == [
        "GeminiReply",
        "GeminiTurnPatch" if review == "no_edit" else "ResolveScopedResiduals",
    ]
    if not result["receipts"]:
        assert "Đã lưu" not in result["text"]
    ok = review in {"KEEP", "MAP"}
    assert result["handoff_requested"] is ok
    with runtime.sessions() as db:
        jobs = list(db.scalars(select(ResearchJob)))
        assert len(jobs) == int(ok)
        if ok:
            assert db.get(Snapshot, jobs[0].snapshot_id).document == runtime.preferences.read(
                "alice", "search"
            )
    saved = runtime.preferences.read("alice", "search", "PERSISTENT")["profile"]
    if review == "KEEP":
        assert not saved["items"]
        assert [n["text"] for n in saved["unresolved_notes"]] == [default]
    elif review == "MAP":
        assert saved["items"]["amenities.balcony"]["value"] is True
    else:
        assert not result["receipts"] and not saved["items"] and not saved["unresolved_notes"]
    if review == "no_edit":
        assert not run["counters"]["fallback"]
        assert run["counters"]["unsubstantiated_claim_suppressed"]


async def test_quote_alignment_counter_and_case_only_rejection_classification(runtime):
    first = "Lưu cho các lần sau là nơi ở cần có thang máy"
    second = "Đợt này cần có ban công"
    text = first + ". " + second + "."

    def respond(request):
        args = {
            "search_decision": "KEEP_SEARCH_STATE",
            "reply_text": "",
            "preference_patch": [
                {
                    "op": "SET",
                    "field": "amenities.elevator",
                    "value": True,
                    "scope": "PERSISTENT",
                    "basis": "STATED",
                    "evidence_text": first.lower(),
                    "scope_evidence": first.lower(),
                },
                {
                    "op": "SET",
                    "field": "amenities.balcony",
                    "value": True,
                    "scope": "CURRENT_SEARCH",
                    "basis": "STATED",
                    "evidence_text": second,
                },
            ],
        }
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

    runtime.model = agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(respond),
    )
    try:
        run, _ = await turn(runtime, text)
    finally:
        await agent.model.aclose()
    assert not run["counters"]["fallback"]
    assert run["counters"]["quote_case_aligned"] == 2
    defaults = runtime.preferences.read("alice", "search", "PERSISTENT")["profile"]["items"]
    assert defaults["amenities.elevator"]["value"] is True


async def test_http_trace_separates_header_wait_body_read_and_quote_rejection_reasons(runtime):
    from types import SimpleNamespace

    from app.chat_middleware import active_turn
    from app.gemini_wire import GeminiCatalogCriterion, GeminiTurnPatch

    text = "Ở Đống Đa, lưu cho các lần sau là cần phòng có ban công."

    async def traced_respond(request):
        trace = request.extensions.get("trace")
        for event in (
            "http11.send_request_body.started",
            "http11.send_request_body.complete",
            "http11.receive_response_headers.started",
        ):
            await trace(event, {})
        await asyncio.sleep(0.04)
        await trace("http11.receive_response_headers.complete", {})
        await trace("http11.receive_response_body.started", {})
        await asyncio.sleep(0.04)
        await trace("http11.receive_response_body.complete", {})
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
                                            "reply_text": "",
                                            "preference_patch": [
                                                {
                                                    "op": "SET",
                                                    "field": "amenities.balcony",
                                                    "value": True,
                                                    "scope": "CURRENT_SEARCH",
                                                    "basis": "STATED",
                                                    "evidence_text": "cần phòng có ban công",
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

    runtime.model = agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(traced_respond),
    )
    try:
        run, _ = await turn(runtime, text)
    finally:
        await agent.model.aclose()
    (attempt,) = run["counters"]["model_http_trace"]
    assert attempt["phase"] == "complete"
    assert attempt["header_wait_ms"] >= 15
    assert attempt["body_read_ms"] >= 15

    # Verify structured quote rejection reasons separate case-only drift vs missing/paraphrased quotes.
    fake_turn = SimpleNamespace(
        message=SimpleNamespace(text=text),
        state={},
        counters={},
        unconfirmed_writes=set(),
    )
    patch = GeminiTurnPatch(
        criteria=[
            GeminiCatalogCriterion(
                op="SET",
                field="amenities.balcony",
                value=True,
                scope="CURRENT_SEARCH",
                basis="STATED",
                evidence_text="Cần phòng có ban công",
            ),
            GeminiCatalogCriterion(
                op="SET",
                field="amenities.parking",
                value=True,
                scope="CURRENT_SEARCH",
                basis="STATED",
                evidence_text="Paraphrased text not in message",
            ),
            GeminiCatalogCriterion(
                op="SET",
                field="amenities.elevator",
                value=True,
                scope="PERSISTENT",
                basis="STATED",
                evidence_text="cần phòng có ban công",
                scope_evidence=None,
            ),
            GeminiCatalogCriterion(
                op="SET",
                field="amenities.washing_machine",
                value=True,
                scope="PERSISTENT",
                basis="STATED",
                evidence_text="cần phòng có ban công",
                scope_evidence="Lưu cho các lần sau",
            ),
            GeminiCatalogCriterion(
                op="SET",
                field="amenities.internet",
                value=True,
                scope="PERSISTENT",
                basis="STATED",
                evidence_text="cần phòng có ban công",
                scope_evidence="Lưu cho các lần sau không có trong tin",
            ),
        ]
    )
    token = active_turn.set(fake_turn)
    try:
        batches = await agent.gemini_batches(fake_turn, patch)
    finally:
        active_turn.reset(token)
    assert batches == []
    assert fake_turn.counters["rejected_ungrounded_criteria"] == 5
    assert fake_turn.counters["quote_rejection_reasons"] == {
        "case_only_evidence_mismatch": 1,
        "ungrounded_evidence_quote": 1,
        "missing_scope_evidence": 1,
        "case_only_scope_mismatch": 1,
        "ungrounded_scope_quote": 1,
    }


async def test_header_timeout_and_search_review_failure_reasons(runtime):
    from types import SimpleNamespace

    from app.gemini_wire import GeminiReply, SearchReview

    text = "Cần phòng có ban công. Tìm luôn nhé."

    async def header_timeout_respond(request):
        trace = request.extensions.get("trace")
        await trace("http11.send_request_body.started", {})
        await trace("http11.send_request_body.complete", {})
        await trace("http11.receive_response_headers.started", {})
        await asyncio.sleep(0.04)
        raise httpx.ReadTimeout("stalled waiting for headers")

    runtime.model = agent = LiveAgent(
        replace(Settings(), model_provider="gemini"),
        InMemorySaver(),
        api_key="test-only",
        gemini_transport=httpx.MockTransport(header_timeout_respond),
    )
    try:
        run, _ = await turn(runtime, text)
    finally:
        await agent.model.aclose()
    assert run["counters"]["header_wait_timeouts"] == 2
    assert all(
        attempt.get("failure") == "ReadTimeout" and attempt.get("header_wait_ms", -1) >= 15
        for attempt in run["counters"]["model_http_trace"]
    )

    disputed_text = "Cần phòng có ban công. Tìm luôn nhé. Khoan hãy tìm."
    reply = GeminiReply(
        search_decision="REQUEST_LISTINGS_NOW",
        listing_request_quote="Tìm luôn nhé.",
        reply_text="",
    )
    for mode, expected in (
        ("ungrounded", "ungrounded_review_evidence"),
        ("unavailable", "review_unavailable"),
    ):
        fake_turn = SimpleNamespace(
            message=SimpleNamespace(text=disputed_text),
            state={"pending_search": None, "pending_questions": []},
            profile={"versions": {"current_search": 0, "persistent": 0}, "profile": {"items": {}}},
            counters={"model_decisions": 1, "search_trace": {"needs_review": True}},
            remaining=lambda: 8.0,
        )

        async def fake_review(_turn, _schema, _system, _data, *, _mode=mode):
            if _mode == "unavailable":
                raise TimeoutError
            return SearchReview(
                decision="WAIT_FOR_CLARIFICATION",
                evidence="Không có trong tin nhắn",
            )

        checked = await LiveAgent.reconcile_search(
            SimpleNamespace(structured_decision=fake_review, residual_catalog=""),
            fake_turn,
            reply,
        )
        assert checked.search_decision == "KEEP_SEARCH_STATE"
        assert fake_turn.counters["search_review_failed"] is True
        assert fake_turn.counters["search_review_failure_reason"] == expected
