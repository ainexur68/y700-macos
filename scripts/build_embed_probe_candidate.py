#!/usr/bin/env python3
"""Build a minimal embedded-payload probe candidate (zero-write fastboot boot).

The probe replaces the 86 MiB FAT payload with a 1 MiB all-zero logical
volume compressed as a single UNXNFAT1 chunk.  It exercises only the BootShim
mailbox handoff and the UniXNURamDiskDxe embedded-payload path; the volume
carries no UniXNU config, so if the mailbox handoff works the firmware falls
back to its default menu and exits/resets cleanly, leaving the UEFI log in
pstore.  This separates BootShim publish/copy behavior from UniXNU/XNU boot.

TianoCompress is resolved from `--tiano`, `TB321FU_TIANO_COMPRESS`, or PATH.
Missing tools fail closed; no fixed `/tmp` tool path is assumed.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import build_tools  # noqa: E402

CANDIDATES = ROOT / 'inputs/candidates/stage2-packed'
UEFI_BOOT = ROOT / 'inputs/ci/uefi-50984400316/tb321fu-uefi-lzma-boot.img'
UEFI_BOOT_SHA256 = '8c2c283a4a8cd6614af5e241883cb49e784314001fa71c416be783fbcebe7f47'


def load_builder():
    spec = importlib.util.spec_from_file_location('bootbuild', SCRIPTS / 'build_boot_payload_candidate.py')
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    return build_tools.sha256_file(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tiano', default=None,
                        help='path to TianoCompress; defaults to TB321FU_TIANO_COMPRESS or PATH')
    parser.add_argument('--output-dir', type=Path, default=CANDIDATES,
                        help='directory for the candidate image and manifest')
    args = parser.parse_args()

    builder = load_builder()
    try:
        tiano = build_tools.resolve_executable(
            'TianoCompress', args.tiano, build_tools.ENV_TIANO_COMPRESS, 'TianoCompress')
    except build_tools.ToolError as exc:
        raise SystemExit('REFUSED: ' + str(exc)) from exc
    builder.require(UEFI_BOOT.is_file() and sha256_file(UEFI_BOOT) == UEFI_BOOT_SHA256,
                    'pinned UEFI boot image missing or hash drifted')

    probe_fat = bytes(builder.CHUNK)
    packed = builder.unxNfat1_encode(probe_fat, str(tiano))
    builder.require(builder.unxNfat1_decode(packed, str(tiano)) == probe_fat, 'probe round-trip failed')
    raw_packed = len(packed)
    padded = packed + b'\x00' * (-len(packed) % builder.PAGE)

    uefi = builder.parse_boot_v4(UEFI_BOOT.read_bytes())
    image, layout = builder.build_embed_candidate(uefi, probe_fat, padded)
    out_dir = args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / 'tb321fu-boot-v4-embedded-payload-probe.img'
    out.write_bytes(image)
    record = {
        'purpose': 'minimal 1 MiB zero UNXNFAT1 mailbox/publish probe',
        'base_uefi_boot': {
            'path': build_tools.describe_path(UEFI_BOOT, ROOT),
            'bytes': UEFI_BOOT.stat().st_size,
            'sha256': UEFI_BOOT_SHA256,
        },
        'probe_logical_bytes': len(probe_fat),
        'probe_logical_sha256': builder.sha256(probe_fat),
        'candidate': {
            'path': build_tools.describe_path(out, ROOT),
            **layout,
            'sha256': builder.sha256(image),
            'packed_unxnfat1_bytes': raw_packed,
            'packed_unxnfat1_sha256': builder.sha256(packed),
        },
        'build_tools': build_tools.build_tools_manifest(tiano=tiano),
        'device_operations': False,
        'flash_performed': False,
    }
    manifest_path = out_dir / 'embed-probe-manifest.json'
    manifest_path.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(record, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
