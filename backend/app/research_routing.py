"""Optional single local decision among executable reads. No model-generated URL or place."""

from pydantic import BaseModel, ConfigDict, Field

from .research_discovery import TYPE_LABELS
from .research_runtime import MODEL_LIMIT, ReaderPolicy, configured_reader, decision_reader


class Route(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    choice: int = Field(ge=0)


ROUTE = """Chọn bước tiếp theo giúp giải quyết điều kiện còn thiếu của người thuê.
Chỉ chọn chỉ số trong options. Ưu tiên bằng chứng trên căn có khả năng đáp ứng nhu cầu.
Nếu các lượt trước chỉ gặp tin không phù hợp, thử một hướng tìm khác. Chọn 0 để giữ lịch hiện tại."""


async def route(search, report, remaining, action_type):
    model = search.model
    if (
        search.routed
        or not search.adaptive
        or not model.local
        or not search.steps
        or not remaining["detail"]
        or not remaining["discovery"]
        or len(model.events) >= MODEL_LIMIT
        or not search.area
    ):
        return
    if not any(s["operation"] == "eno" and s["status"] in {"OK", "EMPTY"} for s in search.steps):
        return
    items = search.document["items"]
    preferences = {
        k: {
            field: v[field]
            for field in ("value", "strength", "option_order", "cost_scope")
            if field in v
        }
        for k, v in items.items()
        if v.get("state") == "KNOWN"
        and (
            k in {"property_type", "floor_area.min", "occupant_count", "priorities"}
            or k.startswith(("budget.", "amenities."))
        )
    }
    options = []
    for code in preferences.get("property_type", {}).get("option_order") or preferences.get(
        "property_type", {}
    ).get("value", []):
        if code in TYPE_LABELS:
            options.append((code, TYPE_LABELS[code]))
    from .domain import FIELD_POLICIES

    for key, item in preferences.items():
        if key.startswith("amenities.") and item.get("value") is True and key in FIELD_POLICIES:
            options.append((key, FIELD_POLICIES[key].label))
    if not options:
        return
    search.routed = True
    if search.normalized and decision_reader() and configured_reader() == ReaderPolicy.LINKED:
        # Keep the three local calls available for lease, status and entitlement.
        # A single catalog term needs no model choice. With several alternatives
        # keep the original broad search instead of guessing a preference.
        if len(options) == 1:
            query = f"{search.area} {options[0][1]}"
            search.enqueue(action_type("eno", "refine", query, "eno.vn", text_search=True))
        return
    decision = await model.call(
        "local_route",
        {
            "preferences": preferences,
            "missing": report["audit"]["missing_by_field"],
            "matched": report["summary"]["matched"],
            "previous": [[s["operation"], s["status"]] for s in search.steps],
            "remaining": remaining.copy(),
            "options": {str(i): label for i, (label, _) in enumerate(options, 1)},
        },
        Route,
        lambda reply: reply.choice,
    )
    if decision and decision <= len(options):
        # Bind only the original locality and an active catalog value. No answer text enters a URL.
        _, term = options[decision - 1]
        query = f"{search.area} {term}"
        search.enqueue(action_type("eno", "refine", query, "eno.vn", text_search=True))
