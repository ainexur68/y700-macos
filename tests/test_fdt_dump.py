#!/usr/bin/env python3
"""Host tests for the versioned TB321FU live-FDT capture envelope."""
from __future__ import annotations

import contextlib
import hashlib
import io
import random
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.fdt_dump import (
    FdtDumpError,
    main,
    pack_dump,
    parse_dump,
    recover_live_fdt_from_pstore,
    unpack_dump,
    validate_dram_window,
    verify_matching_live_fdt_pair,
)


def _node(name: str, props: dict[str, bytes] | None = None,
          children: list[dict] | None = None) -> dict:
    return {"name": name, "props": props or {}, "children": children or []}


def _fdt(root: dict, memreserve: list[tuple[int, int]] | None = None) -> bytes:
    strings = bytearray()
    offsets: dict[str, int] = {}
    structure = bytearray()

    def prop_offset(key: str) -> int:
        if key not in offsets:
            offsets[key] = len(strings)
            strings.extend(key.encode() + b"\0")
        return offsets[key]

    def emit(entry: dict) -> None:
        structure.extend(struct.pack(">I", 1))
        structure.extend(entry["name"].encode() + b"\0")
        structure.extend(bytes(-len(structure) % 4))
        for key, value in entry["props"].items():
            structure.extend(struct.pack(">III", 3, len(value), prop_offset(key)))
            structure.extend(value)
            structure.extend(bytes(-len(structure) % 4))
        for child in entry["children"]:
            emit(child)
        structure.extend(struct.pack(">I", 2))

    emit(root)
    structure.extend(struct.pack(">I", 9))
    reserve = bytearray()
    for base, size in memreserve or []:
        reserve.extend(struct.pack(">QQ", base, size))
    reserve.extend(struct.pack(">QQ", 0, 0))
    off_struct = 40 + len(reserve)
    off_strings = off_struct + len(structure)
    total = off_strings + len(strings)
    header = struct.pack(">10I", 0xD00DFEED, total, off_struct, off_strings, 40,
                         17, 16, 0, len(strings), len(structure))
    return header + bytes(reserve) + bytes(structure) + bytes(strings)


def _sample_fdt(*, malformed_reg: bool = False, duplicate_cpu: bool = False, missing_cpu_reg: bool = False, invalid_dynamic_alignment: bool = False, dynamic_also_reg: bool = False) -> bytes:
    cells = lambda *values: struct.pack(f">{len(values)}I", *values)
    memory0 = _node("memory@80000000", {
        "device_type": b"memory\0",
        "reg": b"bad-reg" if malformed_reg else cells(0, 0x80000000, 0, 0x40000000),
    })
    memory1 = _node("memory@880000000", {
        "device_type": b"memory\0",
        "reg": cells(0x8, 0x80000000, 0, 0x2FB00000),
    })
    reserved = _node("reserved-memory", {
        "#address-cells": cells(2),
        "#size-cells": cells(2),
        "ranges": b"",
    }, [
        _node("ramoops@a2000000", {
            "reg": cells(0, 0xA2000000, 0, 0x00400000),
            "no-map": b"",
        }),
        _node("disabled@d0000000", {
            "reg": cells(0, 0xD0000000, 0, 0x10000),
            "status": b"disabled\0",
        }),
        _node("dynamic-pool", {
            **({"reg": cells(0, 0x92000000, 0, 0x02000000)} if dynamic_also_reg else {}),
            "size": cells(0, 0x02000000),
            "alignment": cells(0, 0x100000 if not invalid_dynamic_alignment else 0x180000),
            "alloc-ranges": cells(0, 0x90000000, 0, 0x10000000),
            "no-map": b"",
        }),
    ])
    cpu0_props = {
        "device_type": b"cpu\0",
        "compatible": b"arm,cortex-a520\0",
        "reg": cells(0, 0),
    }
    cpu1_props = {
        "device_type": b"cpu\0",
        "compatible": b"arm,cortex-a520\0",
        "reg": cells(0, 0x100),
    }
    cpu2_props = {
        "device_type": b"cpu\0",
        "compatible": b"arm,cortex-a720\0",
        "reg": cells(0, 0x100 if duplicate_cpu else 0x200),
    }
    if missing_cpu_reg:
        cpu2_props.pop("reg")
    cpus = _node("cpus", {
        "#address-cells": cells(2),
        "#size-cells": cells(0),
        "timebase-frequency": cells(19_200_000),
    }, [
        _node("cpu@0", cpu0_props),
        _node("cpu@100", cpu1_props),
        _node("cpu@200", cpu2_props),
    ])
    timer = _node("timer", {
        "compatible": b"arm,armv8-timer\0",
        "clock-frequency": cells(24_000_000),
    })
    root = _node("", {
        "#address-cells": cells(2),
        "#size-cells": cells(2),
    }, [memory0, memory1, reserved, cpus, timer])
    return _fdt(root)


class FdtDumpTests(unittest.TestCase):
    def test_round_trip_preserves_raw_fdt_and_extracts_banks(self) -> None:
        raw = _sample_fdt()
        report = parse_dump(pack_dump(raw))
        self.assertEqual(report["fdt_bytes"], len(raw))
        self.assertEqual(report["fdt_sha256"], __import__("hashlib").sha256(raw).hexdigest())
        self.assertEqual(len(report["memory_banks"]), 2)
        self.assertEqual(report["memory_banks"][0]["base"], "0x80000000")
        self.assertEqual(report["memory_banks"][1]["base"], "0x880000000")
        self.assertEqual(len(report["reserved_memory"]), 1)
        self.assertEqual(report["reserved_memory"][0]["base"], "0xa2000000")
        self.assertEqual(len(report["dynamic_reserved_memory"]), 1)
        dynamic = report["dynamic_reserved_memory"][0]
        self.assertEqual(dynamic["node"], "dynamic-pool")
        self.assertEqual(dynamic["size"], "0x2000000")
        self.assertEqual(dynamic["alignment"], "0x100000")
        self.assertEqual(dynamic["alloc_ranges"][0]["base"], "0x90000000")
        self.assertFalse(dynamic["resolved"])
        self.assertTrue(dynamic["no_map"])
        topology = report["cpu_topology"]
        self.assertTrue(topology["topology_valid"], topology["warnings"])
        self.assertEqual(topology["enabled_cpu_count"], 3)
        self.assertEqual([cpu["mpidr_affinity"] for cpu in topology["cpus"]],
                         ["0x0", "0x100", "0x200"])
        self.assertTrue(all(cpu["cluster_type"] is None for cpu in topology["cpus"]))
        timebase = report["timebase"]
        self.assertEqual(
            [(item["property"], item["value_hz"]) for item in timebase["sources"]],
            [("timebase-frequency", 19_200_000), ("clock-frequency", 24_000_000)],
        )
        self.assertFalse(timebase["cntfrq_el0"]["available_in_fdt"])

    def test_duplicate_cpu_mpidr_is_reported_not_normalized(self) -> None:
        report = parse_dump(pack_dump(_sample_fdt(duplicate_cpu=True)))
        topology = report["cpu_topology"]
        self.assertFalse(topology["topology_valid"])
        self.assertEqual(topology["duplicate_mpidr_affinities"], [
            {"mpidr_affinity": "0x100", "nodes": ["cpu@100", "cpu@200"]}
        ])

    def test_missing_cpu_mpidr_is_reported(self) -> None:
        report = parse_dump(pack_dump(_sample_fdt(missing_cpu_reg=True)))
        topology = report["cpu_topology"]
        self.assertFalse(topology["topology_valid"])
        self.assertFalse(topology["all_enabled_have_mpidr"])
        self.assertTrue(any("missing CPU MPIDR reg" in warning for warning in topology["warnings"]))

    def test_crc_mismatch_is_rejected(self) -> None:
        dump = bytearray(pack_dump(_sample_fdt()))
        dump[-1] ^= 1
        with self.assertRaisesRegex(FdtDumpError, "CRC32 mismatch"):
            parse_dump(bytes(dump))

    def test_sha256_mismatch_is_rejected(self) -> None:
        dump = bytearray(pack_dump(_sample_fdt()))
        dump[24] ^= 1
        with self.assertRaisesRegex(FdtDumpError, "SHA-256 mismatch"):
            parse_dump(bytes(dump))

    def test_truncated_envelope_is_rejected(self) -> None:
        dump = pack_dump(_sample_fdt())[:-1]
        with self.assertRaisesRegex(FdtDumpError, "length mismatch"):
            parse_dump(dump)

    def test_unknown_dump_version_is_rejected(self) -> None:
        dump = bytearray(pack_dump(_sample_fdt()))
        struct.pack_into("<H", dump, 8, 2)
        with self.assertRaisesRegex(FdtDumpError, "unsupported dump version"):
            parse_dump(bytes(dump))

    def test_malformed_memory_reg_is_rejected(self) -> None:
        with self.assertRaisesRegex(FdtDumpError, "reg length"):
            parse_dump(pack_dump(_sample_fdt(malformed_reg=True)))

    def test_invalid_dynamic_reserved_memory_alignment_is_rejected(self) -> None:
        with self.assertRaisesRegex(FdtDumpError, "alignment must be a non-zero power of two"):
            parse_dump(pack_dump(_sample_fdt(invalid_dynamic_alignment=True)))

    def test_reserved_memory_reg_and_size_are_mutually_exclusive(self) -> None:
        with self.assertRaisesRegex(FdtDumpError, "must not contain both reg and size"):
            parse_dump(pack_dump(_sample_fdt(dynamic_also_reg=True)))

    def test_768_gib_placeholder_is_rejected(self) -> None:
        with self.assertRaisesRegex(FdtDumpError, "768 GiB placeholder"):
            validate_dram_window(0x80000000, 0xC000000000)

    def test_invalid_span_is_rejected(self) -> None:
        with self.assertRaisesRegex(FdtDumpError, "invalid DRAM span"):
            validate_dram_window(0x80000000, 0)
        with self.assertRaisesRegex(FdtDumpError, "invalid DRAM span"):
            validate_dram_window(0xFFFFFFFFFFFFFFF0, 0x100)

    def test_provisional_but_non_placeholder_span_is_not_reclassified(self) -> None:
        validate_dram_window(0x8C0000000, 0x140000000)

    def test_cli_wraps_raw_fdt_without_modifying_payload(self) -> None:
        raw = _sample_fdt()
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "live-fdt.raw.dtb"
            output = Path(directory) / "live-fdt.y7fdt"
            source.write_bytes(raw)
            with contextlib.redirect_stdout(io.StringIO()):
                status = main(["--input", str(source), "--wrap-raw", "--output", str(output)])
            self.assertEqual(status, 0)
            self.assertEqual(unpack_dump(output.read_bytes()), raw)

    def test_768_gib_memory_bank_inside_fdt_is_rejected(self) -> None:
        cells = lambda *values: struct.pack(f">{len(values)}I", *values)
        root = _node("", {"#address-cells": cells(2), "#size-cells": cells(2)}, [
            _node("memory@80000000", {
                "device_type": b"memory\0",
                "reg": cells(0, 0x80000000, 0xC0, 0),
            }),
        ])
        with self.assertRaisesRegex(FdtDumpError, "768 GiB placeholder"):
            parse_dump(pack_dump(_fdt(root)))

    def test_overlapping_memory_banks_are_rejected(self) -> None:
        cells = lambda *values: struct.pack(f">{len(values)}I", *values)
        root = _node("", {"#address-cells": cells(2), "#size-cells": cells(2)}, [
            _node("memory@80000000", {
                "device_type": b"memory\0",
                "reg": cells(0, 0x80000000, 0, 0x40000000),
            }),
            _node("memory@a0000000", {
                "device_type": b"memory\0",
                "reg": cells(0, 0xA0000000, 0, 0x40000000),
            }),
        ])
        with self.assertRaisesRegex(FdtDumpError, "overlapping memory banks"):
            parse_dump(pack_dump(_fdt(root)))

    def test_non_contiguous_memory_layout_and_memreserve_are_reported(self) -> None:
        raw = _fdt(
            _node("", {"#address-cells": struct.pack(">I", 2), "#size-cells": struct.pack(">I", 2)}, [
                _node("memory@80000000", {
                    "device_type": b"memory\0",
                    "reg": struct.pack(">4I", 0, 0x80000000, 0, 0x40000000),
                }),
                _node("memory@880000000", {
                    "device_type": b"memory\0",
                    "reg": struct.pack(">4I", 0x8, 0x80000000, 0, 0x2FB00000),
                }),
            ]),
            memreserve=[(0x80000000, 0x10000)],
        )
        report = parse_dump(pack_dump(raw))
        self.assertEqual(len(report["memreserve"]), 1)
        self.assertEqual(report["memreserve"][0]["base"], "0x80000000")
        layout = report["memory_layout"]
        self.assertEqual(layout["bank_count"], 2)
        self.assertFalse(layout["contiguous"])
        self.assertEqual(layout["gaps"], [{
            "base": "0xc0000000",
            "size": "0x7c0000000",
            "end_exclusive": "0x880000000",
        }])

    def test_overlapping_reserved_memory_is_rejected(self) -> None:
        cells = lambda *values: struct.pack(f">{len(values)}I", *values)
        root = _node("", {"#address-cells": cells(2), "#size-cells": cells(2)}, [
            _node("memory@80000000", {
                "device_type": b"memory\0",
                "reg": cells(0, 0x80000000, 0, 0x40000000),
            }),
            _node("reserved-memory", {"#address-cells": cells(2), "#size-cells": cells(2), "ranges": b""}, [
                _node("rsv1@a2000000", {"reg": cells(0, 0xA2000000, 0, 0x00400000)}),
                _node("rsv2@a2100000", {"reg": cells(0, 0xA2100000, 0, 0x00100000)}),
            ]),
        ])
        with self.assertRaisesRegex(FdtDumpError, "overlapping static reserved-memory"):
            parse_dump(pack_dump(_fdt(root)))

    def test_matching_and_mismatched_paired_live_fdt_captures(self) -> None:
        raw_a = _sample_fdt()
        raw_b = _sample_fdt(duplicate_cpu=True)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cap1 = root / "cap1.y7fdt"
            cap2 = root / "cap2.y7fdt"
            cap_diff = root / "cap_diff.y7fdt"
            cap1.write_bytes(pack_dump(raw_a))
            cap2.write_bytes(pack_dump(raw_a))
            cap_diff.write_bytes(pack_dump(raw_b))
            payload, summary = verify_matching_live_fdt_pair(cap1, cap2)
            self.assertEqual(payload, raw_a)
            self.assertTrue(summary["paired_capture_sha256_match"])
            with self.assertRaisesRegex(FdtDumpError, "do not match"):
                verify_matching_live_fdt_pair(cap1, cap_diff)

    def test_pstore_binary_dump_rs_recovery_with_noise(self) -> None:
        cc = shutil.which("cc")
        self.assertIsNotNone(cc, "cc is required for C/Python Y7FDTBIN roundtrip test")
        hdr_dir = (
            Path(__file__).resolve().parent.parent
            / "port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Drivers/Tb321fuRamoopsDxe"
        )
        raw_fdt = _sample_fdt()
        # Pad raw_fdt slightly with a realistic big property so compression spans multiple RS blocks
        big_root = _node("", {"#address-cells": struct.pack(">I", 2), "#size-cells": struct.pack(">I", 2)}, [
            _node("chosen", {"linux,initrd-start": struct.pack(">Q", 0x90000000), "blob": b"ABCD1234" * 200}),
            _node("memory@80000000", {"device_type": b"memory\0", "reg": struct.pack(">4I", 0, 0x80000000, 0, 0x40000000)}),
            _node("cpus", {"#address-cells": struct.pack(">I", 1), "#size-cells": struct.pack(">I", 0)}, [
                _node("cpu@0", {"device_type": b"cpu\0", "reg": struct.pack(">I", 0), "clock-frequency": struct.pack(">I", 19200000)}),
            ]),
        ])
        raw_fdt = _fdt(big_root)
        c_src = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define Y7FDT_ENABLE_V1 1
#include "LiveFdtRamoops.h"
int main(int argc, char **argv) {
  FILE *fi = fopen(argv[1], "rb");
  fseek(fi, 0, SEEK_END);
  long flen = ftell(fi);
  fseek(fi, 0, SEEK_SET);
  uint8_t *fdt = malloc((size_t)flen);
  if (fread(fdt, 1, (size_t)flen, fi) != (size_t)flen) return 2;
  fclose(fi);
  uint8_t *ring = calloc(1, 0x200000U);
  uint8_t *comp = malloc((size_t)flen + (size_t)flen / 4U + 64U);
  uint32_t *hash = malloc(4096U * sizeof(uint32_t));
  Y7FDT_RS_CTX *rs = malloc(sizeof(Y7FDT_RS_CTX));
  Y7FdtRsInit(rs);
  const char *banner = "LIVEFDT: exact snapshot captured\n";
  Y7FdtRingAppend(ring, (const uint8_t *)banner, strlen(banner));
  int rc = Y7FdtWriteDumpToRing(ring, fdt, (size_t)flen, 19200000ULL, comp, (size_t)flen + (size_t)flen / 4U + 64U, hash, rs);
  if (rc <= 0) return 3;
  uint32_t size = ((uint32_t *)ring)[2];
  FILE *fo = fopen(argv[2], "wb");
  fwrite(ring + 12U, 1, size, fo);
  fclose(fo);
  free(rs); free(hash); free(comp); free(ring); free(fdt);
  return 0;
}
"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fdt_path = root / "in.dtb"
            ring_path = root / "pstore.raw"
            harness_c = root / "emit.c"
            harness_bin = root / "emit"
            out_y7fdt = root / "recovered.y7fdt"
            cntfrq_json = root / "cntfrq.json"
            fdt_path.write_bytes(raw_fdt)
            harness_c.write_text(c_src, encoding="utf-8")
            subprocess.run(
                [cc, "-std=c11", "-O2", "-I", str(hdr_dir), str(harness_c), "-o", str(harness_bin)],
                check=True,
            )
            subprocess.run([str(harness_bin), str(fdt_path), str(ring_path)], check=True)
            clean_pstore = ring_path.read_bytes()

            # Inject 4% byte bit-flips across headers and every RS block copy
            rng = random.Random(20261223)
            noisy = bytearray(clean_pstore)
            banner_end = noisy.find(b"Y7FDTBIN")
            self.assertGreater(banner_end, 0)
            for idx in range(banner_end, len(noisy)):
                if rng.random() < 0.04:
                    noisy[idx] ^= 1 << rng.randrange(8)
            noisy_path = root / "noisy.raw"
            noisy_path.write_bytes(bytes(noisy))

            recovered, summary = recover_live_fdt_from_pstore(bytes(noisy))
            self.assertEqual(recovered, raw_fdt)
            self.assertEqual(summary["recovery"]["cntfrq_el0_hz"], 19200000)
            self.assertGreater(summary["recovery"]["rs_errors_corrected"], 0)
            self.assertTrue(summary["recovery"]["sha256_verified"])

            with contextlib.redirect_stdout(io.StringIO()):
                rc = main([
                    "--recover-pstore", str(noisy_path),
                    "--output", str(out_y7fdt),
                    "--cntfrq-out", str(cntfrq_json),
                ])
            self.assertEqual(rc, 0)
            self.assertEqual(unpack_dump(out_y7fdt.read_bytes()), raw_fdt)
            self.assertIn("19200000", cntfrq_json.read_text(encoding="utf-8"))

            # Verify truncated payload and uncorrectable RS corruption both fail closed
            with self.assertRaisesRegex(FdtDumpError, "truncated Y7FDTBIN payload"):
                recover_live_fdt_from_pstore(clean_pstore[:-200])
            fatal = bytearray(clean_pstore)
            p_start = banner_end + 16 * 64
            blk_stride = len(clean_pstore) - p_start - 16 * 8
            copy_stride = blk_stride // 3
            for c_idx in range(3):
                off0 = p_start + c_idx * copy_stride
                for k in range(50):
                    fatal[off0 + k] ^= 0xFF
            with self.assertRaisesRegex(FdtDumpError, "RS uncorrectable|RS post-decode|Chien"):
                recover_live_fdt_from_pstore(bytes(fatal))

    def test_pstore_binary_v2_lzma_golay_rs_with_asymmetric_noise(self) -> None:
        cc = shutil.which("cc")
        self.assertIsNotNone(cc)
        hdr_dir = (
            Path(__file__).resolve().parent.parent
            / "port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Drivers/Tb321fuRamoopsDxe"
        )
        # Create ~32 KB multi-bank FDT so LZMA1 + RS + Golay exercises multiple groups
        big_root = _node("", {"#address-cells": struct.pack(">I", 2), "#size-cells": struct.pack(">I", 2)}, [
            _node("chosen", {
                "linux,initrd-start": struct.pack(">Q", 0x90000000),
                "blob": b"Y700-TB321FU-LIVEFDT-" * 1400,
            }),
            _node("memory@80000000", {"device_type": b"memory\0", "reg": struct.pack(">4I", 0, 0x80000000, 0, 0x40000000)}),
            _node("cpus", {"#address-cells": struct.pack(">I", 1), "#size-cells": struct.pack(">I", 0)}, [
                _node("cpu@0", {"device_type": b"cpu\0", "reg": struct.pack(">I", 0), "clock-frequency": struct.pack(">I", 19200000)}),
            ]),
        ])
        raw_fdt = _fdt(big_root)
        c_src = r"""
#include <stdio.h>
#include <stdlib.h>
#include "LiveFdtRamoops.h"
int main(int argc, char **argv) {
  (void)argc;
  FILE *fi = fopen(argv[1], "rb");
  fseek(fi, 0, SEEK_END);
  long flen = ftell(fi);
  fseek(fi, 0, SEEK_SET);
  uint8_t *fdt = malloc((size_t)flen);
  if (fread(fdt, 1, (size_t)flen, fi) != (size_t)flen) return 2;
  fclose(fi);
  uint8_t *ring = calloc(1, 0x200000U);
  size_t cap = (size_t)flen + 65536U;
  uint8_t *comp = malloc(cap);
  Y7FDT_LZMA_WORK *w = malloc(sizeof(Y7FDT_LZMA_WORK));
  Y7FDT_RS_CTX *rs = malloc(sizeof(Y7FDT_RS_CTX));
  int rk = Y7FdtWriteDumpToRingV2(ring, fdt, (size_t)flen, 19200000ULL, comp, cap, w, rs, 1U);
  if (rk <= 0) return 3;
  uint32_t size = ((uint32_t *)ring)[2];
  FILE *fo = fopen(argv[2], "wb");
  fwrite(ring + 12U, 1, size, fo);
  fclose(fo);
  free(rs); free(w); free(comp); free(ring); free(fdt);
  return 0;
}
"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fdt_path = root / "in.dtb"
            ring_path = root / "pstore.raw"
            harness_c = root / "emit_v2.c"
            harness_bin = root / "emit_v2"
            fdt_path.write_bytes(raw_fdt)
            harness_c.write_text(c_src, encoding="utf-8")
            subprocess.run(
                [
                    cc, "-std=c11", "-O2", "-fsanitize=address,undefined",
                    "-fno-omit-frame-pointer", "-I", str(hdr_dir),
                    str(harness_c), "-o", str(harness_bin),
                ],
                check=True,
            )
            subprocess.run([str(harness_bin), str(fdt_path), str(ring_path)], check=True)
            clean_pstore = ring_path.read_bytes()

            # Inject measured HA25G8YB asymmetric DRAM decay (1->0: 9.0%, 0->1: 1.1%) across ALL bytes!
            rng = random.Random(20261224)
            noisy = bytearray(clean_pstore)
            for idx in range(len(noisy)):
                val = noisy[idx]
                for bit in range(8):
                    m = 1 << bit
                    if (val & m) and rng.random() < 0.090:
                        val &= ~m
                    elif not (val & m) and rng.random() < 0.011:
                        val |= m
                noisy[idx] = val

            recovered, summary = recover_live_fdt_from_pstore(bytes(noisy))
            self.assertEqual(recovered, raw_fdt)
            self.assertEqual(summary["recovery"]["source_format"], "Y7FDTBIN v2")
            self.assertEqual(summary["recovery"]["cntfrq_el0_hz"], 19200000)
            self.assertGreater(summary["recovery"]["golay_bit_fixes"], 0)
            self.assertTrue(summary["recovery"]["sha256_verified"])

    def test_zero_size_abl_placeholder_slots_are_skipped_safely(self) -> None:
        cells = lambda *values: struct.pack(f">{len(values)}I", *values)
        raw = _fdt(_node("", {"#address-cells": cells(2), "#size-cells": cells(2)}, [
            _node("memory", {
                "device_type": b"memory\0",
                "reg": cells(0, 0x816E0000, 0, 0x320000, 0, 0xD8800000, 0, 0),
            }),
            _node("reserved-memory", {"#address-cells": cells(2), "#size-cells": cells(2)}, [
                _node("demura_region_0", {"reg": cells(0, 0, 0, 0)}),
                _node("ramoops@a2000000", {"reg": cells(0, 0xA2000000, 0, 0x400000)}),
            ]),
        ]))
        report = parse_dump(pack_dump(raw))
        self.assertEqual(len(report["memory_banks"]), 1)
        self.assertEqual(len(report["reserved_memory"]), 1)


if __name__ == "__main__":
    unittest.main()
