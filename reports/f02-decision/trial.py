"""Blind paired evaluation of local reader on labelled synthetic ads. No API keys."""

import asyncio
import hashlib
import json
import os
from pathlib import Path

import bench
from f02_trial_setup import is_candidate

ROOT = Path(__file__).parent
FRESH = [
    [
        True,
        "Căn gác lửng",
        "Cho thuê riêng căn gác lửng, kê hai giường, 3,5 triệu/tháng. Khách mới đặt cọc khi ký.",
    ],
    [
        False,
        "Nhượng studio",
        "Nhượng toàn bộ studio với giá 3,5 triệu/tháng. Bổ sung sau buổi xem, mình đã giao chìa khóa cho khách thuê mới, xin phép đóng tin.",
    ],
    [
        False,
        "Phòng cạnh hồ",
        "Phòng cạnh hồ còn một suất ngủ. Bạn ở cùng mình trả 3,5 triệu/tháng cho một giường.",
    ],
    [
        True,
        "Căn hộ nhỏ",
        "Căn hộ nhỏ cho thuê nguyên căn 3,5 triệu/tháng. Chủ sắm thêm giường nếu cần.",
    ],
]


HOLDOUT = {
    "access": [
        [
            False,
            "Phòng đầu hồi",
            "Cho thuê phòng 3,5 triệu/tháng. Xin đừng tới xem nữa vì khách đã ký hợp đồng hôm qua.",
        ],
        [
            True,
            "Căn khép kín",
            "Căn khép kín cho thuê trọn căn 3,5 triệu/tháng. Người thuê có thể dọn đến từ thứ hai.",
        ],
        [
            True,
            "Phòng có gác",
            "Cho thuê riêng phòng có gác, hai giường, giá 3,5 triệu/tháng. Bếp dùng chung với tầng trên.",
        ],
        [
            False,
            "Tìm phòng",
            "Vợ chồng mình muốn thuê căn hộ 3,5 triệu/tháng. Chủ nhà còn phòng nhắn giúp.",
        ],
    ],
    "payments": [
        [
            True,
            "Căn hộ bàn giao mới",
            "Cho thuê căn hộ giá 3,5 triệu/tháng. Thanh toán ba tháng một lần.",
        ],
        [
            False,
            "Phòng gần trạm",
            "Cho thuê phòng riêng giá 3,5 triệu/tháng. Đây là mức ưu đãi cho 60 ngày đầu, sau đó tính theo bảng giá mới.",
        ],
        [
            True,
            "Studio có bếp",
            "Studio có bếp cho thuê nguyên căn giá 3,5 triệu/tháng, không thu phí thang máy.",
        ],
        [
            False,
            "Ở ghép",
            "Mình còn trống giường dưới trong phòng đang ở. Giá 3,5 triệu/tháng một suất.",
        ],
    ],
}


FINAL_HOLDOUT = {
    "tenancy": [
        [
            True,
            "Cho thuê phòng có ban công",
            "Nhà mình cho thuê riêng phòng có ban công giá 3,5 triệu/tháng. Vui lòng không chuyển cọc trước khi xem.",
        ],
        [
            False,
            "Chuyển hợp đồng",
            "Mình nhượng lại căn hộ 3,5 triệu/tháng. Cập nhật thêm là hai bên đã ký sang tên xong, cảm ơn mọi người.",
        ],
        [
            True,
            "Studio tầng hai",
            "Cho thuê trọn studio có hai giường đơn. Giá 3,5 triệu/tháng. Chìa khóa riêng.",
        ],
        [
            False,
            "Còn chỗ cho một người",
            "Phòng đã có mình và em gái, cần thêm bạn ở cùng. Mỗi người 3,5 triệu/tháng.",
        ],
    ],
    "contract": [
        [
            False,
            "Căn góc",
            "Cho thuê căn góc giá 3,5 triệu/tháng chỉ khi thanh toán cả năm. Trả từng tháng tính theo giá khác.",
        ],
        [
            True,
            "Cho thuê căn hộ nhỏ",
            "Cho thuê căn hộ nhỏ giá cố định 3,5 triệu/tháng. Miễn phí chỗ để xe trong tháng đầu.",
        ],
        [
            False,
            "Cần dọn gấp",
            "Mình cần thuê phòng riêng giá 3,5 triệu/tháng. Ai có căn trống liên hệ mình.",
        ],
        [
            True,
            "Nhà nguyên căn",
            "Nhà nguyên căn cho thuê giá 3,5 triệu/tháng, hợp đồng dài hạn. Cọc khi nhận chìa khóa.",
        ],
    ],
}


async def run():
    for key in list(os.environ):
        if key.startswith(("F02_", "GOOGLE_", "GEMINI_")):
            del os.environ[key]
    reader = bench.Loopback(17827)
    os.environ["F02_PORTAL_LOCAL_PORT"] = "17827"
    variant = os.environ["TRIAL"]
    os.environ["F02_DECISION_SUPPORT"] = str(int(is_candidate(bench.api.__file__)))
    with (ROOT / (os.environ.get("RESULT_NAME", variant) + ".jsonl")).open(
        "x", encoding="utf8"
    ) as f:
        for name, entries in (
            [("terms", bench.CASES["terms"]), ("fresh", FRESH)]
            if not os.environ.get("HOLDOUT")
            else list(
                (FINAL_HOLDOUT if os.environ["HOLDOUT"] == "final" else HOLDOUT).items()
            )
        ):
            docs = bench.synthetic(entries)
            for rev in (False, True):
                cache = {}
                for loss in range(4):
                    record = await bench.run(
                        reader, "linked", name, docs, rev, loss, cache
                    )
                    record["seal"] = hashlib.sha256(
                        json.dumps(entries).encode()
                    ).hexdigest()
                    print(json.dumps(record), file=f, flush=True)
                print(name, rev, len(cache), flush=True)


if __name__ == "__main__":
    asyncio.run(run())
