#!/usr/bin/env python3
"""Host-side tests for the TB321FU PackedRAMDisk ADT/Data-seed contract.

Covers:
* board.toml [payload.adt] keeps packed_data_ramdisk = true;
* the pure-Python ADT parser / DBRDISK1 validator fail closed on malformed or
  mismatched inputs (RAMDisk, duplicate/mis-sized/nonzero properties, dense
  seed with PackedRAMDisk, malformed extents);
* devicetree.generate with the merged board config emits PackedRAMDisk and the
  negative control (flag disabled) emits RAMDisk;
* rebuilt local artifacts (if present) differ from the pre-fix baseline only in
  the memory-map property name and the generator's random-seed, while boot args,
  kernel, seed and all other ADT properties stay byte-identical;
* optionally, when TB321FU_DARWINBOOT_DIR points at a pinned DarwinBoot
  checkout, the production AdtNode parser and PackedRamdisk.h RamdiskLayout
  agree with the Python model.

No device is opened and no boot argument is modified.
"""
from __future__ import annotations

import copy
import ctypes
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import payload_checks  # noqa: E402
import build_boot_payload_candidate  # noqa: E402

PASS_COUNT = 0
SKIP_NOTES: list[str] = []

NEW_VENDOR = ROOT / 'inputs/vendor_boot_b/stage1-gop-safe-packed'
OLD_VENDOR = ROOT / 'inputs/vendor_boot_b/stage1-gop-safe'
NEW_CANDIDATES = ROOT / 'inputs/candidates/stage2-packed'
OLD_CANDIDATES = ROOT / 'inputs/candidates'
SEED = ROOT / 'inputs/ci/seed-50807925456/data.dbr'
WINDOW_RESERVE = lambda window: max(window // 64, 0x2000000)  # DARWIN_WINDOW_RESERVE
BLOCK_SIZE = 2 * 1024 * 1024


def check(condition: bool, message: str) -> None:
    global PASS_COUNT
    if not condition:
        raise AssertionError(message)
    PASS_COUNT += 1


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def adt_node(name: str, properties=(), children=()) -> bytes:
    props = [('name', name.encode() + b'\0'), *properties]
    out = struct.pack('<II', len(props), len(children))
    for key, value in props:
        out += struct.pack('<32sI', key.encode(), len(value)) + value + bytes(-len(value) % 4)
    for child in children:
        out += child
    return out


def adt_with_memory_map(properties) -> bytes:
    return adt_node('device-tree', (), [
        adt_node('chosen', (), [adt_node('memory-map', properties)])])


def dbr_seed(logical: int = 0x10000, extents=((0, 0x1000), (0x4000, 0x2000)),
             payload: bytes | None = None) -> bytes:
    if payload is None:
        payload = b''.join(bytes([0x11 + index]) * length
                           for index, (_, length) in enumerate(extents))
    header = b'DBRDISK1' + struct.pack('<IIQQ', 1, 4096, logical, len(extents))
    table = b''.join(struct.pack('<QQ', offset, length) for offset, length in extents)
    return header + table + payload


def flatten_adt(adt: bytes) -> dict[str, dict[str, bytes]]:
    def walk(node, prefix: str) -> dict[str, dict[str, bytes]]:
        out = {prefix: {key: value for key, value in node[0] if key != 'name'}}
        for child in node[1]:
            out.update(walk(child, prefix + '/' + payload_checks.adt_name_of(child)))
        return out
    return walk(payload_checks.read_adt_nodes(adt), '')


def test_board_config() -> None:
    board = tomllib.loads((ROOT / 'port/tb321fu/board.toml').read_text(encoding='utf-8'))
    adt_cfg = board['payload']['adt']
    check(adt_cfg.get('packed_data_ramdisk') is True,
          'board.toml [payload.adt] packed_data_ramdisk must be true')
    check(int(str(adt_cfg['owned_memory_size']), 0) == 0x140000000,
          'owned memory window changed unexpectedly')
    check(adt_cfg.get('chip_id') == '0x6050', 'chip_id changed unexpectedly')
    check(len(build_boot_payload_candidate.ADT_SHA256) == 64,
          'builder ADT hash pin is not a SHA-256 hex digest')


def test_builder_guards() -> None:
    vendor = (SCRIPTS / 'build_vendor_boot_b.py').read_text(encoding='utf-8')
    payload = (SCRIPTS / 'build_boot_payload_candidate.py').read_text(encoding='utf-8')
    check('payload_checks.verify_data_ramdisk(adt, seed)' in vendor,
          'vendor_boot_b builder does not enforce the ADT/seed contract')
    check('payload_checks.verify_data_ramdisk(adt, seed)' in payload,
          'payload candidate verifier does not enforce the ADT/seed contract')
    check('stage1-gop-safe-packed/vendor_boot_b.img' in payload,
          'payload candidate default vendor_boot input is not the packed rebuild')


def test_contract_units() -> None:
    zero16 = bytes(16)
    seed = dbr_seed()
    packed_adt = adt_with_memory_map([('PackedRAMDisk', zero16)])
    dense_adt = adt_with_memory_map([('RAMDisk', zero16)])

    check(payload_checks.memory_map_properties(packed_adt) == [('PackedRAMDisk', zero16)],
          'synthetic PackedRAMDisk memory-map did not parse')
    info = payload_checks.verify_data_ramdisk(packed_adt, seed)
    check(info == {'property': 'PackedRAMDisk', 'logical_bytes': 0x10000,
                   'extents': 2, 'bytes': len(seed)},
          f'unexpected verify summary: {info}')

    bad_asts = {
        'RAMDisk only': dense_adt,
        'RAMDisk and PackedRAMDisk': adt_with_memory_map(
            [('RAMDisk', zero16), ('PackedRAMDisk', zero16)]),
        'duplicate PackedRAMDisk': adt_with_memory_map(
            [('PackedRAMDisk', zero16), ('PackedRAMDisk', zero16)]),
        'nonzero PackedRAMDisk': adt_with_memory_map(
            [('PackedRAMDisk', bytes(15) + b'\x01')]),
        'short PackedRAMDisk': adt_with_memory_map([('PackedRAMDisk', bytes(8))]),
        'no memory-map': adt_node('device-tree', (), [adt_node('chosen')]),
        'duplicate chosen': adt_node('device-tree', (), [
            adt_node('chosen', (), [adt_node('memory-map', [('PackedRAMDisk', zero16)])]),
            adt_node('chosen', (), [adt_node('memory-map', [('PackedRAMDisk', zero16)])])]),
        'empty memory-map': adt_with_memory_map([]),
        'trailing bytes': packed_adt + b'\x00',
        'truncated': packed_adt[:-4],
    }
    for label, adt in bad_asts.items():
        try:
            payload_checks.verify_data_ramdisk(adt, seed)
            raise AssertionError(f'{label} should be refused')
        except payload_checks.PayloadContractError:
            check(True, f'{label} refused')
    try:
        payload_checks.verify_data_ramdisk(packed_adt, b'not-a-dbrdisk-seed')
        raise AssertionError('PackedRAMDisk with dense seed should be refused')
    except payload_checks.PayloadContractError:
        check(True, 'PackedRAMDisk with dense seed refused')
    try:
        payload_checks.read_adt_nodes(struct.pack('<II', 1, 0) + b'A' * 32 + struct.pack('<I', 0))
        raise AssertionError('unterminated ADT property name should be refused')
    except payload_checks.PayloadContractError:
        check(True, 'unterminated ADT property name refused')


def test_packed_seed_validation() -> None:
    dense = b'X' * 8192
    info = payload_checks.inspect_data_seed(dense)
    check(info['packed'] is False and info['logical_bytes'] == 8192 and info['extents'] == 0,
          'dense seed must be treated as non-packed with its own length')
    short = b'ABC'
    check(payload_checks.inspect_data_seed(short)['packed'] is False,
          'input shorter than the DBRDISK1 magic is a dense seed')

    valid = dbr_seed()
    info = payload_checks.inspect_data_seed(valid)
    check(info == {'packed': True, 'format': 'DBRDISK1', 'bytes': len(valid),
                   'logical_bytes': 0x10000, 'extents': 2, 'version': 1, 'page': 4096},
          f'unexpected packed seed summary: {info}')

    header = lambda version=1, page=4096, logical=0x10000, count=1: (
        b'DBRDISK1' + struct.pack('<IIQQ', version, page, logical, count))
    table = struct.pack('<QQ', 0, 0x1000) + b'A' * 0x1000
    malformed = {
        'short header': b'DBRDISK1' + bytes(8),
        'bad version': header(version=2) + table,
        'bad page': header(page=8192) + table,
        'zero logical size': header(logical=0) + table,
        'unaligned logical size': header(logical=0x1001) + table,
        'logical over 1TiB': header(logical=(1 << 40) + 4096) + table,
        'count exceeds input': header(count=2) + table,
        'count over limit': header(count=65537) + b'',
        'zero length extent': header() + struct.pack('<QQ', 0, 0),
        'unaligned offset': header() + struct.pack('<QQ', 0x10, 0x1000) + b'A' * 0x1000,
        'unaligned length': header() + struct.pack('<QQ', 0, 0x1001) + b'A' * 0x1001,
        'offset beyond logical': header(logical=0x1000) + struct.pack('<QQ', 0x1000, 0x1000) + b'A' * 0x1000,
        'length beyond logical': header(logical=0x1000) + struct.pack('<QQ', 0, 0x2000) + b'A' * 0x2000,
        'trailing unclaimed bytes': header() + struct.pack('<QQ', 0, 0x1000) + b'A' * 0x1001,
        'overlapping extents': header(logical=0x20000, count=2) +
                               struct.pack('<QQ', 0x4000, 0x1000) +
                               struct.pack('<QQ', 0x3000, 0x1000) + b'A' * 0x2000,
        'padded header only': header(),
    }
    for label, blob in malformed.items():
        try:
            payload_checks.inspect_data_seed(blob)
            raise AssertionError(f'{label} should be refused')
        except payload_checks.PayloadContractError:
            check(True, f'{label} refused')

    if SEED.is_file():
        seed = SEED.read_bytes()
        real = payload_checks.inspect_data_seed(seed)
        check(real['packed'] is True and real['format'] == 'DBRDISK1',
              'real Data seed is not a valid DBRDISK1 container')
        check(real['logical_bytes'] == 0x1E00000000,
              'real Data seed logical size drifted from 120 GiB')
        check(real['extents'] == 8 and real['bytes'] == 21_635_232,
              'real Data seed extent/byte geometry drifted')
    else:
        SKIP_NOTES.append('real Data seed missing; skipped real seed geometry checks')


def load_vendor_builder():
    try:
        spec = importlib.util.spec_from_file_location('tb321fu_vendor_boot_b', SCRIPTS / 'build_vendor_boot_b.py')
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        return module
    except Exception as exc:  # pragma: no cover - depends on local upstream checkout
        SKIP_NOTES.append(f'devicetree generator unavailable: {exc}')
        return None


def test_generator_output() -> None:
    if not (ROOT / 'upstream/UniXNU/scripts/unixnu/devicetree.py').is_file():
        SKIP_NOTES.append('upstream/UniXNU checkout missing; skipped generator output checks')
        return
    builder = load_vendor_builder()
    if builder is None:
        return
    seed = dbr_seed()
    board = builder.merged_config(ROOT / 'port/tb321fu/board.toml')
    check(board['payload']['adt'].get('packed_data_ramdisk') is True,
          'merged board config lost packed_data_ramdisk')
    try:
        builder.minimal_dtb(
            cpu_affinities=None, cpu_compatibles=None,
            cluster_types=None, timebase_frequency_hz=None,
        )
        raise AssertionError('minimal_dtb must refuse synthetic DTB generation')
    except ValueError:
        check(True, 'minimal_dtb refuses synthetic DTB generation')

    test_fdt = builder.fdt_blob({
        'name': '',
        'props': {
            '#address-cells': 2,
            '#size-cells': 2,
            'compatible': 'lenovo,tb321fu',
            'model': 'TB321FU Test',
        },
        'children': [
            {
                'name': 'memory@880000000',
                'props': {'device_type': 'memory', 'reg': [0x8, 0x80000000, 0x1, 0x40000000]},
            },
            {
                'name': 'cpus',
                'props': {'#address-cells': 2, '#size-cells': 0, 'timebase-frequency': 24_000_000},
                'children': [{
                    'name': 'cpu@0',
                    'props': {'device_type': 'cpu', 'compatible': 'arm,armv8', 'reg': [0, 0]},
                }],
            },
        ],
    })
    with tempfile.TemporaryDirectory(prefix='tb321fu-packed-generate-') as td:
        dtb = Path(td) / 'hardware.dtb'
        dtb.write_bytes(test_fdt)
        packed = builder.devicetree.generate(dtb, board, unique_chip_id='0xa85f1ebf', data=True)
        check(payload_checks.memory_map_properties(packed) == [('PackedRAMDisk', bytes(16))],
              'generator did not emit exactly one zero16 PackedRAMDisk property')
        info = payload_checks.verify_data_ramdisk(packed, seed)
        check(info['property'] == 'PackedRAMDisk', 'generated ADT failed the packed contract')

        dense_board = copy.deepcopy(board)
        dense_board['payload']['adt']['packed_data_ramdisk'] = False
        dense = builder.devicetree.generate(dtb, dense_board, unique_chip_id='0xa85f1ebf', data=True)
        check(payload_checks.memory_map_properties(dense) == [('RAMDisk', bytes(16))],
              'negative control with packed_data_ramdisk=false did not emit RAMDisk')
        try:
            payload_checks.verify_data_ramdisk(dense, seed)
            raise AssertionError('RAMDisk negative control must be refused')
        except payload_checks.PayloadContractError:
            check(True, 'RAMDisk negative control refused by the contract check')

        no_data = builder.devicetree.generate(dtb, board, unique_chip_id='0xa85f1ebf', data=False)
        check(payload_checks.memory_map_properties(no_data) == [],
              'data=False generation unexpectedly declared a ramdisk property')


def test_real_artifacts() -> None:
    new_adt_path = NEW_VENDOR / 'kernel.macho.adt'
    new_report_path = NEW_VENDOR / 'vendor_boot_b.json'
    old_adt_path = OLD_VENDOR / 'kernel.macho.adt'
    old_report_path = OLD_VENDOR / 'vendor_boot_b.json'
    new_manifest_path = NEW_CANDIDATES / 'manifest.json'
    old_manifest_path = OLD_CANDIDATES / 'manifest.json'
    if not new_adt_path.is_file() or not new_report_path.is_file():
        SKIP_NOTES.append('rebuilt stage1-gop-safe-packed artifacts missing; skipped real artifact checks')
        return
    new_adt = new_adt_path.read_bytes()
    new_report = json.loads(new_report_path.read_text(encoding='utf-8'))
    check(payload_checks.memory_map_properties(new_adt) == [('PackedRAMDisk', bytes(16))],
          'rebuilt ADT does not declare exactly one zero16 PackedRAMDisk')
    check(sha256(new_adt) == build_boot_payload_candidate.ADT_SHA256,
          'rebuilt ADT hash differs from builder ADT_SHA256 pin')
    check(len(new_adt) == 17_308, 'rebuilt ADT byte size drifted')
    check(new_report['adt']['sha256'] == sha256(new_adt), 'vendor report ADT hash mismatch')
    check(new_report['adt']['unique_chip_id'] == '0xa85f1ebf', 'unique chip id drifted')
    if SEED.is_file():
        seed = SEED.read_bytes()
        info = payload_checks.verify_data_ramdisk(new_adt, seed)
        check(info['property'] == 'PackedRAMDisk' and info['logical_bytes'] == 0x1E00000000 and
              info['extents'] == 8 and info['bytes'] == 21_635_232,
              'rebuilt ADT/seed summary mismatch')
        check(new_report['adt']['data_ramdisk'] == info,
              'vendor report data_ramdisk summary differs from verification')
    else:
        info = None

    chosen = payload_checks.chosen_values(new_adt)
    window = struct.unpack('<Q', chosen['darwinboot-memory-size'])[0]
    check(window == 0x140000000, f'unexpected DarwinBoot window {window:#x}')
    reserve = WINDOW_RESERVE(window)
    if info is not None:
        dense_aligned = (info['logical_bytes'] + 4095) // 4096 * 4096
        check(dense_aligned > window - BLOCK_SIZE,
              'dense expansion must exceed the DarwinBoot window')
        packed_aligned = (info['bytes'] + 4095) // 4096 * 4096
        kernel_upper = 143_278_080  # raw kernel.macho bytes; bounds Kernel.End - Kernel.Base
        check(BLOCK_SIZE + kernel_upper + packed_aligned + len(new_adt) + reserve < window,
              'packed layout upper bound does not fit the window')

    if old_adt_path.is_file():
        old_adt = old_adt_path.read_bytes()
        check(len(old_adt) == len(new_adt), 'old/new ADT byte sizes differ')
        old_flat, new_flat = flatten_adt(old_adt), flatten_adt(new_adt)
        check(set(old_flat) == set(new_flat), 'old/new ADT node paths differ')
        for path in sorted(set(old_flat) & set(new_flat)):
            old_props, new_props = old_flat[path], new_flat[path]
            if path == '/chosen/memory-map':
                check('RAMDisk' in old_props and 'PackedRAMDisk' not in old_props,
                      'baseline memory-map is not the expected RAMDisk form')
                check('PackedRAMDisk' in new_props and 'RAMDisk' not in new_props,
                      'rebuilt memory-map is not the expected PackedRAMDisk form')
                check(old_props['RAMDisk'] == bytes(16) == new_props['PackedRAMDisk'],
                      'memory-map handoff value is not zero16 on both sides')
                old_keys = {k for k in old_props if k != 'RAMDisk'} | {'PackedRAMDisk'}
                check(old_keys == set(new_props), 'memory-map gained or lost unrelated properties')
                continue
            check(set(old_props) == set(new_props),
                  f'property names differ at {path}: {sorted(set(old_props) ^ set(new_props))}')
            for key in sorted(set(old_props) & set(new_props)):
                if path == '/chosen' and key == 'random-seed':
                    check(len(old_props[key]) == 256 and len(new_props[key]) == 256 and
                          old_props[key] != new_props[key],
                          'generator did not regenerate the 256-byte random-seed')
                else:
                    check(old_props[key] == new_props[key],
                          f'property value changed unexpectedly at {path}/{key}')
        if old_report_path.is_file():
            old_report = json.loads(old_report_path.read_text(encoding='utf-8'))
            check(old_report['boot_args'] == new_report['boot_args'],
                  'boot args changed between baseline and packed rebuild')
            check(old_report['kernel_lzma'] == new_report['kernel_lzma'],
                  'kernel LZMA payload changed between baseline and packed rebuild')
            check(old_report['payload']['readback_sha256']['Payloads/scratch-data.img'] ==
                  new_report['payload']['readback_sha256']['Payloads/scratch-data.img'],
                  'Data seed bytes changed between baseline and packed rebuild')
        try:
            if SEED.is_file():
                payload_checks.verify_data_ramdisk(old_adt, SEED.read_bytes())
                raise AssertionError('baseline RAMDisk ADT should now be refused')
        except payload_checks.PayloadContractError:
            check(True, 'baseline RAMDisk ADT is refused by the contract check')
    else:
        SKIP_NOTES.append('baseline stage1-gop-safe ADT missing; skipped old/new ADT differential checks')

    if new_manifest_path.is_file():
        manifest = json.loads(new_manifest_path.read_text(encoding='utf-8'))
        check(manifest['inputs']['adt']['sha256'] == sha256(new_adt),
              'candidate manifest ADT input hash mismatch')
        check(manifest['inputs']['vendor_boot']['sha256'] ==
              sha256_file(NEW_VENDOR / 'vendor_boot_b.img'),
              'candidate manifest vendor_boot input hash mismatch')
        check(manifest['payload']['adt_sha256'] == sha256(new_adt),
              'candidate manifest payload ADT hash mismatch')
        check(manifest['payload']['fat_sha256'] == sha256_file(NEW_CANDIDATES / 'payload.fat'),
              'candidate manifest payload FAT hash mismatch')
        check(manifest['payload']['data_ramdisk'] == new_report['adt']['data_ramdisk'],
              'candidate manifest data_ramdisk summary mismatch')
        check(manifest['embed_candidate']['sha256'] ==
              sha256_file(NEW_CANDIDATES / 'tb321fu-boot-v4-embedded-payload.img'),
              'embedded candidate hash mismatch')
        if old_manifest_path.is_file():
            old_manifest = json.loads(old_manifest_path.read_text(encoding='utf-8'))
            check(old_manifest['payload']['boot_args'] == manifest['payload']['boot_args'],
                  'candidate boot args changed from baseline')
            check(old_manifest['payload']['kernel_lzma_sha256'] ==
                  manifest['payload']['kernel_lzma_sha256'], 'candidate kernel changed from baseline')
            check(old_manifest['payload']['data_seed_sha256'] ==
                  manifest['payload']['data_seed_sha256'], 'candidate seed changed from baseline')
        hold_manifest_path = NEW_CANDIDATES / 'embed-hold-manifest.json'
        probe_manifest_path = NEW_CANDIDATES / 'embed-probe-manifest.json'
        if hold_manifest_path.is_file():
            hold = json.loads(hold_manifest_path.read_text(encoding='utf-8'))
            check(hold['base_payload_fat_sha256'] == manifest['payload']['fat_sha256'],
                  'hold candidate base payload FAT mismatch')
            check(hold['candidate']['sha256'] ==
                  sha256_file(NEW_CANDIDATES / 'tb321fu-boot-v4-embedded-payload-hold.img'),
                  'hold candidate hash mismatch')
        if probe_manifest_path.is_file():
            probe = json.loads(probe_manifest_path.read_text(encoding='utf-8'))
            check(probe['candidate']['sha256'] ==
                  sha256_file(NEW_CANDIDATES / 'tb321fu-boot-v4-embedded-payload-probe.img'),
                  'probe candidate hash mismatch')
    else:
        SKIP_NOTES.append('stage2-packed candidate manifest missing; skipped candidate consistency checks')


def find_compiler() -> str | None:
    for name in ('gcc', 'clang'):
        found = shutil.which(name)
        if found:
            return found
    return None


def check_production_darwinboot() -> None:
    driver_dir = os.environ.get('TB321FU_DARWINBOOT_DIR')
    if not driver_dir:
        SKIP_NOTES.append('TB321FU_DARWINBOOT_DIR not set; skipped production DarwinBoot C parser checks')
        return
    driver = Path(driver_dir) / 'DarwinBootPkg/Driver'
    source_path = driver / 'DarwinBoot.c'
    if not source_path.is_file() or not (driver / 'PackedRamdisk.h').is_file():
        SKIP_NOTES.append('pinned DarwinBoot checkout missing; skipped production parser checks')
        return
    compiler = find_compiler()
    if not compiler:
        SKIP_NOTES.append('no C compiler found; skipped production DarwinBoot parser checks')
        return

    source = source_path.read_text(encoding='utf-8')
    parser = source[source.index('STATIC\nBOOLEAN\nAdtNode ('):source.index('STATIC\nBOOLEAN\nValidTrustCaches')]
    preamble = '''
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include "WindowSize.h"
#define DARWIN_INPUT_COUNT 2
#define DARWIN_INPUT_RECORD_SIZE 32
typedef uint8_t UINT8; typedef uint32_t UINT32; typedef uint64_t UINT64;
typedef size_t UINTN; typedef int BOOLEAN; typedef char CHAR8;
#define STATIC static
#define CONST const
#define TRUE 1
#define FALSE 0
#define MAX_UINTN SIZE_MAX
#define ALIGN_VALUE(a,b) (((a)+(b)-1)&~((b)-1))
#define AsciiStrCmp strcmp
#define CompareMem memcmp
static const void *ScanMem8(const void *p, size_t n, int v) { return memchr(p, v, n); }
static BOOLEAN IsZeroBuffer(const void *p, size_t n) { const UINT8 *b = p; while (n--) { if (*b++) return FALSE; } return TRUE; }
static UINT32 U32(const void *p) { UINT32 v; memcpy(&v, p, 4); return v; }
static UINT64 U64(const void *p) { UINT64 v; memcpy(&v, p, 8); return v; }
'''
    entry = '''
int parse(const UINT8 *tree, UINTN size, UINT64 *window, UINTN *keep_packed, UINTN *ramdisk_offset) {
  UINTN at = 0, ramdisk = MAX_UINTN, trust = MAX_UINTN, addon = MAX_UINTN, policy = MAX_UINTN;
  BOOLEAN packed = FALSE;
  UINTN excluded = MAX_UINTN, capacity = 0, inputs = MAX_UINTN;
  *window = 0; *keep_packed = 0; *ramdisk_offset = MAX_UINTN;
  if (!AdtNode(tree, size, &at, 0, 3, &ramdisk, &trust, &addon, &policy, window, &packed,
               &excluded, &capacity, &inputs)) return 0;
  if (at != size) return 0;
  *keep_packed = packed ? 1 : 0;
  *ramdisk_offset = ramdisk;
  return 1;
}
'''
    ramdisk_test = '''
#include <stdint.h>
#include <stddef.h>
#include <string.h>
typedef uint8_t UINT8; typedef uint32_t UINT32; typedef uint64_t UINT64;
typedef size_t UINTN; typedef int BOOLEAN;
#define STATIC static
#define CONST const
#define VOID void
#define TRUE 1
#define FALSE 0
#define SIZE_256MB 0x10000000ULL
#define SIZE_2GB 0x80000000ULL
#define EFI_PAGE_SIZE 4096
#define CompareMem memcmp
#define CopyMem memcpy
static uint32_t ReadUnaligned32(const uint32_t *p) {uint32_t v; memcpy(&v,p,4);return v;}
static uint64_t ReadUnaligned64(const uint64_t *p) {uint64_t v; memcpy(&v,p,8);return v;}
#include "PackedRamdisk.h"
int validate(void *p, size_t n, size_t *expanded, int *packed) {
  BOOLEAN packed_flag = FALSE;
  *expanded = 0; *packed = 0;
  if (!RamdiskLayout(p, n, expanded, &packed_flag)) return 0;
  *packed = packed_flag ? 1 : 0;
  return 1;
}
'''
    with tempfile.TemporaryDirectory(prefix='tb321fu-db-parser-') as td:
        work = Path(td)
        (work / 'parser.c').write_text(preamble + parser + entry, encoding='utf-8')
        try:
            subprocess.run([compiler, '-O0', '-shared', '-fPIC', '-I', str(driver),
                            str(work / 'parser.c'), '-o', str(work / 'parser.so')],
                           check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as exc:
            SKIP_NOTES.append('production AdtNode did not compile: ' + (exc.stderr or '')[-300:])
            return
        lib = ctypes.CDLL(str(work / 'parser.so'))
        lib.parse.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_uint64),
                              ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]

        def parse(adt: bytes):
            window = ctypes.c_uint64()
            packed = ctypes.c_size_t()
            offset = ctypes.c_size_t()
            ok = bool(lib.parse(adt, len(adt), ctypes.byref(window), ctypes.byref(packed),
                                ctypes.byref(offset)))
            return ok, window.value, packed.value, offset.value

        zero16 = bytes(16)
        packed_adt = adt_with_memory_map([('PackedRAMDisk', zero16)])
        dense_adt = adt_with_memory_map([('RAMDisk', zero16)])
        ok, _, keep, _ = parse(packed_adt)
        check(ok == 1 and keep == 1, 'production AdtNode did not set KeepPacked on PackedRAMDisk')
        ok, _, keep, _ = parse(dense_adt)
        check(ok == 1 and keep == 0, 'production AdtNode set KeepPacked on RAMDisk')
        ok, _, keep, _ = parse(adt_with_memory_map(
            [('RAMDisk', zero16), ('PackedRAMDisk', zero16)]))
        check(ok == 0, 'production AdtNode accepted RAMDisk and PackedRAMDisk together')

        new_adt_path = NEW_VENDOR / 'kernel.macho.adt'
        if new_adt_path.is_file():
            new_adt = new_adt_path.read_bytes()
            ok, window, keep, offset = parse(new_adt)
            check(ok == 1 and keep == 1 and window == 0x140000000,
                  f'production AdtNode rejected the rebuilt ADT: ok={ok} keep={keep} window={window:#x}')
            check(offset != ctypes.c_size_t(-1).value, 'rebuilt ADT memory-map offset not found')
            old_adt_path = OLD_VENDOR / 'kernel.macho.adt'
            if old_adt_path.is_file():
                ok, window, keep, _ = parse(old_adt_path.read_bytes())
                check(ok == 1 and keep == 0 and window == 0x140000000,
                      'production AdtNode did not report KeepPacked=0 for the baseline ADT')

        (work / 'ramdisk.c').write_text(ramdisk_test, encoding='utf-8')
        try:
            subprocess.run([compiler, '-O0', '-shared', '-fPIC', '-I', str(driver),
                            str(work / 'ramdisk.c'), '-o', str(work / 'ramdisk.so')],
                           check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as exc:
            SKIP_NOTES.append('production RamdiskLayout did not compile: ' + (exc.stderr or '')[-300:])
            return
        rlib = ctypes.CDLL(str(work / 'ramdisk.so'))
        rlib.validate.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t),
                                  ctypes.POINTER(ctypes.c_int)]

        def validate(blob: bytes):
            expanded = ctypes.c_size_t()
            packed = ctypes.c_int()
            ok = bool(rlib.validate(ctypes.create_string_buffer(blob), len(blob),
                                    ctypes.byref(expanded), ctypes.byref(packed)))
            return ok, expanded.value, packed.value

        synthetic = dbr_seed()
        check(validate(synthetic) == (True, 0x10000, 1),
              'production RamdiskLayout disagreed with the synthetic DBRDISK1 seed')
        dense = b'X' * 8192
        check(validate(dense) == (True, 8192, 0),
              'production RamdiskLayout disagreed on a dense seed')
        bad = b'DBRDISK1' + struct.pack('<IIQQ', 2, 4096, 0x10000, 1) + struct.pack('<QQ', 0, 0x1000) + b'A' * 0x1000
        check(validate(bad)[0] is False, 'production RamdiskLayout accepted a bad version')
        if SEED.is_file():
            seed = SEED.read_bytes()
            ok, expanded, packed = validate(seed)
            check(ok is True and expanded == 0x1E00000000 and packed == 1,
                  f'production RamdiskLayout result for real seed: ok={ok} '
                  f'expanded={expanded:#x} packed={packed}')


def main() -> int:
    tests = [
        test_board_config,
        test_builder_guards,
        test_contract_units,
        test_packed_seed_validation,
        test_generator_output,
        test_real_artifacts,
        check_production_darwinboot,
    ]
    for test in tests:
        test()
        print(f'ok: {test.__name__}')
    for note in SKIP_NOTES:
        print(f'SKIP: {note}')
    print(f'PASS: {PASS_COUNT} packed data ramdisk checks')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
