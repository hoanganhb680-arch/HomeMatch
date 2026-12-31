"""Reproducible CLI runner for HomeMatch A/B/C academic evaluation (H1–H3).

Usage (from repo root or backend/):
    uv run --no-sync python ../tools/ab_benchmark.py --output-md ../reports/ab-benchmark.md --output-json ../reports/ab-benchmark.json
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

from app.decision_support import UncertaintyPolicy
from app.settings import Settings
from evals.ab_eval import render_markdown_report, run_ab_benchmark


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run reproducible HomeMatch A/B/C H1-H3 benchmark"
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=None,
        help="Optional path to save Markdown summary",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=None,
        help="Optional path to save raw JSON metrics",
    )
    args = parser.parse_args(argv)

    settings = Settings()
    policy = UncertaintyPolicy.from_settings(settings)
    result = run_ab_benchmark(policy=policy)
    markdown = render_markdown_report(result)

    if args.output_md is not None:
        args.output_md.parent.mkdir(parents=True, exist_ok=True)
        args.output_md.write_text(markdown, encoding="utf-8")
    if args.output_json is not None:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
