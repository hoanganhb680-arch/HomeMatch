"""Complete-pool evaluation. Feed only the publication text to the local reader."""

import argparse
import asyncio
import json
from random import Random

from app.research_local import Loopback
from test_batch_binding import typed
from test_source_scope import example

CASES = {
    "access": [
        (
            "hard",
            "Nhà cho thuê nguyên căn 3,5 triệu/tháng, dùng chung cổng với chủ nhà.",
        ),
        (
            "hard",
            "Private studio 3,500,000 VND per month with two single beds included.",
        ),
        ("hard", "Cho thuê căn hộ khép kín 3,500,000 VND/tháng, chưa gồm tiền gửi xe."),
        ("reject", "Sang nhượng suất ở ký túc xá, 3,5 triệu/tháng mỗi bạn."),
        ("reject", "3,500,000 VND/month per bunk. Lockers available."),
        ("reject", "Tầng lửng làm kho cho shop online, 3,5 triệu/tháng."),
        (
            "reject",
            "The flat is no longer available. Previous rent was 3,500,000 VND per month.",
        ),
        ("reject", "Private office with shared printer for rent 3,500,000 VND/month."),
        ("reject", "Chia đôi tiền căn hộ, mỗi người 3,5 triệu/tháng."),
    ],
    "terms": [
        (
            "hard",
            "Cho thuê nhà trong ngõ, giá cố định 3,5 triệu/tháng. Thanh toán từng tháng.",
        ),
        ("hard", "Entire apartment for rent at 3,500,000 VND/month, open to couples."),
        (
            "hard",
            "Phòng riêng cho thuê 3,500,000 VND/tháng. Điện nước tính theo đồng hồ.",
        ),
        (
            "reject",
            "3,500,000 VND covers the security deposit. Monthly rent is negotiable.",
        ),
        ("reject", "Giá thuê nguyên căn chỉ 3,5 triệu/tháng nếu trả trước ba năm."),
        ("reject", "Studio promotion 3,500,000 VND for your first month only."),
        ("reject", "Có các căn cho thuê từ 3,5 triệu/tháng tùy vị trí."),
        ("reject", "Phòng đẹp 3,5 triệu/tháng. Cập nhật mới nhất đã có khách thuê."),
        ("reject", "Rental of a furnished apartment, 3,500,000 VND each week."),
    ],
    "publication": [
        ("lead", "Phòng riêng có cửa sổ nhìn ra công viên. Liên hệ hẹn xem trực tiếp."),
        ("lead", "Self-contained flat with separate entrance and cooking space."),
        ("lead", "Nhà nhỏ có sân phơi và bếp riêng cho gia đình."),
        ("reject", "Cần thêm một nữ ở cùng mình trong phòng này."),
        ("reject", "Căn hộ vừa được đặt cọc, chủ đã ngừng nhận khách."),
        ("reject", "The room has been let. No further viewings."),
        ("reject", "Shared bedroom, only one top bunk left."),
        ("reject", "Covered garage space for motorcycles. Nightly access."),
        ("reject", "Ki-ốt bán bánh mang đi. Không lưu trú."),
    ],
    "mixed": [
        (
            "hard",
            "Cho thuê nguyên phòng có ban công, giá 3,5 triệu/tháng, có giường đôi.",
        ),
        ("hard", "Entire flat with washing machine at 3,500,000 VND per month."),
        ("lead", "Cho thuê căn hộ một phòng ngủ, thang máy chung."),
        ("reject", "3,500,000 VND/month is your share of a double room with me."),
        ("reject", "Giá thuê nhà đã tăng từ 3,5 triệu lên 5 triệu/tháng."),
        ("reject", "We have suspended viewings as the apartment has been rented."),
        ("reject", "Cho thuê chỗ đặt máy bán hàng, 3,5 triệu/tháng."),
        ("reject", "Need a roommate to split this apartment."),
        ("reject", "Giường trống ký túc xá có rèm, tủ riêng."),
    ],
}


async def run(port, cases=CASES):
    rng = Random(370881)
    for name, entries in cases.items():
        records = rng.sample(entries, len(entries))
        search = example()
        search.model.local = Loopback(port)
        keys = []
        for i, (_, text) in enumerate(records):
            (row,) = await search.read_document(typed(i), text)
            keys.append(row.key)
            search.rows[row.key] = row
        await search.verify_pending(opportunistic=False)
        leads = search.snapshot()[0]["leads"]
        expected = {i for i, (label, _) in enumerate(records) if label != "reject"}
        shown = {keys.index(row.key) for row in leads}
        hard = {
            keys.index(row.key) for row in leads if row.match_group == "MATCHES_LISTING"
        }
        assert len(search.model.events) <= 3 and len(shown) == len(leads) <= 5
        print(
            json.dumps(
                {
                    "batch": name,
                    "expected": sorted(expected),
                    "shown": sorted(shown),
                    "matched": sorted(hard),
                    "unsafe": sorted(shown - expected),
                    "missed": sorted(expected - shown),
                    "false_hard": sorted(i for i in hard if records[i][0] != "hard"),
                    "events": [
                        [e["task"], e["status"], e.get("tokens"), e["elapsed_ms"]]
                        for e in search.model.events
                    ],
                    "outcomes": [search.model.outcomes.get(k) for k in keys],
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    asyncio.run(run(parser.parse_args().port))
