"""F04 · Deterministic Decision & Advisory Engine (multi-scenario cashflow + Data-Driven VOI).

Pure business logic: zero DB/HTTP/LLM dependencies.
- Computes monthly floor, first-month cash, move-in cash (with deposit), per-person share,
  and headroom against a rent/total-cost ceiling without ever assuming unknown fees are 0.
- Derives sensitivity uncertainty intervals naturally from empirical cohort quantiles when
  sibling rooms provide observations, falling back to rent-and-occupant proportional priors
  via configurable UncertaintyPolicy (zero fixed magic VND bounds).
- Performs joint over-cap sensitivity and dominated-candidate pruning (Minimax Regret) to
  rank follow-up questions by genuine decision impact (hypothesis H3).
- Simulation overrides never mutate the F01 preference profile or sibling rooms.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .cost_model import (
    VehicleType,
    component_cost_prior,
    empirical_bayes_interval,
    infer_property_segment,
)
from .domain import FIELD_POLICIES
from .legal_tariffs import audit_electricity_rate
from .smaa_evsi import run_smaa_and_evsi

AnswerSource = Literal["LANDLORD_REPLY", "USER_CHECKED", "LISTING_TEXT"]
BoundsSource = Literal["EMPIRICAL_BAYES", "COMPONENT", "COHORT", "PROPORTIONAL"]
ImpactLevel = Literal[
    "EXCLUDES_AND_FLIPS_TOP2",
    "FLIPS_TOP2",
    "EXCLUDES_CANDIDATE",
    "CLARIFIES_COST",
]


@dataclass(frozen=True)
class UncertaintyPolicy:
    """Configurable proportional priors used ONLY when empirical cohort data is sparse."""

    utilities_low_ratio: float = 0.06
    utilities_high_ratio: float = 0.22
    utilities_occupant_step: float = 0.03
    parking_low_ratio: float = 0.02
    parking_high_ratio: float = 0.06
    rounding_unit_vnd: int = 10_000
    min_cohort_samples: int = 2

    @classmethod
    def from_settings(cls, settings) -> "UncertaintyPolicy":
        return cls(
            utilities_low_ratio=settings.voi_utilities_low_ratio,
            utilities_high_ratio=settings.voi_utilities_high_ratio,
            utilities_occupant_step=settings.voi_utilities_occupant_step,
            parking_low_ratio=settings.voi_parking_low_ratio,
            parking_high_ratio=settings.voi_parking_high_ratio,
        )


DEFAULT_UNCERTAINTY_POLICY = UncertaintyPolicy()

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
    vehicle_type: VehicleType = "MOTORBIKE"
    vehicle_count: int = Field(default=1, ge=0, le=10)
    max_commute_minutes: int | None = Field(default=None, ge=1, le=180)
    criteria_weights: dict[str, float] | None = None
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
    property_type: str | None = None
    electricity_unit_vnd: int | None = None
    commute_minutes: float | None = None
    soft_match_score: float | None = None
    trust_score: float | None = None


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


def _round_vnd(value: float, unit: int) -> int:
    if unit <= 1:
        return max(0, round(value))
    return max(0, int(round(value / unit) * unit))


def _quantile(sorted_vals: list[int], q: float) -> float:
    return _quantile_float([float(v) for v in sorted_vals], q)


def _quantile_float(sorted_vals: list[float], q: float) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = q * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo])


def resolve_uncertainty_bounds(
    field: str,
    offer: OfferFacts,
    all_offers: list[OfferFacts],
    scenario: DecisionScenario,
    policy: UncertaintyPolicy = DEFAULT_UNCERTAINTY_POLICY,
) -> tuple[int, int, BoundsSource]:
    """Infer component-based priors refined by same-segment Empirical Bayes hierarchical shrinkage.

    Replaces linear rent-ratio scaling (which distorted high-rent condos and extrapolated
    3M boarding rooms onto 15M apartments).
    """
    unit = policy.rounding_unit_vnd
    if offer.rent_vnd is None or offer.rent_vnd <= 0:
        return 0, 0, "COMPONENT"

    prior = component_cost_prior(field, offer, scenario, rounding_unit_vnd=unit)
    if prior.high_vnd == 0 and prior.low_vnd == 0:
        return 0, 0, "COMPONENT"

    # Gather observations strictly from sibling offers in the SAME property segment
    # so boarding-room costs never contaminate commercial apartment priors.
    same_segment_samples: list[int] = []
    for peer in all_offers:
        if peer.source_expired or peer.saved_id == offer.saved_id:
            continue
        peer_seg = infer_property_segment(
            peer.property_type, peer.rent_vnd, peer.floor_area_m2, peer.title
        )
        if peer_seg != prior.segment:
            continue
        sim = scenario.simulated_fees.get(peer.saved_id)
        val = getattr(sim, field, None) if sim is not None else None
        if val is None:
            val = _answer_int(peer.recorded_answers, field)
        if val is not None and val >= 0:
            same_segment_samples.append(val)

    if same_segment_samples:
        eb = empirical_bayes_interval(
            prior.mean_vnd,
            prior.prior_tau_vnd,
            prior.obs_sigma_vnd,
            same_segment_samples,
            rounding_unit_vnd=unit,
        )
        return eb.low_vnd, eb.high_vnd, "EMPIRICAL_BAYES"

    return prior.low_vnd, prior.high_vnd, "COMPONENT"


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
            "uncertainty_bounds": {},
            "combined_low_floor_vnd": None,
            "combined_high_floor_vnd": None,
            "joint_exceeds_cap": False,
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
        "uncertainty_bounds": {},
        "combined_low_floor_vnd": high_month_floor,
        "combined_high_floor_vnd": high_month_floor,
        "joint_exceeds_cap": exceeds_cap,
    }


def _attach_joint_uncertainty(
    offer: OfferFacts,
    cashflow: dict,
    all_offers: list[OfferFacts],
    scenario: DecisionScenario,
    policy: UncertaintyPolicy,
) -> dict:
    """Attach cohort/proportional uncertainty bounds and joint worst-case ceiling without mutating floors."""
    floor = cashflow["high_month_floor_vnd"]
    if floor is None or scenario.cost_scope == "RENT_ONLY":
        return cashflow
    bounds: dict[str, dict] = {}
    add_low = 0
    add_high = 0
    for field in ("utilities_vnd", "parking_fee_vnd"):
        if field not in cashflow["missing_cost_items"]:
            continue
        low, high, source = resolve_uncertainty_bounds(field, offer, all_offers, scenario, policy)
        bounds[field] = {"low_vnd": low, "high_vnd": high, "source": source}
        add_low += low
        add_high += high
    combined_low = floor + add_low
    combined_high = floor + add_high
    joint_exceeds = bool(
        scenario.budget_cap_vnd is not None and combined_high > scenario.budget_cap_vnd
    )
    return {
        **cashflow,
        "uncertainty_bounds": bounds,
        "combined_low_floor_vnd": combined_low,
        "combined_high_floor_vnd": combined_high,
        "joint_exceeds_cap": joint_exceeds,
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


_GROUP_PRIORITY = {
    "MATCHES_LISTING": 0,
    "SUGGESTION": 1,
    "NEEDS_VERIFICATION": 2,
    "EXCLUDED": 3,
    "EXPIRED": 4,
}


def _rank_key(entry: dict) -> tuple:
    cash = entry["cashflow"]
    floor = cash["high_month_floor_vnd"]
    area = entry["floor_area_m2"]
    return (
        _GROUP_PRIORITY.get(entry["effective_group"], 5),
        0 if cash["complete"] else 1,
        floor if floor is not None else 10**12,
        -(area if area is not None else 0.0),
        entry["saved_id"],
    )


def _pareto_dominates(better: dict, candidate: dict) -> bool:
    """Return True iff `better` is guaranteed no worse than `candidate` on status, worst-case cost, and area."""
    if better["rank"] >= candidate["rank"]:
        return False
    if _GROUP_PRIORITY.get(better["effective_group"], 5) > _GROUP_PRIORITY.get(
        candidate["effective_group"], 5
    ):
        return False
    if any(g.get("strength") == "HARD" for g in better["remaining_gaps"]):
        return False
    if len(better["remaining_gaps"]) > len(candidate["remaining_gaps"]):
        return False
    cand_floor = candidate["cashflow"]["high_month_floor_vnd"]
    better_worst = better["cashflow"]["combined_high_floor_vnd"]
    if (
        cand_floor is None
        or better_worst is None
        or better["cashflow"]["joint_exceeds_cap"]
        or better_worst > cand_floor
    ):
        return False
    cand_area = candidate["floor_area_m2"]
    better_area = better["floor_area_m2"]
    return not (cand_area is not None and (better_area is None or better_area < cand_area))


def _mark_dominated(entries: list[dict]) -> None:
    """Branch-and-bound Top-2 pruning: flag candidates strictly dominated by >= 2 higher-ranked offers."""
    eligible = [e for e in entries if e["effective_group"] not in {"EXCLUDED", "EXPIRED"}]
    for entry in entries:
        entry["dominated_by"] = None
    for candidate in eligible:
        dominators = [better for better in eligible if _pareto_dominates(better, candidate)]
        if len(dominators) >= 2:
            candidate["dominated_by"] = dominators[0]["saved_id"]


def _attach_minimax_regret(entries: list[dict], scenario: DecisionScenario) -> None:
    """Attach exact worst-case cost regret `max_regret_vnd` (Boutilier Minimax Regret under intervals)."""
    eligible = [
        e
        for e in entries
        if e["effective_group"] not in {"EXCLUDED", "EXPIRED"}
        and e["cashflow"]["high_month_floor_vnd"] is not None
    ]
    for entry in entries:
        entry["max_regret_vnd"] = None

    cap = scenario.budget_cap_vnd if scenario.cost_scope != "RENT_ONLY" else None
    for entry in eligible:
        worst_i = entry["cashflow"]["combined_high_floor_vnd"]
        floor_i = entry["cashflow"]["high_month_floor_vnd"]
        if worst_i is None or floor_i is None:
            continue
        rival_floors = [
            other["cashflow"]["high_month_floor_vnd"]
            for other in eligible
            if other["saved_id"] != entry["saved_id"]
            and other["cashflow"]["high_month_floor_vnd"] is not None
        ]
        best_rival_floor = min(rival_floors) if rival_floors else floor_i
        rival_regret = max(0, worst_i - best_rival_floor)
        cap_regret = max(0, worst_i - cap) if cap is not None else 0
        entry["max_regret_vnd"] = rival_regret + cap_regret


def _select_minimax_regret_choice(entries: list[dict]) -> tuple[str | None, int | None]:
    eligible = [
        e
        for e in entries
        if e["effective_group"] not in {"EXCLUDED", "EXPIRED"}
        and e.get("max_regret_vnd") is not None
    ]
    if not eligible:
        return None, None
    no_hard = [
        e for e in eligible if not any(g.get("strength") == "HARD" for g in e["remaining_gaps"])
    ]
    pool = no_hard or eligible
    best = min(pool, key=lambda e: (e["max_regret_vnd"], e["rank"], e["saved_id"]))
    return best["saved_id"], best["max_regret_vnd"]


def evaluate_ranking(
    offers: list[OfferFacts],
    scenario: DecisionScenario,
    *,
    policy: UncertaintyPolicy = DEFAULT_UNCERTAINTY_POLICY,
    probe_offer_id: str | None = None,
    probe_overrides: dict[str, int | bool] | None = None,
) -> list[dict]:
    entries = []
    for offer in offers:
        overrides = probe_overrides if offer.saved_id == probe_offer_id else None
        cashflow = project_cashflow(offer, scenario, probe_overrides=overrides)
        cashflow = _attach_joint_uncertainty(offer, cashflow, offers, scenario, policy)
        group, gaps = _effective_status(
            offer, cashflow, cost_scope=scenario.cost_scope, probe_overrides=overrides
        )
        elec_alert = (
            None
            if offer.source_expired
            else audit_electricity_rate(offer.electricity_unit_vnd, occupants=scenario.occupants)
        )
        legal_alerts = [elec_alert] if elec_alert else []
        segment = infer_property_segment(
            offer.property_type, offer.rent_vnd, offer.floor_area_m2, offer.title
        )
        entries.append(
            {
                "saved_id": offer.saved_id,
                "title": offer.title,
                "floor_area_m2": offer.floor_area_m2,
                "property_type": offer.property_type,
                "cost_model_segment": segment,
                "commute_minutes": offer.commute_minutes,
                "source_expired": offer.source_expired,
                "effective_group": group,
                "remaining_gaps": gaps,
                "cashflow": cashflow,
                "legal_alerts": legal_alerts,
                "recorded_answers": offer.recorded_answers,
                "can_undo": offer.answer_history_depth > 0,
            }
        )
    entries.sort(key=_rank_key)
    for idx, entry in enumerate(entries, start=1):
        entry["rank"] = idx
    _mark_dominated(entries)
    _attach_minimax_regret(entries, scenario)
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
    joint_risk: bool,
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
    elif joint_risk and budget_cap is not None:
        combined = cashflow["combined_high_floor_vnd"]
        parts.append(
            f"— cộng gộp các khoản thiếu có thể lên tới {combined:,} ₫, vượt trần {budget_cap:,} ₫.".replace(
                ",", "."
            )
        )
    else:
        parts.append(f"— cần làm rõ {label.lower()} để chốt tổng chi phí thực tế.")
    return " ".join(parts)


def _voi_score(
    impact: ImpactLevel,
    *,
    dominated: bool,
    span_vnd: int,
    reference_scale_vnd: int,
    joint_risk: bool,
) -> float:
    """Normalized 0..1 decision-impact score derived purely from sensitivity outcomes."""
    base = {
        "EXCLUDES_AND_FLIPS_TOP2": 0.85,
        "FLIPS_TOP2": 0.65,
        "EXCLUDES_CANDIDATE": 0.50,
        "CLARIFIES_COST": 0.25 if not joint_risk else 0.40,
    }[impact]
    span_bonus = min(0.15, 0.15 * (span_vnd / max(1, reference_scale_vnd)))
    raw = min(1.0, base + span_bonus)
    return round(raw * 0.6 if dominated else raw, 3)


def prioritize_questions(
    offers: list[OfferFacts],
    scenario: DecisionScenario,
    baseline_ranked: list[dict],
    *,
    policy: UncertaintyPolicy = DEFAULT_UNCERTAINTY_POLICY,
    limit: int = 5,
) -> list[dict]:
    """Rank missing questions by data-driven decision impact (H3 Value-of-Information)."""
    base_top2 = _top2_signature(baseline_ranked)
    by_id = {row["saved_id"]: row for row in baseline_ranked}
    candidates: list[dict] = []

    for offer in offers:
        row = by_id[offer.saved_id]
        if row["effective_group"] in {"EXCLUDED", "EXPIRED"}:
            continue
        cashflow = row["cashflow"]
        dominated = row.get("dominated_by") is not None
        ref_scale = scenario.budget_cap_vnd or cashflow["high_month_floor_vnd"] or 1

        # 1. Missing monthly cost components (utilities, parking) when relevant to total cost.
        if scenario.cost_scope != "RENT_ONLY" and cashflow["high_month_floor_vnd"] is not None:
            for field in ("utilities_vnd", "parking_fee_vnd"):
                if field not in cashflow["missing_cost_items"]:
                    continue
                low, high, bounds_source = resolve_uncertainty_bounds(
                    field, offer, offers, scenario, policy
                )
                low_rank = evaluate_ranking(
                    offers,
                    scenario,
                    policy=policy,
                    probe_offer_id=offer.saved_id,
                    probe_overrides={field: low},
                )
                high_rank = evaluate_ranking(
                    offers,
                    scenario,
                    policy=policy,
                    probe_offer_id=offer.saved_id,
                    probe_overrides={field: high},
                )
                high_self = next(r for r in high_rank if r["saved_id"] == offer.saved_id)
                low_self = next(r for r in low_rank if r["saved_id"] == offer.saved_id)
                base_regret = row.get("max_regret_vnd") or 0
                low_regret = low_self.get("max_regret_vnd")
                high_regret = high_self.get("max_regret_vnd")
                post_regrets = [v for v in (low_regret, high_regret) if v is not None]
                regret_reduction = (
                    max(0, base_regret - min(post_regrets)) if post_regrets else max(0, high - low)
                )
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
                joint_risk = bool(cashflow.get("joint_exceeds_cap"))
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
                        "joint_risk": joint_risk,
                        "dominated": dominated,
                        "probe_bounds_vnd": [low, high],
                        "bounds_source": bounds_source,
                        "regret_reduction_vnd": regret_reduction,
                        "voi_score": _voi_score(
                            impact,
                            dominated=dominated,
                            span_vnd=max(regret_reduction, high - low),
                            reference_scale_vnd=ref_scale,
                            joint_risk=joint_risk,
                        ),
                        "current_rank": row["rank"],
                        "explanation": _explain_cost_question(
                            offer.title,
                            field,
                            cashflow,
                            (low, high),
                            budget_cap=scenario.budget_cap_vnd,
                            excludes=excludes,
                            flips_top2=flips_top2,
                            joint_risk=joint_risk,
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
                policy=policy,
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
                    "joint_risk": False,
                    "dominated": dominated,
                    "probe_bounds_vnd": None,
                    "bounds_source": None,
                    "regret_reduction_vnd": row.get("max_regret_vnd"),
                    "voi_score": _voi_score(
                        impact,
                        dominated=dominated,
                        span_vnd=ref_scale,
                        reference_scale_vnd=ref_scale,
                        joint_risk=False,
                    ),
                    "current_rank": row["rank"],
                    "explanation": (
                        f"“{offer.title}” chưa rõ tiêu chí bắt buộc “{policy_label}”; nếu không đạt sẽ bị loại"
                        + (" và làm đổi Top 2." if flips_top2 else " khỏi danh sách ứng viên.")
                    ),
                }
            )

    candidates.sort(
        key=lambda q: (
            1 if q["dominated"] else 0,
            -_IMPACT_PRIORITY[q["impact"]],
            -q["voi_score"],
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
    policy: UncertaintyPolicy = DEFAULT_UNCERTAINTY_POLICY,
    question_limit: int = 5,
) -> dict:
    active_scenario = scenario or default_scenario_from_profile(profile)
    ranked = evaluate_ranking(offers, active_scenario, policy=policy)
    questions = prioritize_questions(
        offers, active_scenario, ranked, policy=policy, limit=question_limit
    )
    top2 = [
        {"saved_id": r["saved_id"], "title": r["title"], "rank": r["rank"]}
        for r in ranked
        if r["effective_group"] not in {"EXCLUDED", "EXPIRED"}
    ][:2]
    minimax_id, minimax_vnd = _select_minimax_regret_choice(ranked)
    smaa_result = run_smaa_and_evsi(offers, ranked, active_scenario)
    per_offer_smaa = smaa_result["per_offer"]
    for row in ranked:
        row["smaa"] = per_offer_smaa.get(row["saved_id"])
    all_legal_alerts = [
        {**alert, "saved_id": r["saved_id"], "offer_title": r["title"]}
        for r in ranked
        for alert in (r.get("legal_alerts") or [])
    ]
    return {
        "versions": profile["versions"],
        "scenario": active_scenario.model_dump(),
        "ranked_offers": ranked,
        "top2": top2,
        "minimax_regret_id": minimax_id,
        "minimax_regret_vnd": minimax_vnd,
        "questions": questions,
        "legal_alerts": all_legal_alerts,
        "smaa": {
            "samples": smaa_result["samples"],
            "copula_rho": smaa_result["copula_rho"],
            "recommended_id": smaa_result["recommended_id"],
            "evpi_vnd": smaa_result["evpi_vnd"],
        },
        "bundled_questions": smaa_result["bundled_questions"],
    }
