#!/usr/bin/env python3
"""Fail-closed consistency checks for the y700-macos agent harness."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"HARNESS CHECK FAILED: {message}")


def read(relative: str) -> str:
    path = ROOT / relative
    require(path.is_file(), f"required file missing: {relative}")
    return path.read_text(encoding="utf-8")


def main() -> int:
    agents = read("AGENTS.md")
    task_protocol = read("docs/AGENT_TASK_PROTOCOL.md")
    matrix = read("docs/VALIDATION_MATRIX.md")
    uefi = read(".github/workflows/uefi.yml")
    userdata = read(".github/workflows/macos-userdata.yml")

    # Every relative Markdown link in AGENTS.md must resolve inside this checkout.
    for target in re.findall(r"\]\(([^)#]+)(?:#[^)]+)?\)", agents):
        if "://" not in target and not target.startswith(("mailto:", "#")):
            require((ROOT / target).is_file(), f"broken AGENTS.md link: {target}")

    for stage in ("S0", "S1", "S2", "S3", "S4", "S5"):
        require(re.search(rf"\b{stage}\b", matrix) is not None,
                f"validation matrix is missing {stage}")

    for phrase in ("Task ID", "起始 branch", "停止条件", "BLOCKED", "交付模板"):
        require(phrase in task_protocol,
                f"task protocol is missing required contract: {phrase}")

    # Build/test must remain read-only; only the isolated release job may publish.
    require(re.search(r"(?m)^permissions:\s*\n  contents: read\s*$", uefi) is not None,
            "UEFI workflow top-level permissions must be contents: read")
    require(re.search(r"(?ms)^  firmware:\s*.*?(?=^  [a-zA-Z0-9_-]+:|\Z)", uefi)
            is not None, "UEFI firmware build job is missing")
    firmware_job = re.search(
        r"(?ms)^  firmware:\s*(.*?)(?=^  [a-zA-Z0-9_-]+:|\Z)", uefi
    ).group(1)
    publish_job_match = re.search(
        r"(?ms)^  publish:\s*(.*?)(?=^  [a-zA-Z0-9_-]+:|\Z)", uefi
    )
    require(publish_job_match is not None, "isolated UEFI publish job is missing")
    publish_job = publish_job_match.group(1)
    require("contents: write" not in firmware_job,
            "UEFI build job must not receive contents: write")
    require("contents: write" in publish_job,
            "UEFI publish job must explicitly receive contents: write")
    require("actions/download-artifact@" in publish_job
            and "needs: firmware" in publish_job,
            "publish job must consume the firmware job artifact")

    # Device identifiers and credentials must never be dispatch inputs.
    require("inputs.unique_chip_id" not in userdata
            and "inputs.data_user" not in userdata,
            "sensitive userdata values must not be workflow_dispatch inputs")
    require("secrets.TB321FU_UNIQUE_CHIP_ID" in userdata,
            "userdata workflow must read the unique chip ID from Actions Secrets")

    print("Harness consistency checks: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
