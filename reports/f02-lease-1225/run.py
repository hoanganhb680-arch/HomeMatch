"""Re-use the original slot permutation, loss injection and checks without importing labels into prompts."""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "f02-tenure-1225"))
import matrix

for flag, sha in {
    "--holdout": "185ee9ce543a6ff1abd6e1c38079b39514b21740f05e461bf37c4d1db04dc461",
    "--final": "1d0b7f99ab1e068b5cecdcf5a5cb06f0bc22ee32d00c18ad8f87df9f1ac0ba2f",
    "--sealed": "b619c9b699ed6b3786a776b960af152c4a59297777c4b8c5214e905bbf9d61b7",
}.items():
    if flag in sys.argv:
        sys.argv.remove(flag)
        raw = Path(__file__).with_name(flag[2:] + ".json").read_text(encoding="utf8")
        assert hashlib.sha256(raw.encode()).hexdigest() == sha
        matrix.pools = lambda _, data=raw: json.loads(data)
        break

if "--candidate" in sys.argv:
    sys.argv.remove("--candidate")
    run_measure = matrix.measure

    trace = None
    if "--replay" in sys.argv:
        pos = sys.argv.index("--replay")
        trace = iter(Path(sys.argv[pos + 1]).read_text(encoding="utf8").splitlines())
        del sys.argv[pos : pos + 2]

    async def candidate(reader, policy, name, entries, reverse, loss, cache, record):
        async def replay(task, data, schema):
            # The matrix trace saves every successful response after undoing
            # the wire permutation. Match the entire packet before reusing it.
            logged, payload = next(trace).split(" ", 1)
            source, output = json.loads(payload)
            keys = list(data)
            wire = dict(zip(keys, reversed(keys) if reverse else keys))
            assert task == logged and list(source) == keys
            assert all(data[k] == source[wire[k]] for k in keys)
            return {k: output[wire[k]] for k in keys}, {}

        result = await run_measure(
            replay if trace is not None else reader,
            "corroborated",
            name,
            entries,
            reverse,
            loss,
            {} if trace is not None else cache,
            record,
        )

        if trace is not None:
            for action in result["tasks"]:
                if action[2] == "live":
                    action[2] = "trace"
        return result

    matrix.measure = candidate

matrix.asyncio.run(matrix.main())
if "trace" in globals() and trace is not None:
    assert next(trace, None) is None
