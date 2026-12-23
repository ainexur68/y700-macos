#!/usr/bin/env python3
"""Run the pinned UniXNU CLI on Linux with arm64e / iOS deployment target alignment.

The pinned UniXNU driver's ``linux_env`` hardcodes ``arm64-apple-ios17.0`` and
``prepare-xnu.py`` hardcodes ``-target arm64-apple-ios17.0 -arch arm64`` when
building ``libcc_kext.a``. For ``arm64e`` profiles targeting macOS 27's iOS 27
kernel ABI, this wrapper keeps the upstream checkout clean while ensuring the
Linux cross-compiler wrapper and ``libcc_kext.a`` match the active profile's
``arch`` and ``ios_version`` and retain pointer-authentication type
discrimination.
"""
import os
from pathlib import Path
import sys

CC_KEXT_TARGET_OLD = "'-target', 'arm64-apple-ios17.0', '-arch', 'arm64'"
CC_KEXT_TARGET_NEW = (
    "'-target', f\"{os.environ.get('UNIXNU_XNU_ARCH', 'arm64')}-apple-ios"
    "{os.environ.get('UNIXNU_IOS_VERSION', '17.0')}\", "
    "'-arch', os.environ.get('UNIXNU_XNU_ARCH', 'arm64')"
)


def patch_prepare_xnu(tree: Path) -> bool:
    """Update the generated build tree's prepare-xnu.py to honor UNIXNU_XNU_ARCH/IOS_VERSION."""
    prep = tree / 'scripts/linux/prepare-xnu.py'
    if not prep.is_file():
        return False
    text = prep.read_text(encoding='utf-8')
    if CC_KEXT_TARGET_OLD not in text:
        return False
    updated = text.replace(CC_KEXT_TARGET_OLD, CC_KEXT_TARGET_NEW, 1)
    if 'import os\n' not in updated:
        updated = updated.replace('from pathlib import Path\n',
                                  'import os\nfrom pathlib import Path\n', 1)
    prep.write_text(updated, encoding='utf-8')
    return True


def install_linux_overrides(kernel_mod, tree_mod):
    """Wrap UniXNU's Linux target helpers without modifying the upstream checkout."""
    orig_linux_env = kernel_mod.linux_env
    orig_assemble = tree_mod.assemble

    def wrapped_linux_env(ctx):
        env = orig_linux_env(ctx)
        os_cfg = ctx.board.get('os', {}) if isinstance(ctx.board, dict) else {}
        arch = os_cfg.get('arch') or 'arm64'
        ios_version = os_cfg.get('ios_version') or '17.0'
        if arch != 'arm64' or ios_version != '17.0':
            env['UNIXNU_SDK_VERSION'] = str(ios_version)
            env['DARWIN_TRIPLE'] = f'{arch}-apple-ios{ios_version}'
            if arch == 'arm64e':
                env['CROSS_EXTRA_FLAGS'] = (
                    '-fptrauth-function-pointer-type-discrimination '
                    '-mllvm -disable-atexit-based-global-dtor-lowering '
                    '-D__ARM_ARCH_8_2__=1 -D__ARM_ARCH_8_3__=1'
                )
        return env

    def wrapped_assemble(ctx, modules):
        tree = orig_assemble(ctx, modules)
        patch_prepare_xnu(tree)
        return tree

    kernel_mod.linux_env = wrapped_linux_env
    tree_mod.assemble = wrapped_assemble


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) >= 2 and args[0] == '--unixnu-source':
        source = Path(args[1]).resolve()
        cli_args = args[2:]
    else:
        source = (Path(__file__).resolve().parents[1] / '.work/UniXNU').resolve()
        cli_args = args

    sys.path.insert(0, str(source / 'scripts'))
    from unixnu import cli, kernel, tree

    install_linux_overrides(kernel, tree)
    sys.argv = [str(source / 'unixnu'), *cli_args]
    cli.main(cli_args)


if __name__ == '__main__':
    main()
