#!/usr/bin/env python3
"""Fail-closed structural validation for independently captured recovery evidence.

This validator checks integrity and consistency, not the physical truth of a
self-authored report. The evidence must be captured by the host controller
during a real read-only preflight; never manufacture a PASS report.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

ALLOWED_CHANNELS = {
    "external_power_controller",
    "hardware_reset_controller",
    "qualcomm_edl_bootrom",
    "uart_jtag",
}
FORBIDDEN_CHANNELS = {
    "adb", "fastboot", "usb_cdc", "android_recovery", "pstore", "ramoops",
}
RECOVERY_STATES = {
    "external_power_controller": {"power_cycle_acknowledged"},
    "hardware_reset_controller": {"reset_acknowledged"},
    "qualcomm_edl_bootrom": {"bootrom_ready"},
    "uart_jtag": {"debug_transport_ready"},
}
REQUIRED_TRUE = (
    "independent_of_normal_boot",
    "host_controlled",
    "preflight_tested",
    "device_identity_verified",
    "read_only",
)
EVIDENCE_TRUE = (
    "trigger_observed",
    "recovery_observed",
    "target_device_correlated",
    "no_partition_writes",
)
FINGERPRINT_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


def _timestamp(value: object, field: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError(f"{field} must be an ISO-8601 UTC timestamp ending in Z")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ValueError(f"{field} is not a valid ISO-8601 timestamp") from exc
    if parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a UTC timezone")
    return parsed


def validate(proof_path: Path) -> dict:
    proof_path = proof_path.resolve()
    proof = json.loads(proof_path.read_text(encoding="utf-8"))
    channel = str(proof.get("channel", "")).strip().lower()
    if proof.get("status") != "PASS":
        raise ValueError("independent recovery proof status must be PASS")
    if proof.get("device_model") != "TB321FU":
        raise ValueError("proof must identify device_model=TB321FU")
    if channel in FORBIDDEN_CHANNELS or channel not in ALLOWED_CHANNELS:
        raise ValueError("channel is not independent of the normal boot chain")
    for key in REQUIRED_TRUE:
        if proof.get(key) is not True:
            raise ValueError(f"{key} must be true")
    fingerprint = str(proof.get("device_instance_fingerprint", "")).lower()
    if not FINGERPRINT_RE.fullmatch(fingerprint):
        raise ValueError("device_instance_fingerprint must be sha256:<64 lowercase hex>")
    controller_id = str(proof.get("controller_id", "")).strip()
    trigger_method = str(proof.get("trigger_method", "")).strip()
    if not controller_id:
        raise ValueError("controller_id is required")
    if not trigger_method:
        raise ValueError("trigger_method is required")
    state = str(proof.get("recovery_state", "")).strip()
    if state not in RECOVERY_STATES[channel]:
        raise ValueError(f"recovery_state is invalid for channel {channel}")
    triggered = _timestamp(proof.get("triggered_at"), "triggered_at")
    recovered = _timestamp(proof.get("recovered_at"), "recovered_at")
    if recovered <= triggered:
        raise ValueError("recovered_at must be later than triggered_at")

    evidence_name = str(proof.get("evidence_path", "")).strip()
    if not evidence_name:
        raise ValueError("evidence_path is required")
    evidence_relative = Path(evidence_name)
    if evidence_relative.is_absolute() or ".." in evidence_relative.parts:
        raise ValueError("evidence_path must stay inside the proof directory")
    evidence = (proof_path.parent / evidence_relative).resolve()
    if not evidence.is_relative_to(proof_path.parent):
        raise ValueError("evidence_path escapes the proof directory")
    if not evidence.is_file():
        raise ValueError("recovery evidence file does not exist")
    evidence_bytes = evidence.read_bytes()
    digest = hashlib.sha256(evidence_bytes).hexdigest()
    if digest != str(proof.get("evidence_sha256", "")).lower():
        raise ValueError("recovery evidence SHA-256 mismatch")
    try:
        observed = json.loads(evidence_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("evidence must be structured JSON captured by the host controller") from exc

    expected = {
        "evidence_version": 1,
        "source": "host_controller",
        "device_model": "TB321FU",
        "channel": channel,
        "controller_id": controller_id,
        "device_instance_fingerprint": fingerprint,
        "trigger_method": trigger_method,
        "triggered_at": proof["triggered_at"],
        "recovered_at": proof["recovered_at"],
        "recovery_state": state,
    }
    for key, value in expected.items():
        if observed.get(key) != value:
            raise ValueError(f"evidence {key} does not match proof")
    for key in EVIDENCE_TRUE:
        if observed.get(key) is not True:
            raise ValueError(f"evidence {key} must be true")
    return {
        "status": "PASS",
        "channel": channel,
        "device_model": "TB321FU",
        "controller_id": controller_id,
        "device_instance_fingerprint": fingerprint,
        "evidence_sha256": digest,
        "recovery_state": state,
        "captured_evidence": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--proof", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = validate(args.proof)
    except Exception as exc:
        print(json.dumps({"status": "BLOCKED", "reason": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
