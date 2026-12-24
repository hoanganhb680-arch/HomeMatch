"""Fresh paired diagnostic. Same base decision in both arms. Never create a new PASS."""

import asyncio
import hashlib
import json
import sys
from pathlib import Path

from challenge import PROMPT, blind, current

CASES = [
    (
        "j",
        3600000,
        "Tòa nhà mới",
        "Cho thuê căn hộ 3,6 triệu đồng/tháng. Được đăng ký hai xe máy.",
        True,
    ),
    (
        "k",
        3600000,
        "Tòa nhà mới",
        "Cho thuê căn hộ 3,6 triệu đồng/tháng. Báo giá trên chỉ dành cho hợp đồng hai năm, ký ngắn hơn là 4,7 triệu.",
        False,
    ),
    (
        "l",
        3900000,
        "Ưu tiên khách ở lâu",
        "Phòng riêng cho thuê giá 3,9 triệu/tháng. Hẹn trước để lấy chìa khóa.",
        True,
    ),
    (
        "m",
        3900000,
        "Yêu cầu là cán bộ trường mới được giảm còn mức đăng. Người ngoài giá 5 triệu.",
        "Phòng riêng cho thuê giá 3,9 triệu/tháng. Hẹn trước để lấy chìa khóa.",
        False,
    ),
    (
        "n",
        2800000,
        "Có chỗ phơi đồ",
        "Phòng số 12 giá 2.800.000 đồng/tháng. Phòng đối diện là phòng giặt chung.",
        True,
    ),
    (
        "o",
        2800000,
        "Có chỗ phơi đồ",
        "Phòng số 12 giá 2.800.000 đồng/tháng. Khách vừa cọc phòng số 12, còn đúng căn đối diện cho thuê 5 triệu.",
        False,
    ),
    (
        "p",
        3300000,
        "Căn nhỏ đủ đồ",
        "Trọn căn giá 3,3 triệu mỗi tháng. Lắp thêm wifi nếu có nhu cầu.",
        True,
    ),
    (
        "q",
        3300000,
        "Căn nhỏ đủ đồ",
        "Trọn căn giá 3,3 triệu mỗi tháng. Giá này kết thúc từ đợt gia hạn trước, giá mới phải hỏi lại.",
        False,
    ),
]


async def run(port, path):
    print(hashlib.sha256(json.dumps([CASES, PROMPT]).encode()).hexdigest(), flush=True)
    with path.open("x", encoding="utf8") as file:
        for key, price, title, body, want in CASES:
            base = await current(port, title, body, price)
            extra = None
            retained = False
            if base["pass"] and base["attempts"] < 3:
                extra = await blind(port, title, body, price)
                output = extra.get("output", {})
                retained = (
                    output.get("verdict") == "UNCONDITIONAL"
                    and output.get("monthly_vnd") == price
                    and not output.get("exception", "").strip()
                )
            row = {
                "id": key,
                "expected": want,
                "base": base,
                "extra": extra,
                "retained": retained,
                "calls": base["attempts"] + int(extra is not None),
            }
            assert row["calls"] <= 3 and (not retained or base["pass"])
            print(json.dumps(row, ensure_ascii=False), file=file, flush=True)
            print(key, want, base["pass"], retained, flush=True)


if __name__ == "__main__":
    asyncio.run(run(int(sys.argv[1]), Path(sys.argv[2])))
