#!/usr/bin/env python3
"""Build a minimal embedded-payload probe candidate (zero-write fastboot boot).

The probe replaces the 86 MiB FAT payload with a 1 MiB all-zero logical
volume compressed as a single UNXNFAT1 chunk.  It exercises only the BootShim
mailbox handoff and the UniXNURamDiskDxe embedded-payload path; the volume
carries no UniXNU config, so if the mailbox handoff works the firmware falls
back to its default menu and exits/resets cleanly, leaving the UEFI log in
pstore.  This separates BootShim publish/copy behavior from UniXNU/XNU boot.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
CANDIDATES = ROOT / 'inputs/candidates'
UEFI_BOOT = ROOT / 'inputs/ci/uefi-50984400316/tb321fu-uefi-lzma-boot.img'
UEFI_BOOT_SHA256 = '8c2c283a4a8cd6614af5e241883cb49e784314001fa71c416be783fbcebe7f47'
TIANO = '/tmp/edk2-basetools/BaseTools/Source/C/bin/TianoCompress'


def load_builder():
    spec = importlib.util.spec_from_file_location('bootbuild', SCRIPTS / 'build_boot_payload_candidate.py')
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    builder = load_builder()
    builder.require(UEFI_BOOT.is_file() and sha256_file(UEFI_BOOT) == UEFI_BOOT_SHA256,
                    'pinned UEFI boot image missing or hash drifted')
    builder.require(Path(TIANO).is_file(), f'TianoCompress missing: {TIANO}')

    probe_fat = bytes(builder.CHUNK)
    packed = builder.unxNfat1_encode(probe_fat, TIANO)
    builder.require(builder.unxNfat1_decode(packed, TIANO) == probe_fat, 'probe round-trip failed')
    raw_packed = len(packed)
    padded = packed + b'\x00' * (-len(packed) % builder.PAGE)

    uefi = builder.parse_boot_v4(UEFI_BOOT.read_bytes())
    image, layout = builder.build_embed_candidate(uefi, probe_fat, padded)
    out = CANDIDATES / 'tb321fu-boot-v4-embedded-payload-probe.img'
    out.write_bytes(image)
    record = {
        'purpose': 'minimal 1 MiB zero UNXNFAT1 mailbox/publish probe',
        'base_uefi_boot': {'path': str(UEFI_BOOT.relative_to(ROOT)), 'sha256': UEFI_BOOT_SHA256},
        'probe_logical_bytes': len(probe_fat),
        'candidate': {
            'path': str(out.relative_to(ROOT)),
            **layout,
            'sha256': builder.sha256(image),
            'packed_unxnfat1_bytes': raw_packed,
            'packed_unxnfat1_sha256': builder.sha256(packed),
        },
        'device_operations': False,
        'flash_performed': False,
    }
    (CANDIDATES / 'embed-probe-manifest.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(record, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
