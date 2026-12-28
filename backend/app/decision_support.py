"""F04 · Deterministic Decision & Advisory Engine (multi-scenario cashflow + VOI questions).

Pure business logic: zero DB/HTTP/LLM dependencies.
- Computes monthly floor, first-month cash, move-in cash (with deposit), per-person share,
  and headroom against a rent/total-cost ceiling without ever assuming unknown fees are 0.
- Ranks saved offers transparently and scores candidate follow-up questions by bounded
  sensitivity (ability to exclude a HARD violation or flip the Top-2 ranking — hypothesis H3).
- Simulation overrides never mutate the F01 preference profile or sibling rooms.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .domain import FIELD_POLICIES

AnswerSource = Literal["LANDLORD_REPLY", "USER_CHECKED", "LISTING_TEXT"]
ImpactLevel = Literal[
    "EXCLUDES_AND_FLIPS_TOP2",
    "FLIPS_TOP2",
    "EXCLUDES_CANDIDATE",
    "CLARIFIES_COST",
]

# Bounded reference intervals (VND/month) used ONLY for sensitivity testing whether an
# unknown cost item can plausibly cross the budget ceiling or invert the Top-2 ranking.
# Never added to reported cashflow floors.
_DEFAULT_BOUNDS_VND: dict[str, tuple[int, int]] = {
    "utilities_vnd": (250_000, 900_000),
    "parking_fee_vnd": (80_000, 200_000),
}

_COST_QUESTION_LABELS: dict[str, tuple[str, str]] = {
    "utilities_vnd": (
        "Điện nước hàng tháng",
        "Hỏi giá điện, nước (và ước tính hàng tháng) cho phòng này là bao nhiêu?",
    ),
    "parking_fee_vnd": (
        "Phí gửi xe hàng tháng",
        "Hỏi phí gửi xe máy mỗi tháng (hoặc có miễn phí xe không)?",
    ),
    "deposit_vnd": (
        "Tiền cọc khi nhận phòng",
        "Hỏi tiền cọc cần đóng khi nhận phòng là mấy tháng tiền thuê?",
    ),
}

_IMPACT_PRIORITY: dict[ImpactLevel, int] = {
    "EXCLUDES_AND_FLIPS_TOP2": 4,
    "FLIPS_TOP2": 3,
    "EXCLUDES_CANDIDATE": 2,
    "CLARIFIES_COST": 1,
}


class RecordedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str
    value: int | bool
    source: AnswerSource
    quote: str = ""
    recorded_at: float


class SimulatedFees(BaseModel):
    model_config = ConfigDict(extra="forbid")

    utilities_vnd: int | None = Field(default=None, ge=0, le=50_000_000)
    parking_fee_vnd: int | None = Field(default=None, ge=0, le=10_000_000)
    deposit_vnd: int | None = Field(default=None, ge=0, le=200_000_000)
    first_month_rent_vnd: int | None = Field(default=None, ge=0, le=1_000_000_000)


class DecisionScenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    occupants: int = Field(default=1, ge=1, le=20)
    budget_cap_vnd: int | None = Field(default=None, ge=1, le=1_000_000_000)
    cost_scope: Literal["RENT_ONLY", "TOTAL_COST", "UNSPECIFIED"] = "TOTAL_COST"
    simulated_fees: dict[str, SimulatedFees] = Field(default_factory=dict)


@dataclass(frozen=True)
class OfferFacts:
    """Normalized, read-only input view for one saved offer."""

    saved_id: str
    title: str
    rent_vnd: int | None
    room_fee_vnd: int
    person_fee_vnd: int
    floor_area_m2: float | None
    source_expired: bool
    match_group: str | None
    criteria_gaps: list[dict]
    fee_coverage_quote: str | None
    recorded_answers: dict[str, dict]
    answer_history_depth: int
    availability: str | None = None


def _answer_int(answers: dict[str, dict], key: str) -> int | None:
    entry = answers.get(key)
    if not isinstance(entry, dict):
        return None
    val = entry.get("value")
    return val if isinstance(val, int) and not isinstance(val, bool) else None


def _answer_bool(answers: dict[str, dict], key: str) -> bool | None:
    entry = answers.get(key)
    if not isinstance(entry, dict):
        return None
    val = entry.get("value")
    return val if isinstance(val, bool) else None


def project_cashflow(
    offer: OfferFacts,
    scenario: DecisionScenario,
    *,
    probe_overrides: dict[str, int | bool] | None = None,
) -> dict:
    """Compute multi-scenario monthly & move-in cashflow without assuming unknown fees are 0."""
    answers = dict(offer.recorded_answers)
    sim = scenario.simulated_fees.get(offer.saved_id)
    probe = probe_overrides or {}

    def resolve_int(key: str) -> int | None:
        if key in probe and isinstance(probe[key], int) and not isinstance(probe[key], bool):
            return int(probe[key])
        if sim is not None:
            sim_val = getattr(sim, key, None)
            if sim_val is not None:
                return sim_val
        return _answer_int(answers, key)

    if offer.source_expired or offer.rent_vnd is None:
        return {
            "rent_vnd": None,
            "first_month_rent_vnd": None,
            "room_fee_vnd": 0,
            "person_fee_total_vnd": 0,
            "utilities_vnd": resolve_int("utilities_vnd"),
            "parking_fee_vnd": resolve_int("parking_fee_vnd"),
            "deposit_vnd": resolve_int("deposit_vnd"),
            "monthly_floor_vnd": None,
            "first_month_floor_vnd": None,
            "high_month_floor_vnd": None,
            "per_person_monthly_floor_vnd": None,
            "move_in_cash_vnd": None,
            "headroom_vnd": None,
            "complete": False,
            "exceeds_cap": False,
            "missing_cost_items": ["rent_vnd"] if not offer.source_expired else [],
        }

    rent = offer.rent_vnd
    first_rent = resolve_int("first_month_rent_vnd")
    if first_rent is None:
        first_rent = rent
    room_fee = max(0, offer.room_fee_vnd)
    person_fee_total = max(0, offer.person_fee_vnd) * scenario.occupants
    utilities = resolve_int("utilities_vnd")
    parking = resolve_int("parking_fee_vnd")
    deposit = resolve_int("deposit_vnd")

    fixed_known = room_fee + person_fee_total + (utilities or 0) + (parking or 0)
    monthly_floor = rent + fixed_known
    first_month_floor = first_rent + fixed_known
    high_month_floor = max(rent, first_rent) + fixed_known
    per_person = round(high_month_floor / scenario.occupants)
    move_in_cash = (first_month_floor + deposit) if deposit is not None else None

    missing_cost_items: list[str] = []
    has_inclusive_quote = bool((offer.fee_coverage_quote or "").strip())
    if utilities is None and not has_inclusive_quote:
        missing_cost_items.append("utilities_vnd")
    if parking is None and not has_inclusive_quote:
        missing_cost_items.append("parking_fee_vnd")
    if deposit is None:
        missing_cost_items.append("deposit_vnd")

    if scenario.cost_scope == "RENT_ONLY":
        compared_cost = max(rent, first_rent)
    else:
        compared_cost = high_month_floor

    headroom = (
        scenario.budget_cap_vnd - compared_cost if scenario.budget_cap_vnd is not None else None
    )
    exceeds_cap = headroom is not None and headroom < 0
    complete = has_inclusive_quote or (utilities is not None and parking is not None)

    return {
        "rent_vnd": rent,
        "first_month_rent_vnd": first_rent,
        "room_fee_vnd": room_fee,
        "person_fee_total_vnd": person_fee_total,
        "utilities_vnd": utilities,
        "parking_fee_vnd": parking,
        "deposit_vnd": deposit,
        "monthly_floor_vnd": monthly_floor,
        "first_month_floor_vnd": first_month_floor,
        "high_month_floor_vnd": high_month_floor,
        "per_person_monthly_floor_vnd": per_person,
        "move_in_cash_vnd": move_in_cash,
        "headroom_vnd": headroom,
        "complete": complete,
        "exceeds_cap": exceeds_cap,
        "missing_cost_items": missing_cost_items,
    }


def _effective_status(
    offer: OfferFacts,
    cashflow: dict,
    *,
    cost_scope: Literal["RENT_ONLY", "TOTAL_COST", "UNSPECIFIED"] = "TOTAL_COST",
    probe_overrides: dict[str, int | bool] | None = None,
) -> tuple[str, list[dict]]:
    """Compute effective match group and unresolved HARD gaps after recorded/probed answers."""
    if offer.source_expired:
        return "EXPIRED", []
    probe = probe_overrides or {}
    remaining_gaps: list[dict] = []
    # Re-evaluate budget exclusion against the active scenario cap rather than locking onto
    # the prior profile's EXCLUDED label, so raising a simulated cap revives budget-excluded rooms.
    hard_failed = offer.availability in {"WITHDRAWN", "DISPUTED"} or cashflow["exceeds_cap"]
    hard_unknown = False

    for gap in offer.criteria_gaps:
        field = gap.get("field", "")
        strength = gap.get("strength")
        status = gap.get("status")
        wanted = gap.get("value")
        # Budget gaps are re-evaluated directly against the active scenario cashflow.
        if field in {"budget.max", "budget.total_max", "budget.cost_scope"}:
            if cashflow["exceeds_cap"]:
                hard_failed = True
            elif strength == "HARD" and (
                (cost_scope != "RENT_ONLY" and not cashflow["complete"])
                or (cost_scope == "RENT_ONLY" and cashflow["rent_vnd"] is None)
            ):
                hard_unknown = True
            continue
        answer_val = (
            probe.get(field) if field in probe else _answer_bool(offer.recorded_answers, field)
        )
        if answer_val is not None and isinstance(wanted, bool):
            if answer_val == wanted:
                continue
            if strength == "HARD":
                hard_failed = True
            remaining_gaps.append({**gap, "status": "DIFFERS", "observed": answer_val})
            continue
        remaining_gaps.append(gap)
        if strength == "HARD":
            if status == "DIFFERS":
                hard_failed = True
            else:
                hard_unknown = True

    if hard_failed:
        return "EXCLUDED", remaining_gaps
    missing_relevant_cost = (
        cashflow["rent_vnd"] is None
        if cost_scope == "RENT_ONLY"
        else bool(cashflow["missing_cost_items"] and not cashflow["complete"])
    )
    if hard_unknown or missing_relevant_cost:
        return "NEEDS_VERIFICATION", remaining_gaps
    if offer.match_group in {"MATCHES_LISTING", "SUGGESTION"}:
        return offer.match_group, remaining_gaps
    return "MATCHES_LISTING", remaining_gaps


def _rank_key(entry: dict) -> tuple:
    group_priority = {
        "MATCHES_LISTING": 0,
        "SUGGESTION": 1,
        "NEEDS_VERIFICATION": 2,
        "EXCLUDED": 3,
        "EXPIRED": 4,
    }
    cash = entry["cashflow"]
    floor = cash["high_month_floor_vnd"]
    area = entry["floor_area_m2"]
    return (
        group_priority.get(entry["effective_group"], 5),
        0 if cash["complete"] else 1,
        floor if floor is not None else 10**12,
        -(area if area is not None else 0.0),
        entry["saved_id"],
    )


def evaluate_ranking(
    offers: list[OfferFacts],
    scenario: DecisionScenario,
    *,
    probe_offer_id: str | None = None,
    probe_overrides: dict[str, int | bool] | None = None,
) -> list[dict]:
    entries = []
    for offer in offers:
        overrides = probe_overrides if offer.saved_id == probe_offer_id else None
        cashflow = project_cashflow(offer, scenario, probe_overrides=overrides)
        group, gaps = _effective_status(
            offer, cashflow, cost_scope=scenario.cost_scope, probe_overrides=overrides
        )
        entries.append(
            {
                "saved_id": offer.saved_id,
                "title": offer.title,
                "floor_area_m2": offer.floor_area_m2,
                "source_expired": offer.source_expired,
                "effective_group": group,
                "remaining_gaps": gaps,
                "cashflow": cashflow,
                "recorded_answers": offer.recorded_answers,
                "can_undo": offer.answer_history_depth > 0,
            }
        )
    entries.sort(key=_rank_key)
    for idx, entry in enumerate(entries, start=1):
        entry["rank"] = idx
    return entries


def _top2_signature(ranked: list[dict]) -> list[str]:
    """Ordered Top-2 eligible (non-excluded, non-expired) offer IDs."""
    return [
        row["saved_id"] for row in ranked if row["effective_group"] not in {"EXCLUDED", "EXPIRED"}
    ][:2]


def _explain_cost_question(
    offer_title: str,
    field: str,
    cashflow: dict,
    bounds: tuple[int, int],
    *,
    budget_cap: int | None,
    excludes: bool,
    flips_top2: bool,
) -> str:
    low, high = bounds
    label = _COST_QUESTION_LABELS[field][0]
    floor = cashflow["high_month_floor_vnd"]
    headroom = cashflow["headroom_vnd"]
    parts = [f"“{offer_title}” hiện có cận dưới {floor:,} ₫/tháng".replace(",", ".")]
    if headroom is not None:
        sign = "+" if headroom >= 0 else ""
        parts.append(f"(dư trần {sign}{headroom:,} ₫)".replace(",", "."))
    if excludes and budget_cap is not None:
        parts.append(
            f"— nếu {label.lower()} ở mức cao ({high:,} ₫) thì tổng chi vượt trần {budget_cap:,} ₫ và loại phòng này.".replace(
                ",", "."
            )
        )
    elif flips_top2:
        parts.append(
            f"— nếu {label.lower()} dao động {low:,}–{high:,} ₫ có thể đảo thứ tự Top 2.".replace(
                ",", "."
            )
        )
    else:
        parts.append(f"— cần làm rõ {label.lower()} để chốt tổng chi phí thực tế.")
    return " ".join(parts)


def prioritize_questions(
    offers: list[OfferFacts],
    scenario: DecisionScenario,
    baseline_ranked: list[dict],
    *,
    limit: int = 5,
) -> list[dict]:
    """Rank missing questions by bounded decision impact (H3 Value-of-Information)."""
    base_top2 = _top2_signature(baseline_ranked)
    by_id = {row["saved_id"]: row for row in baseline_ranked}
    candidates: list[dict] = []

    for offer in offers:
        row = by_id[offer.saved_id]
        if row["effective_group"] in {"EXCLUDED", "EXPIRED"}:
            continue
        cashflow = row["cashflow"]

        # 1. Missing monthly cost components (utilities, parking) when relevant to total cost.
        if scenario.cost_scope != "RENT_ONLY" and cashflow["high_month_floor_vnd"] is not None:
            for field in ("utilities_vnd", "parking_fee_vnd"):
                if field not in cashflow["missing_cost_items"]:
                    continue
                low, high = _DEFAULT_BOUNDS_VND[field]
                low_rank = evaluate_ranking(
                    offers, scenario, probe_offer_id=offer.saved_id, probe_overrides={field: low}
                )
                high_rank = evaluate_ranking(
                    offers, scenario, probe_offer_id=offer.saved_id, probe_overrides={field: high}
                )
                high_self = next(r for r in high_rank if r["saved_id"] == offer.saved_id)
                excludes = high_self["effective_group"] == "EXCLUDED"
                flips_top2 = (
                    _top2_signature(low_rank) != base_top2
                    or _top2_signature(high_rank) != base_top2
                )
                if excludes and flips_top2:
                    impact: ImpactLevel = "EXCLUDES_AND_FLIPS_TOP2"
                elif flips_top2:
                    impact = "FLIPS_TOP2"
                elif excludes:
                    impact = "EXCLUDES_CANDIDATE"
                else:
                    impact = "CLARIFIES_COST"
                label, prompt = _COST_QUESTION_LABELS[field]
                candidates.append(
                    {
                        "saved_id": offer.saved_id,
                        "offer_title": offer.title,
                        "field": field,
                        "answer_kind": "VND",
                        "label": label,
                        "question": prompt,
                        "impact": impact,
                        "can_exclude_hard": excludes,
                        "can_flip_top2": flips_top2,
                        "probe_bounds_vnd": [low, high],
                        "current_rank": row["rank"],
                        "explanation": _explain_cost_question(
                            offer.title,
                            field,
                            cashflow,
                            (low, high),
                            budget_cap=scenario.budget_cap_vnd,
                            excludes=excludes,
                            flips_top2=flips_top2,
                        ),
                    }
                )

        # 2. Missing HARD boolean criteria (e.g., private_bathroom, air_conditioning, pets).
        for gap in row["remaining_gaps"]:
            field = gap.get("field", "")
            wanted = gap.get("value")
            if (
                gap.get("strength") != "HARD"
                or gap.get("status") != "UNKNOWN"
                or not isinstance(wanted, bool)
                or field not in FIELD_POLICIES
            ):
                continue
            fail_rank = evaluate_ranking(
                offers,
                scenario,
                probe_offer_id=offer.saved_id,
                probe_overrides={field: not wanted},
            )
            flips_top2 = _top2_signature(fail_rank) != base_top2
            impact = "EXCLUDES_AND_FLIPS_TOP2" if flips_top2 else "EXCLUDES_CANDIDATE"
            policy_label = FIELD_POLICIES[field].label
            candidates.append(
                {
                    "saved_id": offer.saved_id,
                    "offer_title": offer.title,
                    "field": field,
                    "answer_kind": "BOOLEAN",
                    "label": policy_label,
                    "question": f"Xác nhận phòng “{offer.title}” có đáp ứng tiêu chí bắt buộc “{policy_label}” không?",
                    "impact": impact,
                    "can_exclude_hard": True,
                    "can_flip_top2": flips_top2,
                    "probe_bounds_vnd": None,
                    "current_rank": row["rank"],
                    "explanation": (
                        f"“{offer.title}” chưa rõ tiêu chí bắt buộc “{policy_label}”; nếu không đạt sẽ bị loại"
                        + (" và làm đổi Top 2." if flips_top2 else " khỏi danh sách ứng viên.")
                    ),
                }
            )

    candidates.sort(
        key=lambda q: (
            -_IMPACT_PRIORITY[q["impact"]],
            q["current_rank"],
            0 if q["answer_kind"] == "VND" else 1,
            q["saved_id"],
            q["field"],
        )
    )
    return candidates[:limit]


def default_scenario_from_profile(profile: dict) -> DecisionScenario:
    items = profile["profile"]["items"]
    occupants_item = items.get("occupant_count", {})
    occupants = (
        occupants_item["value"]
        if occupants_item.get("state") == "KNOWN" and isinstance(occupants_item.get("value"), int)
        else 1
    )
    scope_item = items.get("budget.cost_scope", {})
    max_item = items.get("budget.max", {})
    cost_scope = (
        max_item.get("cost_scope")
        or (scope_item.get("value") if scope_item.get("state") == "KNOWN" else None)
        or "TOTAL_COST"
    )
    if cost_scope not in {"RENT_ONLY", "TOTAL_COST", "UNSPECIFIED"}:
        cost_scope = "TOTAL_COST"
    budget_cap = (
        max_item["value"]
        if max_item.get("state") == "KNOWN" and isinstance(max_item.get("value"), int)
        else None
    )
    return DecisionScenario(
        occupants=max(1, min(20, occupants)),
        budget_cap_vnd=budget_cap,
        cost_scope=cost_scope,
    )


def analyze_decision(
    offers: list[OfferFacts],
    profile: dict,
    scenario: DecisionScenario | None = None,
    *,
    question_limit: int = 5,
) -> dict:
    active_scenario = scenario or default_scenario_from_profile(profile)
    ranked = evaluate_ranking(offers, active_scenario)
    questions = prioritize_questions(offers, active_scenario, ranked, limit=question_limit)
    top2 = [
        {"saved_id": r["saved_id"], "title": r["title"], "rank": r["rank"]}
        for r in ranked
        if r["effective_group"] not in {"EXCLUDED", "EXPIRED"}
    ][:2]
    return {
        "versions": profile["versions"],
        "scenario": active_scenario.model_dump(),
        "ranked_offers": ranked,
        "top2": top2,
        "questions": questions,
    }
