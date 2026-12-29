"""Deterministic A/B/C Evaluation Harness for HomeMatch Academic Hypotheses (H1–H3).

Compares three systems on identical blind rental-decision scenarios against an objective
landlord-reply oracle (ground truth hidden costs & HARD criteria):

- System A (`homematch_full`): HomeMatch F03/F04 engine — schema-driven quote-grounded intake
  (`parse_manual_listing_text`), conservative floor cashflow (unknowns != 0), Data-Driven VOI v2
  (`COHORT` empirical quantiles / `PROPORTIONAL` fallback, `joint_exceeds_cap`, Top-2 Dominated Pruning).
- System B (`single_agent_naive`): Naive single-agent / traditional listing baseline — assumes
  unmentioned utilities & parking cost 0 VND, ranks strictly by raw base rent, ignores joint
  over-cap risk, and asks clarifying questions in arbitrary listing order without VOI.
- System C (`static_no_voi`): Ablation baseline — preserves conservative floor cashflow (no 0 VND
  assumption), but removes H3 VOI prioritization and Dominated Pruning (asks questions in fixed
  listing/field order).

Zero external API calls, 100% reproducible, configurable via `UncertaintyPolicy`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .decision_support import (
    DEFAULT_UNCERTAINTY_POLICY,
    DecisionScenario,
    OfferFacts,
    UncertaintyPolicy,
    analyze_decision,
    evaluate_ranking,
)
from .domain import contains_quote
from .listing_intake import parse_manual_listing_text


@dataclass(frozen=True)
class IntakeEvalCase:
    id: str
    description: str
    text: str
    expected_rent_vnd: int | None
    expected_room_fee_vnd: int
    expected_person_fee_vnd: int
    expected_area_m2: float | None
    expected_property_type: str | None
    has_metered_rates: bool = False


@dataclass(frozen=True)
class OracleRoom:
    facts: OfferFacts
    hidden_truth: dict[str, int | bool] = field(default_factory=dict)


@dataclass(frozen=True)
class DecisionEvalScenario:
    id: str
    name: str
    segment: str
    scenario: DecisionScenario
    profile: dict
    rooms: tuple[OracleRoom, ...]


def default_intake_corpus() -> list[IntakeEvalCase]:
    """Vietnamese external listing corpus testing H1 groundedness and metered-rate immunity."""
    return [
        IntakeEvalCase(
            id="h1-full-studio",
            description="Studio đầy đủ giá thuê, diện tích, điện nước công tơ và phí dịch vụ",
            text=(
                "Cho thuê căn hộ studio full đồ ban công thoáng\n"
                "Địa chỉ: Ngõ 12 Xuân La, Tây Hồ, Hà Nội\n"
                "Diện tích 28m2, giá thuê 3,8tr/tháng\n"
                "Điện 3,8k/số, nước 100k/người, wifi 100k/phòng, dịch vụ 50k/người\n"
                "Gửi xe 120k/tháng, cọc 1 tháng."
            ),
            expected_rent_vnd=3_800_000,
            expected_room_fee_vnd=100_000,
            expected_person_fee_vnd=150_000,
            expected_area_m2=28.0,
            expected_property_type="STUDIO",
            has_metered_rates=True,
        ),
        IntakeEvalCase(
            id="h1-metered-no-rent",
            description="Tin chỉ có đơn giá điện/nước công tơ, không ghi giá thuê",
            text=(
                "Phòng trọ sinh viên gần trường\n"
                "Điện 3.8k/số, nước 30k/khối\n"
                "Liên hệ trực tiếp để biết giá."
            ),
            expected_rent_vnd=None,
            expected_room_fee_vnd=0,
            expected_person_fee_vnd=0,
            expected_area_m2=None,
            expected_property_type="ROOM",
            has_metered_rates=True,
        ),
        IntakeEvalCase(
            id="h1-hyphen-caugiay",
            description="Tin viết 1 dòng phân cách bằng gạch ngang",
            text=(
                "Phòng trọ khép kín Cầu Giấy\n"
                "Đ/c: Trần Thái Tông, Cầu Giấy, Hà Nội\n"
                "25 m2 - 4,2 triệu/tháng - mạng 100k/phòng"
            ),
            expected_rent_vnd=4_200_000,
            expected_room_fee_vnd=100_000,
            expected_person_fee_vnd=0,
            expected_area_m2=25.0,
            expected_property_type="ROOM",
            has_metered_rates=False,
        ),
        IntakeEvalCase(
            id="h1-apartment-high-tier",
            description="Căn hộ 2PN phân khúc cao cấp 18 triệu",
            text=(
                "Cho thuê căn hộ 2 phòng ngủ thoáng sáng\n"
                "Địa chỉ: Hoàng Đạo Thúy, Cầu Giấy, Hà Nội\n"
                "Diện tích 72m2 | Giá 18 triệu/tháng | phí dịch vụ 500k/phòng"
            ),
            expected_rent_vnd=18_000_000,
            expected_room_fee_vnd=500_000,
            expected_person_fee_vnd=0,
            expected_area_m2=72.0,
            expected_property_type="APARTMENT",
            has_metered_rates=False,
        ),
        IntakeEvalCase(
            id="h1-shared-room",
            description="Phòng ở ghép có phí đầu người và điện công tơ",
            text=(
                "Tìm bạn phòng ở ghép gần ĐH Bách Khoa\n"
                "Khu vực: Bạch Mai, Hai Bà Trưng, Hà Nội\n"
                "Diện tích 22m2, giá 1,8tr/tháng, điện 4k/số, nước 80k/người"
            ),
            expected_rent_vnd=1_800_000,
            expected_room_fee_vnd=0,
            expected_person_fee_vnd=80_000,
            expected_area_m2=22.0,
            expected_property_type="SHARED_ROOM",
            has_metered_rates=True,
        ),
    ]


def _make_offer(
    saved_id: str,
    title: str,
    *,
    rent_vnd: int,
    room_fee_vnd: int = 0,
    person_fee_vnd: int = 0,
    floor_area_m2: float = 25.0,
    criteria_gaps: list[dict] | None = None,
    recorded_answers: dict | None = None,
) -> OfferFacts:
    return OfferFacts(
        saved_id=saved_id,
        title=title,
        rent_vnd=rent_vnd,
        room_fee_vnd=room_fee_vnd,
        person_fee_vnd=person_fee_vnd,
        floor_area_m2=floor_area_m2,
        source_expired=False,
        match_group="NEEDS_VERIFICATION",
        criteria_gaps=criteria_gaps or [],
        fee_coverage_quote=None,
        recorded_answers=recorded_answers or {},
        answer_history_depth=0,
    )


def _profile_for(occupants: int, budget_cap: int) -> dict:
    return {
        "versions": {"current_search": 1, "persistent": 0},
        "profile": {
            "items": {
                "occupant_count": {"state": "KNOWN", "value": occupants, "strength": "HARD"},
                "budget.max": {"state": "KNOWN", "value": budget_cap, "strength": "HARD"},
                "budget.cost_scope": {"state": "KNOWN", "value": "TOTAL_COST", "strength": "HARD"},
            }
        },
    }


def default_decision_scenarios() -> list[DecisionEvalScenario]:
    """Blind multi-segment corpus testing H2 (hidden over-cap) and H3 (VOI question efficiency)."""
    return [
        # 1. Thesis Table 2.4 classic: 2 occupants, 4.5M cap; Room B hidden utilities pushes over cap.
        DecisionEvalScenario(
            id="s01-table24-2occ",
            name="Bảng 2.4 (2 người, trần 4,5tr — bẫy phí điện nước ở phòng sát trần)",
            segment="student_shared",
            scenario=DecisionScenario(
                occupants=2, budget_cap_vnd=4_500_000, cost_scope="TOTAL_COST"
            ),
            profile=_profile_for(2, 4_500_000),
            rooms=(
                OracleRoom(
                    _make_offer(
                        "r-safe", "Phòng C thoáng", rent_vnd=2_800_000, room_fee_vnd=100_000
                    ),
                    {"utilities_vnd": 450_000, "parking_fee_vnd": 100_000},
                ),
                OracleRoom(
                    _make_offer(
                        "r-near",
                        "Phòng A Xuân La",
                        rent_vnd=3_600_000,
                        room_fee_vnd=100_000,
                        person_fee_vnd=150_000,
                    ),
                    {"utilities_vnd": 600_000, "parking_fee_vnd": 120_000},  # 4.72M -> EXCLUDED!
                ),
                OracleRoom(
                    _make_offer(
                        "r-trap", "Phòng B Lạc Long Quân", rent_vnd=4_200_000, room_fee_vnd=200_000
                    ),
                    {"utilities_vnd": 350_000, "parking_fee_vnd": 100_000},  # 4.85M -> EXCLUDED!
                ),
            ),
        ),
        # 2. Hidden cheap-rent trap: lowest base rent has HUGE hidden fees & utilities!
        DecisionEvalScenario(
            id="s02-low-rent-trap",
            name="Bẫy giá thuê rẻ nhưng phí cố định + điện nước vượt trần 4,0tr",
            segment="student_solo",
            scenario=DecisionScenario(
                occupants=1, budget_cap_vnd=4_000_000, cost_scope="TOTAL_COST"
            ),
            profile=_profile_for(1, 4_000_000),
            rooms=(
                OracleRoom(
                    _make_offer(
                        "r-bait", "Phòng mồi 3,2tr", rent_vnd=3_200_000, room_fee_vnd=550_000
                    ),
                    {"utilities_vnd": 450_000, "parking_fee_vnd": 150_000},  # 4.35M > 4.0M!
                ),
                OracleRoom(
                    _make_offer(
                        "r-honest", "Phòng chuẩn 3,4tr", rent_vnd=3_400_000, room_fee_vnd=100_000
                    ),
                    {"utilities_vnd": 300_000, "parking_fee_vnd": 100_000},  # 3.90M <= 4.0M!
                ),
                OracleRoom(
                    _make_offer("r-mid", "Phòng 3,5tr", rent_vnd=3_500_000, room_fee_vnd=150_000),
                    {"utilities_vnd": 250_000, "parking_fee_vnd": 80_000},  # 3.98M <= 4.0M!
                ),
            ),
        ),
        # 3. Joint over-cap trap: neither utilities nor parking alone exceeds cap, combined they do.
        DecisionEvalScenario(
            id="s03-joint-overcap",
            name="Rủi ro cộng gộp: điện nước và gửi xe cộng lại mới vượt trần",
            segment="student_solo",
            scenario=DecisionScenario(
                occupants=1, budget_cap_vnd=4_050_000, cost_scope="TOTAL_COST"
            ),
            profile=_profile_for(1, 4_050_000),
            rooms=(
                OracleRoom(
                    _make_offer(
                        "r-joint", "Phòng sát trần gộp", rent_vnd=3_000_000, room_fee_vnd=450_000
                    ),
                    {"utilities_vnd": 500_000, "parking_fee_vnd": 150_000},  # 4.10M > 4.05M!
                ),
                OracleRoom(
                    _make_offer(
                        "r-ok-1", "Phòng dư trần 1", rent_vnd=3_300_000, room_fee_vnd=100_000
                    ),
                    {"utilities_vnd": 350_000, "parking_fee_vnd": 100_000},  # 3.85M <= 4.05M!
                ),
                OracleRoom(
                    _make_offer("r-ok-2", "Phòng dư trần 2", rent_vnd=3_550_000, room_fee_vnd=0),
                    {"utilities_vnd": 300_000, "parking_fee_vnd": 100_000},  # 3.95M <= 4.05M!
                ),
            ),
        ),
        # 4. High-tier 20M apartment: tests scale-proportional VOI (fixed 250k-900k bounds would fail!).
        DecisionEvalScenario(
            id="s04-luxury-20m",
            name="Căn hộ cao cấp 20tr (kiểm định co giãn tỷ lệ VOI v2)",
            segment="apartment_high",
            scenario=DecisionScenario(
                occupants=3, budget_cap_vnd=23_000_000, cost_scope="TOTAL_COST"
            ),
            profile=_profile_for(3, 23_000_000),
            rooms=(
                OracleRoom(
                    _make_offer(
                        "apt-1",
                        "Căn hộ A 18tr",
                        rent_vnd=18_000_000,
                        room_fee_vnd=1_000_000,
                        floor_area_m2=75.0,
                    ),
                    {"utilities_vnd": 2_200_000, "parking_fee_vnd": 800_000},  # 22.0M <= 23M!
                ),
                OracleRoom(
                    _make_offer(
                        "apt-2",
                        "Căn hộ B 19,5tr",
                        rent_vnd=19_500_000,
                        room_fee_vnd=1_500_000,
                        floor_area_m2=78.0,
                    ),
                    {"utilities_vnd": 3_200_000, "parking_fee_vnd": 1_000_000},  # 25.2M > 23M!
                ),
                OracleRoom(
                    _make_offer(
                        "apt-3",
                        "Căn hộ C 17,5tr",
                        rent_vnd=17_500_000,
                        room_fee_vnd=800_000,
                        floor_area_m2=70.0,
                    ),
                    {"utilities_vnd": 2_000_000, "parking_fee_vnd": 600_000},  # 20.9M <= 23M!
                ),
            ),
        ),
        # 5. Pareto-dominated decoys: 2 cheap spacious rooms strictly beat 2 expensive smaller rooms.
        DecisionEvalScenario(
            id="s05-dominated-pruning",
            name="Cắt tỉa ứng viên bị chi phối Top 2 (không lãng phí câu hỏi vào phòng đắt nhỏ)",
            segment="mid_studio",
            scenario=DecisionScenario(
                occupants=1, budget_cap_vnd=6_500_000, cost_scope="TOTAL_COST"
            ),
            profile=_profile_for(1, 6_500_000),
            rooms=(
                OracleRoom(
                    _make_offer(
                        "dom-a", "Studio A 4,0tr 30m2", rent_vnd=4_000_000, floor_area_m2=30.0
                    ),
                    {"utilities_vnd": 400_000, "parking_fee_vnd": 100_000},
                ),
                OracleRoom(
                    _make_offer(
                        "dom-b", "Studio B 4,2tr 28m2", rent_vnd=4_200_000, floor_area_m2=28.0
                    ),
                    {"utilities_vnd": 450_000, "parking_fee_vnd": 100_000},
                ),
                OracleRoom(
                    _make_offer(
                        "dom-c",
                        "Studio C 5,6tr 22m2 (kém ưu thế)",
                        rent_vnd=5_600_000,
                        floor_area_m2=22.0,
                    ),
                    {"utilities_vnd": 500_000, "parking_fee_vnd": 150_000},
                ),
                OracleRoom(
                    _make_offer(
                        "dom-d",
                        "Studio D 5,9tr 20m2 (kém ưu thế)",
                        rent_vnd=5_900_000,
                        floor_area_m2=20.0,
                    ),
                    {"utilities_vnd": 700_000, "parking_fee_vnd": 150_000},
                ),
            ),
        ),
        # 6. Hidden HARD boolean criterion on #1 cheap room (no private bathroom!).
        DecisionEvalScenario(
            id="s06-hard-boolean-gap",
            name="Tiêu chí bắt buộc ẩn (vệ sinh khép kín) trên phòng rẻ nhất",
            segment="student_solo",
            scenario=DecisionScenario(
                occupants=1, budget_cap_vnd=4_200_000, cost_scope="TOTAL_COST"
            ),
            profile=_profile_for(1, 4_200_000),
            rooms=(
                OracleRoom(
                    _make_offer(
                        "b-1",
                        "Phòng giá tốt chưa rõ vệ sinh",
                        rent_vnd=3_000_000,
                        room_fee_vnd=100_000,
                        criteria_gaps=[
                            {
                                "field": "private_bathroom",
                                "label": "Vệ sinh khép kín",
                                "value": True,
                                "strength": "HARD",
                                "status": "UNKNOWN",
                            }
                        ],
                    ),
                    {
                        "private_bathroom": False,
                        "utilities_vnd": 300_000,
                        "parking_fee_vnd": 100_000,
                    },
                ),
                OracleRoom(
                    _make_offer(
                        "b-2", "Phòng khép kín 3,5tr", rent_vnd=3_500_000, room_fee_vnd=100_000
                    ),
                    {"utilities_vnd": 350_000, "parking_fee_vnd": 100_000},
                ),
                OracleRoom(
                    _make_offer(
                        "b-3", "Phòng khép kín 3,7tr", rent_vnd=3_700_000, room_fee_vnd=100_000
                    ),
                    {"utilities_vnd": 300_000, "parking_fee_vnd": 100_000},
                ),
            ),
        ),
        # 7. Empirical COHORT quantile learning from 2 sibling rooms with known high utilities.
        DecisionEvalScenario(
            id="s07-cohort-empirical",
            name="Học khoảng phí thực nghiệm (COHORT) từ 2 phòng cùng tòa đã có phản hồi",
            segment="mid_studio",
            scenario=DecisionScenario(
                occupants=2, budget_cap_vnd=6_200_000, cost_scope="TOTAL_COST"
            ),
            profile=_profile_for(2, 6_200_000),
            rooms=(
                OracleRoom(
                    _make_offer(
                        "c-known-1",
                        "Phòng mẫu 1 (đã biết phí)",
                        rent_vnd=5_000_000,
                        recorded_answers={
                            "utilities_vnd": {
                                "field": "utilities_vnd",
                                "value": 850_000,
                                "source": "LANDLORD_REPLY",
                                "quote": "",
                                "recorded_at": 1.0,
                            },
                            "parking_fee_vnd": {
                                "field": "parking_fee_vnd",
                                "value": 200_000,
                                "source": "LANDLORD_REPLY",
                                "quote": "",
                                "recorded_at": 1.0,
                            },
                        },
                    ),
                    {},
                ),
                OracleRoom(
                    _make_offer(
                        "c-known-2",
                        "Phòng mẫu 2 (đã biết phí)",
                        rent_vnd=5_100_000,
                        recorded_answers={
                            "utilities_vnd": {
                                "field": "utilities_vnd",
                                "value": 950_000,
                                "source": "LANDLORD_REPLY",
                                "quote": "",
                                "recorded_at": 1.0,
                            },
                            "parking_fee_vnd": {
                                "field": "parking_fee_vnd",
                                "value": 240_000,
                                "source": "LANDLORD_REPLY",
                                "quote": "",
                                "recorded_at": 1.0,
                            },
                        },
                    ),
                    {},
                ),
                OracleRoom(
                    _make_offer("c-unk", "Phòng mới 5,3tr chưa biết điện nước", rent_vnd=5_300_000),
                    {"utilities_vnd": 950_000, "parking_fee_vnd": 220_000},  # 6.47M > 6.2M!
                ),
            ),
        ),
        # 8. 4-occupant house share: person_fee scaling flips the ranking!
        DecisionEvalScenario(
            id="s08-4occ-person-fee",
            name="Nhóm 4 người ở ghép — phí theo đầu người làm đảo ngược hoàn toàn hạng",
            segment="group_share",
            scenario=DecisionScenario(
                occupants=4, budget_cap_vnd=8_000_000, cost_scope="TOTAL_COST"
            ),
            profile=_profile_for(4, 8_000_000),
            rooms=(
                OracleRoom(
                    _make_offer(
                        "g-1",
                        "Nhà 6,2tr phí 400k/người",
                        rent_vnd=6_200_000,
                        person_fee_vnd=400_000,  # +1.6M -> 7.8M floor!
                        floor_area_m2=55.0,
                    ),
                    {"utilities_vnd": 1_200_000, "parking_fee_vnd": 400_000},  # 9.4M > 8.0M!
                ),
                OracleRoom(
                    _make_offer(
                        "g-2",
                        "Nhà 6,6tr phí phòng cố định 300k",
                        rent_vnd=6_600_000,
                        room_fee_vnd=300_000,  # 6.9M floor!
                        floor_area_m2=52.0,
                    ),
                    {"utilities_vnd": 800_000, "parking_fee_vnd": 200_000},  # 7.9M <= 8.0M!
                ),
                OracleRoom(
                    _make_offer(
                        "g-3",
                        "Nhà 6,4tr phí 100k/người",
                        rent_vnd=6_400_000,
                        person_fee_vnd=100_000,  # 6.8M floor!
                        floor_area_m2=50.0,
                    ),
                    {"utilities_vnd": 900_000, "parking_fee_vnd": 200_000},  # 7.9M <= 8.0M!
                ),
            ),
        ),
    ]


def _apply_truth(
    rooms: list[OfferFacts], saved_id: str, field_name: str, value: int | bool
) -> list[OfferFacts]:
    updated: list[OfferFacts] = []
    for offer in rooms:
        if offer.saved_id != saved_id:
            updated.append(offer)
            continue
        answers = dict(offer.recorded_answers)
        answers[field_name] = {
            "field": field_name,
            "value": value,
            "source": "LANDLORD_REPLY",
            "quote": "oracle",
            "recorded_at": 1.0,
        }
        updated.append(
            OfferFacts(
                saved_id=offer.saved_id,
                title=offer.title,
                rent_vnd=offer.rent_vnd,
                room_fee_vnd=offer.room_fee_vnd,
                person_fee_vnd=offer.person_fee_vnd,
                floor_area_m2=offer.floor_area_m2,
                source_expired=offer.source_expired,
                match_group=offer.match_group,
                criteria_gaps=offer.criteria_gaps,
                fee_coverage_quote=offer.fee_coverage_quote,
                recorded_answers=answers,
                answer_history_depth=offer.answer_history_depth + 1,
                availability=offer.availability,
            )
        )
    return updated


def _oracle_full_truth(
    scenario_case: DecisionEvalScenario, policy: UncertaintyPolicy
) -> tuple[list[str], set[str]]:
    """Compute true Top-2 IDs and true excluded IDs once every hidden fact is revealed."""
    offers = [r.facts for r in scenario_case.rooms]
    for room in scenario_case.rooms:
        for k, v in room.hidden_truth.items():
            offers = _apply_truth(offers, room.facts.saved_id, k, v)
    ranked = evaluate_ranking(offers, scenario_case.scenario, policy=policy)
    true_top2 = [
        r["saved_id"] for r in ranked if r["effective_group"] not in {"EXCLUDED", "EXPIRED"}
    ][:2]
    true_excluded = {r["saved_id"] for r in ranked if r["effective_group"] == "EXCLUDED"}
    return true_top2, true_excluded


def _evaluate_h1_intake(cases: list[IntakeEvalCase]) -> dict:
    total = len(cases)
    grounded_ok = 0
    metered_cases = 0
    metered_ok = 0
    exact_money_ok = 0
    zero_fab_ok = 0

    for case in cases:
        parsed = parse_manual_listing_text(case.text)
        all_quotes_grounded = all(
            contains_quote(case.text, part)
            for quote in parsed["quotes"].values()
            for part in quote.split("; ")
        )
        if all_quotes_grounded:
            grounded_ok += 1
        if case.has_metered_rates:
            metered_cases += 1
            if (
                parsed["rent_vnd"] == case.expected_rent_vnd
                and parsed["room_fee_vnd"] == case.expected_room_fee_vnd
                and parsed["person_fee_vnd"] == case.expected_person_fee_vnd
            ):
                metered_ok += 1
        if (
            parsed["rent_vnd"] == case.expected_rent_vnd
            and parsed["room_fee_vnd"] == case.expected_room_fee_vnd
            and parsed["person_fee_vnd"] == case.expected_person_fee_vnd
            and parsed["floor_area_m2"] == case.expected_area_m2
        ):
            exact_money_ok += 1
        if case.expected_rent_vnd is None:
            if parsed["rent_vnd"] is None and "rent_vnd" in parsed["missing_fields"]:
                zero_fab_ok += 1
        else:
            zero_fab_ok += 1

    return {
        "cases": total,
        "quote_grounding_rate": round(grounded_ok / max(1, total), 4),
        "metered_non_confusion_rate": round(metered_ok / max(1, metered_cases), 4),
        "exact_numeric_extraction_rate": round(exact_money_ok / max(1, total), 4),
        "zero_fabrication_rate": round(zero_fab_ok / max(1, total), 4),
    }


def _simulate_question_loop(
    scenario_case: DecisionEvalScenario,
    *,
    mode: str,
    policy: UncertaintyPolicy,
    true_top2: list[str],
    true_excluded: set[str],
) -> dict:
    """Run an interactive landlord-reply oracle loop for System A, B, or C."""
    truth_map = {r.facts.saved_id: r.hidden_truth for r in scenario_case.rooms}
    offers = [r.facts for r in scenario_case.rooms]
    asked: set[tuple[str, str]] = set()

    # Initial (turn-0) feasibility snapshot before asking any questions.
    if mode == "B":
        # Naive single-agent baseline: ranks by raw rent_vnd only, assumes unknown fees == 0.
        cap = scenario_case.scenario.budget_cap_vnd
        naive_sorted = sorted(offers, key=lambda o: (o.rent_vnd or 10**12, o.saved_id))
        naive_feasible = [
            o.saved_id for o in naive_sorted if cap is None or (o.rent_vnd or 0) <= cap
        ]
        false_feasible = sum(1 for sid in naive_feasible if sid in true_excluded)
        initial_top1_ok = bool(naive_feasible and naive_feasible[0] not in true_excluded)
        joint_flagged = False
    else:
        analysis0 = analyze_decision(
            offers, scenario_case.profile, scenario_case.scenario, policy=policy
        )
        ranked0 = analysis0["ranked_offers"]
        eligible0 = [r for r in ranked0 if r["effective_group"] not in {"EXCLUDED", "EXPIRED"}]
        # Conservative floor engine marks incomplete rooms NEEDS_VERIFICATION, never falsely MATCHES.
        false_feasible = sum(
            1 for r in eligible0 if r["cashflow"]["complete"] and r["saved_id"] in true_excluded
        )
        initial_top1_ok = bool(eligible0 and eligible0[0]["saved_id"] not in true_excluded)
        joint_flagged = any(
            bool(r["cashflow"].get("joint_exceeds_cap"))
            for r in ranked0
            if r["saved_id"] in true_excluded
        )

    questions_asked = 0
    wasted_dominated = 0
    first_question_hit = False
    resolved_top2 = False

    # Maximum 12 interactive questions per scenario.
    for step in range(12):
        analysis = analyze_decision(
            offers, scenario_case.profile, scenario_case.scenario, policy=policy, question_limit=50
        )
        ranked = analysis["ranked_offers"]
        dominated_ids = {r["saved_id"] for r in ranked if r.get("dominated_by")}
        current_top2 = [
            r["saved_id"] for r in ranked if r["effective_group"] not in {"EXCLUDED", "EXPIRED"}
        ][:2]

        # Check whether current Top-2 matches true Top-2 AND every room in current Top-2 has all
        # decision-critical hidden facts verified (no remaining hidden exclusion risk).
        top2_all_revealed = all(
            all((sid, f) in asked for f in truth_map.get(sid, {})) for sid in current_top2
        )
        if current_top2 == true_top2 and top2_all_revealed:
            resolved_top2 = True
            break

        # Pick next question according to system policy (A: VOI v2, B: raw rent order, C: static ID order).
        available = [q for q in analysis["questions"] if (q["saved_id"], q["field"]) not in asked]
        if not available:
            break

        if mode == "A":
            chosen = available[0]
        elif mode == "B":
            # Naive baseline asks in reverse/arbitrary listing order without VOI or pruning.
            rent_by_id = {o.saved_id: (o.rent_vnd or 0) for o in offers}
            available_b = sorted(
                available,
                key=lambda q: (-rent_by_id.get(q["saved_id"], 0), q["saved_id"], q["field"]),
            )
            chosen = available_b[0]
        else:
            # Static ablation C: fixed alphabetical room/field order, no VOI, no dominated pruning.
            available_c = sorted(available, key=lambda q: (q["saved_id"], q["field"]))
            chosen = available_c[0]

        sid, field_name = chosen["saved_id"], chosen["field"]
        asked.add((sid, field_name))
        questions_asked += 1
        if sid in dominated_ids:
            wasted_dominated += 1

        before_top2 = current_top2
        before_excluded = {r["saved_id"] for r in ranked if r["effective_group"] == "EXCLUDED"}

        if field_name in truth_map.get(sid, {}):
            offers = _apply_truth(offers, sid, field_name, truth_map[sid][field_name])

        after_ranked = evaluate_ranking(offers, scenario_case.scenario, policy=policy)
        after_top2 = [
            r["saved_id"]
            for r in after_ranked
            if r["effective_group"] not in {"EXCLUDED", "EXPIRED"}
        ][:2]
        after_excluded = {r["saved_id"] for r in after_ranked if r["effective_group"] == "EXCLUDED"}

        if step == 0 and (after_top2 != before_top2 or after_excluded != before_excluded):
            first_question_hit = True

    final_ranked = evaluate_ranking(offers, scenario_case.scenario, policy=policy)
    final_top2 = [
        r["saved_id"] for r in final_ranked if r["effective_group"] not in {"EXCLUDED", "EXPIRED"}
    ][:2]
    if final_top2 == true_top2:
        resolved_top2 = True

    return {
        "scenario_id": scenario_case.id,
        "false_feasible_initial": false_feasible,
        "initial_top1_feasible": initial_top1_ok,
        "joint_risk_flagged": joint_flagged,
        "questions_asked": questions_asked,
        "first_question_hit": first_question_hit,
        "wasted_dominated_questions": wasted_dominated,
        "resolved_top2": resolved_top2,
    }


def run_ab_benchmark(
    *,
    policy: UncertaintyPolicy = DEFAULT_UNCERTAINTY_POLICY,
    intake_cases: list[IntakeEvalCase] | None = None,
    scenarios: list[DecisionEvalScenario] | None = None,
) -> dict:
    """Execute full reproducible A/B/C benchmark across H1, H2, and H3."""
    h1_metrics = _evaluate_h1_intake(intake_cases or default_intake_corpus())
    eval_scenarios = scenarios or default_decision_scenarios()

    systems: dict[str, dict] = {}
    for code, label in (
        ("A", "HomeMatch Full (VOI v2 + Grounded Cashflow)"),
        ("B", "Single-Agent / Naive Baseline (Unknown=0, No VOI)"),
        ("C", "Static Ablation (Floor Cashflow, No VOI / No Pruning)"),
    ):
        rows = []
        for sc in eval_scenarios:
            true_top2, true_excluded = _oracle_full_truth(sc, policy)
            rows.append(
                _simulate_question_loop(
                    sc,
                    mode=code,
                    policy=policy,
                    true_top2=true_top2,
                    true_excluded=true_excluded,
                )
            )
        n = max(1, len(rows))
        total_false = sum(r["false_feasible_initial"] for r in rows)
        top1_rate = sum(1 for r in rows if r["initial_top1_feasible"]) / n
        avg_q = sum(r["questions_asked"] for r in rows) / n
        first_hit_rate = sum(1 for r in rows if r["first_question_hit"]) / n
        wasted_dom = sum(r["wasted_dominated_questions"] for r in rows)
        resolved_rate = sum(1 for r in rows if r["resolved_top2"]) / n
        joint_flagged_count = sum(1 for r in rows if r["joint_risk_flagged"])
        systems[code] = {
            "label": label,
            "scenarios": len(rows),
            "false_feasible_claims": total_false,
            "initial_top1_feasibility_rate": round(top1_rate, 4),
            "joint_risk_scenarios_flagged": joint_flagged_count,
            "avg_questions_to_resolve_top2": round(avg_q, 3),
            "first_question_decision_hit_rate": round(first_hit_rate, 4),
            "wasted_dominated_questions": wasted_dom,
            "top2_resolution_accuracy": round(resolved_rate, 4),
            "per_scenario": rows,
        }

    return {
        "h1_intake_groundedness": h1_metrics,
        "h2_h3_decision_systems": systems,
        "policy": {
            "utilities_low_ratio": policy.utilities_low_ratio,
            "utilities_high_ratio": policy.utilities_high_ratio,
            "utilities_occupant_step": policy.utilities_occupant_step,
            "parking_low_ratio": policy.parking_low_ratio,
            "parking_high_ratio": policy.parking_high_ratio,
        },
    }


def render_markdown_report(result: dict) -> str:
    h1 = result["h1_intake_groundedness"]
    sys_a = result["h2_h3_decision_systems"]["A"]
    sys_b = result["h2_h3_decision_systems"]["B"]
    sys_c = result["h2_h3_decision_systems"]["C"]

    lines = [
        "# Báo cáo Thực nghiệm Đối chứng A/B/C — HomeMatch (H1–H3)",
        "",
        "## 1. Giả thuyết H1 — Tách dữ kiện có trích dẫn gốc & Chống ảo giác chi phí",
        "",
        f"- Tổng số bài đăng tiếng Việt kiểm thử: **{h1['cases']}**",
        f"- Tỷ lệ trích dẫn nguyên văn hợp lệ (`quote_grounding_rate`): **{h1['quote_grounding_rate'] * 100:.1f}%**",
        f"- Tỷ lệ không nhầm đơn giá công tơ `k/số`, `k/khối` (`metered_non_confusion_rate`): **{h1['metered_non_confusion_rate'] * 100:.1f}%**",
        f"- Tỷ lệ tách chính xác dữ kiện số (`exact_numeric_extraction_rate`): **{h1['exact_numeric_extraction_rate'] * 100:.1f}%**",
        f"- Tỷ lệ không bịa mục thiếu thành `0` (`zero_fabrication_rate`): **{h1['zero_fabrication_rate'] * 100:.1f}%**",
        "",
        "## 2. Giả thuyết H2 & H3 — Đối chứng A (HomeMatch VOI v2) vs B (Naive) vs C (Static No-VOI)",
        "",
        "| Chỉ số đo lường | A · HomeMatch Full (VOI v2) | B · Naive Single-Agent | C · Static No-VOI |",
        "| --- | ---: | ---: | ---: |",
        f"| Số kịch bản chấm mù | {sys_a['scenarios']} | {sys_b['scenarios']} | {sys_c['scenarios']} |",
        f"| Số phòng vượt trần bị gắn nhầm khả thi (thấp hơn tốt hơn) | **{sys_a['false_feasible_claims']}** | {sys_b['false_feasible_claims']} | {sys_c['false_feasible_claims']} |",
        f"| Số kịch bản phát hiện sớm rủi ro gộp vượt trần | **{sys_a['joint_risk_scenarios_flagged']}** | {sys_b['joint_risk_scenarios_flagged']} | {sys_c['joint_risk_scenarios_flagged']} |",
        f"| Số câu hỏi TB để chốt Top-2 (thấp hơn tốt hơn) | **{sys_a['avg_questions_to_resolve_top2']:.2f}** | {sys_b['avg_questions_to_resolve_top2']:.2f} | {sys_c['avg_questions_to_resolve_top2']:.2f} |",
        f"| Tỷ lệ hỏi trúng câu đổi quyết định ngay lượt #1 | **{sys_a['first_question_decision_hit_rate'] * 100:.1f}%** | {sys_b['first_question_decision_hit_rate'] * 100:.1f}% | {sys_c['first_question_decision_hit_rate'] * 100:.1f}% |",
        f"| Câu hỏi lãng phí vào phòng bị chi phối Top-2 (thấp hơn tốt hơn) | **{sys_a['wasted_dominated_questions']}** | {sys_b['wasted_dominated_questions']} | {sys_c['wasted_dominated_questions']} |",
        f"| Độ chính xác chốt đúng Top-2 khả thi | **{sys_a['top2_resolution_accuracy'] * 100:.1f}%** | {sys_b['top2_resolution_accuracy'] * 100:.1f}% | {sys_c['top2_resolution_accuracy'] * 100:.1f}% |",
        "",
    ]
    return "\n".join(lines)
