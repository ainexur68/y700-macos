#!/usr/bin/env python3
"""Fail-closed gate for a host-controlled recovery path independent of normal boot."""
from __future__ import annotations
import argparse
import hashlib
import json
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

def validate(proof_path: Path) -> dict:
    proof = json.loads(proof_path.read_text(encoding="utf-8"))
    channel = str(proof.get("channel", "")).strip().lower()
    if proof.get("status") != "PASS":
        raise ValueError("independent recovery proof status must be PASS")
    if proof.get("device_model") != "TB321FU":
        raise ValueError("proof must identify device_model=TB321FU")
    if channel in FORBIDDEN_CHANNELS or channel not in ALLOWED_CHANNELS:
        raise ValueError("channel is not independent of the normal boot chain")
    for key in ("independent_of_normal_boot", "host_controlled", "preflight_tested",
                "device_identity_verified", "read_only"):
        if proof.get(key) is not True:
            raise ValueError(f"{key} must be true")
    if not str(proof.get("device_instance_fingerprint", "")).strip():
        raise ValueError("device_instance_fingerprint is required")
    evidence = Path(str(proof.get("evidence_path", "")))
    if not evidence.is_absolute():
        evidence = proof_path.parent / evidence
    if not evidence.is_file():
        raise ValueError("recovery evidence file does not exist")
    digest = hashlib.sha256(evidence.read_bytes()).hexdigest()
    if digest != str(proof.get("evidence_sha256", "")).lower():
        raise ValueError("recovery evidence SHA-256 mismatch")
    return {
        "status": "PASS",
        "channel": channel,
        "device_model": "TB321FU",
        "device_instance_fingerprint": proof["device_instance_fingerprint"],
        "evidence_sha256": digest,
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
