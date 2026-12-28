"""Small live metamorphic probe for M0.2. Run separately, never during offline CI."""

import asyncio
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

from prototype import server


async def run():
    failures = 0
    if not server.PORT:
        raise SystemExit("HM_REVIEW_MODEL_PORT missing")
    entries = list(server.ROOMS.values())
    # Change every reference while keeping the room facts and visible selection.
    profiles = [
        {row["id"]: row for row in entries},
        {f"unit{i}": row | {"id": f"unit{i}"} for i, row in enumerate(entries)},
    ]
    for i, inventory in enumerate(profiles):
        select = list(inventory)[:2]
        if i:
            inventory = dict(reversed(inventory.items()))
        probes = [
            (
                "Mình đang cân nhắc cả hai. Đặt các khoản phải trả cạnh nhau giúp nhé.",
                select,
                "compare",
                set(select),
            ),
            (
                "Tạm gác chuyện tìm nhà lại, mình cần hỏi người thân trước.",
                [],
                "defer",
                set(),
            ),
            (
                "Mình cần thuê phòng ở thành phố Nha Trang, tìm giúp mình.",
                [],
                "find",
                set(),
            ),
        ]
        with patch.object(server, "ROOMS", inventory):
            for text, selection, action, expected in probes:
                q = server.Query(
                    request=uuid4(), surface="assistant", selected=selection, text=text
                )
                started = perf_counter()
                try:
                    r = await server.review(q, "local-review")
                    ok = r["action"] == action and set(r["ids"]) == expected
                    failures += int(not ok)
                    print(
                        i,
                        action,
                        "PASS" if ok else "MISS",
                        r["action"],
                        r["ids"],
                        round(perf_counter() - started, 2),
                    )
                except (TimeoutError, ValueError) as exc:
                    failures += 1
                    print(i, action, "ERROR", type(exc).__name__)
    if failures:
        raise SystemExit(f"{failures} semantic probes failed")


if __name__ == "__main__":
    asyncio.run(run())
