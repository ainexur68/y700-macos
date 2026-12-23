#!/usr/bin/env python3
"""Check TB321FU UEFI source policy and memory map invariants."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tomllib


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--uefi-root', type=Path, help='Optional pinned UEFI base for inherited DSC checks')
    parser.add_argument('--fd', type=Path, help='Optional compiled FD for exact length check')
    args = parser.parse_args()
    board = Path(__file__).resolve().parents[1]
    overlay = board.parents[2]
    config = tomllib.loads((overlay / 'Resources/Configs/tb321fu.toml').read_text(encoding='utf-8'))
    require(config['uefi_fd'] == {'base': 0xA7100000, 'size': 0x300000}, 'FD base or size changed without review')
    require(config['boot_image']['header_version'] == 4, 'Android boot header must remain v4')
    require(config['boot_image']['pagesize'] == 4096, 'Boot page size must remain 4096')

    text = (board / 'Library/MemoryMapLib/MemoryMapLib.c').read_text(encoding='utf-8')
    pattern = r'\{"([^"]+)",\s*(0x[0-9a-fA-F]+),\s*(0x[0-9a-fA-F]+),\s*(\w+),\s*(\w+),\s*(\w+),\s*(\w+),\s*(\w+)\}'
    regions = []
    for name, base, size, hob, resource, attributes, kind, arm in re.findall(pattern, text):
        regions.append({'name': name, 'base': int(base, 16), 'size': int(size, 16), 'hob': hob, 'resource': resource, 'attributes': attributes, 'kind': kind, 'arm': arm})
    require(len(regions) == 50, f'Expected 50 regions; found {len(regions)}')
    require(len({r['name'] for r in regions}) == len(regions), 'Duplicate memory region name')
    for region in regions:
        require(region['size'] > 0 and region['base'] + region['size'] <= 1 << 64, 'Invalid range: ' + region['name'])
    ordered = sorted(regions, key=lambda r: r['base'])
    for left, right in zip(ordered, ordered[1:]):
        require(left['base'] + left['size'] <= right['base'], 'Overlapping map regions: ' + left['name'] + '/' + right['name'])
    by_name = {r['name']: r for r in regions}
    expected = {
        'FD_Reserved': (0xA7000000, 0xFF000),
        'Mailbox_Reserved': (0xA70FF000, 0x1000),
        'UEFI_FD': (0xA7100000, 0x300000),
        'Payload_Reserved': (0xAC400000, 0x04000000),
        'Display_Demura': (0xA3600000, 0x2B00000),
        'Display_Reserved': (0xD5100000, 0x2B00000),
    }
    for name, pair in expected.items():
        require((by_name[name]['base'], by_name[name]['size']) == pair, 'Critical region changed: ' + name)

    # Keep the complete EFI ConventionalMemory source set explicit: DarwinBoot
    # chooses its span from the final map, and outside-memory adoption can see
    # low ConventionalMemory runs as well as the three high-address runs.
    expected_conventional = {
        'RAM_Low0': (0x84A00000, 0x02100000),
        'RAM_Low1': (0xA8000000, 0x04300000),
        'RAM_Low2': (0xB0400000, 0x07C00000),
        'DXE_Heap': (0xB8000000, 0x1B000000),
        'RAM_Low3': (0xE1BB0000, 0x11C50000),
        'RAM_Mid0': (0x880000000, 0x2FB00000),
        'RAM_Mid1': (0x8B0000000, 0x09F00000),
        'RAM_High': (0x8C0000000, 0x140000000),
    }
    actual_conventional = {r['name']: (r['base'], r['size']) for r in regions if r['resource'] == 'SYS_MEM' and r['kind'] == 'Conv'}
    require(actual_conventional == expected_conventional,
            'EFI ConventionalMemory descriptor set changed; re-audit DarwinBoot window/outside selection')
    repo_root = board.parents[4]
    board_config = tomllib.loads((repo_root / 'board.toml').read_text(encoding='utf-8'))
    minimal_config = tomllib.loads((repo_root / 'profiles/xnu-early-minimal/board.toml').read_text(encoding='utf-8'))
    outside_kept = [tuple(int(value, 0) for value in item.split(':'))
                    for item in board_config['payload']['adt']['owned_memory_outside_reserved']]
    minimal_kept = [tuple(int(value, 0) for value in item.split(':'))
                    for item in minimal_config['payload']['adt']['owned_memory_outside_reserved']]
    require(outside_kept == [(0xA6100000, 0xF00000), (0xD0000000, 0x10000)] and
            minimal_kept == outside_kept,
            'Outside-kept list changed or differs from xnu-early-minimal; re-audit XNU ownership')
    for profile in (board_config, minimal_config):
        require(int(profile['payload']['adt']['owned_memory_size'], 0) == by_name['RAM_High']['size'],
                'DarwinBoot window length must match the reviewed 5 GiB RAM_High span')
    dbi = by_name['DBI_Dump']
    require((dbi['base'], dbi['size']) == outside_kept[0] and dbi['resource'] == 'MMAP_IO',
            'DBI_Dump outside-kept entry is not backed by the reviewed non-Conventional descriptor')
    dxe = by_name['DXE_Heap']
    require(dxe['base'] <= outside_kept[1][0] and
            outside_kept[1][0] + outside_kept[1][1] <= dxe['base'] + dxe['size'],
            'D0000000 outside-kept interval must remain inside DXE_Heap ConventionalMemory')
    require(by_name['DXE_Heap']['base'] + by_name['DXE_Heap']['size'] == 0xD3000000, 'DXE heap must stop before reference rmtfs')
    protected = [
        ('mpss_dsm', 0x86B00000, 0x14500000),
        ('linux_ramoops', 0xA2000000, 0x00400000),
        ('lost_reg_mem', 0x9B09C000, 0x4000),
        ('rmtfs', 0xD3000000, 0x400000),
        ('hwfence', 0xD4E23000, 0x2DD000),
        ('ramoops', 0xAC300000, 0x100000),
        ('demura', 0xA3600000, 0x2B00000),
        ('scanout', 0xD5100000, 0x2B00000),
    ]
    for region in regions:
        if region['kind'] != 'Conv':
            continue
        for name, base, size in protected:
            require(not (region['base'] < base + size and base < region['base'] + region['size']), 'Conventional memory overlaps ' + name)

    dsc = (board / 'tb321fu.dsc').read_text(encoding='utf-8')
    for gate in ('USE_CUSTOM_DISPLAY_DRIVER', 'TB321FU_VENDOR_HW', 'ENABLE_SECUREBOOT'):
        require(re.search(r'^\s*' + gate + r'\s*=\s*0\s*$', dsc, re.M), 'Unsafe gate: ' + gate)
        require('!if $(' + gate + ') != 0' in dsc, 'Missing closed-gate rejection: ' + gate)
    require('gArmPlatformTokenSpaceGuid.PcdCoreCount|8' in dsc, 'SMBIOS eight-core count missing')
    require('gSiliciumPkgTokenSpaceGuid.PcdFrameBufferWidth|1600' in dsc, 'TB321FU portrait width missing')
    require('gSiliciumPkgTokenSpaceGuid.PcdFrameBufferHeight|2560' in dsc, 'TB321FU portrait height missing')
    require('gQcomPkgTokenSpaceGuid.PcdBuildXblHobs|FALSE' in dsc, 'Stock XBL HOB scan must remain disabled')
    reset_lib = 'tb321fuPkg/Library/Tb321fuResetSystemLib/Tb321fuResetSystemLib.inf'
    require((board / 'Library/Tb321fuResetSystemLib/Tb321fuResetSystemLib.inf').is_file(),
            'TB321FU PSCI ResetSystemLib INF is missing')
    require('ResetSystemLib|' + reset_lib in dsc,
            'Board DSC must select the TB321FU reset ABI implementation')
    require('ArmMonitorLib|ArmPkg/Library/ArmMonitorLib/ArmMonitorLib.inf' in dsc,
            'Board DSC must select ArmMonitorLib for the PSCI reset ABI')
    reset_source = (board / 'Library/Tb321fuResetSystemLib/Tb321fuResetSystemLib.c').read_text(encoding='utf-8')
    require('TB321FU_PSCI_SET_ARGS (Args, FunctionId, FirstArgument)' in reset_source,
            'PSCI calls must use the tested full-register argument initializer')
    require('ArmMonitorCall (&Args)' in reset_source,
            'TB321FU reset library must route PSCI through ArmMonitorLib')
    require('__asm__ volatile ("dsb sy" ::: "memory");' in reset_source,
            'TB321FU reset library must drain prior memory writes before SMC')
    config_map = (board / 'Library/ConfigurationMapLib/ConfigurationMapLib.c').read_text(encoding='utf-8')
    for name in ('NumCpus', 'NumActiveCores'):
        require('{"' + name + '", 8}' in config_map, 'Expected 8-core ConfigurationMapLib entry: ' + name)

    fv = '\n'.join((board / p).read_text(encoding='utf-8') for p in ('tb321fu.fdf', 'Include/DXE.inc', 'Include/APRIORI.inc'))
    required = [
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
    for path in required:
        require('INF ' + path in fv, 'Required module missing from FDF: ' + path)
    key_inf = required[9]
    require(key_inf in dsc, 'Board DSC does not compile the physical-key input')
    require(required[10] in dsc, 'Board DSC does not compile the ramoops viewer')
    apriori = (board / 'Include/APRIORI.inc').read_text(encoding='utf-8')
    require(apriori.index(key_inf) < apriori.index('MdeModulePkg/Universal/BdsDxe/BdsDxe.inf'), 'Input must dispatch before BDS')
    require(apriori.index(required[10]) < apriori.index('MdeModulePkg/Universal/BdsDxe/BdsDxe.inf'), 'Snapshot must dispatch before BDS')

    if args.uefi_root:
        common = args.uefi_root / 'Silicon/Silicium/SiliciumPkg/SiliciumPkg.dsc.inc'
        inherited = common.read_text(encoding='utf-8')
        for path in required[4:9]:
            require(path in inherited, 'Inherited DSC does not build ' + path)
        require('HobLib|MdePkg/Library/DxeHobLib/DxeHobLib.inf' in inherited, 'Inherited HobLib differs from audited baseline')
    if args.fd:
        require(args.fd.is_file() and args.fd.stat().st_size == config['uefi_fd']['size'], 'Compiled FD length does not match configured size')
    digest = hashlib.sha256(json.dumps(regions, sort_keys=True).encode()).hexdigest()
    print(json.dumps({'result': 'PASS', 'memory_regions': len(regions), 'memory_table_sha256': digest, 'required_fv_modules': len(required), 'hardware_qualified': False}, sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except (OSError, KeyError, ValueError) as error:
        print('TB321FU preflight: ' + str(error), file=sys.stderr)
        raise SystemExit(1)
