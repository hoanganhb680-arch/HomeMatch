"""Isolate the first veto. Only synthetic development examples may be logged."""

import asyncio
import os

import bench
import trial
from app import research_linked as links


async def main():
    reader = bench.Loopback(int(os.getenv("F02_PORTAL_LOCAL_PORT", "17827")))
    for name, entries in {**trial.FINAL_HOLDOUT, **trial.HOLDOUT}.items():
        docs = bench.synthetic(entries)

        async def logged(task, data, schema, name=name, entries=entries):
            answer, usage = await reader(task, data, schema)
            if task in links.AUDITS:
                print(
                    name,
                    [
                        (
                            next(
                                i
                                for i, (_, title, _) in enumerate(entries)
                                if title in str(doc)
                            ),
                            a["relation"],
                            a["exception"],
                        )
                        for doc, a in [(data[k], answer[k]) for k in data]
                    ],
                    flush=True,
                )
            return answer, usage

        for reverse in [False, True]:
            print("reverse", reverse, flush=True)
            result = await bench.run(logged, "linked", name, docs, reverse, 2, {})
            print(result["outcomes"], flush=True)


if __name__ == "__main__":
    asyncio.run(main())
