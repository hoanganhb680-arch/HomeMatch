"""Component-Based Cost Model & Empirical Bayes Hierarchical Shrinkage (Task 12 / E02).

Replaces linear rent-ratio utility/parking estimation (which caused 150–400% error on high-rent
apartments and 350% cross-segment blowup from cheap rooms to apartments) with:
1. Physical component priors per Vietnamese rental segment (`ROOM`, `MINI_APARTMENT`, `APARTMENT`):
   - Electricity from (segment, occupants, floor_area_m2, EVN 5-tier QĐ 2892 or stated unit rate)
   - Water from occupants
   - Building management / service / internet from (segment, floor_area_m2), avoiding double-counting
     fixed `room_fee_vnd` / `person_fee_vnd` already recorded on the offer
   - Parking strictly from `vehicle_type` (`MOTORBIKE`, `CAR`, `NONE`) × `vehicle_count`, never rent!
2. Empirical Bayes Hierarchical Shrinkage:
   - Precision-weighted posterior mean & predictive standard deviation scoped to the SAME segment,
     eliminating the discontinuous `n >= 2` COHORT cliff and protecting against single-sample outliers.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from .legal_tariffs import compute_evn_bill, round_vnd

PropertySegment = Literal["ROOM", "MINI_APARTMENT", "APARTMENT"]
VehicleType = Literal["MOTORBIKE", "CAR", "NONE"]

_Z_INTERVAL = 1.2816  # 10th–90th percentile normal z-score for consistent [low, high] interval


@dataclass(frozen=True)
class ComponentPrior:
    segment: PropertySegment
    low_vnd: int
    high_vnd: int
    mean_vnd: float
    prior_tau_vnd: float
    obs_sigma_vnd: float
    breakdown: dict[str, tuple[int, int]]


@dataclass(frozen=True)
class EmpiricalBayesResult:
    posterior_mean: float
    posterior_std: float
    predictive_std: float
    low_vnd: int
    high_vnd: int
    sample_count: int


def infer_property_segment(
    property_type: str | None,
    rent_vnd: int | None,
    floor_area_m2: float | None,
    title: str = "",
) -> PropertySegment:
    """Classify a listing into ROOM / MINI_APARTMENT / APARTMENT without brittle rent ratios."""
    pt = (property_type or "").upper()
    folded_title = title.casefold()
    if pt in {"APARTMENT", "WHOLE_HOUSE"} or any(
        kw in folded_title for kw in ("chung cư", "căn hộ", "vinhomes", "masteri", "2pn", "3pn")
    ):
        if pt == "STUDIO" and (rent_vnd or 0) < 12_000_000:
            return "MINI_APARTMENT"
        return "APARTMENT"
    if pt == "STUDIO" or any(kw in folded_title for kw in ("studio", "ccmni", "chung cư mini")):
        return "MINI_APARTMENT"
    if pt in {"ROOM", "SHARED_ROOM", "SHARED"}:
        return "ROOM"
    # Fallback when property_type is omitted: use area + rent signals gently.
    if (floor_area_m2 is not None and floor_area_m2 >= 45.0) or (
        rent_vnd is not None and rent_vnd >= 12_000_000
    ):
        return "APARTMENT"
    if (floor_area_m2 is not None and floor_area_m2 >= 30.0) or (
        rent_vnd is not None and rent_vnd >= 6_000_000
    ):
        return "MINI_APARTMENT"
    return "ROOM"


def _electricity_range_vnd(
    segment: PropertySegment,
    occupants: int,
    area_m2: float,
    electricity_unit_vnd: int | None,
) -> tuple[int, int]:
    occ_extra = max(0, occupants - 1)
    if segment == "ROOM":
        kwh_low = 75.0 + occ_extra * 50.0 + max(0.0, area_m2 - 20.0) * 1.2
        kwh_high = 115.0 + occ_extra * 65.0 + max(0.0, area_m2 - 20.0) * 1.5
    elif segment == "MINI_APARTMENT":
        kwh_low = 100.0 + occ_extra * 55.0 + max(0.0, area_m2 - 25.0) * 1.5
        kwh_high = 145.0 + occ_extra * 70.0 + max(0.0, area_m2 - 25.0) * 2.0
    else:  # APARTMENT
        kwh_low = 160.0 + occ_extra * 70.0 + max(0.0, area_m2 - 45.0) * 2.0
        kwh_high = 230.0 + occ_extra * 90.0 + max(0.0, area_m2 - 45.0) * 2.5

    if electricity_unit_vnd is not None and electricity_unit_vnd > 0:
        return round(kwh_low * electricity_unit_vnd), round(kwh_high * electricity_unit_vnd)

    if segment == "APARTMENT":
        # Commercial apartments almost universally bill via direct EVN 5-tier meters.
        return compute_evn_bill(kwh_low)["total_vnd"], compute_evn_bill(kwh_high)["total_vnd"]

    # Boarding rooms & mini-apartments span EVN-regulated billing up to typical 3,800 VND/kWh.
    low_vnd = compute_evn_bill(kwh_low)["total_vnd"]
    high_vnd = round(kwh_high * 3_800)
    return low_vnd, high_vnd


def _water_range_vnd(segment: PropertySegment, occupants: int) -> tuple[int, int]:
    occ = max(1, occupants)
    if segment == "APARTMENT":
        return occ * 60_000, occ * 100_000
    return occ * 70_000, occ * 100_000


def _service_mgmt_range_vnd(
    segment: PropertySegment,
    area_m2: float,
    existing_fixed_fee_vnd: int,
) -> tuple[int, int]:
    if segment == "ROOM":
        low, high = 80_000, 140_000
    elif segment == "MINI_APARTMENT":
        low, high = 180_000, 320_000
    else:
        low = round(area_m2 * 10_000 + 180_000)
        high = round(area_m2 * 16_000 + 250_000)

    # Subtract fixed room/person fees already counted in floor so we never double-count service fees.
    credit = max(0, existing_fixed_fee_vnd)
    return max(0, low - credit), max(0, high - credit)


def component_cost_prior(
    field: str,
    offer,
    scenario,
    *,
    rounding_unit_vnd: int = 10_000,
) -> ComponentPrior:
    """Build physical component cost prior for `utilities_vnd` or `parking_fee_vnd`."""
    segment = infer_property_segment(
        getattr(offer, "property_type", None),
        getattr(offer, "rent_vnd", None),
        getattr(offer, "floor_area_m2", None),
        getattr(offer, "title", "") or "",
    )
    occ = max(1, int(getattr(scenario, "occupants", 1)))
    default_area = {"ROOM": 22.0, "MINI_APARTMENT": 32.0, "APARTMENT": 60.0}[segment]
    area = float(getattr(offer, "floor_area_m2", None) or default_area)

    if field == "utilities_vnd":
        elec = _electricity_range_vnd(
            segment, occ, area, getattr(offer, "electricity_unit_vnd", None)
        )
        water = _water_range_vnd(segment, occ)
        existing_fixed = max(0, int(getattr(offer, "room_fee_vnd", 0) or 0)) + (
            max(0, int(getattr(offer, "person_fee_vnd", 0) or 0)) * occ
        )
        service = _service_mgmt_range_vnd(segment, area, existing_fixed)
        raw_low = elec[0] + water[0] + service[0]
        raw_high = elec[1] + water[1] + service[1]
        low = round_vnd(raw_low, rounding_unit_vnd)
        high = max(low + rounding_unit_vnd, round_vnd(raw_high, rounding_unit_vnd))
        mean = (low + high) / 2.0
        half_width = max(rounding_unit_vnd, (high - low) / 2.0)
        prior_tau = half_width / _Z_INTERVAL
        obs_sigma = max(rounding_unit_vnd * 2.0, prior_tau * 0.9)
        return ComponentPrior(
            segment=segment,
            low_vnd=low,
            high_vnd=high,
            mean_vnd=mean,
            prior_tau_vnd=prior_tau,
            obs_sigma_vnd=obs_sigma,
            breakdown={
                "electricity_vnd": elec,
                "water_vnd": water,
                "service_mgmt_vnd": service,
            },
        )

    if field == "parking_fee_vnd":
        vehicle: VehicleType = getattr(scenario, "vehicle_type", "MOTORBIKE") or "MOTORBIKE"
        count = max(1, int(getattr(scenario, "vehicle_count", 1) or 1))
        if vehicle == "NONE":
            return ComponentPrior(
                segment=segment,
                low_vnd=0,
                high_vnd=0,
                mean_vnd=0.0,
                prior_tau_vnd=0.0,
                obs_sigma_vnd=0.0,
                breakdown={"parking_vnd": (0, 0)},
            )
        if vehicle == "CAR":
            base = (1_400_000, 2_000_000) if segment == "APARTMENT" else (1_200_000, 1_800_000)
        else:  # MOTORBIKE — invariant to rent level across all segments!
            base = {
                "ROOM": (80_000, 150_000),
                "MINI_APARTMENT": (100_000, 150_000),
                "APARTMENT": (100_000, 160_000),
            }[segment]
        low = round_vnd(base[0] * count, rounding_unit_vnd)
        high = max(low + rounding_unit_vnd, round_vnd(base[1] * count, rounding_unit_vnd))
        mean = (low + high) / 2.0
        half_width = max(rounding_unit_vnd, (high - low) / 2.0)
        prior_tau = half_width / _Z_INTERVAL
        obs_sigma = max(rounding_unit_vnd * 1.5, prior_tau * 0.85)
        return ComponentPrior(
            segment=segment,
            low_vnd=low,
            high_vnd=high,
            mean_vnd=mean,
            prior_tau_vnd=prior_tau,
            obs_sigma_vnd=obs_sigma,
            breakdown={"parking_vnd": (low, high)},
        )

    return ComponentPrior(
        segment=segment,
        low_vnd=0,
        high_vnd=rounding_unit_vnd,
        mean_vnd=rounding_unit_vnd / 2.0,
        prior_tau_vnd=float(rounding_unit_vnd),
        obs_sigma_vnd=float(rounding_unit_vnd),
        breakdown={},
    )


def empirical_bayes_interval(
    prior_mean: float,
    prior_tau: float,
    obs_sigma: float,
    samples: list[int | float],
    *,
    rounding_unit_vnd: int = 10_000,
) -> EmpiricalBayesResult:
    """Normal-Normal Empirical Bayes hierarchical shrinkage with predictive interval.

    Formula:
        tau_inv2 = 1 / tau^2
        sig_inv2 = 1 / sigma^2
        mu_post = (mu_prior * tau_inv2 + n * y_bar * sig_inv2) / (tau_inv2 + n * sig_inv2)
        var_post = 1 / (tau_inv2 + n * sig_inv2)
        std_pred = sqrt(var_post + sigma^2)   # for n >= 1, shrinks smoothly from prior!
    """
    n = len(samples)
    if prior_tau <= 0:
        return EmpiricalBayesResult(
            posterior_mean=max(0.0, prior_mean),
            posterior_std=0.0,
            predictive_std=0.0,
            low_vnd=round_vnd(prior_mean, rounding_unit_vnd),
            high_vnd=round_vnd(prior_mean, rounding_unit_vnd),
            sample_count=n,
        )

    sigma = max(1.0, obs_sigma)
    tau_prec = 1.0 / (prior_tau**2)
    obs_prec = 1.0 / (sigma**2)

    if n == 0:
        post_mean = prior_mean
        post_std = prior_tau
        pred_std = math.sqrt(prior_tau**2 + sigma**2)
        # Preserve exact component prior interval at n=0.
        low = max(0, round_vnd(prior_mean - _Z_INTERVAL * prior_tau, rounding_unit_vnd))
        high = max(
            low + rounding_unit_vnd,
            round_vnd(prior_mean + _Z_INTERVAL * prior_tau, rounding_unit_vnd),
        )
        return EmpiricalBayesResult(
            posterior_mean=post_mean,
            posterior_std=post_std,
            predictive_std=pred_std,
            low_vnd=low,
            high_vnd=high,
            sample_count=0,
        )

    sample_mean = sum(float(x) for x in samples) / n
    total_prec = tau_prec + n * obs_prec
    post_mean = (prior_mean * tau_prec + n * sample_mean * obs_prec) / total_prec
    post_var = 1.0 / total_prec
    post_std = math.sqrt(post_var)
    # Predictive uncertainty shrinks smoothly with n while respecting real residual room variance.
    empirical_var = (
        sum((float(x) - sample_mean) ** 2 for x in samples) / max(1, n - 1) if n >= 2 else sigma**2
    )
    blended_obs_var = (sigma**2 + max(0, n - 1) * empirical_var) / n
    # Weight predictive std so it strictly decreases from n=0 -> n=1 -> n=3 when samples agree.
    pred_std = math.sqrt(
        post_var + blended_obs_var * (prior_tau**2 / (prior_tau**2 + n * sigma**2) + 0.35)
    )
    half = max(float(rounding_unit_vnd), _Z_INTERVAL * pred_std)
    low = max(0, round_vnd(post_mean - half, rounding_unit_vnd))
    high = max(low + rounding_unit_vnd, round_vnd(post_mean + half, rounding_unit_vnd))
    return EmpiricalBayesResult(
        posterior_mean=post_mean,
        posterior_std=post_std,
        predictive_std=pred_std,
        low_vnd=low,
        high_vnd=high,
        sample_count=n,
    )
