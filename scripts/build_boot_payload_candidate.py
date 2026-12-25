#!/usr/bin/env python3
"""Verify the TB321FU payload FAT and build zero-write fastboot-boot candidates.

Inputs come only from local files. The script never opens a device and never
modifies an input image. It verifies the UEFI-only v4 boot image and the
stage1-gop-safe-packed vendor_boot_b payload FAT against recorded hashes, then emits
two kinds of v4 boot image candidates for `fastboot boot` only:

* ramdisk: the 86 MiB raw payload FAT in the boot v4 ramdisk field. On TB321FU
  the stock ABL ignored this field and passed its own initrd instead (observed
  2026-12-22, logs/stage2a-ramdisk-last-kmsg-20261222.txt).
* embed: the UNXNFAT1-packed payload appended to the BootShim + UEFI FD kernel
  image. The BootShim patch 0002 copies it to 0xAC400000 and publishes the
  UniXNURamDiskDxe mailbox at 0xA70FF000. This requires the rebuilt UEFI.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import os
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_tools  # noqa: E402
import payload_checks  # noqa: E402
sys.path.insert(0, str(ROOT / 'port' / 'tb321fu' / 'tools'))
import component_bundle  # noqa: E402
from check_adt_identity import inspect as inspect_adt_identity  # noqa: E402
sys.path.insert(0, str(ROOT / 'port' / 'tb321fu' / 'tools' / 'verify'))
from verify_adt import inspect_adt as inspect_verify_adt  # noqa: E402
PAGE = 4096
ABL_BOOT_BUFFER_BYTES = 0x6000000  # 96 MiB observed ABL fastboot boot limit
BOOT_ARGS_BUDGET = 1020
FD_SIZE = 0x300000
PAYLOAD_BASE = 0xAC400000
PAYLOAD_MAX_BYTES = 0x04000000
MAILBOX_ADDRESS = 0xA70FF000
MAILBOX_MAGIC = 0x314B44524E584E55  # bytes "UNXNRDK1"
PACKED_MAGIC = b'UNXNFAT1'
UNXNFAT1 = struct.Struct('<8sQII')
UNXNFAT1_ENTRY = struct.Struct('<II')
CHUNK = 1024 * 1024
KERNEL_SHA256 = '6f9a3a85775e5f6e93321ac1696414154cbd0eac00b223f9b9b79973ee6b3a27'
ADT_SHA256 = '97fdaf1cf3948909670463a82da9e39a7770ad8a5b32f43db625fff0998c5279'
SEED_SHA256 = 'f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467'
UEFI_BOOT = ROOT / 'inputs/ci/uefi-51007488053/tb321fu-uefi-lzma-boot.img'
UEFI_BOOT_SHA256 = '2e5afcbe471ef29e0591cf2bd80f1973db150cedb9be4e7e5496babc4b5095d8'
UPSTREAM_LOCK_PATH = ROOT / 'port/tb321fu/upstream.lock.json'
EARLY_RESET_SOURCES = (
    ROOT / 'port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/Tb321fuResetSystemLib/Tb321fuResetSystemLib.c',
    ROOT / 'port/tb321fu/firmware/patches/0002-simplefb-tb321fu-diag.patch',
    ROOT / 'port/tb321fu/firmware/patches/0005-unixnu-skip-second-menu.patch',
    ROOT / 'port/tb321fu/patches/xnu/core/0014-tb710fu-panic-cdc-persist.patch',
    ROOT / 'port/tb321fu/patches/xnu/core/0029-tb321fu-early-sflags-and-trap-reset.patch',
)
PROVISIONAL_BLOCKERS = (
    'A2 unresolved: ADT /chosen dram-base=0x80000000, dram-size=0xC000000000 (768 GiB) '
    'not reconciled with TB321FU 12 GiB RAM banks',
    'A2 unresolved: 0xA2000000 ramoops lies outside the predicted 5 GiB DarwinBoot high-bank '
    'window; explicit mapping/cache contract requires device retention evidence',
    'B1/B2 device pending: XNU entry/early-log patches implemented on host, awaiting CI rebuild '
    'and real 2 MiB DBGC device snapshot',
    'B3 pending: final candidate must be rebuilt after A2/B1/B2 PASS',
)
EARLY_MINIMAL_REQUIRED_ARGS = ('serial=3', 'debug=0x14e', '-v')
EARLY_MINIMAL_FORBIDDEN_PREFIXES = (
    'native-', 'tb710fu-cdc=', 'tb710fu-gop', 'gpu-', 'dpu-',
    'tb710fu-touch=', 'tb710fu-keys=', 'tb710fu-backlight=',
    'tb710fu-cpufreq=', 'timebase-hz=', 'timebase-user=', 'smp=',
    'armcpu-', 'tb710fu-root-partition=',
)
REQUIRED_B1_B2_KERNEL_MARKERS = (
    b'XNUMARK1 v2 stage=entry  seq=01 sum=0x23\r\n',
    b'XNUMARK1 v2 stage=mmupre seq=02 sum=0x66\r\n',
    b'XNUMARK1 v2 stage=',
    b'postvm',
    b'kprint',
    b'armini',
    b'bsdini',
)
CONSERVATIVE_BOOT_ARGS = (
    'tb710fu-root-partition=userdata',
    'tb710fu-gop=1',
    'gpu-metal=0',
    'dpu-scanout=0',
    'wifi=0',
    'bt=0',
)
FORBIDDEN_BOOT_ARGS = ('gpu-metal=1', 'dpu-scanout=2', 'wifi=5', 'bt=4')

# S5 progression candidate: S4 already reached the end of the bounded
# tb321fu-early-reset=2 checkpoint, so the next candidate drops that automatic
# reset entirely. It must be captured under live human supervision; any silent
# hang is recovered manually, never by an automatic PSCI reset.
S5_CANDIDATE_STAGE = 's5-early-init-progression-candidate'
S5_CANDIDATE_CLASS = 'host-verified-early-init-progression-not-userspace-boot'
S5_CANDIDATE_PURPOSE = 's5-early-init-progression'
S5_EARLY_RESET_DISABLED_STAGE = 'disabled-supervised'
S5_EARLY_RESET_FORBIDDEN_PREFIX = 'tb321fu-early-reset='
# Separate, explicitly opt-in diagnostic capture stage: unlike the S5
# progression candidate above, it requests PSCI SYSTEM_RESET only after the
# bsdini lossless frame so the warm-reset path (proven to retain 0xA2000000
# ramoops in S4) can expose armini/bsdini frames to the host. The final S5
# progression gate above still rejects every tb321fu-early-reset=* token.
S5_CAPTURE_STAGE = 's5-early-init-capture-candidate'
S5_CAPTURE_CLASS = 'host-verified-early-init-capture-diagnostic-not-userspace-boot'
S5_CAPTURE_PURPOSE = 's5-early-init-capture-diagnostic'
S5_CAPTURE_RESET_STAGE = 'after-bsdini-lossless-frame'
S5_CAPTURE_RESET_ARG = 'tb321fu-early-reset=6'
S5_CAPTURE_RESET_ACTION = 'PSCI_SYSTEM_RESET'
PROGRESSION_EVIDENCE_BANNER = 'Y7XNULG1'
PROGRESSION_LOSSLESS_STAGES = (
    {'stage': 'armini', 'sequence': 5},
    {'stage': 'bsdini', 'sequence': 6},
)
# S6 post-bsdini diagnostic: lossless vfsini(07)/srcsto(08) checkpoints around
# native_source_storage_start(), with an opt-in PSCI reset after srcsto(08).
# Kept strictly separate from the S5 final and S5 capture gates.
S6_CAPTURE_STAGE = 's6-post-bsdini-capture-candidate'
S6_CAPTURE_CLASS = 'host-verified-s6-post-bsdini-capture-diagnostic-not-userspace-boot'
S6_CAPTURE_PURPOSE = 's6-post-bsdini-storage-diagnostic'
S6_CAPTURE_RESET_STAGE = 'after-srcsto-lossless-frame'
S6_CAPTURE_RESET_ARG = 'tb321fu-early-reset=8'
S6_CAPTURE_RESET_ACTION = S5_CAPTURE_RESET_ACTION
S6_LOSSLESS_STAGES = PROGRESSION_LOSSLESS_STAGES + (
    {'stage': 'vfsini', 'sequence': 7},
    {'stage': 'srcsto', 'sequence': 8},
)


def progression_lossless_stages() -> list[dict]:
    return [dict(item) for item in PROGRESSION_LOSSLESS_STAGES]


def s6_lossless_stages() -> list[dict]:
    return [dict(item) for item in S6_LOSSLESS_STAGES]


def progression_evidence_expected(stages: tuple[dict, ...] = PROGRESSION_LOSSLESS_STAGES) -> dict:
    return {
        'banner': PROGRESSION_EVIDENCE_BANNER,
        'stages': [dict(item) for item in stages],
    }


def s5_progression_manifest_declarations() -> dict:
    """Final-stage manifest statements for the S5 progression candidate."""
    return {
        'stage': S5_CANDIDATE_STAGE,
        'candidate_class': S5_CANDIDATE_CLASS,
        'candidate_purpose': S5_CANDIDATE_PURPOSE,
        'macos_userspace_boot_expected': False,
        'early_reset_checkpoint': {
            'boot_arg': None,
            'stage': S5_EARLY_RESET_DISABLED_STAGE,
            'automatic_early_reset': False,
            'requires_supervised_manual_recovery': True,
            'macos_userspace_boot_expected': False,
        },
        'supervised_manual_recovery_required': True,
        'progression_evidence_expected': progression_evidence_expected(),
    }


def s5_capture_manifest_declarations() -> dict:
    """Capture-only diagnostic declarations; never used by the S5 final stage."""
    return {
        'stage': S5_CAPTURE_STAGE,
        'candidate_class': S5_CAPTURE_CLASS,
        'candidate_purpose': S5_CAPTURE_PURPOSE,
        'macos_userspace_boot_expected': False,
        'early_reset_checkpoint': {
            'boot_arg': S5_CAPTURE_RESET_ARG,
            'stage': S5_CAPTURE_RESET_STAGE,
            'action': S5_CAPTURE_RESET_ACTION,
            'automatic_early_reset': True,
            'requires_supervised_manual_recovery': True,
            'macos_userspace_boot_expected': False,
        },
        'supervised_manual_recovery_required': True,
        'progression_evidence_expected': progression_evidence_expected(),
    }


def s6_capture_manifest_declarations() -> dict:
    """S6 post-bsdini capture declarations; never used by S5 final or S5 capture."""
    return {
        'stage': S6_CAPTURE_STAGE,
        'candidate_class': S6_CAPTURE_CLASS,
        'candidate_purpose': S6_CAPTURE_PURPOSE,
        'macos_userspace_boot_expected': False,
        'early_reset_checkpoint': {
            'boot_arg': S6_CAPTURE_RESET_ARG,
            'stage': S6_CAPTURE_RESET_STAGE,
            'action': S6_CAPTURE_RESET_ACTION,
            'automatic_early_reset': True,
            'requires_supervised_manual_recovery': True,
            'macos_userspace_boot_expected': False,
        },
        'supervised_manual_recovery_required': True,
        'progression_evidence_expected': progression_evidence_expected(S6_LOSSLESS_STAGES),
    }


def _capture_checkpoint_mode(capture_checkpoint) -> str | None:
    if capture_checkpoint is False or capture_checkpoint is None:
        return None
    if capture_checkpoint is True or capture_checkpoint == 's5':
        return 's5'
    if capture_checkpoint == 's6':
        return 's6'
    raise SystemExit('REFUSED: unknown capture_checkpoint mode: ' + repr(capture_checkpoint))


def require(condition, message):
    if not condition:
        raise SystemExit('REFUSED: ' + message)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def align(value: int) -> int:
    return (value + PAGE - 1) // PAGE * PAGE


def parse_boot_v4(data: bytes) -> dict:
    require(len(data) >= PAGE and data[:8] == b'ANDROID!', 'not an Android boot image')
    kernel_size, ramdisk_size, os_version, header_size = struct.unpack_from('<4I', data, 8)
    version = struct.unpack_from('<I', data, 40)[0]
    require(version == 4, f'boot header version is {version}, expected 4')
    require(header_size == 1584, f'boot header size is {header_size}, expected 1584')
    signature_size = struct.unpack_from('<I', data, 1580)[0]
    kernel_offset = PAGE
    ramdisk_offset = PAGE + align(kernel_size)
    return {
        'bytes': len(data),
        'sha256': sha256(data),
        'header_version': version,
        'header_size': header_size,
        'kernel_size': kernel_size,
        'ramdisk_size': ramdisk_size,
        'os_version': os_version,
        'signature_size': signature_size,
        'signature_region_zero': data[1584:PAGE] == b'\x00' * (PAGE - 1584),
        'kernel_offset': kernel_offset,
        'ramdisk_offset': ramdisk_offset,
        'kernel': data[kernel_offset:kernel_offset + kernel_size],
        'ramdisk': data[ramdisk_offset:ramdisk_offset + ramdisk_size],
    }


def parse_vendor_boot_v4(data: bytes) -> dict:
    require(data[:8] == b'VNDRBOOT', 'not a vendor_boot image')
    version, page = struct.unpack_from('<2I', data, 8)
    require(version == 4 and page == PAGE, 'vendor_boot v4/4096 expected')
    ramdisk_size = struct.unpack_from('<I', data, 24)[0]
    require(ramdisk_size > 0 and PAGE + ramdisk_size <= len(data), 'invalid vendor ramdisk size')
    return {'ramdisk_size': ramdisk_size, 'ramdisk': data[PAGE:PAGE + ramdisk_size]}


def mtools(mtools_bin: str | None, name: str) -> str:
    try:
        return str(build_tools.resolve_mtools([name], explicit=mtools_bin)[name])
    except build_tools.ToolError as exc:
        raise SystemExit('REFUSED: ' + str(exc)) from exc


def run_mtools(tool: str, args: list[str]) -> bytes:
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1', TZ='UTC')
    result = subprocess.run([tool] + args, env=env, capture_output=True)
    require(result.returncode == 0, f'{Path(tool).name} failed: {result.stderr.decode(errors="replace")[-500:]}')
    return result.stdout


def verify_payload(fat_path: Path, mtools_bin: str, kernel_path: Path, adt_path: Path,
                   seed_path: Path, report_path: Path,
                   expected_kernel_sha256: str | None = None,
                   expected_adt_sha256: str | None = None,
                   expected_seed_sha256: str | None = None) -> dict:
    report = json.loads(report_path.read_text(encoding='utf-8'))
    expected_listing = set(report['payload']['files'])
    listing = run_mtools(mtools(mtools_bin, 'mdir'), ['-/', '-b', '-i', str(fat_path), '::']).decode().splitlines()
    listing = {line for line in listing if line.strip()}
    require(listing == expected_listing, f'FAT listing differs: {sorted(listing)}')

    def read(name: str) -> bytes:
        return run_mtools(mtools(mtools_bin, 'mtype'), ['-i', str(fat_path), '::/' + name])

    config = read('EFI/UniXNU/unixnu.toml')
    kernel_lzma = read('EFI/UniXNU/Payloads/kernel.macho')
    adt = read('EFI/UniXNU/Payloads/kernel.macho.adt')
    seed = read('EFI/UniXNU/Payloads/scratch-data.img')
    require(sha256(config) == report['payload']['readback_sha256']['unixnu.toml'], 'unixnu.toml hash mismatch')
    require(sha256(kernel_lzma) == report['payload']['readback_sha256']['Payloads/kernel.macho'], 'kernel LZMA hash mismatch')
    require(sha256(adt) == (expected_adt_sha256 or ADT_SHA256) == report['payload']['readback_sha256']['Payloads/kernel.macho.adt'], 'ADT hash mismatch')
    require(sha256(seed) == (expected_seed_sha256 or SEED_SHA256) == report['payload']['readback_sha256']['Payloads/scratch-data.img'], 'data seed hash mismatch')
    require(adt == adt_path.read_bytes(), 'ADT bytes differ from sidecar file')
    require(seed == seed_path.read_bytes(), 'data seed bytes differ from CI seed')
    require(sha256_file(kernel_path) == (expected_kernel_sha256 or KERNEL_SHA256),
            'kernel.macho file hash differs from pinned CI hash')
    try:
        data_ramdisk = payload_checks.verify_data_ramdisk(adt, seed)
    except payload_checks.PayloadContractError as exc:
        require(False, 'ADT/data-seed ramdisk contract violated: ' + str(exc))

    text = config.decode('utf-8')
    require('type = "xnu"' in text and 'path = "Payloads/kernel.macho"' in text, 'unixnu.toml entry missing')
    require('initrd = "Payloads/scratch-data.img"' in text, 'unixnu.toml initrd missing')
    args_match = [line for line in text.splitlines() if line.startswith('args = "')]
    require(len(args_match) == 1, 'unixnu.toml args line missing')
    args = args_match[0][len('args = "'):-1]
    require(args == report['boot_args'], 'unixnu.toml boot_args differ from report')
    require(len(args.encode()) < BOOT_ARGS_BUDGET, 'boot_args exceed DarwinBoot budget')
    require('default = "xnu"' in [line.strip() for line in text.splitlines()],
            'unixnu.toml default entry is not xnu')
    tokens = args.split()
    if report.get('board_name') == 'tb321fu-xnu-early-minimal':
        require(set(tokens) == set(EARLY_MINIMAL_REQUIRED_ARGS) and len(tokens) == len(EARLY_MINIMAL_REQUIRED_ARGS),
                f'xnu-early-minimal boot_args must be exactly {EARLY_MINIMAL_REQUIRED_ARGS}, got {tokens}')
        require(not any(tok.startswith(EARLY_MINIMAL_FORBIDDEN_PREFIXES) for tok in tokens),
                'xnu-early-minimal boot_args must not enable unverified drivers')
        gop_summary = {'mode': 'xnu-early-minimal-abl-gop'}
    else:
        for token in CONSERVATIVE_BOOT_ARGS:
            require(token in tokens, f'conservative GOP boot arg missing: {token}')
        for token in FORBIDDEN_BOOT_ARGS:
            require(token not in tokens, f'non-conservative boot arg present: {token}')
        gop_summary = {'gpu-metal': '0', 'dpu-scanout': '0', 'wifi': '0', 'bt': '0'}

    options = {'id': lzma.FILTER_LZMA1, 'dict_size': 8 << 20, 'lc': 3, 'lp': 0, 'pb': 2, 'preset': 6}
    decoder = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=[options])
    raw = decoder.decompress(kernel_lzma[13:], max_length=200 * 1024 * 1024)
    require(decoder.eof and not decoder.unused_data, 'LZMA kernel stream is truncated or has trailing data')
    require(raw == kernel_path.read_bytes(), 'LZMA kernel does not round-trip to kernel.macho')
    require(struct.unpack_from('<Q', kernel_lzma, 5)[0] == len(raw), 'LZMA declared size mismatch')
    return {
        'fat_bytes': fat_path.stat().st_size,
        'fat_sha256': sha256_file(fat_path),
        'listing': sorted(listing),
        'boot_args_bytes': len(args.encode()),
        'boot_args': args,
        'boot_default': 'xnu',
        'conservative_gop': gop_summary,
        'kernel_lzma_bytes': len(kernel_lzma),
        'kernel_lzma_sha256': sha256(kernel_lzma),
        'kernel_macho_bytes': len(raw),
        'kernel_macho_sha256': sha256(raw),
        'adt_bytes': len(adt),
        'adt_sha256': sha256(adt),
        'data_ramdisk': data_ramdisk,
        'data_seed_bytes': len(seed),
        'data_seed_sha256': sha256(seed),
        'checks': 'PASS',
    }


def unxNfat1_encode(fat: bytes, tiano: str) -> bytes:
    require(len(fat) and len(fat) % 512 == 0 and len(fat) <= 1024 ** 3, 'FAT geometry invalid')
    count = (len(fat) + CHUNK - 1) // CHUNK
    entries = []
    body = bytearray()
    import tempfile
    with tempfile.TemporaryDirectory(prefix='tb321fu-tiano-') as temporary:
        work = Path(temporary)
        for index in range(count):
            chunk = fat[index * CHUNK:(index + 1) * CHUNK]
            (work / 'chunk').write_bytes(chunk)
            subprocess.run([tiano, '-e', '--uefi', '-q', '-o', str(work / 'compressed'),
                            str(work / 'chunk')], check=True, capture_output=True)
            compressed = (work / 'compressed').read_bytes()
            offset = UNXNFAT1.size + count * UNXNFAT1_ENTRY.size + len(body)
            entries.append((offset, len(compressed)))
            body.extend(compressed)
            body.extend(b'\x00' * (-len(body) % 8))
    header = UNXNFAT1.pack(PACKED_MAGIC, len(fat), CHUNK, count)
    table = b''.join(UNXNFAT1_ENTRY.pack(*entry) for entry in entries)
    return header + table + bytes(body)


def unxNfat1_decode(packed: bytes, tiano: str) -> bytes:
    require(packed[:8] == PACKED_MAGIC, 'packed magic missing')
    magic, size, chunk, count = UNXNFAT1.unpack_from(packed, 0)
    require(chunk == CHUNK and size % 512 == 0 and count == (size + CHUNK - 1) // CHUNK, 'packed geometry invalid')
    output = bytearray()
    import tempfile
    with tempfile.TemporaryDirectory(prefix='tb321fu-tiano-') as temporary:
        work = Path(temporary)
        for index in range(count):
            offset, length = UNXNFAT1_ENTRY.unpack_from(packed, UNXNFAT1.size + index * UNXNFAT1_ENTRY.size)
            require(offset >= UNXNFAT1.size + count * UNXNFAT1_ENTRY.size and length >= 8 and
                    offset + length <= len(packed), 'packed chunk exceeds container')
            (work / 'compressed').write_bytes(packed[offset:offset + length])
            subprocess.run([tiano, '-d', '--uefi', '-q', '-o', str(work / 'chunk'),
                            str(work / 'compressed')], check=True, capture_output=True)
            data = (work / 'chunk').read_bytes()
            require(len(data) == min(CHUNK, size - index * CHUNK), 'decoded chunk length mismatch')
            output.extend(data)
    require(len(output) == size, 'decoded size mismatch')
    return bytes(output)


def build_ramdisk_candidate(uefi_boot: dict, fat: bytes) -> tuple[bytes, dict]:
    kernel = uefi_boot['kernel']
    header = bytearray(PAGE)
    struct.pack_into('<8sIIII', header, 0, b'ANDROID!', len(kernel), len(fat), 0, 1584)
    struct.pack_into('<I', header, 40, 4)
    struct.pack_into('<I', header, 1580, 0)
    image = bytes(header) + kernel + b'\x00' * (align(len(kernel)) - len(kernel))
    image += fat + b'\x00' * (align(len(fat)) - len(fat))
    parsed = parse_boot_v4(image)
    require(parsed['kernel'] == kernel, 'output kernel round-trip mismatch')
    require(parsed['ramdisk'] == fat, 'output ramdisk round-trip mismatch')
    require(len(image) <= ABL_BOOT_BUFFER_BYTES,
            f'image {len(image)} exceeds observed ABL boot buffer {ABL_BOOT_BUFFER_BYTES}')
    return image, {
        'bytes': len(image),
        'sha256': sha256(image),
        'headroom_to_96mib': ABL_BOOT_BUFFER_BYTES - len(image),
        'kernel_offset': parsed['kernel_offset'],
        'kernel_size': parsed['kernel_size'],
        'ramdisk_offset': parsed['ramdisk_offset'],
        'ramdisk_size': parsed['ramdisk_size'],
        'header_version': parsed['header_version'],
        'ramdisk_sha256': sha256(parsed['ramdisk']),
    }


def build_embed_candidate(uefi_boot: dict, fat: bytes, packed: bytes) -> tuple[bytes, dict]:
    kernel = uefi_boot['kernel']
    require(kernel[56:60] == b'ARMd', 'BootShim ARM64 header missing')
    shim_len = len(kernel) - FD_SIZE
    require(0 < shim_len < PAGE, f'unexpected BootShim length {shim_len}')
    require(len(packed) % 16 == 0 and len(packed) <= PAYLOAD_MAX_BYTES,
            'packed payload must be 16-byte aligned and fit Payload_Reserved')
    extended = bytearray(kernel + packed)
    struct.pack_into('<Q', extended, 8, 0)
    struct.pack_into('<Q', extended, 0x10, len(extended))  # ARM64 image_size
    struct.pack_into('<Q', extended, 0x18, 0xa)
    header = bytearray(PAGE)
    struct.pack_into('<8sIIII', header, 0, b'ANDROID!', len(extended), 0, 0, 1584)
    struct.pack_into('<I', header, 40, 4)
    struct.pack_into('<I', header, 1580, 0)
    image = bytes(header) + bytes(extended) + b'\x00' * (align(len(extended)) - len(extended))
    parsed = parse_boot_v4(image)
    require(parsed['kernel'] == bytes(extended), 'embedded kernel round-trip mismatch')
    require(parsed['ramdisk_size'] == 0, 'embed candidate must leave the boot ramdisk empty')
    require(len(image) <= ABL_BOOT_BUFFER_BYTES,
            f'image {len(image)} exceeds observed ABL boot buffer {ABL_BOOT_BUFFER_BYTES}')
    payload_offset = shim_len + FD_SIZE
    require(payload_offset + len(packed) == len(parsed['kernel']), 'payload offset mismatch')
    require(parsed['kernel'][payload_offset:payload_offset + len(packed)] == packed, 'embedded payload mismatch')
    require(parsed['kernel'][payload_offset:payload_offset + 8] == PACKED_MAGIC, 'embedded magic mismatch')
    image_size = struct.unpack_from('<Q', parsed['kernel'], 0x10)[0]
    require(image_size == len(parsed['kernel']), 'ARM64 image_size does not describe shim+FD+payload')
    return image, {
        'bytes': len(image),
        'sha256': sha256(image),
        'headroom_to_96mib': ABL_BOOT_BUFFER_BYTES - len(image),
        'kernel_offset': parsed['kernel_offset'],
        'kernel_size': parsed['kernel_size'],
        'ramdisk_size': parsed['ramdisk_size'],
        'header_version': parsed['header_version'],
        'shim_bytes': shim_len,
        'payload_offset_in_kernel': payload_offset,
        'payload_bytes': len(packed),
        'payload_sha256': sha256(packed),
        'arm64_image_size': image_size,
        'mailbox_address': hex(MAILBOX_ADDRESS),
        'mailbox_magic': hex(MAILBOX_MAGIC),
        'payload_copy_base': hex(PAYLOAD_BASE),
    }


def load_upstream_provenance() -> dict:
    lock = json.loads(UPSTREAM_LOCK_PATH.read_text(encoding='utf-8'))
    return {
        'lockfile_sha256': sha256_file(UPSTREAM_LOCK_PATH),
        'os_profile': lock.get('os_profile'),
        'unixnu_commit': (lock.get('unixnu') or {}).get('commit'),
        'uefi_commit': (lock.get('uefi') or {}).get('commit'),
        'xnu_commit': lock.get('xnu_commit'),
        'kernelcache_sha256': lock.get('kernelcache_sha256'),
        'xnu_prelink_commit': (lock.get('xnu_prelink') or {}).get('commit'),
        'darwin_boot_commit': (lock.get('darwin_boot') or {}).get('commit'),
        'early_reset_sources_sha256': {
            str(path.relative_to(ROOT)): sha256_file(path)
            for path in EARLY_RESET_SOURCES
            if path.is_file()
        },
    }


def verify_prelink_report(kernel_bytes: bytes, prelink_report: dict,
                          report_sha256: str | None = None,
                          expected_kernelcache_sha256: str | None = None) -> dict:
    """Bind the prelinker's structural report to the exact kernel bytes."""
    require(isinstance(prelink_report, dict), 'prelink report must be a JSON object')
    digest = sha256(kernel_bytes)
    require(prelink_report.get('candidate_bytes') == len(kernel_bytes),
            'prelink report candidate byte count differs from kernel.macho')
    require(prelink_report.get('candidate_sha256') == digest,
            'prelink report candidate SHA-256 differs from kernel.macho')
    require(prelink_report.get('mapping_complete') is True,
            'prelink report does not confirm complete address mappings')
    require(prelink_report.get('missing') == {},
            'prelink report contains unresolved imports')
    require(prelink_report.get('stubbed') == {},
            'prelink report contains stubbed symbols')
    require(prelink_report.get('stub_symbol') is None,
            'prelink report names a fallback stub symbol')
    inputs = prelink_report.get('inputs') or {}
    require(isinstance(inputs, dict), 'prelink report inputs must be an object')
    require(isinstance(expected_kernelcache_sha256, str) and len(expected_kernelcache_sha256) == 64,
            'upstream lock is missing a valid kernelcache SHA-256')
    require(inputs.get('kernelcache_sha256') == expected_kernelcache_sha256,
            'prelink report kernelcache SHA-256 differs from upstream lock')
    native_sha256 = inputs.get('native_sha256')
    require(isinstance(native_sha256, str) and len(native_sha256) == 64,
            'prelink report is missing the native kernel SHA-256')
    require(prelink_report.get('missing_address_space') == 'output collection',
            'prelink address-space qualification state changed; review before final candidate')
    require(prelink_report.get('reference_sha256') is None,
            'prelink reference-address-space evidence changed; review before final candidate')
    require(prelink_report.get('runtime_qualified') is False,
            'prelink runtime qualification state changed; review before final candidate')
    require(prelink_report.get('loadable') is False,
            'prelink loadability state changed; review before final candidate')
    return {
        'report_sha256': report_sha256 or sha256(json.dumps(prelink_report, sort_keys=True).encode()),
        'kernel_sha256': digest,
        'mapping_complete': True,
        'missing_imports': 0,
        'stubbed_symbols': 0,
        'kernelcache_sha256': inputs.get('kernelcache_sha256'),
        'native_sha256': inputs.get('native_sha256'),
        'missing_address_space': prelink_report.get('missing_address_space'),
        'reference_sha256': prelink_report.get('reference_sha256'),
        'runtime_qualified': False,
        'loadable': False,
    }


def repo_head_commit() -> str | None:
    """Return the repository commit being built, or None when unavailable."""
    env = os.environ.get('GITHUB_SHA', '').strip().lower()
    if len(env) == 40 and all(c in '0123456789abcdef' for c in env):
        return env
    try:
        out = subprocess.check_output(
            ['git', '-C', str(ROOT), 'rev-parse', 'HEAD'],
            text=True, stderr=subprocess.DEVNULL).strip().lower()
    except Exception:
        return None
    return out if len(out) == 40 and all(c in '0123456789abcdef' for c in out) else None


def verify_final_kernel_source(bundle_components: dict, current_source: str | None) -> dict:
    """Bind the final candidate kernel provenance to the current repository commit."""
    require(isinstance(current_source, str) and len(current_source) == 40,
            'final candidate cannot determine the current repository commit for kernel provenance')
    metadata = (bundle_components.get('kernel') or {}).get('metadata') or {}
    kernel_source = str(metadata.get('source_commit') or '').strip().lower()
    require(bool(kernel_source),
            'final candidate kernel component is missing source_commit provenance')
    require(kernel_source == current_source,
            f'final candidate kernel source_commit {kernel_source} is stale relative to current '
            f'repository commit {current_source}; rebuild the prelink kernel at the current commit first')
    return {
        'kernel_source_commit': kernel_source,
        'current_source_commit': current_source,
        'kernel_source_matches_repo': True,
    }


def verify_final_b3_gates(kernel_bytes: bytes, adt_bytes: bytes, report: dict,
                          *, capture_checkpoint: bool | str = False) -> dict:
    """Enforce A2, B1/B2, and prelinked-kernel gates before emitting a B3 final/capture candidate."""
    if len(kernel_bytes) < 32:
        require(False, 'kernel.macho truncated before Mach-O header')
    magic, cpu, subtype, filetype = struct.unpack_from('<4I', kernel_bytes, 0)
    require(magic == 0xfeedfacf and cpu == 0x100000c and (subtype & 0xffffff) == 2,
            'final candidate kernel must be ARM64e Mach-O')
    require(filetype == 12,
            f'final candidate refuses non-prelinked kernel filetype={filetype} (native-only MH_EXECUTE cannot pass as prelinked)')
    missing_markers = [marker.decode('ascii', 'replace').strip()
                       for marker in REQUIRED_B1_B2_KERNEL_MARKERS if marker not in kernel_bytes]
    require(not missing_markers,
            'final candidate kernel missing B1/B2 early-log markers: ' + ', '.join(missing_markers))

    live_fdt = (report.get('adt') or {}).get('live_fdt')
    require(isinstance(live_fdt, dict) and (
                live_fdt.get('paired_capture_sha256_match') is True
                or live_fdt.get('verified_hardware_projection') is True),
            'final candidate requires vendor_boot_b report with paired matching live-FDT provenance or verified projection (A2)')
    require(bool(live_fdt.get('memory_banks')),
            'final candidate requires validated live-FDT memory banks (A2)')

    adt_identity = inspect_adt_identity(adt_bytes, 'Mac17,11')
    identity_failures = [item['check'] for item in adt_identity['findings'] if item['result'] == 'FAIL']
    require(not identity_failures, 'final candidate ADT identity failed: ' + ', '.join(identity_failures))

    adt_verify = inspect_verify_adt(adt_bytes, require_model='Mac17,11', require_compatible='K114cAP')
    require(adt_verify['passed'],
            'final candidate ADT contract failed (A2): ' + '; '.join(adt_verify['failures']))

    missing_reset_sources = [str(p.relative_to(ROOT)) for p in EARLY_RESET_SOURCES if not p.is_file()]
    require(not missing_reset_sources,
            'final candidate missing early-reset source contracts: ' + ', '.join(missing_reset_sources))

    # S5 progression candidate: the S4 bounded PSCI-reset checkpoint is
    # deliberately disabled. Any tb321fu-early-reset=* token (mode 1, 2, 3 or
    # any other value) is refused so the board cannot silently self-reset.
    # Without that automatic checkpoint the capture must be supervised by a
    # human and recovery from any hang is manual; the candidate does not claim
    # to auto-recover and does not claim macOS userspace boot.
    boot_args = report.get('boot_args') or ''
    tokens = boot_args.split()
    reset_tokens = [tok for tok in tokens
                    if tok == 'tb321fu-early-reset' or tok.startswith(S5_EARLY_RESET_FORBIDDEN_PREFIX)]
    cp_mode = _capture_checkpoint_mode(capture_checkpoint)
    if cp_mode is not None:
        expected_reset_arg = S6_CAPTURE_RESET_ARG if cp_mode == 's6' else S5_CAPTURE_RESET_ARG
        label = 'S6 post-bsdini' if cp_mode == 's6' else 'S5 capture'
        # Only the explicitly designed capture stage may carry its checkpoint
        # token, and only exactly once; any other reset token or a duplicate
        # keeps the candidate fail-closed.
        require(reset_tokens == [expected_reset_arg],
                label + ' diagnostic requires exactly one ' + expected_reset_arg
                + ' boot arg (found: ' + (', '.join(reset_tokens) if reset_tokens else 'none') + ')')
        if cp_mode == 's6':
            require(b'vfsini' in kernel_bytes and b'srcsto' in kernel_bytes,
                    'S6 capture kernel missing vfsini/srcsto lossless stage markers')
    else:
        require(not reset_tokens,
                'S5 progression candidate refuses any tb321fu-early-reset=* boot arg '
                '(automatic PSCI reset checkpoint is disabled; supervised manual recovery required): '
                + ', '.join(reset_tokens))
    require(len(boot_args.encode()) < BOOT_ARGS_BUDGET,
            'final candidate boot args exceed DarwinBoot budget')

    if cp_mode == 's6':
        checkpoint_contract = 'PASS_S6_CAPTURE_AFTER_SRCSTO'
        checkpoint_boot_arg = S6_CAPTURE_RESET_ARG
        checkpoint_stage = S6_CAPTURE_RESET_STAGE
    elif cp_mode == 's5':
        checkpoint_contract = 'PASS_CAPTURE_AFTER_BSDINI'
        checkpoint_boot_arg = S5_CAPTURE_RESET_ARG
        checkpoint_stage = S5_CAPTURE_RESET_STAGE
    else:
        checkpoint_contract = 'PASS_DISABLED_SUPERVISED'
        checkpoint_boot_arg = None
        checkpoint_stage = S5_EARLY_RESET_DISABLED_STAGE
    return {
        'a2_live_fdt_adt': 'PASS',
        'b1_b2_xnu_markers': 'PASS',
        'prelinked_kernel': 'PASS',
        'early_reset_checkpoint_contract': checkpoint_contract,
        'early_reset_checkpoint_boot_arg': checkpoint_boot_arg,
        'early_reset_checkpoint_stage': checkpoint_stage,
        'supervised_manual_recovery_required': True,
        'progress_lossless_stages': (s6_lossless_stages() if cp_mode == 's6'
                                     else progression_lossless_stages()),
        'macos_userspace_boot_expected': False,
        'live_fdt_sha256': live_fdt['fdt_sha256'],
        'adt_sha256': adt_verify['sha256'],
        'dram_base': adt_verify.get('dram_base'),
        'dram_size': adt_verify.get('dram_size'),
        'window_size': adt_verify.get('window_size'),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('ramdisk', 'embed', 'both'), default='both')
    parser.add_argument('--stage', choices=('provisional', 'final', 'capture', 's6-capture'), default='provisional',
                        help='provisional keeps legacy r1-provisional semantics; final enforces S5 progression no-reset gates; '
                             'capture is the separate supervised after-bsdini PSCI-reset diagnostic; '
                             's6-capture is the post-bsdini vfsini/srcsto storage-stage diagnostic')
    parser.add_argument('--components-manifest', type=Path, default=None,
                        help='verified local component_bundle manifest; when set, resolve all inputs from cache')
    parser.add_argument('--component-board', default='tb321fu',
                        help='required board identity for --components-manifest')
    parser.add_argument('--component-profile', default=None,
                        help='optional required OS profile for --components-manifest')
    parser.add_argument('--uefi-boot', type=Path, default=UEFI_BOOT)
    parser.add_argument('--vendor-boot', type=Path, default=ROOT / 'inputs/vendor_boot_b/stage1-gop-safe-packed/vendor_boot_b.img')
    parser.add_argument('--vendor-report', type=Path, default=ROOT / 'inputs/vendor_boot_b/stage1-gop-safe-packed/vendor_boot_b.json')
    parser.add_argument('--kernel', type=Path, default=ROOT / 'inputs/ci/prelink-50815881824/kernel/kernel.macho')
    parser.add_argument('--adt', type=Path, default=ROOT / 'inputs/vendor_boot_b/stage1-gop-safe-packed/kernel.macho.adt')
    parser.add_argument('--seed', type=Path, default=ROOT / 'inputs/ci/seed-50807925456/data.dbr')
    parser.add_argument('--mtools-bin', default=None,
                        help='directory containing mtools executables; defaults to '
                             'TB321FU_MTOOLS_BIN or PATH')
    parser.add_argument('--tiano', default=None,
                        help='path to TianoCompress; defaults to '
                             'TB321FU_TIANO_COMPRESS or PATH')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'inputs/candidates/r1-provisional')
    parser.add_argument('--expected-uefi-sha256', default=None,
                        help='fail closed unless uefi_boot matches this SHA-256 (overrides the pinned constant)')
    parser.add_argument('--expected-kernel-sha256', default=None,
                        help='fail closed unless kernel.macho matches this SHA-256 (overrides the pinned constant)')
    parser.add_argument('--expected-adt-sha256', default=None,
                        help='fail closed unless kernel.macho.adt matches this SHA-256 (overrides the pinned constant)')
    args = parser.parse_args()
    bundle = None
    bundle_components = {}
    if args.components_manifest:
        bundle = component_bundle.resolve_components(
            args.components_manifest,
            ('uefi', 'vendor-boot', 'vendor-report', 'kernel', 'kernel-report', 'adt', 'data-seed'),
            expected_board=args.component_board,
            expected_profile=args.component_profile,
            required_artifact_types={'kernel': 'prelinked', 'kernel-report': 'prelink-report'},
        )
        bundle_components = bundle['components']
        args.uefi_boot = bundle_components['uefi']['path']
        args.vendor_boot = bundle_components['vendor-boot']['path']
        args.vendor_report = bundle_components['vendor-report']['path']
        args.kernel = bundle_components['kernel']['path']
        args.adt = bundle_components['adt']['path']
        args.seed = bundle_components['data-seed']['path']
        for option, component_name in (
            ('expected_uefi_sha256', 'uefi'),
            ('expected_kernel_sha256', 'kernel'),
            ('expected_adt_sha256', 'adt'),
        ):
            supplied = getattr(args, option)
            recorded = bundle_components[component_name]['metadata']['sha256']
            require(supplied is None or supplied.lower() == recorded,
                    f'{option} conflicts with component manifest')
            setattr(args, option, recorded)
        expected_seed_sha256 = bundle_components['data-seed']['metadata']['sha256']
        prelink_report_path = bundle_components['kernel-report']['path']
        prelink_report = json.loads(prelink_report_path.read_text(encoding='utf-8'))
        upstream_provenance = load_upstream_provenance()
        prelink_validation = verify_prelink_report(args.kernel.read_bytes(), prelink_report,
                                                   sha256_file(prelink_report_path),
                                                   upstream_provenance.get('kernelcache_sha256'))
    else:
        expected_seed_sha256 = SEED_SHA256
        prelink_validation = None
    for name in ('expected_uefi_sha256', 'expected_kernel_sha256', 'expected_adt_sha256'):
        value = getattr(args, name)
        require(value is None or (len(value) == 64 and all(c in '0123456789abcdef' for c in value.lower())),
                f'{name} must be a SHA-256 hex digest')

    try:
        mtools_paths = build_tools.resolve_mtools(
            ['mdir', 'mtype'], explicit=args.mtools_bin)
    except build_tools.ToolError as exc:
        require(False, str(exc))

    uefi_raw = args.uefi_boot.read_bytes()
    expected_uefi_sha = (args.expected_uefi_sha256 or UEFI_BOOT_SHA256).lower()
    require(sha256(uefi_raw) == expected_uefi_sha,
            f'UEFI boot image hash mismatch: expected {expected_uefi_sha}, got {sha256(uefi_raw)}')
    uefi = parse_boot_v4(uefi_raw)
    require(uefi['ramdisk_size'] == 0, 'UEFI-only input unexpectedly carries a ramdisk')
    require(len(uefi['kernel'] + b'\x00' * (align(len(uefi['kernel'])) - len(uefi['kernel']))) ==
            len(uefi_raw) - PAGE, 'UEFI image has unexpected trailing data')
    require(uefi['signature_region_zero'], 'UEFI boot header signature area is not zero')
    require(uefi['kernel'][56:60] == b'ARMd', 'BootShim ARM64 header missing')

    vendor = parse_vendor_boot_v4(args.vendor_boot.read_bytes())
    report = json.loads(args.vendor_report.read_text(encoding='utf-8'))
    if bundle is not None and report.get('profile') != bundle['manifest'].get('profile'):
        require(False, 'vendor_boot report profile differs from component manifest')
    require(sha256(vendor['ramdisk']) == report['payload']['sha256'], 'vendor ramdisk hash differs from report')

    work = args.output_dir
    work.mkdir(parents=True, exist_ok=True)
    fat_path = work / 'payload.fat'
    fat_path.write_bytes(vendor['ramdisk'])
    payload = verify_payload(fat_path, args.mtools_bin, args.kernel, args.adt, args.seed,
                             args.vendor_report, args.expected_kernel_sha256,
                             args.expected_adt_sha256, expected_seed_sha256)
    final_gates = None
    if args.stage in ('final', 'capture', 's6-capture'):
        require(prelink_validation is not None and bundle is not None,
                'final/capture B3 stage requires the SHA-bound kernel-report component')
        final_gates = verify_final_b3_gates(
            args.kernel.read_bytes(), args.adt.read_bytes(), report,
            capture_checkpoint=('s6' if args.stage == 's6-capture'
                                else (args.stage == 'capture')))
        final_gates['prelink_report'] = prelink_validation
        final_gates['kernel_source_binding'] = verify_final_kernel_source(
            bundle_components, repo_head_commit())
    manifest = {
        'schema_version': 1,
        'stage': 'stage2c-r1-provisional-candidate',
        'candidate_class': 'provisional-host-verified-not-for-device',
        'provisional': args.stage == 'provisional',
        'candidate_purpose': 'provisional-host-only',
        'macos_userspace_boot_expected': None,
        'early_reset_checkpoint': None,
        'provisional_blockers': (list(PROVISIONAL_BLOCKERS) if args.stage == 'provisional' else []),
        'gates': final_gates,
        'upstream_provenance': load_upstream_provenance(),
        'device_boot_allowed': False,
        'device_operations': False,
        'flash_performed': False,
        'hardware_boot_verified': False,
        'inputs': {
            'uefi_boot': {'path': str(args.uefi_boot), 'bytes': uefi['bytes'], 'sha256': uefi['sha256'],
                          'kernel_size': uefi['kernel_size']},
            'vendor_boot': {'path': str(args.vendor_boot), 'bytes': args.vendor_boot.stat().st_size,
                            'sha256': sha256_file(args.vendor_boot)},
            'kernel': {'path': str(args.kernel), 'bytes': args.kernel.stat().st_size, 'sha256': sha256_file(args.kernel)},
            'adt': {'path': str(args.adt), 'bytes': args.adt.stat().st_size, 'sha256': sha256_file(args.adt)},
            'seed': {'path': str(args.seed), 'bytes': args.seed.stat().st_size, 'sha256': sha256_file(args.seed)},
        },
        'payload': payload,
        'component_bundle': ({
            'manifest_path': str(bundle['manifest_path']),
            'manifest_sha256': bundle['manifest_sha256'],
            'board': bundle['manifest'].get('board'),
            'profile': bundle['manifest'].get('profile'),
            'components': {
                name: {
                    'version': bundle_components[name]['metadata'].get('version'),
                    'source_commit': bundle_components[name]['metadata'].get('source_commit'),
                    'artifact_type': bundle_components[name]['metadata'].get('artifact_type'),
                    'bytes': bundle_components[name]['metadata']['bytes'],
                    'sha256': bundle_components[name]['metadata']['sha256'],
                }
                for name in ('uefi', 'vendor-boot', 'vendor-report', 'kernel', 'kernel-report', 'adt', 'data-seed')
            },
        } if bundle is not None else None),
        'abl_buffer_limit_bytes': ABL_BOOT_BUFFER_BYTES,
    }
    if args.stage == 'final':
        manifest.update(s5_progression_manifest_declarations())
    elif args.stage == 'capture':
        manifest.update(s5_capture_manifest_declarations())
    elif args.stage == 's6-capture':
        manifest.update(s6_capture_manifest_declarations())

    if args.mode in ('ramdisk', 'both'):
        image, layout = build_ramdisk_candidate(uefi, vendor['ramdisk'])
        target = work / 'tb321fu-boot-v4-payload-ramdisk.img'
        target.write_bytes(image)
        manifest['ramdisk_candidate'] = {
            'kind': 'boot_v4_kernel_uefi_fd_plus_payload_fat_ramdisk',
            'path': str(target),
            **layout,
            'device_result': 'rejected_by_stock_ABL_ramdisk_handoff_20261222',
        }

    tiano_path: Path | None = None
    if args.mode in ('embed', 'both'):
        try:
            tiano_path = build_tools.resolve_executable(
                'TianoCompress', args.tiano, build_tools.ENV_TIANO_COMPRESS, 'TianoCompress')
        except build_tools.ToolError as exc:
            require(False, str(exc))
        packed = unxNfat1_encode(vendor['ramdisk'], str(tiano_path))
        decoded = unxNfat1_decode(packed, str(tiano_path))
        require(decoded == vendor['ramdisk'], 'UNXNFAT1 decode does not match payload FAT')
        raw_packed_bytes = len(packed)
        packed += b'\x00' * (-len(packed) % PAGE)
        image, layout = build_embed_candidate(uefi, vendor['ramdisk'], packed)
        target = work / 'tb321fu-boot-v4-embedded-payload.img'
        target.write_bytes(image)
        manifest['embed_candidate'] = {
            'kind': 'boot_v4_kernel_bootshim_fd_plus_unxnfat1_payload_mailbox',
            'path': str(target),
            **layout,
            'packed_unxnfat1_bytes': raw_packed_bytes,
            'packed_unxnfat1_sha256': sha256(packed[:raw_packed_bytes]),
            'requires_uefi_patch': '0002-simplefb-tb321fu-diag.patch',
            'device_result': 'not_yet_tested',
        }

    manifest['build_tools'] = build_tools.build_tools_manifest(
        mtools=mtools_paths, tiano=tiano_path)
    (work / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    summary = {key: {'path': manifest[key]['path'], 'bytes': manifest[key]['bytes'], 'sha256': manifest[key]['sha256'],
                     'headroom_to_96mib': manifest[key]['headroom_to_96mib']}
               for key in ('ramdisk_candidate', 'embed_candidate') if key in manifest}
    print(json.dumps({'candidates': summary, 'payload_checks': payload['checks'],
                      'boot_args_bytes': payload['boot_args_bytes'],
                      'component_bundle_sha256': bundle['manifest_sha256'] if bundle else None}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
