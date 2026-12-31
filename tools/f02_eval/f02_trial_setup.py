"""Shared environment isolation, provenance and CLI for paired F02 trials."""

import argparse
import asyncio
import hashlib
import importlib
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from f02_evidence_trial import ROOT, write


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def baseline_backend() -> Path:
    old = Path(os.environ["TRIAL_BASELINE_BACKEND"]).resolve(strict=True)
    if (old / "app").resolve() == (ROOT / "backend/app").resolve():
        raise ValueError("Export a separate baseline backend")
    return old


def is_candidate(module_path: str | Path) -> bool:
    arm = os.environ["TRIAL"]
    if arm not in {"candidate", "baseline"}:
        raise ValueError(f"Unknown trial arm: {arm}")
    expected = ROOT / "backend" if arm == "candidate" else baseline_backend()
    if Path(module_path).resolve() != (expected / "app/research_scheduler.py").resolve():
        raise RuntimeError(f"Wrong {arm} scheduler loaded")
    return arm == "candidate"


def schedulers(old: Path):
    for key in list(os.environ):
        if key.startswith(("F02_", "GEMINI_", "GOOGLE_", "GIAYTONHA_")):
            del os.environ[key]
    sys.path[:0] = [str(old.parent), str(ROOT / "backend")]
    previous = importlib.import_module(old.name + ".app.research_scheduler")
    current = importlib.import_module("app.research_scheduler")
    if Path(previous.__file__).resolve().parent != (old / "app").resolve():
        raise RuntimeError("Wrong baseline loaded")
    return previous, current


def lock_trial(old: Path, out: Path, report: Path, script: str, extra: list[Path]):
    paths = {"before": old / "app", "after": ROOT / "backend/app"}
    lock = {
        name: {p.name: sha(p) for p in folder.glob("*") if p.suffix in {".py", ".json"}}
        for name, folder in paths.items()
    }
    protocol = [
        Path(script),
        Path(__file__),
        report / "protocol.md",
        report / "holdout.json",
        Path(__file__).resolve().parent / "f02_normalized_trial.py",
        Path(__file__).resolve().parent / "f02_evidence_trial.py",
        ROOT / "docs/f02-source-permissions.md",
        *extra,
    ]
    lock["protocol"] = {p.name: sha(p) for p in protocol}
    lock["started"] = datetime.now(UTC).isoformat()
    write(out, "lock", lock)


def run_trial(collect):
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--live", action="store_true", required=True)
    args = parser.parse_args()
    asyncio.run(collect(args.before.resolve(), args.output, args.port))
