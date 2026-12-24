"""Evaluate structured, user-provided listing data against a saved F01 profile."""

from typing import Annotated, Literal, Self

from pydantic import Field, HttpUrl, StringConstraints, field_validator, model_validator

from .domain import (
    FIELD_POLICIES,
    ExactText,
    InputModel,
    ShortText,
    Strength,
    Versions,
    budget_basis,
    contains_quote,
    open_conditions,
    pending_required_condition,
)
from .rent_evidence import maximum_verdict, supports_bounds

PriceAmount = Annotated[int, Field(strict=True, gt=0)]
SourceText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12_000)
]
CostScope = Literal["RENT_ONLY", "TOTAL_COST", "UNSPECIFIED"]
Verdict = Literal["PASS", "FAIL", "UNKNOWN"]
Group = Literal[
    "MATCHES_PROVIDED_DATA",
    "NEEDS_VERIFICATION",
    "DOES_NOT_MATCH",
    "SUGGESTION",
    "LISTING_UNAVAILABLE",
]
Reason = Literal[
    "WITHIN_BUDGET",
    "COST_SCOPE_MATCHES",
    "PRICE_UPPER_BOUND_UNKNOWN",
    "ABOVE_BUDGET",
    "PRICE_RANGE_CROSSES_LIMIT",
    "PRICE_MISSING",
    "PRICE_EVIDENCE_UNVERIFIED",
    "COST_SCOPE_REQUIRED",
    "PRICE_NOT_COMPARABLE",
    "PROPERTY_TYPE_MISSING",
    "PROPERTY_TYPE_MATCHES",
    "PROPERTY_TYPE_DIFFERS",
    "UNSUPPORTED_CRITERION",
]


class PriceObservation(InputModel):
    """VND bounds. A missing upper bound represents an advertised starting price."""

    lower_vnd: PriceAmount
    upper_vnd: PriceAmount | None = None
    period: Literal["MONTH", "DAY", "WEEK", "YEAR", "UNSPECIFIED"]
    basis: Literal["WHOLE_UNIT", "PER_PERSON", "UNSPECIFIED"]
    cost_scope: CostScope
    quote: ExactText

    @model_validator(mode="after")
    def check_bounds(self) -> Self:
        if self.upper_vnd is not None and self.upper_vnd < self.lower_vnd:
            raise ValueError("Price upper bound cannot be below the lower bound.")
        return self


class PropertyTypeObservation(InputModel):
    value: ShortText
    quote: ExactText

    @field_validator("value")
    @classmethod
    def check_catalog(cls, value: str) -> str:
        if value not in FIELD_POLICIES["property_type"].options:
            raise ValueError("Property type must be in the preference catalog.")
        return value


class AvailabilityObservation(InputModel):
    status: Literal["EXPIRED", "NO_LONGER_AVAILABLE"]
    quote: ExactText


class ManualListing(InputModel):
    source_text: SourceText
    reference_url: HttpUrl | None = None
    price: PriceObservation | None = None
    property_type: PropertyTypeObservation | None = None
    availability: AvailabilityObservation | None = None

    @model_validator(mode="after")
    def check_evidence(self) -> Self:
        if self.reference_url and (self.reference_url.username or self.reference_url.password):
            raise ValueError("Reference link cannot contain credentials.")
        for fact in (self.price, self.property_type, self.availability):
            if fact and not contains_quote(self.source_text, fact.quote):
                raise ValueError("Each quote must appear in the submitted listing text.")
        return self


class AssessmentRequest(InputModel):
    expected_versions: Versions
    listing: ManualListing


class Criterion(InputModel):
    field: str
    strength: Strength | None
    verdict: Verdict
    reason: Reason
    quote: str | None = None


class Assessment(InputModel):
    source: Literal["USER_PROVIDED"] = "USER_PROVIDED"
    reference_url: HttpUrl | None
    versions: Versions
    group: Group
    availability: AvailabilityObservation | None = None
    criteria: list[Criterion]
    unresolved_note_count: int


def assess_price(items: dict, field: str, price: PriceObservation | None) -> tuple[Verdict, Reason]:
    if price is None:
        return "UNKNOWN", "PRICE_MISSING"
    scope = budget_basis(items, field)
    if not scope:
        return "UNKNOWN", "COST_SCOPE_REQUIRED"
    if price.period != "MONTH" or price.basis != "WHOLE_UNIT" or price.cost_scope != scope:
        return "UNKNOWN", "PRICE_NOT_COMPARABLE"
    if field == "budget.cost_scope":
        return "PASS", "COST_SCOPE_MATCHES"
    maximum = items[field]["value"]
    verdict = maximum_verdict(price.lower_vnd, price.upper_vnd, maximum)
    if verdict == "FAIL":
        return "FAIL", "ABOVE_BUDGET"
    if price.upper_vnd is None:
        return "UNKNOWN", "PRICE_UPPER_BOUND_UNKNOWN"
    if verdict == "PASS":
        return "PASS", "WITHIN_BUDGET"
    return "UNKNOWN", "PRICE_RANGE_CROSSES_LIMIT"


def assess_listing(profile: dict, listing: ManualListing) -> Assessment:
    document = profile["profile"]
    items = document["items"]
    criteria = []
    price = listing.price
    grounded = price and supports_bounds(
        listing.source_text, price.quote, price.lower_vnd, price.upper_vnd
    )
    for field, item in items.items():
        if item["state"] != "KNOWN" or field == "priorities":
            continue
        quote = None
        if field in {"budget.max", "budget.cost_scope"}:
            if price and not grounded:
                verdict, reason = "UNKNOWN", "PRICE_EVIDENCE_UNVERIFIED"
            else:
                verdict, reason = assess_price(items, field, price)
            quote = listing.price.quote if listing.price else None
        elif field == "property_type":
            if listing.property_type is None:
                verdict, reason = "UNKNOWN", "PROPERTY_TYPE_MISSING"
            elif listing.property_type.value in item["value"]:
                verdict, reason = "PASS", "PROPERTY_TYPE_MATCHES"
            else:
                verdict, reason = "FAIL", "PROPERTY_TYPE_DIFFERS"
            quote = listing.property_type.quote if listing.property_type else None
        else:
            verdict, reason = "UNKNOWN", "UNSUPPORTED_CRITERION"
        criteria.append(
            Criterion(
                field=field,
                strength=item.get("strength"),
                verdict=verdict,
                reason=reason,
                quote=quote,
            )
        )

    conditions = open_conditions(document)
    hard = {criterion.verdict for criterion in criteria if criterion.strength == Strength.HARD}
    if listing.availability:
        group = "LISTING_UNAVAILABLE"
    elif "FAIL" in hard:
        group = "DOES_NOT_MATCH"
    elif "UNKNOWN" in hard or pending_required_condition(conditions):
        group = "NEEDS_VERIFICATION"
    elif hard:
        group = "MATCHES_PROVIDED_DATA"
    else:
        group = "SUGGESTION"
    return Assessment(
        reference_url=listing.reference_url,
        versions=Versions.model_validate(profile["versions"]),
        group=group,
        availability=listing.availability,
        criteria=criteria,
        unresolved_note_count=len(conditions),
    )
