#!/usr/bin/env python3
"""Host-side tests for candidate builder tool discovery and reproducibility.

Covers:
* no hardcoded /tmp tool paths in builder scripts;
* CLI / environment / PATH tool resolution and fail-closed behaviour;
* manifest provenance fields (tool path, version, SHA-256, input sizes/hashes);
* repeated probe and hold builds yielding byte-identical artifacts.

The integration group uses local inputs under inputs/ and real mtools /
TianoCompress; it reports SKIP when those host assets are absent.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import build_tools  # noqa: E402

PASS_COUNT = 0
SKIP_NOTES: list[str] = []


def check(condition: bool, message: str) -> None:
    global PASS_COUNT
    if not condition:
        raise AssertionError(message)
    PASS_COUNT += 1


def sha256_file(path: Path) -> str:
    return build_tools.sha256_file(path)


def make_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding='utf-8')
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def run_script(script_name: str, args: list[str], env: dict | None = None,
               timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script_name), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=timeout,
    )


def clean_env(**overrides) -> dict:
    env = dict(os.environ)
    for key in ('TB321FU_MTOOLS_BIN', 'TB321FU_TIANO_COMPRESS', 'SOURCE_DATE_EPOCH'):
        env.pop(key, None)
    env.update(overrides)
    return env


def test_static_no_tmp_tool_paths() -> None:
    forbidden = ('/tmp/mtools-root', '/tmp/edk2-basetools')
    for name in ('build_tools.py', 'build_boot_payload_candidate.py',
                 'build_embed_probe_candidate.py', 'build_embed_hold_candidate.py',
                 'build_vendor_boot_b.py'):
        text = (SCRIPTS / name).read_text(encoding='utf-8')
        for needle in forbidden:
            check(needle not in text, f'{name} still contains hardcoded tool path {needle}')
    probe = (SCRIPTS / 'build_embed_probe_candidate.py').read_text(encoding='utf-8')
    hold = (SCRIPTS / 'build_embed_hold_candidate.py').read_text(encoding='utf-8')
    check('build_tools.resolve_executable' in probe, 'probe does not use shared tool resolver')
    check('build_tools.resolve_executable' in hold and 'build_tools.resolve_mtools' in hold,
          'hold does not use shared tool resolvers')
    check('build_tools.resolve_mtools' in (SCRIPTS / 'build_boot_payload_candidate.py').read_text(encoding='utf-8'),
          'shared builder does not use shared tool resolver')


def test_tool_resolver_units() -> None:
    with tempfile.TemporaryDirectory(prefix='tb321fu-t3-unit-') as td:
        root = Path(td)
        tools_dir = root / 'bin'
        tools_dir.mkdir()
        make_executable(tools_dir / 'mtype', '#!/bin/sh\necho "mtype (fake) 1.0"\n')
        make_executable(tools_dir / 'mcopy', '#!/bin/sh\necho "mcopy (fake) 1.0"\n')

        resolved = build_tools.resolve_mtools(['mtype', 'mcopy'], explicit=str(tools_dir))
        check(resolved['mtype'] == (tools_dir / 'mtype').absolute(), 'explicit mtools mtype path mismatch')
        check(resolved['mcopy'] == (tools_dir / 'mcopy').absolute(), 'explicit mtools mcopy path mismatch')

        with mock.patch.dict(os.environ, {build_tools.ENV_MTOOLS_BIN: str(tools_dir)}):
            env_resolved = build_tools.resolve_mtools(['mtype'])
            check(env_resolved['mtype'] == (tools_dir / 'mtype').absolute(), 'env mtools resolution failed')

        with mock.patch.dict(os.environ, {build_tools.ENV_MTOOLS_BIN: str(root / 'missing')}):
            try:
                build_tools.resolve_mtools(['mtype'])
                raise AssertionError('missing env mtools directory should fail')
            except build_tools.ToolError as exc:
                check('TB321FU_MTOOLS_BIN' in str(exc), 'env mtools error lacks variable name')

        with mock.patch.dict(os.environ, {'PATH': str(tools_dir)}):
            path_resolved = build_tools.resolve_mtools(['mtype', 'mcopy'])
            check(path_resolved['mtype'] == (tools_dir / 'mtype').absolute(), 'PATH mtools resolution failed')

        with mock.patch.dict(os.environ, {'PATH': ''}):
            try:
                build_tools.resolve_mtools(['mtype'])
                raise AssertionError('empty PATH without env should fail')
            except build_tools.ToolError as exc:
                check('mtype' in str(exc) and 'TB321FU_MTOOLS_BIN' in str(exc), 'PATH mtools error not actionable')

        missing_mcopy = root / 'partial'
        missing_mcopy.mkdir()
        make_executable(missing_mcopy / 'mtype', '#!/bin/sh\nexit 0\n')
        try:
            build_tools.resolve_mtools(['mtype', 'mcopy'], explicit=str(missing_mcopy))
            raise AssertionError('partial mtools dir should fail')
        except build_tools.ToolError as exc:
            check('mcopy' in str(exc), 'partial mtools error does not name missing executable')

        fake_tiano = root / 'TianoCompress'
        make_executable(fake_tiano, '#!/bin/sh\necho "TianoCompress Fake 9.9"\n')
        resolved_tiano = build_tools.resolve_executable(
            'TianoCompress', explicit=str(fake_tiano), env_var=build_tools.ENV_TIANO_COMPRESS,
            purpose='TianoCompress')
        check(resolved_tiano == fake_tiano.absolute(), 'explicit TianoCompress path mismatch')
        with mock.patch.dict(os.environ, {build_tools.ENV_TIANO_COMPRESS: str(fake_tiano)}):
            check(build_tools.resolve_executable('TianoCompress', None, build_tools.ENV_TIANO_COMPRESS,
                                                 'TianoCompress') == fake_tiano.absolute(),
                  'env TianoCompress resolution failed')
        with mock.patch.dict(os.environ, {'PATH': str(root)}):
            check(build_tools.resolve_executable('TianoCompress', None, None, 'TianoCompress') ==
                  fake_tiano.absolute(), 'PATH TianoCompress resolution failed')
        with mock.patch.dict(os.environ, {'PATH': ''}):
            try:
                build_tools.resolve_executable('TianoCompress', None, build_tools.ENV_TIANO_COMPRESS,
                                               'TianoCompress')
                raise AssertionError('missing TianoCompress should fail')
            except build_tools.ToolError as exc:
                check('TianoCompress' in str(exc) and 'TB321FU_TIANO_COMPRESS' in str(exc),
                      'missing TianoCompress error not actionable')

        record = build_tools.describe_tool(fake_tiano)
        check(record['version'] == 'TianoCompress Fake 9.9', f'unexpected tool version: {record["version"]}')
        check(record['version_rc'] == 0, 'tool version return code not recorded')
        check(record['sha256'] == sha256_file(fake_tiano), 'tool sha256 mismatch')
        check(record['bytes'] == fake_tiano.stat().st_size, 'tool byte size mismatch')
        check(record['path'] == str(fake_tiano.absolute()), 'tool path not recorded')

        check(build_tools.resolve_source_date_epoch(None) == build_tools.DEFAULT_SOURCE_DATE_EPOCH,
              'default source date epoch mismatch')
        check(build_tools.resolve_source_date_epoch('12345') == 12345, 'explicit source date epoch mismatch')
        with mock.patch.dict(os.environ, {'SOURCE_DATE_EPOCH': '54321'}):
            check(build_tools.resolve_source_date_epoch(None) == 54321, 'env source date epoch mismatch')
        try:
            build_tools.resolve_source_date_epoch('not-a-number')
            raise AssertionError('invalid source date epoch should fail')
        except build_tools.ToolError:
            check(True, 'invalid source date epoch rejected')


def test_cli_fail_closed() -> None:
    with tempfile.TemporaryDirectory(prefix='tb321fu-t3-cli-') as td:
        root = Path(td)
        out_dir = root / 'out-probe'
        proc = run_script('build_embed_probe_candidate.py',
                          ['--tiano', str(root / 'missing-tiano'), '--output-dir', str(out_dir)],
                          env=clean_env(PATH=''))
        check(proc.returncode != 0, 'probe with missing explicit TianoCompress did not fail')
        combined = proc.stdout + proc.stderr
        check('REFUSED' in combined and 'missing-tiano' in combined, 'probe missing-tiano error not actionable')
        check(not out_dir.exists(), 'probe created output dir despite tool failure')

        proc = run_script('build_embed_probe_candidate.py',
                          ['--output-dir', str(out_dir)], env=clean_env(PATH=''))
        check(proc.returncode != 0, 'probe with empty PATH and no env did not fail')
        combined = proc.stdout + proc.stderr
        check('TianoCompress not found' in combined and 'TB321FU_TIANO_COMPRESS' in combined,
              'probe PATH-missing error not actionable')
        check(not out_dir.exists(), 'probe created output dir despite missing PATH tool')

        out_hold = root / 'out-hold'
        proc = run_script('build_embed_hold_candidate.py',
                          ['--mtools-bin', str(root / 'missing-mtools'), '--output-dir', str(out_hold)],
                          env=clean_env(PATH=''))
        check(proc.returncode != 0, 'hold with missing mtools dir did not fail')
        combined = proc.stdout + proc.stderr
        check('mtools directory from CLI not found' in combined, 'hold missing mtools error not actionable')
        check(not out_hold.exists(), 'hold created output dir despite mtools failure')

        proc = run_script('build_embed_hold_candidate.py',
                          ['--output-dir', str(out_hold)], env=clean_env(PATH=''))
        check(proc.returncode != 0, 'hold with empty PATH did not fail')
        combined = proc.stdout + proc.stderr
        check('mtools not found on PATH' in combined and 'TB321FU_MTOOLS_BIN' in combined,
              'hold PATH-missing error not actionable')
        check(not out_hold.exists(), 'hold created output dir despite missing PATH tools')

        partial = root / 'partial-mtools'
        partial.mkdir()
        make_executable(partial / 'mtype', '#!/bin/sh\nexit 0\n')
        proc = run_script('build_embed_hold_candidate.py',
                          ['--mtools-bin', str(partial), '--output-dir', str(out_hold)],
                          env=clean_env(PATH=''))
        check(proc.returncode != 0, 'hold with partial mtools dir did not fail')
        combined = proc.stdout + proc.stderr
        check('mcopy' in combined, 'hold partial mtools error does not name mcopy')


def discover_real_tools() -> tuple[str | None, str | None]:
    mtools_dir = os.environ.get('TB321FU_MTOOLS_BIN')
    if not mtools_dir:
        found = {name: shutil.which(name) for name in ('mtype', 'mcopy')}
        if all(found.values()) and Path(found['mtype']).parent == Path(found['mcopy']).parent:
            mtools_dir = str(Path(found['mtype']).parent)
    if not mtools_dir:
        candidate = Path('/tmp/mtools-root/usr/bin')
        if all((candidate / n).is_file() for n in ('mtype', 'mcopy')):
            mtools_dir = str(candidate)

    tiano = os.environ.get('TB321FU_TIANO_COMPRESS')
    if not tiano:
        tiano = shutil.which('TianoCompress')
    if not tiano:
        candidate = Path('/tmp/edk2-basetools/BaseTools/Source/C/bin/TianoCompress')
        if candidate.is_file():
            tiano = str(candidate)
    return mtools_dir, tiano


def test_reproducible_builds() -> None:
    mtools_dir, tiano = discover_real_tools()
    uefi = ROOT / 'inputs/ci/uefi-50984400316/tb321fu-uefi-lzma-boot.img'
    payload_fat = ROOT / 'inputs/candidates/stage2-packed/payload.fat'
    payload_manifest = ROOT / 'inputs/candidates/stage2-packed/manifest.json'
    missing = []
    if not mtools_dir or not Path(mtools_dir, 'mtype').is_file() or not Path(mtools_dir, 'mcopy').is_file():
        missing.append('mtools')
    if not tiano or not Path(tiano).is_file():
        missing.append('TianoCompress')
    if not uefi.is_file():
        missing.append('pinned UEFI boot image')
    if not payload_fat.is_file() or not payload_manifest.is_file():
        missing.append('payload.fat/manifest')
    if missing:
        SKIP_NOTES.append('integration builds skipped; missing host assets: ' + ', '.join(missing))
        return

    assert mtools_dir is not None and tiano is not None
    with tempfile.TemporaryDirectory(prefix='tb321fu-t3-int-') as td:
        root = Path(td)
        # --- probe: two independent builds must be byte-identical ---
        probe_dirs = [root / 'probe-a', root / 'probe-b']
        for out_dir in probe_dirs:
            proc = run_script('build_embed_probe_candidate.py',
                              ['--tiano', tiano, '--output-dir', str(out_dir)], env=clean_env())
            check(proc.returncode == 0, f'probe build failed: {proc.stdout}{proc.stderr}')
        probe_manifests = [json.loads((d / 'embed-probe-manifest.json').read_text(encoding='utf-8'))
                           for d in probe_dirs]
        probe_images = [d / 'tb321fu-boot-v4-embedded-payload-probe.img' for d in probe_dirs]
        check(probe_manifests[0]['candidate']['sha256'] == probe_manifests[1]['candidate']['sha256'],
              'probe candidate manifest hashes differ between builds')
        check(sha256_file(probe_images[0]) == sha256_file(probe_images[1]),
              'probe candidate bytes differ between builds')
        for manifest, image in zip(probe_manifests, probe_images):
            cand = manifest['candidate']
            check(cand['sha256'] == sha256_file(image), 'probe candidate manifest sha does not match file')
            check(cand['bytes'] == image.stat().st_size, 'probe candidate manifest size mismatch')
            check(manifest['base_uefi_boot']['bytes'] == uefi.stat().st_size, 'probe UEFI input size missing/wrong')
            check(manifest['base_uefi_boot']['sha256'] == sha256_file(uefi), 'probe UEFI input sha mismatch')
            check(manifest['probe_logical_bytes'] == 1024 * 1024, 'probe logical size mismatch')
            tool = manifest['build_tools']['tiano_compress']
            check(tool['sha256'] == sha256_file(Path(tiano)), 'probe manifest TianoCompress sha mismatch')
            check(tool['version'] not in ('', 'unknown'), 'probe manifest TianoCompress version missing')
            check(tool['version_output'], 'probe manifest TianoCompress version output missing')
            check(tool['path'] == str(Path(tiano).absolute()), 'probe manifest TianoCompress path mismatch')
            check(manifest['build_tools']['platform']['python'], 'probe manifest platform info missing')

        # --- hold: two independent builds must be byte-identical ---
        hold_dirs = [root / 'hold-a', root / 'hold-b']
        for out_dir in hold_dirs:
            proc = run_script('build_embed_hold_candidate.py',
                              ['--mtools-bin', mtools_dir, '--tiano', tiano, '--output-dir', str(out_dir)],
                              env=clean_env())
            check(proc.returncode == 0, f'hold build failed: {proc.stdout}{proc.stderr}')
        hold_manifests = [json.loads((d / 'embed-hold-manifest.json').read_text(encoding='utf-8'))
                          for d in hold_dirs]
        hold_fats = [d / 'payload-hold.fat' for d in hold_dirs]
        hold_images = [d / 'tb321fu-boot-v4-embedded-payload-hold.img' for d in hold_dirs]
        for key_path in (('hold_payload_fat', 'sha256'), ('candidate', 'sha256'),
                         ('candidate', 'packed_unxnfat1_sha256')):
            values = [m[key_path[0]][key_path[1]] for m in hold_manifests]
            check(values[0] == values[1], f'hold {key_path[0]}.{key_path[1]} differs between builds')
        check(sha256_file(hold_fats[0]) == sha256_file(hold_fats[1]), 'hold FAT bytes differ between builds')
        check(sha256_file(hold_images[0]) == sha256_file(hold_images[1]), 'hold candidate bytes differ between builds')
        for manifest, fat, image in zip(hold_manifests, hold_fats, hold_images):
            check(manifest['hold_payload_fat']['sha256'] == sha256_file(fat), 'hold FAT manifest sha mismatch')
            check(manifest['hold_payload_fat']['bytes'] == fat.stat().st_size, 'hold FAT manifest size mismatch')
            check(manifest['base_payload_fat']['sha256'] == sha256_file(payload_fat),
                  'base payload FAT sha mismatch')
            check(manifest['base_payload_fat']['bytes'] == payload_fat.stat().st_size,
                  'base payload FAT size mismatch')
            check(manifest['base_uefi_boot']['bytes'] == uefi.stat().st_size, 'hold UEFI input size missing/wrong')
            check(manifest['candidate']['sha256'] == sha256_file(image), 'hold candidate manifest sha mismatch')
            check(manifest['candidate']['bytes'] == image.stat().st_size, 'hold candidate manifest size mismatch')
            check(manifest['source_date_epoch'] == build_tools.DEFAULT_SOURCE_DATE_EPOCH,
                  'hold manifest source_date_epoch mismatch')
            tools = manifest['build_tools']
            check(tools['source_date_epoch'] == build_tools.DEFAULT_SOURCE_DATE_EPOCH,
                  'hold build_tools source_date_epoch mismatch')
            check(tools['tiano_compress']['sha256'] == sha256_file(Path(tiano)),
                  'hold manifest TianoCompress sha mismatch')
            check(tools['tiano_compress']['version'] not in ('', 'unknown'),
                  'hold manifest TianoCompress version missing')
            for name in ('mtype', 'mcopy'):
                tool = tools['mtools']['tools'][name]
                check(tool['sha256'] == sha256_file(Path(mtools_dir, name)),
                      f'hold manifest {name} sha mismatch')
                check('mtools' in tool['version'], f'hold manifest {name} version missing')
                check(tool['path'] == str(Path(mtools_dir, name).absolute()),
                      f'hold manifest {name} path mismatch')


def main() -> int:
    tests = [
        test_static_no_tmp_tool_paths,
        test_tool_resolver_units,
        test_cli_fail_closed,
        test_reproducible_builds,
    ]
    for test in tests:
        test()
        print(f'ok: {test.__name__}')
    for note in SKIP_NOTES:
        print(f'SKIP: {note}')
    print(f'PASS: {PASS_COUNT} builder reproducibility checks')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
