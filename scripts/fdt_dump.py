#!/usr/bin/env python3
"""Validate and inspect lossless, checksummed TB321FU live-FDT captures.

Dump format v1 is a fixed 64-byte little-endian envelope followed by the
unaltered FDT blob:
  magic[8], version:u16, header_size:u16, payload_size:u64,
  payload_crc32:u32, payload_sha256[32], reserved[8].
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MAGIC = b"Y7FDTDMP"
VERSION = 1
HEADER = struct.Struct("<8sHHQI32s8s")
MAX_FDT_BYTES = 64 * 1024 * 1024
FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 9
UNTRUSTED_PLACEHOLDER_DRAM_SIZE = 0xC000000000


class FdtDumpError(ValueError):
    """Malformed dump envelope or flattened device tree."""


@dataclass
class Node:
    name: str
    props: dict[str, bytes] = field(default_factory=dict)
    children: list["Node"] = field(default_factory=list)


def validate_dram_window(base: int, size: int) -> None:
    """Reject invalid spans and the known 768-GiB placeholder; not a topology proof."""
    if base < 0 or size <= 0 or base + size > (1 << 64):
        raise FdtDumpError(f"invalid DRAM span base=0x{base:x} size=0x{size:x}")
    if size == UNTRUSTED_PLACEHOLDER_DRAM_SIZE:
        raise FdtDumpError(
            "refusing untrusted dram-size=0xC000000000 (768 GiB placeholder); "
            "capture clean live FDT memory banks before building"
        )


def _validate_fdt_header(blob: bytes) -> tuple[int, int, int, int, int]:
    if len(blob) < 40:
        raise FdtDumpError("FDT header is truncated")
    (magic, total, off_struct, off_strings, off_reserve, version,
     last_compatible, _boot_cpu, size_strings, size_struct) = struct.unpack_from(">10I", blob)
    if magic != FDT_MAGIC:
        raise FdtDumpError("invalid FDT magic")
    if total != len(blob):
        raise FdtDumpError(f"FDT totalsize {total} does not match payload length {len(blob)}")
    if version < 17 or last_compatible > 17:
        raise FdtDumpError(f"unsupported FDT version {version}/{last_compatible}")
    for name, offset, length in (
        ("structure", off_struct, size_struct),
        ("strings", off_strings, size_strings),
    ):
        if offset < 40 or offset + length > total:
            raise FdtDumpError(f"FDT {name} block is outside totalsize")
    if off_reserve < 40 or off_reserve + 16 > total:
        raise FdtDumpError("FDT reserve-map offset is invalid")
    if off_struct + size_struct > off_strings and off_strings + size_strings > off_struct:
        raise FdtDumpError("FDT structure and strings blocks overlap")
    return off_struct, size_struct, off_strings, size_strings, off_reserve


def _parse_memreserve(blob: bytes, off_reserve: int) -> list[dict[str, str]]:
    entries = []
    cursor = off_reserve
    while cursor + 16 <= len(blob):
        address, size = struct.unpack_from(">QQ", blob, cursor)
        cursor += 16
        if address == 0 and size == 0:
            return entries
        if size == 0 or address + size > (1 << 64):
            raise FdtDumpError(f"invalid FDT memreserve span 0x{address:x}+0x{size:x}")
        entries.append({
            "base": f"0x{address:x}",
            "size": f"0x{size:x}",
            "end_exclusive": f"0x{address + size:x}",
        })
    raise FdtDumpError("FDT memreserve table is unterminated")


def pack_dump(fdt_blob: bytes) -> bytes:
    """Wrap an FDT without modifying its payload bytes."""
    _validate_fdt_header(fdt_blob)
    if len(fdt_blob) > MAX_FDT_BYTES:
        raise FdtDumpError(f"FDT payload exceeds {MAX_FDT_BYTES} bytes")
    header = HEADER.pack(
        MAGIC, VERSION, HEADER.size, len(fdt_blob),
        zlib.crc32(fdt_blob) & 0xFFFFFFFF,
        hashlib.sha256(fdt_blob).digest(), bytes(8),
    )
    return header + fdt_blob


def unpack_dump(dump: bytes) -> bytes:
    if len(dump) < HEADER.size:
        raise FdtDumpError("dump envelope is truncated")
    magic, version, header_size, payload_size, expected_crc, expected_sha, reserved = HEADER.unpack_from(dump)
    if magic != MAGIC:
        raise FdtDumpError("invalid dump magic")
    if version != VERSION:
        raise FdtDumpError(f"unsupported dump version {version}")
    if header_size != HEADER.size:
        raise FdtDumpError(f"invalid dump header size {header_size}")
    if reserved != bytes(8):
        raise FdtDumpError("reserved header bytes must be zero")
    if payload_size > MAX_FDT_BYTES:
        raise FdtDumpError(f"FDT payload exceeds {MAX_FDT_BYTES} bytes")
    if len(dump) != header_size + payload_size:
        raise FdtDumpError(
            f"dump length mismatch: header says {payload_size} payload bytes, "
            f"file contains {len(dump) - header_size}"
        )
    payload = dump[header_size:]
    actual_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if actual_crc != expected_crc:
        raise FdtDumpError(f"FDT CRC32 mismatch: {actual_crc:08x} != {expected_crc:08x}")
    actual_sha = hashlib.sha256(payload).digest()
    if actual_sha != expected_sha:
        raise FdtDumpError("FDT SHA-256 mismatch")
    _validate_fdt_header(payload)
    return payload


def _read_string(strings: bytes, offset: int) -> str:
    if offset >= len(strings):
        raise FdtDumpError(f"FDT property-name offset {offset} is out of range")
    end = strings.find(b"\0", offset)
    if end < 0:
        raise FdtDumpError("unterminated FDT property name")
    try:
        return strings[offset:end].decode("utf-8")
    except UnicodeDecodeError as exc:
        raise FdtDumpError("FDT property name is not UTF-8") from exc


def parse_fdt(blob: bytes) -> Node:
    off_struct, size_struct, off_strings, size_strings, _off_reserve = _validate_fdt_header(blob)
    strings = blob[off_strings:off_strings + size_strings]
    cursor = off_struct
    limit = off_struct + size_struct
    stack: list[Node] = []
    root: Node | None = None
    ended = False

    while cursor + 4 <= limit:
        token = struct.unpack_from(">I", blob, cursor)[0]
        cursor += 4
        if token == FDT_BEGIN_NODE:
            end = blob.find(b"\0", cursor, limit)
            if end < 0:
                raise FdtDumpError("unterminated FDT node name")
            try:
                name = blob[cursor:end].decode("utf-8")
            except UnicodeDecodeError as exc:
                raise FdtDumpError("FDT node name is not UTF-8") from exc
            cursor = (end + 4) & ~3
            node = Node(name)
            if stack:
                stack[-1].children.append(node)
            elif root is None:
                root = node
            else:
                raise FdtDumpError("FDT has multiple root nodes")
            stack.append(node)
        elif token == FDT_END_NODE:
            if not stack:
                raise FdtDumpError("unbalanced FDT end-node token")
            stack.pop()
        elif token == FDT_PROP:
            if not stack or cursor + 8 > limit:
                raise FdtDumpError("invalid FDT property token")
            length, name_offset = struct.unpack_from(">II", blob, cursor)
            cursor += 8
            if cursor + length > limit:
                raise FdtDumpError("truncated FDT property value")
            key = _read_string(strings, name_offset)
            if key in stack[-1].props:
                raise FdtDumpError(f"duplicate FDT property {key!r}")
            stack[-1].props[key] = blob[cursor:cursor + length]
            cursor = (cursor + length + 3) & ~3
        elif token == FDT_NOP:
            continue
        elif token == FDT_END:
            if stack or root is None:
                raise FdtDumpError("incomplete FDT tree")
            ended = True
            break
        else:
            raise FdtDumpError(f"unknown FDT structure token {token}")
    if not ended:
        raise FdtDumpError("FDT end token is missing")
    return root


def _cell_count(node: Node, key: str, default: int) -> int:
    raw = node.props.get(key)
    if raw is None:
        return default
    if len(raw) != 4:
        raise FdtDumpError(f"{node.name or '/'}: {key} must be one 32-bit cell")
    count = struct.unpack(">I", raw)[0]
    if count not in (1, 2):
        raise FdtDumpError(f"{node.name or '/'}: unsupported {key}={count}")
    return count


def _decode_reg(node: Node, parent: Node) -> list[dict[str, str]]:
    raw = node.props.get("reg")
    if raw is None:
        return []
    address_cells = _cell_count(parent, "#address-cells", 2)
    size_cells = _cell_count(parent, "#size-cells", 1)
    width = (address_cells + size_cells) * 4
    if not raw or len(raw) % width:
        raise FdtDumpError(f"{node.name}: reg length is not a whole address/size tuple")
    result = []
    for offset in range(0, len(raw), width):
        cells = struct.unpack_from(f">{address_cells + size_cells}I", raw, offset)
        address = 0
        size = 0
        for cell in cells[:address_cells]:
            address = (address << 32) | cell
        for cell in cells[address_cells:]:
            size = (size << 32) | cell
        if size == 0 or address + size > (1 << 64):
            raise FdtDumpError(f"{node.name}: invalid reg span 0x{address:x}+0x{size:x}")
        result.append({
            "base": f"0x{address:x}",
            "size": f"0x{size:x}",
            "end_exclusive": f"0x{address + size:x}",
        })
    return result


def _decode_cpu_mpidr(node: Node, cpus_node: Node) -> int | None:
    raw = node.props.get("reg")
    if raw is None:
        return None
    address_cells = _cell_count(cpus_node, "#address-cells", 2)
    size_raw = cpus_node.props.get("#size-cells")
    size_cells = struct.unpack(">I", size_raw)[0] if size_raw and len(size_raw) == 4 else 0
    if size_cells != 0:
        raise FdtDumpError(f"/cpus #size-cells must be 0 for CPU MPIDR reg, got {size_cells}")
    if len(raw) != address_cells * 4:
        raise FdtDumpError(
            f"{node.name}: CPU reg must contain exactly {address_cells} address cells"
        )
    cells = struct.unpack(f">{address_cells}I", raw)
    value = 0
    for cell in cells:
        value = (value << 32) | cell
    return value


def _walk_nodes(node: Node, path: str = ""):
    current = path or "/"
    yield node, current
    for child in node.children:
        child_path = ("" if current == "/" else current) + "/" + child.name
        yield from _walk_nodes(child, child_path)


def _summarize_cpu_topology(root: Node) -> dict[str, Any]:
    cpus_node = next((child for child in root.children if child.name == "cpus"), None)
    if cpus_node is None:
        return {
            "present": False,
            "enabled_cpu_count": 0,
            "cpus": [],
            "duplicate_mpidr_affinities": [],
            "unique_mpidr_affinities": False,
            "topology_valid": False,
            "warnings": ["/cpus node missing; CPU affinity is not available in this FDT"],
        }

    cpus = []
    warnings = []
    for child in cpus_node.children:
        device_type = child.props.get("device_type", b"").rstrip(b"\0")
        if device_type != b"cpu" and not child.name.startswith("cpu@"):
            continue
        status = child.props.get("status", b"okay\0").rstrip(b"\0").decode("ascii", "replace")
        enabled = status not in ("disabled", "fail")
        try:
            mpidr = _decode_cpu_mpidr(child, cpus_node)
        except FdtDumpError as exc:
            warnings.append(str(exc))
            mpidr = None
        if mpidr is None:
            warnings.append(f"{child.name}: missing CPU MPIDR reg")
        compatible_raw = child.props.get("compatible", b"")
        compatible = [part.decode("latin-1", "replace") for part in compatible_raw.split(b"\0") if part]
        cluster_raw = child.props.get("unixnu,cluster-type")
        cluster_type = cluster_raw.rstrip(b"\0").decode("latin-1", "replace") if cluster_raw else None
        cpu = {
            "node": child.name,
            "status": status,
            "enabled": enabled,
            "mpidr_affinity": f"0x{mpidr:x}" if mpidr is not None else None,
            "affinity_levels": ({
                "aff0": mpidr & 0xFF,
                "aff1": (mpidr >> 8) & 0xFF,
                "aff2": (mpidr >> 16) & 0xFF,
                "aff3": (mpidr >> 32) & 0xFF,
            } if mpidr is not None else None),
            "compatible": compatible,
            "cluster_type": cluster_type,
        }
        cpus.append(cpu)

    by_mpidr: dict[int, list[str]] = {}
    for cpu in cpus:
        if cpu["enabled"] and cpu["mpidr_affinity"] is not None:
            value = int(cpu["mpidr_affinity"], 16)
            by_mpidr.setdefault(value, []).append(cpu["node"])
    duplicates = [
        {"mpidr_affinity": f"0x{value:x}", "nodes": nodes}
        for value, nodes in sorted(by_mpidr.items()) if len(nodes) > 1
    ]
    if duplicates:
        warnings.extend(
            f"duplicate MPIDR affinity {item['mpidr_affinity']}: {', '.join(item['nodes'])}"
            for item in duplicates
        )
    enabled_count = sum(1 for cpu in cpus if cpu["enabled"])
    all_enabled_have_mpidr = all(
        cpu["mpidr_affinity"] is not None for cpu in cpus if cpu["enabled"]
    )
    unique = not duplicates
    return {
        "present": True,
        "enabled_cpu_count": enabled_count,
        "cpus": cpus,
        "duplicate_mpidr_affinities": duplicates,
        "unique_mpidr_affinities": unique,
        "all_enabled_have_mpidr": all_enabled_have_mpidr,
        "topology_valid": unique and all_enabled_have_mpidr and enabled_count > 0,
        "warnings": warnings,
    }


def _summarize_timebase_sources(root: Node) -> dict[str, Any]:
    sources = []
    warnings = []
    for node, path in _walk_nodes(root):
        for key in ("timebase-frequency", "clock-frequency"):
            raw = node.props.get(key)
            if raw is None:
                continue
            if len(raw) not in (4, 8):
                warnings.append(f"{path}: {key} has unsupported {len(raw)}-byte value")
                sources.append({
                    "path": path,
                    "property": key,
                    "value_hz": None,
                    "raw_hex": raw.hex(),
                })
                continue
            value = int.from_bytes(raw, "big")
            sources.append({
                "path": path,
                "property": key,
                "value_hz": value,
                "raw_hex": raw.hex(),
            })
    return {
        "sources": sources,
        "cntfrq_el0": {
            "available_in_fdt": False,
            "note": "CNTFRQ_EL0 is a CPU system register; it requires a live register read and must not be inferred from an FDT frequency property.",
        },
        "warnings": warnings,
    }


def _decode_cell_value(raw: bytes, cell_count: int, label: str) -> int:
    width = cell_count * 4
    if cell_count not in (1, 2) or len(raw) != width:
        raise FdtDumpError(f"{label}: expected {width} bytes, got {len(raw)}")
    value = 0
    for cell in struct.unpack(f">{cell_count}I", raw):
        value = (value << 32) | cell
    return value


def _decode_dynamic_reservation(node: Node, parent: Node) -> dict[str, Any] | None:
    size_raw = node.props.get("size")
    if size_raw is None:
        return None
    if "reg" in node.props:
        raise FdtDumpError(f"{node.name}: reserved-memory node must not contain both reg and size")
    address_cells = _cell_count(parent, "#address-cells", 2)
    size_cells = _cell_count(parent, "#size-cells", 1)
    size = _decode_cell_value(size_raw, size_cells, f"{node.name}: size")
    if size == 0:
        raise FdtDumpError(f"{node.name}: dynamic reserved-memory size must be non-zero")
    item: dict[str, Any] = {
        "node": node.name,
        "size": f"0x{size:x}",
        "resolved": False,
        "resolution": "requires firmware allocator semantics and live allocation result",
        "no_map": "no-map" in node.props,
        "reusable": "reusable" in node.props,
    }
    alignment_raw = node.props.get("alignment")
    if alignment_raw is not None:
        alignment = _decode_cell_value(alignment_raw, size_cells, f"{node.name}: alignment")
        if alignment == 0 or alignment & (alignment - 1):
            raise FdtDumpError(f"{node.name}: alignment must be a non-zero power of two")
        item["alignment"] = f"0x{alignment:x}"
    alloc_raw = node.props.get("alloc-ranges")
    if alloc_raw is not None:
        tuple_width = (address_cells + size_cells) * 4
        if not alloc_raw or len(alloc_raw) % tuple_width:
            raise FdtDumpError(f"{node.name}: alloc-ranges length is not a whole address/size tuple")
        ranges = []
        for offset in range(0, len(alloc_raw), tuple_width):
            address = _decode_cell_value(
                alloc_raw[offset:offset + address_cells * 4], address_cells,
                f"{node.name}: alloc-ranges address")
            span_size = _decode_cell_value(
                alloc_raw[offset + address_cells * 4:offset + tuple_width], size_cells,
                f"{node.name}: alloc-ranges size")
            if span_size == 0 or address + span_size > (1 << 64):
                raise FdtDumpError(f"{node.name}: invalid alloc-ranges span")
            ranges.append({
                "base": f"0x{address:x}",
                "size": f"0x{span_size:x}",
                "end_exclusive": f"0x{address + span_size:x}",
            })
        item["alloc_ranges"] = ranges
    return item


def _span_tuple(entry: dict[str, Any]) -> tuple[int, int, str]:
    base = int(entry["base"], 16)
    size = int(entry["size"], 16)
    return base, base + size, entry["node"]


def _analyze_memory_banks(memory_banks: list[dict[str, Any]]) -> dict[str, Any]:
    if not memory_banks:
        return {
            "bank_count": 0,
            "total_bank_bytes": "0x0",
            "contiguous": False,
            "gaps": [],
        }
    spans = sorted((_span_tuple(item) for item in memory_banks), key=lambda item: (item[0], item[1]))
    gaps = []
    for (left_base, left_end, left_node), (right_base, right_end, right_node) in zip(spans, spans[1:]):
        if left_end > right_base:
            raise FdtDumpError(
                f"overlapping memory banks: {left_node} (0x{left_base:x}..0x{left_end:x}) "
                f"and {right_node} (0x{right_base:x}..0x{right_end:x})"
            )
        if left_end < right_base:
            gap_size = right_base - left_end
            gaps.append({
                "base": f"0x{left_end:x}",
                "size": f"0x{gap_size:x}",
                "end_exclusive": f"0x{right_base:x}",
            })
    total_bytes = sum(end - base for base, end, _ in spans)
    return {
        "bank_count": len(spans),
        "total_bank_bytes": f"0x{total_bytes:x}",
        "contiguous": len(spans) == 1 or not gaps,
        "gaps": gaps,
    }


def _check_reserved_overlaps(reserved_memory: list[dict[str, Any]]) -> None:
    spans = sorted((_span_tuple(item) for item in reserved_memory), key=lambda item: (item[0], item[1]))
    for (left_base, left_end, left_node), (right_base, right_end, right_node) in zip(spans, spans[1:]):
        if left_end > right_base:
            raise FdtDumpError(
                f"overlapping static reserved-memory spans: {left_node} "
                f"(0x{left_base:x}..0x{left_end:x}) and {right_node} "
                f"(0x{right_base:x}..0x{right_end:x})"
            )


def _within_any_bank(base: int, end_exclusive: int, bank_spans: list[tuple[int, int, str]]) -> bool:
    return any(bank_base <= base and end_exclusive <= bank_end for bank_base, bank_end, _ in bank_spans)


def summarize_fdt(blob: bytes) -> dict[str, Any]:
    _off_struct, _size_struct, _off_strings, _size_strings, off_reserve = _validate_fdt_header(blob)
    memreserve = _parse_memreserve(blob, off_reserve)
    root = parse_fdt(blob)
    memory_banks = []
    reserved_memory = []
    dynamic_reserved_memory = []
    reserved_parent = next((child for child in root.children if child.name == "reserved-memory"), None)

    for child in root.children:
        device_type = child.props.get("device_type", b"").rstrip(b"\0")
        if device_type == b"memory" or child.name.startswith("memory@"):
            status = child.props.get("status", b"").rstrip(b"\0")
            if status in (b"disabled", b"fail"):
                continue
            for span in _decode_reg(child, root):
                validate_dram_window(int(span["base"], 16), int(span["size"], 16))
                memory_banks.append({"node": child.name, **span})

    memory_layout = _analyze_memory_banks(memory_banks)
    bank_spans = [_span_tuple(item) for item in memory_banks]

    if reserved_parent is not None:
        for child in reserved_parent.children:
            status = child.props.get("status", b"").rstrip(b"\0")
            if status in (b"disabled", b"fail"):
                continue
            spans = _decode_reg(child, reserved_parent)
            for span in spans:
                base = int(span["base"], 16)
                end_exclusive = int(span["end_exclusive"], 16)
                reserved_memory.append({
                    "node": child.name,
                    **span,
                    "no_map": "no-map" in child.props,
                    "reusable": "reusable" in child.props,
                    "within_memory_banks": _within_any_bank(base, end_exclusive, bank_spans),
                })
            dynamic = _decode_dynamic_reservation(child, reserved_parent)
            if dynamic is not None:
                dynamic_reserved_memory.append(dynamic)

    _check_reserved_overlaps(reserved_memory)

    cpu_topology = _summarize_cpu_topology(root)
    timebase = _summarize_timebase_sources(root)
    return {
        "fdt_bytes": len(blob),
        "fdt_sha256": hashlib.sha256(blob).hexdigest(),
        "memreserve": memreserve,
        "memory_banks": memory_banks,
        "memory_layout": memory_layout,
        "reserved_memory": reserved_memory,
        "dynamic_reserved_memory": dynamic_reserved_memory,
        "cpu_topology": cpu_topology,
        "timebase": timebase,
    }


def parse_dump(dump: bytes) -> dict[str, Any]:
    payload = unpack_dump(dump)
    summary = summarize_fdt(payload)
    summary["dump_version"] = VERSION
    summary["payload_crc32"] = f"{zlib.crc32(payload) & 0xFFFFFFFF:08x}"
    return summary


def load_live_fdt_capture(path: Path, *, allow_raw: bool = False) -> tuple[bytes, dict[str, Any]]:
    """Load a Y7FDTDMP v1 capture (or explicit raw FDT) and validate its contents."""
    raw_bytes = path.read_bytes()
    if raw_bytes.startswith(MAGIC):
        payload = unpack_dump(raw_bytes)
        summary = parse_dump(raw_bytes)
        return payload, summary
    if allow_raw:
        summary = summarize_fdt(raw_bytes)
        summary["dump_version"] = None
        summary["payload_crc32"] = f"{zlib.crc32(raw_bytes) & 0xFFFFFFFF:08x}"
        return raw_bytes, summary
    raise FdtDumpError(
        f"{path}: expected Y7FDTDMP v1 envelope (wrap raw FDT with --wrap-raw first)"
    )


def verify_matching_live_fdt_pair(
    first: Path,
    second: Path,
    *,
    allow_raw: bool = False,
) -> tuple[bytes, dict[str, Any]]:
    """Verify two independent captures from the same boot match byte for byte."""
    payload_one, summary_one = load_live_fdt_capture(first, allow_raw=allow_raw)
    payload_two, summary_two = load_live_fdt_capture(second, allow_raw=allow_raw)
    if summary_one["fdt_sha256"] != summary_two["fdt_sha256"]:
        raise FdtDumpError(
            "live-FDT captures do not match: "
            f"{summary_one['fdt_sha256']} != {summary_two['fdt_sha256']}"
        )
    if not summary_one["memory_banks"]:
        raise FdtDumpError("live-FDT contains no enabled memory banks")
    if not summary_one["cpu_topology"]["topology_valid"]:
        warnings = "; ".join(summary_one["cpu_topology"]["warnings"]) or "invalid CPU topology"
        raise FdtDumpError(f"live-FDT CPU topology failed validation: {warnings}")
    summary_one["paired_capture_sha256_match"] = True
    summary_one["capture_sources"] = [str(first), str(second)]
    return payload_one, summary_one


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Raw FDT or Y7FDTDMP v1 capture file")
    parser.add_argument("--compare", type=Path, help="Optional second capture file required to match --input SHA-256")
    parser.add_argument("--allow-raw", action="store_true", help="Allow inspecting raw FDT without Y7FDTDMP envelope")
    parser.add_argument("--json-out", type=Path, help="Optional JSON report output path")
    parser.add_argument("--wrap-raw", action="store_true",
                        help="Wrap an unmodified raw FDT in the checksummed Y7FDTDMP v1 envelope")
    parser.add_argument("--output", type=Path, help="Output path required with --wrap-raw")
    args = parser.parse_args(argv)
    try:
        if args.wrap_raw:
            if args.compare is not None:
                raise FdtDumpError("--compare cannot be combined with --wrap-raw")
            if args.output is None:
                raise FdtDumpError("--output is required with --wrap-raw")
            source = args.input.read_bytes()
            wrapped = pack_dump(source)
            report = parse_dump(wrapped)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_bytes(wrapped)
            report["envelope_bytes"] = len(wrapped)
            report["output"] = str(args.output)
        elif args.compare is not None:
            _payload, report = verify_matching_live_fdt_pair(
                args.input, args.compare, allow_raw=args.allow_raw
            )
        else:
            _payload, report = load_live_fdt_capture(args.input, allow_raw=args.allow_raw)
    except (OSError, FdtDumpError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    output = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(output, encoding="utf-8")
    print(output, end="")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
