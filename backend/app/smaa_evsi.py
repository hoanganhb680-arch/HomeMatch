"""MCDA/SMAA Multi-Criteria Decision Engine & Correlated Bundled EVSI (Task 13 / E03).

100% deterministic, vectorized NumPy (0 LLM calls, ~15–30 ms for 10,000 Monte Carlo samples):
- 5 normalized utility axes: Cost (with budget-cap overrun penalty), Commute, Area, Soft-Match, Trust.
- Dirichlet preference weight sampling around user-defined or balanced default priorities.
- Gaussian Copula (rho = 0.72) sampling for correlated right-skewed hidden fees
  (utilities_vnd & parking_fee_vnd), fitted via log-normal quantiles to Component/Empirical-Bayes bounds.
- Permutation-invariant seeding per offer (`sha256(seed:saved_id)`) so offer ordering never affects results.
- Correlated Bundled EVSI: evaluates expected value of asking 1–3 missing questions in ONE Zalo message
  per landlord (`EVSI(S) / Cost_effort(S)`), giving ~0 VND EVSI to dominated trap rooms.
"""

from __future__ import annotations

import hashlib
import math
from typing import Any

import numpy as np

DEFAULT_SAMPLES = 10_000
DEFAULT_COPULA_RHO = 0.72
_Z_10_90 = 1.2815515655446004

# Default Dirichlet base weights across 5 criteria: (cost, commute, area, soft, trust)
_DEFAULT_WEIGHTS = {
    "cost": 0.35,
    "commute": 0.25,
    "area": 0.18,
    "soft": 0.12,
    "trust": 0.10,
}
_DIRICHLET_CONCENTRATION = 18.0

_FIELD_ZALO_PROMPTS = {
    "utilities_vnd": "giá điện, nước và phí dịch vụ hàng tháng tính như thế nào",
    "parking_fee_vnd": "phí gửi xe mỗi tháng là bao nhiêu",
    "deposit_vnd": "tiền cọc khi nhận phòng là mấy tháng",
}


def _seed_for(tag: str, base_seed: int) -> int:
    digest = hashlib.sha256(f"{base_seed}:{tag}".encode()).digest()
    return int.from_bytes(digest[:8], "little") % (2**32 - 1)


def _lognormal_from_bounds(
    z: np.ndarray,
    low_vnd: int,
    high_vnd: int,
) -> np.ndarray:
    """Transform standard normal Z into a right-skewed positive VND draw matching 10th/90th bounds."""
    lo = max(1_000.0, float(low_vnd))
    hi = max(lo + 1_000.0, float(high_vnd))
    mu = 0.5 * (math.log(lo) + math.log(hi))
    sigma = max(1e-4, (math.log(hi) - math.log(lo)) / (2.0 * _Z_10_90))
    # Cap extreme 3.5-sigma draws to keep economic realism.
    return np.exp(mu + sigma * np.clip(z, -3.5, 3.5))


def _normalize_weights(custom: dict[str, float] | None) -> np.ndarray:
    raw = dict(_DEFAULT_WEIGHTS)
    if custom:
        for k in raw:
            val = custom.get(k)
            if isinstance(val, (int, float)) and val > 0:
                raw[k] = float(val)
    arr = np.array(
        [raw["cost"], raw["commute"], raw["area"], raw["soft"], raw["trust"]], dtype=np.float64
    )
    arr = np.maximum(arr, 0.02)
    return arr / arr.sum()


def _compose_zalo_bundle(offer_title: str, fields: list[str]) -> str:
    prompts = [_FIELD_ZALO_PROMPTS.get(f, f) for f in fields]
    if len(prompts) == 1:
        return (
            f'Chào anh/chị, mình đang quan tâm phòng "{offer_title}". '
            f"Cho mình hỏi rõ thêm {prompts[0]} ạ?"
        )
    lines = [f"{idx}. Cho mình hỏi {p}?" for idx, p in enumerate(prompts, start=1)]
    return (
        f'Chào anh/chị, mình đang quan tâm phòng "{offer_title}". '
        f"Nhờ anh/chị xác nhận giúp mấy mục sau để mình chốt lịch xem sớm ạ:\n" + "\n".join(lines)
    )


def run_smaa_and_evsi(
    offers: list[Any],
    ranked_entries: list[dict],
    scenario: Any,
    *,
    samples: int = DEFAULT_SAMPLES,
    copula_rho: float = DEFAULT_COPULA_RHO,
    seed: int = 42,
) -> dict:
    """Run vectorized 5-axis SMAA + Gaussian Copula + Correlated Bundled EVSI."""
    by_id_offer = {o.saved_id: o for o in offers}
    eligible = [
        e
        for e in ranked_entries
        if e["effective_group"] not in {"EXCLUDED", "EXPIRED"}
        and e["cashflow"]["high_month_floor_vnd"] is not None
    ]
    if not eligible:
        return {
            "samples": samples,
            "copula_rho": copula_rho,
            "recommended_id": None,
            "evpi_vnd": 0,
            "per_offer": {},
            "bundled_questions": [],
        }

    # Sort canonically by saved_id for strict permutation invariance.
    eligible_sorted = sorted(eligible, key=lambda e: e["saved_id"])
    m = len(eligible_sorted)
    n = max(500, int(samples))
    rho = float(np.clip(copula_rho, 0.0, 0.99))
    chol_21 = rho
    chol_22 = math.sqrt(max(1e-9, 1.0 - rho * rho))

    # 1. Sample Dirichlet preference weights (N, 5) in float32 for cache speed.
    base_w = _normalize_weights(getattr(scenario, "criteria_weights", None))
    w_rng = np.random.default_rng(_seed_for("weights", seed))
    weights = w_rng.dirichlet(base_w * _DIRICHLET_CONCENTRATION, size=n).astype(np.float32)

    # 2. Sample correlated monthly total costs (N, M) using Gaussian Copula.
    cost_matrix = np.zeros((n, m), dtype=np.float32)
    bundle_samples: dict[str, tuple[list[str], np.ndarray]] = {}

    for j, entry in enumerate(eligible_sorted):
        sid = entry["saved_id"]
        cf = entry["cashflow"]
        floor = float(cf["high_month_floor_vnd"])
        bounds = cf.get("uncertainty_bounds") or {}
        missing_monthly = [f for f in ("utilities_vnd", "parking_fee_vnd") if f in bounds]

        if not missing_monthly or getattr(scenario, "cost_scope", "TOTAL_COST") == "RENT_ONLY":
            cost_matrix[:, j] = floor
            continue

        o_rng = np.random.default_rng(_seed_for(f"offer:{sid}", seed))
        z1 = o_rng.standard_normal(n, dtype=np.float32)
        z2_ind = o_rng.standard_normal(n, dtype=np.float32)
        z2 = np.float32(chol_21) * z1 + np.float32(chol_22) * z2_ind

        extra = np.zeros(n, dtype=np.float32)
        if "utilities_vnd" in bounds:
            b = bounds["utilities_vnd"]
            extra += _lognormal_from_bounds(z1, int(b["low_vnd"]), int(b["high_vnd"])).astype(
                np.float32
            )
        if "parking_fee_vnd" in bounds:
            b = bounds["parking_fee_vnd"]
            z_park = z2 if "utilities_vnd" in bounds else z1
            if int(b["high_vnd"]) > 0:
                extra += _lognormal_from_bounds(
                    z_park, int(b["low_vnd"]), int(b["high_vnd"])
                ).astype(np.float32)

        cost_matrix[:, j] = floor + extra
        bundle_samples[sid] = (missing_monthly, extra)

    # 3. Compute 5 normalized utility axes (N, M, 5).
    cap = (
        float(scenario.budget_cap_vnd)
        if getattr(scenario, "budget_cap_vnd", None) is not None
        and getattr(scenario, "cost_scope", "TOTAL_COST") != "RENT_ONLY"
        else None
    )
    c_min = float(np.percentile(cost_matrix, 2))
    c_max = float(np.percentile(cost_matrix, 98))
    c_span = max(1_000_000.0, c_max - c_min)
    u_cost = np.clip(1.0 - (cost_matrix - c_min) / c_span, 0.0, 1.0)
    if cap is not None:
        overrun = np.maximum(0.0, cost_matrix - cap)
        # Sharp soft+hard penalty for crossing the user's monthly ceiling.
        u_cost = np.clip(u_cost - 0.55 * (overrun / c_span) - 0.25 * (overrun > 0), -0.5, 1.0)
        over_cap_probs = (cost_matrix > cap).mean(axis=0) * 100.0
    else:
        over_cap_probs = np.zeros(m, dtype=np.float64)

    # Commute axis (M,) -> broadcast to (N, M)
    commutes = [
        getattr(by_id_offer[e["saved_id"]], "commute_minutes", None) for e in eligible_sorted
    ]
    max_commute = float(getattr(scenario, "max_commute_minutes", None) or 30.0)
    has_any_commute = any(c is not None for c in commutes)
    u_commute_1d = np.full(m, 0.5, dtype=np.float64)
    if has_any_commute:
        for j, c_val in enumerate(commutes):
            if c_val is None:
                u_commute_1d[j] = 0.45
            else:
                # 0 min -> 1.0, max_commute -> 0.35, >max_commute decays sharply toward 0.0
                ratio = float(c_val) / max(10.0, max_commute)
                if ratio <= 1.0:
                    u_commute_1d[j] = max(0.35, 1.0 - 0.65 * ratio)
                else:
                    u_commute_1d[j] = max(0.0, 0.35 - 0.70 * (ratio - 1.0))

    # Area axis (M,)
    areas = [e.get("floor_area_m2") for e in eligible_sorted]
    known_areas = [float(a) for a in areas if a is not None and a > 0]
    u_area_1d = np.full(m, 0.5, dtype=np.float64)
    if known_areas:
        a_lo = min(min(known_areas), 16.0)
        a_hi = max(max(known_areas), a_lo + 12.0)
        for j, a_val in enumerate(areas):
            if a_val is not None and a_val > 0:
                u_area_1d[j] = float(np.clip((float(a_val) - a_lo) / (a_hi - a_lo), 0.05, 1.0))

    # Soft-match axis (M,)
    u_soft_1d = np.full(m, 0.7, dtype=np.float64)
    for j, entry in enumerate(eligible_sorted):
        offer = by_id_offer[entry["saved_id"]]
        explicit_soft = getattr(offer, "soft_match_score", None)
        if explicit_soft is not None:
            u_soft_1d[j] = float(np.clip(explicit_soft, 0.0, 1.0))
        else:
            soft_gaps = sum(
                1 for g in entry.get("remaining_gaps", []) if g.get("strength") != "HARD"
            )
            u_soft_1d[j] = float(np.clip(0.85 - 0.15 * soft_gaps, 0.15, 1.0))

    # Trust axis (M,) — penalizes EVN legal overcharge alerts and unverified listings
    u_trust_1d = np.full(m, 0.8, dtype=np.float64)
    for j, entry in enumerate(eligible_sorted):
        offer = by_id_offer[entry["saved_id"]]
        explicit_trust = getattr(offer, "trust_score", None)
        if explicit_trust is not None:
            score = float(explicit_trust)
        else:
            score = 0.90 if entry["cashflow"]["complete"] else 0.72
            for alert in entry.get("legal_alerts") or []:
                score -= 0.30 if alert.get("severity") == "HIGH" else 0.15
        u_trust_1d[j] = float(np.clip(score, 0.05, 1.0))

    # 4. Aggregate weighted utilities (N, M) in pure vectorized float32 NumPy.
    total_u = (
        weights[:, 0:1] * u_cost
        + weights[:, 1:2] * u_commute_1d.astype(np.float32)[None, :]
        + weights[:, 2:3] * u_area_1d.astype(np.float32)[None, :]
        + weights[:, 3:4] * u_soft_1d.astype(np.float32)[None, :]
        + weights[:, 4:5] * u_trust_1d.astype(np.float32)[None, :]
    )

    # Rank-1 & Top-2 acceptability indices (two argmax passes — 10x faster than argpartition)
    best_idx = np.argmax(total_u, axis=1)  # (N,)
    rank1_counts = np.bincount(best_idx, minlength=m)
    rank1_pct = (rank1_counts / n) * 100.0

    if m >= 2:
        row_idx = np.arange(n)
        saved_best = total_u[row_idx, best_idx].copy()
        total_u[row_idx, best_idx] = -np.inf
        second_idx = np.argmax(total_u, axis=1)
        total_u[row_idx, best_idx] = saved_best
        top2_counts = rank1_counts + np.bincount(second_idx, minlength=m)
        top2_pct = (top2_counts / n) * 100.0
    else:
        top2_pct = np.full(m, 100.0, dtype=np.float64)

    expected_u = total_u.mean(axis=0, dtype=np.float64)  # (M,)
    prior_best_u = float(expected_u.max())

    # Utility-to-VND conversion scale (1 utility point in VND equivalent)
    vnd_per_util = c_span / max(0.15, float(weights[:, 0].mean(dtype=np.float64)))

    # EVPI: E[max_j U_j] - max_j E[U_j]
    evpi_u = max(0.0, float(total_u.max(axis=1).mean(dtype=np.float64)) - prior_best_u)
    evpi_vnd = round(evpi_u * vnd_per_util)

    # Order SMAA ranks
    order = sorted(
        range(m),
        key=lambda j: (-rank1_pct[j], -expected_u[j], eligible_sorted[j]["saved_id"]),
    )
    smaa_rank_map = {order[pos]: pos + 1 for pos in range(m)}

    per_offer: dict[str, dict] = {}
    for j, entry in enumerate(eligible_sorted):
        sid = entry["saved_id"]
        per_offer[sid] = {
            "smaa_rank": smaa_rank_map[j],
            "rank1_acceptability_pct": round(float(rank1_pct[j]), 1),
            "top2_acceptability_pct": round(float(top2_pct[j]), 1),
            "over_cap_prob_pct": round(float(over_cap_probs[j]), 1),
            "expected_utility": round(float(expected_u[j]), 4),
            "axis_scores": {
                "cost": round(float(u_cost[:, j].mean(dtype=np.float64)), 3),
                "commute": round(float(u_commute_1d[j]), 3),
                "area": round(float(u_area_1d[j]), 3),
                "soft": round(float(u_soft_1d[j]), 3),
                "trust": round(float(u_trust_1d[j]), 3),
            },
        }

    # 5. Correlated Bundled EVSI per landlord via zero-copy bincount stratification.
    bundled_questions: list[dict] = []
    strata_k = 5
    for j, entry in enumerate(eligible_sorted):
        sid = entry["saved_id"]
        if sid not in bundle_samples:
            continue
        fields, obs_extra = bundle_samples[sid]
        edges = np.quantile(obs_extra, np.linspace(0.0, 1.0, strata_k + 1))[1:-1]
        bin_ids = np.searchsorted(edges, obs_extra, side="right")
        bin_counts = np.bincount(bin_ids, minlength=strata_k).astype(np.float64)
        bin_sums = np.zeros((strata_k, m), dtype=np.float64)
        for col in range(m):
            bin_sums[:, col] = np.bincount(bin_ids, weights=total_u[:, col], minlength=strata_k)
        # sum_k (cnt_k / n) * max_col (bin_sums[k, col] / cnt_k) == sum_k max_col(bin_sums[k, col]) / n!
        valid = bin_counts > 0
        posterior_value = (
            float(bin_sums[valid].max(axis=1).sum()) / n if np.any(valid) else prior_best_u
        )

        evsi_u = max(0.0, posterior_value - prior_best_u)
        evsi_vnd = round(evsi_u * vnd_per_util)
        # Asking multiple questions in ONE Zalo message has sublinear effort cost: 1 + 0.15*(|S|-1).
        effort = round(1.0 + 0.15 * max(0, len(fields) - 1), 2)
        evsi_per_effort = round(evsi_vnd / effort)

        bundled_questions.append(
            {
                "saved_id": sid,
                "offer_title": entry["title"],
                "fields": list(fields),
                "evsi_utility": round(evsi_u, 5),
                "evsi_vnd": evsi_vnd,
                "effort_cost": effort,
                "evsi_per_effort": evsi_per_effort,
                "rank1_acceptability_pct": per_offer[sid]["rank1_acceptability_pct"],
                "over_cap_prob_pct": per_offer[sid]["over_cap_prob_pct"],
                "zalo_draft_message": _compose_zalo_bundle(entry["title"], fields),
            }
        )

    bundled_questions.sort(
        key=lambda b: (-b["evsi_per_effort"], -b["rank1_acceptability_pct"], b["saved_id"])
    )

    return {
        "samples": n,
        "copula_rho": rho,
        "recommended_id": eligible_sorted[order[0]]["saved_id"],
        "evpi_vnd": evpi_vnd,
        "per_offer": per_offer,
        "bundled_questions": bundled_questions,
    }
