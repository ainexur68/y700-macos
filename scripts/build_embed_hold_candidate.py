#!/usr/bin/env python3
"""Build a zero-write embed candidate that holds UniXNU at a clean reset.

The stock unixnu.toml shipped in the payload FAT selects the `xnu` entry as
the default boot target with a 3 s timeout.  When the embedded payload mailbox
works, UniXNU auto-boots XNU after 3 s; XNU currently has no TB321FU port and
can overwrite the UEFI ramoops console zone before any diagnostics are read
back.  This script derives a diagnostic variant of the same payload FAT whose
only difference is `default = "reset"` in EFI/UniXNU/unixnu.toml, so UniXNU
takes the existing `reset` action (EfiResetCold) after the menu timeout and the
UEFI serial/ramoops log survives back into Android.

The variant is built only from verified local inputs and never touches a
device.  Outputs:
  inputs/candidates/payload-hold.fat
  inputs/candidates/tb321fu-boot-v4-embedded-payload-hold.img
  inputs/candidates/embed-hold-manifest.json
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
CANDIDATES = ROOT / 'inputs/candidates'
UEFI_BOOT = ROOT / 'inputs/ci/uefi-50984400316/tb321fu-uefi-lzma-boot.img'
UEFI_BOOT_SHA256 = '8c2c283a4a8cd6614af5e241883cb49e784314001fa71c416be783fbcebe7f47'
MTools = '/tmp/mtools-root/usr/bin'
TIANO = '/tmp/edk2-basetools/BaseTools/Source/C/bin/TianoCompress'
CONFIG_PATH = 'EFI/UniXNU/unixnu.toml'


def load_builder():
    spec = importlib.util.spec_from_file_location('bootbuild', SCRIPTS / 'build_boot_payload_candidate.py')
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def mtools(name: str) -> str:
    return str(Path(MTools) / name)


def run(cmd: list[str], **kwargs) -> bytes:
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1', TZ='UTC')
    result = subprocess.run(cmd, env=env, capture_output=True, **kwargs)
    if result.returncode != 0:
        raise SystemExit(f'{Path(cmd[0]).name} failed: {result.stderr.decode(errors="replace")[-400:]}')
    return result.stdout


def main() -> int:
    builder = load_builder()
    builder.require(Path(TIANO).is_file(), f'TianoCompress missing: {TIANO}')
    builder.require(UEFI_BOOT.is_file() and sha256_file(UEFI_BOOT) == UEFI_BOOT_SHA256,
                    'pinned UEFI boot image missing or hash drifted')

    manifest = json.loads((CANDIDATES / 'manifest.json').read_text(encoding='utf-8'))
    base_fat = CANDIDATES / 'payload.fat'
    builder.require(base_fat.is_file(), 'payload.fat missing; run build_boot_payload_candidate.py first')
    builder.require(sha256_file(base_fat) == manifest['payload']['fat_sha256'],
                    'payload.fat hash does not match manifest')

    original = run([mtools('mtype'), '-i', str(base_fat), '::/' + CONFIG_PATH]).decode('utf-8')
    builder.require(original.count('default = "xnu"') == 1, 'unexpected default entry in unixnu.toml')
    modified = original.replace('default = "xnu"', 'default = "reset"')
    builder.require(modified != original, 'config override had no effect')

    hold_fat = CANDIDATES / 'payload-hold.fat'
    hold_fat.write_bytes(base_fat.read_bytes())
    with tempfile.TemporaryDirectory(prefix='tb321fu-hold-') as td:
        cfg = Path(td) / 'unixnu.toml'
        cfg.write_text(modified, encoding='utf-8', newline='\n')
        run([mtools('mcopy'), '-o', '-i', str(hold_fat), str(cfg), '::/' + CONFIG_PATH])

    readback = run([mtools('mtype'), '-i', str(hold_fat), '::/' + CONFIG_PATH]).decode('utf-8')
    builder.require(readback == modified, 'modified unixnu.toml readback mismatch')
    args_line = [line for line in modified.splitlines() if line.startswith('args = "')]
    builder.require(args_line == [line for line in original.splitlines() if line.startswith('args = "')],
                    'boot args changed unexpectedly')

    uefi = builder.parse_boot_v4(UEFI_BOOT.read_bytes())
    builder.require(uefi['ramdisk_size'] == 0 and uefi['kernel'][56:60] == b'ARMd',
                    'unexpected UEFI boot image layout')

    packed = builder.unxNfat1_encode(hold_fat.read_bytes(), TIANO)
    raw_packed = len(packed)
    builder.require(builder.unxNfat1_decode(packed, TIANO) == hold_fat.read_bytes(),
                    'hold payload UNXNFAT1 round-trip failed')
    packed += b'\x00' * (-len(packed) % builder.PAGE)
    image, layout = builder.build_embed_candidate(uefi, hold_fat.read_bytes(), packed)

    out_img = CANDIDATES / 'tb321fu-boot-v4-embedded-payload-hold.img'
    out_img.write_bytes(image)
    record = {
        'purpose': 'diagnostic hold variant: default entry reset instead of xnu',
        'base_uefi_boot': {'path': str(UEFI_BOOT.relative_to(ROOT)), 'sha256': UEFI_BOOT_SHA256},
        'base_payload_fat_sha256': manifest['payload']['fat_sha256'],
        'hold_payload_fat_sha256': sha256_file(hold_fat),
        'config': {
            'path': CONFIG_PATH,
            'original_sha256': builder.sha256(original.encode()),
            'modified_sha256': builder.sha256(modified.encode()),
            'original_bytes': len(original.encode()),
            'modified_bytes': len(modified.encode()),
            'diff': 'default = "xnu" -> default = "reset"',
        },
        'candidate': {
            'path': str(out_img.relative_to(ROOT)),
            **layout,
            'sha256': builder.sha256(image),
            'packed_unxnfat1_bytes': raw_packed,
            'packed_unxnfat1_sha256': builder.sha256(packed[:raw_packed]),
        },
        'device_operations': False,
        'flash_performed': False,
    }
    (CANDIDATES / 'embed-hold-manifest.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(record, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
