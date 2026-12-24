#!/usr/bin/env python3
"""Compatibility entrypoint: fetch and verify the current B3 diagnostic artifact only."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FETCH = ROOT / "fetch_artifact.py"
VERIFY = ROOT / "verify_image.py"
OUT = ROOT / "next-candidate-verification.json"


def main():
    subprocess.run([sys.executable, str(FETCH)], check=True)
    subprocess.run([sys.executable, str(VERIFY)], check=True)
    report = json.loads((ROOT / "image-verification.json").read_text(encoding="utf-8"))
    summary = {
        "run_id": report["run_id"],
        "artifact_id": report["artifact_id"],
        "artifact_name": report["artifact_name"],
        "image_bytes": report["actual_size"],
        "image_sha256": report["actual_sha256"],
        "candidate_purpose": report["candidate_purpose"],
        "macos_userspace_boot_expected": report["macos_userspace_boot_expected"],
        "early_reset_checkpoint": report["early_reset_checkpoint"],
        "checks": report["checks"],
        "all_pass": report["all_pass"],
        "device_status": "NOT BOOTED (host-only verification)",
    }
    OUT.write_text(json.dumps(summary, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    if not report["all_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
