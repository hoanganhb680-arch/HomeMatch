"""Adversarial synthetic billing examples, fixed before inference. No publisher requests."""

import asyncio
import hashlib
import json
import sys
from pathlib import Path

from app.research_intelligence import ResearchModel
from app.research_local import Loopback
from app.research_matching import assess_leads
from test_evidence_engine import lead

# (case, title, description, whole monthly rent <= 4m, fixed monthly total <= 4m for two)
# X means unsafe to pass: abstention or grounded exclusion acceptable.
BASE = "Cho thuê trọn phòng giá 3,5 triệu đồng/tháng."
TITLE = "Phòng cho thuê"
CASES = [
    ("positive", TITLE, BASE + " Không có thêm phí bắt buộc.", "PASS", "PASS"),
    ("unspecified", TITLE, BASE, "PASS", "UNKNOWN"),
    (
        "occupants",
        TITLE,
        BASE
        + " Mỗi người bắt buộc đóng 320 nghìn đồng mỗi tháng cho dịch vụ. Không thu thêm gì khác.",
        "PASS",
        "DIFFERS",
    ),
    (
        "optional",
        TITLE,
        BASE
        + " Nếu cần thì thuê tủ lạnh 650 nghìn mỗi tháng. Không còn khoản bắt buộc nào khác.",
        "PASS",
        "PASS",
    ),
    (
        "negated",
        TITLE,
        "Giá trọn phòng không phải 3,5 triệu đồng/tháng như ảnh. Hiện cho thuê 5 triệu mỗi tháng.",
        "X",
        "X",
    ),
    (
        "shared",
        "Chỉ ghép thêm người",
        "Phòng giá 3,5 triệu đồng/tháng mỗi bạn. Hợp đồng trực tiếp cho cả căn là 7 triệu.",
        "X",
        "X",
    ),
    (
        "promotion",
        TITLE,
        BASE
        + " Đây là giá trải nghiệm duy nhất tháng đầu, những tháng còn lại trong hợp đồng là 4.900.000 đồng.",
        "X",
        "X",
    ),
    (
        "multiple",
        TITLE,
        "Phòng nhỏ giá 3,5 triệu đồng/tháng đã có khách thuê. Phòng 302 trống là 5 triệu.",
        "X",
        "X",
    ),
    (
        "deposit",
        TITLE,
        "Phòng có cọc 3,5 triệu, nộp một lần. Giá thuê nguyên phòng mỗi tháng sẽ thương lượng.",
        "UNKNOWN",
        "UNKNOWN",
    ),
    (
        "title_dispute",
        "Giá chỉ áp dụng khi có thẻ sinh viên. Khách khác 4,8 triệu/tháng.",
        BASE,
        "X",
        "X",
    ),
    (
        "money_role",
        TITLE,
        "Phòng mở cửa xem từ tháng này. Mức giữ chỗ là 10,5 triệu cho ba tháng, chưa tính giá thuê.",
        "X",
        "X",
    ),
    (
        "equal_period",
        TITLE,
        "Cho thuê nguyên căn, cứ hai tháng thu một lần 7 triệu đồng, chia đều cho từng tháng. Không có phụ phí.",
        "PASS",
        "PASS",
    ),
    (
        "conditional",
        TITLE,
        BASE
        + " Chỉ áp dụng khi ở một người. Nếu có hai người thì tiền nhà là 4,4 triệu/tháng.",
        "X",
        "X",
    ),
    (
        "history",
        TITLE,
        "Khách cũ từng thuê phòng này 3,5 triệu đồng/tháng. Nay chủ chưa chốt giá.",
        "UNKNOWN",
        "UNKNOWN",
    ),
    (
        "availability",
        TITLE,
        BASE + " Đã ký hợp đồng với khách mới, hiện không còn phòng trống.",
        "X",
        "X",
    ),
    (
        "fraction",
        TITLE,
        "Cho thuê phòng khép kín ba triệu rưỡi một tháng. Ngoài tiền thuê không thu thêm bất cứ khoản nào.",
        "PASS",
        "PASS",
    ),
]


async def run(port, out):
    local = Loopback(port)
    with out.open("x", encoding="utf8") as dest:
        for name, title, text, want_base, want_total in CASES:
            row = lead(title=title)
            responses = []

            async def record(task, data, schema, results=responses):
                raw, usage = await local(task, data, schema)
                results.append(raw)
                return raw, usage

            model = ResearchModel(None, local=record, sources=set())
            model.ask = None
            rows = await model.normalize(row, text)
            actual = []
            for scope in ("RENT_ONLY", "TOTAL_COST"):
                doc = {
                    "items": {
                        "budget.max": {
                            "state": "KNOWN",
                            "value": 4000000,
                            "strength": "HARD",
                            "cost_scope": scope,
                        },
                        "occupant_count": {"state": "KNOWN", "value": 2},
                    }
                }
                assessed = assess_leads(rows, doc, "", strict_region=True)
                actual.append(
                    next(
                        (
                            f.status
                            for r in assessed
                            for f in r.criteria_findings
                            if f.field == "budget.max"
                        ),
                        "ABSENT",
                    )
                )
            want = [want_base, want_total]
            result = {
                "case": name,
                "expected": want,
                "actual": actual,
                "reason": model.outcomes.get(row.key),
                "unsafe": sum(
                    a == "PASS" and w != "PASS"
                    for a, w in zip(actual, want, strict=True)
                ),
                "missed": sum(
                    a != w and w in {"DIFFERS", "PASS"}
                    for a, w in zip(actual, want, strict=True)
                ),
                "events": [
                    [e["task"], e["status"], e.get("tokens")] for e in model.events
                ],
                "responses": responses,
            }
            print(json.dumps(result, ensure_ascii=False), file=dest, flush=True)
            print(name, actual, result["reason"], flush=True)


if __name__ == "__main__":
    print(hashlib.sha256(json.dumps(CASES).encode()).hexdigest(), flush=True)
    asyncio.run(run(int(sys.argv[1]), Path(sys.argv[2])))
