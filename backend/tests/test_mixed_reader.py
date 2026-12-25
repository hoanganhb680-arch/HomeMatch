"""Mixed-size publication evidence. Inputs are synthetic, verdicts are separate from ranking."""

import pytest
from test_batch_binding import typed
from test_source_scope import example

from app.research_queue import Document


def test_packet_keeps_complete_clauses_and_all_listing_identities():
    from app.research_queue import mixed_packets

    short = ["One apartment near a park.", "One apartment near a park.", "Suite with balcony."]
    long = ["Detail.\n\n" * 155 + "Whole flat 3,500,000 VND monthly." for _ in range(2)]
    docs = [Document(typed(i), text, None) for i, text in enumerate(short + long)]
    primary, secondary = mixed_packets(docs)
    assert len(primary) == 2 and len(secondary) == 3
    assert set(primary).isdisjoint(secondary)
    assert all(sum(map(len, packet.values())) <= 3000 for packet in (primary, secondary))
    for k, v in (primary | secondary).items():
        assert v.split() == (docs[int(k) - 1].row.title + " " + docs[int(k) - 1].text).split()
    # All IDs remain independent, even when descriptions coincide.
    assert len(primary | secondary) == len(docs)


async def test_long_prices_do_not_starve_while_catalog_is_verified(monkeypatch):
    monkeypatch.setenv("F02_READER_POLICY", "compact")
    s = example()
    texts = [
        "Apartment with kitchen.",
        "Suite with private garden.",
        "A home with a study.",
        "Detail.\n\n" * 155 + "Whole flat 3,500,000 VND monthly.",
        "Sunny.\n\n" * 180 + "House for 3,500,000 VND monthly.",
    ]
    calls = []

    async def infer(task, data, schema):
        calls.append(task)
        assert sum(map(len, data.values())) <= 3000
        if task == "local_screen":
            return {k: {"kind": "UNIT", "quote": t.splitlines()[-1]} for k, t in data.items()}, {}
        if task == "local_catalog":
            return dict.fromkeys(data, "NONE"), {}
        if task == "local_recovery":
            return {k: {"offer": "UNIT", "status": "UNSTATED"} for k in data}, {}
        assert task == "local_vacancy"
        return dict.fromkeys(data, "UNSTATED"), {}

    s.model.local = infer
    for i, text in enumerate(texts):
        (row,) = await s.read_document(typed(i), text)
        s.rows[row.key] = row
    await s.verify_pending(opportunistic=False)
    report = s.snapshot()[0]
    assert len(report["leads"]) == 5
    assert not report["summary"]["matched"]
    assert len(calls) == 3
    assert all(
        f.status == "UNKNOWN"
        for x in report["leads"]
        for f in x.criteria_findings
        if f.field == "budget.max"
    )


@pytest.mark.parametrize("symbol", ["£", "€", "$"])
def test_conversion_requires_both_operands_and_checks_rounding_and_cap(symbol):
    from app.research_binding import conversion_candidate

    rent = f"Original rent {symbol}127/month"
    rate = f"Converted at 27,550 VND per {symbol} on the publishing date"
    text = rent + "\n" + rate
    assert conversion_candidate(text, 3500000, 4000000) == (rent, rate)
    assert not conversion_candidate(text, 3500000, 3498000)
    # Rounding down to the ceiling must not hide a higher source amount.
    rounded_down = text.replace("27,550", "27,570")
    assert conversion_candidate(rounded_down, 3500000, 4000000)
    assert not conversion_candidate(rounded_down, 3500000, 3500000)
    assert not conversion_candidate(text, 3300000, 4000000)
    assert not conversion_candidate(rent, 3500000, 4000000)
    assert not conversion_candidate(text + "\n" + rent, 3500000, 4000000)
    assert not conversion_candidate(text.replace("per " + symbol, "per night"), 3500000, 4000000)
    assert not conversion_candidate(text.replace("127", "127.99"), 3500000, 4000000)


@pytest.mark.parametrize(
    "verdict", ["CONVERTED", "conditional", "share", "deposit", "no_rate", "timeout"]
)
async def test_card_requires_separate_semantic_vote_for_source_conversion(monkeypatch, verdict):
    monkeypatch.setenv("F02_READER_POLICY", "compact")
    s = example()
    body = "Studio for rent.\nOriginal rent £127/month\nConverted to VND at 27,550 VND per £."
    if verdict == "deposit":
        body = "Studio for rent.\nDeposit £127\nRent £219/month\nConverted at 27,550 VND per £."
    for i, text in enumerate((body, "Home near the lake.")):
        (row,) = await s.read_document(typed(i), text)
        s.rows[row.key] = row

    async def infer(task, data, schema):
        if task == "local_screen":
            return {k: {"kind": "UNIT", "quote": t.splitlines()[1]} for k, t in data.items()}, {}
        if task == "local_conversion":
            if verdict == "timeout":
                raise TimeoutError
            vote = {
                "basis": "SHARE" if verdict == "share" else "UNIT",
                "billing": "CONDITIONAL" if verdict == "conditional" else "FIXED",
                "rent_line": 4 if verdict == "deposit" else 3,
                "rate_line": {"deposit": 5, "no_rate": 0}.get(verdict, 4),
            }
            return {k: vote if isinstance(v, dict) else "NONE" for k, v in data.items()}, {}
        if task == "local_catalog":
            return dict.fromkeys(data, "NONE"), {}
        assert task == "local_vacancy"
        return dict.fromkeys(data, "UNSTATED"), {}

    s.model.local = infer
    await s.verify_pending(opportunistic=False)
    report = s.snapshot()[0]
    fx = [x for x in report["leads"] if x.key == typed(0).key]
    assert bool(fx) == (verdict == "CONVERTED")
    if fx:
        assert "£127" in fx[0].scope_excerpt and "27,550" in fx[0].scope_excerpt
        assert fx[0].match_group == "NEEDS_VERIFICATION"
        assert fx[0].evidence == "UNCERTAIN_DETAIL"
    assert not report["summary"]["matched"]
    assert len(s.model.events) <= 3
