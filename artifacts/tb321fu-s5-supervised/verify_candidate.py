#!/usr/bin/env python3
"""Independent host verification of the pinned S5 candidate artifact pair.

This script only reads extracted artifacts. It performs no ADB, Fastboot,
reboot or partition operation.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
sys.path.insert(0, str(REPO))
from scripts.verify_s5_candidate import verify_candidate  # noqa: E402

CANDIDATE_COMMIT = "bf834c9a59ef7a8348df4fb170c694db90d5b0c6"
EXPECTED_IMAGE_SHA256 = "272003013e7e9980af3929a4bfccbc9da5011d25bb93cac8fa7cd961186cb562"
EXPECTED_IMAGE_BYTES = 40976384


def main() -> int:
    report = verify_candidate(
        ROOT / "artifact-extract",
        ROOT / "prelink-extract",
        CANDIDATE_COMMIT,
        EXPECTED_IMAGE_SHA256,
        EXPECTED_IMAGE_BYTES,
    )
    report["candidate_dir"] = "artifacts/tb321fu-s5-supervised/artifact-extract"
    report["prelink_dir"] = "artifacts/tb321fu-s5-supervised/prelink-extract"
    report["image_path"] = "artifacts/tb321fu-s5-supervised/artifact-extract/candidate/tb321fu-boot-v4-embedded-payload.img"
    report["device_status"] = "NOT BOOTED (host-only verification)"
    out = ROOT / "image-verification.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: report.get(key) for key in (
        "all_pass", "image_sha256", "actual_size", "stage", "candidate_purpose",
        "macos_userspace_boot_expected", "supervised_manual_recovery_required",
        "failed_checks")}, indent=2))
    return 0 if report["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
