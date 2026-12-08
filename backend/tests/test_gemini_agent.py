import json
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


@pytest.mark.parametrize("combined", [False, True])
async def test_native_gemini_round_trip_preserves_signature_and_grounds_stop(runtime, combined):
    requests = []
    source = (
        "Cho tất cả đợt thuê về sau, chỗ ở phải có nhà vệ sinh dùng riêng. "
        "Mình muốn để cuộc trao đổi lại đây."
    )
    patch = {
        "scope": "PERSISTENT",
        "expected_versions": {"current_search": 0, "persistent": 0},
        "operations": [
            {
                "op": "SET",
                "field": "amenities.private_bathroom",
                "value": True,
                "strength": "HARD",
                "evidence_text": "chỗ ở phải có nhà vệ sinh dùng riêng",
                "scope_evidence": "Cho tất cả đợt thuê về sau",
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
        write_schema = (
            functions["update_preferences"].get("parametersJsonSchema")
            or functions["update_preferences"]["parameters"]
        )
        assert list(write_schema["properties"]) == ["payload_json"]
        assert "amenities.private_bathroom" in json.dumps(payload["systemInstruction"])
        parts = []
        if len(requests) == 1:
            parts.append(
                {
                    "functionCall": {
                        "name": "update_preferences",
                        "args": {"payload_json": json.dumps(patch)},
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
    reply = GeminiReply(reply_text="Mình sẽ dừng.", directive="STOP_QUESTIONS", evidence_segment=3)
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
                                        "args": {"reply_text": reply_text},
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
    reply = GeminiReply(reply_text="Bạn tìm nhà ở đâu？")
    with pytest.raises(ValueError, match="reply_text"):
        reply.envelope(["Mình chỉ đang kể lại chuyện cũ."])


def test_gemini_keeps_the_structured_question_for_server_validation():
    reply = GeminiReply(
        reply_text="Bạn muốn đổi chủ đề? Mình hiểu rồi.",
        questions=[{"text": "Bạn muốn thuê ở khu nào？", "kind": "CORE", "field": "location.area"}],
    )
    envelope = reply.envelope(["Bây giờ mình muốn bắt đầu tìm nhà."])
    assert envelope.reply_text == "Mình hiểu rồi. Bạn muốn thuê ở khu nào?"
    assert envelope.question_fields == ["location.area"]


@pytest.mark.parametrize("during_call", [False, True])
async def test_native_gemini_drops_a_question_resolved_by_the_form(runtime, during_call):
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
    assert bool(context["state"]["pending_questions"]) == during_call
    if not during_call:
        assert context["effective_profile"]["items"]["location.area"]["value"] == "Phường Hoa Giấy"
    state = (await runtime.conversation("alice", "thread"))["state"]
    assert state["pending_questions"] == [] and state["mode"] == "ACTIVE"
