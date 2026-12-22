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
device.  mtools and TianoCompress are resolved from CLI arguments,
`TB321FU_MTOOLS_BIN` / `TB321FU_TIANO_COMPRESS`, or PATH; missing tools fail
closed.  The config file timestamp is pinned (`--source-date-epoch`,
`SOURCE_DATE_EPOCH`, or the FAT epoch) and copied with `mcopy -m`, so repeated
builds produce byte-identical FAT and candidate images.

Outputs (under --output-dir, default inputs/candidates/stage2-packed):
  payload-hold.fat
  tb321fu-boot-v4-embedded-payload-hold.img
  embed-hold-manifest.json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import build_tools  # noqa: E402

CANDIDATES = ROOT / 'inputs/candidates/stage2-packed'
UEFI_BOOT = ROOT / 'inputs/ci/uefi-50984400316/tb321fu-uefi-lzma-boot.img'
UEFI_BOOT_SHA256 = '8c2c283a4a8cd6614af5e241883cb49e784314001fa71c416be783fbcebe7f47'
CONFIG_PATH = 'EFI/UniXNU/unixnu.toml'


def load_builder():
    spec = importlib.util.spec_from_file_location('bootbuild', SCRIPTS / 'build_boot_payload_candidate.py')
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    return build_tools.sha256_file(path)


def run(cmd: list[str], **kwargs) -> bytes:
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1', TZ='UTC', LC_ALL='C', LANG='C')
    result = subprocess.run(cmd, env=env, capture_output=True, **kwargs)
    if result.returncode != 0:
        raise SystemExit(f'{Path(cmd[0]).name} failed: {result.stderr.decode(errors="replace")[-400:]}')
    return result.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mtools-bin', default=None,
                        help='directory containing mtools executables; defaults to '
                             'TB321FU_MTOOLS_BIN or PATH')
    parser.add_argument('--tiano', default=None,
                        help='path to TianoCompress; defaults to TB321FU_TIANO_COMPRESS or PATH')
    parser.add_argument('--output-dir', type=Path, default=CANDIDATES,
                        help='directory for the hold FAT, candidate image and manifest')
    parser.add_argument('--source-date-epoch', default=None,
                        help='fixed Unix timestamp for FAT metadata; defaults to '
                             'SOURCE_DATE_EPOCH or the FAT epoch (1980-01-01T00:00:00Z)')
    args = parser.parse_args()

    try:
        tools = build_tools.resolve_mtools(['mtype', 'mcopy'], explicit=args.mtools_bin)
        tiano = build_tools.resolve_executable(
            'TianoCompress', args.tiano, build_tools.ENV_TIANO_COMPRESS, 'TianoCompress')
        source_date_epoch = build_tools.resolve_source_date_epoch(args.source_date_epoch)
    except build_tools.ToolError as exc:
        raise SystemExit('REFUSED: ' + str(exc)) from exc

    builder = load_builder()
    builder.require(UEFI_BOOT.is_file() and sha256_file(UEFI_BOOT) == UEFI_BOOT_SHA256,
                    'pinned UEFI boot image missing or hash drifted')

    manifest = json.loads((CANDIDATES / 'manifest.json').read_text(encoding='utf-8'))
    base_fat = CANDIDATES / 'payload.fat'
    builder.require(base_fat.is_file(), 'payload.fat missing; run build_boot_payload_candidate.py first')
    builder.require(sha256_file(base_fat) == manifest['payload']['fat_sha256'],
                    'payload.fat hash does not match manifest')

    original = run([str(tools['mtype']), '-i', str(base_fat), '::/' + CONFIG_PATH]).decode('utf-8')
    builder.require(original.count('default = "xnu"') == 1, 'unexpected default entry in unixnu.toml')
    modified = original.replace('default = "xnu"', 'default = "reset"')
    builder.require(modified != original, 'config override had no effect')

    out_dir = args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    hold_fat = out_dir / 'payload-hold.fat'
    hold_fat.write_bytes(base_fat.read_bytes())
    with tempfile.TemporaryDirectory(prefix='tb321fu-hold-') as td:
        cfg = Path(td) / 'unixnu.toml'
        cfg.write_text(modified, encoding='utf-8', newline='\n')
        # mcopy records the source mtime in the FAT directory entry; without a
        # pinned mtime (and -m) every build would embed the wall-clock time.
        os.utime(cfg, (source_date_epoch, source_date_epoch))
        run([str(tools['mcopy']), '-o', '-m', '-i', str(hold_fat), str(cfg), '::/' + CONFIG_PATH])

    readback = run([str(tools['mtype']), '-i', str(hold_fat), '::/' + CONFIG_PATH]).decode('utf-8')
    builder.require(readback == modified, 'modified unixnu.toml readback mismatch')
    args_line = [line for line in modified.splitlines() if line.startswith('args = "')]
    builder.require(args_line == [line for line in original.splitlines() if line.startswith('args = "')],
                    'boot args changed unexpectedly')

    uefi = builder.parse_boot_v4(UEFI_BOOT.read_bytes())
    builder.require(uefi['ramdisk_size'] == 0 and uefi['kernel'][56:60] == b'ARMd',
                    'unexpected UEFI boot image layout')

    hold_fat_bytes = hold_fat.read_bytes()
    packed = builder.unxNfat1_encode(hold_fat_bytes, str(tiano))
    raw_packed = len(packed)
    builder.require(builder.unxNfat1_decode(packed, str(tiano)) == hold_fat_bytes,
                    'hold payload UNXNFAT1 round-trip failed')
    packed += b'\x00' * (-len(packed) % builder.PAGE)
    image, layout = builder.build_embed_candidate(uefi, hold_fat_bytes, packed)

    out_img = out_dir / 'tb321fu-boot-v4-embedded-payload-hold.img'
    out_img.write_bytes(image)
    base_fat_sha256 = manifest['payload']['fat_sha256']
    hold_fat_sha256 = sha256_file(hold_fat)
    record = {
        'purpose': 'diagnostic hold variant: default entry reset instead of xnu',
        'base_uefi_boot': {
            'path': build_tools.describe_path(UEFI_BOOT, ROOT),
            'bytes': UEFI_BOOT.stat().st_size,
            'sha256': UEFI_BOOT_SHA256,
        },
        'base_payload_fat': {
            'path': build_tools.describe_path(base_fat, ROOT),
            'bytes': base_fat.stat().st_size,
            'sha256': base_fat_sha256,
        },
        'base_payload_fat_sha256': base_fat_sha256,
        'hold_payload_fat': {
            'path': build_tools.describe_path(hold_fat, ROOT),
            'bytes': hold_fat.stat().st_size,
            'sha256': hold_fat_sha256,
        },
        'hold_payload_fat_sha256': hold_fat_sha256,
        'source_date_epoch': source_date_epoch,
        'config': {
            'path': CONFIG_PATH,
            'original_sha256': builder.sha256(original.encode()),
            'modified_sha256': builder.sha256(modified.encode()),
            'original_bytes': len(original.encode()),
            'modified_bytes': len(modified.encode()),
            'diff': 'default = "xnu" -> default = "reset"',
        },
        'candidate': {
            'path': build_tools.describe_path(out_img, ROOT),
            **layout,
            'sha256': builder.sha256(image),
            'packed_unxnfat1_bytes': raw_packed,
            'packed_unxnfat1_sha256': builder.sha256(packed[:raw_packed]),
        },
        'build_tools': build_tools.build_tools_manifest(
            mtools=tools, tiano=tiano, source_date_epoch=source_date_epoch),
        'device_operations': False,
        'flash_performed': False,
    }
    (out_dir / 'embed-hold-manifest.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(record, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
