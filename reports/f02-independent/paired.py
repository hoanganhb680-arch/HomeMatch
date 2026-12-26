"""Full local reader, frozen cases, identical three-decision ceiling per variant."""

import asyncio
import hashlib
import json
import os
from pathlib import Path

import bench
import trial
from f02_trial_setup import is_candidate

ROOT = Path(__file__).parent


async def run():
    for key in list(os.environ):
        if key.startswith(("F02_", "GOOGLE_", "GEMINI_")):
            del os.environ[key]
    os.environ["F02_PORTAL_LOCAL_PORT"] = "17827"
    os.environ["F02_DECISION_SUPPORT"] = str(int(is_candidate(bench.api.__file__)))
    reader = bench.Loopback(17827)
    data = (
        json.loads((ROOT / os.getenv("CASES", "cases.json")).read_text("utf8"))
        if not os.getenv("DEV")
        else dict(
            terms=bench.CASES["terms"],
            fresh=trial.FRESH,
            **trial.HOLDOUT,
            **trial.FINAL_HOLDOUT,
        )
    )
    with (ROOT / (os.environ["RESULT_NAME"] + ".jsonl")).open(
        "x", encoding="utf8"
    ) as f:
        for name, entries in data.items():
            docs = bench.synthetic(entries)
            for reverse in [False, True]:
                cache = {}
                for loss in range(4):
                    r = await bench.run(
                        reader, "linked", name, docs, reverse, loss, cache
                    )
                    r["seal"] = hashlib.sha256(json.dumps(entries).encode()).hexdigest()
                    print(json.dumps(r), file=f, flush=True)
            print(name, flush=True)


if __name__ == "__main__":
    asyncio.run(run())
