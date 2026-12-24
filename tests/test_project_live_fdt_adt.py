#!/usr/bin/env python3
"""Host unit tests for live-FDT to ADT zero-guessing projection."""
from __future__ import annotations

import json
import struct
import tempfile
import unittest
from pathlib import Path

from scripts import build_boot_payload_candidate as candidate_builder
from scripts import build_vendor_boot_b as vendor_builder
from scripts import project_live_fdt_adt as projector
from scripts.fdt_dump import pack_dump


def _make_live_fdt(
    *,
    banks: list[tuple[int, int]],
    capacities: list[int] = (1024, 1792),
    reserved: list[tuple[str, int, int]] | None = None,
) -> bytes:
    children = [
        {
            "name": "memory",
            "props": {
                "device_type": "memory",
                "reg": [
                    word
                    for base, size in banks
                    for word in (base >> 32, base & 0xFFFFFFFF, size >> 32, size & 0xFFFFFFFF)
                ],
            },
        },
        {
            "name": "cpus",
            "props": {"#address-cells": 2, "#size-cells": 0},
            "children": [
                {
                    "name": f"cpu@{idx * 0x100:x}",
                    "props": {
                        "device_type": "cpu",
                        "compatible": "qcom,kryo",
                        "reg": [0, idx * 0x100],
                        "capacity-dmips-mhz": cap,
                    },
                }
                for idx, cap in enumerate(capacities)
            ],
        },
        {
            "name": "soc",
            "props": {"#address-cells": 2, "#size-cells": 2, "ranges": b""},
            "children": [
                {
                    "name": "interrupt-controller@17100000",
                    "props": {
                        "compatible": "arm,gic-v3",
                        "#interrupt-cells": 3,
                        "interrupt-controller": b"",
                        "redistributor-stride": [0, 0x40000],
                        "reg": [0, 0x17100000, 0, 0x10000, 0, 0x17180000, 0, 0x200000],
                    },
                }
            ],
        },
    ]
    if reserved:
        children.append({
            "name": "reserved-memory",
            "props": {"#address-cells": 2, "#size-cells": 2, "ranges": b""},
            "children": [
                {
                    "name": name,
                    "props": {
                        "reg": [base >> 32, base & 0xFFFFFFFF, size >> 32, size & 0xFFFFFFFF],
                        "no-map": b"",
                    },
                }
                for name, base, size in reserved
            ],
        })
    return vendor_builder.fdt_blob({
        "name": "",
        "props": {"#address-cells": 2, "#size-cells": 2},
        "children": children,
    })


class ProjectLiveFdtAdtTests(unittest.TestCase):
    def test_projects_adjacent_zero_gap_banks_and_rejects_gaps(self) -> None:
        raw = _make_live_fdt(
            banks=[
                (0x880000000, 0x2F900000),
                (0x8B0000000, 0x0A300000),  # 7 MiB gap before, 93 MiB gap after -> NOT merged
                (0x8C0000000, 0x0C0000000),
                (0x980000000, 0x180000000),  # zero-gap adjacent -> 9 GiB 0x8c0000000+0x240000000
            ],
            reserved=[("ramoops@a2000000", 0xA2000000, 0x400000)],
        )
        with tempfile.TemporaryDirectory() as td:
            fdt_path = Path(td) / "live.y7fdt"
            fdt_path.write_bytes(pack_dump(raw))
            adt, report = projector.build_projected_adt(
                live_fdt_path=fdt_path,
                cntfrq_hz=19_200_000,
                board_path=Path(__file__).resolve().parents[1] / "port/tb321fu/board.toml",
            )
            self.assertGreater(len(adt), 4096)
            self.assertTrue(report["verify_adt"]["passed"])
            memory_contract = report["verify_adt"]["memory_contract"]
            self.assertTrue(memory_contract["passed"])
            self.assertEqual(memory_contract["dram_base"], "0x8c0000000")
            self.assertEqual(memory_contract["dram_size"], "0x240000000")
            self.assertEqual(memory_contract["darwinboot_memory_size"], "0x140000000")
            self.assertEqual(memory_contract["excluded_ranges_slots_bytes"], 64 * 16)
            self.assertEqual(memory_contract["outside_ranges_slots_bytes"], 64 * 16)
            self.assertEqual(memory_contract["outside_reserved_count"], 2)
            self.assertTrue(memory_contract["packed_data_ramdisk"])
            wrong_memory = projector.inspect_verify_adt(
                adt,
                expected_memory_contract={
                    "dram_base": 0x8C0000000,
                    "dram_size": 0x240000000,
                    "darwinboot_memory_size": 0x20000000,
                    "excluded_ranges_slots": 64,
                    "outside_ranges_slots": 64,
                    "outside_reserved": [(0xA6100000, 0xF00000), (0xD0000000, 0x10000)],
                    "packed_data_ramdisk": True,
                },
            )
            self.assertFalse(wrong_memory["passed"])
            self.assertTrue(any("darwinboot-memory-size" in failure for failure in wrong_memory["failures"]))
            self.assertEqual(report["projected_dram_window"]["dram_base"], "0x8c0000000")
            self.assertEqual(report["projected_dram_window"]["dram_size"], "0x240000000")
            self.assertEqual(len(report["coalesced_contiguous_spans"]), 3)
            cpus = report["verify_adt"]["cpu_topology"]["cpus"]
            self.assertEqual([c["cluster_type"] for c in cpus], ["E", "P"])
            self.assertEqual(report["verify_adt"]["cpu_topology"]["timebase_frequency_hz"], 19_200_000)

    def test_rejects_uniform_cpu_capacity_and_overlapping_reservation(self) -> None:
        raw_bad_cap = _make_live_fdt(
            banks=[(0x8C0000000, 0x240000000)],
            capacities=[1024, 1024],
        )
        raw_overlap_rsv = _make_live_fdt(
            banks=[(0x8C0000000, 0x240000000)],
            reserved=[("bad@900000000", 0x900000000, 0x1000000)],
        )
        with tempfile.TemporaryDirectory() as td:
            p1 = Path(td) / "badcap.y7fdt"
            p2 = Path(td) / "badres.y7fdt"
            p1.write_bytes(pack_dump(raw_bad_cap))
            p2.write_bytes(pack_dump(raw_overlap_rsv))
            board = Path(__file__).resolve().parents[1] / "port/tb321fu/board.toml"
            with self.assertRaisesRegex(projector.ProjectionError, "cannot distinguish E vs P"):
                projector.build_projected_adt(live_fdt_path=p1, cntfrq_hz=19_200_000, board_path=board)
            with self.assertRaisesRegex(projector.ProjectionError, "overlaps reserved"):
                projector.build_projected_adt(live_fdt_path=p2, cntfrq_hz=19_200_000, board_path=board)

    def test_projected_adt_passes_final_b3_gates(self) -> None:
        raw = _make_live_fdt(
            banks=[
                (0x880000000, 0x2F900000),
                (0x8C0000000, 0x0C0000000),
                (0x980000000, 0x180000000),
            ],
            reserved=[("ramoops@a2000000", 0xA2000000, 0x400000)],
        )
        with tempfile.TemporaryDirectory() as td:
            fdt_path = Path(td) / "live.y7fdt"
            fdt_path.write_bytes(pack_dump(raw))
            adt, report = projector.build_projected_adt(
                live_fdt_path=fdt_path,
                cntfrq_hz=19_200_000,
                board_path=Path(__file__).resolve().parents[1] / "port/tb321fu/board.toml",
            )
            fake_kernel = (
                struct.pack("<8I", 0xFEEDFACF, 0x100000C, 2, 12, 0, 0, 0, 0)
                + b"".join(candidate_builder.REQUIRED_B1_B2_KERNEL_MARKERS)
            )
            vendor_report = {
                "boot_args": "serial=3 disable-watchdogd=1",
                "adt": {
                    "live_fdt": {
                        "verified_hardware_projection": True,
                        "fdt_sha256": report["live_fdt_sha256"],
                        "memory_banks": [{"base": "0x8c0000000", "size": "0x240000000"}],
                    }
                }
            }
            gates = candidate_builder.verify_final_b3_gates(fake_kernel, adt, vendor_report)
            self.assertEqual(gates["a2_live_fdt_adt"], "PASS")
            self.assertEqual(gates["dram_base"], "0x8c0000000")
            self.assertEqual(gates["dram_size"], "0x240000000")
            self.assertEqual(gates["early_reset_checkpoint_contract"], "PASS_DISABLED_SUPERVISED")
            self.assertIsNone(gates["early_reset_checkpoint_boot_arg"])
            self.assertIs(gates["supervised_manual_recovery_required"], True)


if __name__ == "__main__":
    unittest.main()
