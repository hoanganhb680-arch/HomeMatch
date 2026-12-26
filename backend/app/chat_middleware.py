"""Context, model-call budget and staged MCP operations for one preference turn."""

import asyncio
import json
from contextvars import ContextVar
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from google.genai.errors import ServerError
from langchain.agents.middleware import wrap_tool_call
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import StructuredTool
from openai import APIConnectionError, InternalServerError, RateLimitError
from sqlalchemy import or_, select

from .chat import BudgetExceeded
from .db import Message
from .domain import open_conditions
from .elicitation import control, current_dialogue_state, eligible
from .mcp_tools import ReadInput, UpdateInput

active_turn = ContextVar("homematch_active_turn")


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def profile_data(profile):
    return {
        "versions": profile["versions"],
        "items": {
            k: {
                s: v[s]
                for s in ("state", "value", "strength", "scope", "option_order", "cost_scope")
                if s in v
            }
            for k, v in profile["profile"]["items"].items()
        },
        "unresolved_notes": open_conditions(profile["profile"]),
    }


def pending_search_context(turn, state):
    """Attach the renter's original request and the assistant's question from this thread."""
    pending = state.get("pending_search")
    if not pending or pending.get("interrupted"):
        return state
    question_id = next(
        (
            question["message_id"]
            for question in state["pending_questions"]
            if question.get("field") == pending.get("waiting_for")
        ),
        None,
    )
    with turn.runtime.sessions() as db:
        messages = db.execute(
            select(Message.role, Message.text).where(
                Message.thread_id == turn.thread.id,
                Message.run_id != turn.run_id,
                or_(
                    (Message.role == "user") & (Message.run_id == pending["request_run_id"]),
                    (Message.role == "assistant") & (Message.id == question_id),
                ),
            )
        )
        context = {
            "request_text" if role == "user" else "question_text": text[:1200]
            for role, text in messages
        }
    return {**state, "pending_search": {**pending, **context}}


async def apply_chat_proposal(turn, batches):
    """Apply a validated chat proposal through MCP after the model completes the turn."""
    versions = turn.proposal_versions or turn.model_profile_versions
    for batch in batches:
        result = await turn.tool("update_preferences", {**batch, "expected_versions": versions})
        if result["status"] not in {"SUCCESS", "NO_CHANGE"}:
            break
        # Each scope checks both versions. A concurrent edit still conflicts.
        versions = result["versions"]


class AgentReadInput(ReadInput):
    recall_context: bool = False


async def read(**kwargs):
    recall = kwargs.pop("recall_context", False)
    result = await active_turn.get().tool("get_preferences", kwargs)
    if "profile" not in result:
        return packed(result)
    data = profile_data(result)
    if recall:
        data["memory_facts_untrusted"] = await active_turn.get().recall()
    return packed(data)


async def update(**kwargs):
    turn = active_turn.get()
    if turn.proposal_versions is not None and turn.proposal_versions != turn.model_profile_versions:
        turn.unconfirmed_writes.add(None)
        return packed({"status": "VERSION_CONFLICT"})
    versions = UpdateInput.model_validate(kwargs).expected_versions.model_dump()
    if versions != turn.model_profile_versions or kwargs["scope"] in turn.openai_proposal:
        turn.unconfirmed_writes.add(None)
        return packed({"status": "INVALID_INPUT", "detail": "Conflicting proposal."})
    turn.openai_proposal[kwargs["scope"]] = {
        key: value for key, value in kwargs.items() if key != "expected_versions"
    }
    turn.proposal_versions = turn.model_profile_versions
    return packed({"status": "PROPOSED"})


def agent_tools(gemini: bool) -> list[StructuredTool]:
    tools = [
        StructuredTool.from_function(
            coroutine=read,
            name="get_preferences",
            args_schema=AgentReadInput,
            description="Read the authenticated profile and optionally recall authorized conversation context.",
        ),
    ]
    if not gemini:
        tools.append(
            StructuredTool.from_function(
                coroutine=update,
                name="update_preferences",
                args_schema=UpdateInput,
                description="Propose changes for this turn. PROPOSED means staged only. The runtime applies them after the final reply. Quote evidence and explicit scope_evidence for persistent changes.",
            )
        )
    return tools


@wrap_tool_call
async def record_tool_rejection(request, handler):
    response = await handler(request)
    if (
        request.tool_call["name"] == "update_preferences"
        and isinstance(response, ToolMessage)
        and response.status == "error"
    ):
        active_turn.get().unconfirmed_writes.add(None)
    return response


def _with_profile(request, turn, gemini: bool):
    state = current_dialogue_state(turn.profile, control(turn.state, turn.message.text))
    resumed = dict(state, mode="ACTIVE", consecutive_question_turns=0)
    context = {
        "effective_profile": profile_data(turn.profile),
        "state": pending_search_context(turn, state),
        "eligible_question_fields": sorted(eligible(turn.profile, state, include_defaults=False)),
        "eligible_question_fields_if_resumed": sorted(eligible(turn.profile, resumed)),
        "memory_consent_on_this_turn": turn.memory_consent_revision is not None,
        "memory_facts": turn.memory_facts,
        "calendar": {
            "today": datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date().isoformat(),
            "timezone": "Asia/Ho_Chi_Minh",
        },
    }
    if (
        gemini
        and context["eligible_question_fields_if_resumed"] == context["eligible_question_fields"]
    ):
        del context["eligible_question_fields_if_resumed"]
    if gemini and getattr(turn, "trial_options", None):
        context["available_trials"] = turn.trial_options
    # Inject untrusted context as a data message only. The checkpoint stores the short
    # dialogue and paired tool exchanges, not an extra copy of long-term memory.
    messages = list(request.messages)
    current_index = next(i for i, m in enumerate(messages) if m.id == turn.message.id)
    messages.insert(
        current_index,
        HumanMessage(content="Dữ liệu tham khảo của hệ thống: " + packed(context)),
    )
    return request.override(
        messages=messages,
        model_settings=request.model_settings
        if gemini
        else dict(request.model_settings, parallel_tool_calls=False),
    )


async def _call_with_retry(turn, handler, req):
    for attempt in range(2):
        try:
            async with asyncio.timeout(turn.remaining()):
                return await handler(req)
        except (
            APIConnectionError,
            RateLimitError,
            InternalServerError,
            ServerError,
            httpx.TransportError,
        ):
            if (
                attempt
                or turn.counters["model_transport_retries"]
                or turn.counters.get("model_cooldown")
            ):
                raise
            # One runtime-owned retry, with room for an actual call before the turn closes.
            if turn.remaining() < 2.5:
                raise
            turn.counters["model_transport_retries"] += 1
            await asyncio.sleep(0.25)


def count_tokens(turn, message):
    usage = message.usage_metadata or {}
    for key in ("input_tokens", "output_tokens"):
        turn.counters[key] += usage.get(key, 0)


def _observe_message(turn, msg, gemini: bool):
    if gemini:
        reason = msg.response_metadata.get("finish_reason")
        if reason in {
            "STOP",
            "MAX_TOKENS",
            "MALFORMED_FUNCTION_CALL",
            "SAFETY",
            "UNEXPECTED_TOOL_CALL",
        }:
            turn.counters["model_finish_reason"] = reason
    count_tokens(turn, msg)
    if any(call.get("name") == "update_preferences" for call in msg.invalid_tool_calls):
        turn.unconfirmed_writes.add(None)
    calls = msg.tool_calls
    names = [call["name"] for call in calls]
    if names.count("update_preferences") > 1:
        raise BudgetExceeded("parallel writes are not allowed")
    if gemini and "get_preferences" in names and len(names) > 1:
        raise BudgetExceeded("a context read must finish before the next decision")


async def guarded_call(request, handler, *, gemini: bool):
    turn = active_turn.get()
    turn.decision()
    turn.model_profile_versions = dict(turn.profile["versions"])
    response = await _call_with_retry(turn, handler, _with_profile(request, turn, gemini))
    for message in response.result:
        if isinstance(message, AIMessage):
            _observe_message(turn, message, gemini)
    return response
