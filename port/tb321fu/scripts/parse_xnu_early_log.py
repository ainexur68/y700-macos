#!/usr/bin/env python3
"""Decode a raw 2 MiB TB321FU DBGC ramoops snapshot and classify XNU stages.

The Y7E diagnostic code is derived on the host from the last verified marker.
It is not a panic code emitted by XNU and does not prove root mount or userland.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

RING_BYTES = 0x200000
HEADER_BYTES = 12
CAPACITY = RING_BYTES - HEADER_BYTES
MAGIC = b"DBGC"
MARKER_BYTES = 42
MARKER_PREFIX = b"XNUMARK1"
MARKER_RE = re.compile(
    rb"XNUMARK1 v2 stage=(.{6}) seq=(\d{2}) sum=0x([0-9a-fA-F]{2})\r\n"
)

STAGES = {
    1: "entry",
    2: "mmupre",
    3: "postvm",
    4: "kprint",
    5: "armini",
    6: "bsdini",
}
STAGE_CODES = {
    "entry": ("Y7E0002", "XNU entry recorded; no pre-MMU checkpoint follows."),
    "mmupre": ("Y7E0003", "Pre-MMU checkpoint recorded; post-VM completion is absent."),
    "postvm": ("Y7E0004", "VM initialization returned; kprintf initialization is absent."),
    "kprint": ("Y7E0005", "kprintf initialized; ARM/platform initialization completion is absent."),
    "armini": ("Y7E0006", "ARM/platform initialization completed; BSD init entry is absent."),
    "bsdini": ("Y7E0007", "BSD init entered; root mount and launchd are not established."),
}


def _invalid_ring(message: str) -> dict:
    return {
        "protocol": "DBGC/XNUMARK1 v2",
        "ring_valid": False,
        "diagnostic_code": "Y7E0010",
        "diagnostic": message,
        "diagnostic_is_kernel_emitted": False,
        "markers": [],
    }


def _record_at(data: bytes, offset: int) -> dict:
    raw = data[offset:offset + MARKER_BYTES]
    match = MARKER_RE.fullmatch(raw)
    if match is None:
        return {
            "offset": offset,
            "valid": False,
            "reason": "malformed-or-truncated-record",
        }
    stage = match.group(1).decode("ascii", errors="replace").rstrip()
    sequence = int(match.group(2))
    checksum = int(match.group(3), 16)
    checksum_prefix = raw[:raw.index(b"0x")]
    expected_checksum = 0
    for byte in checksum_prefix:
        expected_checksum ^= byte
    checksum_ok = checksum == expected_checksum
    stage_ok = STAGES.get(sequence) == stage
    reasons = []
    if not checksum_ok:
        reasons.append("checksum-mismatch")
    if not stage_ok:
        reasons.append("sequence-stage-mismatch")
    return {
        "offset": offset,
        "sequence": sequence,
        "stage": stage,
        "checksum": f"0x{checksum:02x}",
        "expected_checksum": f"0x{expected_checksum:02x}",
        "checksum_ok": checksum_ok,
        "stage_ok": stage_ok,
        "valid": checksum_ok and stage_ok,
        "reason": ",".join(reasons) if reasons else None,
    }


def _scan_markers(logical: bytes) -> list[dict]:
    records = []
    cursor = 0
    while True:
        offset = logical.find(MARKER_PREFIX, cursor)
        if offset < 0:
            break
        records.append(_record_at(logical, offset))
        cursor = offset + (MARKER_BYTES if len(logical) - offset >= MARKER_BYTES else 1)
    return records


def parse_ring(snapshot: bytes) -> dict:
    """Parse exactly one raw 2 MiB DBGC region; never access a device."""
    if len(snapshot) != RING_BYTES:
        return _invalid_ring(
            f"snapshot length is {len(snapshot)} bytes; expected exactly {RING_BYTES}"
        )
    if snapshot[:4] != MAGIC:
        return _invalid_ring("DBGC signature missing")
    start = int.from_bytes(snapshot[4:8], "little")
    size = int.from_bytes(snapshot[8:12], "little")
    if start >= CAPACITY or size > CAPACITY:
        return _invalid_ring(f"invalid ring header: start={start}, size={size}, capacity={CAPACITY}")
    if size < CAPACITY and start != 0:
        return _invalid_ring("non-full ring must have start=0")
    payload = snapshot[HEADER_BYTES:]
    if size < CAPACITY:
        logical = payload[:size]
    else:
        logical = payload[start:] + payload[:start]

    all_records = _scan_markers(logical)
    entry_offsets = [
        r["offset"] for r in all_records
        if r.get("valid") and r.get("sequence") == 1 and r.get("stage") == "entry"
    ]
    if not entry_offsets:
        return {
            "protocol": "DBGC/XNUMARK1 v2",
            "ring_valid": True,
            "ring_start": start,
            "ring_size": size,
            "capacity": CAPACITY,
            "markers": [],
            "invalid_marker_records": sum(not r.get("valid", False) for r in all_records),
            "sequence_gap": False,
            "last_stage": None,
            "diagnostic_code": "Y7E0001",
            "diagnostic": "No valid XNU entry marker found in the current ring snapshot.",
            "diagnostic_is_kernel_emitted": False,
        }

    boot_offset = entry_offsets[-1]
    current = [r for r in all_records if r["offset"] >= boot_offset]
    invalid_count = sum(not r.get("valid", False) for r in current)
    expected_sequence = 1
    sequence_gap = False
    last_stage = None
    for record in current:
        if not record.get("valid"):
            continue
        if record["sequence"] != expected_sequence:
            sequence_gap = True
        else:
            expected_sequence += 1
        last_stage = record["stage"]

    if invalid_count:
        code = "Y7E0008"
        diagnostic = "One or more marker records after the latest entry marker are malformed or checksum-invalid."
    elif sequence_gap:
        code = "Y7E0009"
        diagnostic = "Marker sequence is missing, duplicated, or out of order."
    elif last_stage in STAGE_CODES:
        code, diagnostic = STAGE_CODES[last_stage]
    else:
        code = "Y7E0001"
        diagnostic = "No valid XNU entry marker found in the current ring snapshot."

    return {
        "protocol": "DBGC/XNUMARK1 v2",
        "ring_valid": True,
        "ring_start": start,
        "ring_size": size,
        "capacity": CAPACITY,
        "boot_marker_offset": boot_offset,
        "markers": current,
        "invalid_marker_records": invalid_count,
        "sequence_gap": sequence_gap,
        "last_stage": last_stage,
        "diagnostic_code": code,
        "diagnostic": diagnostic,
        "diagnostic_is_kernel_emitted": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="raw 2 MiB DBGC ramoops region")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = parser.parse_args(argv)
    try:
        result = parse_ring(args.snapshot.read_bytes())
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"ring_valid: {result['ring_valid']}")
        print(f"last_stage: {result.get('last_stage')}")
        print(f"diagnostic: {result['diagnostic_code']} - {result['diagnostic']}")
        for marker in result.get("markers", []):
            print(marker)
    return 0 if result["ring_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
