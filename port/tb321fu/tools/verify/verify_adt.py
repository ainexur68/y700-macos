#!/usr/bin/env python3
"""L0 ADT identity, CPU MPIDR uniqueness, and /arm-io/intc verifier for TB321FU.

Enforces all invariants required to prevent pl113-pl122 silent GIC/ADT regressions:
- /arm-io/intc MUST exist directly under /arm-io (root-level /intc is rejected)
- /arm-io/intc MUST declare compatible containing 'arm,gic-v3', plus
  reg, redistributor-stride, #interrupt-cells, and interrupt-controller
- /arm-io/ranges MUST map the SM8650 GIC physical window (0x1700000000)
- /chosen MUST exist and memory window MUST NOT fall back to 0x80000000 (2 GiB)
- Root model/compatible MUST match macOS TB321FU identity (not raw Qualcomm DTS)

Zero hardcoded local paths; zero implicit out/ fallbacks.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path
from typing import Any

REQUIRED_INTC_PROPS = (
    "compatible",
    "reg",
    "redistributor-stride",
    "#interrupt-cells",
    "interrupt-controller",
)
SM8650_ARM_IO_WINDOW_BASE = 0x17000000
FORBIDDEN_2GIB_WINDOW = 0x80000000
FORBIDDEN_768GIB_PLACEHOLDER = 0xC000000000


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_adt(blob: bytes) -> tuple[dict[str, bytes], list[Any]]:
    """Parse a flat Apple Device Tree (ADT) binary blob."""
    cursor = [0]

    def read_node() -> tuple[dict[str, bytes], list[Any]]:
        if cursor[0] + 8 > len(blob):
            raise ValueError(f"ADT truncated at offset {cursor[0]}")
        prop_count, child_count = struct.unpack_from("<II", blob, cursor[0])
        cursor[0] += 8
        props: dict[str, bytes] = {}
        for _ in range(prop_count):
            if cursor[0] + 36 > len(blob):
                raise ValueError(f"ADT property header truncated at offset {cursor[0]}")
            key = blob[cursor[0] : cursor[0] + 32].split(b"\0", 1)[0].decode("latin-1")
            cursor[0] += 32
            (size,) = struct.unpack_from("<I", blob, cursor[0])
            cursor[0] += 4
            if cursor[0] + size > len(blob):
                raise ValueError(f"ADT property '{key}' truncated at offset {cursor[0]}")
            value = blob[cursor[0] : cursor[0] + size]
            cursor[0] += size + (-size % 4)
            props[key] = value
        children = [read_node() for _ in range(child_count)]
        return props, children

    root = read_node()
    if cursor[0] != len(blob):
        raise ValueError(f"ADT trailing bytes: parsed {cursor[0]} of {len(blob)}")
    return root


def node_name(node: tuple[dict[str, bytes], list[Any]]) -> str:
    raw = node[0].get("name", b"")
    return raw.rstrip(b"\0").decode("latin-1", "replace") if raw else "?"


def decode_cstr_list(raw: bytes) -> list[str]:
    return [part for part in raw.decode("latin-1", "replace").split("\0") if part]


def decode_cstr(raw: bytes) -> str:
    return raw.rstrip(b"\0").decode("latin-1", "replace")


def ranges_contains_u64(ranges_raw: bytes, target: int) -> bool:
    """Check whether /arm-io/ranges contains the aligned SM8650 arm-io base."""
    if len(ranges_raw) < 8:
        return False
    for off in range(0, len(ranges_raw) - 7, 8):
        (val,) = struct.unpack_from("<Q", ranges_raw, off)
        if val == target:
            return True
    return False


def inspect_cpu_topology(cpus_node: tuple[dict[str, bytes], list[Any]] | None) -> tuple[dict[str, Any], list[str]]:
    failures: list[str] = []
    if cpus_node is None:
        return {"present": False, "cpu_count": 0, "cpus": [], "duplicates": [],
                "topology_valid": False, "timebase_frequency_hz": None,
                "cntfrq_el0_available_in_adt": False}, [ "missing /cpus node" ]

    cpus_props, cpu_children = cpus_node
    address_raw = cpus_props.get("#address-cells")
    size_raw = cpus_props.get("#size-cells")
    address_cells = None
    if address_raw is not None:
        if len(address_raw) == 4:
            address_cells = struct.unpack("<I", address_raw)[0]
            if address_cells not in (1, 2):
                failures.append(f"/cpus has invalid #address-cells: {address_cells!r}")
                address_cells = None
        else:
            failures.append(f"/cpus has invalid #address-cells byte length {len(address_raw)}")
    if size_raw is not None:
        size_cells = struct.unpack("<I", size_raw)[0] if len(size_raw) == 4 else None
        if size_cells != 0:
            failures.append(f"/cpus #size-cells must be 0 for CPU MPIDR reg, got {size_cells!r}")

    cpus = []
    cpu_timebases: set[int] = set()
    for child in cpu_children:
        props, _ = child
        name = node_name(child)
        device_type = decode_cstr(props.get("device_type", b""))
        if device_type != "cpu" and not name.startswith("cpu"):
            continue
        status = decode_cstr(props.get("status", b"okay\0")) or "okay"
        enabled = status not in ("disabled", "fail")
        reg = props.get("reg", b"")
        mpidr = None
        expected_widths = (address_cells * 4,) if address_cells in (1, 2) else (4, 8)
        if len(reg) in expected_widths:
            mpidr = struct.unpack("<Q" if len(reg) == 8 else "<I", reg)[0]
        else:
            expected_desc = "/".join(str(w) for w in expected_widths)
            failures.append(
                f"/cpus/{name} reg must be {expected_desc} bytes; got {len(reg)}"
            )
        compatible = decode_cstr_list(props.get("compatible", b""))
        if not compatible:
            failures.append(f"/cpus/{name} missing compatible")
        cluster_type = None
        if "cluster-type" in props:
            raw_ct = props["cluster-type"]
            if len(raw_ct) == 4:
                code = struct.unpack("<I", raw_ct)[0]
                if code in (ord("E"), ord("P")):
                    cluster_type = chr(code)
                else:
                    failures.append(f"/cpus/{name} invalid cluster-type 0x{code:x}")
            else:
                failures.append(f"/cpus/{name} cluster-type must be 4 bytes; got {len(raw_ct)}")
        elif "unixnu,cluster-type" in props:
            cluster_type = decode_cstr(props["unixnu,cluster-type"])
            if cluster_type not in ("P", "E"):
                failures.append(f"/cpus/{name} invalid unixnu,cluster-type {cluster_type!r}")
        if "timebase-frequency" in props:
            tb_raw = props["timebase-frequency"]
            if len(tb_raw) == 4:
                cpu_timebases.add(struct.unpack("<I", tb_raw)[0])
            elif len(tb_raw) == 8:
                cpu_timebases.add(struct.unpack("<Q", tb_raw)[0])
            else:
                failures.append(f"/cpus/{name}/timebase-frequency has invalid {len(tb_raw)}-byte value")
        cpus.append({
            "node": name,
            "status": status,
            "enabled": enabled,
            "mpidr_affinity": f"0x{mpidr:x}" if mpidr is not None else None,
            "compatible": compatible,
            "cluster_type": cluster_type,
        })

    if not cpus:
        failures.append("/cpus has no CPU child nodes")
    by_mpidr: dict[int, list[str]] = {}
    for cpu in cpus:
        if cpu["enabled"] and cpu["mpidr_affinity"] is not None:
            value = int(cpu["mpidr_affinity"], 16)
            by_mpidr.setdefault(value, []).append(cpu["node"])
    duplicates = [
        {"mpidr_affinity": f"0x{value:x}", "nodes": names}
        for value, names in sorted(by_mpidr.items()) if len(names) > 1
    ]
    for item in duplicates:
        failures.append(
            f"duplicate enabled CPU MPIDR affinity {item['mpidr_affinity']}: {', '.join(item['nodes'])}"
        )

    timebase_raw = cpus_props.get("timebase-frequency")
    timebase_hz = None
    if timebase_raw is not None:
        if len(timebase_raw) == 4:
            timebase_hz = struct.unpack("<I", timebase_raw)[0]
        elif len(timebase_raw) == 8:
            timebase_hz = struct.unpack("<Q", timebase_raw)[0]
        else:
            failures.append(f"/cpus/timebase-frequency has invalid {len(timebase_raw)}-byte value")
    elif len(cpu_timebases) == 1:
        timebase_hz = next(iter(cpu_timebases))
    elif len(cpu_timebases) > 1:
        failures.append(f"/cpus child nodes disagree on timebase-frequency: {sorted(cpu_timebases)}")

    enabled_count = sum(1 for cpu in cpus if cpu["enabled"])
    all_enabled_have_mpidr = all(
        cpu["mpidr_affinity"] is not None for cpu in cpus if cpu["enabled"]
    )
    summary = {
        "present": True,
        "cpu_count": enabled_count,
        "cpus": cpus,
        "duplicates": duplicates,
        "all_enabled_have_mpidr": all_enabled_have_mpidr,
        "topology_valid": not failures and enabled_count > 0,
        "timebase_frequency_hz": timebase_hz,
        "cntfrq_el0_available_in_adt": False,
    }
    return summary, failures


def inspect_adt(
    blob: bytes,
    require_model: str | None = "Mac17,11",
    require_compatible: str | None = "K114cAP",
    expected_memory_contract: dict[str, Any] | None = None,
) -> dict[str, Any]:
    root_props, children = parse_adt(blob)
    model = decode_cstr(root_props.get("model", b""))
    compatible = decode_cstr_list(root_props.get("compatible", b""))

    failures: list[str] = []
    if not model or "Qualcomm" in model or "Pineapple" in model:
        failures.append(f"invalid root model (raw DTS?): {model!r}")
    if require_model and model != require_model:
        failures.append(f"root model mismatch: got {model!r}, expected {require_model!r}")
    if require_compatible is not None:
        if not compatible or compatible[0] != require_compatible:
            failures.append(
                f"root compatible[0] mismatch: got {compatible[0] if compatible else None!r}, "
                f"expected {require_compatible!r}"
            )

    chosen_node = None
    arm_io_node = None
    product_node = None
    cpus_node = None
    root_intc_nodes = []

    for child in children:
        cname = node_name(child)
        if cname == "chosen":
            chosen_node = child
        elif cname == "arm-io":
            arm_io_node = child
        elif cname == "product":
            product_node = child
        elif cname == "cpus":
            cpus_node = child
        elif cname == "intc":
            root_intc_nodes.append(child)

    if root_intc_nodes:
        failures.append("illegal root-level /intc node present; GIC MUST live under /arm-io/intc")

    if chosen_node is None:
        failures.append("missing /chosen node")
        chosen_props: dict[str, bytes] = {}
    else:
        chosen_props = chosen_node[0]

    memory_contract: dict[str, Any] | None = None
    if expected_memory_contract is not None:
        memory_contract = {"passed": True}

        def memory_fail(message: str) -> None:
            failures.append(message)
            memory_contract["passed"] = False

        def chosen_u64(prop: str) -> int | None:
            raw = chosen_props.get(prop)
            if raw is None:
                memory_fail(f"/chosen missing required {prop}")
                return None
            if len(raw) != 8:
                memory_fail(f"/chosen/{prop} must be 8 bytes; got {len(raw)}")
                return None
            return struct.unpack("<Q", raw)[0]

        for prop, expected_key in (
            ("dram-base", "dram_base"),
            ("dram-size", "dram_size"),
            ("darwinboot-memory-size", "darwinboot_memory_size"),
        ):
            actual = chosen_u64(prop)
            expected = expected_memory_contract.get(expected_key)
            if actual is not None and expected is not None and actual != int(expected):
                memory_fail(
                    f"/chosen/{prop}=0x{actual:x} differs from expected 0x{int(expected):x}"
                )
            if actual is not None:
                memory_contract[expected_key] = hex(actual)

        if len(chosen_props.get("random-seed", b"")) != 256:
            memory_fail("/chosen/random-seed must contain exactly 256 bytes")
        else:
            memory_contract["random_seed_bytes"] = 256

        for prop, expected_key in (
            ("darwinboot-memory-excluded", "excluded_ranges_slots"),
            ("darwinboot-memory-outside", "outside_ranges_slots"),
        ):
            slots = int(expected_memory_contract.get(expected_key, 0))
            raw = chosen_props.get(prop)
            expected_bytes = slots * 16
            if slots < 1 or raw is None or len(raw) != expected_bytes or any(raw):
                memory_fail(
                    f"/chosen/{prop} must be a zeroed {expected_bytes}-byte table ({slots} slots)"
                )
            else:
                memory_contract[f"{expected_key}_bytes"] = len(raw)

        reserved = expected_memory_contract.get("outside_reserved", [])
        expected_reserved = b"".join(
            struct.pack("<QQ", int(base), int(size)) for base, size in reserved
        )
        actual_reserved = chosen_props.get("darwinboot-memory-outside-kept", b"")
        if actual_reserved != expected_reserved:
            memory_fail(
                "/chosen/darwinboot-memory-outside-kept differs from board.toml reserved ranges"
            )
        else:
            memory_contract["outside_reserved_count"] = len(reserved)
            memory_contract["outside_reserved_bytes"] = len(actual_reserved)

        memory_map_node = None
        if chosen_node is not None:
            memory_map_node = next(
                (child for child in chosen_node[1] if node_name(child) == "memory-map"), None
            )
        if expected_memory_contract.get("packed_data_ramdisk", False):
            packed = memory_map_node[0].get("PackedRAMDisk") if memory_map_node else None
            if packed is None or len(packed) != 16 or any(packed):
                memory_fail("/chosen/memory-map/PackedRAMDisk must be a zeroed 16-byte entry")
            else:
                memory_contract["packed_data_ramdisk"] = True

    # Require an explicit owned-memory window and reject both the historical
    # 2 GiB fallback and the untrusted 768 GiB DRAM placeholder.
    window_size = None
    dram_size = None
    dram_base = None
    for win_key in ("memory-window-size", "dram-size", "owned-memory-size", "darwinboot-memory-size"):
        raw = chosen_props.get(win_key) or root_props.get(win_key)
        if raw is None:
            continue
        if len(raw) not in (4, 8):
            failures.append(f"invalid {win_key} byte length {len(raw)}")
            continue
        val = struct.unpack("<Q" if len(raw) == 8 else "<I", raw)[0]
        if val == 0 or val == FORBIDDEN_2GIB_WINDOW:
            failures.append(f"invalid memory window {win_key}=0x{val:x} (forbidden 0 or 2GiB fallback)")
        if val == FORBIDDEN_768GIB_PLACEHOLDER:
            failures.append(
                f"untrusted {win_key}=0x{val:x} (768 GiB placeholder); "
                "capture clean live FDT memory banks instead"
            )
        if win_key == "dram-size":
            dram_size = val
        if window_size is None:
            window_size = val
    dram_base_raw = chosen_props.get("dram-base") or root_props.get("dram-base")
    if dram_base_raw is not None:
        if len(dram_base_raw) not in (4, 8):
            failures.append(f"invalid dram-base byte length {len(dram_base_raw)}")
        else:
            dram_base = struct.unpack("<Q" if len(dram_base_raw) == 8 else "<I", dram_base_raw)[0]
            if dram_size is not None and dram_base + dram_size > (1 << 64):
                failures.append(f"dram-base+dram-size overflows 64-bit space: 0x{dram_base:x}+0x{dram_size:x}")
    if window_size is None:
        failures.append("missing explicit memory window size in /chosen or root")

    if product_node is None:
        failures.append("missing /product node")
    elif not any(key != "name" for key in product_node[0]):
        failures.append("/product has no identity properties")

    cpu_summary, cpu_failures = inspect_cpu_topology(cpus_node)
    failures.extend(cpu_failures)

    intc_summary: dict[str, Any] = {"present": False}
    ranges_has_gic = False

    if arm_io_node is None:
        failures.append("missing /arm-io node")
    else:
        arm_io_props, arm_io_children = arm_io_node
        ranges_raw = arm_io_props.get("ranges", b"")
        ranges_has_gic = ranges_contains_u64(ranges_raw, SM8650_ARM_IO_WINDOW_BASE)
        if not ranges_has_gic:
            failures.append(
                f"/arm-io/ranges missing SM8650 GIC physical window 0x{SM8650_ARM_IO_WINDOW_BASE:x}"
            )

        intc_matches = [c for c in arm_io_children if node_name(c) == "intc"]
        if len(intc_matches) != 1:
            failures.append(f"expected exactly 1 /arm-io/intc node, found {len(intc_matches)}")
        else:
            intc_props = intc_matches[0][0]
            intc_compat = decode_cstr_list(intc_props.get("compatible", b""))
            missing_props = [k for k in REQUIRED_INTC_PROPS if k not in intc_props]
            if missing_props:
                failures.append(f"/arm-io/intc missing required properties: {missing_props}")
            if "arm,gic-v3" not in intc_compat:
                failures.append(f"/arm-io/intc compatible missing 'arm,gic-v3': {intc_compat!r}")
            intc_summary = {
                "present": True,
                "path": "/arm-io/intc",
                "compatible": intc_compat,
                "reg_bytes": len(intc_props.get("reg", b"")),
                "has_all_required_props": not missing_props,
            }

    return {
        "sha256": sha256_bytes(blob),
        "size": len(blob),
        "model": model,
        "compatible": compatible,
        "window_size": hex(window_size) if window_size is not None else None,
        "dram_base": hex(dram_base) if dram_base is not None else None,
        "dram_size": hex(dram_size) if dram_size is not None else None,
        "memory_contract": memory_contract,
        "arm_io_ranges_has_0x17000000": ranges_has_gic,
        "intc": intc_summary,
        "cpu_topology": cpu_summary,
        "passed": len(failures) == 0,
        "failures": failures,
    }


def compare_intc_with_baseline(target_blob: bytes, baseline_blob: bytes) -> list[str]:
    """Fail if /arm-io/intc or /arm-io/ranges drifted from the locked baseline ADT."""
    t_root = parse_adt(target_blob)
    b_root = parse_adt(baseline_blob)

    def extract_arm_io(root: tuple[dict[str, bytes], list[Any]]) -> tuple[bytes, dict[str, bytes]]:
        for c in root[1]:
            if node_name(c) == "arm-io":
                ranges_raw = c[0].get("ranges", b"")
                intc_props: dict[str, bytes] = {}
                for gc in c[1]:
                    if node_name(gc) == "intc":
                        intc_props = gc[0]
                return ranges_raw, intc_props
        return b"", {}

    t_ranges, t_intc = extract_arm_io(t_root)
    b_ranges, b_intc = extract_arm_io(b_root)
    diffs: list[str] = []
    if t_ranges != b_ranges:
        diffs.append("/arm-io/ranges differs from locked baseline ADT")
    for k in REQUIRED_INTC_PROPS:
        if t_intc.get(k) != b_intc.get(k):
            diffs.append(f"/arm-io/intc/{k} differs from locked baseline ADT")
    return diffs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify TB321FU ADT identity and /arm-io/intc invariants.")
    ap.add_argument("--adt", required=True, type=Path, help="Path to ADT binary blob to verify.")
    ap.add_argument("--baseline-adt", type=Path, default=None, help="Optional locked baseline ADT for /arm-io/intc delta check.")
    ap.add_argument("--require-model", default="Mac17,11", help="Exact root model string to require (TB321FU default: Mac17,11).")
    ap.add_argument("--require-compatible", default="K114cAP", help="Exact first root compatible string to require.")
    ap.add_argument("--json-out", type=Path, default=None, help="Optional path to write JSON report.")
    args = ap.parse_args(argv)

    if not args.adt.is_file():
        print(f"FAIL: ADT file not found: {args.adt}", file=sys.stderr)
        return 2

    blob = args.adt.read_bytes()
    try:
        report = inspect_adt(blob, require_model=args.require_model, require_compatible=args.require_compatible)
    except ValueError as exc:
        print(f"FAIL: ADT parse error: {exc}", file=sys.stderr)
        return 2

    if args.baseline_adt is not None:
        if not args.baseline_adt.is_file():
            print(f"FAIL: baseline ADT not found: {args.baseline_adt}", file=sys.stderr)
            return 2
        baseline_diffs = compare_intc_with_baseline(blob, args.baseline_adt.read_bytes())
        report["baseline_adt_sha256"] = sha256_bytes(args.baseline_adt.read_bytes())
        report["baseline_diffs"] = baseline_diffs
        if baseline_diffs:
            report["failures"].extend(baseline_diffs)
            report["passed"] = False

    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if not report["passed"]:
        print(f"FAIL: ADT verification failed for {args.adt}:", file=sys.stderr)
        for item in report["failures"]:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(
        f"PASS: ADT {args.adt.name} sha256={report['sha256'][:16]}... "
        f"model={report['model']!r} intc={report['intc']['path']} ({','.join(report['intc']['compatible'])})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
