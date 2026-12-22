#!/usr/bin/env python3
"""Host-side mailbox / UNXNFAT1 boundary contract tests.

This is a deterministic protocol model of the TB321FU 0006 consumer rules
after the T2 hardening (64 MiB Payload_Reserved window, bounded mailbox
fields, eager chunk table validation). It does not execute EDK2 firmware;
it keeps the malformed-input matrix reproducible and cross-checks that the
board memory map and the 0006 patch constants stay in sync.
"""
from __future__ import annotations

import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MEMORY_MAP = ROOT / 'port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/MemoryMapLib/MemoryMapLib.c'
PATCH_0006 = ROOT / 'port/tb321fu/firmware/patches/0006-unixnu-ramdisk-embedded-payload-mailbox.patch'

MAILBOX_MAGIC = 0x314B44524E584E55
MAILBOX_BASE = 0xA70FF000
MAILBOX_SIZE = 0x1000
PAYLOAD_WINDOW_BASE = 0xAC400000
PAYLOAD_WINDOW_BYTES = 0x04000000
PAYLOAD_WINDOW_END = PAYLOAD_WINDOW_BASE + PAYLOAD_WINDOW_BYTES
PACKED_HEADER_SIZE = 24
PACKED_CHUNK_SIZE = 1024 * 1024
PACKED_MAX_LOGICAL_BYTES = 1024 * 1024 * 1024
PACKED_MAX_CHUNKS = 1024
PACKED_MAGIC = b'UNXNFAT1'

CHECKS = 0


def check(condition: bool, message: str) -> None:
    global CHECKS
    CHECKS += 1
    if not condition:
        raise AssertionError(message)


def mailbox_error(words: tuple[int, int, int], payload_head: bytes = PACKED_MAGIC) -> str | None:
    magic, base, length = words
    if magic != MAILBOX_MAGIC:
        return 'bad_magic'
    if base < PAYLOAD_WINDOW_BASE or base >= PAYLOAD_WINDOW_END:
        return 'base_out_of_window'
    if (base & 0x7) != 0:
        return 'base_unaligned'
    if length < PACKED_HEADER_SIZE:
        return 'length_too_small'
    if length > PAYLOAD_WINDOW_END - base:
        return 'end_outside_window'
    if payload_head[:8] != PACKED_MAGIC:
        return 'bad_payload_magic'
    return None


def packed_error(data: bytes, source_len: int | None = None) -> str | None:
    if source_len is None:
        source_len = len(data)
    if source_len < PACKED_HEADER_SIZE or len(data) < PACKED_HEADER_SIZE:
        return 'truncated_header'
    magic, logical, chunk_size, count = struct.unpack_from('<8sQII', data, 0)
    if magic != PACKED_MAGIC:
        return 'bad_magic'
    if chunk_size != PACKED_CHUNK_SIZE:
        return 'chunk_size'
    if logical == 0:
        return 'logical_zero'
    if logical > PACKED_MAX_LOGICAL_BYTES:
        return 'logical_too_large'
    if logical % 512 != 0:
        return 'logical_unaligned'
    if count == 0 or count > PACKED_MAX_CHUNKS:
        return 'chunk_count_range'
    if count != (logical + PACKED_CHUNK_SIZE - 1) // PACKED_CHUNK_SIZE:
        return 'chunk_count_mismatch'
    table_end = PACKED_HEADER_SIZE + count * 8
    if table_end > source_len:
        return 'table_out_of_bounds'
    if len(data) < table_end:
        return 'table_truncated'
    previous_end = table_end
    for index in range(count):
        offset, length = struct.unpack_from('<II', data, PACKED_HEADER_SIZE + index * 8)
        chunk_end = offset + length
        if offset < table_end:
            return 'chunk_points_header_or_table'
        if length < 8:
            return 'chunk_length_too_small'
        if chunk_end > source_len:
            return 'chunk_out_of_bounds'
        if offset < previous_end:
            return 'chunk_overlap_or_order'
        previous_end = chunk_end
    return None


def packed_header(logical: int, count: int, *, magic: bytes = PACKED_MAGIC,
                  chunk_size: int = PACKED_CHUNK_SIZE) -> bytes:
    return struct.pack('<8sQII', magic, logical, chunk_size, count)


def table_entry(offset: int, length: int) -> bytes:
    return struct.pack('<II', offset, length)


def test_source_consistency() -> None:
    memory_map = MEMORY_MAP.read_text(encoding='utf-8')
    patch = PATCH_0006.read_text(encoding='utf-8')

    def region(name: str) -> tuple[int, int]:
        match = re.search(
            r'\{"' + re.escape(name) + r'",\s*(0x[0-9A-Fa-f]+),\s*(0x[0-9A-Fa-f]+),',
            memory_map)
        check(match is not None, f'missing memory map region {name}')
        return int(match.group(1), 16), int(match.group(2), 16)

    payload_base, payload_size = region('Payload_Reserved')
    mailbox_base, mailbox_size = region('Mailbox_Reserved')
    check(payload_base == PAYLOAD_WINDOW_BASE, 'Payload_Reserved base drifted')
    check(payload_size == PAYLOAD_WINDOW_BYTES, 'Payload_Reserved size drifted')
    check(mailbox_base == MAILBOX_BASE, 'Mailbox_Reserved base drifted')
    check(mailbox_size == MAILBOX_SIZE, 'Mailbox_Reserved size drifted')
    check(payload_base + payload_size == PAYLOAD_WINDOW_END, 'Payload_Reserved end mismatch')
    check(mailbox_base + mailbox_size == 0xA7100000, 'Mailbox_Reserved adjacency mismatch')

    for token in (
        '#define PAYLOAD_WINDOW_BASE       0xAC400000ULL',
        '#define PAYLOAD_WINDOW_BYTES      0x04000000ULL',
        '#define MAILBOX_MAGIC             0x314B44524E584E55ULL',
        '#define PACKED_MAX_CHUNKS         1024U',
        'ValidatePayloadMailbox',
        'ValidatePackedTable',
    ):
        check(token in patch, f'0006 patch missing hardened token: {token}')
    check('256ULL * 1024 * 1024' not in patch, '0006 patch still accepts the 256 MiB legacy limit')
    check('Mailbox[1] != 0' not in patch, '0006 patch still uses unvalidated nonzero-pointer test')


def test_mailbox_rejections() -> None:
    cases = [
        ('absent mailbox magic', (0, PAYLOAD_WINDOW_BASE, 64), 'bad_magic'),
        ('wrong mailbox magic', (MAILBOX_MAGIC ^ 1, PAYLOAD_WINDOW_BASE, 64), 'bad_magic'),
        ('base zero', (MAILBOX_MAGIC, 0, 64), 'base_out_of_window'),
        ('base below window', (MAILBOX_MAGIC, PAYLOAD_WINDOW_BASE - 8, 64), 'base_out_of_window'),
        ('base at window end', (MAILBOX_MAGIC, PAYLOAD_WINDOW_END, 64), 'base_out_of_window'),
        ('base past window end', (MAILBOX_MAGIC, PAYLOAD_WINDOW_END + 8, 64), 'base_out_of_window'),
        ('unaligned base', (MAILBOX_MAGIC, PAYLOAD_WINDOW_BASE + 4, 64), 'base_unaligned'),
        ('length below header', (MAILBOX_MAGIC, PAYLOAD_WINDOW_BASE, 23), 'length_too_small'),
        ('length 64 MiB + 1', (MAILBOX_MAGIC, PAYLOAD_WINDOW_BASE, PAYLOAD_WINDOW_BYTES + 1), 'end_outside_window'),
        ('length u64 max', (MAILBOX_MAGIC, PAYLOAD_WINDOW_BASE, 0xFFFFFFFFFFFFFFFF), 'end_outside_window'),
        ('shifted base overruns end', (MAILBOX_MAGIC, PAYLOAD_WINDOW_BASE + 4096, PAYLOAD_WINDOW_BYTES - 4095), 'end_outside_window'),
        ('base u64 max', (MAILBOX_MAGIC, 0xFFFFFFFFFFFFFFF8, 64), 'base_out_of_window'),
    ]
    for name, words, expected in cases:
        error = mailbox_error(words)
        check(error == expected, f'mailbox {name}: got {error}, want {expected}')
    bad_magic = mailbox_error((MAILBOX_MAGIC, PAYLOAD_WINDOW_BASE, 64), b'UNXNFAT2')
    check(bad_magic == 'bad_payload_magic', f'bad payload magic: {bad_magic}')
    check(mailbox_error((MAILBOX_MAGIC, PAYLOAD_WINDOW_BASE, 128 * 1024 * 1024)) == 'end_outside_window',
          'legacy 256 MiB-class mailbox length must be rejected')


def test_mailbox_boundaries() -> None:
    valid_cases = [
        ('full 64 MiB window at base', (MAILBOX_MAGIC, PAYLOAD_WINDOW_BASE, PAYLOAD_WINDOW_BYTES)),
        ('base + one page full remaining', (MAILBOX_MAGIC, PAYLOAD_WINDOW_BASE + 4096, PAYLOAD_WINDOW_BYTES - 4096)),
        ('minimum header length', (MAILBOX_MAGIC, PAYLOAD_WINDOW_BASE, PACKED_HEADER_SIZE)),
        ('last aligned page', (MAILBOX_MAGIC, PAYLOAD_WINDOW_END - 4096, 4096)),
        ('last aligned 24-byte header', (MAILBOX_MAGIC, PAYLOAD_WINDOW_END - 24, 24)),
    ]
    for name, words in valid_cases:
        error = mailbox_error(words)
        check(error is None, f'mailbox valid case {name} rejected: {error}')


def test_packed_rejections() -> None:
    header = packed_header(PACKED_CHUNK_SIZE, 1)
    table = table_entry(32, 16)
    body = b'\x00' * 16
    valid = header + table + body
    check(packed_error(valid) is None, 'valid minimal packed fixture rejected')
    cases = [
        ('truncated header', b'UNXNFAT1' + b'\x00' * 8, None, 'truncated_header'),
        ('bad magic', packed_header(PACKED_CHUNK_SIZE, 1, magic=b'UNXNFAT2') + table + body, None, 'bad_magic'),
        ('wrong chunk size', packed_header(PACKED_CHUNK_SIZE, 1, chunk_size=4096) + table + body, None, 'chunk_size'),
        ('logical zero', packed_header(0, 1) + table + body, None, 'logical_zero'),
        ('logical over 1 GiB', packed_header(PACKED_MAX_LOGICAL_BYTES + PACKED_CHUNK_SIZE, 1025) + table + body, None, 'logical_too_large'),
        ('logical not sector aligned', packed_header(PACKED_CHUNK_SIZE + 1, 2) + table + table_entry(48, 16) + body, None, 'logical_unaligned'),
        ('chunk count zero', packed_header(PACKED_CHUNK_SIZE, 0) + b'\x00' * 16, None, 'chunk_count_range'),
        ('chunk count mismatch', packed_header(2 * PACKED_CHUNK_SIZE, 1) + table + body, None, 'chunk_count_mismatch'),
        ('table exceeds source', valid, 31, 'table_out_of_bounds'),
        ('chunk offset points into header', header + table_entry(16, 16) + body, None, 'chunk_points_header_or_table'),
        ('chunk offset points into table', header + table_entry(24, 16) + body, None, 'chunk_points_header_or_table'),
        ('chunk length below 8', header + table_entry(32, 7) + body, None, 'chunk_length_too_small'),
        ('chunk end beyond source', header + table_entry(32, 100) + body, None, 'chunk_out_of_bounds'),
        ('chunk offset u32 overflow', header + table_entry(0xFFFFFFF0, 0x20) + body, None, 'chunk_out_of_bounds'),
        ('duplicate overlapping chunk', packed_header(2 * PACKED_CHUNK_SIZE, 2) + table_entry(40, 16) + table_entry(40, 16) + b'\x00' * 32, None, 'chunk_overlap_or_order'),
        ('partial overlap', packed_header(2 * PACKED_CHUNK_SIZE, 2) + table_entry(40, 16) + table_entry(48, 16) + b'\x00' * 32, None, 'chunk_overlap_or_order'),
        ('out of order chunks', packed_header(2 * PACKED_CHUNK_SIZE, 2) + table_entry(56, 16) + table_entry(40, 16) + b'\x00' * 40, None, 'chunk_overlap_or_order'),
    ]
    for name, data, source_len, expected in cases:
        error = packed_error(data, source_len)
        check(error == expected, f'packed {name}: got {error}, want {expected}')


def test_packed_boundaries() -> None:
    two = packed_header(2 * PACKED_CHUNK_SIZE, 2) + table_entry(40, 16) + table_entry(56, 16) + b'\x00' * 32
    check(packed_error(two) is None, 'valid 2-chunk packed fixture rejected')

    logical = PACKED_MAX_LOGICAL_BYTES
    count = PACKED_MAX_CHUNKS
    table_end = PACKED_HEADER_SIZE + count * 8
    entries = bytearray()
    offset = table_end
    for _ in range(count):
        entries += table_entry(offset, 8)
        offset += 8
    max_fixture = packed_header(logical, count) + bytes(entries) + b'\x00' * (offset - table_end)
    check(packed_error(max_fixture) is None, 'valid max 1 GiB / 1024 chunk fixture rejected')

    # A stalled/gap layout is legal structurally; overlap/order is what is rejected.
    gap = packed_header(PACKED_CHUNK_SIZE, 1) + table_entry(40, 8) + b'\x00' * 16
    check(packed_error(gap) is None, 'non-overlapping gap should be structurally valid')
    check(packed_error(max_fixture, source_len=len(max_fixture) - 1) == 'chunk_out_of_bounds',
          'last chunk end must equal >= source boundary')


def main() -> int:
    test_source_consistency()
    test_mailbox_rejections()
    test_mailbox_boundaries()
    test_packed_rejections()
    test_packed_boundaries()
    print(f'PASS: {CHECKS} mailbox boundary checks')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
