"""Pure compilation of a saved snapshot and a request-local override."""

from dataclasses import dataclass

from .domain import budget_basis

_OMITTED = object()


def known_value(items: dict, field: str):
    """Read a possibly partial research snapshot without using unknown values."""
    item = items.get(field, {})
    return item.get("value") if item.get("state") == "KNOWN" else None


def is_ceiling(field: str, strength: str | None) -> bool:
    """A maximum bounds the search unless explicitly flexible. Targets never do."""
    return field in {"budget.max", "budget.total_max"} and strength != "SOFT"


def form_search_document(document: dict, *, area: str | None = None, max_rent_vnd=_OMITTED) -> dict:
    """Apply form fields only to this run. A blank field explicitly removes that limit."""
    items = dict(document["items"])
    if area is not None:
        items.pop("location.area", None)
        if area.strip():
            items["location.area"] = {"state": "KNOWN", "value": area.strip(), "strength": "HARD"}
    if max_rent_vnd is not _OMITTED:
        saved_basis = budget_basis(items, "budget.max")
        saved = items.pop("budget.max", None)
        if (
            saved
            and saved.get("state") == "KNOWN"
            and is_ceiling("budget.max", saved.get("strength"))
            and saved_basis == "TOTAL_COST"
        ):
            # Independent constraints. Keep the same non-soft total cap that compile_search uses.
            items["budget.total_max"] = {**saved, "cost_scope": "TOTAL_COST"}
        if max_rent_vnd is not None:
            items["budget.max"] = {
                "state": "KNOWN",
                "value": max_rent_vnd,
                "strength": "HARD",
                "cost_scope": "RENT_ONLY",
            }
        # A saved target still uses its own cost basis, even if this form sets a rent cap.
        if (
            "budget.total_max" not in items
            and items.get("budget.target", {}).get("state") != "KNOWN"
        ):
            items.pop("budget.cost_scope", None)
    return dict(document, items=items)


@dataclass(frozen=True)
class SearchPlan:
    area: str
    anchor: str
    ceiling: int | None
    document: dict

    @property
    def query(self) -> str:
        return self.area or self.anchor


def compile_search(profile: dict, origin: str, inputs: dict) -> SearchPlan:
    document = profile["profile"]
    saved = document["items"].get("budget.max", {})
    hard_cap = (
        saved["value"]
        if saved.get("state") == "KNOWN" and saved.get("strength") == "HARD"
        else None
    )
    overrides = dict(inputs)
    trial = overrides.pop("trial_changes", None)
    if origin in {"LEGACY", "PILOT"} and overrides.get("max_rent_vnd") is None:
        # Legacy REST cannot tell an omitted amount from an explicit removal.
        overrides.pop("max_rent_vnd", None)
    if overrides:
        document = form_search_document(document, **overrides)

    if trial:
        from .research_options import apply_trial

        document = apply_trial(document, trial)
    items = document["items"]
    limits = [
        known_value(items, key)
        for key, item in items.items()
        if is_ceiling(key, item.get("strength"))
    ]
    if origin in {"LEGACY", "PILOT"}:
        limits.append(hard_cap)
    ceiling = min((v for v in limits if v is not None), default=None)
    area = known_value(items, "location.area") or ""
    anchor = known_value(items, "location.anchor") or ""
    if "area" in overrides and overrides["area"] is not None and not area:
        # Explicit wide search; the saved destination is still assessed, not used as a filter.
        anchor = ""
    return SearchPlan(area, anchor, ceiling, document)
