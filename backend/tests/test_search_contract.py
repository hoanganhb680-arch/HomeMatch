"""The model may request a search without providing usable evidence."""

import pytest

from app.gemini_wire import GeminiReply, message_segments


@pytest.mark.parametrize(
    "first,review,evidence,expected",
    [
        ("WAIT_FOR_CLARIFICATION", "REQUEST_LISTINGS_NOW", "Look for a flat", None),
        ("WAIT_FOR_CLARIFICATION", "WAIT_FOR_CLARIFICATION", "old text", None),
        ("WAIT_FOR_CLARIFICATION", "WAIT_FOR_CLARIFICATION", "wait for my date", "REQUEST_SEARCH"),
        ("REQUEST_LISTINGS_NOW", "POSTPONE", "wait for my date", "DEFER_SEARCH"),
        ("REQUEST_LISTINGS_NOW", "WAIT_FOR_CLARIFICATION", "wait for my date", "REQUEST_SEARCH"),
    ],
)
async def test_repair_respects_the_current_message_and_cannot_escalate(
    first, review, evidence, expected
):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent

    text = "Look for a flat. Please wait for my date."
    turn = SimpleNamespace(
        counters={"model_decisions": 1, "search_trace": {}},
        message=SimpleNamespace(text=text),
        remaining=lambda: 8,
        state={},
    )

    async def decision(current, schema, instruction, data):
        assert data["current_message"] == text
        return schema(decision=review, evidence=evidence)

    model = SimpleNamespace(structured_decision=decision)
    reply = GeminiReply(search_decision=first, reply_text="Ok")
    revised = await LiveAgent.reconcile_search(model, turn, reply)
    directive = revised.envelope(message_segments(text)).user_directive
    assert (directive.kind if directive else None) == expected
    assert turn.counters["search_trace"] == {"review": review}


@pytest.mark.parametrize(
    "decision,quote,review",
    [
        ("WAIT_FOR_CLARIFICATION", None, True),
        ("REQUEST_LISTINGS_NOW", "Find options.", True),
        ("REQUEST_LISTINGS_NOW", "Find options. Use my profile.", False),
        ("KEEP_SEARCH_STATE", None, False),
    ],
)
def test_only_review_ambiguous_transitions(decision, quote, review):
    reply = GeminiReply(search_decision=decision, listing_request_quote=quote, reply_text="Ok")
    assert reply.needs_search_review("Find options. Use my profile.") is review


@pytest.mark.parametrize(
    "quote,reason",
    [
        (None, "MISSING"),
        ("outside this conversation", "UNBOUND"),
        ("Find listings.", "GROUNDED"),
    ],
)
def test_decision_trace_identifies_loss_without_recording_quotes(quote, reason):
    reply = GeminiReply(
        search_decision="WAIT_FOR_CLARIFICATION", listing_request_quote=quote, reply_text="ok"
    )
    trace = reply.search_trace(message_segments("Find listings. Wait until I answer."))
    assert trace == {"decision": "WAIT_FOR_CLARIFICATION", "evidence": reason, "questions": 0}


@pytest.mark.parametrize(
    "decision,kind",
    [
        ("WAIT_FOR_CLARIFICATION", "REQUEST_SEARCH"),
        ("REQUEST_LISTINGS_NOW", "HANDOFF"),
        ("CONTINUE", "CONTINUE_SEARCH"),
        ("POSTPONE", "DEFER_SEARCH"),
    ],
)
def test_whole_turn_reference_is_bound_by_server(decision, kind):
    segments = message_segments("First clause. Another constraint.")
    reply = GeminiReply(
        search_decision=decision, listing_request_quote={"turn": "CURRENT"}, reply_text="Ok"
    )
    directive = reply.envelope(segments).user_directive
    assert directive.kind == kind and directive.evidence_text == " ".join(segments)
    with pytest.raises(ValueError):
        GeminiReply(
            search_decision=decision, listing_request_quote={"turn": "PREVIOUS"}, reply_text="Ok"
        )
