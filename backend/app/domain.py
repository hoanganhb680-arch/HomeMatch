import unicodedata
from calendar import monthrange
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StringConstraints,
    TypeAdapter,
    field_validator,
    model_validator,
)


class Scope(StrEnum):
    CURRENT_SEARCH = "CURRENT_SEARCH"
    PERSISTENT = "PERSISTENT"


def contains_quote(message: str, quote: str | None) -> bool:
    excerpt = " ".join(unicodedata.normalize("NFC", quote or "").split())
    source = " ".join(unicodedata.normalize("NFC", message).split())
    return bool(excerpt) and excerpt in source


def has_chat_evidence(message: str, scope: Scope, item: "Operation | UnresolvedNote") -> bool:
    return contains_quote(message, item.evidence_text) and (
        scope != Scope.PERSISTENT or contains_quote(message, item.scope_evidence)
    )


class ReadScope(StrEnum):
    EFFECTIVE = "EFFECTIVE"
    CURRENT_SEARCH = "CURRENT_SEARCH"
    PERSISTENT = "PERSISTENT"


class OperationName(StrEnum):
    SET = "SET"
    CLEAR = "CLEAR"
    MARK_INDIFFERENT = "MARK_INDIFFERENT"
    RESET_TO_DEFAULT = "RESET_TO_DEFAULT"


class Strength(StrEnum):
    HARD = "HARD"
    SOFT = "SOFT"


def _nonblank_text(value: str) -> str:
    if not value.strip():
        raise ValueError("text cannot be blank")
    return value


ShortText = Annotated[
    str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=200)
]
ExactText = Annotated[
    str,
    StringConstraints(strict=True, min_length=1, max_length=2000),
    AfterValidator(_nonblank_text),
]
NonnegativeInt = Annotated[int, Field(strict=True, ge=0)]
FiniteNumber = Annotated[StrictInt | StrictFloat, Field(allow_inf_nan=False)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Versions(InputModel):
    persistent: NonnegativeInt
    current_search: NonnegativeInt


class DateWindow(InputModel):
    start: date
    end: date | None = None
    precision: Literal["DAY", "RANGE", "MONTH", "PART_OF_MONTH"]
    flexible: StrictBool = False
    original_text: ExactText | None = None
    timezone: ShortText | None = None

    @field_validator("start", "end", mode="before")
    @classmethod
    def validate_date(cls, value):
        if value is None or type(value) is date:
            return value
        if type(value) is str:
            parsed = date.fromisoformat(value)
            if parsed.isoformat() == value:
                return parsed
        raise ValueError("expected an ISO date in YYYY-MM-DD format")

    @model_validator(mode="after")
    def validate_precision(self) -> Self:
        if self.precision == "DAY":
            if self.end is not None and self.end != self.start:
                raise ValueError("DAY precision describes a single day")
        elif self.end is None or self.end <= self.start:
            raise ValueError("date window must end after it starts")
        if self.precision == "MONTH":
            last_day = monthrange(self.start.year, self.start.month)[1]
            if self.start.day != 1 or self.end != self.start.replace(day=last_day):
                raise ValueError("MONTH precision must cover one calendar month")
        if self.timezone is not None:
            try:
                ZoneInfo(self.timezone)
            except (ZoneInfoNotFoundError, ValueError) as error:
                raise ValueError("timezone must be an IANA timezone") from error
        return self


LeaseMonths = Annotated[int, Field(strict=True, ge=1, le=120)]


class MonthRange(InputModel):
    min_months: LeaseMonths
    max_months: LeaseMonths

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.min_months > self.max_months:
            raise ValueError("lease minimum exceeds lease maximum")
        return self


class Priorities(InputModel):
    order: list[ShortText] = Field(default_factory=list, max_length=26, strict=True)
    weights: dict[ShortText, Annotated[float, Field(strict=True, ge=0, le=100)]] = Field(
        default_factory=dict
    )

    @model_validator(mode="after")
    def validate_priorities(self) -> Self:
        if not self.order and not self.weights:
            raise ValueError("priorities need an order or weights")
        if len(set(self.order)) != len(self.order):
            raise ValueError("priority order contains duplicate criteria")
        allowed = {key for key in FIELD_POLICIES if key != "priorities"}
        allowed.update(group for group in FIELD_GROUPS if group != "priorities")
        if (set(self.order) | self.weights.keys()) - allowed:
            raise ValueError("priorities refer to an unknown criterion")
        return self


FieldKind = Literal[
    "integer",
    "decimal",
    "text",
    "enum",
    "enum_list",
    "boolean",
    "date_window",
    "month_range",
    "priorities",
    "pets",
]


@dataclass(frozen=True)
class FieldPolicy:
    label: str
    description: str
    kind: FieldKind
    priority: Literal["CORE", "CONTEXTUAL", "OPTIONAL", "LEARNED"]
    impact: Literal["HIGH", "MEDIUM", "LOW"] = "MEDIUM"
    examples: tuple[str, ...] = ()
    negative_examples: tuple[str, ...] = ()
    activation_context: tuple[str, ...] = ()
    allow_skip: bool = True
    unit: str | None = None
    options: tuple[str, ...] = ()
    minimum: int | float | None = None
    maximum: int | float | None = None


# Canonical option identities and display names in the Vietnamese housing catalog.
HOUSING_TYPES = {
    "ROOM": "Phòng trọ",
    "STUDIO": "Studio",
    "APARTMENT": "Căn hộ",
    "HOUSE": "Nhà nguyên căn",
    "SHARED_ROOM": "Ở ghép",
}


FIELD_POLICIES: dict[str, FieldPolicy] = {
    "property_type": FieldPolicy(
        "Loại nhà",
        "Loại nhà hoặc các loại nhà có thể chấp nhận",
        "enum_list",
        "CORE",
        "HIGH",
        examples=("Phòng trọ hay studio đều được",),
        negative_examples=("Studio là gì?",),
        options=tuple(HOUSING_TYPES),
    ),
    "budget.target": FieldPolicy(
        "Ngân sách mong muốn",
        "Mức giá mong muốn, không đồng nghĩa trần tuyệt đối",
        "integer",
        "CORE",
        "HIGH",
        examples=("Tầm 3 triệu", "Khoảng 4 triệu"),
        negative_examples=("Tối đa 3 triệu", "Bạn tôi thuê 3 triệu"),
        unit="VND/month",
        minimum=1,
        maximum=1_000_000_000,
    ),
    "budget.max": FieldPolicy(
        "Ngân sách tối đa",
        "Mức ngân sách cao nhất chấp nhận được",
        "integer",
        "CORE",
        "HIGH",
        examples=("Không quá 3,5 triệu",),
        negative_examples=("Nếu tăng lên 4 triệu thì sao?",),
        unit="VND/month",
        minimum=1,
        maximum=1_000_000_000,
    ),
    "budget.cost_scope": FieldPolicy(
        "Phạm vi chi phí",
        "Ngân sách tính tiền thuê hoặc tổng chi phí hằng tháng",
        "enum",
        "CORE",
        "HIGH",
        examples=("4 triệu gồm cả điện nước",),
        negative_examples=("Tầm 4 triệu",),
        options=("RENT_ONLY", "TOTAL_COST"),
    ),
    "location.area": FieldPolicy(
        "Khu vực",
        "Địa bàn muốn thuê ở bất kỳ cấp nào, từ tỉnh hoặc thành phố đến quận, phường. Giữ tên và cấp đã nêu, kể cả khi chấp nhận mọi khu nhỏ hơn",
        "text",
        "CORE",
        "HIGH",
        examples=("Tìm ở Quận 3",),
        negative_examples=("Bạn tôi sống ở Quận 3",),
    ),
    "location.anchor": FieldPolicy(
        "Địa điểm cần ở gần",
        "Tên địa điểm làm mốc, chưa phân giải thành tọa độ",
        "text",
        "CORE",
        "HIGH",
        examples=("Gần Đại học Bách khoa",),
        negative_examples=("Đại học Bách khoa ở đâu?",),
    ),
    "occupant_count": FieldPolicy(
        "Số người ở",
        "Tổng số người sẽ ở trong nhà",
        "integer",
        "CONTEXTUAL",
        "HIGH",
        examples=("Hai người ở",),
        negative_examples=("Bạn tôi ở một mình",),
        activation_context=("Thuê cùng gia đình, bạn bè hoặc ở ghép",),
        minimum=1,
        maximum=100,
    ),
    "move_in_date": FieldPolicy(
        "Thời điểm chuyển vào",
        "Ngày hoặc khoảng ngày chuyển vào, độ chính xác và linh hoạt",
        "date_window",
        "CONTEXTUAL",
        "HIGH",
        examples=("Đầu tháng sau",),
        negative_examples=("Tôi chuyển nhà hồi tháng trước",),
        activation_context=("Sắp hết hợp đồng, nhập học hoặc có hạn chuyển nhà",),
    ),
    "commute.mode": FieldPolicy(
        "Phương tiện di chuyển",
        "Các phương tiện đi học hoặc đi làm chấp nhận được",
        "enum_list",
        "CONTEXTUAL",
        examples=("Tôi đi làm bằng xe máy",),
        negative_examples=("Tôi có xe máy nhưng không mang theo",),
        activation_context=("Đi học hoặc đi làm thường xuyên",),
        options=("WALK", "BICYCLE", "MOTORBIKE", "CAR", "PUBLIC_TRANSIT"),
    ),
    "commute.target": FieldPolicy(
        "Thời gian di chuyển mong muốn",
        "Thời gian di chuyển mong muốn theo phút",
        "integer",
        "CONTEXTUAL",
        examples=("Đi làm tầm 20 phút",),
        negative_examples=("Tôi đi làm từ nhà cũ mất 20 phút",),
        activation_context=("Người dùng quan tâm thời gian đi học hoặc đi làm",),
        unit="minute",
        minimum=1,
        maximum=1440,
    ),
    "commute.max": FieldPolicy(
        "Thời gian di chuyển tối đa",
        "Thời gian di chuyển cao nhất chấp nhận được theo phút",
        "integer",
        "CONTEXTUAL",
        examples=("Đi làm không quá 30 phút",),
        negative_examples=("Tầm 30 phút là ổn",),
        activation_context=("Người dùng nêu giới hạn di chuyển",),
        unit="minute",
        minimum=1,
        maximum=1440,
    ),
    "floor_area.target": FieldPolicy(
        "Diện tích mong muốn",
        "Diện tích sử dụng mong muốn theo mét vuông",
        "decimal",
        "CONTEXTUAL",
        examples=("Tầm 25 mét vuông",),
        negative_examples=("Tôi cần ít nhất 25 mét vuông",),
        activation_context=("Không gian sử dụng, làm việc tại nhà, nhiều người ở",),
        unit="m²",
        minimum=1,
        maximum=100_000,
    ),
    "floor_area.min": FieldPolicy(
        "Diện tích tối thiểu",
        "Diện tích sử dụng thấp nhất chấp nhận được theo mét vuông",
        "decimal",
        "CONTEXTUAL",
        examples=("Cần ít nhất 25 mét vuông",),
        negative_examples=("Tôi thích phòng rộng",),
        activation_context=("Người dùng nêu giới hạn diện tích",),
        unit="m²",
        minimum=1,
        maximum=100_000,
    ),
    "furnishing_level": FieldPolicy(
        "Mức nội thất",
        "Mức trang bị nội thất người dùng muốn khi chuyển vào",
        "enum",
        "CONTEXTUAL",
        examples=("Cần căn hộ có đủ nội thất",),
        negative_examples=("Tôi có vài món đồ",),
        activation_context=("Đồ đạc sẵn có, muốn chuyển vào ở ngay",),
        options=("UNFURNISHED", "BASIC", "FULL"),
    ),
    "amenities.air_conditioning": FieldPolicy(
        "Máy lạnh",
        "Yêu cầu về máy lạnh trong nhà",
        "boolean",
        "OPTIONAL",
        examples=("Phòng cần có máy lạnh",),
        negative_examples=("Trời nóng quá",),
        activation_context=("Nhiệt độ, làm mát không gian ở",),
    ),
    "amenities.parking": FieldPolicy(
        "Chỗ để xe",
        "Yêu cầu về chỗ để xe ở nhà thuê",
        "boolean",
        "CONTEXTUAL",
        examples=("Nhà phải có chỗ để xe",),
        negative_examples=("Tôi có xe",),
        activation_context=("Mang xe đến nhà mới",),
    ),
    "amenities.washing_machine": FieldPolicy(
        "Máy giặt",
        "Yêu cầu về máy giặt",
        "boolean",
        "OPTIONAL",
        examples=("Muốn có máy giặt",),
        negative_examples=("Tôi thường giặt đồ cuối tuần",),
        activation_context=("Giặt giũ tại nhà",),
    ),
    "amenities.elevator": FieldPolicy(
        "Thang máy",
        "Yêu cầu về thang máy",
        "boolean",
        "OPTIONAL",
        examples=("Cần tòa nhà có thang máy",),
        negative_examples=("Tôi từng ở tầng cao",),
        activation_context=("Tầng cao hoặc khó khăn khi đi cầu thang",),
    ),
    "amenities.internet": FieldPolicy(
        "Internet",
        "Yêu cầu về kết nối Internet tại nhà",
        "boolean",
        "CONTEXTUAL",
        examples=("Cần sẵn Internet",),
        negative_examples=("Tôi hay làm việc ở nhà",),
        activation_context=("Làm việc hoặc học trực tuyến tại nhà",),
    ),
    "amenities.private_bathroom": FieldPolicy(
        "Nhà vệ sinh riêng",
        "Yêu cầu về nhà vệ sinh dùng riêng",
        "boolean",
        "OPTIONAL",
        examples=("Phải có nhà vệ sinh riêng",),
        negative_examples=("Nhà trọ thường có nhà vệ sinh riêng không?",),
        activation_context=("Không gian sinh hoạt riêng và dùng chung",),
    ),
    "amenities.balcony": FieldPolicy(
        "Ban công",
        "Yêu cầu về ban công riêng",
        "boolean",
        "OPTIONAL",
        examples=("Tôi cần ban công", "Ban công thì tôi không quan tâm"),
        negative_examples=("Studio có thường có ban công không?",),
        activation_context=("Phơi đồ, cây xanh hoặc cần không gian ngoài trời",),
    ),
    "living_rules.owner_shared": FieldPolicy(
        "Chung chủ",
        "Yêu cầu về việc sống cùng chủ nhà",
        "boolean",
        "CONTEXTUAL",
        examples=("Tôi không muốn ở chung chủ",),
        negative_examples=("Chung chủ cũng được nếu giờ giấc tự do",),
        activation_context=("Không gian riêng, quy định của chủ nhà",),
    ),
    "living_rules.curfew": FieldPolicy(
        "Giới hạn giờ ra vào",
        "Yêu cầu về việc nhà có giờ giới nghiêm",
        "boolean",
        "CONTEXTUAL",
        examples=("Tôi cần ra vào tự do",),
        negative_examples=("Tôi đôi khi về muộn",),
        activation_context=("Ca làm muộn, giờ ra vào",),
    ),
    "living_rules.pets": FieldPolicy(
        "Thú cưng",
        "Điều kiện cho phép mang thú cưng, có thể chỉ rõ loại",
        "pets",
        "CONTEXTUAL",
        "HIGH",
        examples=("Nhà phải cho tôi nuôi mèo",),
        negative_examples=("Tôi có mèo",),
        activation_context=("Dự định mang thú cưng hoặc hạn chế thú cưng",),
        options=("CAT", "DOG", "OTHER"),
    ),
    "living_rules.cooking": FieldPolicy(
        "Nấu ăn",
        "Yêu cầu về việc được phép nấu ăn",
        "boolean",
        "CONTEXTUAL",
        examples=("Phải được nấu ăn",),
        negative_examples=("Tôi hay mua đồ ăn bên ngoài",),
        activation_context=("Nấu ăn và quy định bếp",),
    ),
    "lease_duration": FieldPolicy(
        "Thời hạn thuê",
        "Khoảng thời hạn thuê tối thiểu và tối đa theo tháng",
        "month_range",
        "CONTEXTUAL",
        examples=("Tôi cần thuê 3 đến 4 tháng",),
        negative_examples=("Ba tháng nữa tôi dọn vào",),
        activation_context=("Thực tập, công tác hoặc thuê ngắn hạn",),
        unit="month",
        minimum=1,
        maximum=120,
    ),
    "priorities": FieldPolicy(
        "Thứ tự ưu tiên",
        "Thứ tự nhóm hoặc trường ưu tiên, kèm trọng số đã xác định nếu có",
        "priorities",
        "OPTIONAL",
        examples=("Vị trí quan trọng hơn nội thất",),
        negative_examples=("Chỗ gần trường thường đắt hơn",),
        activation_context=("Người dùng so sánh các tiêu chí hoặc chấp nhận đánh đổi",),
    ),
}
FIELD_GROUPS = frozenset(key.split(".")[0] for key in FIELD_POLICIES)


def catalog() -> list[dict]:
    return [
        {
            "key": key,
            "group": key.split(".")[0],
            "label": policy.label,
            "description": policy.description,
            "priority": policy.priority,
            "impact": policy.impact,
            "kind": policy.kind,
            "examples": list(policy.examples),
            "negative_examples": list(policy.negative_examples),
            "activation_context": list(policy.activation_context),
            "allow_skip": policy.allow_skip,
            "unit": policy.unit,
            "options": list(policy.options) if policy.options else None,
            "minimum": policy.minimum,
            "maximum": policy.maximum,
        }
        for key, policy in FIELD_POLICIES.items()
    ]


Selection = Annotated[list[ShortText], Field(strict=True, min_length=1, max_length=12)]
PreferenceValue = (
    StrictBool | FiniteNumber | ShortText | Selection | DateWindow | MonthRange | Priorities
)
INTEGER_VALUE = TypeAdapter(StrictInt)
NUMBER_VALUE = TypeAdapter(FiniteNumber)
BOOLEAN_VALUE = TypeAdapter(StrictBool)
TEXT_VALUE = TypeAdapter(ShortText)
SELECTION_VALUE = TypeAdapter(Selection)
DATE_VALUE = TypeAdapter(DateWindow)
MONTH_RANGE_VALUE = TypeAdapter(MonthRange)
PRIORITIES_VALUE = TypeAdapter(Priorities)


def _number_value(field: str, value: object) -> int | float:
    policy = FIELD_POLICIES[field]
    validated = (INTEGER_VALUE if policy.kind == "integer" else NUMBER_VALUE).validate_python(value)
    if not policy.minimum <= validated <= policy.maximum:
        raise ValueError(f"{field} must be between {policy.minimum} and {policy.maximum}")
    return validated


def _normalize_value(field: str, value: object) -> PreferenceValue:
    policy = FIELD_POLICIES[field]
    match policy.kind:
        case "integer" | "decimal":
            return _number_value(field, value)
        case "boolean":
            return BOOLEAN_VALUE.validate_python(value)
        case "text":
            return TEXT_VALUE.validate_python(value)
        case "enum":
            choice = TEXT_VALUE.validate_python(value)
            if choice not in policy.options:
                raise ValueError(f"unknown option for {field}")
            return choice
        case "enum_list" | "pets":
            if policy.kind == "pets" and type(value) is bool:
                return value
            choices = SELECTION_VALUE.validate_python([value] if type(value) is str else value)
            if set(choices) - set(policy.options):
                raise ValueError(f"unknown option for {field}")
            return [choice for choice in policy.options if choice in choices]
        case "date_window":
            return DATE_VALUE.validate_python(value)
        case "month_range":
            return MONTH_RANGE_VALUE.validate_python(value)
        case "priorities":
            return PRIORITIES_VALUE.validate_python(value)


class Operation(InputModel):
    op: OperationName
    field: ShortText = Field(json_schema_extra={"enum": list(FIELD_POLICIES)})
    value: PreferenceValue | None = None
    option_order: list[ShortText] | None = Field(
        default=None,
        min_length=1,
        strict=True,
        description="Only for explicitly ranked enum_list alternatives. Preferred codes first, unranked accepted choices tie last. Omit for equal alternatives.",
    )
    strength: Strength | None = None
    evidence_text: ExactText | None = None
    scope_evidence: ExactText | None = None
    relative_delta: FiniteNumber | None = None
    expected_base: FiniteNumber | None = None

    @model_validator(mode="before")
    @classmethod
    def normalize_operation(cls, data):
        if not isinstance(data, dict):
            return data
        field = data.get("field")
        if not isinstance(field, str) or field not in FIELD_POLICIES:
            raise ValueError("unknown preference field")
        value = data.get("value")
        if data.get("op") == OperationName.SET and value is not None:
            return {**data, "value": _normalize_value(field, value)}
        return data

    @model_validator(mode="after")
    def validate_arguments(self) -> Self:
        if self.option_order is not None:
            ordered = set(self.option_order)
            if (
                self.op != OperationName.SET
                or FIELD_POLICIES[self.field].kind != "enum_list"
                or not isinstance(self.value, list)
                or len(self.value) < 2
                or len(ordered) != len(self.option_order)
                or not ordered.issubset(self.value)
            ):
                raise ValueError("option_order must rank distinct selected alternatives")
        has_relative = self.relative_delta is not None or self.expected_base is not None
        if self.op != OperationName.SET:
            if self.value is not None or self.strength is not None or has_relative:
                raise ValueError(f"{self.op} does not take value, strength or relative operands")
            return self
        if self.value is not None and not has_relative:
            return self
        if self.value is not None or self.relative_delta is None or self.expected_base is None:
            raise ValueError("SET requires a value or both relative_delta and expected_base")
        policy = FIELD_POLICIES[self.field]
        if policy.kind not in ("integer", "decimal"):
            raise ValueError(f"{self.field} does not allow relative updates")
        if policy.kind == "integer":
            INTEGER_VALUE.validate_python(self.relative_delta)
        _number_value(self.field, self.expected_base)
        _number_value(self.field, self.expected_base + self.relative_delta)
        return self


class UnresolvedNote(InputModel):
    text: ExactText
    strength: Strength | None = None
    evidence_text: ExactText | None = None
    scope_evidence: ExactText | None = None


class Mutation(InputModel):
    operation_id: UUID
    scope: Scope
    expected_versions: Versions
    operations: list[Operation] = Field(max_length=len(FIELD_POLICIES), strict=True)
    unresolved_notes: list[UnresolvedNote] = Field(default_factory=list, max_length=12, strict=True)

    @model_validator(mode="after")
    def validate_batch(self) -> Self:
        if not self.operations and not self.unresolved_notes:
            raise ValueError("mutation must contain operations or unresolved notes")
        if len({operation.field for operation in self.operations}) != len(self.operations):
            raise ValueError("a batch may change each field only once")
        levels = {}
        for note in self.unresolved_notes:
            if (
                note.strength is not None
                and levels.setdefault(note.text, note.strength) != note.strength
            ):
                raise ValueError("one note cannot have conflicting strengths in a single scope")
        if self.scope == Scope.PERSISTENT and any(
            operation.op == OperationName.RESET_TO_DEFAULT for operation in self.operations
        ):
            raise ValueError("RESET_TO_DEFAULT applies only to CURRENT_SEARCH")
        return self


class RelativeBaseMismatch(ValueError):
    pass


def open_conditions(document: dict) -> list[dict]:
    """Projection shared by the model, ranking and public reports, including pre-strength notes."""
    keys = ("text", "strength", "scope")
    distinct = dict.fromkeys(
        tuple(note.get(key) for key in keys)
        for note in document.get("unresolved_notes", [])
        if note.get("state") != "RESOLVED"
    )
    return [dict(zip(keys, values, strict=True)) for values in distinct]


def pending_required_condition(conditions: list[dict]) -> bool:
    # An unclassified historical condition still needs clarification before certifying a match.
    return any(condition["strength"] != Strength.SOFT for condition in conditions)


BUDGET_AMOUNTS = {"budget.max", "budget.target"}
COST_SCOPE = "budget.cost_scope"


def budget_basis(items: dict, key: str):
    return items.get(key, {}).get("cost_scope", _known_value(items, COST_SCOPE))


def effective_items(defaults: dict, overrides: dict) -> dict:
    merged = {**defaults, **overrides}
    # A cost basis bundled with a local amount cannot redefine another
    # amount inherited from a different scope.
    if overrides.get(COST_SCOPE, {}).get("bound_amounts"):
        for key in (BUDGET_AMOUNTS & defaults.keys()) - overrides.keys():
            if defaults[key]["state"] == "KNOWN":
                basis = budget_basis(defaults, key)
                if basis != _known_value(overrides, COST_SCOPE):
                    merged[key] = {**defaults[key], "cost_scope": basis}
    return merged


def merge_profiles(persistent: dict, current: dict) -> dict:
    return deepcopy(
        {
            "schema_version": 1,
            "items": effective_items(persistent["items"], current["items"]),
            "unresolved_notes": [*persistent["unresolved_notes"], *current["unresolved_notes"]],
        }
    )


def _known_value(items: dict, field: str):
    item = items.get(field)
    return item["value"] if item is not None and item["state"] == "KNOWN" else None


def _value_for_set(operation: Operation, items: dict):
    if operation.relative_delta is not None:
        value = _known_value(items, operation.field)
        if value is None or value != operation.expected_base:
            raise RelativeBaseMismatch(
                f"relative update base for {operation.field} is unknown or has changed"
            )
        return _number_value(operation.field, value + operation.relative_delta)
    if isinstance(operation.value, BaseModel):
        return operation.value.model_dump(mode="json")
    return deepcopy(operation.value)


def validate_related_fields(items: dict, changed_fields: set[str]) -> None:
    for lower, higher in (
        ("budget.target", "budget.max"),
        ("commute.target", "commute.max"),
        ("floor_area.min", "floor_area.target"),
    ):
        if lower in BUDGET_AMOUNTS and budget_basis(items, lower) != budget_basis(items, higher):
            continue
        if (
            lower not in changed_fields
            and higher not in changed_fields
            and not (lower in BUDGET_AMOUNTS and COST_SCOPE in changed_fields)
        ):
            continue
        low_value = _known_value(items, lower)
        high_value = _known_value(items, higher)
        if low_value is not None and high_value is not None and low_value > high_value:
            raise ValueError(f"{lower} cannot exceed {higher}")


OPERATION_STATES = {
    OperationName.SET: "KNOWN",
    OperationName.CLEAR: "UNKNOWN",
    OperationName.MARK_INDIFFERENT: "INDIFFERENT",
}


def update_budget_binding(items: dict, mutation: Mutation, changed: set[str]) -> None:
    """A bundled basis follows its amounts across edits and the final reset.

    A standalone cost preference is independent. Never guess a binding for
    older records or remove an explicit operation from this batch.
    """
    basis = items.get(COST_SCOPE)
    if not basis or basis["state"] != "KNOWN":
        return
    ops = {op.field: op.op for op in mutation.operations}
    if COST_SCOPE in ops:
        bound = sorted(k for k in BUDGET_AMOUNTS if ops.get(k) == OperationName.SET)
        if (
            bound
            and (COST_SCOPE in changed or basis.get("bound_amounts"))
            and basis.get("bound_amounts") != bound
        ):
            basis["bound_amounts"] = bound
            changed.add(COST_SCOPE)
        return
    bound = basis.get("bound_amounts")
    if not bound:
        return
    remaining = [key for key in bound if ops.get(key) != OperationName.RESET_TO_DEFAULT]
    if remaining == bound:
        return
    if remaining:
        basis["bound_amounts"] = remaining
    else:
        del items[COST_SCOPE]
    changed.add(COST_SCOPE)


def apply_mutation(
    document: dict,
    mutation: Mutation,
    *,
    source: str,
    evidence_ref: str,
    updated_at: datetime,
    base_document: dict | None = None,
) -> dict:
    """Apply a patch to a copy of the target scope, optionally using persistent defaults."""
    original_items = document["items"]
    base_items = base_document["items"] if base_document is not None else {}
    previous = effective_items(base_items, original_items)
    result = deepcopy(document)
    items = result["items"]
    metadata = {
        "source": source,
        "scope": mutation.scope.value,
        "evidence_ref": evidence_ref,
        "updated_at": updated_at.isoformat(),
    }
    changed_fields = set()
    for operation in mutation.operations:
        field = operation.field
        if operation.op == OperationName.RESET_TO_DEFAULT:
            if field in items:
                del items[field]
                changed_fields.add(field)
            continue

        policy = FIELD_POLICIES[field]
        state = OPERATION_STATES[operation.op]
        strength = None
        if state == "KNOWN" and operation.strength is not None:
            strength = operation.strength.value
        item = {
            "state": state,
            "value": _value_for_set(operation, previous) if state == "KNOWN" else None,
            "unit": policy.unit,
            "strength": strength,
            "basis": "EXPLICIT",
        }
        if operation.option_order:
            item["option_order"] = operation.option_order.copy()
        old_item = original_items.get(field)
        if (
            old_item is None
            or old_item.get("option_order") != item.get("option_order")
            or any(old_item.get(key) != value for key, value in item.items())
        ):
            items[field] = {**item, **metadata}
            changed_fields.add(field)

    if mutation.scope == Scope.CURRENT_SEARCH:
        update_budget_binding(items, mutation, changed_fields)
    validate_related_fields(effective_items(base_items, items), changed_fields)
    notes = result["unresolved_notes"]
    active = {note["text"]: note for note in notes if note["state"] == "UNRESOLVED"}
    for note in mutation.unresolved_notes:
        stored = active.get(note.text)
        if stored is None:
            stored = {"text": note.text, "state": "UNRESOLVED", **metadata}
            notes.append(stored)
            active[note.text] = stored
        if note.strength is not None and stored.get("strength") != note.strength:
            stored.update(metadata, strength=note.strength.value)
    return result
