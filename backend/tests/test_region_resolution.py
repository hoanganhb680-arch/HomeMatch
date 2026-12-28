from types import SimpleNamespace

import pytest

from app.chat_research import visible_research
from app.publisher_locality import compare_locality, region_options, split_area


@pytest.mark.parametrize(
    "area,city",
    [
        ("Thanh Xuân", "Hà Nội"),
        ("Thạnh Xuân", "Cần Thơ"),
        ("Bình Thạnh", "Hồ Chí Minh"),
        ("Q. Tây Hồ", "Hà Nội"),
        ("Tây Hồ Hà Nội", "Hà Nội"),
        ("Tay Ho - Ha Noi", "Hà Nội"),
        ("Tây Hồ, TP. Hà Nội", "Hà Nội"),
        ("Bình Thạnh TP Hồ Chí Minh", "Hồ Chí Minh"),
        ("Đường Hồ Chí Minh", None),
        ("Q.1, TP.HCM", "Hồ Chí Minh"),
        ("Bình Thạnh TPHCM", "Hồ Chí Minh"),
        ("Tây Hồ HN", "Hà Nội"),
        ("HN", None),
        ("Đường HCM", None),
        ("TP.HCM", "Hồ Chí Minh"),
        ("Hà Nội, Tây Hồ", "Hà Nội"),
        ("Quận Thạnh Xuân", None),
        ("Cầu Giấy – Đà Nẵng", None),
    ],
)
def test_region_uses_registered_labels_and_explicit_parents_only(area, city):
    assert split_area(area)[1] == city


def test_collision_and_district_qualification():
    assert set(region_options("Tây Hồ")) == {"Hà Nội", "Đà Nẵng"}
    assert set(region_options("Tay Ho")) == {"Hà Nội", "Đà Nẵng"}
    assert set(region_options("Thanh Xuan")) >= {"Hà Nội", "Cần Thơ"}
    assert region_options("Thanh Xuân") == []
    assert region_options("Tây Hồ Hà Nội") == []
    for label in ("Tây Hồ Hà Nội", "Tây Hồ – Hà Nội", "Q. Tây Hồ", "Hà Nội, Tây Hồ", "Tây Hồ HN"):
        assert compare_locality(label, None, "Hà Nội", None, typed_district="Tây Hồ")[0] == "PASS"
        assert (
            compare_locality(label, None, "Đà Nẵng", None, typed_district="Tây Hồ")[0] == "DIFFERS"
        )


def test_public_region_choices_do_not_leak_audit_or_stale_inputs():
    job = SimpleNamespace(
        expires_at=None,
        versions={"persistent": 0, "current_search": 1},
        status="COMPLETED",
        report={
            "area": "Tây Hồ",
            "audit": {"internal": "private", "region_options": ["Hà Nội", "Đà Nẵng"]},
        },
    )
    report = visible_research(job, job.versions)
    assert report["region_options"] == ["Hà Nội", "Đà Nẵng"]
    assert "audit" not in report
    assert "region_options" not in visible_research(job, {})
    job.expires_at = 1
    assert "region_options" not in visible_research(job, job.versions)
