#!/usr/bin/env python3
"""Host unit tests for TB321FU Linux XNU toolchain and driver wrappers."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / 'port/tb321fu/tools'
SCRIPTS_DIR = ROOT / 'port/tb321fu/scripts'


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SetupLinuxToolchainTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_module('setup_linux_toolchain', SCRIPTS_DIR / 'setup-linux-toolchain.py')

    def test_ptrauth_patch_applied_after_builtin_patch(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / 'prefix'
            llvm_dir = prefix / 'llvm/bin'
            llvm_dir.mkdir(parents=True)
            clang = llvm_dir / 'clang'
            clang.write_text('#!/bin/sh\n')
            calls = []
            ptrauth_patch = ROOT / 'port/tb321fu/patches/llvm/llvm-ptrauth-null-values.patch'

            def fake_run(command, cwd=None, env=None, input=None):
                parts = [str(part) for part in command]
                calls.append((parts, input))
                if input == self.mod.PTRAUTH_NULL_CHECK:
                    # First check (before rebuild) fails; post-build checks pass.
                    if not any(ptrauth_patch.name in ' '.join(c[0]) for c in calls):
                        raise subprocess.CalledProcessError(1, command)
                return ''

            def fake_llvm(pref, work, jobs, host):
                self.assertFalse((pref / 'llvm').exists())
                fake_mod.run(['git', '-C', str(work / 'llvm-project'), 'apply',
                              '/upstream/llvm-xnu-builtin-type.patch'])
                (pref / 'llvm/bin').mkdir(parents=True)
                (pref / 'llvm/bin/clang').write_text('#!/bin/sh\n')
                return pref / 'llvm/bin/clang'

            def fake_shims(clt, xctoolchain, clang_path):
                return None

            fake_mod = SimpleNamespace(
                run=fake_run,
                llvm=fake_llvm,
                shims=fake_shims,
                main=lambda argv=None: (
                    fake_mod.shims(prefix / 'clt', prefix / 'xc',
                                   fake_mod.llvm(prefix, Path(tmp), 4, None))
                ),
            )

            self.mod.install_with_ptrauth(fake_mod, argv=[str(prefix)], ptrauth_patch=ptrauth_patch)
            apply_cmds = [c[0] for c in calls if len(c[0]) >= 4 and c[0][0] == 'git' and c[0][3] == 'apply']
            self.assertEqual(len(apply_cmds), 2)
            self.assertTrue(apply_cmds[0][-1].endswith('llvm-xnu-builtin-type.patch'))
            self.assertEqual(apply_cmds[1][-1], str(ptrauth_patch))

    def test_check_fails_when_existing_clang_lacks_ptrauth(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / 'prefix'
            (prefix / 'llvm/bin').mkdir(parents=True)
            (prefix / 'llvm/bin/clang').write_text('#!/bin/sh\n')
            ptrauth_patch = ROOT / 'port/tb321fu/patches/llvm/llvm-ptrauth-null-values.patch'

            def fake_run(command, cwd=None, env=None, input=None):
                if input == self.mod.PTRAUTH_NULL_CHECK:
                    raise subprocess.CalledProcessError(1, command)
                return ''

            fake_mod = SimpleNamespace(
                run=fake_run,
                llvm=lambda *a: None,
                shims=lambda *a: None,
                main=lambda argv=None: None,
            )
            with self.assertRaisesRegex(SystemExit, 'authenticates-null-values'):
                self.mod.install_with_ptrauth(
                    fake_mod, argv=['--check', str(prefix)], ptrauth_patch=ptrauth_patch
                )


class LinuxUnixnuTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_module('linux_unixnu', TOOLS_DIR / 'linux_unixnu.py')

    def test_linux_env_overrides_for_arm64e_ios27(self):
        fake_kernel = SimpleNamespace(
            linux_env=lambda ctx: {
                'UNIXNU_SDK_VERSION': '17.0',
                'DARWIN_TRIPLE': 'arm64-apple-ios17.0',
                'CROSS_EXTRA_FLAGS': '-mllvm -disable-atexit-based-global-dtor-lowering',
            }
        )
        fake_tree = SimpleNamespace(assemble=lambda ctx, modules: Path(ctx.tree))
        self.mod.install_linux_overrides(fake_kernel, fake_tree)

        ctx_arm64e = SimpleNamespace(board={'os': {'arch': 'arm64e', 'ios_version': '27.0'}})
        env = fake_kernel.linux_env(ctx_arm64e)
        self.assertEqual(env['UNIXNU_SDK_VERSION'], '27.0')
        self.assertEqual(env['DARWIN_TRIPLE'], 'arm64e-apple-ios27.0')
        self.assertIn('-fptrauth-function-pointer-type-discrimination', env['CROSS_EXTRA_FLAGS'])
        self.assertIn('-disable-atexit-based-global-dtor-lowering', env['CROSS_EXTRA_FLAGS'])
        self.assertIn('-D__ARM_ARCH_8_2__=1', env['CROSS_EXTRA_FLAGS'])
        self.assertIn('-D__ARM_ARCH_8_3__=1', env['CROSS_EXTRA_FLAGS'])

        ctx_arm64 = SimpleNamespace(board={'os': {'arch': 'arm64', 'ios_version': '17.0'}})
        env_plain = fake_kernel.linux_env(ctx_arm64)
        self.assertEqual(env_plain['DARWIN_TRIPLE'], 'arm64-apple-ios17.0')
        self.assertNotIn('-fptrauth-function-pointer-type-discrimination', env_plain['CROSS_EXTRA_FLAGS'])

    def test_patch_prepare_xnu_rewrites_cc_kext_target_idempotently(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            prep = tree / 'scripts/linux/prepare-xnu.py'
            prep.parent.mkdir(parents=True)
            prep.write_text(
                "from pathlib import Path\n"
                "def build_cc_kext():\n"
                "    cmd = ['xcrun', 'clang', '-target', 'arm64-apple-ios17.0', '-arch', 'arm64', '-c']\n",
                encoding='utf-8',
            )
            fake_kernel = SimpleNamespace(linux_env=lambda ctx: {})
            fake_tree = SimpleNamespace(assemble=lambda ctx, modules: tree)
            self.mod.install_linux_overrides(fake_kernel, fake_tree)

            result = fake_tree.assemble(SimpleNamespace(tree=tree), {})
            self.assertEqual(result, tree)
            updated = prep.read_text(encoding='utf-8')
            self.assertIn("import os\n", updated)
            self.assertIn("UNIXNU_XNU_ARCH", updated)
            self.assertIn("UNIXNU_IOS_VERSION", updated)
            self.assertNotIn("'arm64-apple-ios17.0'", updated)
            # Second pass is a no-op.
            self.assertFalse(self.mod.patch_prepare_xnu(tree))
            # Valid Python syntax.
            compile(updated, str(prep), 'exec')


if __name__ == '__main__':
    unittest.main()
