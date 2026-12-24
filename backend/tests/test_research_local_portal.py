"""Synthetic tests. No external model or publisher calls."""

from datetime import UTC, datetime

import pytest

from app.listing_evidence import Lead
from app.research_intelligence import ResearchModel
from app.research_matching import assess_leads


def publication(**overrides):
    return Lead(
        **(
            {
                "url": "https://trohanoi.com/ha-noi/khu-vuc/can-ho.aa101",
                "source": "Trọ Hà Nội",
                "publisher_origin": "Facebook",
                "title": "Phòng cho thuê",
                "price_quote": "4.350.000",
                "rent_vnd": 4350000,
                "published_monthly_vnd": 4350000,
                "floor_area_m2": 26,
                "observed_at": datetime.now(UTC),
                "price_locator": "offers.priceSpecification",
                "evidence": "UNCERTAIN_DETAIL",
            }
            | overrides
        )
    )


BODY = "Có phòng 26 m², ban công. Giá thuê 4,35 triệu đồng/tháng. Điện theo công tơ."
YES = {"scope": "SINGLE", "basis": "UNIT", "period": "tháng", "dwelling": "phòng", "fixed": True}


def reader(local):
    async def forbidden(*args):
        pytest.fail("origin-restricted data was disclosed outside the local reader")

    return ResearchModel(None, ask=forbidden, sources={"Trọ Hà Nội"}, local=local)


async def test_only_read_local_excerpt_not_url_or_profile():
    async def local(task, data, schema):
        assert task == "local_rent" and set(data) == {"text", "candidate"}
        assert data["text"] == BODY and "4,35" in data["candidate"]
        return YES, {"totalTokenCount": 180}

    model = reader(local)
    (row,) = await model.read(publication(), BODY, attributes=["budget.max"])
    assert row.evidence == "MONTHLY_MENTION" and row.detail_price_quote in BODY
    assert not row.physical_unit and row.publisher_origin == "Facebook"
    assert len(model.events) == 1 and model.events[0]["status"] == "OK"
    for scope, expected in [("RENT_ONLY", "MATCHES_LISTING"), ("TOTAL_COST", "NEEDS_VERIFICATION")]:
        doc = {
            "items": {
                "budget.max": {
                    "strength": "HARD",
                    "state": "KNOWN",
                    "value": 4500000,
                    "cost_scope": scope,
                }
            }
        }
        assert assess_leads([row], doc, "")[0].match_group == expected


@pytest.mark.parametrize(
    "change",
    [
        {"source": "Other"},
        {"url": "https://facebook.com/a"},
        {"url": "https://trohanoi.com.evil.test/a"},
        {"published_monthly_vnd": None},
        {"published_monthly_vnd": 4250000},
        {"conflicting_fields": ["budget.max"]},
        {"observed_at": None},
        {"price_locator": "card only"},
        {"range_card": True},
    ],
)
async def test_no_authorized_binding_no_model(change):
    async def blocked(*args):
        pytest.fail("unbound publication")

    rows = await reader(blocked).read(publication(**change), BODY, attributes=["budget.max"])
    assert all(r.evidence != "MONTHLY_MENTION" for r in rows)


@pytest.mark.parametrize(
    "text",
    [
        "Phòng 14,35 triệu/tháng",
        "phòng 4,3501 triệu/tháng",
        "phòng 4,35 triệu/tháng https://example.org",
        "Liên hệ 0987654321 " + BODY,
        BODY + BODY,
    ],
)
async def test_partial_duplicate_or_contact_not_forwarded(text):
    async def blocked(*args):
        pytest.fail("unsafe or ambiguous")

    (row,) = await reader(blocked).read(publication(), text, attributes=["budget.max"])
    assert row.evidence == "UNCERTAIN_DETAIL"


@pytest.mark.parametrize(
    "change",
    [
        {"fixed": False},
        {"period": "thá"},
        {"dwelling": "òn"},
        {"basis": "AMBIGUOUS"},
        {"basis": "PERSON"},
        {"basis": "CONDITIONAL"},
        {"basis": "MULTIPLE"},
        {"period": "month"},
        {"period": ""},
        {"dwelling": "villa"},
        {"override": True},
    ],
)
async def test_refuses_weak_quotes_or_alternate_basis(change):
    async def local(*args):
        return YES | change, {}

    (row,) = await reader(local).read(publication(), BODY, attributes=["budget.max"])
    assert row.evidence == "UNCERTAIN_DETAIL"


async def test_local_failure_does_not_try_cloud_or_duplicate():
    async def local(*args):
        raise TimeoutError()

    m = reader(local)
    for _ in range(2):
        (row,) = await m.read(publication(), BODY, attributes=["budget.max"])
        assert row.evidence == "UNCERTAIN_DETAIL"
    assert len(m.events) == 1 and m.events[0]["status"] == "UNAVAILABLE"


@pytest.mark.parametrize(
    "value", ["localhost:1234", "http://example.org", "0", "65536", "-1", "1/../2", ""]
)
def test_local_config_never_accepts_host_or_path(value, monkeypatch):
    from app.research_local import Loopback

    monkeypatch.setenv("F02_PORTAL_LOCAL_PORT", value)
    assert Loopback.configured() is None


async def test_loopback_http_cannot_redirect_to_a_cloud_or_use_proxy(monkeypatch):
    import httpx

    from app.research_local import Loopback

    seen = []
    original = httpx.AsyncClient

    def handle(req):
        seen.append(str(req.url))
        return httpx.Response(307, headers={"location": "https://example.org/sink"})

    def client(**kwargs):
        assert kwargs["trust_env"] is False and not kwargs["follow_redirects"]
        return original(transport=httpx.MockTransport(handle), **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client)
    model = reader(Loopback(8092))
    (row,) = await model.read(publication(), BODY, attributes=["budget.max"])
    assert seen == ["http://127.0.0.1:8092/v1/chat/completions"]
    assert row.evidence == "UNCERTAIN_DETAIL" and model.events[0]["status"] == "307"
    assert BODY not in str(model.events)


async def test_local_budget_reserved_before_io_and_never_replayed():
    attempts = []

    async def local(*args):
        attempts.append(1)
        return YES, {}

    model = reader(local)
    for i in [0, 0, 1, 2, 3]:
        await model.read(publication(), BODY + str(i), attributes=["budget.max"])
    assert len(model.events) == len(attempts) == 3


@pytest.mark.parametrize("scope", ["MULTIPLE", "UNCLEAR"])
async def test_multi_site_publication_does_not_spread_listing_fields(scope):
    async def local(*args):
        return YES | {"scope": scope}, {}

    (row,) = await reader(local).read(
        publication(published_region="Huế"), BODY, attributes=["budget.max"]
    )
    doc = {
        "items": {
            k: {"strength": "HARD", "value": v, "state": "KNOWN"}
            for k, v in [("location.area", "Huế"), ("floor_area.min", 20)]
        }
    }
    result = assess_leads([row], doc, "Huế")[0]
    assert all(f.status == "UNKNOWN" for f in result.criteria_findings)
    assert row.evidence != "MONTHLY_MENTION"


async def test_save_local_budget_for_a_read_that_can_change_the_hard_verdict():
    from app.research_scheduler import Search

    known = {"state": "KNOWN", "strength": "HARD"}
    doc = {
        "items": {
            "floor_area.min": known | {"value": 20},
            "budget.max": known | {"value": 4500000, "cost_scope": "RENT_ONLY"},
        }
    }
    search = Search(4500000, "", doc, "verified", None, None)

    async def local(*args):
        return YES, {}

    search.model = reader(local)
    (partial,) = await search.read_document(publication(floor_area_m2=None), BODY)
    assert partial.unit_scope_pending and not search.model.events
    (complete,) = await search.read_document(publication(), BODY)
    assert complete.evidence == "MONTHLY_MENTION" and len(search.model.events) == 1
    partial_doc = Search(
        4500000, "", {"items": {"budget.max": doc["items"]["budget.max"]}}, "verified", None, None
    )
    partial_doc.model = reader(local)
    (rent_only,) = await partial_doc.read_document(publication(floor_area_m2=None), BODY)
    assert rent_only.evidence == "MONTHLY_MENTION"


@pytest.mark.parametrize(
    "template,period",
    [
        ("Phòng 4,35 triệu đồng/tháng khi nhận sớm; bình thường 4,8 triệu đồng/tháng", "tháng"),
        ("Phòng 4.35 M/month now or 4.8 M / MONTH later", "month"),
        ("Phòng 4 350 000 VND/mo. Next term: 4 900 000 VND/mo", "mo"),
        ("Phòng 4,35 triệu/tháng. Đợt sau 5 triệu/tháng", "tháng"),
    ],
)
async def test_even_a_positive_read_cannot_ignore_a_second_amount_in_the_same_units(
    template, period
):
    async def wrong_read(*args):
        return YES | {"period": period}, {}

    (row,) = await reader(wrong_read).read(publication(), template, attributes=["budget.max"])
    assert row.evidence == "UNCERTAIN_DETAIL"


async def test_price_conflict_guard_does_not_count_utilities_or_dates_as_base_rent():
    async def accepted(*args):
        return YES, {}

    text = "Phòng 4,35 triệu đồng/tháng. Dịch vụ 150.000 đồng/người/tháng, trống 10/12."
    (row,) = await reader(accepted).read(publication(), text, attributes=["budget.max"])
    assert row.evidence == "MONTHLY_MENTION"


def test_desktop_worker_targets_only_its_own_host(monkeypatch):
    from app.research_local import Loopback

    monkeypatch.setenv("F02_PORTAL_LOCAL_PORT", "19711")
    monkeypatch.delenv("F02_READER_NETWORK", raising=False)
    assert Loopback.configured().base_url == "http://127.0.0.1:19711"
    monkeypatch.setenv("F02_READER_NETWORK", "docker-desktop")
    assert Loopback.configured().base_url == "http://host.docker.internal:19711"
    monkeypatch.setenv("F02_READER_NETWORK", "https://example.org")
    with pytest.raises(ValueError):
        Loopback.configured()
