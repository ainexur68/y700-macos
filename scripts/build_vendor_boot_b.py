#!/usr/bin/env python3
"""Build the TB321FU slot-b vendor_boot image without touching the device.

The image is a stock Android vendor_boot v4 container whose vendor ramdisk is
replaced by a FAT payload holding:

    EFI/UniXNU/unixnu.toml
    EFI/UniXNU/Payloads/kernel.macho        (LZMA_ALONE, DarwinBoot expands it)
    EFI/UniXNU/Payloads/kernel.macho.adt    (Apple device tree sidecar)
    EFI/UniXNU/Payloads/scratch-data.img    (Data volume seed)

Everything outside the vendor ramdisk in the stock container (header fields,
DTB, ramdisk table, bootconfig, vbmeta and AVB footer) is preserved byte for
byte except for the fields that must describe the new ramdisk. No signing key
is read, no network request is made and no fastboot command is executed.

Run inside WSL (Python 3.11+ and mtools required):

    python3 scripts/build_vendor_boot_b.py \
      --stock backups/TB321FU-ZUXOS-1.5.10.184/partitions/vendor_boot_b.img \
      --kernel inputs/ci/prelink-50815881824/kernel/kernel.macho \
      --data-seed inputs/ci/seed-50807925456/data.dbr \
      --output inputs/vendor_boot_b/stage1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'port' / 'tb321fu' / 'tools'
FRAMEWORK_ROOT = (
    ROOT / 'upstream' / 'UniXNU'
    if (ROOT / 'upstream' / 'UniXNU' / 'scripts' / 'unixnu').is_dir()
    else ROOT / 'port' / 'tb321fu' / '.work' / 'UniXNU'
)
FRAMEWORK = FRAMEWORK_ROOT / 'scripts'
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(FRAMEWORK))

from unixnu import devicetree, profiles  # noqa: E402
from unixnu.config import load_toml  # noqa: E402
from check_adt_identity import inspect as inspect_adt  # noqa: E402
sys.path.insert(0, str(TOOLS / 'verify'))
from verify_adt import inspect_adt as inspect_gic_adt  # noqa: E402

sys.path.insert(0, str(ROOT / 'scripts'))
import fdt_dump  # noqa: E402
import payload_checks  # noqa: E402
from hardware_facts import (  # noqa: E402
    validate_cpu_topology,
    validate_optional_timebase_frequency,
)

PAGE = 4096
HEADER_MAGIC = b'VNDRBOOT'
FOOTER_MAGIC = b'AVBf'
TABLE_OFFSET = 28 + 2048 + 4 + 16 + 8 + 8
PARTITION_BYTES = 100_663_296  # measured boot_b / vendor_boot_b size on TB321FU
DATA_SEED_NAME = 'Payloads/scratch-data.img'
KERNEL_NAME = 'Payloads/kernel.macho'
ADT_NAME = 'Payloads/kernel.macho.adt'
CONFIG_NAME = 'unixnu.toml'
VOLUME = 'UNIXNU'
FAT_SERIAL = '53484e47'
BOOT_ARGS_LIMIT = 1020


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def align(value: int) -> int:
    return -(-value // PAGE) * PAGE


# ---- vendor_boot v4 container ------------------------------------------------
# Layout copied from UniXNU/scripts/unixnu/vendor_boot.py (pinned framework):
#   header (page) | ramdisk | dtb | vendor ramdisk table | bootconfig | vbmeta
#   AVB footer in the last 64 bytes.
def parse_vendor_boot(data: bytes) -> dict:
    require(data[:8] == HEADER_MAGIC, 'not a vendor_boot image: header magic missing')
    version, page = struct.unpack_from('<2I', data, 8)
    require(version == 4, f'vendor_boot v{version} is not supported; only v4 has the ramdisk table')
    require(page == PAGE, f'unexpected vendor_boot page size {page}')
    ramdisk_size = struct.unpack_from('<I', data, 24)[0]
    ramdisk_address = struct.unpack_from('<I', data, 20)[0]
    dtb_size = struct.unpack_from('<I', data, 2100)[0]
    table_size, table_count, table_entry, bootconfig_size = struct.unpack_from('<4I', data, TABLE_OFFSET)

    dtb_start = align(PAGE + ramdisk_size)
    table_start = align(dtb_start + dtb_size)
    bootconfig_start = align(table_start + table_size)
    vbmeta_start = align(bootconfig_start + bootconfig_size)
    require(vbmeta_start <= len(data), 'parsed vendor_boot layout exceeds the image')

    footer = data[-64:]
    vbmeta = b''
    if footer[:4] == FOOTER_MAGIC:
        _major, _minor = struct.unpack_from('<2I', footer, 4)
        _original, vbmeta_offset, vbmeta_size = struct.unpack_from('>3Q', footer, 12)
        require(vbmeta_offset + vbmeta_size <= len(data), 'AVB footer points outside the image')
        vbmeta = data[vbmeta_offset:vbmeta_offset + vbmeta_size]
    return {
        'header': data[:PAGE],
        'ramdisk': data[PAGE:PAGE + ramdisk_size],
        'ramdisk_address': ramdisk_address,
        'dtb': data[dtb_start:dtb_start + dtb_size],
        'table': bytearray(data[table_start:table_start + table_size]),
        'table_count': table_count,
        'table_entry': table_entry,
        'bootconfig': data[bootconfig_start:bootconfig_start + bootconfig_size],
        'vbmeta': vbmeta,
        'footer': footer,
        'partition_bytes': len(data),
    }


def pack_vendor_boot(parts: dict, ramdisk: bytes) -> tuple[bytes, dict]:
    dtb_start = align(PAGE + len(ramdisk))
    table_start = align(dtb_start + len(parts['dtb']))
    bootconfig_start = align(table_start + len(parts['table']))
    vbmeta_start = align(bootconfig_start + len(parts['bootconfig']))
    total = vbmeta_start + len(parts['vbmeta'])
    require(total <= parts['partition_bytes'],
            f'image needs {total} bytes but the partition holds {parts["partition_bytes"]}')

    header = bytearray(parts['header'])
    struct.pack_into('<I', header, 24, len(ramdisk))
    table = bytearray(parts['table'])
    for index in range(parts['table_count']):
        struct.pack_into('<2I', table, index * parts['table_entry'], len(ramdisk), 0)

    image = bytearray(parts['partition_bytes'])
    image[0:PAGE] = header
    image[PAGE:PAGE + len(ramdisk)] = ramdisk
    image[dtb_start:dtb_start + len(parts['dtb'])] = parts['dtb']
    image[table_start:table_start + len(table)] = table
    image[bootconfig_start:bootconfig_start + len(parts['bootconfig'])] = parts['bootconfig']
    image[vbmeta_start:vbmeta_start + len(parts['vbmeta'])] = parts['vbmeta']
    if parts['vbmeta']:
        footer = bytearray(parts['footer'])
        struct.pack_into('>3Q', footer, 12, vbmeta_start, vbmeta_start, len(parts['vbmeta']))
        image[-64:] = footer
    report = {
        'ramdisk_bytes': len(ramdisk),
        'ramdisk_address': parts['ramdisk_address'],
        'dtb_offset': dtb_start,
        'table_offset': table_start,
        'bootconfig_offset': bootconfig_start,
        'vbmeta_offset': vbmeta_start,
    }
    return bytes(image), report


# ---- minimal FDT used as ADT generation input --------------------------------
# The TB321FU bring-up only needs a valid platform identity and /chosen handoff
# in the first boot; the live hardware tree is supplied to UEFI separately.
def fdt_blob(root: dict) -> bytes:
    strings = bytearray()
    name_offsets: dict[str, int] = {}

    def prop_name(name: str) -> int:
        if name not in name_offsets:
            name_offsets[name] = len(strings)
            strings.extend(name.encode() + b'\0')
        return name_offsets[name]

    structure = bytearray()

    def emit(node: dict) -> None:
        structure.extend(struct.pack('>I', 1))
        structure.extend(node['name'].encode() + b'\0')
        while len(structure) % 4:
            structure.append(0)
        for key, value in node.get('props', {}).items():
            if isinstance(value, int):
                value = struct.pack('>I', value)
            elif isinstance(value, str):
                value = value.encode() + b'\0'
            elif isinstance(value, list):
                value = b''.join(struct.pack('>I', item) for item in value)
            structure.extend(struct.pack('>III', 3, len(value), prop_name(key)))
            structure.extend(value)
            while len(structure) % 4:
                structure.append(0)
        for child in node.get('children', []):
            emit(child)
        structure.extend(struct.pack('>I', 2))

    emit(root)
    structure.extend(struct.pack('>I', 9))
    reserve = bytes(16)
    off_struct = 40 + len(reserve)
    off_strings = off_struct + len(structure)
    total = off_strings + len(strings)
    header = struct.pack('>10I', 0xd00dfeed, total, off_struct, off_strings, 40,
                         17, 16, 0, len(strings), len(structure))
    return header + reserve + bytes(structure) + bytes(strings)


def minimal_dtb(
    *,
    cpu_affinities: list[int] | None,
    cpu_compatibles: list[str] | None,
    cluster_types: list[str | None] | None = None,
    timebase_frequency_hz: int | None = None,
) -> bytes:
    """Refuse the legacy synthetic-DTB path.

    A valid TB321FU ADT must preserve the complete live FDT (all memory banks,
    reserved-memory, CPU MPIDRs and GIC topology). This builder cannot safely
    reconstruct those facts from a single DRAM span or SoC guesses.
    """
    validate_cpu_topology(cpu_affinities, cpu_compatibles, cluster_types)
    validate_optional_timebase_frequency(timebase_frequency_hz)
    raise ValueError(
        "synthetic DTB generation is disabled; provide two matching clean live-FDT captures "
        "and convert the reviewed raw FDT instead"
    )


# ---- FAT payload -------------------------------------------------------------
def mtools_command(name: str, explicit: str | None) -> list[str]:
    if explicit:
        root = Path(explicit).expanduser().resolve(strict=True)
        return [str(root / name)]
    found = shutil.which(name)
    if found:
        return [found]
    raise SystemExit(f'mtools {name} not found; install mtools, add it to PATH, or pass --mtools-bin')


def run_mtools(name: str, args: list[str], explicit: str | None) -> None:
    import subprocess
    command = mtools_command(name, explicit) + args
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1', TZ='UTC')
    result = subprocess.run(command, env=env, capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(f'{name} failed: {result.stdout[-2000:]}{result.stderr[-2000:]}')


def write_payload_fat(stage: Path, fat: Path, size_mib: int, mtools_bin: str | None) -> None:
    sectors = size_mib * 2048
    fat.parent.mkdir(parents=True, exist_ok=True)
    run_mtools('mformat', ['-C', '-F', '-T', str(sectors), '-v', VOLUME,
                           '-N', FAT_SERIAL, '-i', str(fat), '::'], mtools_bin)
    # mcopy -s creates the directory tree in the FAT image; copying individual
    # files into a not-yet-existing subdirectory would fail with mtools 4.x.
    for entry in sorted(stage.iterdir()):
        run_mtools('mcopy', ['-i', str(fat), '-s', '-Q', '-m', str(entry), '::/'], mtools_bin)
    for path in stage.rglob('*'):
        if path.is_file():
            print(f'  payload file: {path.relative_to(stage)}')


def fat_listing(fat: Path, mtools_bin: str | None) -> list[str]:
    import subprocess
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1', TZ='UTC')
    result = subprocess.run(mtools_command('mdir', mtools_bin) +
                            ['-/', '-b', '-i', str(fat), '::'], env=env,
                            capture_output=True, text=True)
    if result.returncode:
        raise SystemExit('mdir failed: ' + result.stderr[-2000:])
    return [line for line in result.stdout.splitlines() if line.strip()]


def fat_read(fat: Path, name: str, mtools_bin: str | None) -> bytes:
    import subprocess
    env = dict(os.environ, MTOOLS_SKIP_CHECK='1', TZ='UTC')
    result = subprocess.run(mtools_command('mtype', mtools_bin) +
                            ['-i', str(fat), '::/' + name], env=env,
                            capture_output=True)
    if result.returncode:
        raise SystemExit(f'mtype {name} failed: ' + result.stderr.decode(errors='replace')[-2000:])
    return result.stdout


# ---- boot arguments ----------------------------------------------------------
def boot_args(board: dict, extra: list[str] | None = None) -> str:
    args = list(board['payload']['kernel_args'])
    for group in extra or []:
        args.extend(group.split())
    ordered: list[str] = []
    seen: dict[str, int] = {}
    for token in args:
        key = token.split('=', 1)[0] if '=' in token else token
        if key in seen:
            ordered[seen[key]] = token
        else:
            seen[key] = len(ordered)
            ordered.append(token)
    line = ' '.join(ordered)
    require(len(line.encode()) < BOOT_ARGS_LIMIT,
            f'boot args exceed DarwinBoot budget: {len(line.encode())}')
    if board.get('board', {}).get('name') != 'tb321fu-xnu-early-minimal':
        require('tb710fu-root-partition=userdata' in ordered,
                'board.toml must select the existing userdata GPT partition')
    return line


def config_text(args: str) -> str:
    return (f'version = 1\n[boot]\ntimeout = 3\ndefault = "xnu"\n[kits]\nautoload = false\n'
            f'[[entry]]\nid = "xnu"\ntitle = "UniXNU"\ntype = "xnu"\n'
            f'path = "{KERNEL_NAME}"\ninitrd = "{DATA_SEED_NAME}"\nargs = "{args}"\n'
            '[[entry]]\nid = "reset"\ntitle = "Restart"\ntype = "action"\naction = "reset"\n'
            '[[entry]]\nid = "shutdown"\ntitle = "Power off"\ntype = "action"\naction = "shutdown"\n').encode()


# ---- LZMA kernel -------------------------------------------------------------
def lzma_kernel(kernel: bytes) -> bytes:
    options = {'id': lzma.FILTER_LZMA1, 'dict_size': 8 << 20, 'lc': 3, 'lp': 0, 'pb': 2, 'preset': 6}
    encoded = lzma.compress(kernel, format=lzma.FORMAT_ALONE, filters=[options])
    # DarwinBoot's LZMA_ALONE probe reads an 8-byte LE uncompressed size at offset 5.
    encoded = encoded[:5] + struct.pack('<Q', len(kernel)) + encoded[13:]
    decoder = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=[options])
    require(decoder.decompress(encoded[13:]) == kernel and decoder.eof and not decoder.unused_data,
            'LZMA raw-stream roundtrip failed')
    return encoded


def merged_config(board_path: Path) -> dict:
    """Layer arch -> local SoC -> OS profile -> board, exactly as unixnu payload does."""
    raw = tomllib.loads(board_path.read_text(encoding='utf-8'))
    os_name = raw['board']['os_profile']
    os_root = FRAMEWORK_ROOT / 'profiles' / 'os' / os_name
    arch_name = load_toml(os_root / 'profile.toml').get('os', {}).get('arch', 'arm64')
    soc_path = board_path.parent / 'soc' / 'soc.toml'
    if not soc_path.is_file() and board_path.parent.parent.name == 'profiles':
        soc_path = board_path.parents[2] / 'soc' / 'soc.toml'
    layers = [
        FRAMEWORK_ROOT / 'profiles' / 'arch' / arch_name / 'profile.toml',
        soc_path,
        os_root / 'profile.toml',
        board_path,
    ]
    result: dict = {}
    for path in layers:
        result = profiles.merge(result, load_toml(path))
    return result


def resolve_live_fdt(args: argparse.Namespace) -> tuple[bytes, dict | None]:
    """Import two matching clean Y7FDTDMP live-FDT captures, or fail closed."""
    first = getattr(args, 'live_fdt', None)
    second = getattr(args, 'live_fdt_2', None)
    if (first is None) != (second is None):
        raise ValueError('both --live-fdt and --live-fdt-2 are required for paired capture verification')
    if first is None:
        dtb_bytes = minimal_dtb(
            cpu_affinities=None, cpu_compatibles=None,
            cluster_types=None, timebase_frequency_hz=None,
        )
        return dtb_bytes, None
    try:
        raw_fdt, summary = fdt_dump.verify_matching_live_fdt_pair(Path(first), Path(second))
    except (OSError, fdt_dump.FdtDumpError) as exc:
        raise ValueError(f'live-FDT import failed: {exc}') from exc
    banks = summary['memory_banks']
    if len(banks) != 1:
        raise ValueError(
            f'live-FDT declares {len(banks)} memory banks (contiguous={summary["memory_layout"]["contiguous"]}); '
            'pinned devicetree.generate() requires a single contiguous range and multi-bank collapsing is forbidden'
        )
    bank_base = int(banks[0]['base'], 16)
    bank_size = int(banks[0]['size'], 16)
    try:
        fdt_dump.validate_dram_window(bank_base, bank_size)
    except fdt_dump.FdtDumpError as exc:
        raise ValueError(str(exc)) from exc
    return raw_fdt, summary


def build(args: argparse.Namespace) -> dict:
    board_path = Path(args.board).resolve(strict=True)
    board = merged_config(board_path)
    stock_path = Path(args.stock).resolve(strict=True)
    kernel_path = Path(args.kernel).resolve(strict=True)
    seed_path = Path(args.data_seed).resolve(strict=True)
    stock = stock_path.read_bytes()
    require(len(stock) == PARTITION_BYTES,
            f'stock vendor_boot_b is {len(stock)} bytes, expected {PARTITION_BYTES}')
    parts = parse_vendor_boot(stock)

    kernel = kernel_path.read_bytes()
    seed = seed_path.read_bytes()
    seed_max = int(board['payload']['size_mib']) * 1024 * 1024 - 2 * 1024 * 1024
    require(len(seed) < seed_max, f'data seed {len(seed)} exceeds the payload FAT allowance {seed_max}')

    line = boot_args(board, args.extra_args)
    projected_adt: bytes | None = None
    projected_report: dict | None = None
    if getattr(args, 'projected_adt_from', None):
        if getattr(args, 'live_fdt', None) or getattr(args, 'live_fdt_2', None):
            raise ValueError('--projected-adt-from cannot be combined with --live-fdt/--live-fdt-2')
        if not getattr(args, 'cntfrq_json', None):
            raise ValueError('--cntfrq-json is required with --projected-adt-from')
        import project_live_fdt_adt
        cntfrq_meta = json.loads(Path(args.cntfrq_json).read_text(encoding='utf-8'))
        cntfrq_hz = int(cntfrq_meta['cntfrq_el0_hz'])
        _raw_p, fdt_summary = fdt_dump.load_live_fdt_capture(Path(args.projected_adt_from))
        if 'fdt_sha256' in cntfrq_meta and cntfrq_meta['fdt_sha256'] != fdt_summary['fdt_sha256']:
            raise ValueError('CNTFRQ JSON fdt_sha256 does not match --projected-adt-from')
        projected_adt, projected_report = project_live_fdt_adt.build_projected_adt(
            live_fdt_path=Path(args.projected_adt_from),
            cntfrq_hz=cntfrq_hz,
            board_path=board_path,
            unique_chip_id=args.unique_chip_id,
        )
        dtb_bytes = b''
    else:
        dtb_bytes, fdt_summary = resolve_live_fdt(args)
    encoded = lzma_kernel(kernel)

    with tempfile.TemporaryDirectory(prefix='tb321fu-vendor-boot-') as temporary:
        work = Path(temporary)
        if projected_adt is not None:
            adt = projected_adt
        else:
            hardware = work / 'hardware.dtb'
            hardware.write_bytes(dtb_bytes)
            adt = devicetree.generate(hardware, board, unique_chip_id=args.unique_chip_id, data=True)
        expected_model = board['adt']['root']['string']['model']
        identity = inspect_adt(adt, expected_model)
        failures = [item['check'] for item in identity['findings'] if item['result'] == 'FAIL']
        require(not failures, 'ADT identity checks failed: ' + ', '.join(failures))

        # The identity checker alone does not prove that Darwin's interrupt
        # controller can be discovered. Keep candidate packaging fail-closed
        # until the generated ADT carries the TB321FU GICv3 contract.
        gic_report = inspect_gic_adt(adt, require_model=expected_model,
                                     require_compatible='K114cAP')
        require(gic_report['passed'],
                'ADT platform/GIC contract failed: ' + '; '.join(gic_report['failures']))
        try:
            data_ramdisk = payload_checks.verify_data_ramdisk(adt, seed)
        except payload_checks.PayloadContractError as error:
            raise ValueError('ADT/data-seed ramdisk contract violated: ' + str(error)) from error
        stage = work / 'stage'
        for relative in ('EFI/UniXNU/Payloads',):
            (stage / relative).mkdir(parents=True)
        (stage / 'EFI/UniXNU' / CONFIG_NAME).write_bytes(config_text(line))
        (stage / 'EFI/UniXNU' / KERNEL_NAME).write_bytes(encoded)
        (stage / 'EFI/UniXNU' / ADT_NAME).write_bytes(adt)
        (stage / 'EFI/UniXNU' / DATA_SEED_NAME).write_bytes(seed)

        fat = work / 'payload.img'
        write_payload_fat(stage, fat, int(board['payload']['size_mib']), args.mtools_bin)
        listing = set(fat_listing(fat, args.mtools_bin))
        expected = {f'::/EFI/', '::/EFI/UniXNU/', '::/EFI/UniXNU/Payloads/',
                    '::/EFI/UniXNU/' + CONFIG_NAME,
                    '::/EFI/UniXNU/' + KERNEL_NAME,
                    '::/EFI/UniXNU/' + ADT_NAME,
                    '::/EFI/UniXNU/' + DATA_SEED_NAME}
        require(listing == expected, f'unexpected FAT listing: {sorted(listing)}')
        readbacks = {
            CONFIG_NAME: fat_read(fat, 'EFI/UniXNU/' + CONFIG_NAME, args.mtools_bin),
            KERNEL_NAME: fat_read(fat, 'EFI/UniXNU/' + KERNEL_NAME, args.mtools_bin),
            ADT_NAME: fat_read(fat, 'EFI/UniXNU/' + ADT_NAME, args.mtools_bin),
            DATA_SEED_NAME: fat_read(fat, 'EFI/UniXNU/' + DATA_SEED_NAME, args.mtools_bin),
        }
        require(readbacks[CONFIG_NAME] == config_text(line), 'unixnu.toml readback mismatch')
        require(readbacks[KERNEL_NAME] == encoded, 'kernel readback mismatch')
        require(readbacks[ADT_NAME] == adt, 'ADT readback mismatch')
        require(readbacks[DATA_SEED_NAME] == seed, 'data seed readback mismatch')

        fat_bytes = fat.read_bytes()
        image, layout = pack_vendor_boot(parts, fat_bytes)
        expected_header = bytearray(stock[:PAGE])
        struct.pack_into('<I', expected_header, 24, len(fat_bytes))
        require(image[:PAGE] == bytes(expected_header), 'header changed outside ramdisk size')
        reparsed = parse_vendor_boot(image)
        require(reparsed['ramdisk'] == fat_bytes, 'output ramdisk readback mismatch')
        require(reparsed['dtb'] == parts['dtb'], 'output DTB changed')
        require(reparsed['table_count'] == parts['table_count'] and
                all(struct.unpack_from('<2I', reparsed['table'], i * parts['table_entry']) ==
                    (len(fat_bytes), 0) for i in range(parts['table_count'])),
                'output ramdisk table does not describe the new ramdisk')
        require(reparsed['bootconfig'] == parts['bootconfig'], 'output bootconfig changed')
        require(reparsed['vbmeta'] == parts['vbmeta'], 'output vbmeta changed')
        if parts['vbmeta']:
            require(reparsed['footer'][:4] == FOOTER_MAGIC and
                    struct.unpack_from('>Q', reparsed['footer'], 28)[0] == len(parts['vbmeta']),
                    'output AVB footer was not retargeted to the moved vbmeta')

        output = Path(args.output).resolve()
        require(not output.exists(), f'output directory exists: {output}')
        output.mkdir(parents=True)
        target = output / 'vendor_boot_b.img'
        target.write_bytes(image)
        require(sha_file(target) == sha(image), 'final image readback failed')
        # Keep the exact sidecar for audit; it is already inside the FAT payload.
        (output / 'kernel.macho.adt').write_bytes(adt)

        report = {
            'schema_version': 1,
            'stage': 'tb321fu-unsigned-vendor-boot-b',
            'board_name': board['board']['name'],
            'profile': board['board']['os_profile'],
            'boot_args': line,
            'inputs': {
                'stock': {'path': str(stock_path), 'bytes': len(stock), 'sha256': sha(stock)},
                'kernel': {'path': str(kernel_path), 'bytes': len(kernel), 'sha256': sha(kernel)},
                'data_seed': {'path': str(seed_path), 'bytes': len(seed), 'sha256': sha(seed)},
                'board': {'path': str(Path(args.board).resolve()), 'sha256': sha_file(Path(args.board))},
            },
            'adt': {'bytes': len(adt), 'sha256': sha(adt), 'unique_chip_id': args.unique_chip_id,
                    'source': ('projected SHA-256-verified Y7FDTDMP live-FDT + CNTFRQ_EL0'
                               if projected_report is not None
                               else ('paired clean Y7FDTDMP live-FDT capture'
                                     if fdt_summary is not None
                                     else 'minimal bring-up DTB from board.toml; no hardware nodes exported')),
                    'live_fdt': ({
                        'fdt_sha256': fdt_summary['fdt_sha256'],
                        'payload_crc32': fdt_summary['payload_crc32'],
                        'memory_banks': fdt_summary['memory_banks'],
                        'memory_layout': fdt_summary['memory_layout'],
                        'reserved_memory_count': len(fdt_summary['reserved_memory']),
                        'dynamic_reserved_memory_count': len(fdt_summary['dynamic_reserved_memory']),
                        'memreserve_count': len(fdt_summary['memreserve']),
                        **({'verified_hardware_projection': True,
                            'cntfrq_el0_hz': projected_report['cntfrq_el0_hz'],
                            'projected_dram_window': projected_report['projected_dram_window'],
                            'projected_gicv3': projected_report['projected_gicv3']}
                           if projected_report is not None
                           else {'paired_capture_sha256_match': True}),
                    } if fdt_summary is not None else None),
                    'data_ramdisk': data_ramdisk},
            'kernel_lzma': {'bytes': len(encoded), 'sha256': sha(encoded), 'raw_roundtrip': 'PASS'},
            'payload': {'bytes': len(fat_bytes), 'sha256': sha(fat_bytes), 'files': sorted(listing),
                        'readback_sha256': {name: sha(value) for name, value in readbacks.items()}},
            'vendor_boot': layout,
            'image': {'bytes': len(image), 'sha256': sha(image), 'path': str(target)},
            'outer_vendor_fields_preserved': True,
            'signing_performed': False,
            'device_operations': False,
            'hardware_boot_verified': False,
        }
        (output / 'vendor_boot_b.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps({
            'image': str(target), 'bytes': len(image), 'sha256': sha(image),
            'payload_bytes': len(fat_bytes), 'boot_args': line,
        }, indent=2))
        return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stock', required=True, help='stock vendor_boot_b.img from the backup')
    parser.add_argument('--kernel', required=True, help='prelinked kernel.macho')
    parser.add_argument('--data-seed', required=True, help='data.dbr')
    parser.add_argument('--board', default=str(ROOT / 'port/tb321fu/board.toml'))
    parser.add_argument('--unique-chip-id', default='0xa85f1ebf')
    parser.add_argument('--live-fdt', default=None, help='first Y7FDTDMP v1 live-FDT capture')
    parser.add_argument('--live-fdt-2', default=None, help='second Y7FDTDMP v1 live-FDT capture from same boot')
    parser.add_argument('--projected-adt-from', default=None,
                        help='SHA-256-verified Y7FDTDMP live-FDT capture for zero-gap high-DRAM/GIC/CPU ADT projection')
    parser.add_argument('--cntfrq-json', default=None,
                        help='measured CNTFRQ_EL0 JSON companion required with --projected-adt-from')
    parser.add_argument('--mtools-bin', default=None, help='directory containing mformat/mcopy/mdir/mtype')
    parser.add_argument('--extra-args', action='append', default=[], metavar='ARGS',
                        help='override or append boot arguments (last value wins per key)')
    parser.add_argument('--output', required=True, help='new directory for vendor_boot_b.img')
    args = parser.parse_args()
    try:
        build(args)
    except (ValueError, KeyError, OSError, struct.error, lzma.LZMAError) as error:
        parser.exit(1, 'Refused to build vendor_boot_b: ' + str(error) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
