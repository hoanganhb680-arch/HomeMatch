"""Gemini tool schemas. The service still validates the canonical F01 types."""

import re
import unicodedata
from contextlib import suppress
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, ValidationError, model_validator

from .domain import (
    BUDGET_AMOUNTS,
    COST_SCOPE,
    FIELD_POLICIES,
    HOUSING_TYPES,
    ExactText,
    Operation,
    Scope,
    Strength,
    UnresolvedNote,
    contains_quote,
)
from .elicitation import Envelope, QuestionDirective, Update, UserDirective
from .gemini_schema import (
    BASIS_DESCRIPTION,
    GEMINI_INSTRUCTIONS,  # noqa: F401
    PREFERENCE_RULES,  # noqa: F401
    QUESTION_MARKS,
    SCOPE_QUOTE,
    SEARCH_DIRECTIVES,
    PreferenceBasis,
    gemini_generation_schema,  # noqa: F401
    message_segments,
)


class GeminiObject(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CurrentRequest(GeminiObject):
    """Resolve against the authenticated current message, never the dialogue history."""

    turn: Literal["CURRENT"]
    instruction: str = ""
    adopted_edit: str = ""

    def covers_edit(self, sentence: str, evidence: str) -> bool:
        # Statement-level evidence accounts for the context around a shorter
        # field quote. It cannot authorize a new field or repair a missing quote.
        statement = self.adopted_edit or evidence
        return (
            statement.rstrip(".!。！") == sentence.rstrip(".!。！")
            and contains_quote(sentence, statement)
            and contains_quote(sentence, evidence)
        )


class GeminiFieldQuestion(GeminiObject):
    text: str = Field(min_length=1)
    kind: Literal["CORE", "CLARIFY", "CONTEXTUAL"]
    field: str = Field(json_schema_extra={"enum": list(FIELD_POLICIES)})
    proposed_value: str | None = None
    expense: "BudgetEvidence | None" = Field(
        default=None,
        exclude=True,
        description="For a pending budget amount only. Quote the expense the renter explicitly "
        "wants to cap in this message. Do not use your own question as evidence.",
    )

    @model_validator(mode="after")
    def require_catalog_field(self):
        if self.field not in FIELD_POLICIES:
            raise ValueError("unknown question field")
        return self


class GeminiDiscoveryQuestion(GeminiObject):
    text: str = Field(min_length=1)
    kind: Literal["DISCOVERY"]
    field: None = None
    proposed_value: None = None


GeminiQuestion = GeminiFieldQuestion | GeminiDiscoveryQuestion


class GeminiCatalogCriterion(Operation):
    """A representable preference, with the same types and validators as a form edit."""

    basis: PreferenceBasis = Field(description=BASIS_DESCRIPTION)
    evidence_text: ExactText
    scope: Scope = Scope.CURRENT_SEARCH
    scope_evidence: ExactText | None = Field(default=None, description=SCOPE_QUOTE)
    location_relation: ExactText | None = Field(
        default=None,
        description="Only for location.anchor SET. Quote the requested proximity or commute "
        "relation from evidence_text, excluding the place name. Omit for unrelated fields.",
    )

    def grounded_anchor(self, state):
        if self.field != "location.anchor" or self.op != "SET":
            return True
        if any(q.get("field") == self.field for q in state.get("pending_questions", [])):
            return True
        phrase = self.location_relation
        return (
            bool(phrase)
            and contains_quote(self.evidence_text, phrase)
            and not contains_quote(self.value, phrase)
            and not contains_quote(phrase, self.value)
        )

    @model_validator(mode="before")
    @classmethod
    def normalize_operation(cls, data):
        # A decimal-digit JSON string represents the same integer on the provider wire.
        # Unit-bearing text remains invalid and all canonical range checks still apply.
        if isinstance(data, dict) and isinstance(data.get("field"), str):
            field = FIELD_POLICIES.get(data["field"])
            value = data.get("value")
            if (
                field
                and field.kind == "integer"
                and isinstance(value, str)
                and re.fullmatch(r"[0-9]+", value)
            ):
                data = {**data, "value": int(value)}
        return super().normalize_operation(data)


class GeminiResidualCriterion(GeminiObject):
    """A condition whose full meaning would be lost by turning it into a catalog operation."""

    field: Literal["CONDITIONAL_RELATION", "OUTSIDE_CATALOG"] = Field(
        description="Use only for a dependency between conditions or a requirement absent from the catalog."
    )
    evidence_text: ExactText = Field(
        description="One contiguous verbatim span containing the whole condition. Never "
        "reorder or append a separate consent clause. Quote consent in scope_evidence."
    )
    basis: PreferenceBasis = Field(description=BASIS_DESCRIPTION)
    scope: Scope = Scope.CURRENT_SEARCH
    scope_evidence: ExactText | None = Field(default=None, description=SCOPE_QUOTE)
    op: Literal["SET"] = Field(default="SET", json_schema_extra={"deprecated": True})
    strength: Strength | None = Field(
        default=None,
        description="How strongly the renter requires the whole condition; omit when unstated.",
    )

    def needs_grant_review(self, message: str) -> bool:
        # An omitted grant can be checked independently alongside the meaning
        # of this note. Never repair a supplied but invalid or stale quote.
        return (
            self.basis == "STATED"
            and self.scope == Scope.PERSISTENT
            and self.scope_evidence is None
            and contains_quote(message, self.evidence_text)
        )


class HousingChoice(GeminiObject):
    """An explicit choice of housing category in the renter's current message."""

    detail: ExactText = Field(
        description="Quote the distinguishing words for this category verbatim. "
        "A generic noun for accommodation or an action like renting is not a qualifier."
    )
    option: str = Field(json_schema_extra={"enum": list(FIELD_POLICIES["property_type"].options)})


class RentalContext(GeminiObject):
    noun: str = Field(
        description="Bare generic head noun for accommodation without modifiers. "
        "Empty string when absent or only a specific category is named."
    )
    action: str = Field(description="The verb for the rental transaction alone, or empty string.")


class HousingEvidence(GeminiObject):
    rental_context: RentalContext = Field(default_factory=lambda: RentalContext(noun="", action=""))
    # Older checkpoints remain readable. The generation schema requires an explicit list.
    housing_choices: list[HousingChoice] = Field(
        default_factory=list,
        description="[] unless the renter specifically selected a housing category. "
        "For ranked or equal alternatives identify each selected type separately. "
        "ROOM means a specific boarding room, HOUSE means an entire house.",
    )


class GeminiTurnPatch(HousingEvidence):
    """All adopted changes to the saved rental profile. Use an empty list for unchanged preferences."""

    criteria: list[GeminiCatalogCriterion | GeminiResidualCriterion] = Field(
        max_length=76,
        description=(
            "One clause can yield several entries. Represent an amount and its explicit cost basis as separate catalog criteria. "
            "Use a residual choice only if no single catalog value can preserve the meaning."
        ),
    )

    def align_source_sentences(self, message: str):
        """Restore only sentence-initial case, never infer a missing grant."""
        sentences = [part.rstrip(".。") for part in message_segments(message)]
        criteria = list(self.criteria)
        for index, item in enumerate(criteria):
            if not (
                isinstance(item, GeminiCatalogCriterion)
                and item.basis == "STATED"
                and item.op == "SET"
                and item.scope == "PERSISTENT"
                and item.scope_evidence
            ):
                continue
            quote = item.evidence_text.rstrip(".。")
            grant = item.scope_evidence.rstrip(".。")
            if not quote or not grant or quote[1:] != grant[1:]:
                continue
            matches = [
                s
                for s in sentences
                if s and s[1:] == quote[1:] and s[0].lower() == quote[0].lower()
            ]
            if len(matches) != 1:
                continue
            source = matches[0]
            if (
                not source[0].isupper()
                or any(mark in source for mark in "?？")
                or grant[0] not in (source[0], source[0].lower())
                or quote[0] not in (source[0], source[0].lower())
                or not contains_quote(message, source)
            ):
                continue
            updates = {
                name: source[0] + span[1:]
                for name, span in (
                    ("evidence_text", item.evidence_text),
                    ("scope_evidence", item.scope_evidence),
                )
            }
            if all(contains_quote(message, span) for span in updates.values()):
                criteria[index] = item.model_copy(update=updates)
        return self.model_copy(update={"criteria": criteria}) if criteria != self.criteria else self

    def category_evidence(self, message: str):
        def normalized(span):
            return " ".join(unicodedata.normalize("NFC", span).casefold().split())

        def tokens(span):
            return set(re.findall(r"\w+", normalized(span)))

        generic = set()
        for span in (self.rental_context.noun, self.rental_context.action):
            if contains_quote(message, span):
                generic.update(tokens(span))
        # The extracted head noun may include the category. Only align the
        # model's verbatim detail, never infer an option from the whole message.
        result = []
        for choice in self.housing_choices:
            detail = " ".join(unicodedata.normalize("NFC", choice.detail).split())
            labels = {
                code: match.group()
                for code, label in HOUSING_TYPES.items()
                if (match := re.search(rf"(?<!\w){re.escape(label)}(?!\w)", detail, re.IGNORECASE))
            }
            if labels:
                if set(labels) == {choice.option} and contains_quote(message, choice.detail):
                    if contains_quote(self.rental_context.noun, choice.detail):
                        choice = choice.model_copy(update={"detail": labels[choice.option]})
                    result.append(choice)
            elif tokens(choice.detail) - generic:
                result.append(choice)
        return result

    def complete_housing(self, message: str):
        """Reconcile a separate selection with the unfiltered proposal."""
        evidence = self.category_evidence(message)
        # A single adopted catalog choice can share a stated clause with
        # another field. Never infer ranking, strength or a persistent grant.
        if (
            len(self.housing_choices) == len(evidence) == 1
            and self.criteria
            and all(
                isinstance(c, GeminiCatalogCriterion)
                and c.field != "property_type"
                and c.scope == "CURRENT_SEARCH"
                and c.basis == "STATED"
                for c in self.criteria
            )
        ):
            choice = evidence[0]
            label = HOUSING_TYPES.get(choice.option)
            if (
                label
                and choice.detail.casefold() == label.casefold()
                and any(
                    c.op == "SET"
                    and contains_quote(message, c.evidence_text)
                    and contains_quote(c.evidence_text, choice.detail)
                    for c in self.criteria
                )
            ):
                category = GeminiCatalogCriterion(
                    op="SET",
                    field="property_type",
                    value=[choice.option],
                    evidence_text=choice.detail,
                    basis="STATED",
                    scope="CURRENT_SEARCH",
                )
                return self.model_copy(update={"criteria": [*self.criteria, category]})
        return self

    def ground_housing(self, message: str):
        """An ordinary rental request alone must not narrow the set of listings."""
        evidence = self.category_evidence(message)

        def supported(item):
            if item.field != "property_type" or item.op != "SET":
                return True
            choices = {
                choice.option
                for choice in evidence
                if contains_quote(message, choice.detail)
                and contains_quote(item.evidence_text, choice.detail)
            }
            # Dropping just one unsupported alternative would tighten the constraint.
            return set(item.value) <= choices

        return self.model_copy(update={"criteria": [c for c in self.criteria if supported(c)]})

    def without_inherited_copies(self, message: str):
        """A fragment of a default grant alone cannot justify a local override."""
        defaults = [
            item
            for item in self.criteria
            if isinstance(item, GeminiCatalogCriterion)
            and item.basis == "STATED"
            and item.scope == "PERSISTENT"
            and item.op == "SET"
            and item.scope_evidence
        ]
        if not defaults:
            return self

        def inherited(item):
            if not isinstance(item, GeminiCatalogCriterion) or item.scope != "CURRENT_SEARCH":
                return False
            if item.op != "SET" or item.basis != "STATED" or item.scope_evidence:
                return False
            quote = item.evidence_text
            if message.count(quote) != 1:
                return False
            return any(
                item.field == default.field
                and item.value == default.value
                and item.strength == default.strength
                and item.option_order == default.option_order
                and quote in default.evidence_text
                and quote != default.scope_evidence
                and quote in default.scope_evidence
                for default in defaults
            )

        return self.model_copy(update={"criteria": [c for c in self.criteria if not inherited(c)]})

    def contains_exploration(self):
        return any(item.basis == "EXPLORATORY" for item in self.criteria)

    def stated_batches(self) -> list[dict]:
        groups = {}
        # An unresolved dependency cannot also be the sole evidence for a flat
        # constraint. Keep independent statements and the other scope intact.
        conditions = {
            (item.scope, " ".join(item.evidence_text.split()))
            for item in self.criteria
            if item.basis == "STATED" and isinstance(item, GeminiResidualCriterion)
        }
        for item in self.criteria:
            if item.basis != "STATED":
                continue
            if (
                isinstance(item, GeminiCatalogCriterion)
                and (item.scope, " ".join(item.evidence_text.split())) in conditions
            ):
                continue
            batch = groups.setdefault(
                item.scope, {"scope": item.scope.value, "operations": [], "unresolved_notes": []}
            )
            if isinstance(item, GeminiCatalogCriterion):
                operation = item.model_dump(
                    mode="json", exclude={"basis", "scope", "location_relation"}, exclude_none=True
                )
                batch["operations"].append(operation)
            else:
                note = UnresolvedNote(
                    text=item.evidence_text,
                    strength=item.strength,
                    evidence_text=item.evidence_text,
                    scope_evidence=item.scope_evidence,
                )
                batch["unresolved_notes"].append(note.model_dump(exclude_none=True))
        # Resolve the current-search base before a persistent update changes inheritance.
        return [
            groups[scope] for scope in (Scope.CURRENT_SEARCH, Scope.PERSISTENT) if scope in groups
        ]


class BudgetRecheck(GeminiObject):
    """Independently identify one adopted monthly amount and the expense it limits."""

    field: Literal["budget.max", "budget.target"] | None = Field(
        description="Null for uncertainty about the adopted price or its scope."
    )
    amount: int | None = Field(strict=True, description="Exact absolute amount in VND.")
    quote: ExactText | None = Field(description="Verbatim clause including amount and unit.")
    basis: Literal["RENT_ONLY", "TOTAL_COST", "UNSPECIFIED", "UNCERTAIN"] = Field(
        description="One subject for the entire limit. Included rent within a combined bill is TOTAL_COST. A generic budget is UNSPECIFIED."
    )
    subject: ExactText | None = Field(
        description="Shortest exact phrase identifying the expense or generic budget in quote. Exclude amount and period. Null if absent."
    )

    @property
    def component(self):
        return self.subject if self.basis in {"RENT_ONLY", "TOTAL_COST"} else None

    @property
    def general_budget(self):
        return self.subject if self.basis == "UNSPECIFIED" else None


class BudgetEvidence(GeminiObject):
    """Identify the expense explicitly named by the renter. No authority to edit a profile."""

    component: ExactText | None = Field(
        description="Shortest verbatim phrase naming what is included or excluded, without amount or period. Null if no expense is specified."
    )
    basis: Literal["UNSPECIFIED", "RENT_ONLY", "TOTAL_COST"]

    def pending_basis(self, patch, message, items):
        # A standalone expense must not rebind an existing price or override an edit.
        fields = BUDGET_AMOUNTS | {COST_SCOPE}
        if fields.intersection(items) or any(item.field in fields for item in patch.criteria):
            return patch
        return self.supplement(patch, message, [message], None)

    def supplement(
        self,
        patch: GeminiTurnPatch,
        message: str,
        excerpts: list[str],
        parent: GeminiCatalogCriterion | None,
    ):
        # A copied amount is not independent evidence for what it covers.
        if (
            self.basis == "UNSPECIFIED"
            or not self.component
            or not contains_quote(message, self.component)
            or not all(
                contains_quote(span, self.component) and not contains_quote(self.component, span)
                for span in excerpts
            )
        ):
            return patch
        basis = GeminiCatalogCriterion(
            op="SET",
            field="budget.cost_scope",
            value=self.basis,
            evidence_text=self.component,
            scope=parent.scope if parent else Scope.CURRENT_SEARCH,
            scope_evidence=parent.scope_evidence if parent else None,
            basis="STATED",
        )
        return patch.model_copy(update={"criteria": [*patch.criteria, basis]})


class SearchReview(GeminiObject):
    """Review delegation and any explicit cost subject. The runtime validates all evidence."""

    decision: Literal[
        "WAIT_FOR_CLARIFICATION",
        "POSTPONE",
        "CONTINUE",
        "REQUEST_LISTINGS_NOW",
        "KEEP_SEARCH_STATE",
    ]
    evidence: str = Field(
        description="Verbatim current message phrase supporting this decision. Empty if none."
    )
    budget: BudgetEvidence | None = Field(
        default=None,
        description="Only when waiting for a price, give the expense named by the renter. Never infer it from the rental context.",
    )

    def pending_basis(self, patch, message, items):
        if not self.budget or self.decision != "WAIT_FOR_CLARIFICATION":
            return patch
        return self.budget.pending_basis(patch, message, items)


class SearchBudgetReview(SearchReview):
    """Check search timing and the price clause independently in one decision."""

    price_check: BudgetRecheck


class ClauseDecision(GeminiObject):
    index: int = Field(ge=0)
    role: Literal["ADOPTED", "POSTPONE", "HYPOTHETICAL", "UNSURE"]


class DeferredEditReview(GeminiObject):
    """Independently verify one numeric edit and account for every sentence."""

    clauses: list[ClauseDecision]
    field: str
    value: int | float
    quote: str
    scope: Scope

    def confirms(self, parts, item):
        labels = {row.index: row.role for row in self.clauses}
        if (
            len(self.clauses) != len(parts)
            or set(labels) != set(range(len(parts)))
            or "UNSURE" in labels.values()
            or list(labels.values()).count("ADOPTED") != 1
            or list(labels.values()).count("POSTPONE") != 1
        ):
            return False
        adopted = next(parts[i] for i, label in labels.items() if label == "ADOPTED")
        return (
            self.field == item.field
            and self.value == item.value
            and self.scope == item.scope
            and self.quote == adopted
            and contains_quote(adopted, item.evidence_text)
            and not any(mark in adopted for mark in "?？")
        )


class PendingAnswerReview(SearchReview):
    """Check every original renter condition against the reply before resuming."""

    all_conditions_met: bool
    request_quote: str = Field(
        description="Copy the entire original pending.request_text verbatim."
    )


class ScopeDecision(GeminiObject):
    index: int = Field(ge=0)
    scope: Scope
    consent: ExactText | None = None
    consent_index: int | None = Field(default=None, ge=0, strict=True)

    def evidence(self, criterion, *, candidates: bool):
        if self.consent_index is None:
            return self.consent
        if (
            not candidates
            or self.consent is not None
            or self.consent_index != self.index
            or self.scope != Scope.PERSISTENT
            or criterion.scope != Scope.PERSISTENT
        ):
            raise ValueError("Unbound scope reference")
        return criterion.scope_evidence


class SearchScopeReview(GeminiObject):
    """Identify explicit consent for future searches separately from the values being changed."""

    decisions: list[ScopeDecision]

    def apply(self, patch: GeminiTurnPatch, message: str, expected: set[int], *, candidates=False):
        by_index = {item.index: item for item in self.decisions}
        if set(by_index) != expected or len(by_index) != len(self.decisions):
            raise ValueError("Incomplete scope review")
        criteria = list(patch.criteria)
        for i, decision in by_index.items():
            consent = decision.evidence(criteria[i], candidates=candidates)
            if decision.scope == Scope.PERSISTENT:
                if not contains_quote(message, consent):
                    raise ValueError("Missing scope consent")
            elif consent:
                raise ValueError("Inconsistent scope review")
            criteria[i] = criteria[i].model_copy(
                update={
                    "scope": decision.scope,
                    "scope_evidence": consent,
                }
            )
        return patch.model_copy(update={"criteria": criteria})


class ScopeAmountReview(SearchScopeReview):
    """Verify proposed grants and independently extract disputed budget fields."""

    amounts: GeminiTurnPatch


class ScopedProfileReview(GeminiTurnPatch):
    """Extract adopted edits and check the future-use grants separately by criterion index."""

    scopes: SearchScopeReview

    def checked(self, message: str):
        positions = {i for i, c in enumerate(self.criteria) if c.scope == Scope.PERSISTENT}
        return self.scopes.apply(self, message, positions)


class ResidualDecision(GeminiObject):
    index: int = Field(ge=0)
    disposition: Literal["MAP", "KEEP", "UNCERTAIN"]
    operation: Operation | None = None

    @model_validator(mode="after")
    def check_operation(self):
        if (self.disposition == "MAP") != (self.operation is not None):
            raise ValueError("Only MAP carries a catalog operation")
        return self


class ResolveResiduals(GeminiObject):
    """Return a decision for every proposed note. Preserve conditional meaning."""

    decisions: list[ResidualDecision]


class SearchResidualReview(SearchReview):
    """Check search timing and representation of independent conditions separately."""

    residuals: ResolveResiduals


class ResolveScopedResiduals(ResolveResiduals):
    """Classify notes and separately check each proposed long-term grant."""

    scopes: SearchScopeReview


class InformationalAnswer(GeminiObject):
    question_quote: str = Field(min_length=1, max_length=800)
    explanation: str = Field(
        min_length=1,
        max_length=1200,
        description="Answer the quoted informational question only. Do not report saved preferences or ask a follow-up.",
    )


class GeminiReply(HousingEvidence):
    """Reconcile the current message with the saved profile, decide whether to search, then reply."""

    preference_patch: GeminiTurnPatch | None = Field(
        default=None,
        description="Apply every new or changed preference in the current message before deciding to search. Include option_order for ranked alternatives. Null only when the saved profile needs no edits.",
    )
    search_decision: Literal[
        "KEEP_SEARCH_STATE",
        "WAIT_FOR_CLARIFICATION",
        "REQUEST_LISTINGS_NOW",
        "CONTINUE",
        "POSTPONE",
    ] = Field(
        description=(
            "REQUEST_LISTINGS_NOW for actual options now, including questions. Missing fields "
            "never block a broad search. WAIT_FOR_CLARIFICATION only for a renter-imposed wait "
            "or conflicting instructions. Both require CURRENT. CONTINUE answers a pending "
            "request. WAIT_FOR_CLARIFICATION for a search the renter wants after answering. Deferring "
            "requires a new search instruction, cancels automatic resumption and asks no questions. KEEP_SEARCH_STATE for edits, information or comparisons "
            "without delegation."
        )
    )
    listing_request_quote: CurrentRequest | str | None = Field(
        default=None,
        description='For any search transition reference the complete user message with {"turn":"CURRENT"} or give a verbatim quote. Null only for KEEP_SEARCH_STATE.',
    )
    search_evidence_segment: int | None = Field(
        default=None,
        json_schema_extra={"deprecated": True},
    )
    information_answer: InformationalAnswer | None = Field(
        default=None,
        description=(
            "Answer any independent informational question in the current message here, "
            "including when it is hypothetical or preferences will be saved. Quote the user's "
            "question verbatim. Use null when there is no informational question."
        ),
    )
    reply_text: str = Field(
        description="Short conversational reply. Empty for edits or search transitions."
    )
    questions: list[GeminiQuestion] = Field(
        default_factory=list,
        max_length=2,
        description="[] for immediate listings and continuation. If the renter asks to be asked "
        "before searching, supply only that question and its exact field. Only DISCOVERY may omit field.",
    )
    directive: Literal["STOP_QUESTIONS", "RESUME_QUESTIONS", "SKIP_REMAINDER"] | None = None
    directive_evidence_text: str | None = Field(default=None, max_length=4000)
    evidence_segment: int | None = Field(
        default=None,
        json_schema_extra={"deprecated": True},
    )
    elicitation_action: str = "UNCHANGED"
    stop_reason: str | None = None
    skipped_fields: list[str] = Field(default_factory=list)
    deferred_fields: list[str] = Field(
        default_factory=list,
        description="Only fields the renter explicitly declines to answer for now. "
        "Never include a field in questions. Waiting for a reply is not a deferral.",
    )
    claims_profile_write: bool = False

    try_alternative: int | None = Field(
        default=None,
        ge=1,
        strict=True,
        description=(
            "One-based index in available_trials ONLY if the current user explicitly asks "
            "to run one of these alternatives once. For this use REQUEST_LISTINGS_NOW, "
            "quote the current request and set preference_patch to []. For hypothetical "
            "comparisons answer from available_trials without requesting listings or editing. "
            "Use null when changing saved preferences or otherwise."
        ),
    )
    _price_check: BudgetRecheck | None = PrivateAttr(default=None)
    _reviewed_answer: tuple[str, int, dict] | None = PrivateAttr(default=None)
    _source_job: str | None = PrivateAttr(default=None)

    _review_failed: bool = PrivateAttr(default=False)
    _rejected_questions: int = PrivateAttr(default=0)

    @model_validator(mode="wrap")
    @classmethod
    def isolate_invalid_question_proposals(cls, data, handler):
        try:
            return handler(data)
        except ValidationError as exc:
            errors = exc.errors(include_input=False, include_context=False, include_url=False)
            if (
                not isinstance(data, dict)
                or not errors
                or any(problem["loc"][:1] != ("questions",) for problem in errors)
            ):
                raise
            # Question proposals carry no write authority. Parse the complete decision
            # again with that optional channel removed; every other validator still runs.
            reply = handler({**data, "questions": []})
            questions = data.get("questions")
            reply._rejected_questions = len(questions) if isinstance(questions, list) else 1
            return reply

    @property
    def rejected_questions(self):
        return self._rejected_questions

    @property
    def requests_search(self) -> bool:
        return self.search_decision in {
            "WAIT_FOR_CLARIFICATION",
            "REQUEST_LISTINGS_NOW",
            "CONTINUE",
        }

    def for_turn(self, text: str, *, pending: bool):
        # Idle deferral needs no state transition. Do not invent a quote or
        # clear an existing pending request if the model omitted its evidence.
        if (
            not pending
            and self.search_decision == "POSTPONE"
            and not self.listing_request_quote
            and self.search_evidence_segment is None
            and len(message_segments(text)) > 1
        ):
            return self.model_copy(
                update={
                    "search_decision": "KEEP_SEARCH_STATE",
                    "questions": [],
                    "reply_text": "Mình chưa bắt đầu tìm.",
                }
            )
        return self

    def align_edit_quote(self, message: str) -> "GeminiReply":
        """Recover sentence-initial casing only from a second, exact edit quote."""
        quote = self.listing_request_quote
        patch = self.preference_patch
        if self.search_decision != "POSTPONE" or not isinstance(quote, CurrentRequest) or not patch:
            return self
        parts = message_segments(message)
        if len(parts) != 2 or quote.adopted_edit != parts[0]:
            return self
        first = parts[0]
        criteria = list(patch.criteria)
        for index, item in enumerate(criteria):
            evidence = item.evidence_text
            if (
                isinstance(item, GeminiCatalogCriterion)
                and item.scope == "CURRENT_SEARCH"
                and item.basis == "STATED"
                and first[0].isupper()
                and evidence[0] == first[0].lower()
                and evidence[1:].rstrip(".!。！") == first[1:].rstrip(".!。！")
            ):
                criteria[index] = item.model_copy(update={"evidence_text": first[0] + evidence[1:]})
        if criteria == patch.criteria:
            return self
        aligned = self.model_copy(
            update={"preference_patch": patch.model_copy(update={"criteria": criteria})}
        )
        return self if aligned.needs_edit_review(message) else aligned

    def _needs_launch_edit_review(self, message: str) -> bool:
        # A launch can explain one unrepresented sentence. Other sentences
        # may carry separate requirements, including non-catalog conditions.
        # Never use the search instruction itself as evidence of an edit.
        excerpts = [
            quote
            for c in self.preference_patch.criteria
            for quote in (c.evidence_text, c.scope_evidence)
            if quote and contains_quote(message, quote)
        ]
        if self.information_answer:
            question = self.information_answer.question_quote
            if any(contains_quote(part, question) for part in message_segments(message)):
                excerpts.append(question)
        uncovered = [
            part
            for part in message_segments(message)
            if not any(
                contains_quote(part, quote) or contains_quote(quote, part) for quote in excerpts
            )
        ]
        return bool(excerpts) and len(uncovered) > 1

    def _is_grounded_postpone_edit(self, message: str, parts: list[str]) -> bool:
        quote = self.listing_request_quote
        return (
            len(parts) == 2
            and isinstance(quote, CurrentRequest)
            and bool(quote.instruction)
            and bool(self.preference_patch and self.preference_patch.criteria)
            and not self.information_answer
            and not any(mark in message for mark in QUESTION_MARKS)
            and quote.instruction.rstrip(".!。！") == parts[1].rstrip(".!。！")
            and contains_quote(parts[1], quote.instruction)
            and all(
                c.basis == "STATED"
                and c.scope == "CURRENT_SEARCH"
                and quote.covers_edit(parts[0], c.evidence_text)
                for c in self.preference_patch.criteria
            )
        )

    def needs_edit_review(self, message: str) -> bool:
        """Check for an unstaged claim or a partially answered mixed request."""
        if self.search_decision == "REQUEST_LISTINGS_NOW" and self.preference_patch:
            return self._needs_launch_edit_review(message)
        if self.search_decision not in {"KEEP_SEARCH_STATE", "POSTPONE"}:
            return False
        if self.directive and self.search_decision != "POSTPONE":
            return False
        parts = message_segments(message)
        # Deferring a search says nothing about preferences in other clauses.
        # The existing profile resolver distinguishes stated from exploratory edits.
        if self.search_decision == "POSTPONE":
            # An independently quoted edit followed by an independently quoted
            # deferral leaves no unexamined sentence. Partial spans, questions
            # and mixed or ungrounded edits still need the separate review.
            if self._is_grounded_postpone_edit(message, parts):
                return False
            # A whole-turn reference can span multiple clauses in one sentence.
            # Keep decimal commas inside numbers and leave evidence indices intact.
            if len(parts) > 1 or re.search(r"[,;，；]\s+\S", message):
                return True
            quote = self.listing_request_quote
            if isinstance(quote, str) and contains_quote(message, quote):
                return any(char.isalnum() for char in message.replace(quote, "", 1))
        if self.preference_patch and any(
            c.basis == "STATED" for c in self.preference_patch.criteria
        ):
            return False
        if self.claims_profile_write:
            return True
        if not self.information_answer or len(parts) < 2:
            return False
        quotes = (
            [c.evidence_text for c in self.preference_patch.criteria]
            if self.preference_patch
            else []
        )
        quotes.append(self.information_answer.question_quote)
        return any(
            not any(contains_quote(part, quote) or contains_quote(quote, part) for quote in quotes)
            for part in parts
        )

    def proposed_changes(self) -> GeminiTurnPatch | None:
        """Check new model decisions at execution time, never on checkpoint load."""
        patch = self.preference_patch
        if self.requests_search and (
            "preference_patch" not in self.model_fields_set
            or (patch is not None and not patch.criteria)
        ):
            raise ValueError("missing profile decision for search")
        return patch if patch and patch.criteria else None

    def filtered_reply(self, message: str, *, keep_questions: bool = False):
        info = self.information_answer
        answer = "Mình chỉ dùng các tiêu chí bạn đã chốt."
        if info and contains_quote(message, info.question_quote):
            answer = info.explanation
        return self.model_copy(
            update={
                "reply_text": answer,
                "questions": self.questions if keep_questions else [],
                "claims_profile_write": False,
            }
        )

    @model_validator(mode="before")
    @classmethod
    def load_legacy_decision(cls, data):
        if not isinstance(data, dict):
            return data
        data = dict(data)
        # Keep old checkpoint fields readable without mixing evidence channels.
        if isinstance(data.get("directive"), dict):
            if (
                data.get("directive_evidence_text") is not None
                or data.get("evidence_segment") is not None
            ):
                raise ValueError("ambiguous question directive evidence")
            control = QuestionDirective.model_validate(data["directive"])
            data["directive"] = control.kind
            data["directive_evidence_text"] = control.evidence_text
        # Checkpoints retain the canonical object. Only newly generated replies
        # encode the patch as an array. All entries still pass typed validation.
        edits = data.get("preference_patch")
        if isinstance(edits, list):
            data["preference_patch"] = (
                {
                    "criteria": edits,
                    **{key: data[key] for key in HousingEvidence.model_fields if key in data},
                }
                if edits
                else None
            )
        answers = data.get("information_answer")
        if isinstance(answers, list):
            if len(answers) > 1 or (answers and not isinstance(answers[0], dict)):
                raise ValueError("Expected at most one informational answer")
            data["information_answer"] = answers[0] if answers else None
        reference = data.get("listing_request_quote")
        decision = data.get("search_decision")
        # NONE never supplies evidence. Discard extraneous quoted text only
        # when the decision independently requests no change to search state.
        if (
            isinstance(reference, dict)
            and reference.get("turn") == "NONE"
            and reference.keys() <= {"turn", "instruction", "adopted_edit"}
            and (
                reference.get("instruction", "") == reference.get("adopted_edit", "") == ""
                or (
                    decision in ("KEEP_SEARCH_STATE", "NONE")
                    and all(isinstance(value, str) for value in reference.values())
                )
            )
        ):
            data["listing_request_quote"] = None
        timing = data.pop("search_timing", None)
        if decision == "SEARCH_NOW" or (
            decision in {"START", "REQUEST_LISTINGS"} and timing == "USE_AVAILABLE_CRITERIA"
        ):
            data["search_decision"] = "REQUEST_LISTINGS_NOW"
        elif decision in {"START", "REQUEST_LISTINGS"}:
            data["search_decision"] = "WAIT_FOR_CLARIFICATION"
        elif decision == "DEFER_UNTIL_NEW_REQUEST":
            data["search_decision"] = "POSTPONE"
        elif decision == "NONE":
            data["search_decision"] = "KEEP_SEARCH_STATE"
        return data

    def unresolved_ending(self, segments: list[str]) -> str | None:
        if (
            self.search_decision != "REQUEST_LISTINGS_NOW"
            or not isinstance(self.listing_request_quote, CurrentRequest)
            or len(segments) < 2
            or not self.preference_patch
        ):
            return None
        # CURRENT binds a turn, not the relative ordering of its instructions.
        earlier = " ".join(segments[:-1])
        instruction = self.listing_request_quote.instruction
        if contains_quote(segments[-1], instruction) and not contains_quote(earlier, instruction):
            return None
        edits = [c for c in self.preference_patch.criteria if c.basis == "STATED"]
        if edits and all(
            contains_quote(earlier, c.evidence_text)
            and (not c.scope_evidence or contains_quote(earlier, c.scope_evidence))
            for c in edits
        ):
            return segments[-1]
        return None

    def needs_search_review(self, text: str) -> bool:
        segments = message_segments(text)
        if self.search_decision not in SEARCH_DIRECTIVES:
            return False
        evidence = self.search_trace(segments)["evidence"]
        if evidence != "GROUNDED":
            # Never repair an out-of-turn quote into new authority.
            return evidence == "MISSING"
        # A reference to a mixed message does not distinguish answering a
        # comparison from authorization to start (or queue) a real search.
        if self.search_decision != "POSTPONE" and (
            self.information_answer
            or (self.preference_patch and self.preference_patch.contains_exploration())
        ):
            return True
        if self.questions and self.search_decision in {"REQUEST_LISTINGS_NOW", "CONTINUE"}:
            return True
        if self.search_decision != "REQUEST_LISTINGS_NOW":
            return False
        quote = self.listing_request_quote
        if self.unresolved_ending(segments):
            return True
        if len(segments) < 2 or not isinstance(quote, str):
            return False
        # Later clauses can change the timing. Exempt clauses already grounded as edits.
        remainder = " ".join(segments).partition(quote)[2]
        excerpts = []
        if self.preference_patch:
            for item in self.preference_patch.criteria:
                excerpts.extend([item.evidence_text, item.scope_evidence or ""])
        return any(
            any(c.isalnum() for c in part)
            and not any(contains_quote(excerpt, part.rstrip(".!?。！？")) for excerpt in excerpts)
            for part in message_segments(remainder)
        )

    def search_trace(self, segments: list[str]) -> dict:
        evidence = "NONE"
        if self.search_decision in SEARCH_DIRECTIVES:
            try:
                grounded = self.search_evidence(" ".join(segments), segments)
            except ValueError:
                grounded = None
            evidence = (
                "GROUNDED" if grounded else ("UNBOUND" if self.listing_request_quote else "MISSING")
            )
        return {
            "decision": self.search_decision,
            "evidence": evidence,
            "questions": len(self.questions),
        }

    @staticmethod
    def _normalize_question_texts(questions_to_show, search_kind: str | None) -> list[str]:
        texts = []
        for question in questions_to_show:
            text = question.text.strip().rstrip(QUESTION_MARKS).rstrip()
            # A compound provider question cannot be bound to one pending field.
            # Rebuild only an open, typed question. Never guess which proposed
            # value a confirmation or discovery question referred to.
            if (
                search_kind == "REQUEST_SEARCH"
                and question.field
                and question.proposed_value is None
                and any(mark in text for mark in QUESTION_MARKS)
            ):
                text = f"Bạn muốn đặt tiêu chí “{FIELD_POLICIES[question.field].label}” thế nào"
            texts.append(text)
        if any(not text or any(mark in text for mark in QUESTION_MARKS) for text in texts):
            raise ValueError("each question must contain one question")
        return texts

    def _build_elicitation_update(self, search_kind: str | None) -> Update:
        update = Update()
        if search_kind != "HANDOFF":
            # Optional asking metadata cannot grant authority or veto a grounded decision.
            with suppress(ValidationError):
                update = Update.model_validate(
                    {
                        "action": self.elicitation_action,
                        "stop_reason": self.stop_reason,
                        "skipped_fields": self.skipped_fields,
                        "deferred_fields": self.deferred_fields,
                    }
                )
        return update

    def envelope(self, segments: list[str]) -> Envelope:
        search_kind = SEARCH_DIRECTIVES.get(self.search_decision)
        joined = " ".join(segments)
        try:
            question_control = self.question_directive(segments)
        except ValueError:
            # An invalid optional control cannot veto a grounded deferral or
            # alter the user's question settings. No other action gains authority.
            if search_kind != "DEFER_SEARCH" or not self.search_evidence(joined, segments):
                raise
            question_control = None
        directive = question_control
        explanations = self.information_answer
        questions_to_show = self.questions
        reply_text = self.reply_text.strip()
        if search_kind:
            evidence = self.search_evidence(joined, segments)
            reply_text = (
                explanations.explanation
                if explanations and contains_quote(joined, explanations.question_quote)
                else "Mình đã hiểu."
            )
            if evidence is None:
                # Unsupported search directives do not affect independently grounded controls.
                return Envelope(reply_text=reply_text, user_directive=question_control)
            directive = UserDirective(kind=search_kind, evidence_text=evidence)
            if search_kind in {"HANDOFF", "DEFER_SEARCH"}:
                questions_to_show = []
        elif self.search_evidence_segment is not None:
            raise ValueError("search evidence requires a search decision")
        texts = self._normalize_question_texts(questions_to_show, search_kind)
        if any(mark in reply_text for mark in QUESTION_MARKS):
            reply_text = " ".join(
                segment
                for segment in message_segments(reply_text)
                if not any(mark in segment for mark in QUESTION_MARKS)
            )
        questions = [q.model_dump(exclude={"text"}) for q in questions_to_show]
        return Envelope.model_validate(
            {
                "reply_text": " ".join(
                    ([reply_text] if reply_text else []) + [text + "?" for text in texts]
                ),
                "questions": questions,
                "question_fields": [q.field for q in questions_to_show if q.field],
                "user_directive": directive,
                "handoff_requested": search_kind == "HANDOFF",
                "question_control": question_control if search_kind else None,
                "claims_profile_write": self.claims_profile_write and not search_kind,
                "elicitation_update": self._build_elicitation_update(search_kind),
            }
        )

    def search_evidence(self, joined: str, segments: list[str]) -> str | None:
        if isinstance(self.listing_request_quote, CurrentRequest):
            return joined or None
        if self.listing_request_quote:
            return (
                self.listing_request_quote
                if contains_quote(joined, self.listing_request_quote)
                else None
            )
        if self.search_decision in {"WAIT_FOR_CLARIFICATION", "REQUEST_LISTINGS_NOW"}:
            return None
        index = self.search_evidence_segment
        if index is None and len(segments) == 1:
            return segments[0]
        if index is None or not 1 <= index <= len(segments):
            raise ValueError("search evidence does not reference a current message segment")
        return segments[index - 1]

    def question_directive(self, segments: list[str]) -> QuestionDirective | None:
        if self.directive:
            if contains_quote(" ".join(segments), self.directive_evidence_text):
                return QuestionDirective(
                    kind=self.directive, evidence_text=self.directive_evidence_text
                )
            if self.evidence_segment is None or not 1 <= self.evidence_segment <= len(segments):
                raise ValueError("directive evidence does not reference a current message segment")
            return QuestionDirective(
                kind=self.directive, evidence_text=segments[self.evidence_segment - 1]
            )
        if self.evidence_segment is not None:
            raise ValueError("directive evidence requires a directive")
        return None

    def without_search(self, text: str, *, unresolved: bool = False):
        """Keep independently grounded content. Never convert a rejected trial to a job."""
        reply = self.filtered_reply(text).model_copy(
            update={
                "search_decision": "KEEP_SEARCH_STATE",
                "listing_request_quote": None,
                "search_evidence_segment": None,
                "try_alternative": None,
            }
        )
        reply._review_failed = unresolved
        return reply

    def unresolved_search(self, envelope: Envelope) -> bool:
        if self._review_failed:
            return True
        expected = SEARCH_DIRECTIVES.get(self.search_decision)
        directive = envelope.user_directive
        return expected is not None and (directive is None or directive.kind != expected)

    def authorize_trial(self, source, alternatives, text):
        if (
            not source
            or self.try_alternative is None
            or self.try_alternative > len(alternatives)
            or self.preference_patch is not None
            or self.claims_profile_write
            or self.search_decision != "REQUEST_LISTINGS_NOW"
            or self.questions
            or self.rejected_questions
            or not self.search_evidence(text, message_segments(text))
        ):
            raise ValueError("invalid one-off search selection")
        self._source_job = source
        return self
