"""Shared CI helpers and lock validation for TB321FU macOS 27.3 bring-up."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / 'upstream.lock.json').read_text(encoding='utf-8'))
PROFILE = LOCK['os_profile']


def command(arguments, cwd, logfile=None):
    print('+ ' + ' '.join(map(str, arguments)), flush=True)
    if logfile:
        with logfile.open('w', encoding='utf-8') as stream:
            process = subprocess.Popen(
                list(map(str, arguments)),
                cwd=cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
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
    destination.write_text(json.dumps(snapshot, indent=2) + '\n', encoding='utf-8')
    print('Resolved status written to ' + str(destination), flush=True)
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['configure'])
    parser.add_argument('--source', type=Path, default=ROOT / '.work/UniXNU')
    args = parser.parse_args()
    source = args.source.resolve()
    driver = [sys.executable, str(source / 'unixnu')]
    common = ['-D', str(ROOT), '--os', PROFILE]
    output = ROOT / '.work/artifacts'
    output.mkdir(parents=True, exist_ok=True)
    command(driver + ['defconfig', 'tb321fu_macos_defconfig'] + common, source, output / 'defconfig.log')
    snapshot = status_snapshot(driver, common, source, output / 'status.json')
    if snapshot['board']['board']['os_profile'] != PROFILE or snapshot['board']['os']['arch'] != 'arm64e':
        raise SystemExit('macOS/arm64e profile resolution failed')
    if snapshot['board']['os']['xnu_revision'] != LOCK['xnu_commit']:
        raise SystemExit('Unexpected XNU source revision')
    selected = next(module for module in snapshot['modules'] if module['name'] == 'XnuPrelink')
    if not selected:
        raise SystemExit('XnuPrelink missing from resolved modules')
    print(json.dumps({'board': snapshot.get('name'), 'profile': PROFILE, 'status': 'configured'}, indent=2))


if __name__ == '__main__':
    main()
