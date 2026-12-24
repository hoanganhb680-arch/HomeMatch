"""Reconstruct a trial scheduler in a new, empty staging directory. No checkout writes."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports/f02-evidence-1224"


def restore(folder: Path, version: str):
    folder.mkdir(parents=True, exist_ok=False)
    base = ROOT / "backend/app"
    archive = REPORT
    if version in {"prior", "first", "followup"}:
        archive = ROOT / "reports/f02-norm-1224"
    elif (folder.parents[1] / "prior/app").exists():
        base = folder.parents[1] / "prior/app"
    delta = json.loads((archive / f"restore-{version}.json").read_text("utf8"))
    for name, entry in delta.items():
        if Path(name).name != name or not name.endswith(".py"):
            raise ValueError("Unexpected file")
        lines = (base / name).read_text("utf8").splitlines(keepends=True)
        for start, end, original in reversed(entry["edits"]):
            lines[start:end] = original
        text = "".join(lines)
        if entry["crlf"]:
            text = text.replace("\n", "\r\n")
        data = text.encode("utf8")
        if hashlib.sha256(data).hexdigest() != entry["hash"]:
            raise ValueError(f"Snapshot mismatch {name}")
        (folder / name).write_bytes(data)
    for name in ("vn_places.json", "hanoi_discovery_points.json"):
        (folder / name).write_bytes((base / name).read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    destination = parser.parse_args().destination
    destination.mkdir(exist_ok=False)
    restore(destination / "prior/app", "prior")
    restore(destination / "first/app", "first")
    restore(destination / "followup/app", "followup")
    restore(destination / "old/app", "baseline")
    restore(destination / "trial/app", "trial")
    restore(destination / "fresh/app", "fresh")
