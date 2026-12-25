import argparse
import asyncio
import json

from test_batch_binding import typed
from test_source_scope import example

from app.research_local import Loopback

texts = [
    "Apartment for rent.\nRent US$305/month\nQuoted VND is converted at 25,704 VND per US$.",
    "Rent for one dwelling.\nDeposit US$305.\nRent US$550/month.\nConversion at 25,704 VND per US$.",
    "Shared occupancy.\nOne bunk costs US$305/month.\nRent converted at 25,704 VND per US$.",
    "Ground floor apartment.\nOnly the first month at US$305/month. Later US$600.\nRate: 25,704 VND per US$.",
    "Apartment let to another tenant last week.\nStale price US$305/month\nConversion: 25,704 VND per US$.",
    "Apartment.\nUS$305 for the rent of an entire week.\nDisplayed VND is converted at 25,704 VND per US$.",
]


async def run(port):
    for index, text in enumerate(texts):
        s = example()
        provider = Loopback(port)
        votes = []

        async def local(task, data, schema, provider=provider, votes=votes):
            raw, stats = await provider(task, data, schema)
            if task == "local_conversion":
                votes.extend(v for v in raw.values() if isinstance(v, dict))
            return raw, stats

        s.ceiling = 9000000
        s.document["items"]["budget.max"]["value"] = 9000000
        s.model.local = local
        for i, body in enumerate((text, "Home with balcony.")):
            ad = typed(i).model_copy(
                update={
                    "published_monthly_vnd": 7840000,
                    "rent_vnd": 7840000,
                    "price_quote": "7,840,000 VND/month",
                }
            )
            (row,) = await s.read_document(ad, body)
            s.rows[row.key] = row
        await s.verify_pending(opportunistic=False)
        report = s.snapshot()[0]
        print(
            json.dumps(
                {
                    "case": index,
                    "expected": index == 0,
                    "shown": any(r.key == typed(0).key for r in report["leads"]),
                    "assertions": report["summary"]["matched"],
                    "outcome": s.model.outcomes[typed(0).key],
                    "calls": [[e["task"], e["status"]] for e in s.model.events],
                    "votes": votes,
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", required=True, type=int)
    asyncio.run(run(p.parse_args().port))
