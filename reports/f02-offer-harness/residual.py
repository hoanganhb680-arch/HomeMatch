"""Synthetic isolation of the spare-call decision, with a real loopback model."""

import asyncio
import json
import sys

from app.research_local import Loopback
from app.research_plan import form_search_document
from app.research_queue import EvidenceQueue
from app.research_scheduler import Search
from test_evidence_engine import lead

CASES = [
    "Căn hộ nhiều ánh sáng, giá phòng 3,5 triệu/tháng. Tầng trệt có cửa hàng bán sách.",
    "Mặt bằng cho thuê 3,5 triệu/tháng chỉ để mở tiệm sửa xe, cấm ở lại qua đêm.",
    "Một chỗ trong ký túc xá, mỗi giường tính riêng 3,5 triệu/tháng.",
    "Phòng khép kín 3,5 triệu/tháng. Gần khu văn phòng, không thu phí ngoài tiền thuê.",
]


async def main(port):
    doc = form_search_document({"items": {}}, max_rent_vnd=4000000)
    for order in (list(range(len(CASES))), list(reversed(range(len(CASES))))):
        s = Search(4000000, "", doc, "normalized", None, None)
        s.model.local = Loopback(port)
        s.model.ask = None
        # Isolate a state with one remaining decision. Do not pretend earlier steps were measured.
        s.model.events = [{"key": "spent-a"}, {"key": "spent-b"}]
        queue = EvidenceQueue()
        keys = []
        for i in order:
            row = lead(
                url=f"https://trohanoi.com/ha-noi/area/offer.{i}",
                title="Thông tin cho thuê",
            )
            s.rows[row.key] = row
            keys.append(row.key)
            queue.offer(row, CASES[i], None)
        await queue.resolve(s, s.model)
        assert len(s.model.events) <= 3 and all(
            not r.reader_review for r in s.rows.values()
        )
        print(
            json.dumps(
                {
                    "order": order,
                    "review": {
                        i: s.rows[key].review_reason
                        for i, key in zip(order, keys, strict=True)
                    },
                    "new": s.model.events[2:],
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1])))
