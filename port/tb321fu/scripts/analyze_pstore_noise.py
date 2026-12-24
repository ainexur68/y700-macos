#!/usr/bin/env python3
"""Quantify console-ramoops channel noise and XNUMARK1 v2 marker integrity.

Host-only analysis of an already captured raw pstore file. Never accesses a
device and never repairs, reconstructs, or upgrades damaged evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

MARKER_BYTES = 42
MARKER_RE = re.compile(
    rb"XNUMARK1 v2 stage=(.{6}) seq=(\d{2}) sum=0x([0-9a-fA-F]{2})\r\n"
)
STAGES = (
    (1, "entry"),
    (2, "mmupre"),
    (3, "postvm"),
    (4, "kprint"),
    (5, "armini"),
    (6, "bsdini"),
)


def expected_record(stage: str, sequence: int) -> bytes:
    prefix = f"XNUMARK1 v2 stage={stage:<6} seq={sequence:02d} sum=".encode("ascii")
    checksum = 0
    for byte in prefix:
        checksum ^= byte
    return prefix + f"0x{checksum:02x}\r\n".encode("ascii")


def byte_stats(data: bytes) -> dict:
    if not data:
        return {"printable_ratio": 0.0, "control_ratio": 0.0, "high_bit_ratio": 0.0}
    total = len(data)
    printable = sum(32 <= b < 127 or b in (9, 10, 13) for b in data)
    control = sum(b < 32 and b not in (9, 10, 13) for b in data)
    high = sum(b >= 127 for b in data)
    return {
        "printable_ratio": round(printable / total, 5),
        "control_ratio": round(control / total, 5),
        "high_bit_ratio": round(high / total, 5),
    }


def classify_channel(control_ratio: float, high_bit_ratio: float) -> str:
    if control_ratio > 0.02 or high_bit_ratio > 0.03:
        return "corrupted"
    if control_ratio > 0.005 or high_bit_ratio > 0.01:
        return "noisy"
    return "clean"


def exact_markers(data: bytes) -> list[dict]:
    found = []
    for match in MARKER_RE.finditer(data):
        raw = match.group(0)
        prefix = raw[: raw.index(b"0x")]
        checksum = 0
        for byte in prefix:
            checksum ^= byte
        found.append({
            "offset": match.start(),
            "stage": match.group(1).decode("ascii").rstrip(),
            "sequence": int(match.group(2)),
            "checksum_valid": int(match.group(3), 16) == checksum,
        })
    return found


def closest_candidates(data: bytes) -> list[dict]:
    """Slide each canonical 42-byte record over the whole file by Hamming distance."""
    if len(data) < MARKER_BYTES:
        return []
    candidates = []
    for sequence, stage in STAGES:
        expected = expected_record(stage, sequence)
        expected_int = int.from_bytes(expected, "big")
        best_bits = MARKER_BYTES * 8 + 1
        best_offset = -1
        for offset in range(len(data) - MARKER_BYTES + 1):
            window_int = int.from_bytes(data[offset:offset + MARKER_BYTES], "big")
            bits = (window_int ^ expected_int).bit_count()
            if bits < best_bits:
                best_bits = bits
                best_offset = offset
        candidates.append({
            "stage": stage,
            "sequence": sequence,
            "expected_record_sha256": hashlib.sha256(expected).hexdigest(),
            "best_hamming_bits": best_bits,
            "total_bits": MARKER_BYTES * 8,
            "best_offset": best_offset,
            "bit_error_ratio": round(best_bits / (MARKER_BYTES * 8), 5),
        })
    return candidates


def analyze(raw: bytes) -> dict:
    stats = byte_stats(raw)
    split = len(raw) * 9 // 10
    head_stats = byte_stats(raw[:split]) if split else stats
    tail_stats = byte_stats(raw[split:]) if split else stats
    channel = classify_channel(stats["control_ratio"], stats["high_bit_ratio"])
    wide_noise = (
        head_stats["control_ratio"] > 0.02
        and tail_stats["control_ratio"] > 0.02
        and abs(head_stats["control_ratio"] - tail_stats["control_ratio"]) < 0.02
    )
    markers = exact_markers(raw)
    valid_markers = [m for m in markers if m["checksum_valid"]]
    if valid_markers:
        verdict = "marker_valid"
    elif channel == "clean":
        verdict = "marker_absent_clean_channel"
    else:
        verdict = "marker_absent_noisy_channel"
    return {
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "channel_class": channel,
        "channel_wide_noise": wide_noise,
        "head_stats": head_stats,
        "tail_stats": tail_stats,
        "overall_stats": stats,
        "exact_marker_count": len(markers),
        "checksum_valid_marker_count": len(valid_markers),
        "exact_markers": markers,
        "closest_candidates": closest_candidates(raw),
        "verdict": verdict,
        "evidence_upgrade_allowed": False,
        "note": (
            "Damaged or near-match records are diagnostic clues only; "
            "they never prove S3/S4 and are never error-corrected into PASS."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pstore", type=Path, help="raw pstore file (host-only)")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = parser.parse_args(argv)
    try:
        result = analyze(args.pstore.read_bytes())
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"bytes={result['bytes']} sha256={result['sha256']}")
        print(f"channel_class={result['channel_class']} channel_wide_noise={result['channel_wide_noise']}")
        print(f"overall_stats={result['overall_stats']}")
        print(f"exact_marker_count={result['exact_marker_count']} checksum_valid={result['checksum_valid_marker_count']}")
        print(f"verdict={result['verdict']} evidence_upgrade_allowed=False")
        for cand in result["closest_candidates"]:
            print(f"  {cand['stage']:<7} seq={cand['sequence']:02d} best_bits={cand['best_hamming_bits']}/{cand['total_bits']} offset={cand['best_offset']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
