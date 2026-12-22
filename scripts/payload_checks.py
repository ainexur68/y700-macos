#!/usr/bin/env python3
"""Host-side checks for the TB321FU payload ADT and packed Data seed.

DarwinBoot (pinned commit 5243c68ec332a227fe3680cd5da6d5a0e127035c,
`DarwinBootPkg/Driver/DarwinBoot.c` AdtNode and `PackedRamdisk.h`
RamdiskLayout) selects the ramdisk expansion mode from the property name in
`/chosen/memory-map`:

* `PackedRAMDisk` sets KeepPacked = TRUE, so `Boot()` allocates only the
  compressed input size and the native sparse block driver expands the
  DBRDISK1 extents on demand.
* `RAMDisk` leaves KeepPacked = FALSE, so `Boot()` requests the complete
  expanded size (the Data seed's logical size is 120 GiB) and the allocation
  cannot fit the 5 GiB owned-memory window.  It fails with `boot refused`
  before `DarwinEnter`/XNU.

This module parses the flat ADT layout produced by
`upstream/UniXNU/scripts/unixnu/devicetree.py` `node()` and validates the
DBRDISK1 container with the same rules as `RamdiskLayout`, so builders and
tests fail closed before an image that would die inside `Boot()` is produced.
No device access and no boot-argument changes are involved.
"""
from __future__ import annotations

import struct

DBRDISK_MAGIC = b'DBRDISK1'
EFI_PAGE_SIZE = 4096
SIZE_MAX_LOGICAL = 1 << 40
SIZE_256MB = 256 * 1024 * 1024
MAX_EXTENTS = 65536


class PayloadContractError(ValueError):
    """Raised when the ADT/Data-seed pair violates the DarwinBoot contract."""


def read_adt_nodes(blob: bytes):
    """Decode the flat ADT node layout into ``(props, children)`` tuples."""
    cursor = [0]

    def node():
        if len(blob) - cursor[0] < 8:
            raise PayloadContractError('ADT truncated before node header')
        prop_count, child_count = struct.unpack_from('<II', blob, cursor[0])
        cursor[0] += 8
        props = []
        for _ in range(prop_count):
            if len(blob) - cursor[0] < 36:
                raise PayloadContractError('ADT truncated inside property header')
            raw_name = blob[cursor[0]:cursor[0] + 32]
            if b'\0' not in raw_name:
                raise PayloadContractError('ADT property name is not NUL-terminated')
            key = raw_name.split(b'\0', 1)[0].decode('latin-1')
            cursor[0] += 32
            (size,) = struct.unpack_from('<I', blob, cursor[0])
            cursor[0] += 4
            if size > len(blob) - cursor[0]:
                raise PayloadContractError('ADT property value exceeds blob')
            value = blob[cursor[0]:cursor[0] + size]
            cursor[0] += size
            pad = -size % 4
            if pad > len(blob) - cursor[0]:
                raise PayloadContractError('ADT property padding exceeds blob')
            cursor[0] += pad
            props.append((key, value))
        children = [node() for _ in range(child_count)]
        return props, children

    root = node()
    if cursor[0] != len(blob):
        raise PayloadContractError(f'ADT trailing bytes: parsed {cursor[0]} of {len(blob)}')
    return root


def adt_name_of(node) -> str:
    for key, value in node[0]:
        if key == 'name':
            return value.rstrip(b'\0').decode('latin-1')
    return ''


def adt_chosen(root):
    matches = [child for child in root[1] if adt_name_of(child) == 'chosen']
    if len(matches) != 1:
        raise PayloadContractError(f'ADT requires exactly one /chosen node, found {len(matches)}')
    return matches[0]


def memory_map_properties(adt: bytes) -> list[tuple[str, bytes]]:
    """Return the property list of ``/chosen/memory-map`` (without ``name``)."""
    root = read_adt_nodes(adt)
    chosen = adt_chosen(root)
    maps = [child for child in chosen[1] if adt_name_of(child) == 'memory-map']
    if len(maps) != 1:
        raise PayloadContractError(
            f'/chosen requires exactly one memory-map node, found {len(maps)}')
    return [(key, value) for key, value in maps[0][0] if key != 'name']


def chosen_values(adt: bytes) -> dict[str, bytes]:
    """Return ``/chosen`` properties as a name -> value mapping."""
    root = read_adt_nodes(adt)
    chosen = adt_chosen(root)
    return {key: value for key, value in chosen[0] if key != 'name'}


def inspect_data_seed(seed: bytes) -> dict:
    """Validate a Data seed against DarwinBoot ``RamdiskLayout()``.

    Returns a summary; raises ``PayloadContractError`` for a malformed
    DBRDISK1 container or an input larger than DarwinBoot's 256 MiB bound.
    """
    size = len(seed)
    if size > SIZE_256MB:
        raise PayloadContractError(
            f'Data seed {size} bytes exceeds the DarwinBoot 256 MiB input bound')
    if size < 8 or seed[:8] != DBRDISK_MAGIC:
        return {'packed': False, 'format': 'dense', 'bytes': size,
                'logical_bytes': size, 'extents': 0, 'version': None, 'page': None}
    if size < 32:
        raise PayloadContractError('DBRDISK1 seed is shorter than its 32-byte header')
    version, page, logical, count = struct.unpack_from('<IIQQ', seed, 8)
    if version != 1 or page != EFI_PAGE_SIZE:
        raise PayloadContractError(
            f'DBRDISK1 unsupported version/page {version}/{page}')
    if logical == 0 or logical > SIZE_MAX_LOGICAL or logical % EFI_PAGE_SIZE:
        raise PayloadContractError(f'DBRDISK1 logical size {logical:#x} is invalid')
    if count > MAX_EXTENTS or count > (size - 32) // 16:
        raise PayloadContractError(f'DBRDISK1 extent count {count} exceeds the input')
    cursor = 32 + count * 16
    previous_end = 0
    for index in range(count):
        offset, length = struct.unpack_from('<QQ', seed, 32 + index * 16)
        if (length == 0 or (offset | length) % EFI_PAGE_SIZE or offset < previous_end or
                offset > logical or length > logical - offset or length > size - cursor):
            raise PayloadContractError(f'DBRDISK1 extent {index} is invalid')
        previous_end = offset + length
        cursor += length
    if cursor != size:
        raise PayloadContractError(
            f'DBRDISK1 payload is {size} bytes but extents describe {cursor}')
    return {'packed': True, 'format': 'DBRDISK1', 'bytes': size,
            'logical_bytes': logical, 'extents': count, 'version': version, 'page': page}


def verify_data_ramdisk(adt: bytes, seed: bytes) -> dict:
    """Fail closed unless the ADT declares PackedRAMDisk and the seed is DBRDISK1."""
    memory = memory_map_properties(adt)
    names = [key for key, _ in memory]
    if 'RAMDisk' in names:
        raise PayloadContractError(
            '/chosen/memory-map declares RAMDisk; DarwinBoot would expand the packed '
            'Data seed densely and request its full logical size')
    packed = [value for key, value in memory if key == 'PackedRAMDisk']
    if len(packed) != 1:
        raise PayloadContractError(
            f'/chosen/memory-map requires exactly one PackedRAMDisk property, found {len(packed)}')
    if packed[0] != bytes(16):
        raise PayloadContractError('PackedRAMDisk handoff value must be 16 zero bytes before boot')
    seed_info = inspect_data_seed(seed)
    if not seed_info['packed']:
        raise PayloadContractError(
            'PackedRAMDisk ADT requires a DBRDISK1 packed Data seed')
    return {'property': 'PackedRAMDisk', 'logical_bytes': seed_info['logical_bytes'],
            'extents': seed_info['extents'], 'bytes': seed_info['bytes']}
