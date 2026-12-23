"""Run the pinned official driver with explicit macOS selection and strict stage checks."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import struct
import subprocess
import sys
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / 'upstream.lock.json').read_text())
PROFILE = LOCK['os_profile']


def command(arguments, cwd, logfile=None):
    print('+ ' + ' '.join(map(str, arguments)), flush=True)
    if logfile:
        with logfile.open('w') as stream:
            process = subprocess.Popen(list(map(str, arguments)), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in process.stdout:
                print(line, end='', flush=True)
                stream.write(line)
            returncode = process.wait()
            if returncode:
                raise SystemExit(returncode)
    else:
        subprocess.run(list(map(str, arguments)), cwd=cwd, check=True)


def status_snapshot(driver, common, source, destination):
    result = subprocess.run(driver + ['status', '--json'] + common, cwd=source, text=True, capture_output=True)
    if result.stderr:
        print(result.stderr, end='', file=sys.stderr)
    if result.returncode:
        print(result.stdout, end='')
        raise SystemExit(result.returncode)
    snapshot = json.loads(result.stdout)
    destination.write_text(json.dumps(snapshot, indent=2) + '\n')
    print('Resolved status written to ' + str(destination), flush=True)
    return snapshot


def verify_prelink_revision(snapshot):
    selected = next(module for module in snapshot['modules'] if module['name'] == 'XnuPrelink')
    if selected['revision'] != LOCK['xnu_prelink']['commit']:
        raise SystemExit('Resolved XnuPrelink differs from the official gitlink pinned by this project')


def verify_early_minimal_profile(ctx):
    """Reject accidental re-enablement of unverified hardware in the first-entry profile."""
    if ctx.board['board']['name'] != 'tb321fu-xnu-early-minimal':
        return
    config = ctx.need_config()
    disabled = (
        'XNU_SOURCE_STORAGE', 'XNU_NATIVE_UFS', 'XNU_NATIVE_RAM_BLOCK',
        'XNU_VERIFIED_ROOT_PROBE', 'XNU_OWNER_ROOT_AUDIT',
        'XNU_OWNER_CACHE_MOUNT', 'XNU_OWNER_CACHE_STARTUP', 'XNU_OWNER_BOOT_MANIFEST',
        'XNU_OWNER_DATA_MOUNT', 'XNU_OWNER_UNION_SYSTEMOS', 'XNU_NATIVE_ADRENO',
        'XNU_NATIVE_LEGACY_DISPLAY',
    )
    enabled = [name for name in disabled if config.get(name)]
    if enabled:
        raise SystemExit('early-minimal profile unexpectedly enables: ' + ', '.join(enabled))
    if str(config.get('XNU_EXTRA_LD_ARCHIVES') or '').strip():
        raise SystemExit('early-minimal profile must not force-load optional driver archives')
    cflags = config.get('XNU_EXTRA_CFLAGS', '')
    if 'XNU_TB710FU_EARLY_LOG=1' not in cflags:
        raise SystemExit('early-minimal profile must retain the early ramoops marker')
    for token in ('XNU_TB710FU_CDC=', 'XNU_TB710FU_SOURCE_STORAGE=',
                  'XNU_TB710FU_GPU_ABI=', 'XNU_TB710FU_A750=',
                  'XNU_TB710FU_POWER=', 'XNU_TB710FU_OTG=', 'XNU_TB710FU_INPUT='):
        if token in cflags:
            raise SystemExit('early-minimal profile must not compile optional feature macro ' + token)
    if config.get('XNU_BOOT_PROGRESS'):
        raise SystemExit('early-minimal profile must disable storage-dependent boot progress; early ramoops markers remain enabled')
    if config.get('XNU_CRYPTO_BOOTSTRAP') != 'source':
        raise SystemExit('early-minimal native-only build requires XNU_CRYPTO_BOOTSTRAP=source so OSKext links source_corecrypto14 symbols')
    args = ctx.board.get('payload', {}).get('kernel_args', [])
    required = {'serial=3', 'debug=0x14e', '-v'}
    if set(args) != required:
        raise SystemExit('early-minimal profile boot arguments must be exactly serial=3, debug=0x14e, -v')
    allowed_archives = {
        'build-corecrypto-14.py', 'build-corecrypto-14.py --namespace',
        'component:ArmDTPlatform', 'component:ArmCpu', 'build-tb710fu-armcpu.py',
        'build-libpthread-kernel.py',
    }
    if set(ctx.board.get('kernel', {}).get('archives', [])) != allowed_archives:
        raise SystemExit('early-minimal profile must link only CoreCrypto, pthread, and platform/CPU archives')
    if set(ctx.board.get('components', {}).get('include', [])) != {
        'ArmDTPlatform', 'ArmCpu', 'XnuPrelink', 'DarwinBoot',
    }:
        raise SystemExit('early-minimal profile must include only platform, CPU, prelink, and DarwinBoot components')
    forbidden_prefixes = (
        'native-', 'tb710fu-cdc=', 'tb710fu-gop', 'gpu-', 'dpu-',
        'tb710fu-touch=', 'tb710fu-keys=', 'tb710fu-backlight=',
        'tb710fu-cpufreq=', 'timebase-hz=', 'timebase-user=', 'smp=',
        'armcpu-', 'tb710fu-root-partition=',
    )
    forbidden = [arg for arg in args if arg.startswith(forbidden_prefixes)]
    if forbidden:
        raise SystemExit('early-minimal profile contains optional boot args: ' + ', '.join(forbidden))
    if any('gpu-abi' in item for item in ctx.board.get('kernel', {}).get('patch_series', [])):
        raise SystemExit('early-minimal profile must not apply the GPU ABI patch series')
    print('PASS: xnu-early-minimal profile disables unverified drivers and boot arguments', flush=True)


def import_native_run(run_id, ctx, output):
    import github_admin as gh
    token = gh.credential(None)
    repository = os.environ['GITHUB_REPOSITORY']
    base = 'repos/' + repository
    run = gh.api(token, 'GET', f'{base}/actions/runs/{run_id}')
    if run['conclusion'] != 'success' or run['path'] != '.github/workflows/macos-kernel.yml':
        raise SystemExit('Native input must be a successful run of this repository native-kernel workflow')
    artifacts = gh.api(token, 'GET', f'{base}/actions/runs/{run_id}/artifacts')['artifacts']
    artifact = next((item for item in artifacts if item['name'] == f'tb321fu-native-{run_id}' and not item['expired']), None)
    if not artifact:
        raise SystemExit('The exact native input artifact is missing or expired')
    repo_root = ROOT.parents[1]
    device_relative = ctx.device.relative_to(repo_root).as_posix()
    for name in ('board.toml', f'configs/{ctx.config_name}'):
        saved = gh.api(token, 'GET', f'{base}/contents/{device_relative}/{name}?ref={run["head_sha"]}')
        if base64.b64decode(saved['content']) != (ctx.device / name).read_bytes():
            raise SystemExit(f'Native artifact configuration differs: {device_relative}/{name}; rebuild native first')
    archive = ROOT / '.work/native-input.zip'
    gh.download(token, f'{base}/actions/artifacts/{artifact["id"]}/zip', archive)
    with zipfile.ZipFile(archive) as bundle:
        result = json.loads(bundle.read('build-result.json'))
        official = json.loads(bundle.read('kernel/kernel.json'))
        previous = json.loads(bundle.read('status.json'))
        if previous['board'] != ctx.board:
            raise SystemExit('Resolved native profile/board differs; rebuild native first')
        if result['stage'] != 'native-only' or result['source_commit'] != LOCK['unixnu']['commit'] or result['profile'] != PROFILE:
            raise SystemExit('Native artifact stage or source identity differs')
        member = bundle.getinfo('kernel/kernel.macho')
        if member.file_size > 512 * 1024 * 1024:
            raise SystemExit('Native artifact exceeds the expected kernel size range')
        data = bundle.read(member)
        digest = hashlib.sha256(data).hexdigest()
        if digest != result['sha256'] or digest != official['native_sha256'] or official['mode'] != 'native-only':
            raise SystemExit('Native artifact hash or official native-only record mismatch')
        from unixnu import patches
        expected = [hashlib.sha256(path.read_bytes()).hexdigest() for path in patches.plan(ctx, ctx.modules)]
        old = json.loads(bundle.read('xnu-inputs.json'))
        if old['commit'] != LOCK['xnu_commit'] or expected != [entry['sha256'] for entry in old['patches']]:
            raise SystemExit('Native artifact XNU patch inputs differ; rebuild native first')
    target = ctx.tree / ctx.board['kernel']['prelink']['kernel']
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    # The native artifact carries auxiliary archive reports under artifact
    # names. Prelink verification reads the same bytes from the tree's build
    # paths; restore them so a cache-hit prelink does not fail on a report the
    # native job already produced.
    restored = {
        'usb-cdc': 'tb710fu-cdc-log',
        'live-log': 'tb710fu-live-log',
        'ufs-adapter': 'tb710fu-ufs-adapter',
        'source-storage': 'tb710fu-source-storage',
    }
    with zipfile.ZipFile(archive) as bundle:
        for artifact_name, build_name in restored.items():
            prefix = artifact_name + '/'
            members = [name for name in bundle.namelist() if name.startswith(prefix)]
            destination = ctx.tree / 'build' / build_name
            for name in members:
                relative = name[len(prefix):]
                if not relative or name.endswith('/'):
                    continue
                path = destination / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(bundle.read(name))
        for report in ('usb-cdc-integration.json', 'live-log-integration.json',
                       'source-storage-integration.json'):
            if report in bundle.namelist():
                (output / report).write_bytes(bundle.read(report))
    provenance = {'native_run_id': run_id, 'native_run_revision': run['head_sha'],
                  'native_artifact_id': artifact['id'], 'native_sha256': digest,
                  'configuration_and_patches_match': True, 'native_recompiled': False}
    (output / 'native-input.json').write_text(json.dumps(provenance, indent=2) + '\n')
    print('Restored exact native input ' + digest, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['configure', 'native', 'prelink', 'reuse-prelink', 'collect'])
    parser.add_argument('--native-run', type=int)
    parser.add_argument('--source', type=Path, default=ROOT / '.work/UniXNU')
    parser.add_argument('--device', type=Path, default=ROOT,
                        help='Device profile root containing board.toml (default: port/tb321fu)')
    args = parser.parse_args()
    source = args.source.resolve()
    device_root = args.device if args.device.is_absolute() else ROOT / args.device
    device_root = device_root.resolve()
    repo_root = ROOT.parents[1]
    try:
        device_root.relative_to(repo_root)
    except ValueError:
        raise SystemExit('--device must resolve inside this repository')
    board_config = tomllib.loads((device_root / 'board.toml').read_text(encoding='utf-8'))
    defconfig_name = board_config['kernel']['defconfig']
    device_name = board_config['board']['name']
    output = ROOT / '.work/artifacts'
    if device_root != ROOT.resolve():
        output = output / device_name
    output.mkdir(parents=True, exist_ok=True)
    work = source / 'out' / device_name / PROFILE / defconfig_name
    driver = (
        [sys.executable, str(ROOT / 'tools/linux_unixnu.py'), '--unixnu-source', str(source)]
        if platform.system() == 'Linux'
        else [sys.executable, str(source / 'unixnu')]
    )
    common = ['-D', str(device_root), '--os', PROFILE]
    resolved_work_file = ROOT / '.work' / ('resolved-work.txt' if device_root == ROOT.resolve()
                                             else f'resolved-work-{device_name}.txt')
    if args.mode == 'collect':
        resolved = resolved_work_file
        if resolved.is_file():
            work = Path(resolved.read_text().strip())
        if (work / 'logs').is_dir():
            shutil.copytree(work / 'logs', output / 'logs', dirs_exist_ok=True)
        if (work / '.config').is_file():
            shutil.copy2(work / '.config', output / 'resolved.config')
        shutil.copy2(ROOT / 'upstream.lock.json', output / 'upstream.lock.json')
        for name in ('xnu-inputs.json', 'xnu-patches.list'):
            if (work / name).is_file():
                shutil.copy2(work / name, output / name)
        for name in ('unixnu.lock',):
            if (device_root / name).is_file():
                shutil.copy2(device_root / name, output / name)
        if (work / 'kernel').is_dir():
            shutil.copytree(work / 'kernel', output / 'kernel', dirs_exist_ok=True)
        adapter = work / 'tree/build/tb710fu-ufs-adapter'
        if adapter.is_dir():
            destination = output / 'ufs-adapter'
            destination.mkdir(exist_ok=True)
            for path in adapter.iterdir():
                if path.is_file() and path.suffix in ('.json', '.log', '.a'):
                    shutil.copy2(path, destination / path.name)
        storage = work / 'tree/build/tb710fu-source-storage'
        if storage.is_dir():
            destination = output / 'source-storage'
            destination.mkdir(exist_ok=True)
            for path in storage.iterdir():
                if path.is_file() and path.suffix in ('.json', '.log', '.a', '.bin'):
                    shutil.copy2(path, destination / path.name)
        cdc = work / 'tree/build/tb710fu-cdc-log'
        if cdc.is_dir():
            destination = output / 'usb-cdc'
            destination.mkdir(exist_ok=True)
            for path in cdc.iterdir():
                if path.is_file() and path.suffix in ('.json', '.log', '.a', '.d'):
                    shutil.copy2(path, destination / path.name)
        live = work / 'tree/build/tb710fu-live-log'
        if live.is_dir():
            destination = output / 'live-log'
            destination.mkdir(exist_ok=True)
            for path in live.iterdir():
                if path.is_file() and path.suffix in ('.json', '.log', '.a', '.d'):
                    shutil.copy2(path, destination / path.name)
        return
    actual = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
    if actual != LOCK['unixnu']['commit']:
        raise SystemExit('Official source revision differs from upstream.lock.json')
    command(driver + ['defconfig', defconfig_name] + common, source, output / 'defconfig.log')
    # Context is a documented public configuration entry point used by upstream CI.
    sys.path.insert(0, str(source / 'scripts'))
    from unixnu.cli import parser as cli_parser
    from unixnu.config import Context
    ctx = Context(cli_parser().parse_args(['status'] + common))
    if ctx.board['board']['os_profile'] != PROFILE or ctx.board['os']['arch'] != 'arm64e':
        raise SystemExit('macOS/arm64e profile resolution failed')
    if ctx.board['os']['xnu_revision'] != LOCK['xnu_commit']:
        raise SystemExit('Unexpected XNU source revision')
    verify_early_minimal_profile(ctx)
    work = ctx.work
    resolved_work_file.write_text(str(work) + '\n')
    if args.mode == 'configure':
        status_snapshot(driver, common, source, output / 'status.json')
        print(f'Configured {PROFILE}; output {work}', flush=True)
        return
    native_input = output / 'native-input.json'
    if args.mode == 'native':
        command(driver + ['fetch'] + common, source, output / 'fetch.log')
        snapshot = status_snapshot(driver, common, source, output / 'status.json')
        verify_prelink_revision(snapshot)
        command(driver + ['build', 'kernel', '--skip-prelink'] + common, source, output / 'build-native.log')
    else:
        if args.mode == 'reuse-prelink':
            if not args.native_run:
                raise SystemExit('--native-run is required to reuse a successful native artifact')
            command(driver + ['fetch'] + common, source, output / 'fetch.log')
            command(driver + ['tree'] + common, source, output / 'tree.log')
            snapshot = status_snapshot(driver, common, source, output / 'status.json')
            verify_prelink_revision(snapshot)
            ctx = Context(cli_parser().parse_args(['status'] + common))
            from unixnu import feeds
            feeds.resolve(ctx)
            import_native_run(args.native_run, ctx, output)
            provenance = json.loads(native_input.read_text())
        else:
            native_result = json.loads((output / 'build-result.json').read_text())
            if (native_result['stage'] != 'native-only' or native_result['profile'] != PROFILE or
                    native_result['source_commit'] != actual):
                raise SystemExit('Strict prelink requires this job\'s verified native build')
            provenance = {'native_run_id': int(os.environ['GITHUB_RUN_ID']) if 'GITHUB_RUN_ID' in os.environ else None,
                          'native_run_revision': os.environ.get('GITHUB_SHA'),
                          'native_sha256': native_result['sha256'],
                          'configuration_and_patches_match': True, 'native_recompiled': False}
        command(driver + ['build', 'prelink'] + common, source, output / 'build-prelink.log')
    kernel = work / 'kernel/kernel.macho'
    data = kernel.read_bytes()
    native = args.mode == 'native'
    from verify_kernel import verify_image
    official = json.loads(kernel.with_suffix('.json').read_text())
    checked = verify_image(data, 'native-only' if native else 'prelinked', official)
    record = {'stage': 'native-only' if native else 'prelinked', 'profile': PROFILE,
              'source_commit': actual, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
              'cpu_subtype': checked['cpu_subtype'], 'mach_o_filetype': checked['mach_o_filetype'],
              'prelink_skipped': native, 'hardware_boot_verified': False}
    if native:
        cflags = shlex.split(str(ctx.need_config().get('XNU_EXTRA_CFLAGS', '')))
        if '-DXNU_TB710FU_CDC=1' in cflags:
            from verify_cdc_integration import verify as verify_cdc
            integrated_cdc = verify_cdc(ctx.tree, ctx.need_config(), ctx.tree / ctx.board['kernel']['prelink']['kernel'])
        else:
            integrated_cdc = None
        if (ROOT / 'tools/verify_live_log_integration.py').is_file():
            from verify_live_log_integration import verify as verify_live
            integrated_live = verify_live(ctx.tree, ctx.need_config(), ctx.tree / ctx.board['kernel']['prelink']['kernel'])
        else:
            integrated_live = None
        if ctx.need_config().get('XNU_SOURCE_STORAGE'):
            from verify_storage_integration import verify as verify_storage
            integrated = verify_storage(ctx.tree, ctx.need_config(), ctx.tree / ctx.board['kernel']['prelink']['kernel'])
        else:
            integrated = None
    else:
        if official['inputs']['native_sha256'] != provenance['native_sha256']:
            raise SystemExit('Strict prelink used a different kernel than the verified native build')
        native_input.write_text(json.dumps(provenance, indent=2) + '\n')
        # Carry forward the exact archive and force-load checks from the native build.
        cdc_report = output / 'usb-cdc-integration.json'
        integrated_cdc = json.loads(cdc_report.read_text()) if cdc_report.is_file() else None
        live_report = output / 'live-log-integration.json'
        integrated_live = json.loads(live_report.read_text()) if live_report.is_file() else None
        integrated = (json.loads((output / 'source-storage-integration.json').read_text())
                      if ctx.need_config().get('XNU_SOURCE_STORAGE') else None)
        record['archive_verification'] = 'reused-native-run' if args.mode == 'reuse-prelink' else 'same-run-native'
    if integrated_cdc is not None:
        (output / 'usb-cdc-integration.json').write_text(json.dumps(integrated_cdc, indent=2) + '\n')
        record['usb_cdc_transport_linked'] = bool(integrated_cdc.get('linked_into_kernel'))
        record['usb_cdc_integration_report_sha256'] = hashlib.sha256(
            (output / 'usb-cdc-integration.json').read_bytes()).hexdigest()
    else:
        record['usb_cdc_transport_linked'] = False
    if integrated_live is not None:
        (output / 'live-log-integration.json').write_text(json.dumps(integrated_live, indent=2) + '\n')
        record['live_log_linked'] = bool(integrated_live.get('linked_into_kernel'))
        record['live_log_integration_report_sha256'] = hashlib.sha256(
            (output / 'live-log-integration.json').read_bytes()).hexdigest()
    else:
        record['live_log_linked'] = False
    if integrated is not None:
        (output / 'source-storage-integration.json').write_text(json.dumps(integrated, indent=2) + '\n')
        record['source_storage_linked'] = bool(integrated.get('linked_into_kernel'))
        record['storage_integration_report_sha256'] = hashlib.sha256(
            (output / 'source-storage-integration.json').read_bytes()).hexdigest()
    (output / 'build-result.json').write_text(json.dumps(record, indent=2) + '\n')
    print(json.dumps(record, indent=2), flush=True)
    shutil.copytree(work / 'kernel', output / 'kernel', dirs_exist_ok=True)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a') as stream:
            stream.write(f'### TB321FU {record["stage"]} kernel\n\nProfile: `{PROFILE}`\n\nSHA-256: `{record["sha256"]}`\n\nHardware boot is not yet qualified.\n')


if __name__ == '__main__':
    main()
