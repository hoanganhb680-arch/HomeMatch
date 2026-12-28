import time
from uuid import uuid4

from test_api import create_conversation

from app.db import ResearchJob, Snapshot, uid

pytest_plugins = ["test_api"]


def _seed_research_job(app, owner: str, search_id: str, leads: list[dict], *, expires_at: float):
    with app.state.sessions.begin() as db:
        snap = Snapshot(
            id=uid(),
            owner_id=owner,
            search_id=search_id,
            document={"versions": {"current_search": 0, "persistent": 0}, "profile": {"items": {}}},
        )
        db.add(snap)
        db.flush()
        job = ResearchJob(
            id=uid(),
            owner_id=owner,
            search_id=search_id,
            snapshot_id=snap.id,
            versions={"current_search": 0, "persistent": 0},
            request_id=str(uuid4()),
            fingerprint=f"fp-{uid()}",
            inputs={"area": "Tây Hồ"},
            origin="FORM",
            status="COMPLETED",
            deadline=time.time() + 120,
            report={"leads": leads, "uncertain": [], "sources": []},
            expires_at=expires_at,
        )
        db.add(job)
        db.flush()
        return job.id


def _sample_lead(
    *,
    offer_id: str,
    url: str,
    title: str,
    rent_vnd: int,
    room_fee_vnd: int = 100_000,
    person_fee_vnd: int = 150_000,
    floor_area_m2: float = 25.0,
    street_address: str = "12 Xuân La",
    possible_duplicate_urls: list[str] | None = None,
) -> dict:
    return {
        "offer_id": offer_id,
        "url": url,
        "title": title,
        "source": "Trọ Hà Nội",
        "price_quote": f"{rent_vnd:,} đ/tháng",
        "rent_vnd": rent_vnd,
        "detail_price_quote": f"{rent_vnd:,} đ/tháng",
        "evidence": "MONTHLY_MENTION",
        "street_address": street_address,
        "published_district": "Tây Hồ",
        "published_region": "Hà Nội",
        "floor_area_m2": floor_area_m2,
        "area_locator": "about.floorSize",
        "area_excerpt": f"{floor_area_m2:g} m²",
        "published_property_type": "ROOM",
        "property_type_locator": "title",
        "room_fee_vnd": room_fee_vnd,
        "person_fee_vnd": person_fee_vnd,
        "availability": "PUBLISHED_VACANT",
        "possible_duplicate_urls": possible_duplicate_urls or [],
    }


def test_save_research_offer_idempotent_restore_and_read_only_source(clients):
    alice, bob, _ = clients
    thread = create_conversation(alice, "Tìm trọ Tây Hồ")
    search_id = thread["search_id"]
    lead = _sample_lead(
        offer_id="tro:a1",
        url="https://trohanoi.com/phong-a1",
        title="Phòng khép kín Xuân La",
        rent_vnd=3_600_000,
    )
    job_id = _seed_research_job(alice.app, "an", search_id, [lead], expires_at=time.time() + 3600)

    first = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={
            "origin": "RESEARCH",
            "job_id": job_id,
            "offer_key": "tro:a1",
            "note": "Gần trường, hỏi thêm tiền điện",
        },
    )
    assert first.status_code == 201
    saved = first.json()
    assert saved["origin"] == "RESEARCH"
    assert saved["status"] == "SAVED"
    assert saved["note"] == "Gần trường, hỏi thêm tiền điện"
    assert saved["rent_vnd"] == 3_600_000
    assert saved["room_fee_vnd"] == 100_000
    assert saved["person_fee_vnd"] == 150_000

    # Cross-account isolation: Bob cannot read, save into, update, or delete Alice's saved offers.
    assert bob.get(f"/v1/saved-offers?search_id={search_id}").status_code == 403
    assert (
        bob.post(
            f"/v1/saved-offers?search_id={search_id}",
            json={"origin": "RESEARCH", "job_id": job_id, "offer_key": "tro:a1"},
        ).status_code
        == 403
    )
    assert bob.patch(f"/v1/saved-offers/{saved['id']}", json={"note": "hack"}).status_code == 404
    assert bob.delete(f"/v1/saved-offers/{saved['id']}").status_code == 404

    # Source fields of a RESEARCH offer are read-only; personal note & status are editable.
    assert (
        alice.patch(f"/v1/saved-offers/{saved['id']}", json={"rent_vnd": 2_000_000}).status_code
        == 422
    )
    dismissed = alice.patch(
        f"/v1/saved-offers/{saved['id']}",
        json={"status": "DISMISSED", "note": "Tạm bỏ vì tầng 5"},
    )
    assert dismissed.status_code == 200
    assert dismissed.json()["status"] == "DISMISSED"
    assert dismissed.json()["note"] == "Tạm bỏ vì tầng 5"

    # Re-saving the same research offer restores status=SAVED without creating a duplicate row.
    resaved = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={"origin": "RESEARCH", "job_id": job_id, "offer_key": "tro:a1"},
    )
    assert resaved.status_code == 201
    assert resaved.json()["id"] == saved["id"]
    assert resaved.json()["status"] == "SAVED"
    assert resaved.json()["note"] == "Tạm bỏ vì tầng 5"

    listing = alice.get(f"/v1/saved-offers?search_id={search_id}").json()
    assert len(listing["offers"]) == 1


def test_manual_offer_idempotency_conflict_and_editing(clients):
    alice, _, _ = clients
    search_id = create_conversation(alice, "So sánh tin ngoài")["search_id"]
    req_id = str(uuid4())
    payload = {
        "origin": "MANUAL",
        "request_id": req_id,
        "title": "Phòng bạn gửi ở Cầu Giấy",
        "url": "https://example.com/phong-ban-gui?ref=chat",
        "address": "45 Dương Quảng Hàm, Cầu Giấy, Hà Nội",
        "rent_vnd": 4_200_000,
        "room_fee_vnd": 200_000,
        "person_fee_vnd": 0,
        "floor_area_m2": 24.5,
        "property_type": "ROOM",
        "source_text": "Cho thuê phòng 24.5m2 giá 4,2 triệu, phí dịch vụ 200k/phòng.",
        "note": "Chưa rõ giá điện nước",
    }
    first = alice.post(f"/v1/saved-offers?search_id={search_id}", json=payload)
    assert first.status_code == 201
    created = first.json()

    # Exact replay with same request_id returns the exact same record.
    replay = alice.post(f"/v1/saved-offers?search_id={search_id}", json=payload)
    assert replay.status_code == 201
    assert replay.json()["id"] == created["id"]

    # Reusing request_id with a different payload returns 409 REQUEST_CONFLICT.
    conflict = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={**payload, "rent_vnd": 4_500_000},
    )
    assert conflict.status_code == 409
    assert conflict.json()["status"] == "REQUEST_CONFLICT"

    # Manual offers allow updating fees/rent/notes cleanly.
    updated = alice.patch(
        f"/v1/saved-offers/{created['id']}",
        json={"room_fee_vnd": 250_000, "note": "Chủ nhà báo gửi xe 100k"},
    )
    assert updated.status_code == 200
    assert updated.json()["room_fee_vnd"] == 250_000
    assert updated.json()["note"] == "Chủ nhà báo gửi xe 100k"

    # Deleting removes it permanently.
    deleted = alice.delete(f"/v1/saved-offers/{created['id']}")
    assert deleted.status_code == 200
    assert alice.get(f"/v1/saved-offers?search_id={search_id}").json()["offers"] == []

    # Minimal manual offer with only a title (no rent, area, address, property_type, or URL) succeeds cleanly.
    minimal = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={"origin": "MANUAL", "title": "Phòng mới hỏi sơ qua"},
    )
    assert minimal.status_code == 201
    minimal_data = minimal.json()
    assert minimal_data["rent_vnd"] is None
    assert minimal_data["floor_area_m2"] is None
    assert minimal_data["cost"] is None
    assert (
        alice.post(f"/v1/saved-offers/decision?search_id={search_id}", json={}).status_code == 200
    )


def test_duplicate_detection_live_cost_reassessment_and_expiration(clients):
    alice, _, _ = clients
    search_id = create_conversation(alice, "So sánh phòng A và B")["search_id"]

    # Set effective profile: 2 occupants, total cost max 4,500,000 VND (HARD).
    patch = alice.patch(
        f"/v1/preferences?search_id={search_id}",
        json={
            "operation_id": str(uuid4()),
            "scope": "CURRENT_SEARCH",
            "expected_versions": {"current_search": 0, "persistent": 0},
            "operations": [
                {"op": "SET", "field": "occupant_count", "value": 2, "strength": "HARD"},
                {"op": "SET", "field": "budget.max", "value": 4_500_000, "strength": "HARD"},
                {
                    "op": "SET",
                    "field": "budget.cost_scope",
                    "value": "TOTAL_COST",
                    "strength": "HARD",
                },
            ],
        },
    )
    assert patch.status_code == 200

    lead_a = _sample_lead(
        offer_id="tro:a",
        url="https://trohanoi.com/phong-xuan-la-a",
        title="Phòng A Xuân La",
        rent_vnd=3_600_000,
        room_fee_vnd=100_000,
        person_fee_vnd=150_000,
        floor_area_m2=25.0,
        street_address="12 Xuân La",
    )
    lead_b = _sample_lead(
        offer_id="tro:b",
        url="https://trohanoi.com/phong-xuan-la-b",
        title="Phòng B Xuân La",
        rent_vnd=4_400_000,
        room_fee_vnd=200_000,
        person_fee_vnd=0,
        floor_area_m2=30.0,
        street_address="88 Lạc Long Quân",
    )
    job_id = _seed_research_job(
        alice.app, "an", search_id, [lead_a, lead_b], expires_at=time.time() + 3600
    )
    expired_job_id = _seed_research_job(
        alice.app, "an", search_id, [lead_a], expires_at=time.time() - 60
    )
    # Expired job cannot be saved from.
    assert (
        alice.post(
            f"/v1/saved-offers?search_id={search_id}",
            json={"origin": "RESEARCH", "job_id": expired_job_id, "offer_key": "tro:a"},
        ).status_code
        == 410
    )

    saved_a = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={"origin": "RESEARCH", "job_id": job_id, "offer_key": "tro:a"},
    ).json()
    saved_b = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={"origin": "RESEARCH", "job_id": job_id, "offer_key": "tro:b"},
    ).json()
    # Add a manual listing at the same address & area (~25.5 m2) as Room A -> triggers SAME_ADDRESS_AND_AREA warning without merging.
    saved_dup = alice.post(
        f"/v1/saved-offers?search_id={search_id}",
        json={
            "origin": "MANUAL",
            "title": "Tin bạn gửi gần giống Phòng A",
            "address": "12 xuân la, tây hồ, hà nội",
            "floor_area_m2": 25.5,
            "rent_vnd": 3_700_000,
        },
    ).json()

    board = alice.get(f"/v1/saved-offers?search_id={search_id}").json()
    assert len(board["offers"]) == 3
    by_id = {item["id"]: item for item in board["offers"]}

    # Room A: 3.6M + 100k + 2*150k = 4.0M floor (<= 4.5M, headroom +500k, incomplete fees -> NEEDS_VERIFICATION).
    assert by_id[saved_a["id"]]["cost"]["monthly_floor"] == 4_000_000
    assert by_id[saved_a["id"]]["cost"]["headroom_vnd"] == 500_000
    assert by_id[saved_a["id"]]["cost"]["complete"] is False
    assert by_id[saved_a["id"]]["match_group"] == "NEEDS_VERIFICATION"

    # Room B: 4.4M + 200k = 4.6M floor (> 4.5M -> EXCLUDED because lower bound already exceeds HARD cap).
    assert by_id[saved_b["id"]]["cost"]["monthly_floor"] == 4_600_000
    assert by_id[saved_b["id"]]["cost"]["headroom_vnd"] == -100_000
    assert by_id[saved_b["id"]]["match_group"] == "EXCLUDED"

    # Duplicate warning links A and manual dup without deleting or merging either.
    assert any(
        w["saved_id"] == saved_dup["id"] and w["reason"] == "SAME_ADDRESS_AND_AREA"
        for w in by_id[saved_a["id"]]["duplicate_warnings"]
    )
    assert "rent_vnd" in board["diff_fields"]
    assert "monthly_floor" in board["diff_fields"]

    # Expire Room A's source TTL in DB -> derived source fields are stripped while personal note remains.
    alice.patch(f"/v1/saved-offers/{saved_a['id']}", json={"note": "Ghi chú riêng cần giữ"})
    with alice.app.state.sessions.begin() as db:
        from app.db import SavedOffer

        row = db.get(SavedOffer, saved_a["id"])
        row.expires_at = time.time() - 5
    expired_view = alice.get(f"/v1/saved-offers?search_id={search_id}").json()
    expired_a = next(item for item in expired_view["offers"] if item["id"] == saved_a["id"])
    assert expired_a["source_expired"] is True
    assert expired_a["note"] == "Ghi chú riêng cần giữ"
    assert expired_a["url"] is None
    assert expired_a["rent_vnd"] is None
    assert expired_a["source_details"] is None
