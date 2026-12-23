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
import lzma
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
        if address + size > (1 << 64):
            raise FdtDumpError(f"{node.name}: invalid reg span 0x{address:x}+0x{size:x}")
        if size == 0:
            # Qualcomm ABL leaves zero-size trailing slots in /memory and /reserved-memory/demura_region_*.
            continue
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


Y7FDT_BIN_MAGIC = b"Y7FDTBIN"
Y7FDT_END_MAGIC = b"Y7FDTEND"
Y7FDT_BIN_HEADER_STRUCT = struct.Struct("<8sIIHBBQ32sI")
Y7FDT_BIN_HEADER_COPIES = 16
Y7FDT_RS_N = 255
Y7FDT_RS_K = 191
Y7FDT_RS_PARITY = 64


class _Rs255_191:
    """GF(2^8) (poly 0x11d) RS(255, 191) decoder matching LiveFdtRamoops.h."""

    def __init__(self) -> None:
        gf_exp = [0] * 512
        gf_log = [0] * 256
        x = 1
        for i in range(255):
            gf_exp[i] = x
            gf_log[x] = i
            x <<= 1
            if x & 0x100:
                x ^= 0x11D
        for i in range(255, 512):
            gf_exp[i] = gf_exp[i - 255]
        self.gf_exp = gf_exp
        self.gf_log = gf_log

    def _mul(self, a: int, b: int) -> int:
        if a == 0 or b == 0:
            return 0
        return self.gf_exp[self.gf_log[a] + self.gf_log[b]]

    def _div(self, a: int, b: int) -> int:
        if b == 0:
            raise ZeroDivisionError("GF division by zero")
        if a == 0:
            return 0
        return self.gf_exp[(self.gf_log[a] + 255 - self.gf_log[b]) % 255]

    def _poly_eval(self, poly: list[int], x: int) -> int:
        y = 0
        for coeff in reversed(poly):
            y = self._mul(y, x) ^ coeff
        return y

    def _poly_scale(self, poly: list[int], x: int) -> list[int]:
        return [self._mul(c, x) for c in poly]

    def _poly_add(self, p: list[int], q: list[int]) -> list[int]:
        n = max(len(p), len(q))
        out = [0] * n
        for i, v in enumerate(p):
            out[i] ^= v
        for i, v in enumerate(q):
            out[i] ^= v
        return out

    def _poly_mul(self, p: list[int], q: list[int]) -> list[int]:
        out = [0] * (len(p) + len(q) - 1)
        for i, a in enumerate(p):
            if a == 0:
                continue
            for j, b in enumerate(q):
                out[i + j] ^= self._mul(a, b)
        return out

    def decode_block(
        self,
        codeword: bytes,
        *,
        parity: int = Y7FDT_RS_PARITY,
        erasures: tuple[int, ...] | list[int] = (),
    ) -> tuple[bytes, int]:
        if len(codeword) != Y7FDT_RS_N:
            raise FdtDumpError(f"invalid RS block length {len(codeword)}")
        if parity < 2 or parity > Y7FDT_RS_PARITY:
            raise FdtDumpError(f"unsupported RS parity {parity}")
        rs_k = Y7FDT_RS_N - parity
        r = list(codeword)
        synd = [0] * parity
        for i in range(parity):
            root = self.gf_exp[i]
            val = 0
            for byte in r:
                val = self._mul(val, root) ^ byte
            synd[i] = val
        if max(synd) == 0:
            return bytes(r[:rs_k]), 0

        eras = sorted(set(erasures))
        e = len(eras)
        if e > parity:
            raise FdtDumpError(f"too many RS erasures ({e} > {parity})")
        gamma = [1]
        for idx in eras:
            if idx < 0 or idx >= Y7FDT_RS_N:
                raise FdtDumpError(f"erasure index out of range: {idx}")
            xk = self.gf_exp[Y7FDT_RS_N - 1 - idx]
            gamma = self._poly_mul(gamma, [1, xk])

        # Berlekamp-Massey initialized with erasure locator gamma(x)
        err_loc = list(gamma)
        old_loc = list(gamma)
        for i in range(e, parity):
            delta = synd[i]
            for j in range(1, len(err_loc)):
                delta ^= self._mul(err_loc[j], synd[i - j])
            old_loc = [0] + old_loc
            if delta != 0:
                if len(old_loc) > len(err_loc):
                    new_loc = self._poly_scale(old_loc, delta)
                    old_loc = self._poly_scale(err_loc, self._div(1, delta))
                    err_loc = new_loc
                err_loc = self._poly_add(err_loc, self._poly_scale(old_loc, delta))

        errs = len(err_loc) - 1
        unknown_errs = errs - e
        if unknown_errs < 0 or unknown_errs * 2 + e > parity:
            raise FdtDumpError(
                f"RS uncorrectable errors (errs={unknown_errs}, erasures={e}, parity={parity})"
            )

        err_pos: list[int] = []
        for idx in range(Y7FDT_RS_N):
            pow_x = Y7FDT_RS_N - 1 - idx
            x_inv = self.gf_exp[(255 - pow_x) % 255]
            if self._poly_eval(err_loc, x_inv) == 0:
                err_pos.append(idx)
        if len(err_pos) != errs:
            raise FdtDumpError("Chien search failed to find all RS error locations")

        # Forney algorithm (roots alpha^0..alpha^(parity-1) => FCR = 0)
        omega = self._poly_mul(synd, err_loc)[:parity]
        err_eval_prime = [err_loc[i] if (i & 1) else 0 for i in range(1, len(err_loc))]
        for idx in err_pos:
            pow_x = Y7FDT_RS_N - 1 - idx
            x_val = self.gf_exp[pow_x]
            x_inv = self.gf_exp[(255 - pow_x) % 255]
            denom = self._poly_eval(err_eval_prime, x_inv)
            if denom == 0:
                raise FdtDumpError("Forney zero denominator")
            num = self._mul(x_val, self._poly_eval(omega, x_inv))
            r[idx] ^= self._div(num, denom)

        for i in range(parity):
            root = self.gf_exp[i]
            val = 0
            for byte in r:
                val = self._mul(val, root) ^ byte
            if val != 0:
                raise FdtDumpError("RS post-decode syndrome non-zero")
        return bytes(r[:rs_k]), errs


_RS_DECODER = _Rs255_191()


class _Golay24Decoder:
    """Extended [24,12,8] Golay decoder with explicit weight>=4 erasure reporting."""

    _ROWS = (
        0x8EB, 0x93E, 0xA97, 0xDC6, 0x367, 0x6CD,
        0xD99, 0x3DA, 0x7B4, 0xF68, 0x63B, 0xC75,
    )

    def __init__(self) -> None:
        self._par: list[int] | None = None
        self._synd: list[int | None] | None = None

    def _ensure_tables(self) -> tuple[list[int], list[int | None]]:
        if self._par is not None and self._synd is not None:
            return self._par, self._synd
        par = [0] * 4096
        for m in range(4096):
            p = 0
            for bit in range(12):
                if (m >> bit) & 1:
                    p ^= self._ROWS[bit]
            par[m] = p
        synd: list[int | None] = [None] * 4096
        synd[0] = 0
        for i in range(24):
            e1 = 1 << i
            synd[(e1 >> 12) ^ par[e1 & 0xFFF]] = e1
        for i in range(24):
            for j in range(i + 1, 24):
                e2 = (1 << i) | (1 << j)
                synd[(e2 >> 12) ^ par[e2 & 0xFFF]] = e2
        for i in range(24):
            for j in range(i + 1, 24):
                for k in range(j + 1, 24):
                    e3 = (1 << i) | (1 << j) | (1 << k)
                    synd[(e3 >> 12) ^ par[e3 & 0xFFF]] = e3
        self._par = par
        self._synd = synd
        return par, synd

    def decode24(self, cw: int) -> tuple[int, bool, int]:
        par, synd = self._ensure_tables()
        lo = cw & 0xFFF
        hi = (cw >> 12) & 0xFFF
        err = synd[hi ^ par[lo]]
        if err is None:
            return lo, True, 4
        return (lo ^ (err & 0xFFF)), False, err.bit_count()

    def decode24_soft_margin(self, cw: int) -> tuple[int, int]:
        """Soft-LLR MAP Golay[24,12,8] decoder tuned for 1->0 biased DRAM decay; returns (msg12, margin)."""
        par, _ = self._ensure_tables()
        best1 = 9999
        best2 = 9999
        best_m = 0
        for m in range(4096):
            c = m | (par[m] << 12)
            c10 = (c & ~cw).bit_count()
            c01 = (~c & cw).bit_count()
            score = 10 * c10 + 29 * c01
            if score < best1:
                best2 = best1
                best1 = score
                best_m = m
            elif score < best2:
                best2 = score
        return best_m, best2 - best1


_GOLAY_DECODER = _Golay24Decoder()


def _bitwise_majority(slices: list[bytes]) -> bytes:
    if not slices:
        return b""
    length = len(slices[0])
    out = bytearray(length)
    thresh = len(slices) / 2.0
    for idx in range(length):
        val = 0
        for bit in range(8):
            mask = 1 << bit
            ones = sum(1 for s in slices if s[idx] & mask)
            if ones > thresh:
                val |= mask
        out[idx] = val
    return bytes(out)


def _unpack_y7fdt_header(hdr: bytes) -> dict[str, Any] | None:
    if len(hdr) != 64:
        return None
    magic, raw_len, comp_len, block_count, param, version, cntfrq_el0, sha_bytes, crc32 = (
        Y7FDT_BIN_HEADER_STRUCT.unpack(hdr)
    )
    if magic != Y7FDT_BIN_MAGIC or block_count == 0 or raw_len == 0 or comp_len == 0:
        return None
    if version == 1:
        if param == 0 or param > 16:
            return None
        copies = param
        rs_k = Y7FDT_RS_K
    elif version == 2:
        if block_count % 3 != 0 or param < 191 or param > 245:
            return None
        copies = 1
        rs_k = param
    else:
        return None
    if (zlib.crc32(hdr[:60]) & 0xFFFFFFFF) != crc32:
        return None
    return {
        "raw_len": raw_len,
        "comp_len": comp_len,
        "block_count": block_count,
        "copies": copies,
        "rs_k": rs_k,
        "version": version,
        "cntfrq_el0": cntfrq_el0,
        "sha256": sha_bytes,
    }


def _expected_y7fdt_payload_bytes(hdr: dict[str, Any]) -> int:
    if hdr["version"] == 2:
        return (hdr["block_count"] // 3) * Y7FDT_RS_N * 6
    return hdr["copies"] * hdr["block_count"] * Y7FDT_RS_N


def _find_y7fdt_header_region(raw_pstore: bytes) -> tuple[int, dict[str, Any]]:
    """Locate the 16-copy Y7FDTBIN header block and return (payload_offset, parsed_header)."""
    # Fast path: locate exact CRC32-valid 64-byte copies, then identify alignment across 16 slots.
    valid_hits: list[tuple[int, dict[str, Any], bytes]] = []
    search_pos = 0
    while True:
        idx = raw_pstore.find(Y7FDT_BIN_MAGIC, search_pos)
        if idx < 0:
            break
        if idx + 64 <= len(raw_pstore):
            cand = raw_pstore[idx : idx + 64]
            parsed = _unpack_y7fdt_header(cand)
            if parsed is not None:
                valid_hits.append((idx, parsed, cand))
        search_pos = idx + 1

    # Fallback: fuzzy magic scan + bitwise majority across 16 stride-64 slots
    candidate_bases: list[int] = []
    if valid_hits:
        first_hit, parsed, ref_hdr = valid_hits[0]
        for slot in range(Y7FDT_BIN_HEADER_COPIES):
            base = first_hit - slot * 64
            if base >= 0 and base + Y7FDT_BIN_HEADER_COPIES * 64 <= len(raw_pstore):
                candidate_bases.append(base)
        best_base = None
        best_score = -1
        for base in candidate_bases:
            score = 0
            for slot in range(Y7FDT_BIN_HEADER_COPIES):
                sl = raw_pstore[base + slot * 64 : base + (slot + 1) * 64]
                for a, b in zip(sl[:8], Y7FDT_BIN_MAGIC):
                    if a == b:
                        score += 2
                if sl == ref_hdr:
                    score += 16
            payload_end = base + Y7FDT_BIN_HEADER_COPIES * 64 + _expected_y7fdt_payload_bytes(parsed)
            for foot in range(Y7FDT_BIN_HEADER_COPIES):
                fpos = payload_end + foot * 8
                if fpos + 8 <= len(raw_pstore):
                    score += sum(3 for a, b in zip(raw_pstore[fpos : fpos + 8], Y7FDT_END_MAGIC) if a == b)
            if score > best_score:
                best_score = score
                best_base = base
        if best_base is not None:
            return best_base + Y7FDT_BIN_HEADER_COPIES * 64, parsed

    # Zero exact CRC32 hits: find fuzzy Y7FDTBIN anchors and majority-vote the 16x64B table
    n = len(raw_pstore)
    for off in range(0, max(0, n - Y7FDT_BIN_HEADER_COPIES * 64 + 1)):
        magic_slice = raw_pstore[off : off + 8]
        mismatches = sum(1 for a, b in zip(magic_slice, Y7FDT_BIN_MAGIC) if a != b)
        if mismatches > 2:
            continue
        # Check whether slot+1 also resembles Y7FDTBIN to avoid false anchors mid-table
        next_magic = raw_pstore[off + 64 : off + 72]
        if sum(1 for a, b in zip(next_magic, Y7FDT_BIN_MAGIC) if a != b) > 3:
            continue
        for slot in range(Y7FDT_BIN_HEADER_COPIES):
            base = off - slot * 64
            if base < 0 or base + Y7FDT_BIN_HEADER_COPIES * 64 > n:
                continue
            slots = [raw_pstore[base + s * 64 : base + (s + 1) * 64] for s in range(Y7FDT_BIN_HEADER_COPIES)]
            voted = _bitwise_majority(slots)
            parsed = _unpack_y7fdt_header(voted)
            if parsed is not None:
                best_base = base
                best_score = -1
                for cand_slot in range(Y7FDT_BIN_HEADER_COPIES):
                    cand_base = off - cand_slot * 64
                    if cand_base < 0 or cand_base + Y7FDT_BIN_HEADER_COPIES * 64 > n:
                        continue
                    cand_slots = [
                        raw_pstore[cand_base + s * 64 : cand_base + (s + 1) * 64]
                        for s in range(Y7FDT_BIN_HEADER_COPIES)
                    ]
                    if _unpack_y7fdt_header(_bitwise_majority(cand_slots)) is None:
                        continue
                    score = sum(
                        1
                        for s in cand_slots
                        for a, b in zip(s[:8], Y7FDT_BIN_MAGIC)
                        if a == b
                    )
                    payload_end = cand_base + Y7FDT_BIN_HEADER_COPIES * 64 + _expected_y7fdt_payload_bytes(parsed)
                    for foot in range(Y7FDT_BIN_HEADER_COPIES):
                        fpos = payload_end + foot * 8
                        if fpos + 8 <= n:
                            score += sum(3 for a, b in zip(raw_pstore[fpos : fpos + 8], Y7FDT_END_MAGIC) if a == b)
                    if score > best_score:
                        best_score = score
                        best_base = cand_base
                return best_base + Y7FDT_BIN_HEADER_COPIES * 64, parsed

    raise FdtDumpError("no valid Y7FDTBIN header region found in pstore image")


def _lzss_decompress(comp: bytes, expected_len: int) -> bytes:
    """Decompress 11-bit LZSS stream produced by Y7FdtLzssCompress."""
    out = bytearray()
    sp = 0
    n = len(comp)
    while sp < n:
        flags = comp[sp]
        sp += 1
        for bit in range(8):
            if sp >= n:
                break
            if flags & (1 << bit):
                if sp + 2 > n:
                    raise FdtDumpError("truncated LZSS back-reference token")
                token = comp[sp] | (comp[sp + 1] << 8)
                sp += 2
                dist = (token >> 5) + 1
                length = (token & 0x1F) + 3
                if dist > len(out):
                    raise FdtDumpError(f"invalid LZSS back-reference dist={dist} > out={len(out)}")
                for _ in range(length):
                    out.append(out[-dist])
            else:
                out.append(comp[sp])
                sp += 1
    if len(out) != expected_len:
        raise FdtDumpError(f"LZSS output length mismatch: got {len(out)}, expected {expected_len}")
    return bytes(out)


def _recover_v1_payload(
    raw_pstore: bytes,
    payload_off: int,
    hdr: dict[str, Any],
) -> tuple[bytes, dict[str, Any]]:
    block_count = hdr["block_count"]
    copies = hdr["copies"]
    copy_bytes = block_count * Y7FDT_RS_N
    need_end = payload_off + copies * copy_bytes
    if need_end > len(raw_pstore):
        raise FdtDumpError(
            f"truncated Y7FDTBIN payload: need {need_end} bytes, got {len(raw_pstore)}"
        )

    decoded_chunks: list[bytes] = []
    total_rs_errors_corrected = 0
    max_block_errors = 0
    majority_fallbacks = 0

    for blk_idx in range(block_count):
        blk_copies = [
            raw_pstore[
                payload_off + copy_idx * copy_bytes + blk_idx * Y7FDT_RS_N :
                payload_off + copy_idx * copy_bytes + (blk_idx + 1) * Y7FDT_RS_N
            ]
            for copy_idx in range(copies)
        ]
        decoded_blk: bytes | None = None
        errs_used = 0
        for cand in blk_copies:
            try:
                decoded_blk, errs_used = _RS_DECODER.decode_block(cand)
                break
            except FdtDumpError:
                continue
        if decoded_blk is None and copies >= 3:
            voted = _bitwise_majority(blk_copies)
            decoded_blk, errs_used = _RS_DECODER.decode_block(voted)
            majority_fallbacks += 1
        if decoded_blk is None:
            raise FdtDumpError(f"failed to RS-decode block {blk_idx}/{block_count}")
        decoded_chunks.append(decoded_blk)
        total_rs_errors_corrected += errs_used
        if errs_used > max_block_errors:
            max_block_errors = errs_used

    comp_stream = b"".join(decoded_chunks)[: hdr["comp_len"]]
    if len(comp_stream) != hdr["comp_len"]:
        raise FdtDumpError("decoded RS stream shorter than comp_len")
    raw_fdt = _lzss_decompress(comp_stream, hdr["raw_len"])
    return raw_fdt, {
        "source_format": "Y7FDTBIN v1",
        "cntfrq_el0_hz": hdr["cntfrq_el0"],
        "raw_len": hdr["raw_len"],
        "comp_len": hdr["comp_len"],
        "block_count": block_count,
        "copies": copies,
        "rs_errors_corrected": total_rs_errors_corrected,
        "rs_max_block_errors": max_block_errors,
        "rs_majority_fallbacks": majority_fallbacks,
    }


def _decode_v2_group(
    raw_pstore: bytes,
    base: int,
    parity: int,
    *,
    asymmetric_map: bool,
) -> tuple[list[bytes], int, int, int, int]:
    streams = [bytearray(Y7FDT_RS_N), bytearray(Y7FDT_RS_N), bytearray(Y7FDT_RS_N)]
    eras: list[list[int]] = [[], [], []]
    margins = [[9999] * Y7FDT_RS_N, [9999] * Y7FDT_RS_N, [9999] * Y7FDT_RS_N]
    bit_fixes = 0
    golay_eras = 0
    for i in range(Y7FDT_RS_N):
        off = base + i * 6
        g0_cw = raw_pstore[off] | (raw_pstore[off + 1] << 8) | (raw_pstore[off + 2] << 16)
        g1_cw = raw_pstore[off + 3] | (raw_pstore[off + 4] << 8) | (raw_pstore[off + 5] << 16)
        if asymmetric_map:
            m0, d0 = _GOLAY_DECODER.decode24_soft_margin(g0_cw)
            m1, d1 = _GOLAY_DECODER.decode24_soft_margin(g1_cw)
        else:
            m0, er0, bf0 = _GOLAY_DECODER.decode24(g0_cw)
            m1, er1, bf1 = _GOLAY_DECODER.decode24(g1_cw)
            bit_fixes += bf0 + bf1
            d0 = 0 if er0 else 9999
            d1 = 0 if er1 else 9999
        a = m0 & 0xFF
        b = ((m0 >> 8) & 0x0F) | ((m1 & 0x0F) << 4)
        c = (m1 >> 4) & 0xFF
        s0, s1, s2 = i % 3, (i + 1) % 3, (i + 2) % 3
        streams[s0][i] = a
        streams[s1][i] = b
        streams[s2][i] = c
        if asymmetric_map:
            if d0 < margins[s0][i]:
                margins[s0][i] = d0
            if d0 < margins[s1][i]:
                margins[s1][i] = d0
            if d1 < margins[s1][i]:
                margins[s1][i] = d1
            if d1 < margins[s2][i]:
                margins[s2][i] = d1
        else:
            if d0 == 0:
                golay_eras += 1
                eras[s0].append(i)
                eras[s1].append(i)
            if d1 == 0:
                golay_eras += 1
                if i not in eras[s1]:
                    eras[s1].append(i)
                eras[s2].append(i)

    group_msgs: list[bytes] = []
    rs_errs = 0
    erasure_fallbacks = 0
    for r in range(3):
        cw_bytes = bytes(streams[r])
        dec_msg: bytes | None = None
        errs = 0
        if not asymmetric_map:
            try:
                dec_msg, errs = _RS_DECODER.decode_block(cw_bytes, parity=parity)
            except FdtDumpError:
                erasure_fallbacks += 1
                cand_eras = eras[r] if len(eras[r]) <= parity else eras[r][:parity]
                dec_msg, errs = _RS_DECODER.decode_block(
                    cw_bytes, parity=parity, erasures=cand_eras
                )
        else:
            order = sorted(range(Y7FDT_RS_N), key=lambda idx: margins[r][idx])
            last_exc: FdtDumpError | None = None
            for k_eras in range(0, max(1, parity - 7), 4):
                if k_eras > 0:
                    erasure_fallbacks = max(erasure_fallbacks, 1)
                try:
                    dec_msg, errs = _RS_DECODER.decode_block(
                        cw_bytes, parity=parity, erasures=order[:k_eras]
                    )
                    break
                except FdtDumpError as exc:
                    last_exc = exc
            if dec_msg is None:
                assert last_exc is not None
                raise last_exc
        rs_errs += errs
        group_msgs.append(dec_msg)
    return group_msgs, bit_fixes, golay_eras, rs_errs, erasure_fallbacks


def _recover_v2_payload(
    raw_pstore: bytes,
    payload_off: int,
    hdr: dict[str, Any],
) -> tuple[bytes, dict[str, Any]]:
    block_count = hdr["block_count"]
    rs_k = hdr["rs_k"]
    parity = Y7FDT_RS_N - rs_k
    group_count = block_count // 3
    group_stride = Y7FDT_RS_N * 6
    need_end = payload_off + group_count * group_stride
    if need_end > len(raw_pstore):
        raise FdtDumpError(
            f"truncated Y7FDTBIN v2 payload: need {need_end} bytes, got {len(raw_pstore)}"
        )

    decoded_chunks: list[bytes] = []
    golay_bit_fixes = 0
    golay_erasures = 0
    rs_errors_corrected = 0
    rs_erasure_fallbacks = 0
    asymmetric_map_fallbacks = 0

    for g in range(group_count):
        base = payload_off + g * group_stride
        try:
            msgs, bf, ge, re, ef = _decode_v2_group(
                raw_pstore, base, parity, asymmetric_map=False
            )
        except FdtDumpError:
            asymmetric_map_fallbacks += 1
            msgs, bf, ge, re, ef = _decode_v2_group(
                raw_pstore, base, parity, asymmetric_map=True
            )
        decoded_chunks.extend(msgs)
        golay_bit_fixes += bf
        golay_erasures += ge
        rs_errors_corrected += re
        rs_erasure_fallbacks += ef

    comp_stream = b"".join(decoded_chunks)[: hdr["comp_len"]]
    if len(comp_stream) != hdr["comp_len"]:
        raise FdtDumpError("decoded v2 RS stream shorter than comp_len")
    try:
        raw_fdt = lzma.decompress(comp_stream, format=lzma.FORMAT_ALONE)
    except lzma.LZMAError as exc:
        raise FdtDumpError(f"LZMA1 decompression failed: {exc}") from exc
    if len(raw_fdt) != hdr["raw_len"]:
        raise FdtDumpError(
            f"LZMA1 output length mismatch: got {len(raw_fdt)}, expected {hdr['raw_len']}"
        )
    return raw_fdt, {
        "source_format": "Y7FDTBIN v2",
        "cntfrq_el0_hz": hdr["cntfrq_el0"],
        "raw_len": hdr["raw_len"],
        "comp_len": hdr["comp_len"],
        "block_count": block_count,
        "rs_k": rs_k,
        "rs_parity": parity,
        "golay_bit_fixes": golay_bit_fixes,
        "golay_erasures": golay_erasures,
        "rs_errors_corrected": rs_errors_corrected,
        "rs_erasure_fallbacks": rs_erasure_fallbacks,
        "asymmetric_map_fallbacks": asymmetric_map_fallbacks,
    }


def recover_live_fdt_from_pstore(raw_pstore: bytes) -> tuple[bytes, dict[str, Any]]:
    """Recover lossless FDT blob and live CNTFRQ_EL0 from noisy pstore binary dump."""
    payload_off, hdr = _find_y7fdt_header_region(raw_pstore)
    if hdr["version"] == 2:
        raw_fdt, rec_meta = _recover_v2_payload(raw_pstore, payload_off, hdr)
    else:
        raw_fdt, rec_meta = _recover_v1_payload(raw_pstore, payload_off, hdr)
    actual_sha = hashlib.sha256(raw_fdt).digest()
    if actual_sha != hdr["sha256"]:
        raise FdtDumpError(
            f"recovered FDT SHA-256 mismatch: {actual_sha.hex()} != {hdr['sha256'].hex()}"
        )
    summary = summarize_fdt(raw_fdt)
    rec_meta["sha256_verified"] = True
    summary["recovery"] = rec_meta
    return raw_fdt, summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="Raw FDT or Y7FDTDMP v1 capture file")
    parser.add_argument("--recover-pstore", type=Path, help="Recover lossless Y7FDTBIN dump from pstore raw capture")
    parser.add_argument("--compare", type=Path, help="Optional second capture file required to match --input SHA-256")
    parser.add_argument("--allow-raw", action="store_true", help="Allow inspecting raw FDT without Y7FDTDMP envelope")
    parser.add_argument("--json-out", type=Path, help="Optional JSON report output path")
    parser.add_argument("--wrap-raw", action="store_true",
                        help="Wrap an unmodified raw FDT in the checksummed Y7FDTDMP v1 envelope")
    parser.add_argument("--output", type=Path, help="Output path required with --wrap-raw or --recover-pstore")
    parser.add_argument("--cntfrq-out", type=Path, help="Optional output file to record recovered CNTFRQ_EL0 JSON")
    args = parser.parse_args(argv)
    try:
        if args.recover_pstore is not None:
            if args.output is None:
                raise FdtDumpError("--output is required with --recover-pstore")
            pstore_bytes = args.recover_pstore.read_bytes()
            raw_fdt, report = recover_live_fdt_from_pstore(pstore_bytes)
            wrapped = pack_dump(raw_fdt)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_bytes(wrapped)
            report["dump_version"] = VERSION
            report["payload_crc32"] = f"{zlib.crc32(raw_fdt) & 0xFFFFFFFF:08x}"
            report["envelope_bytes"] = len(wrapped)
            report["output"] = str(args.output)
            if args.cntfrq_out is not None:
                args.cntfrq_out.parent.mkdir(parents=True, exist_ok=True)
                args.cntfrq_out.write_text(
                    json.dumps(
                        {
                            "cntfrq_el0_hz": report["recovery"]["cntfrq_el0_hz"],
                            "fdt_sha256": report["fdt_sha256"],
                            "source_pstore": str(args.recover_pstore),
                        },
                        indent=2,
                    )
                    + "\n",
                    encoding="utf-8",
                )
        elif args.input is None:
            raise FdtDumpError("either --input or --recover-pstore is required")
        elif args.wrap_raw:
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
