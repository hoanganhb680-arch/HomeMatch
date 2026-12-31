"""Blind Vietnamese intake & multi-segment decision scenarios for A/B/C evaluation (H1–H3)."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.decision_support import DecisionScenario, OfferFacts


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
                "occupant_count": {
                    "state": "KNOWN",
                    "value": occupants,
                    "strength": "HARD",
                },
                "budget.max": {
                    "state": "KNOWN",
                    "value": budget_cap,
                    "strength": "HARD",
                },
                "budget.cost_scope": {
                    "state": "KNOWN",
                    "value": "TOTAL_COST",
                    "strength": "HARD",
                },
            }
        },
    }


def default_decision_scenarios() -> list[DecisionEvalScenario]:
    """Blind multi-segment corpus testing H2 (hidden over-cap) and H3 (VOI question efficiency)."""
    return [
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
                        "r-safe",
                        "Phòng C thoáng",
                        rent_vnd=2_800_000,
                        room_fee_vnd=100_000,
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
                    {"utilities_vnd": 600_000, "parking_fee_vnd": 120_000},
                ),
                OracleRoom(
                    _make_offer(
                        "r-trap",
                        "Phòng B Lạc Long Quân",
                        rent_vnd=4_200_000,
                        room_fee_vnd=200_000,
                    ),
                    {"utilities_vnd": 350_000, "parking_fee_vnd": 100_000},
                ),
            ),
        ),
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
                        "r-bait",
                        "Phòng mồi 3,2tr",
                        rent_vnd=3_200_000,
                        room_fee_vnd=550_000,
                    ),
                    {"utilities_vnd": 450_000, "parking_fee_vnd": 150_000},
                ),
                OracleRoom(
                    _make_offer(
                        "r-honest",
                        "Phòng chuẩn 3,4tr",
                        rent_vnd=3_400_000,
                        room_fee_vnd=100_000,
                    ),
                    {"utilities_vnd": 300_000, "parking_fee_vnd": 100_000},
                ),
                OracleRoom(
                    _make_offer(
                        "r-mid", "Phòng 3,5tr", rent_vnd=3_500_000, room_fee_vnd=150_000
                    ),
                    {"utilities_vnd": 250_000, "parking_fee_vnd": 80_000},
                ),
            ),
        ),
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
                        "r-joint",
                        "Phòng sát trần gộp",
                        rent_vnd=3_000_000,
                        room_fee_vnd=450_000,
                    ),
                    {"utilities_vnd": 500_000, "parking_fee_vnd": 150_000},
                ),
                OracleRoom(
                    _make_offer(
                        "r-ok-1",
                        "Phòng dư trần 1",
                        rent_vnd=3_300_000,
                        room_fee_vnd=100_000,
                    ),
                    {"utilities_vnd": 350_000, "parking_fee_vnd": 100_000},
                ),
                OracleRoom(
                    _make_offer(
                        "r-ok-2", "Phòng dư trần 2", rent_vnd=3_550_000, room_fee_vnd=0
                    ),
                    {"utilities_vnd": 300_000, "parking_fee_vnd": 100_000},
                ),
            ),
        ),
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
                    {"utilities_vnd": 2_200_000, "parking_fee_vnd": 800_000},
                ),
                OracleRoom(
                    _make_offer(
                        "apt-2",
                        "Căn hộ B 19,5tr",
                        rent_vnd=19_500_000,
                        room_fee_vnd=1_500_000,
                        floor_area_m2=78.0,
                    ),
                    {"utilities_vnd": 3_200_000, "parking_fee_vnd": 1_000_000},
                ),
                OracleRoom(
                    _make_offer(
                        "apt-3",
                        "Căn hộ C 17,5tr",
                        rent_vnd=17_500_000,
                        room_fee_vnd=800_000,
                        floor_area_m2=70.0,
                    ),
                    {"utilities_vnd": 2_000_000, "parking_fee_vnd": 600_000},
                ),
            ),
        ),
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
                        "dom-a",
                        "Studio A 4,0tr 30m2",
                        rent_vnd=4_000_000,
                        floor_area_m2=30.0,
                    ),
                    {"utilities_vnd": 400_000, "parking_fee_vnd": 100_000},
                ),
                OracleRoom(
                    _make_offer(
                        "dom-b",
                        "Studio B 4,2tr 28m2",
                        rent_vnd=4_200_000,
                        floor_area_m2=28.0,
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
                        "b-2",
                        "Phòng khép kín 3,5tr",
                        rent_vnd=3_500_000,
                        room_fee_vnd=100_000,
                    ),
                    {"utilities_vnd": 350_000, "parking_fee_vnd": 100_000},
                ),
                OracleRoom(
                    _make_offer(
                        "b-3",
                        "Phòng khép kín 3,7tr",
                        rent_vnd=3_700_000,
                        room_fee_vnd=100_000,
                    ),
                    {"utilities_vnd": 300_000, "parking_fee_vnd": 100_000},
                ),
            ),
        ),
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
                    _make_offer(
                        "c-unk",
                        "Phòng mới 5,3tr chưa biết điện nước",
                        rent_vnd=5_300_000,
                    ),
                    {"utilities_vnd": 950_000, "parking_fee_vnd": 220_000},
                ),
            ),
        ),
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
                        person_fee_vnd=400_000,
                        floor_area_m2=55.0,
                    ),
                    {"utilities_vnd": 1_200_000, "parking_fee_vnd": 400_000},
                ),
                OracleRoom(
                    _make_offer(
                        "g-2",
                        "Nhà 6,6tr phí phòng cố định 300k",
                        rent_vnd=6_600_000,
                        room_fee_vnd=300_000,
                        floor_area_m2=52.0,
                    ),
                    {"utilities_vnd": 800_000, "parking_fee_vnd": 200_000},
                ),
                OracleRoom(
                    _make_offer(
                        "g-3",
                        "Nhà 6,4tr phí 100k/người",
                        rent_vnd=6_400_000,
                        person_fee_vnd=100_000,
                        floor_area_m2=50.0,
                    ),
                    {"utilities_vnd": 900_000, "parking_fee_vnd": 200_000},
                ),
            ),
        ),
    ]
