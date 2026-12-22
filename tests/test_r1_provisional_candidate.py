#!/usr/bin/env python3
"""Host-side checks for the R1 provisional `default="xnu"` candidate (A1).

The candidate is built from the T2-tightened UEFI (CI run 51007488053,
SHA-256 2e5afcbe...95d8) and the existing stage1-gop-safe-packed payload.
It is explicitly provisional: the ADT DRAM metadata / ramoops address
contract (A2), XNU entry marker (B1) and post-VM log sink (B2) are not
resolved, so the artifact must not be booted on a device.

The checks skip cleanly when local gitignored artifacts under
inputs/candidates/r1-provisional/ are absent.  No device is opened.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import build_boot_payload_candidate as builder  # noqa: E402
import build_tools  # noqa: E402
import payload_checks  # noqa: E402

CANDIDATES = ROOT / 'inputs/candidates/r1-provisional'
UEFI = ROOT / 'inputs/ci/uefi-51007488053/tb321fu-uefi-lzma-boot.img'
VENDOR = ROOT / 'inputs/vendor_boot_b/stage1-gop-safe-packed/vendor_boot_b.img'
VENDOR_REPORT = ROOT / 'inputs/vendor_boot_b/stage1-gop-safe-packed/vendor_boot_b.json'
KERNEL = ROOT / 'inputs/ci/prelink-50815881824/kernel/kernel.macho'
ADT = ROOT / 'inputs/vendor_boot_b/stage1-gop-safe-packed/kernel.macho.adt'
SEED = ROOT / 'inputs/ci/seed-50807925456/data.dbr'

UEFI_SHA256 = '2e5afcbe471ef29e0591cf2bd80f1973db150cedb9be4e7e5496babc4b5095d8'
KERNEL_SHA256 = '6f9a3a85775e5f6e93321ac1696414154cbd0eac00b223f9b9b79973ee6b3a27'
ADT_SHA256 = '97fdaf1cf3948909670463a82da9e39a7770ad8a5b32f43db625fff0998c5279'
SEED_SHA256 = 'f00cb9e63b82e210ee7da6b3e1c838d825c01815f3f67229dbfefb16de989467'
FAT_SHA256 = '7bbf534b9b1b8bd2ecd85633ea44992feca9d9376b897110747cea79486a80d3'
EMBED_SHA256 = '50afc8f5ca7ad7a72c6effc1522df3a3956a4da2c60bccb8ac17afc5ce68d76a'
RAMDISK_SHA256 = 'c144f280656b49526ea254c488cd9ef47639106da1771855acdbde1589231441'

PASS_COUNT = 0
SKIP_NOTES: list[str] = []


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


def discover_tools() -> tuple[str | None, str | None]:
    mtools_dir = os.environ.get('TB321FU_MTOOLS_BIN')
    if not mtools_dir:
        found = {name: shutil.which(name) for name in ('mtype', 'mcopy')}
        if all(found.values()) and Path(found['mtype']).parent == Path(found['mcopy']).parent:
            mtools_dir = str(Path(found['mtype']).parent)
    tiano = os.environ.get('TB321FU_TIANO_COMPRESS')
    if not tiano:
        tiano = shutil.which('TianoCompress')
    return mtools_dir, tiano


def test_manifest_and_payload(manifest: dict) -> None:
    check(manifest['provisional'] is True, 'manifest is not marked provisional')
    check(manifest['candidate_class'] == 'provisional-host-verified-not-for-device',
          'unexpected candidate_class')
    check(manifest['device_boot_allowed'] is False, 'provisional candidate must not allow device boot')
    check(manifest['device_operations'] is False, 'manifest records device_operations')
    check(manifest['flash_performed'] is False, 'manifest records flash_performed')
    check(manifest['hardware_boot_verified'] is False, 'manifest claims hardware boot evidence')
    blockers = manifest.get('provisional_blockers') or []
    check(any('A2' in item for item in blockers), 'provisional blockers do not mention A2')
    check(any('B1' in item or 'B2' in item for item in blockers), 'provisional blockers do not mention B1/B2')

    uefi_input = manifest['inputs']['uefi_boot']
    check(uefi_input['sha256'] == UEFI_SHA256, 'manifest UEFI input sha is not the T2-tightened rebuild')
    check(uefi_input['bytes'] == 3_153_920 and uefi_input['kernel_size'] == 3_146_384,
          'manifest UEFI input geometry drifted')
    if UEFI.is_file():
        check(sha256_file(UEFI) == UEFI_SHA256, 'local UEFI input hash drifted')
    if KERNEL.is_file():
        check(manifest['inputs']['kernel']['sha256'] == KERNEL_SHA256 == sha256_file(KERNEL),
              'kernel.macho input hash mismatch')
    if ADT.is_file():
        check(manifest['inputs']['adt']['sha256'] == ADT_SHA256 == sha256_file(ADT),
              'ADT input hash mismatch')
    if SEED.is_file():
        check(manifest['inputs']['seed']['sha256'] == SEED_SHA256 == sha256_file(SEED),
              'data seed input hash mismatch')
    if VENDOR.is_file():
        check(manifest['inputs']['vendor_boot']['sha256'] == sha256_file(VENDOR),
              'vendor_boot_b input hash mismatch')
    if VENDOR_REPORT.is_file():
        report = json.loads(VENDOR_REPORT.read_text(encoding='utf-8'))
        check(report['payload']['sha256'] == FAT_SHA256,
              'packed vendor_boot_b report payload hash mismatch')

    payload = manifest['payload']
    check(payload['checks'] == 'PASS', 'payload verification did not PASS')
    check(payload['fat_sha256'] == FAT_SHA256, 'payload FAT hash is not the packed baseline')
    check(payload['adt_sha256'] == ADT_SHA256, 'payload ADT hash mismatch')
    check(payload['data_seed_sha256'] == SEED_SHA256, 'payload seed hash mismatch')
    check(payload['kernel_macho_sha256'] == KERNEL_SHA256, 'payload kernel hash mismatch')
    check(payload['data_ramdisk']['property'] == 'PackedRAMDisk', 'data ramdisk is not PackedRAMDisk')
    check(payload['data_ramdisk']['logical_bytes'] == 0x1E00000000 and
          payload['data_ramdisk']['extents'] == 8, 'DBRDISK1 geometry drifted')
    check(payload['boot_default'] == 'xnu', 'provisional candidate default entry is not xnu')
    check(payload['conservative_gop'] == {'gpu-metal': '0', 'dpu-scanout': '0', 'wifi': '0', 'bt': '0'},
          'candidate is not using the conservative GOP argument profile')
    tokens = payload['boot_args'].split()
    for token in builder.CONSERVATIVE_BOOT_ARGS:
        check(token in tokens, f'conservative boot arg missing: {token}')
    for token in builder.FORBIDDEN_BOOT_ARGS:
        check(token not in tokens, f'non-conservative boot arg present: {token}')
    check(len(payload['boot_args'].encode()) < builder.BOOT_ARGS_BUDGET, 'boot args exceed budget')
    expected_listing = {
        '::/EFI/',
        '::/EFI/UniXNU/',
        '::/EFI/UniXNU/Payloads/',
        '::/EFI/UniXNU/Payloads/kernel.macho',
        '::/EFI/UniXNU/Payloads/kernel.macho.adt',
        '::/EFI/UniXNU/Payloads/scratch-data.img',
        '::/EFI/UniXNU/unixnu.toml',
    }
    check(set(payload['listing']) == expected_listing, 'payload FAT listing drifted')


def test_artifacts(manifest: dict, mtools_dir: str | None, tiano: str | None) -> None:
    fat = CANDIDATES / 'payload.fat'
    embed = CANDIDATES / 'tb321fu-boot-v4-embedded-payload.img'
    ramdisk = CANDIDATES / 'tb321fu-boot-v4-payload-ramdisk.img'
    for path in (fat, embed, ramdisk):
        check(path.is_file(), f'missing artifact {path.name}')
        check(path.stat().st_size == manifest_item_size(manifest, path.name),
              f'{path.name} size differs from manifest')
    check(sha256_file(fat) == FAT_SHA256, 'payload.fat bytes drifted')
    check(sha256_file(embed) == EMBED_SHA256 == manifest['embed_candidate']['sha256'],
          'embedded candidate sha mismatch')
    check(sha256_file(ramdisk) == RAMDISK_SHA256 == manifest['ramdisk_candidate']['sha256'],
          'ramdisk candidate sha mismatch')

    embed_meta = manifest['embed_candidate']
    check(embed_meta['header_version'] == 4 and embed_meta['ramdisk_size'] == 0,
          'embedded candidate header is not v4 with empty ramdisk')
    check(embed_meta['bytes'] <= builder.ABL_BOOT_BUFFER_BYTES and
          embed_meta['headroom_to_96mib'] == builder.ABL_BOOT_BUFFER_BYTES - embed_meta['bytes'],
          'embedded candidate exceeds or miscounts ABL boot buffer')
    parsed = builder.parse_boot_v4(embed.read_bytes())
    check(parsed['header_version'] == 4 and parsed['header_size'] == 1584,
          'embedded image header parse mismatch')
    check(parsed['signature_size'] == 0 and parsed['signature_region_zero'],
          'embedded image signature region must be zero')
    check(parsed['ramdisk_size'] == 0, 'embedded image must not carry a boot ramdisk')
    check(parsed['kernel_size'] == embed_meta['kernel_size'] and
          parsed['kernel_size'] == 40_936_080, 'embedded kernel_size drifted')
    check(parsed['bytes'] == embed_meta['bytes'] == 40_943_616, 'embedded image size drifted')
    payload_offset = embed_meta['payload_offset_in_kernel']
    payload_bytes = embed_meta['payload_bytes']
    packed_padded = parsed['kernel'][payload_offset:payload_offset + payload_bytes]
    check(packed_padded[:8] == builder.PACKED_MAGIC, 'UNXNFAT1 magic missing at payload offset')
    check(builder.sha256(packed_padded) == embed_meta['payload_sha256'], 'embedded payload sha mismatch')
    raw_len = embed_meta['packed_unxnfat1_bytes']
    check(builder.sha256(packed_padded[:raw_len]) == embed_meta['packed_unxnfat1_sha256'],
          'raw packed payload sha mismatch')
    check(embed_meta['mailbox_address'] == '0xa70ff000' and
          embed_meta['mailbox_magic'] == '0x314b44524e584e55',
          'mailbox constants drifted')
    check(embed_meta['payload_copy_base'] == '0xac400000', 'payload copy base drifted')
    check(struct_unpack_image_size(parsed['kernel']) == len(parsed['kernel']),
          'ARM64 image_size does not describe shim+FD+payload')

    ram_meta = manifest['ramdisk_candidate']
    check(ram_meta['header_version'] == 4 and ram_meta['ramdisk_size'] == 90_177_536,
          'ramdisk candidate geometry drifted')
    check(ram_meta['bytes'] <= builder.ABL_BOOT_BUFFER_BYTES, 'ramdisk candidate exceeds ABL buffer')
    ram_parsed = builder.parse_boot_v4(ramdisk.read_bytes())
    check(ram_parsed['ramdisk'] == fat.read_bytes(), 'ramdisk candidate does not carry payload.fat')
    check(ram_parsed['kernel'][56:60] == b'ARMd' and ram_parsed['kernel_size'] == 3_146_384,
          'ramdisk candidate kernel is not the pinned BootShim + UEFI FD')

    if tiano and Path(tiano).is_file():
        decoded = builder.unxNfat1_decode(packed_padded[:raw_len], tiano)
        check(decoded == fat.read_bytes(), 'UNXNFAT1 payload does not decode to payload.fat')
    else:
        SKIP_NOTES.append('TianoCompress missing; skipped UNXNFAT1 decode re-check')

    if mtools_dir and Path(mtools_dir, 'mtype').is_file():
        config = read_fat_file(mtools_dir, fat, 'EFI/UniXNU/unixnu.toml')
        lines = config.decode('utf-8').splitlines()
        check('default = "xnu"' in [line.strip() for line in lines],
              'payload unixnu.toml default entry is not xnu')
        args_line = [line for line in lines if line.startswith('args = "')]
        check(len(args_line) == 1, 'payload unixnu.toml args line missing')
        check(args_line[0][len('args = "'):-1] == manifest['payload']['boot_args'],
              'payload unixnu.toml args differ from manifest')
    else:
        SKIP_NOTES.append('mtools missing; skipped unixnu.toml readback re-check')

    if ADT.is_file() and SEED.is_file():
        info = payload_checks.verify_data_ramdisk(ADT.read_bytes(), SEED.read_bytes())
        check(info == manifest['payload']['data_ramdisk'],
              'PackedRAMDisk contract summary differs from manifest')
    else:
        SKIP_NOTES.append('ADT/seed absent; skipped PackedRAMDisk contract re-check')


def manifest_item_size(manifest: dict, name: str) -> int:
    if name == 'payload.fat':
        return manifest['payload']['fat_bytes']
    if name == 'tb321fu-boot-v4-embedded-payload.img':
        return manifest['embed_candidate']['bytes']
    if name == 'tb321fu-boot-v4-payload-ramdisk.img':
        return manifest['ramdisk_candidate']['bytes']
    raise KeyError(name)


def struct_unpack_image_size(kernel: bytes) -> int:
    return int.from_bytes(kernel[0x10:0x18], 'little')


def read_fat_file(mtools_dir: str, fat: Path, path: str) -> bytes:
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1', TZ='UTC')
    result = subprocess.run([str(Path(mtools_dir, 'mtype')), '-i', str(fat), '::/' + path],
                            env=env, capture_output=True)
    check(result.returncode == 0, f'mtype failed for {path}: {result.stderr.decode(errors="replace")[-200:]}')
    return result.stdout


def main() -> int:
    manifest_path = CANDIDATES / 'manifest.json'
    if not manifest_path.is_file():
        print('SKIP: inputs/candidates/r1-provisional/manifest.json missing; '
              'run scripts/build_boot_payload_candidate.py first')
        return 0
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    test_manifest_and_payload(manifest)
    mtools_dir, tiano = discover_tools()
    test_artifacts(manifest, mtools_dir, tiano)
    for note in SKIP_NOTES:
        print('SKIP: ' + note)
    print(f'PASS: {PASS_COUNT} R1 provisional candidate checks')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
