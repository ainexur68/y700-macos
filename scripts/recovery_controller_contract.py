#!/usr/bin/env python3
"""Validate the shape of a host recovery-controller trace.

This module deliberately does not drive hardware, attest controller identity,
or create an independent-recovery proof. A structurally valid trace is not
hardware evidence and must never be passed off as a preflight PASS.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
ALLOWED_ACTIONS = {"IDENTIFY", "STATUS", "ALL_RELEASE", "USB_ISOLATE", "BUTTON_PULSE", "USB_CONNECT"}
ALLOWED_BUTTONS = {"power", "volume_up"}
MAX_BUTTON_PULSE_MS = 1500


def validate_trace(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("schema_version must be 1")
    controller = data.get("controller")
    if not isinstance(controller, dict):
        raise ValueError("controller identity is required")
    for field in ("controller_id", "model", "firmware_version", "transport_instance"):
        if not isinstance(controller.get(field), str) or not controller[field].strip():
            raise ValueError(f"controller.{field} is required")
    if data.get("device_model") != "TB321FU":
        raise ValueError("device_model must be TB321FU")
    if not isinstance(data.get("device_instance_fingerprint"), str) or not data["device_instance_fingerprint"].strip():
        raise ValueError("device_instance_fingerprint is required")
    simulated = data.get("simulated")
    if not isinstance(simulated, bool):
        raise ValueError("simulated must be an explicit boolean")
    events = data.get("events")
    if not isinstance(events, list) or len(events) < 6:
        raise ValueError("events must contain at least six controller observations")
    previous_seq = -1
    previous_elapsed = -1
    actions: list[str] = []
    for index, event in enumerate(events):
        if not isinstance(event, dict):
            raise ValueError(f"events[{index}] must be an object")
        action = event.get("action")
        if action not in ALLOWED_ACTIONS:
            raise ValueError(f"events[{index}] contains a forbidden or unknown action")
        seq, elapsed = event.get("sequence"), event.get("elapsed_ms")
        if not isinstance(seq, int) or isinstance(seq, bool) or seq <= previous_seq:
            raise ValueError("event sequence numbers must be strictly increasing integers")
        if not isinstance(elapsed, int) or isinstance(elapsed, bool) or elapsed < previous_elapsed:
            raise ValueError("elapsed_ms must be monotonic non-negative integers")
        if event.get("ok") is not True:
            raise ValueError(f"events[{index}] did not acknowledge success")
        if action == "BUTTON_PULSE":
            if event.get("button") not in ALLOWED_BUTTONS:
                raise ValueError("BUTTON_PULSE button is not allowlisted")
            duration = event.get("duration_ms")
            if not isinstance(duration, int) or isinstance(duration, bool) or not 1 <= duration <= MAX_BUTTON_PULSE_MS:
                raise ValueError("BUTTON_PULSE duration exceeds the hard limit")
        elif "button" in event or "duration_ms" in event:
            raise ValueError(f"events[{index}] has button fields on a non-pulse action")
        actions.append(action)
        previous_seq, previous_elapsed = seq, elapsed
    if actions[0] != "IDENTIFY" or actions[-1] != "ALL_RELEASE":
        raise ValueError("trace must start with IDENTIFY and end with ALL_RELEASE")
    if actions.count("IDENTIFY") != 1:
        raise ValueError("trace must contain exactly one IDENTIFY")
    if actions.count("USB_ISOLATE") != 1 or actions.count("USB_CONNECT") != 1:
        raise ValueError("trace must isolate and reconnect USB exactly once")
    if actions.count("BUTTON_PULSE") < 1:
        raise ValueError("trace must record at least one bounded button pulse")
    isolate, connect = actions.index("USB_ISOLATE"), actions.index("USB_CONNECT")
    pulses = [i for i, action in enumerate(actions) if action == "BUTTON_PULSE"]
    if not isolate < min(pulses) <= max(pulses) < connect:
        raise ValueError("button pulses must occur while USB is isolated")
    if "ALL_RELEASE" not in actions[isolate + 1:connect]:
        raise ValueError("all buttons must be released before USB reconnect")
    if "STATUS" not in actions:
        raise ValueError("trace must include controller STATUS observations")
    # Never return PASS or proof eligibility: JSON is self-reported until a
    # signed hardware transport and independently reviewed target correlation exist.
    return {
        "status": "STRUCTURALLY_VALID",
        "simulated": simulated,
        "hardware_attested": False,
        "eligible_for_independent_recovery_proof": False,
        "event_count": len(events),
        "controller_id": controller["controller_id"],
        "warning": "Structural validation is not hardware attestation or recovery proof.",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trace", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = validate_trace(json.loads(args.trace.read_text(encoding="utf-8")))
    except Exception as exc:
        print(json.dumps({"status": "BLOCKED", "reason": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
