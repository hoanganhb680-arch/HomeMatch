"""Fresh synthetic counterexamples added after the grouped cases."""

import asyncio
import runpy
from pathlib import Path

prog = runpy.run_path(str(Path(__file__).with_name("challenge.py")))
groups = [
    [
        "Single apartment, renovated. Available for a tour.",
        "Private apartment listing, but the amount buys one bunk only.",
        "Phòng cho thuê có gác lửng. Đã có khách ký hợp đồng rồi.",
        "Cho thuê mặt bằng làm cửa hàng, không được ở.",
        "Căn hộ có ba phòng ngủ, ban công.",
        "Giá thuê chỉ áp dụng tuần đầu tiên, sau đó tính lại.",
    ],
    [
        "Studio thuê nguyên căn giá 3,5 triệu/tháng. Sân phơi chung.",
        "Giá quảng cáo 3,5 triệu/tháng chỉ áp dụng khi ở chung với chủ và chia phòng.",
        "Căn hộ này đã ngừng cho thuê. Giá 3,5 triệu/tháng.",
        "Cho thuê văn phòng làm việc giá 3,5 triệu/tháng.",
        "Còn một giường giá 3,5 triệu/tháng.",
        "Thuê cả phòng 3,5 triệu/tháng, thanh toán hàng tháng.",
    ],
]


async def check():
    for mode in ["timeout", "live"]:
        for i, g in enumerate(groups):
            await prog["check"](17827, mode, f"hold-{i}", g, [[0, 4], [0, 5]][i], not i)


asyncio.run(check())
