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
    assert bool(turn.counters.get("search_review_failed")) == (expected is None)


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


@pytest.mark.parametrize(
    "basis,component,saved,expected",
    [
        ("RENT_ONLY", "base payment", {}, "RENT_ONLY"),
        ("TOTAL_COST", "including bills", {}, "TOTAL_COST"),
        ("UNSPECIFIED", None, {}, None),
        ("RENT_ONLY", "not in this message", {}, None),
        ("RENT_ONLY", "base payment", {"budget.max": {"state": "KNOWN", "value": 9}}, None),
    ],
)
def test_cost_subject_before_amount_needs_current_evidence_and_no_existing_amount(
    basis, component, saved, expected
):
    from app.gemini_wire import GeminiTurnPatch, SearchReview

    text = f"Wait for my {component if expected else 'limit'} before looking."
    patch = GeminiTurnPatch(criteria=[])
    review = SearchReview(
        evidence=text,
        decision="WAIT_FOR_CLARIFICATION",
        budget={"component": component, "basis": basis},
    )
    updated = review.pending_basis(patch, text, saved)
    if expected:
        (item,) = updated.criteria
        assert (item.scope, item.field, item.value, item.evidence_text) == (
            "CURRENT_SEARCH",
            "budget.cost_scope",
            expected,
            component,
        )
    else:
        assert updated == patch


async def test_review_positions_address_only_the_proposed_defaults():
    from types import SimpleNamespace

    from app.chat_model import LiveAgent
    from app.gemini_wire import GeminiTurnPatch, SearchScopeReview

    visit = "This move I need a lift."
    later = "All future rentals must have parking."
    turn = SimpleNamespace(
        counters={},
        profile={"profile": {"items": {}}, "versions": {}},
        message=SimpleNamespace(text=visit + " " + later),
    )

    async def review(current, schema, instruction, data):
        if schema is GeminiTurnPatch:
            return schema.model_validate(
                {
                    "criteria": [
                        {
                            "field": "amenities.elevator",
                            "value": True,
                            "basis": "STATED",
                            "op": "SET",
                            "evidence_text": visit,
                        },
                        {
                            "field": "amenities.parking",
                            "value": True,
                            "basis": "STATED",
                            "op": "SET",
                            "evidence_text": later,
                            "scope": "PERSISTENT",
                            "scope_evidence": later,
                        },
                    ]
                }
            )
        assert schema is SearchScopeReview
        assert [(it["index"], it["field"]) for it in data["criteria"]] == [(0, "amenities.parking")]
        return schema(decisions=[{"index": 0, "scope": "PERSISTENT", "consent": later}])

    model = SimpleNamespace(structured_decision=review, residual_catalog="")
    patch = await LiveAgent.resolve_profile(model, turn, [])
    assert [(c.field, c.scope) for c in patch.criteria] == [
        ("amenities.elevator", "CURRENT_SEARCH"),
        ("amenities.parking", "PERSISTENT"),
    ]


@pytest.mark.parametrize("approved", [False, True])
async def test_info_and_launch_need_independent_delegation_even_with_current_reference(approved):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent

    question = "Would a larger apartment cost more?"
    task = "Send me the offers." if approved else "Save a preference."
    text = f"{task} {question}"
    reply = GeminiReply(
        search_decision="REQUEST_LISTINGS_NOW",
        listing_request_quote={"turn": "CURRENT"},
        information_answer={"question_quote": question, "explanation": "It depends."},
        reply_text="",
    )
    turn = SimpleNamespace(
        counters={"model_decisions": 1, "search_trace": {}},
        message=SimpleNamespace(text=text),
        remaining=lambda: 8,
        state={},
    )

    async def review(current, schema, instruction, data):
        return schema(
            decision="REQUEST_LISTINGS_NOW" if approved else "KEEP_SEARCH_STATE", evidence=task
        )

    result = await LiveAgent.reconcile_search(
        SimpleNamespace(structured_decision=review), turn, reply
    )
    assert result.envelope(message_segments(text)).handoff_requested is approved
    assert turn.counters["search_trace"]["review"] == result.search_decision


async def test_recover_wait_after_profile_reconciliation_within_last_decision():
    from types import SimpleNamespace

    from app.chat_model import LiveAgent

    text = "Find listings after I give you the total including bills."
    reply = GeminiReply(
        search_decision="WAIT_FOR_CLARIFICATION",
        reply_text="",
        questions=[{"kind": "CLARIFY", "field": "budget.max", "text": "Which amount?"}],
    )
    turn = SimpleNamespace(
        counters={"model_decisions": 2, "search_trace": {}},
        message=SimpleNamespace(text=text),
        remaining=lambda: 7,
        state={},
        profile={"profile": {"items": {}}},
    )

    async def review(current, schema, instruction, data):
        current.counters["model_decisions"] += 1
        return schema(
            decision="WAIT_FOR_CLARIFICATION",
            evidence=text,
            budget={"component": "including bills", "basis": "TOTAL_COST"},
        )

    model = SimpleNamespace(structured_decision=review)
    checked = await LiveAgent.reconcile_search(model, turn, reply)
    assert checked.envelope(message_segments(text)).user_directive.kind == "REQUEST_SEARCH"
    assert checked.preference_patch.criteria[0].value == "TOTAL_COST"
    assert turn.counters["model_decisions"] == 3
    rejected = await LiveAgent.reconcile_search(model, turn, reply)
    assert rejected.search_decision == "KEEP_SEARCH_STATE"
    assert turn.counters["model_decisions"] == 3


@pytest.mark.parametrize(
    "decision,launch", [("CONTINUE", True), ("WAIT_FOR_CLARIFICATION", False), ("POSTPONE", False)]
)
async def test_unrelated_followup_cannot_decide_when_a_pending_request_runs(
    monkeypatch, decision, launch
):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent
    from app.chat_research import resolve_search_turn

    text = "I will cycle."
    state = {"pending_search": {"request_run_id": "original", "waiting_for": "commute.mode"}}
    pending = {
        **state["pending_search"],
        "request_text": "Find a place after asking my travel mode.",
    }
    monkeypatch.setattr(
        "app.chat_model.pending_search_context", lambda *_: {"pending_search": pending}
    )
    turn = SimpleNamespace(
        counters={"model_decisions": 1, "search_trace": {}},
        state=state,
        message=SimpleNamespace(text=text),
        remaining=lambda: 7,
    )
    reply = GeminiReply(
        search_decision="CONTINUE",
        listing_request_quote={"turn": "CURRENT"},
        reply_text="",
        questions=[{"kind": "CORE", "field": "property_type", "text": "Apartment?"}],
    )

    async def review(current, schema, instruction, data):
        assert data["pending"] == pending and data["proposed_questions"] == ["Apartment?"]
        return schema(decision=decision, evidence=text)

    checked = await LiveAgent.reconcile_search(
        SimpleNamespace(structured_decision=review), turn, reply
    )
    envelope = checked.envelope(message_segments(text))
    _, after, origin = resolve_search_turn(state, envelope, {"profile": {"items": {}}}, "new")
    assert origin == ("original" if launch else None)
    assert bool(after) == (decision == "WAIT_FOR_CLARIFICATION")
    assert bool(envelope.questions) == (decision == "WAIT_FOR_CLARIFICATION")


@pytest.mark.parametrize("unconfirmed", [False, True])
def test_inconclusive_review_reports_no_start_and_disarms_an_older_wait(unconfirmed):
    from app.chat_completion import complete_turn
    from app.elicitation import fresh_state

    counters = {
        "search_trace": {"review": "UNAVAILABLE"},
        "search_review_failed": True,
        "envelope_errors": 0,
    }
    state = dict(fresh_state(), pending_search={"request_run_id": "old"})
    reply = GeminiReply(search_decision="KEEP_SEARCH_STATE", reply_text="All set.")
    reply = reply.without_search("Actually wait", unresolved=True)
    result = complete_turn(
        state=state,
        text="Actually wait",
        profile={"profile": {"items": {}}},
        reply=reply,
        receipts=[],
        counters=counters,
        unconfirmed_write=unconfirmed,
        run_id="next",
        answer_id="answer",
    )
    assert not result.search_origin and result.state["pending_search"]["interrupted"]
    assert "chưa bắt đầu tìm" in result.text.lower()
    assert not counters["search_trace"]["dispatch"] and "All set" not in result.text


@pytest.mark.parametrize("decision", ["POSTPONE", "CONTINUE", "REQUEST_LISTINGS_NOW"])
def test_out_of_turn_search_evidence_cannot_keep_an_earlier_wait_armed(decision):
    from app.chat_completion import complete_turn
    from app.elicitation import fresh_state

    state = dict(fresh_state(), pending_search={"request_run_id": "old"})
    current = "Another issue."
    proposal = GeminiReply(
        search_decision=decision, listing_request_quote="a different turn", reply_text=""
    )
    counters = {"search_trace": proposal.search_trace([current]), "envelope_errors": 0}
    result = complete_turn(
        state=state,
        text=current,
        profile={"profile": {"items": {}}},
        reply=proposal,
        receipts=[],
        counters=counters,
        unconfirmed_write=False,
        run_id="now",
        answer_id="answer",
    )
    assert not result.search_origin and result.state["pending_search"]["interrupted"]
    assert not state["pending_search"].get("interrupted")


def test_suppressed_followup_never_mutates_ledger_state_by_reference():
    from app.chat_research import resolve_search_turn

    pending = {"request_run_id": "first", "waiting_for": "budget.max"}
    before = dict(pending)
    proposal = GeminiReply(
        search_decision="CONTINUE", listing_request_quote="Updated", reply_text=""
    )
    _, after, origin = resolve_search_turn(
        {"pending_search": pending},
        proposal.envelope(["Updated"]),
        {},
        "second",
        question_proposed=True,
    )
    assert pending == before and after["interrupted"] and origin is None


@pytest.mark.parametrize("review", ["POSTPONE", "KEEP_SEARCH_STATE", "WAIT_FOR_CLARIFICATION"])
async def test_trial_with_a_correction_cannot_become_a_normal_or_delayed_search(review):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent

    text = "Try that alternative. Actually, can I just compare it?"
    proposal = GeminiReply(
        search_decision="REQUEST_LISTINGS_NOW",
        listing_request_quote="Try that alternative.",
        try_alternative=1,
        reply_text="",
    )
    proposal.authorize_trial("source", [{}], text)
    turn = SimpleNamespace(
        counters={"model_decisions": 1, "search_trace": {}},
        state={},
        message=SimpleNamespace(text=text),
        remaining=lambda: 6,
    )

    async def decide(current, schema, instruction, data):
        assert data["current_message"] == text
        return schema(decision=review, evidence="can I just compare it?")

    reply = await LiveAgent.reconcile_search(
        SimpleNamespace(structured_decision=decide), turn, proposal
    )
    assert not reply.requests_search
    assert not reply.envelope(message_segments(text)).handoff_requested
