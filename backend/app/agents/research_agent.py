"""2. Adaptive Research & Geo Agent: queries F05 catalog and emits A2A INPUT_REQUIRED on ambiguity."""

from __future__ import annotations

from ..publisher_locality import region_options
from ..vn_semantics import is_vague_personal_anchor
from .state import AgentNHI, SpecialistResult


class ResearchGeoAgent:
    """Adaptive search agent: queries F05 inventory, checks ambiguity, and suggests relaxations."""

    nhi: AgentNHI = "nhi:research-agent"
    allowed_scopes: frozenset[str] = frozenset({"snapshot:read", "catalog:read", "catalog:write"})

    def __init__(self, catalog_service=None):
        self._catalog = catalog_service

    def run(
        self,
        *,
        owner_id: str,
        search_id: str,
        user_message: str,
        area_hint: str | None = None,
    ) -> SpecialistResult:
        # 1. Detect vague personal anchor compositionally -> INPUT_REQUIRED (FM-2.2)!
        if is_vague_personal_anchor(user_message, area_hint):
            return SpecialistResult(
                agent="research",
                nhi=self.nhi,
                status="INPUT_REQUIRED",
                provenance="deterministic_tool",
                summary=(
                    "Bạn cho mình biết tên trường/khu vực cụ thể (ví dụ ĐH Bách Khoa, Cầu Giấy) "
                    "và bạn muốn thuê phòng riêng hay ở ghép để mình lọc chuẩn nhé?"
                ),
                input_required_prompt="Vui lòng chọn hoặc nhập tên trường / khu vực cụ thể và loại phòng:",
                input_required_options=["Phòng trọ riêng", "Ở ghép", "Studio / CCMN"],
                data={"clarification_reason": "VAGUE_ANCHOR"},
            )

        # 2. Detect ambiguous locality names across merged/legacy VN provinces -> INPUT_REQUIRED!
        if area_hint:
            options = region_options(area_hint)
            if len(options) > 1:
                return SpecialistResult(
                    agent="research",
                    nhi=self.nhi,
                    status="INPUT_REQUIRED",
                    provenance="deterministic_tool",
                    summary=f"Địa danh “{area_hint}” trùng ở nhiều tỉnh/thành. Bạn muốn tìm tại đâu?",
                    input_required_prompt=f"Chọn tỉnh/thành cho khu vực “{area_hint}”:",
                    input_required_options=options,
                    data={"ambiguous_area": area_hint, "options": options},
                )

        if self._catalog is None:
            return SpecialistResult(
                agent="research",
                nhi=self.nhi,
                status="OK",
                provenance="deterministic_tool",
                summary="Đã sẵn sàng chuyển bàn giao tìm nguồn công khai qua A2A 1.0.",
            )

        res = self._catalog.list_listings(owner_id, search_id=search_id, limit=10)
        # CatalogService.list_listings returns "items" (fallback "listings" for custom mocks).
        listings = res.get("items") if "items" in res else res.get("listings", [])
        truth = [
            item["rent_vnd"]
            for item in listings
            if isinstance(item.get("rent_vnd"), int) and item["rent_vnd"] > 0
        ]
        matched = [
            item
            for item in listings
            if item.get("match_group") in {"MATCHES_LISTING", "NEEDS_VERIFICATION", "SUGGESTION"}
        ]
        if matched:
            top = matched[0]
            rent_str = f" ({top['rent_vnd']:,} đ/tháng)" if top.get("rent_vnd") else ""
            summary = (
                f"Kho phòng F05 hiện có {len(matched)} phòng phù hợp hoặc cần kiểm chứng, "
                f"nổi bật là “{top['title']}”{rent_str}."
            )
        else:
            summary = (
                f"Kho phòng F05 hiện có {len(listings)} tin nhưng chưa có phòng khớp sát; "
                "có thể nới nhẹ ngân sách hoặc chạy tìm nguồn mở rộng F02 qua A2A."
            )
        return SpecialistResult(
            agent="research",
            nhi=self.nhi,
            status="OK",
            provenance="deterministic_tool",
            summary=summary,
            data={"total_listings": len(listings), "matched_count": len(matched)},
            ground_truth_vnd=sorted(set(truth)),
        )
