"""Out-of-sample synthetic scope challenge with the real scheduler queue and loopback model."""

import asyncio
import json
import sys

from app.research_local import Loopback
from test_evidence_engine import lead
from test_source_scope import example

# Positive and negative controls differ in entitlement, not just furniture.
GROUPS = [
    [
        (
            "private",
            "Nguyên phòng có giường tầng. Giá thuê 3,5 triệu/tháng cho cả phòng, điện nước thu riêng từng người.",
        ),
        ("share", "Phòng còn một suất ngủ ở giường trên, 3,5 triệu/tháng cho mỗi bạn."),
        ("private", "Cho thuê studio 3,5 triệu/tháng, sát chợ, chung sân để xe."),
    ],
    [
        (
            "share",
            "Phòng đang có hai bạn, tìm một bạn nữa cùng chia nhà. Phần bạn mới đóng 3,5 triệu/tháng.",
        ),
        ("private", "Phòng khép kín cho hai người ở, thuê trọn 3,5 triệu/tháng."),
        (
            "commerce",
            "Cửa hiệu chỉ được kinh doanh ban ngày, không được ở. Giá thuê 3,5 triệu/tháng.",
        ),
    ],
    [
        ("share", "One dorm bed left. Each guest owes 3,500,000 VND per month."),
        (
            "private",
            "Entire studio at 3,500,000 VND per month, two beds included. Shared laundry room.",
        ),
    ],
    [("share", "Một suất ở ghép trong phòng bốn người, mỗi người 3,5 triệu/tháng.")],
    [
        (
            "private",
            "Cho thuê nguyên căn 3,5 triệu/tháng, không ở ghép, tặng kèm giường đôi.",
        )
    ],
]


async def probe(port):
    for group, cases in enumerate(GROUPS, 1):
        s = example()
        s.model.local = Loopback(port)
        s.model.ask = None
        keys = []
        for i, (_, body) in enumerate(cases):
            row = lead(
                floor_area_m2=25, url=f"https://trohanoi.com/ha-noi/area/control.{i}"
            )
            (row,) = await s.read_document(row, body)
            keys.append(row.key)
            s.rows[row.key] = row
        assert not s.snapshot()[0]["leads"]
        await s.verify_pending(opportunistic=False)
        top = {r.key: r.match_group for r in s.snapshot()[0]["leads"]}
        assert len(s.model.events) <= 3
        print(
            json.dumps(
                {
                    "group": group,
                    "model": [[e["task"], e["status"]] for e in s.model.events],
                    "offers": [
                        {
                            "gold": kind,
                            "reader": s.model.outcomes.get(k),
                            "top": top.get(k),
                        }
                        for k, (kind, _) in zip(keys, cases, strict=True)
                    ],
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    asyncio.run(probe(int(sys.argv[1])))
