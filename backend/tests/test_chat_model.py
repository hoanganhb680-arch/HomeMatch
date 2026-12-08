import json

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from test_chat import turn

from app.chat_model import LiveAgent
from app.elicitation import Envelope
from app.settings import Settings

pytest_plugins = ["test_chat"]


def assert_provider_contract(node):
    if isinstance(node, list):
        for child in node:
            assert_provider_contract(child)
    elif isinstance(node, dict):
        assert "default" not in node
        if "properties" in node:
            assert set(node["required"]) == set(node["properties"])
            assert node["additionalProperties"] is False
        for child in node.values():
            assert_provider_contract(child)


@pytest.mark.parametrize("strategy", ["provider", "tool"])
@pytest.mark.parametrize("strength", ["HARD", "SOFT", None])
async def test_live_graph_offline_actual_openai_sdk_requests(runtime, strategy, strength):
    """Exercise the installed adapter via a synthetic HTTP provider. No external account."""
    requests = []

    async def respond(request):
        payload = json.loads(request.content)
        requests.append(payload)
        if strategy == "provider":
            assert_provider_contract(payload["response_format"]["json_schema"]["schema"])
        schema = {t["function"]["name"] for t in payload["tools"]}
        if len(requests) == 1:
            tool = {
                "name": "update_preferences",
                "arguments": json.dumps(
                    {
                        "scope": "CURRENT_SEARCH",
                        "expected_versions": {"current_search": 0, "persistent": 0},
                        "operations": [
                            {
                                "field": "budget.max",
                                "op": "SET",
                                "value": 4000000,
                                "strength": strength,
                                "evidence_text": "Tối đa 4 triệu",
                            }
                        ],
                    }
                ),
            }
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [{"id": "call1", "type": "function", "function": tool}],
            }
        else:
            envelope = Envelope(
                reply_text="Mức ngân sách này có thể được điều chỉnh khi cần."
            ).model_dump_json()
            if strategy == "provider":
                assert payload["response_format"]["type"] == "json_schema"
                message = {"role": "assistant", "content": envelope}
            else:
                assert "Envelope" in schema
                message = {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "final",
                            "type": "function",
                            "function": {"name": "Envelope", "arguments": envelope},
                        }
                    ],
                }
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-fixture",
                "object": "chat.completion",
                "created": 1,
                "model": "fixture",
                "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 5, "total_tokens": 17},
            },
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(respond), event_hooks={"request": [LiveAgent.http_attempt]}
    ) as http:
        runtime.model = LiveAgent(
            Settings(openai_strategy=strategy), InMemorySaver(), http, api_key="fixture"
        )
        run, _events = await turn(runtime, "Tối đa 4 triệu")
    assert run["status"] == "COMPLETED" and run["result"]["receipts"]
    assert run["result"]["receipts"][0]["committed_changes"][0]["new"]["strength"] == strength
    assert (
        len(requests)
        == run["counters"]["model_http_attempts"]
        == run["counters"]["model_decisions"]
        == 2
    )
    assert run["counters"]["input_tokens"] == 24
    assert requests[0]["parallel_tool_calls"] is False
    assert "principal" not in str(requests[0]["tools"])


@pytest.mark.parametrize(
    ("user_text", "request_recall"),
    [
        ("Hôm trước mình nói tới vật nuôi nào nhỉ?", True),
        ("Bạn mình từng thuê ở đó, còn mình chỉ muốn nói về ngân sách hiện tại.", False),
    ],
)
async def test_memory_uses_model_tool_decision_instead_of_words(runtime, user_text, request_recall):
    from app.db import Privacy

    with runtime.sessions.begin() as db:
        db.add(Privacy(owner_id="alice", memory_enabled=True, consent_revision=7))
    calls = []
    requests = []

    async def recall(owner, thread_id, text, *, accepted_revision):
        calls.append((owner, thread_id, text, accepted_revision))
        return ["Mèo"]

    async def respond(request):
        payload = json.loads(request.content)
        requests.append(payload)
        if request_recall and len(requests) == 1:
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "recall",
                        "type": "function",
                        "function": {
                            "name": "get_preferences",
                            "arguments": json.dumps({"scope": "EFFECTIVE", "recall_context": True}),
                        },
                    }
                ],
            }
        else:
            if request_recall:
                tool_context = next(
                    m["content"] for m in payload["messages"] if m["role"] == "tool"
                )
                assert "Mèo" in tool_context
            message = {
                "role": "assistant",
                "content": Envelope(reply_text="Mình hiểu.").model_dump_json(),
            }
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-recall",
                "object": "chat.completion",
                "created": 1,
                "model": "fixture",
                "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
            },
        )

    runtime.memory.retrieve = recall
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        runtime.model = LiveAgent(Settings(), InMemorySaver(), http, api_key="fixture")
        run, _ = await turn(runtime, user_text)
    assert run["status"] == "COMPLETED"
    assert calls == ([("alice", "thread", user_text, 7)] if request_recall else [])
    assert run["counters"]["logical_tool_calls"] == int(request_recall)
