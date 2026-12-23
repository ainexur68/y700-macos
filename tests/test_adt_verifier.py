#!/usr/bin/env python3
"""Host-only positive and negative fixtures for the TB321FU ADT verifier."""
from __future__ import annotations

import struct
import unittest

from port.tb321fu.tools.check_adt_identity import inspect as inspect_adt_identity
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
             root_intc: bool = False, include_cpus: bool = True,
             duplicate_cpu: bool = False, missing_cpu_reg: bool = False,
             malformed_cpu_reg: bool = False, bad_cluster_type: bool = False) -> bytes:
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
    if include_cpus:
        cpu0 = {
            "device_type": b"cpu\0",
            "reg": struct.pack("<Q", 0),
            "compatible": b"arm,cortex-a520\0",
            "unixnu,cluster-type": b"E\0",
        }
        cpu1 = {
            "device_type": b"cpu\0",
            "reg": struct.pack("<Q", 0x100),
            "compatible": b"arm,cortex-a520\0",
            "unixnu,cluster-type": b"E\0",
        }
        cpu2 = {
            "device_type": b"cpu\0",
            "reg": struct.pack("<Q", 0x100 if duplicate_cpu else 0x200),
            "compatible": b"arm,cortex-a720\0",
            "unixnu,cluster-type": b"P\0",
        }
        if missing_cpu_reg:
            cpu2.pop("reg")
        if malformed_cpu_reg:
            cpu2["reg"] = struct.pack("<III", 0, 0x200, 0)
        if bad_cluster_type:
            cpu2["unixnu,cluster-type"] = b"BIG\0"
        cpus = _node("cpus", {
            "#address-cells": struct.pack("<I", 2),
            "#size-cells": struct.pack("<I", 0),
            "timebase-frequency": struct.pack("<I", 19_200_000),
        }, [_node("cpu0", cpu0), _node("cpu1", cpu1), _node("cpu2", cpu2)])
        children.append(cpus)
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

    def test_cpu_topology_is_reported_and_timebase_is_not_cntfrq(self) -> None:
        report = inspect_adt(_fixture())
        topology = report["cpu_topology"]
        self.assertTrue(topology["topology_valid"], report["failures"])
        self.assertEqual(topology["cpu_count"], 3)
        self.assertEqual([cpu["mpidr_affinity"] for cpu in topology["cpus"]],
                         ["0x0", "0x100", "0x200"])
        self.assertEqual(topology["timebase_frequency_hz"], 19_200_000)
        self.assertFalse(topology["cntfrq_el0_available_in_adt"])

    def test_duplicate_cpu_mpidr_fails(self) -> None:
        report = inspect_adt(_fixture(duplicate_cpu=True))
        self.assertFalse(report["passed"])
        self.assertTrue(any("duplicate enabled CPU MPIDR" in item for item in report["failures"]))

    def test_missing_or_malformed_cpu_reg_fails(self) -> None:
        missing = inspect_adt(_fixture(missing_cpu_reg=True))
        self.assertFalse(missing["passed"])
        self.assertTrue(any("/cpus/cpu2 reg" in item for item in missing["failures"]))
        malformed = inspect_adt(_fixture(malformed_cpu_reg=True))
        self.assertFalse(malformed["passed"])
        self.assertTrue(any("got 12" in item for item in malformed["failures"]))

    def test_generated_adt_u32_cpu_reg_and_cluster_type_parse(self) -> None:
        chosen = _node("chosen", {"dram-size": struct.pack("<Q", 0x140000000)})
        intc = _node("intc", {
            "compatible": b"arm,gic-v3\0",
            "reg": struct.pack("<QQQQ", 0x100000, 0x10000, 0x180000, 0x200000),
            "redistributor-stride": struct.pack("<Q", 0x40000),
            "#interrupt-cells": struct.pack("<I", 4),
            "interrupt-controller": b"",
        })
        arm_io = _node("arm-io", {"ranges": struct.pack("<Q", 0x17000000)}, [intc])
        product = _node("product", {"product-name": b"TB321FU\0"})
        cpus = _node("cpus", {}, [
            _node("cpu0", {
                "device_type": b"cpu\0",
                "reg": struct.pack("<I", 0x0),
                "compatible": b"arm,cortex-a520\0",
                "cluster-type": struct.pack("<I", ord("E")),
                "timebase-frequency": struct.pack("<I", 19_200_000),
            }),
            _node("cpu1", {
                "device_type": b"cpu\0",
                "reg": struct.pack("<I", 0x200),
                "compatible": b"arm,cortex-a720\0",
                "cluster-type": struct.pack("<I", ord("P")),
                "timebase-frequency": struct.pack("<I", 19_200_000),
            }),
        ])
        adt = _node("", {"model": b"Mac17,11\0", "compatible": b"K114cAP\0"},
                    [chosen, arm_io, product, cpus])
        report = inspect_adt(adt)
        self.assertTrue(report["passed"], report["failures"])
        self.assertEqual(report["cpu_topology"]["timebase_frequency_hz"], 19_200_000)
        self.assertEqual([c["cluster_type"] for c in report["cpu_topology"]["cpus"]], ["E", "P"])
        self.assertEqual([c["mpidr_affinity"] for c in report["cpu_topology"]["cpus"]], ["0x0", "0x200"])

    def test_invalid_cluster_type_fails_without_inference(self) -> None:
        report = inspect_adt(_fixture(bad_cluster_type=True))
        self.assertFalse(report["passed"])
        self.assertTrue(any("invalid unixnu,cluster-type" in item for item in report["failures"]))

    def test_missing_cpus_node_fails(self) -> None:
        report = inspect_adt(_fixture(include_cpus=False))
        self.assertFalse(report["passed"])
        self.assertIn("missing /cpus node", report["failures"])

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

    def test_768gib_placeholder_fails(self) -> None:
        report = inspect_adt(_fixture(memory_size=0xC000000000))
        self.assertFalse(report["passed"])
        self.assertTrue(any("768 GiB placeholder" in item for item in report["failures"]))

    def test_identity_verifier_rejects_768gib_dram_size(self) -> None:
        chosen = _node("chosen", {
            "osenvironment": b"1\0",
            "boot-uuid": b"u\0",
            "apfs-preboot-uuid": b"p\0",
            "root-matching": b"r\0",
            "dram-base": struct.pack("<Q", 0x80000000),
            "dram-size": struct.pack("<Q", 0xC000000000),
            "darwinboot-memory-size": struct.pack("<Q", 0x140000000),
            "chip-id": struct.pack("<I", 0x6050),
            "unique-chip-id": struct.pack("<Q", 0x1234),
        })
        arm_io = _node("arm-io", {}, [])
        product = _node("product", {"product-name": b"TB321FU\0"})
        root = _node("", {"model": b"Mac17,11\0", "compatible": b"K114cAP\0"},
                     [chosen, arm_io, product])
        identity = inspect_adt_identity(root, "Mac17,11")
        failed = [item["check"] for item in identity["findings"] if item["result"] == "FAIL"]
        self.assertIn("/chosen dram-size is non-zero and not 768 GiB placeholder", failed)

    def test_root_level_intc_fails(self) -> None:
        report = inspect_adt(_fixture(root_intc=True))
        self.assertFalse(report["passed"])
        self.assertIn("illegal root-level /intc node present; GIC MUST live under /arm-io/intc",
                      report["failures"])


if __name__ == "__main__":
    unittest.main()
