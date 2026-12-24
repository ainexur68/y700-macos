#!/usr/bin/env python3
"""Project a verified TB321FU live-FDT capture and live CNTFRQ_EL0 into a validated Apple Device Tree."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "port" / "tb321fu" / "tools"
FRAMEWORK_ROOT = (
    ROOT / "upstream" / "UniXNU"
    if (ROOT / "upstream" / "UniXNU" / "scripts" / "unixnu").is_dir()
    else ROOT / "port" / "tb321fu" / ".work" / "UniXNU"
)
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(FRAMEWORK_ROOT / "scripts"))
sys.path.insert(0, str(TOOLS / "verify"))
sys.path.insert(0, str(ROOT / "scripts"))

import fdt_dump  # noqa: E402
from build_vendor_boot_b import fdt_blob, merged_config  # noqa: E402
from check_adt_identity import inspect as inspect_adt_identity  # noqa: E402
from unixnu import devicetree  # noqa: E402
from verify_adt import inspect_adt as inspect_verify_adt  # noqa: E402


class ProjectionError(ValueError):
    """Fail-closed live-FDT to ADT projection error."""


def coalesce_adjacent_banks(memory_banks: list[dict[str, Any]]) -> list[tuple[int, int]]:
    """Merge ONLY strictly zero-gap adjacent DRAM banks (never coalesce across holes)."""
    if not memory_banks:
        raise ProjectionError("live-FDT contains no enabled non-zero memory banks")
    ordered = sorted(
        ((int(item["base"], 16), int(item["size"], 16)) for item in memory_banks),
        key=lambda span: span[0],
    )
    merged: list[tuple[int, int]] = []
    for base, size in ordered:
        fdt_dump.validate_dram_window(base, size)
        if merged and merged[-1][0] + merged[-1][1] == base:
            prev_base, prev_size = merged[-1]
            merged[-1] = (prev_base, prev_size + size)
        elif merged and merged[-1][0] + merged[-1][1] > base:
            raise ProjectionError(
                f"overlapping live memory banks: 0x{merged[-1][0]:x}+0x{merged[-1][1]:x} and 0x{base:x}+0x{size:x}"
            )
        else:
            merged.append((base, size))
    return merged


def select_high_contiguous_dram_window(
    summary: dict[str, Any],
    *,
    min_window_bytes: int,
) -> tuple[int, int, list[tuple[int, int]]]:
    """Select the high-memory zero-gap contiguous DRAM span housing DarwinBoot's window."""
    coalesced = coalesce_adjacent_banks(summary["memory_banks"])
    reserved_spans = [
        (int(item["base"], 16), int(item["end_exclusive"], 16), item["node"])
        for item in summary.get("reserved_memory", [])
    ]
    reserved_spans.extend(
        (int(item["base"], 16), int(item["base"], 16) + int(item["size"], 16), "memreserve")
        for item in summary.get("memreserve", [])
    )
    high_clean: list[tuple[int, int]] = []
    for base, size in coalesced:
        end = base + size
        if base < 0x800000000 or size < min_window_bytes:
            continue
        conflicts = [
            f"{name}@0x{rbase:x}..0x{rend:x}"
            for rbase, rend, name in reserved_spans
            if rbase < end and base < rend
        ]
        if conflicts:
            raise ProjectionError(
                f"candidate high DRAM 0x{base:x}+0x{size:x} overlaps reserved ranges: {', '.join(conflicts)}"
            )
        high_clean.append((base, size))
    if not high_clean:
        raise ProjectionError(
            f"no contiguous high-DRAM (>=0x800000000) window >= 0x{min_window_bytes:x} found in live-FDT"
        )
    high_clean.sort(key=lambda item: (item[1], item[0]), reverse=True)
    dram_base, dram_size = high_clean[0]
    fdt_dump.validate_dram_window(dram_base, dram_size)
    return dram_base, dram_size, coalesced


def _extract_gicv3_from_live_fdt(raw_fdt: bytes) -> tuple[list[tuple[int, int]], int]:
    """Extract real physical GICv3 distributor/redistributor MMIO spans and stride from live FDT."""
    root = fdt_dump.parse_fdt(raw_fdt)
    soc = next((child for child in root.children if child.name == "soc"), None)
    if soc is None:
        raise ProjectionError("live-FDT missing /soc node")
    gic = next(
        (
            child
            for child in soc.children
            if b"arm,gic-v3" in child.props.get("compatible", b"").split(b"\0")
        ),
        None,
    )
    if gic is None:
        raise ProjectionError("live-FDT /soc missing arm,gic-v3 interrupt controller")
    reg_raw = gic.props.get("reg")
    if reg_raw is None:
        raise ProjectionError("live-FDT GICv3 node missing reg property")
    ac = struct.unpack(">I", soc.props.get("#address-cells", struct.pack(">I", 2)))[0]
    sc = struct.unpack(">I", soc.props.get("#size-cells", struct.pack(">I", 2)))[0]
    width = (ac + sc) * 4
    if width == 0 or len(reg_raw) < 2 * width or len(reg_raw) % width != 0:
        raise ProjectionError(f"unexpected GICv3 reg byte length {len(reg_raw)} (ac={ac}, sc={sc})")
    ranges: list[tuple[int, int]] = []
    for off in range(0, 2 * width, width):
        cells = struct.unpack_from(f">{ac + sc}I", reg_raw, off)
        addr = 0
        for c in cells[:ac]:
            addr = (addr << 32) | c
        size = 0
        for c in cells[ac:]:
            size = (size << 32) | c
        ranges.append((addr, size))
    stride_raw = gic.props.get("redistributor-stride")
    if stride_raw is None or len(stride_raw) not in (4, 8):
        raise ProjectionError("live-FDT GICv3 node missing valid redistributor-stride")
    stride = (
        struct.unpack(">Q", stride_raw)[0]
        if len(stride_raw) == 8
        else struct.unpack(">I", stride_raw)[0]
    )
    return ranges, stride


def _extract_cpu_nodes(raw_fdt: bytes, summary: dict[str, Any]) -> list[dict[str, Any]]:
    topology = summary["cpu_topology"]
    if not topology["topology_valid"]:
        raise ProjectionError(
            "live-FDT CPU topology failed validation: " + "; ".join(topology["warnings"])
        )
    root = fdt_dump.parse_fdt(raw_fdt)
    cpus_node = next((child for child in root.children if child.name == "cpus"), None)
    if cpus_node is None:
        raise ProjectionError("live-FDT missing /cpus")

    capacities: dict[str, int] = {}
    raw_cpus: list[tuple[str, int, str]] = []
    for child in cpus_node.children:
        if child.props.get("device_type", b"").rstrip(b"\0") != b"cpu":
            continue
        status = child.props.get("status", b"okay").rstrip(b"\0")
        if status in (b"disabled", b"fail"):
            continue
        cap_raw = child.props.get("capacity-dmips-mhz")
        if cap_raw is None or len(cap_raw) != 4:
            raise ProjectionError(f"/cpus/{child.name} missing 32-bit capacity-dmips-mhz")
        capacities[child.name] = struct.unpack(">I", cap_raw)[0]

    unique_caps = sorted(set(capacities.values()))
    if len(unique_caps) < 2:
        raise ProjectionError(
            f"live-FDT CPU capacity classes {unique_caps} cannot distinguish E vs P cores"
        )
    min_cap = unique_caps[0]

    for cpu in topology["cpus"]:
        if not cpu["enabled"]:
            continue
        node_name = cpu["node"]
        aff = int(cpu["mpidr_affinity"], 16)
        if aff > 0xFFFFFFFF:
            raise ProjectionError(f"/cpus/{node_name} affinity {aff:#x} exceeds u32")
        cluster_type = "E" if capacities[node_name] == min_cap else "P"
        compat = cpu["compatible"][0] if cpu["compatible"] else "arm,arm-v8"
        raw_cpus.append((node_name, aff, f"{cluster_type}:{compat}"))

    return [
        {
            "name": f"cpu@{aff:x}",
            "props": {
                "device_type": "cpu",
                "compatible": compat_info.split(":", 1)[1],
                "reg": [0, aff],
                "unixnu,cluster-type": compat_info.split(":", 1)[0],
            },
        }
        for _node_name, aff, compat_info in raw_cpus
    ]


def build_projected_adt(
    *,
    live_fdt_path: Path,
    cntfrq_hz: int,
    board_path: Path,
    unique_chip_id: str | None = "0xa85f1ebf",
) -> tuple[bytes, dict[str, Any]]:
    raw_fdt, summary = fdt_dump.load_live_fdt_capture(live_fdt_path)
    if cntfrq_hz <= 0 or cntfrq_hz > 0xFFFFFFFF:
        raise ProjectionError(f"invalid measured CNTFRQ_EL0: {cntfrq_hz}")
    board = merged_config(board_path)
    min_window = int(str(board["payload"]["adt"]["owned_memory_size"]), 0)
    dram_base, dram_size, coalesced = select_high_contiguous_dram_window(
        summary, min_window_bytes=min_window
    )
    gic_ranges, gic_stride = _extract_gicv3_from_live_fdt(raw_fdt)
    cpu_children = _extract_cpu_nodes(raw_fdt, summary)

    dtb_bytes = fdt_blob({
        "name": "",
        "props": {
            "model": "Qualcomm Technologies, Inc. Kirby QRD (projected live-FDT)",
            "compatible": b"qcom,kirby-qrd\0qcom,kirby\0",
            "#address-cells": 2,
            "#size-cells": 2,
        },
        "children": [
            {
                "name": f"memory@{dram_base:x}",
                "props": {
                    "device_type": "memory",
                    "reg": [
                        dram_base >> 32,
                        dram_base & 0xFFFFFFFF,
                        dram_size >> 32,
                        dram_size & 0xFFFFFFFF,
                    ],
                },
            },
            {
                "name": "cpus",
                "props": {
                    "#address-cells": 2,
                    "#size-cells": 0,
                    "timebase-frequency": cntfrq_hz,
                },
                "children": cpu_children,
            },
            {
                "name": "psci",
                "props": {
                    "compatible": "arm,psci-1.0",
                    "method": "smc",
                },
            },
            {
                "name": "soc",
                "props": {
                    "#address-cells": 2,
                    "#size-cells": 2,
                    "ranges": b"",
                },
                "children": [
                    {
                        "name": f"interrupt-controller@{gic_ranges[0][0]:x}",
                        "props": {
                            "unixnu,adt-name": "intc",
                            "compatible": "arm,gic-v3",
                            "#interrupt-cells": 3,
                            "interrupt-controller": b"",
                            "redistributor-stride": [gic_stride >> 32, gic_stride & 0xFFFFFFFF],
                            "reg": [
                                gic_ranges[0][0] >> 32, gic_ranges[0][0] & 0xFFFFFFFF,
                                gic_ranges[0][1] >> 32, gic_ranges[0][1] & 0xFFFFFFFF,
                                gic_ranges[1][0] >> 32, gic_ranges[1][0] & 0xFFFFFFFF,
                                gic_ranges[1][1] >> 32, gic_ranges[1][1] & 0xFFFFFFFF,
                            ],
                        },
                    },
                ],
            },
        ],
    })

    with tempfile.TemporaryDirectory(prefix="tb321fu-proj-adt-") as td:
        dtb_file = Path(td) / "projected-live.dtb"
        dtb_file.write_bytes(dtb_bytes)
        adt = devicetree.generate(dtb_file, board, unique_chip_id=unique_chip_id, data=True)

    expected_model = board["adt"]["root"]["string"]["model"]
    identity = inspect_adt_identity(adt, expected_model)
    id_fails = [item["check"] for item in identity["findings"] if item["result"] == "FAIL"]
    if id_fails:
        raise ProjectionError("ADT identity verification failed: " + ", ".join(id_fails))

    payload_adt = board["payload"]["adt"]
    outside_reserved = []
    for item in payload_adt.get("owned_memory_outside_reserved", []):
        base, _, size = str(item).partition(":")
        outside_reserved.append((int(base, 0), int(size, 0)))
    expected_memory_contract = {
        "dram_base": dram_base,
        "dram_size": dram_size,
        "darwinboot_memory_size": min_window,
        "excluded_ranges_slots": int(str(payload_adt["owned_memory_excluded_ranges"]), 0),
        "outside_ranges_slots": int(str(payload_adt["owned_memory_outside_ranges"]), 0),
        "outside_reserved": outside_reserved,
        "packed_data_ramdisk": bool(payload_adt.get("packed_data_ramdisk", False)),
    }
    gic_report = inspect_verify_adt(
        adt,
        require_model=expected_model,
        require_compatible="K114cAP",
        expected_memory_contract=expected_memory_contract,
    )
    if not gic_report["passed"]:
        raise ProjectionError("verify_adt failed: " + "; ".join(gic_report["failures"]))

    report = {
        "schema_version": 1,
        "source_live_fdt": str(live_fdt_path),
        "live_fdt_sha256": summary["fdt_sha256"],
        "live_fdt_bytes": summary["fdt_bytes"],
        "cntfrq_el0_hz": cntfrq_hz,
        "raw_bank_count": len(summary["memory_banks"]),
        "coalesced_contiguous_spans": [
            {"base": f"0x{b:x}", "size": f"0x{s:x}", "end_exclusive": f"0x{b+s:x}"}
            for b, s in coalesced
        ],
        "projected_dram_window": {
            "dram_base": f"0x{dram_base:x}",
            "dram_size": f"0x{dram_size:x}",
            "end_exclusive": f"0x{dram_base + dram_size:x}",
            "darwinboot_memory_size": f"0x{min_window:x}",
        },
        "projected_gicv3": {
            "distributor": {"base": f"0x{gic_ranges[0][0]:x}", "size": f"0x{gic_ranges[0][1]:x}"},
            "redistributors": {"base": f"0x{gic_ranges[1][0]:x}", "size": f"0x{gic_ranges[1][1]:x}"},
            "redistributor_stride": f"0x{gic_stride:x}",
        },
        "projected_adt_bytes": len(adt),
        "projected_adt_sha256": hashlib.sha256(adt).hexdigest(),
        "verify_adt": gic_report,
    }
    return adt, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-fdt", required=True, type=Path, help="Y7FDTDMP v1 live-FDT capture")
    parser.add_argument("--cntfrq-json", required=True, type=Path, help="Measured CNTFRQ_EL0 JSON (--cntfrq-out)")
    parser.add_argument("--board", type=Path, default=ROOT / "port/tb321fu/board.toml")
    parser.add_argument("--unique-chip-id", default="0xa85f1ebf")
    parser.add_argument("--output", required=True, type=Path, help="Output ADT file path")
    parser.add_argument("--report-out", type=Path, help="Optional JSON projection provenance report")
    args = parser.parse_args(argv)
    try:
        cntfrq_meta = json.loads(args.cntfrq_json.read_text(encoding="utf-8"))
        cntfrq_hz = int(cntfrq_meta["cntfrq_el0_hz"])
        if "fdt_sha256" in cntfrq_meta:
            _raw, summary = fdt_dump.load_live_fdt_capture(args.live_fdt)
            if cntfrq_meta["fdt_sha256"] != summary["fdt_sha256"]:
                raise ProjectionError(
                    f"CNTFRQ JSON fdt_sha256 {cntfrq_meta['fdt_sha256']} != live-FDT {summary['fdt_sha256']}"
                )
        adt, report = build_projected_adt(
            live_fdt_path=args.live_fdt,
            cntfrq_hz=cntfrq_hz,
            board_path=args.board,
            unique_chip_id=args.unique_chip_id,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(adt)
        if args.report_out:
            args.report_out.parent.mkdir(parents=True, exist_ok=True)
            args.report_out.write_text(
                json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    except (OSError, KeyError, ValueError, fdt_dump.FdtDumpError, devicetree.Error) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
