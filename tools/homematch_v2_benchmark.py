"""Reproducible CLI runner for HomeMatch 2.0 Large-Sample Benchmark (n=160) & 100-Case Red-Team.

Usage:
    uv run --project backend python tools/homematch_v2_benchmark.py --n 160
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
TOOLS = ROOT / "tools"
for _p in (str(BACKEND), str(TOOLS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from evals.benchmark_v2 import (
    render_benchmark_v2_markdown,
    run_large_sample_benchmark,
    run_redteam_100,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run HomeMatch 2.0 n=160 statistical benchmark and 100-case adversarial red-team"
    )
    parser.add_argument(
        "--n", type=int, default=160, help="Number of stratified decision scenarios"
    )
    parser.add_argument(
        "--smaa-samples",
        type=int,
        default=1000,
        help="Monte Carlo samples per scenario",
    )
    parser.add_argument(
        "--output-md", type=Path, default=None, help="Optional Markdown report path"
    )
    parser.add_argument(
        "--output-json", type=Path, default=None, help="Optional JSON metrics path"
    )
    args = parser.parse_args(argv)

    bench = run_large_sample_benchmark(
        n_scenarios=args.n, smaa_samples=args.smaa_samples
    )
    redteam = run_redteam_100()
    md = render_benchmark_v2_markdown(bench, redteam=redteam)

    if args.output_md is not None:
        args.output_md.parent.mkdir(parents=True, exist_ok=True)
        args.output_md.write_text(md, encoding="utf-8")
    if args.output_json is not None:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(
            json.dumps(
                {"benchmark": bench, "redteam": redteam}, ensure_ascii=False, indent=2
            ),
            encoding="utf-8",
        )

    print(md)
    return 0 if redteam["gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
