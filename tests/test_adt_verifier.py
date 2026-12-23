#!/usr/bin/env python3
"""Host-only positive and negative fixtures for the TB321FU ADT verifier."""
from __future__ import annotations

import struct
import unittest

from port.tb321fu.tools.verify.verify_adt import inspect_adt


def _property(key: str, value: bytes) -> bytes:
    encoded_key = key.encode("ascii")
    if len(encoded_key) >= 32:
        raise ValueError(key)
    return encoded_key + bytes(32 - len(encoded_key)) + struct.pack("<I", len(value)) + value + bytes(-len(value) % 4)


def _node(name: str, props: dict[str, bytes] | None = None,
          children: list[bytes] | None = None) -> bytes:
    values = {"name": name.encode() + b"\0", **(props or {})}
    child_blobs = children or []
    return (struct.pack("<II", len(values), len(child_blobs))
            + b"".join(_property(key, value) for key, value in values.items())
            + b"".join(child_blobs))


def _fixture(*, model: str = "Mac17,11", compatible: str = "K114cAP",
             include_intc: bool = True, include_ranges: bool = True,
             include_memory: bool = True, memory_size: int = 0x140000000,
             root_intc: bool = False) -> bytes:
    chosen_props = {"dram-size": struct.pack("<Q", memory_size)} if include_memory else {}
    chosen = _node("chosen", chosen_props)
    intc = _node("intc", {
        "compatible": b"arm,gic-v3\0",
        "reg": struct.pack("<QQQQ", 0x100000, 0x10000, 0x180000, 0x200000),
        "redistributor-stride": struct.pack("<Q", 0x40000),
        "#interrupt-cells": struct.pack("<I", 4),
        "interrupt-controller": b"",
    }) if include_intc else None
    arm_props = {"ranges": struct.pack("<Q", 0x17000000)} if include_ranges else {}
    arm_children = [intc] if intc else []
    arm_io = _node("arm-io", arm_props, arm_children)
    product = _node("product", {"product-name": b"TB321FU\0"})
    children = [chosen, arm_io, product]
    if root_intc:
        children.append(_node("intc", {"compatible": b"arm,gic-v3\0"}))
    root = _node("", {
        "model": model.encode() + b"\0",
        "compatible": compatible.encode() + b"\0",
    }, children)
    return root


class VerifyAdtTests(unittest.TestCase):
    def test_valid_tb321fu_gic_contract_passes(self) -> None:
        report = inspect_adt(_fixture())
        self.assertTrue(report["passed"], report["failures"])

    def test_missing_arm_io_intc_fails(self) -> None:
        report = inspect_adt(_fixture(include_intc=False))
        self.assertFalse(report["passed"])
        self.assertTrue(any("expected exactly 1 /arm-io/intc" in item for item in report["failures"]))

    def test_missing_gic_ranges_fails(self) -> None:
        report = inspect_adt(_fixture(include_ranges=False))
        self.assertFalse(report["passed"])
        self.assertTrue(any("/arm-io/ranges" in item for item in report["failures"]))

    def test_wrong_tb321fu_identity_fails(self) -> None:
        report = inspect_adt(_fixture(model="Mac14,2", compatible="K710AP"))
        self.assertFalse(report["passed"])
        self.assertTrue(any("root model mismatch" in item for item in report["failures"]))
        self.assertTrue(any("root compatible[0] mismatch" in item for item in report["failures"]))

    def test_missing_memory_window_fails(self) -> None:
        report = inspect_adt(_fixture(include_memory=False))
        self.assertFalse(report["passed"])
        self.assertIn("missing explicit memory window size in /chosen or root", report["failures"])

    def test_2gib_fallback_fails(self) -> None:
        report = inspect_adt(_fixture(memory_size=0x80000000))
        self.assertFalse(report["passed"])
        self.assertTrue(any("forbidden 0 or 2GiB fallback" in item for item in report["failures"]))

    def test_root_level_intc_fails(self) -> None:
        report = inspect_adt(_fixture(root_intc=True))
        self.assertFalse(report["passed"])
        self.assertIn("illegal root-level /intc node present; GIC MUST live under /arm-io/intc",
                      report["failures"])


if __name__ == "__main__":
    unittest.main()
