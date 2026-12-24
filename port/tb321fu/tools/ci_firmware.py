"""Assemble reviewed source inputs, invoke official firmware build, verify the actual FD."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from ci_kernel import ROOT, LOCK, PROFILE, command, status_snapshot
from uefi_fv import inspect

REQUIRED = [
    'UniXNUPkg/Application/UniXNU/UniXNU.inf',
    'UniXNUPkg/Driver/UniXNUDxe/UniXNUDxe.inf',
    'UniXNUPkg/Driver/UniXNURamDiskDxe/UniXNURamDiskDxe.inf',
    'DarwinBootPkg/Driver/DarwinBoot.inf',
    'MdeModulePkg/Universal/Disk/DiskIoDxe/DiskIoDxe.inf',
    'MdeModulePkg/Universal/Disk/PartitionDxe/PartitionDxe.inf',
    'FatPkg/EnhancedFatDxe/Fat.inf',
    'MdeModulePkg/Universal/Disk/UnicodeCollation/EnglishDxe/EnglishDxe.inf',
    'SiliciumPkg/Drivers/SimpleFbDxe/SimpleFbDxe.inf',
    'tb321fuPkg/Drivers/Tb321fuKeyInputDxe/Tb321fuKeyInputDxe.inf',
    'tb321fuPkg/Drivers/Tb321fuRamoopsDxe/Tb321fuRamoopsDxe.inf',
]

def finalize_uncompressed_boot_metadata(meta, payload: bytes, final_img: bytes, shim_len: int) -> dict:
    """Describe the final uncompressed Android boot image, not its gzip precursor."""
    if len(payload) <= 64 or payload[56:60] != b'ARMd':
        raise ValueError('final BootShim/FD kernel payload is missing its ARM64 image header')
    meta.update({
        'kernel_sha256': hashlib.sha256(payload).hexdigest(),
        'kernel_compression': 'none',
        'append_dtb': False,
        'shim_bytes': shim_len,
        'text_offset': '0x0',
        'arm64_flags': '0xa',
        'signature_size': 0,
        'image_bytes': len(final_img),
        'image_sha256': hashlib.sha256(final_img).hexdigest(),
    })
    return meta


UFS_REQUIRED = [
    'QcomPkg/Drivers/SmemDxe/SmemDxe.inf',
    'QcomPkg/Drivers/HWIODxe/HWIODxe.inf',
    'QcomPkg/Drivers/CmdDbDxe/CmdDbDxe.inf',
    'QcomPkg/Drivers/PwrUtilsDxe/PwrUtilsDxe.inf',
    'QcomPkg/Drivers/NpaDxe/NpaDxe.inf',
    'QcomPkg/Drivers/RpmhDxe/RpmhDxe.inf',
    'QcomPkg/Drivers/ClockDxe/ClockDxe.inf',
    'QcomPkg/Drivers/UFSDxe/UFSDxe.inf',
]


def firmware_patches(directory):
    """Return the ordered series for each checkout, including LZMA-only patches."""
    groups = {'unixnu': [], 'simplefb': [], 'darwinboot': []}
    for path in sorted(directory.glob('*.patch')):
        parts = path.stem.split('-', 2)
        if (len(parts) != 3 or not re.fullmatch(r'[0-9]{4}', parts[0])
                or parts[1] not in groups or not parts[2]):
            raise SystemExit('Unrouted firmware patch: ' + path.name)
        groups[parts[1]].append(path)
    for target, required in (('unixnu', {'0003', '0005'}), ('simplefb', {'0001'}),
                             ('darwinboot', {'0002', '0004'})):
        numbers = [p.name[:4] for p in groups[target]]
        if missing := required.difference(numbers):
            raise SystemExit(f'Missing {target} firmware patches: {sorted(missing)}')
        if len(set(numbers)) != len(numbers):
            raise SystemExit('Duplicate firmware patch number for ' + target)
    return groups


def check_revision(path, expected):
    actual = subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'], text=True).strip()
    if actual != expected:
        raise SystemExit(f'Unexpected source revision for {path}: {actual}, expected {expected}')


def patch_series(tree, patches, *, check_only):
    args = ['git', '-C', tree, 'apply', '--verbose', '--ignore-whitespace']
    command([*args, '--check', *patches], ROOT)
    if not check_only:
        command([*args, *patches], ROOT)


def prepare_darwinboot(source, output):
    tree = source / 'drivers/DarwinBoot'
    if not (tree / '.git').exists():
        command(['git', '-C', source, 'submodule', 'update', '--init', '--depth', '1',
                 '--', 'drivers/DarwinBoot'], ROOT, output / 'darwinboot-submodule.log')
    check_revision(tree, LOCK['darwin_boot']['commit'])
    return tree


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['check-patches', 'build', 'collect'])
    parser.add_argument('--ufs', action='store_true',
                        help='build with the opt-in UFS publication chain (TB321FU_ENABLE_UFS=1)')
    parser.add_argument('--lzma', action='store_true',
                        help='apply the DarwinBoot LZMA kernel patch and build that loader variant')
    args = parser.parse_args()
    source, uefi = ROOT / '.work/UniXNU', ROOT / '.work/uefi-sheng'
    output = ROOT / '.work/firmware-artifacts'
    output.mkdir(parents=True, exist_ok=True)
    work = source / 'out/tb321fu' / PROFILE / 'tb321fu_macos'
    if args.mode == 'collect':
        if (work / 'logs').is_dir():
            shutil.copytree(work / 'logs', output / 'logs', dirs_exist_ok=True)
        for item in (ROOT / 'upstream.lock.json', ROOT / 'unixnu.lock'):
            if item.is_file():
                shutil.copy2(item, output / item.name)
        return
    for path, expected in ((source, LOCK['unixnu']['commit']), (uefi, LOCK['uefi']['commit'])):
        check_revision(path, expected)
    groups = firmware_patches(ROOT / 'firmware/patches')
    if args.mode == 'check-patches':
        patch_series(source, groups['unixnu'], check_only=True)
        patch_series(uefi, groups['simplefb'], check_only=True)
        if args.lzma:
            patch_series(prepare_darwinboot(source, output), groups['darwinboot'], check_only=True)
        return
    key_test = ROOT / 'firmware/overlay/Platforms/Lenovo/tb321fuPkg/Drivers/Tb321fuKeyInputDxe/Test/tb321fu_keys_host.c'
    key_binary = output / 'tb321fu-keys-host'
    command(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic', '-fsanitize=address,undefined',
             '-fno-omit-frame-pointer', key_test, '-o', key_binary], ROOT, output / 'input-test-build.log')
    command([key_binary], ROOT, output / 'input-test.log')
    log_test = ROOT / 'firmware/overlay/Platforms/Lenovo/tb321fuPkg/Drivers/Tb321fuRamoopsDxe/Test/ramoops_host.c'
    log_binary = output / 'ramoops-host'
    command(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic', '-fsanitize=address,undefined',
             '-fno-omit-frame-pointer', log_test, '-o', log_binary], ROOT, output / 'ramoops-test-build.log')
    command([log_binary], ROOT, output / 'ramoops-test.log')
    psci_test = ROOT / 'firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/Tb321fuResetSystemLib/Test/psci_host.c'
    psci_binary = output / 'psci-host'
    command(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic', '-fsanitize=address,undefined',
             '-fno-omit-frame-pointer', psci_test, '-o', psci_binary], ROOT, output / 'psci-test-build.log')
    command([psci_binary], ROOT, output / 'psci-test.log')
    repo_root = ROOT.parents[1]
    command([sys.executable, repo_root / 'tests/test_uefi_ramoops_writer.py'],
            repo_root, output / 'uefi-ramoops-host.log')
    command([sys.executable, repo_root / 'tests/test_xnu_early_log_marker.py'],
            repo_root, output / 'xnu-early-log-host.log')
    patch_series(source, groups['unixnu'], check_only=False)
    patch_series(uefi, groups['simplefb'], check_only=False)
    shutil.copytree(ROOT / 'firmware/overlay', uefi, dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    if args.ufs:
        dsc = uefi / 'Platforms/Lenovo/tb321fuPkg/tb321fu.dsc'
        text = dsc.read_text(encoding='utf-8')
        replaced, count = re.subn(r'^(\s*TB321FU_ENABLE_UFS\s*=\s*)0(\s*)$', r'\g<1>1\2', text, flags=re.M)
        if count != 1:
            raise SystemExit('Could not enable TB321FU_ENABLE_UFS exactly once in the deployed DSC')
        dsc.write_text(replaced, encoding='utf-8')
        os.environ['UNIXNU_ENABLE_UFS'] = '1'
    driver = [sys.executable, str(source / 'unixnu')]
    common = ['-D', str(ROOT), '--os', PROFILE]
    command(driver + ['defconfig', 'tb321fu_macos_defconfig'] + common, source, output / 'defconfig.log')
    if args.lzma:
        darwinboot = prepare_darwinboot(source, output)
        patch_series(darwinboot, groups['darwinboot'], check_only=False)
        os.environ['UNIXNU_ENABLE_LZMA'] = '1'
        dsc = uefi / 'Platforms/Lenovo/tb321fuPkg/tb321fu.dsc'
        dtext = dsc.read_text(encoding='utf-8')
        flat = '  DarwinBootPkg/Driver/DarwinBoot.inf\n'
        block = ('  DarwinBootPkg/Driver/DarwinBoot.inf {\n'
                 '    <LibraryClasses>\n'
                 '      NULL|MdeModulePkg/Library/LzmaCustomDecompressLib/LzmaCustomDecompressLib.inf\n'
                 '      ExtractGuidedSectionLib|MdePkg/Library/DxeExtractGuidedSectionLib/DxeExtractGuidedSectionLib.inf\n'
                 '  }\n')
        if block not in dtext:
            if flat not in dtext:
                raise SystemExit('DarwinBoot DSC component not found')
            dtext = dtext.replace(flat, block, 1)
            dsc.write_text(dtext, encoding='utf-8')
    status_snapshot(driver, common, source, output / 'status.json')
    if args.ufs:
        gitlink = subprocess.check_output(
            ['git', '-C', str(uefi), 'ls-tree', 'HEAD', 'Binaries'], text=True).split()
        if len(gitlink) < 3:
            raise SystemExit('Cannot resolve Binaries gitlink in pinned UEFI checkout')
        pinned = gitlink[2]
        binaries = uefi / 'Binaries'
        if binaries.is_dir():
            shutil.rmtree(binaries)
        command(['git', 'clone', '--no-checkout',
                 'https://github.com/Project-Silicium/Device-Binaries.git', str(binaries)],
                ROOT, output / 'uefi-binaries-clone.log')
        command(['git', '-C', str(binaries), 'fetch', '--depth', '1', 'origin', pinned],
                ROOT, output / 'uefi-binaries-clone.log')
        command(['git', '-C', str(binaries), 'checkout', '--detach', pinned],
                ROOT, output / 'uefi-binaries-clone.log')
        published = binaries / 'giulia'
        board_view = binaries / 'tb321fu'
        shutil.copytree(published, board_view)
        for name in UFS_REQUIRED:
            if not (board_view / name).is_file():
                raise SystemExit('UFS chain INF missing: ' + name)
    else:
        board_view = uefi / 'Binaries/tb321fu'
        board_view.mkdir(parents=True, exist_ok=True)
    command(driver + ['build', 'firmware', '--uefi', str(uefi), '--target', 'DEBUG', '-j', '3'] + common, source, output / 'build-firmware.log')
    fd = uefi / 'Build/tb321fuPkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd'
    data = fd.read_bytes()
    if len(data) != 0x300000:
        raise SystemExit('FD size does not match 3 MiB layout')
    sys.path.insert(0, str(source / 'scripts'))
    from unixnu.cli import parser as cli_parser
    from unixnu.config import Context
    from unixnu import feeds
    ctx = Context(cli_parser().parse_args(['status'] + common))
    feeds.resolve(ctx)
    edk2 = ctx.modules[('refer', 'edk2')].path
    fields = {'uefi': str(uefi), 'tree': str(ctx.tree), 'edk2': str(edk2)}
    packages = [Path(item.format(**fields)) for item in ctx.board['firmware']['packages']]
    parsed = inspect(data)
    modules = []
    for name in REQUIRED:
        inf = next((root / name for root in packages if (root / name).is_file()), None)
        if inf is None:
            raise SystemExit('Required INF source not found: ' + name)
        match = re.search(r'^\s*FILE_GUID\s*=\s*([0-9A-Fa-f-]{36})', inf.read_text(), re.M)
        if not match or match.group(1).lower() not in parsed['file_guids']:
            raise SystemExit('Required module not found in nested FFS volumes: ' + name)
        modules.append({'inf': name, 'file_guid': match.group(1).lower()})
    report = {
        'stage': 'firmware-built',
        'target': 'AARCH64 DEBUG CLANGPDB',
        'uefi_source_commit': LOCK['uefi']['commit'],
        'framework_commit': LOCK['unixnu']['commit'],
        'fd_base': '0xA7100000',
        'bytes': len(data),
        'sha256': hashlib.sha256(data).hexdigest(),
        'required_modules': modules,
        'volumes': parsed['volumes'],
        'hardware_boot_verified': False,
    }
    (output / 'firmware-result.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    shutil.copy2(fd, output / 'SILICIUM_UEFI.fd')
    boot_dts = ROOT / 'dts/tb321fu-uefi-boot.dts'
    boot_dtb = output / 'tb321fu-uefi-boot.dtb'
    boot_img = output / 'tb321fu-uefi-boot.img'
    command(['dtc', '-I', 'dts', '-O', 'dtb', '-o', str(boot_dtb), str(boot_dts)], ROOT, output / 'dtc.log')
    command(driver + ['bootimg', '--uefi', str(uefi), '--fd', str(fd), '--dtb', str(boot_dtb),
                      '--ramdisk', 'none', '--output', str(boot_img)] + common, source, output / 'bootimg.log')
    # TB321FU stock ABL fastboot boot rejects gzip/trailing-DTB/non-zero v4 sig_size
    # and text_offset=0xA7100000; emit the hardware-verified uncompressed v4 image.
    import struct
    import zlib
    raw_img = boot_img.read_bytes()
    ksize = struct.unpack_from('<I', raw_img, 8)[0]
    payload = bytearray(zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw_img[4096:4096 + ksize]))
    shim_len = len(payload) - len(data)
    if shim_len <= 64 or payload[56:60] != b'ARMd' or bytes(payload[shim_len:]) != data:
        raise SystemExit('Unexpected BootShim/FD layout from unixnu bootimg')
    struct.pack_into('<QQ', payload, 8, 0x0, 0x400000)
    struct.pack_into('<Q', payload, 24, 0xa)
    hdr = bytearray(4096)
    struct.pack_into('<8sIIII', hdr, 0, b'ANDROID!', len(payload), 0, 0, 1584)
    struct.pack_into('<I', hdr, 40, 4)
    struct.pack_into('<I', hdr, 1580, 0)
    final_img = bytes(hdr) + bytes(payload) + bytes((-len(payload)) % 4096)
    boot_img.write_bytes(final_img)
    boot_json = output / 'boot.json'
    meta = json.loads(boot_json.read_text(encoding='utf-8')) if boot_json.is_file() else {}
    meta = finalize_uncompressed_boot_metadata(meta, payload, final_img, shim_len)
    (output / 'tb321fu-uefi-boot.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
    if boot_json.is_file():
        boot_json.unlink()
    print(json.dumps({key: report[key] for key in ('stage', 'bytes', 'sha256', 'hardware_boot_verified')}, indent=2))


if __name__ == '__main__':
    main()
