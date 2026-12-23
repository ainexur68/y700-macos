#!/usr/bin/env python3
"""Install the pinned UniXNU Linux XNU toolchain with TB321FU LLVM ptrauth support.

Wraps the pinned UniXNU ``scripts/linux/setup-toolchain.py`` without modifying
the upstream checkout, applying ``patches/llvm/llvm-ptrauth-null-values.patch``
on top of ``llvm-xnu-builtin-type.patch`` and verifying that Clang accepts
macOS 27's four-argument ``__ptrauth(..., "authenticates-null-values")``.
"""
import argparse
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys

TB321FU_ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_SETUP = TB321FU_ROOT / '.work/UniXNU/scripts/linux/setup-toolchain.py'
PTRAUTH_PATCH = TB321FU_ROOT / 'patches/llvm/llvm-ptrauth-null-values.patch'

PTRAUTH_NULL_CHECK = (
    '#include <ptrauth.h>\n'
    'struct tb321fu_ptrauth_null_probe {\n'
    '  void * __ptrauth(ptrauth_key_process_independent_data, 1, 123, '
    '"authenticates-null-values") ptr;\n'
    '};\n'
)


def load_upstream_setup(path=UPSTREAM_SETUP):
    if not path.is_file():
        raise SystemExit(f'Missing pinned upstream setup script: {path}')
    spec = importlib.util.spec_from_file_location('unixnu_setup_toolchain', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def has_ptrauth_null_values(run_fn, command, env=None):
    try:
        run_fn([*command, '-x', 'c', '-fsyntax-only', '-'], env=env, input=PTRAUTH_NULL_CHECK)
    except subprocess.CalledProcessError:
        return False
    return True


def install_with_ptrauth(setup_mod, argv=None, ptrauth_patch=PTRAUTH_PATCH):
    if not ptrauth_patch.is_file():
        raise SystemExit(f'Missing LLVM ptrauth patch: {ptrauth_patch}')

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('prefix', nargs='?', default=os.environ.get('UNIXNU_TOOLCHAIN', '/opt/unixnu-linux'))
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--print-packages', action='store_true')
    known, _ = parser.parse_known_args(argv)

    orig_run = setup_mod.run
    orig_llvm = setup_mod.llvm
    orig_shims = setup_mod.shims
    builtin_patch_name = 'llvm-xnu-builtin-type.patch'

    def wrapped_run(command, cwd=None, env=None, input=None):
        result = orig_run(command, cwd=cwd, env=env, input=input)
        parts = [str(part) for part in command]
        if (len(parts) >= 5 and parts[0] == 'git' and parts[1] == '-C'
                and parts[3] == 'apply' and Path(parts[-1]).name == builtin_patch_name):
            orig_run(['git', '-C', parts[2], 'apply', str(ptrauth_patch)], cwd=cwd, env=env)
        return result

    def wrapped_llvm(prefix, work, jobs, host):
        clang = prefix / 'llvm/bin/clang'
        if clang.exists() and not has_ptrauth_null_values(
                orig_run, [clang, '-target', 'arm64e-apple-ios27.0']):
            print(f'{clang} lacks 4-arg __ptrauth("authenticates-null-values"); rebuilding LLVM',
                  flush=True)
            shutil.rmtree(prefix / 'llvm')
        clang = orig_llvm(prefix, work, jobs, host)
        if not has_ptrauth_null_values(orig_run, [clang, '-target', 'arm64e-apple-ios27.0']):
            raise SystemExit(f'{clang} failed 4-arg __ptrauth("authenticates-null-values") check')
        return clang

    def wrapped_shims(clt, xctoolchain, clang):
        orig_shims(clt, xctoolchain, clang)
        env = dict(os.environ, CROSS_CLANG=str(clang),
                   XNU_TOOLCHAIN_BIN=f'{clt / "bin"} {xctoolchain / "bin"}',
                   DARWIN_TRIPLE='arm64e-apple-ios27.0')
        if not has_ptrauth_null_values(orig_run, ['xcrun', 'clang'], env=env):
            raise SystemExit('xcrun clang failed 4-arg __ptrauth("authenticates-null-values") check')

    setup_mod.run = wrapped_run
    setup_mod.llvm = wrapped_llvm
    setup_mod.shims = wrapped_shims

    if known.check and not known.print_packages:
        setup_mod.main(argv)
        clang = Path(known.prefix).expanduser().resolve() / 'llvm/bin/clang'
        if clang.exists() and not has_ptrauth_null_values(
                orig_run, [clang, '-target', 'arm64e-apple-ios27.0']):
            raise SystemExit(f'{clang} lacks 4-arg __ptrauth("authenticates-null-values")')
        return

    setup_mod.main(argv)


def main(argv=None):
    setup_mod = load_upstream_setup()
    install_with_ptrauth(setup_mod, argv=sys.argv[1:] if argv is None else argv)


if __name__ == '__main__':
    main()
