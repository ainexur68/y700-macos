#!/usr/bin/env python3
"""Host-only gates for A2 live-FDT import and B3 final candidate verification."""
from __future__ import annotations

import argparse
import struct
import tempfile
import unittest
from pathlib import Path

from scripts import build_boot_payload_candidate as candidate_builder
from scripts import build_vendor_boot_b as vendor_builder
from scripts.fdt_dump import pack_dump
from port.tb321fu.tools.check_adt_identity import inspect as inspect_adt_identity
from port.tb321fu.tools.verify.verify_adt import inspect_adt as inspect_verify_adt


def _adt_prop(key: str, value: bytes) -> bytes:
    encoded = key.encode("ascii")
    return encoded + bytes(32 - len(encoded)) + struct.pack("<I", len(value)) + value + bytes(-len(value) % 4)


def _adt_node(name: str, props: dict[str, bytes] | None = None,
              children: list[bytes] | None = None) -> bytes:
    values = {"name": name.encode("ascii") + b"\0", **(props or {})}
    kids = children or []
    return (struct.pack("<II", len(values), len(kids))
            + b"".join(_adt_prop(k, v) for k, v in values.items())
            + b"".join(kids))


def _valid_adt(*, dram_size: int = 0x100000000) -> bytes:
    chosen = _adt_node("chosen", {
        "osenvironment": b"1\0",
        "boot-uuid": b"boot-uuid\0",
        "apfs-preboot-uuid": b"preboot-uuid\0",
        "root-matching": b"root-matching\0",
        "dram-base": struct.pack("<Q", 0x80000000),
        "dram-size": struct.pack("<Q", dram_size),
        "darwinboot-memory-size": struct.pack("<Q", 0x140000000),
        "chip-id": struct.pack("<I", 0x6050),
        "unique-chip-id": struct.pack("<Q", 0xA85F1EBF),
    })
    intc = _adt_node("intc", {
        "compatible": b"arm,gic-v3\0",
        "reg": struct.pack("<QQQQ", 0x100000, 0x10000, 0x180000, 0x200000),
        "redistributor-stride": struct.pack("<Q", 0x40000),
        "#interrupt-cells": struct.pack("<I", 4),
        "interrupt-controller": b"",
    })
    arm_io = _adt_node("arm-io", {"ranges": struct.pack("<Q", 0x17000000)}, [intc])
    product = _adt_node("product", {"product-name": b"TB321FU\0"})
    cpus = _adt_node("cpus", {
        "#address-cells": struct.pack("<I", 2),
        "#size-cells": struct.pack("<I", 0),
        "timebase-frequency": struct.pack("<I", 19_200_000),
    }, [
        _adt_node("cpu0", {
            "device_type": b"cpu\0",
            "reg": struct.pack("<Q", 0),
            "compatible": b"arm,cortex-a520\0",
            "unixnu,cluster-type": b"E\0",
        }),
    ])
    return _adt_node("", {"model": b"Mac17,11\0", "compatible": b"K114cAP\0"},
                     [chosen, arm_io, product, cpus])


def _kernel_blob(*, filetype: int = 12, include_markers: bool = True) -> bytes:
    header = struct.pack("<8I", 0xFEEDFACF, 0x100000C, 2, filetype, 0, 0, 0, 0)
    if not include_markers:
        return header + b"\x00" * 64
    return header + b"".join(candidate_builder.REQUIRED_B1_B2_KERNEL_MARKERS)


def _live_fdt_blob(*, banks: list[tuple[int, int]], duplicate_cpu: bool = False) -> bytes:
    children = [
        {
            "name": f"memory@{base:x}",
            "props": {
                "device_type": "memory",
                "reg": [base >> 32, base & 0xFFFFFFFF, size >> 32, size & 0xFFFFFFFF],
            },
        }
        for base, size in banks
    ]
    children.append({
        "name": "cpus",
        "props": {"#address-cells": 2, "#size-cells": 0, "timebase-frequency": 19_200_000},
        "children": [
            {"name": "cpu@0", "props": {"device_type": "cpu", "compatible": "arm,armv8", "reg": [0, 0]}},
            {"name": "cpu@100", "props": {"device_type": "cpu", "compatible": "arm,armv8",
                                          "reg": [0, 0 if duplicate_cpu else 0x100]}},
        ],
    })
    return vendor_builder.fdt_blob({
        "name": "",
        "props": {"#address-cells": 2, "#size-cells": 2},
        "children": children,
    })


class B3CandidateGateTests(unittest.TestCase):
    def test_early_minimal_board_config_and_boot_args(self) -> None:
        minimal_board = (
            Path(__file__).resolve().parents[1]
            / "port/tb321fu/profiles/xnu-early-minimal/board.toml"
        )
        merged = vendor_builder.merged_config(minimal_board)
        self.assertEqual(merged["board"]["name"], "tb321fu-xnu-early-minimal")
        self.assertEqual(vendor_builder.boot_args(merged), "serial=3 debug=0x14e -v")

    def test_final_board_boot_args_arm_bounded_auto_reset(self) -> None:
        board = Path(__file__).resolve().parents[1] / "port/tb321fu/board.toml"
        merged = vendor_builder.merged_config(board)
        args = vendor_builder.boot_args(
            merged, ["gpu-metal=0 dpu-scanout=0 wifi=0 bt=0"]
        )
        tokens = args.split()
        board_tokens = list(merged["payload"]["kernel_args"])
        # S5 progression candidate: the S4 bounded early-reset checkpoint is gone.
        self.assertFalse([t for t in board_tokens if t.startswith("tb321fu-early-reset=")])
        self.assertFalse([t for t in tokens
                          if t == "tb321fu-early-reset" or t.startswith("tb321fu-early-reset=")])
        self.assertIn("disable-watchdogd=1", board_tokens)
        self.assertIn("disable-watchdogd=1", tokens)
        for token in candidate_builder.CONSERVATIVE_BOOT_ARGS:
            self.assertIn(token, tokens)
        self.assertLess(len(args.encode()), candidate_builder.BOOT_ARGS_BUDGET)

    def test_live_fdt_import_gates(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tb321fu-livefdt-") as td:
            root = Path(td)
            single = pack_dump(_live_fdt_blob(banks=[(0x880000000, 0x140000000)]))
            cap1 = root / "cap1.y7fdt"
            cap2 = root / "cap2.y7fdt"
            cap1.write_bytes(single)
            cap2.write_bytes(single)

            raw_fdt, summary = vendor_builder.resolve_live_fdt(
                argparse.Namespace(live_fdt=str(cap1), live_fdt_2=str(cap2))
            )
            self.assertIsNotNone(summary)
            self.assertEqual(len(summary["memory_banks"]), 1)
            self.assertEqual(raw_fdt[:4], b"\xd0\x0d\xfe\xed")

            # Missing second capture fails closed.
            with self.assertRaisesRegex(ValueError, "both --live-fdt and --live-fdt-2"):
                vendor_builder.resolve_live_fdt(
                    argparse.Namespace(live_fdt=str(cap1), live_fdt_2=None)
                )

            # Multi-bank non-contiguous live FDT cannot be collapsed.
            multi = pack_dump(_live_fdt_blob(banks=[(0x80000000, 0x40000000), (0x880000000, 0x140000000)]))
            m1 = root / "m1.y7fdt"
            m2 = root / "m2.y7fdt"
            m1.write_bytes(multi)
            m2.write_bytes(multi)
            with self.assertRaisesRegex(ValueError, "multi-bank collapsing is forbidden"):
                vendor_builder.resolve_live_fdt(
                    argparse.Namespace(live_fdt=str(m1), live_fdt_2=str(m2))
                )

            # 768 GiB placeholder inside live FDT fails closed.
            bad768 = pack_dump(_live_fdt_blob(banks=[(0x80000000, 0xC000000000)]))
            b1 = root / "b1.y7fdt"
            b2 = root / "b2.y7fdt"
            b1.write_bytes(bad768)
            b2.write_bytes(bad768)
            with self.assertRaisesRegex(ValueError, "768 GiB placeholder"):
                vendor_builder.resolve_live_fdt(
                    argparse.Namespace(live_fdt=str(b1), live_fdt_2=str(b2))
                )

    def test_prelink_report_is_bound_to_exact_kernel_and_complete_map(self) -> None:
        kernel = _kernel_blob(filetype=12, include_markers=True)
        valid = {
            "candidate_bytes": len(kernel),
            "candidate_sha256": candidate_builder.sha256(kernel),
            "mapping_complete": True,
            "missing": {},
            "stubbed": {},
            "stub_symbol": None,
            "runtime_qualified": False,
            "loadable": False,
            "missing_address_space": "output collection",
            "reference_sha256": None,
            "inputs": {"kernelcache_sha256": "b" * 64, "native_sha256": "c" * 64},
        }
        result = candidate_builder.verify_prelink_report(kernel, valid, "a" * 64, "b" * 64)
        self.assertEqual(result["kernel_sha256"], candidate_builder.sha256(kernel))
        self.assertTrue(result["mapping_complete"])
        self.assertFalse(result["runtime_qualified"])
        self.assertFalse(result["loadable"])
        self.assertEqual(result["kernelcache_sha256"], "b" * 64)
        self.assertEqual(result["missing_address_space"], "output collection")

        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_prelink_report(kernel, valid, "a" * 64, "d" * 64)
        self.assertIn("kernelcache SHA-256", str(ctx.exception))

        bad = dict(valid, candidate_sha256="0" * 64)
        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_prelink_report(kernel, bad, expected_kernelcache_sha256="b" * 64)
        self.assertIn("SHA-256 differs", str(ctx.exception))

        bad = dict(valid, mapping_complete=False)
        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_prelink_report(kernel, bad, expected_kernelcache_sha256="b" * 64)
        self.assertIn("complete address mappings", str(ctx.exception))

        bad = dict(valid, stubbed={"_unsafe_symbol": "fallback"})
        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_prelink_report(kernel, bad, expected_kernelcache_sha256="b" * 64)
        self.assertIn("stubbed symbols", str(ctx.exception))

        bad = dict(valid, loadable=True)
        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_prelink_report(kernel, bad, expected_kernelcache_sha256="b" * 64)
        self.assertIn("loadability state changed", str(ctx.exception))

    def test_final_b3_gates_enforce_prelink_markers_and_a2(self) -> None:
        valid_report = {
            "boot_args": "serial=3 disable-watchdogd=1",
            "adt": {
                "live_fdt": {
                    "fdt_sha256": "a" * 64,
                    "paired_capture_sha256_match": True,
                    "memory_banks": [{"base": "0x880000000", "size": "0x140000000"}],
                }
            }
        }
        gates = candidate_builder.verify_final_b3_gates(
            _kernel_blob(filetype=12, include_markers=True),
            _valid_adt(dram_size=0x100000000),
            valid_report,
        )
        self.assertEqual(gates["a2_live_fdt_adt"], "PASS")
        self.assertEqual(gates["b1_b2_xnu_markers"], "PASS")
        self.assertEqual(gates["prelinked_kernel"], "PASS")
        self.assertEqual(gates["early_reset_checkpoint_contract"], "PASS_DISABLED_SUPERVISED")
        self.assertIsNone(gates["early_reset_checkpoint_boot_arg"])
        self.assertEqual(gates["early_reset_checkpoint_stage"], "disabled-supervised")
        self.assertIs(gates["supervised_manual_recovery_required"], True)
        self.assertEqual(gates["progress_lossless_stages"], [
            {"stage": "armini", "sequence": 5},
            {"stage": "bsdini", "sequence": 6},
        ])
        self.assertEqual(gates["progress_lossless_stages"],
                         candidate_builder.progression_lossless_stages())
        self.assertEqual(candidate_builder.PROGRESSION_EVIDENCE_BANNER, "Y7XNULG1")
        self.assertFalse(gates["macos_userspace_boot_expected"])
        provenance = candidate_builder.load_upstream_provenance()
        self.assertEqual(len(provenance["lockfile_sha256"]), 64)
        self.assertEqual(len(provenance["early_reset_sources_sha256"]), 5)

        # Native-only kernel (MH_EXECUTE, filetype=2) must never pass as prelinked.
        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_final_b3_gates(
                _kernel_blob(filetype=2, include_markers=True),
                _valid_adt(),
                valid_report,
            )
        self.assertIn("native-only MH_EXECUTE", str(ctx.exception))

        # Prelinked kernel missing B1/B2 markers must be refused.
        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_final_b3_gates(
                _kernel_blob(filetype=12, include_markers=False),
                _valid_adt(),
                valid_report,
            )
        self.assertIn("missing B1/B2 early-log markers", str(ctx.exception))

        # 768 GiB placeholder in ADT must be refused.
        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_final_b3_gates(
                _kernel_blob(filetype=12, include_markers=True),
                _valid_adt(dram_size=0xC000000000),
                valid_report,
            )
        self.assertIn("768 GiB placeholder", str(ctx.exception))

        # Missing paired live-FDT provenance in vendor_boot_b report must be refused.
        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_final_b3_gates(
                _kernel_blob(filetype=12, include_markers=True),
                _valid_adt(),
                {"adt": {}},
            )
        self.assertIn("paired matching live-FDT provenance", str(ctx.exception))

        # Any automatic early-reset boot arg is refused for the S5 progression candidate.
        for reset_token in ("tb321fu-early-reset=0", "tb321fu-early-reset=1",
                            "tb321fu-early-reset=2", "tb321fu-early-reset=3",
                            "tb321fu-early-reset=5", "tb321fu-early-reset=6",
                            "tb321fu-early-reset=99", "tb321fu-early-reset"):
            bad_report = dict(valid_report, boot_args=f"serial=3 disable-watchdogd=1 {reset_token}")
            with self.assertRaises(SystemExit) as ctx:
                candidate_builder.verify_final_b3_gates(
                    _kernel_blob(filetype=12, include_markers=True),
                    _valid_adt(),
                    bad_report,
                )
            message = str(ctx.exception)
            self.assertIn("tb321fu-early-reset=*", message)
            self.assertIn("supervised manual recovery required", message)
            self.assertIn(reset_token, message)

        # Boot-args budget gate must remain enforced.
        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_final_b3_gates(
                _kernel_blob(filetype=12, include_markers=True),
                _valid_adt(),
                dict(valid_report, boot_args="serial=3 " + "x" * 1100),
            )
        self.assertIn("exceed DarwinBoot budget", str(ctx.exception))

    def test_final_kernel_source_commit_must_match_current_repo_commit(self) -> None:
        current = "a" * 40
        components = {"kernel": {"metadata": {"source_commit": current}}}
        result = candidate_builder.verify_final_kernel_source(components, current)
        self.assertEqual(result["kernel_source_commit"], current)
        self.assertEqual(result["current_source_commit"], current)
        self.assertIs(result["kernel_source_matches_repo"], True)

        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_final_kernel_source(components, "b" * 40)
        self.assertIn("stale relative to current repository commit", str(ctx.exception))

        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_final_kernel_source({"kernel": {"metadata": {}}}, current)
        self.assertIn("missing source_commit provenance", str(ctx.exception))

        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_final_kernel_source(components, None)
        self.assertIn("cannot determine the current repository commit", str(ctx.exception))

        self.assertEqual(len(candidate_builder.repo_head_commit() or ""), 40)

    def test_s5_manifest_declarations_disable_early_reset_and_expect_progression(self) -> None:
        declarations = candidate_builder.s5_progression_manifest_declarations()
        self.assertEqual(declarations["stage"], "s5-early-init-progression-candidate")
        self.assertEqual(declarations["stage"], candidate_builder.S5_CANDIDATE_STAGE)
        self.assertNotIn("userspace-boot", declarations["candidate_class"].replace("-not-userspace-boot", ""))
        self.assertTrue(declarations["candidate_class"].endswith("-not-userspace-boot"))
        self.assertEqual(declarations["candidate_purpose"], "s5-early-init-progression")
        self.assertIs(declarations["macos_userspace_boot_expected"], False)
        self.assertIs(declarations["supervised_manual_recovery_required"], True)
        checkpoint = declarations["early_reset_checkpoint"]
        self.assertIsNone(checkpoint["boot_arg"])
        self.assertEqual(checkpoint["stage"], "disabled-supervised")
        self.assertIs(checkpoint["automatic_early_reset"], False)
        self.assertIs(checkpoint["requires_supervised_manual_recovery"], True)
        self.assertIs(checkpoint["macos_userspace_boot_expected"], False)
        evidence = declarations["progression_evidence_expected"]
        self.assertEqual(evidence["banner"], "Y7XNULG1")
        self.assertEqual(evidence["stages"], [
            {"stage": "armini", "sequence": 5},
            {"stage": "bsdini", "sequence": 6},
        ])
        self.assertNotIn("tb321fu-early-reset=2", str(declarations))
        self.assertNotIn("PSCI_SYSTEM_RESET", str(declarations))

    def test_capture_stage_requires_exact_bsdini_reset_token_and_is_separate_from_final(self) -> None:
        declarations = candidate_builder.s5_capture_manifest_declarations()
        self.assertEqual(declarations["stage"], "s5-early-init-capture-candidate")
        self.assertEqual(declarations["candidate_purpose"], "s5-early-init-capture-diagnostic")
        checkpoint = declarations["early_reset_checkpoint"]
        self.assertEqual(checkpoint["boot_arg"], "tb321fu-early-reset=6")
        self.assertEqual(checkpoint["stage"], "after-bsdini-lossless-frame")
        self.assertEqual(checkpoint["action"], "PSCI_SYSTEM_RESET")
        self.assertIs(checkpoint["automatic_early_reset"], True)
        self.assertIs(checkpoint["requires_supervised_manual_recovery"], True)
        self.assertIs(declarations["supervised_manual_recovery_required"], True)
        self.assertIs(declarations["macos_userspace_boot_expected"], False)
        self.assertEqual(declarations["progression_evidence_expected"],
                         candidate_builder.progression_evidence_expected())
        # The default S5 progression manifest stays no-reset.
        self.assertIsNone(candidate_builder.s5_progression_manifest_declarations()["early_reset_checkpoint"]["boot_arg"])

        valid_report = {
            "boot_args": "serial=3 disable-watchdogd=1",
            "adt": {"live_fdt": {
                "fdt_sha256": "a" * 64,
                "paired_capture_sha256_match": True,
                "memory_banks": [{"base": "0x880000000", "size": "0x140000000"}],
            }},
        }
        kernel = _kernel_blob(filetype=12, include_markers=True)
        adt = _valid_adt(dram_size=0x100000000)
        capture_report = dict(valid_report, boot_args="serial=3 disable-watchdogd=1 tb321fu-early-reset=6")
        gates = candidate_builder.verify_final_b3_gates(kernel, adt, capture_report, capture_checkpoint=True)
        self.assertEqual(gates["early_reset_checkpoint_contract"], "PASS_CAPTURE_AFTER_BSDINI")
        self.assertEqual(gates["early_reset_checkpoint_boot_arg"], "tb321fu-early-reset=6")
        self.assertEqual(gates["early_reset_checkpoint_stage"], "after-bsdini-lossless-frame")
        self.assertIs(gates["supervised_manual_recovery_required"], True)
        self.assertIs(gates["macos_userspace_boot_expected"], False)

        for bad_args in ("serial=3 disable-watchdogd=1",
                         "serial=3 disable-watchdogd=1 tb321fu-early-reset=5",
                         "serial=3 disable-watchdogd=1 tb321fu-early-reset=6 tb321fu-early-reset=6",
                         "serial=3 disable-watchdogd=1 tb321fu-early-reset=2"):
            with self.assertRaises(SystemExit) as ctx:
                candidate_builder.verify_final_b3_gates(
                    kernel, adt, dict(valid_report, boot_args=bad_args), capture_checkpoint=True)
            self.assertIn("exactly one", str(ctx.exception))
        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_final_b3_gates(kernel, adt, capture_report, capture_checkpoint=False)
        self.assertIn("tb321fu-early-reset=*", str(ctx.exception))

    def test_s6_capture_stage_requires_exact_srcsto_token_and_s6_markers(self) -> None:
        declarations = candidate_builder.s6_capture_manifest_declarations()
        self.assertEqual(declarations["stage"], "s6-post-bsdini-capture-candidate")
        self.assertEqual(declarations["candidate_purpose"], "s6-post-bsdini-storage-diagnostic")
        checkpoint = declarations["early_reset_checkpoint"]
        self.assertEqual(checkpoint["boot_arg"], "tb321fu-early-reset=8")
        self.assertEqual(checkpoint["stage"], "after-srcsto-lossless-frame")
        self.assertEqual(checkpoint["action"], "PSCI_SYSTEM_RESET")
        self.assertIs(checkpoint["automatic_early_reset"], True)
        self.assertIs(checkpoint["requires_supervised_manual_recovery"], True)
        self.assertIs(declarations["supervised_manual_recovery_required"], True)
        self.assertIs(declarations["macos_userspace_boot_expected"], False)
        self.assertEqual(declarations["progression_evidence_expected"]["stages"], [
            {"stage": "armini", "sequence": 5},
            {"stage": "bsdini", "sequence": 6},
            {"stage": "vfsini", "sequence": 7},
            {"stage": "srcsto", "sequence": 8},
        ])
        # Neither S5 final nor S5 capture declarations may inherit S6 semantics.
        self.assertNotIn("tb321fu-early-reset=8", str(candidate_builder.s5_progression_manifest_declarations()))
        self.assertNotIn("tb321fu-early-reset=8", str(candidate_builder.s5_capture_manifest_declarations()))

        valid_report = {
            "boot_args": "serial=3 disable-watchdogd=1",
            "adt": {"live_fdt": {
                "fdt_sha256": "a" * 64,
                "paired_capture_sha256_match": True,
                "memory_banks": [{"base": "0x880000000", "size": "0x140000000"}],
            }},
        }
        kernel = _kernel_blob(filetype=12, include_markers=True) + b"vfsini" + b"srcsto"
        adt = _valid_adt(dram_size=0x100000000)
        s6_report = dict(valid_report, boot_args="serial=3 disable-watchdogd=1 tb321fu-early-reset=8")
        gates = candidate_builder.verify_final_b3_gates(kernel, adt, s6_report,
                                                         capture_checkpoint="s6")
        self.assertEqual(gates["early_reset_checkpoint_contract"], "PASS_S6_CAPTURE_AFTER_SRCSTO")
        self.assertEqual(gates["early_reset_checkpoint_boot_arg"], "tb321fu-early-reset=8")
        self.assertEqual(gates["early_reset_checkpoint_stage"], "after-srcsto-lossless-frame")
        self.assertEqual(gates["progress_lossless_stages"],
                         candidate_builder.s6_lossless_stages())
        self.assertIs(gates["supervised_manual_recovery_required"], True)
        self.assertIs(gates["macos_userspace_boot_expected"], False)

        for bad_args in ("serial=3 disable-watchdogd=1",
                         "serial=3 disable-watchdogd=1 tb321fu-early-reset=6",
                         "serial=3 disable-watchdogd=1 tb321fu-early-reset=8 tb321fu-early-reset=8",
                         "serial=3 disable-watchdogd=1 tb321fu-early-reset=2"):
            with self.assertRaises(SystemExit) as ctx:
                candidate_builder.verify_final_b3_gates(
                    kernel, adt, dict(valid_report, boot_args=bad_args), capture_checkpoint="s6")
            self.assertIn("exactly one", str(ctx.exception))
        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_final_b3_gates(kernel, adt, s6_report, capture_checkpoint=False)
        self.assertIn("tb321fu-early-reset=*", str(ctx.exception))
        with self.assertRaises(SystemExit) as ctx:
            candidate_builder.verify_final_b3_gates(
                _kernel_blob(filetype=12, include_markers=True), adt, s6_report,
                capture_checkpoint="s6")
        self.assertIn("vfsini/srcsto", str(ctx.exception))

    def test_generated_adt_from_fdt_passes_verify_adt_and_rejects_dup_mpidr(self) -> None:
        minimal_board = (
            Path(__file__).resolve().parents[1]
            / "port/tb321fu/profiles/xnu-early-minimal/board.toml"
        )
        board = vendor_builder.merged_config(minimal_board)

        def make_fdt(cpu1_mpidr: int) -> bytes:
            return vendor_builder.fdt_blob({
                "name": "",
                "props": {
                    "#address-cells": 2,
                    "#size-cells": 2,
                    "compatible": "lenovo,tb321fu",
                    "model": "TB321FU",
                },
                "children": [
                    {
                        "name": "memory@880000000",
                        "props": {"device_type": "memory", "reg": [0x8, 0x80000000, 0x1, 0x40000000]},
                    },
                    {
                        "name": "cpus",
                        "props": {"#address-cells": 2, "#size-cells": 0, "timebase-frequency": 19_200_000},
                        "children": [
                            {"name": "cpu@0", "props": {"device_type": "cpu", "compatible": "arm,cortex-a520", "reg": [0, 0], "unixnu,cluster-type": "E"}},
                            {"name": "cpu@200", "props": {"device_type": "cpu", "compatible": "arm,cortex-a720", "reg": [0, cpu1_mpidr], "unixnu,cluster-type": "P"}},
                        ],
                    },
                    {
                        "name": "psci",
                        "props": {"compatible": "arm,psci-1.0", "method": "smc"},
                    },
                    {
                        "name": "soc",
                        "props": {"#address-cells": 2, "#size-cells": 2, "ranges": []},
                        "children": [{
                            "name": "interrupt-controller@17100000",
                            "props": {
                                "compatible": "arm,gic-v3",
                                "unixnu,adt-name": "intc",
                                "reg": [0, 0x17100000, 0, 0x10000, 0, 0x17180000, 0, 0x200000],
                                "redistributor-stride": [0, 0x40000],
                                "#interrupt-cells": 4,
                                "interrupt-controller": b"",
                            },
                        }],
                    },
                ],
            })

        with tempfile.TemporaryDirectory(prefix="tb321fu-adt-roundtrip-") as td:
            dtb = Path(td) / "hw.dtb"
            dtb.write_bytes(make_fdt(0x200))
            adt = vendor_builder.devicetree.generate(dtb, board, unique_chip_id="0xa85f1ebf", data=True)
            report = inspect_verify_adt(adt, require_model="Mac17,11", require_compatible="K114cAP")
            self.assertTrue(report["passed"], report["failures"])
            identity = inspect_adt_identity(adt, "Mac17,11")
            self.assertFalse([f for f in identity["findings"] if f["result"] == "FAIL"])

            dtb.write_bytes(make_fdt(0))
            dup_adt = vendor_builder.devicetree.generate(dtb, board, unique_chip_id="0xa85f1ebf", data=True)
            dup_report = inspect_verify_adt(dup_adt, require_model="Mac17,11", require_compatible="K114cAP")
            self.assertFalse(dup_report["passed"])
            self.assertTrue(any("duplicate enabled CPU MPIDR" in item for item in dup_report["failures"]))


if __name__ == "__main__":
    unittest.main()
