#!/usr/bin/env python3
"""Host tests for the raw DBGC / XNUMARK1 v2 diagnostic parser."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "port/tb321fu/scripts"))
from parse_xnu_early_log import (  # noqa: E402
    CAPACITY,
    HEADER_BYTES,
    MAGIC,
    RING_BYTES,
    parse_ring,
)

checks = 0


def check(condition: bool, message: str) -> None:
    global checks
    checks += 1
    if not condition:
        raise AssertionError(message)


def marker(stage: str, sequence: int) -> bytes:
    prefix = f"XNUMARK1 v2 stage={stage:<6} seq={sequence:02d} sum=".encode("ascii")
    checksum = 0
    for byte in prefix:
        checksum ^= byte
    result = prefix + f"0x{checksum:02x}\r\n".encode("ascii")
    check(len(result) == 42, f"marker length is not 42: {stage}")
    return result


def full_sequence() -> bytes:
    return b"".join((
        marker("entry", 1),
        marker("mmupre", 2),
        marker("postvm", 3),
        marker("kprint", 4),
        marker("armini", 5),
        marker("bsdini", 6),
    ))


def make_ring(data: bytes, *, start: int = 0, full: bool = False) -> bytes:
    raw = bytearray(RING_BYTES)
    payload = bytearray(CAPACITY)
    if full:
        logical = data.ljust(CAPACITY, b".")[:CAPACITY]
        physical = logical[-start:] + logical[:-start] if start else logical
        payload[:] = physical
        size = CAPACITY
    else:
        if len(data) > CAPACITY:
            raise ValueError("test data exceeds ring capacity")
        payload[:len(data)] = data
        size = len(data)
        start = 0
    raw[:4] = MAGIC
    struct.pack_into("<II", raw, 4, start, size)
    raw[HEADER_BYTES:] = payload
    return bytes(raw)


def test_stage_diagnostics() -> None:
    result = parse_ring(make_ring(marker("entry", 1)))
    check(result["diagnostic_code"] == "Y7E0002", "entry-only diagnostic")
    check(result["last_stage"] == "entry", "entry-only last stage")

    result = parse_ring(make_ring(marker("entry", 1) + marker("mmupre", 2)))
    check(result["diagnostic_code"] == "Y7E0003", "mmupre diagnostic")

    result = parse_ring(make_ring(full_sequence()))
    check(result["diagnostic_code"] == "Y7E0007", "bsdini diagnostic")
    check(result["last_stage"] == "bsdini", "complete stage sequence")
    check([m["sequence"] for m in result["markers"]] == [1, 2, 3, 4, 5, 6],
          "six markers must be ordered and contiguous")
    check(result["diagnostic_is_kernel_emitted"] is False,
          "Y7E code must be labelled host-derived")


def test_ring_layout_and_wrap() -> None:
    result = parse_ring(make_ring(full_sequence(), start=37, full=True))
    check(result["ring_valid"], "wrapped full ring header")
    check(result["ring_start"] == 37, "wrapped ring start preserved")
    check(result["diagnostic_code"] == "Y7E0007", "wrapped markers reconstructed")


def test_latest_boot_attempt() -> None:
    old_boot = full_sequence()
    new_boot = marker("entry", 1) + marker("mmupre", 2)
    result = parse_ring(make_ring(old_boot + new_boot))
    check(result["diagnostic_code"] == "Y7E0003", "last boot attempt selected")
    check([m["stage"] for m in result["markers"]] == ["entry", "mmupre"],
          "older boot markers excluded")


def test_invalid_marker_diagnostics() -> None:
    bad = bytearray(marker("postvm", 3))
    bad[bad.index(b"0x") + 2] = ord("0")
    result = parse_ring(make_ring(marker("entry", 1) + marker("mmupre", 2) + bytes(bad)))
    check(result["diagnostic_code"] == "Y7E0008", "checksum failure code")
    check(result["invalid_marker_records"] == 1, "checksum-invalid record counted")

    gap = marker("entry", 1) + marker("mmupre", 2) + marker("kprint", 4)
    result = parse_ring(make_ring(gap))
    check(result["diagnostic_code"] == "Y7E0009", "sequence gap code")
    check(result["sequence_gap"], "sequence gap flag")


def test_invalid_ring_headers() -> None:
    raw = bytearray(make_ring(marker("entry", 1)))
    raw[:4] = b"BAD!"
    check(parse_ring(bytes(raw))["diagnostic_code"] == "Y7E0010", "bad DBGC signature")
    check(parse_ring(bytes(raw[:-1]))["diagnostic_code"] == "Y7E0010", "truncated snapshot")

    raw = bytearray(make_ring(marker("entry", 1)))
    struct.pack_into("<II", raw, 4, CAPACITY, 1)
    check(parse_ring(bytes(raw))["diagnostic_code"] == "Y7E0010", "start outside capacity")

    raw = bytearray(make_ring(marker("entry", 1)))
    struct.pack_into("<II", raw, 4, 1, 1)
    check(parse_ring(bytes(raw))["diagnostic_code"] == "Y7E0010", "non-full ring with nonzero start")


def main() -> int:
    test_stage_diagnostics()
    test_ring_layout_and_wrap()
    test_latest_boot_attempt()
    test_invalid_marker_diagnostics()
    test_invalid_ring_headers()
    print(f"PASS: {checks} XNU early-log parser checks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
