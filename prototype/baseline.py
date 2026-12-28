"""Verify approved Git objects and the source tree being measured, never read .env."""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports/roadmap-v5/baseline.json"


def verify():
    frozen = json.loads(REPORT.read_text(encoding="utf-8"))
    rev = frozen["commit"]
    for path, expected in frozen["git_blob_sha256"].items():
        data = subprocess.check_output(["git", "show", f"{rev}:{path}"], cwd=ROOT)
        if hashlib.sha256(data).hexdigest() != expected:
            raise SystemExit(f"Frozen baseline mismatch in {path}")
    paths = [
        *frozen["git_blob_sha256"],
        "backend/app",
        "reports/f02-decision",
        "tools/f02_trial_setup.py",
    ]
    subprocess.run(
        ["git", "diff", "--exit-code", "--quiet", rev, "--", *paths],
        check=True,
        cwd=ROOT,
    )
    return frozen["comparison"]


if __name__ == "__main__":
    print("Decision-7 verified", verify())
