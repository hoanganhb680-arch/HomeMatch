import pytest
from test_chat import turn

from app.elicitation import Envelope

pytest_plugins = ["test_chat"]


class Script:
    def __init__(self, envelope, patch=None):
        self.envelope = envelope
        self.patch = patch

    async def invoke(self, current, memory):
        current.decision()
        if self.patch:
            self.result = await current.tool(
                "update_preferences",
                {
                    **self.patch,
                    "expected_versions": current.profile["versions"],
                },
            )
        return Envelope.model_validate(self.envelope)


@pytest.mark.parametrize(
    "text",
    [
        "Tôi đâu có bảo đừng hỏi, cứ trao đổi về nhà thuê nhé.",
        "Bạn tôi nói ‘tìm ngay’, còn tôi muốn suy nghĩ thêm.",
        "‘Đừng hỏi nữa’ là ví dụ một câu lệnh, bạn hiểu sao?",
    ],
)
async def test_keywords_inside_other_intents_do_not_control_conversation(runtime, text):
    runtime.model = Script({"reply_text": "Mình hiểu."})
    run, _ = await turn(runtime, text)
    assert not run["result"]["handoff_requested"]
    assert (await runtime.conversation("alice", "thread"))["state"]["mode"] == "ACTIVE"


async def test_model_understands_stop_and_resume_without_listed_phrases(runtime):
    source = "Tạm thời mình chưa muốn trả lời câu nào khác."
    runtime.model = Script(
        {
            "reply_text": "Mình hiểu.",
            "user_directive": {"kind": "STOP_QUESTIONS", "evidence_text": source},
        }
    )
    await turn(runtime, source)
    state = (await runtime.conversation("alice", "thread"))["state"]
    assert state["stop_reason"] == "USER_REQUESTED_STOP"

    source = "Giờ mình sẵn sàng trả lời thêm các câu về nhu cầu rồi."
    runtime.model = Script(
        {
            "reply_text": "Bạn muốn ở khu vực nào?",
            "user_directive": {"kind": "RESUME_QUESTIONS", "evidence_text": source},
            "questions": [{"kind": "CORE", "field": "location.area"}],
            "question_fields": ["location.area"],
        }
    )
    run, _ = await turn(runtime, source)
    assert not run["counters"]["fallback"]
    assert (await runtime.conversation("alice", "thread"))["state"]["mode"] == "ACTIVE"


@pytest.mark.parametrize("scope_evidence", [None, "Tôi đồng ý lưu thông tin này."])
async def test_persistent_scope_needs_a_quote_from_the_current_message(runtime, scope_evidence):
    source = "Ngân sách tối đa 4 triệu; chữ ‘lưu mặc định’ chỉ là một ví dụ."
    operation = {
        "op": "SET",
        "field": "budget.max",
        "value": 4_000_000,
        "evidence_text": "Ngân sách tối đa 4 triệu",
    }
    if scope_evidence:
        operation["scope_evidence"] = scope_evidence
    model = Script({"reply_text": "Mình hiểu."}, {"scope": "PERSISTENT", "operations": [operation]})
    runtime.model = model
    run, _ = await turn(runtime, source)
    assert not run["result"]["receipts"]
    assert runtime.preferences.read("alice", "search")["versions"]["persistent"] == 0


async def test_model_can_ground_new_wording_for_persistent_scope(runtime):
    source = "Mức 4 triệu này hãy áp cho bất kỳ đợt thuê nào về sau."
    model = Script(
        {"reply_text": "Mình hiểu."},
        {
            "scope": "PERSISTENT",
            "operations": [
                {
                    "op": "SET",
                    "field": "budget.target",
                    "value": 4_000_000,
                    "evidence_text": "Mức 4 triệu",
                    "scope_evidence": "hãy áp cho bất kỳ đợt thuê nào về sau",
                }
            ],
        },
    )
    runtime.model = model
    run, _ = await turn(runtime, source)
    assert run["result"]["receipts"][0]["versions"]["persistent"] == 1


async def test_partial_scope_evidence_cannot_extend_persistent_batch(runtime):
    source = "Ngân sách 4 triệu áp cho cả những lần tới. Đợt này mình tìm ở Cầu Giấy."
    runtime.model = Script(
        {"reply_text": "Mình hiểu."},
        {
            "scope": "PERSISTENT",
            "operations": [
                {
                    "op": "SET",
                    "field": "budget.target",
                    "value": 4_000_000,
                    "evidence_text": "Ngân sách 4 triệu",
                    "scope_evidence": "Ngân sách 4 triệu áp cho cả những lần tới",
                },
                {
                    "op": "SET",
                    "field": "location.area",
                    "value": "Cầu Giấy",
                    "evidence_text": "Đợt này mình tìm ở Cầu Giấy",
                },
            ],
        },
    )
    run, _ = await turn(runtime, source)
    assert not run["result"]["receipts"]
    snapshot = runtime.preferences.read("alice", "search")
    assert snapshot["versions"] == {"persistent": 0, "current_search": 0}


@pytest.mark.parametrize(
    "envelope",
    [
        {"user_directive": {"kind": "STOP_QUESTIONS", "evidence_text": "Hãy dừng lại"}},
        {"handoff_requested": True},
        {"elicitation_update": {"action": "STOP", "stop_reason": "USER_REQUESTED_STOP"}},
    ],
)
async def test_unattested_directive_does_not_publish_user_intent(runtime, envelope):
    runtime.model = Script({"reply_text": "Mình hiểu.", **envelope})
    run, _ = await turn(runtime, "Mình vẫn muốn trao đổi về việc thuê nhà.")
    state = (await runtime.conversation("alice", "thread"))["state"]
    assert run["counters"]["fallback"]
    assert state["stop_reason"] == "ENVELOPE_INVALID"
    assert not run["result"]["handoff_requested"]


async def test_sticky_stop_requires_model_directive_to_resume(runtime):
    stop = "Mình muốn dành thời gian suy nghĩ và không trả lời thêm lúc này."
    runtime.model = Script(
        {
            "reply_text": "Mình hiểu.",
            "user_directive": {"kind": "STOP_QUESTIONS", "evidence_text": stop},
        }
    )
    await turn(runtime, stop)
    runtime.model = Script(
        {"reply_text": "Mình hiểu.", "elicitation_update": {"action": "CONTINUE"}}
    )
    await turn(runtime, "Bạn mình nhắn «hỏi tiếp» về chuyện khác.")
    state = (await runtime.conversation("alice", "thread"))["state"]
    assert state["stop_reason"] == "USER_REQUESTED_STOP"


async def test_malformed_reply_pauses_only_its_turn_and_keeps_user_stop(runtime):
    question = {
        "reply_text": "Bạn muốn thuê ở khu vực nào?",
        "questions": [{"kind": "CORE", "field": "location.area"}],
        "question_fields": ["location.area"],
    }
    runtime.model = Script({"reply_text": "Câu hỏi ngoài envelope?"})
    bad, _ = await turn(runtime, "Mình muốn trao đổi.")
    assert bad["counters"]["fallback"]
    assert (await runtime.conversation("alice", "thread"))["state"][
        "stop_reason"
    ] == "ENVELOPE_INVALID"
    runtime.model = Script(question)
    good, _ = await turn(runtime, "Mình muốn nói thêm về chỗ ở.")
    assert not good["counters"]["fallback"]
    assert (await runtime.conversation("alice", "thread"))["state"]["mode"] == "ACTIVE"

    stop = "Giờ mình muốn dừng trả lời."
    runtime.model = Script(
        {"reply_text": "Được.", "user_directive": {"kind": "STOP_QUESTIONS", "evidence_text": stop}}
    )
    await turn(runtime, stop)
    runtime.model = Script(question)
    for _ in range(2):
        attempt, _ = await turn(runtime, "Mình bổ sung sau.")
        assert attempt["counters"]["fallback"]
        assert (await runtime.conversation("alice", "thread"))["state"][
            "stop_reason"
        ] == "USER_REQUESTED_STOP"


@pytest.mark.parametrize("ask", [None, "amenities.parking", "discovery"])
async def test_model_controls_search_with_the_same_empty_profile(runtime, ask):
    text = "Bạn giúp mình tìm phòng nhé."
    fields = (
        {
            "reply_text": "Bạn có cần chỗ đậu xe riêng không?",
            "questions": [
                {"kind": "DISCOVERY"}
                if ask == "discovery"
                else {"kind": "CONTEXTUAL", "field": ask}
            ],
            "question_fields": [] if ask == "discovery" else [ask],
        }
        if ask
        else {
            "reply_text": "Mình có thể xem tin trước.",
            "elicitation_update": {"action": "SUFFICIENT", "stop_reason": "CORE_SUFFICIENT"},
        }
    )
    runtime.model = Script(
        {
            **fields,
            "user_directive": {
                "kind": "REQUEST_SEARCH" if ask else "HANDOFF",
                "evidence_text": text,
            },
            "handoff_requested": not ask,
        }
    )
    run, _ = await turn(runtime, text)
    state = (await runtime.conversation("alice", "thread"))["state"]
    assert not run["counters"]["fallback"]
    if ask:
        assert state["pending_search"].get("waiting_for") == (None if ask == "discovery" else ask)
        assert run["result"]["text"] == fields["reply_text"]
        assert "research_job_id" not in run["result"]
    else:
        assert "pending_search" not in state
        assert run["result"]["research_job_id"] == run["id"]


async def test_model_can_continue_without_core_fields(runtime):
    start = "Mình muốn tìm, hỏi trước xem có cần chỗ để xe nhé."
    runtime.model = Script(
        {
            "reply_text": "Bạn muốn có chỗ để xe riêng không?",
            "questions": [{"kind": "CONTEXTUAL", "field": "amenities.parking"}],
            "question_fields": ["amenities.parking"],
            "user_directive": {"kind": "REQUEST_SEARCH", "evidence_text": start},
        }
    )
    first, _ = await turn(runtime, start)
    assert "research_job_id" not in first["result"]
    answer = "Không cần, xem tin luôn giúp mình."
    runtime.model = Script(
        {
            "reply_text": "Mình sẽ xem các lựa chọn.",
            "user_directive": {"kind": "CONTINUE_SEARCH", "evidence_text": answer},
            "elicitation_update": {"action": "SUFFICIENT", "stop_reason": "CORE_SUFFICIENT"},
        }
    )
    run, _ = await turn(runtime, answer)
    assert not run["counters"]["fallback"]
    assert run["result"]["research_job_id"] == run["id"]
    assert run["result"]["search_request_run_id"] == first["id"]
