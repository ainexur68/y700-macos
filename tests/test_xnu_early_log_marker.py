#!/usr/bin/env python3
"""Host-side checks for the TB321FU XNU early log markers (B1 entry, B2 post-VM).

Covers:
* the ring protocol constants match the UEFI producer in
  firmware/patches/0002-simplefb-tb321fu-diag.patch (0xA2000000, DBGC sig,
  payload at +12, capacity 0x200000 - 12);
* the entry marker record is the fixed format `XNUMARK1 v2 stage=......
  seq=NN sum=0xNN\\r\\n` with a correct XOR checksum and the assembly appender
  obeys the MMU-off constraints (physical addressing only, byte stores, no
  stack/literal loads, relative branches, fail-closed header validation);
* the arm_init.c C appender mirrors the same protocol, is compiled and run
  on the host (append, tail wrap, corrupt header/size fail-closed, lazy
  ml_io_map mapping, record builder/checksum), and never uses phystokv;
* the hooks land after arm_vm_init and after the first kprintf, both guarded
  by XNU_TB710FU_EARLY_LOG;
* the core series and the board defconfig reference the patches and the
  opt-in define;
* optionally (TB321FU_XNU_START_S / TB321FU_XNU_ARM_INIT) both patches apply
  with `patch --dry-run` against the pinned XNU files.

No device is opened; all checks are host-side (S0/S1).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATCH_DIR = ROOT / 'port/tb321fu/patches/xnu/core'
P_ENTRY = PATCH_DIR / '0027-tb321fu-xnu-entry-log-marker.patch'
P_POSTVM = PATCH_DIR / '0028-tb321fu-xnu-postvm-log-marker.patch'
P_RESET = PATCH_DIR / '0029-tb321fu-early-sflags-and-trap-reset.patch'
P_STAGE = PATCH_DIR / '0030-tb321fu-xnu-stage-markers.patch'
P_LOSSLESS = PATCH_DIR / '0031-tb321fu-xnu-lossless-early-log.patch'
P_S5 = PATCH_DIR / '0032-tb321fu-xnu-lossless-s5-stages.patch'
P_CAPTURE = PATCH_DIR / '0033-tb321fu-xnu-s5-capture-reset.patch'
P_S6 = PATCH_DIR / '0034-tb321fu-xnu-s6-storage-stage.patch'
UEFI_PATCH = ROOT / 'port/tb321fu/firmware/patches/0002-simplefb-tb321fu-diag.patch'
DEFCONFIG = ROOT / 'port/tb321fu/configs/tb321fu_macos_defconfig'
SERIES = PATCH_DIR / 'series'
COMPILER = shutil.which('cc') or shutil.which('gcc') or shutil.which('clang')

PASS_COUNT = 0
SKIP_NOTES: list[str] = []


def check(condition: bool, message: str) -> None:
    global PASS_COUNT
    if not condition:
        raise AssertionError(message)
    PASS_COUNT += 1


def added(patch_path: Path) -> str:
    text = patch_path.read_text(encoding='utf-8')
    lines = []
    for line in text.splitlines():
        if line.startswith('+++') or line.startswith('---'):
            continue
        if line.startswith('+'):
            lines.append(line[1:])
    return '\n'.join(lines)


def unescape(text: str) -> str:
    out = {'\\r': '\r', '\\n': '\n', '\\t': '\t', '\\"': '"', '\\\\': '\\'}
    index = 0
    result = []
    while index < len(text):
        if text[index] == '\\' and text[index + 1:index + 2] in ('r', 'n', 't', '"', '\\'):
            result.append(out[text[index:index + 2]])
            index += 2
        else:
            result.append(text[index])
            index += 1
    return ''.join(result)


def record(stage: str, seq: int) -> bytes:
    prefix = 'XNUMARK1 v2 stage=%-6s seq=%02u sum=' % (stage, seq)
    total = 0
    for char in prefix:
        total ^= ord(char)
    return (prefix + '0x%02x\r\n' % total).encode()


def strip_comments(line: str) -> str:
    return line.split('//', 1)[0]


def test_uefi_ring_constants() -> None:
    uefi = UEFI_PATCH.read_text(encoding='utf-8')
    base = re.search(r'#define TB321FU_RAMOOPS_BASE\s+0x([0-9A-Fa-f]+)ULL', uefi)
    cap = re.search(r'#define TB321FU_RAMOOPS_CAP\s+\(0x([0-9A-Fa-f]+)U - 12U\)', uefi)
    sig = re.search(r'#define TB321FU_RAMOOPS_SIG\s+0x([0-9A-Fa-f]+)U', uefi)
    check(base and int(base.group(1), 16) == 0xA2000000, 'UEFI ramoops base drifted')
    check(cap and int(cap.group(1), 16) == 0x200000, 'UEFI ramoops capacity drifted')
    check(sig and int(sig.group(1), 16) == 0x43474244, 'UEFI DBGC sig drifted')
    check('RamoopsAppend' in uefi and 'Hdr[2]' in uefi,
          'UEFI producer protocol (start/size header) not found')
    append_at = uefi.index('+  Hdr[2] = Size;')
    check('+  __asm__ volatile ("dsb sy" ::: "memory");' in uefi[append_at:append_at + 300],
          'UEFI ramoops producer must drain the record before reset/handoff')


def test_entry_marker() -> None:
    text = P_ENTRY.read_text(encoding='utf-8')
    body = added(P_ENTRY)
    match = re.search(r'\.ascii\s+"((?:[^"\\]|\\.)*)"', body)
    check(match is not None, 'entry record .ascii missing')
    record_text = unescape(match.group(1))
    check(record_text.encode() == record('entry ', 1),
          'entry record bytes/checksum wrong: %r' % record_text)
    check(len(record_text) == 42, 'entry record length drifted')
    check('mov\tx1, #42' in body, 'entry record length register wrong')
    check('adr\tx0, 91f' in body, 'entry record must be addressed PC-relative')
    check('b\tEXT(tb321fu_early_log_append)' in body,
          'entry path must reach the shared append helper by relative branch')
    check('mov\tx9, #0xA2000000' in body, 'append helper ring base wrong')
    check('mov\tw16, #0x4244' in body and 'movk\tw16, #0x4347, lsl #16' in body,
          'DBGC sig compare constants wrong')
    check('sub\tw13, w13, #12' in body, 'capacity = 0x200000 - 12 missing')
    code_lines = [strip_comments(line) for line in body.splitlines()]
    code = '\n'.join(code_lines)
    check('adrp' not in code, 'MMU-off helper must not use adrp/literal pools')
    check(not re.search(r'\bbl\t', code), 'MMU-off helper must not call (bl)')
    check(not re.search(r'\bsp\b', code), 'MMU-off helper must not touch the stack')
    check(not re.search(r'\bx(19|2[0-8])\b', code),
          'MMU-off helper must stay inside x9-x16/x30')
    check(code.count('strb') == 3 and code.count('ldrb') == 3,
          'record copy must use byte stores/loads in linear, tail-fill, and wrap-head loops')
    check(code.count('dsb\tsy') == 2 and code.count('\tret') == 2,
          'append helper must end both paths with dsb sy + ret')
    check('b.ne\t998f' in body and 'b.hs\t998f' in body and 'b.hi\t998f' in body,
          'fail-closed skip path missing for sig/start/size/length')
    check('cmp\tw1, w13' in body and 'cbz\tw14, 7f' in body and
          'strb\tw10, [x15, x11]' in body and 'mov\tw11, wzr' in body,
          'assembly wrap path must fill tail at x12 and wrap start modulo capacity')
    # call site: guarded, physical resume address in x30, inserted right after
    # the x20/x21 bootstrap saves in start_first_cpu.
    guard_index = text.index('#if defined(XNU_TB710FU_EARLY_LOG) && XNU_TB710FU_EARLY_LOG')
    check('mov\t\tx21, #0' in text[:guard_index],
          'entry marker call site must follow the x20/x21 saves in start_first_cpu')
    check('adr\tx17, 91f' in body and 'mov\tx30, x17' in body,
          'call site must set x30 to the physical resume address')
    check('XNUMARK' not in text.split('#if defined', 1)[0],
          'patch header must not contain marker text outside the diff')


def test_series_and_defconfig() -> None:
    series = SERIES.read_text(encoding='utf-8').splitlines()
    check(P_ENTRY.name in series, 'core series missing the entry marker patch')
    if P_POSTVM.is_file():
        check(P_POSTVM.name in series, 'core series missing the post-VM marker patch')
        index_27 = series.index(P_ENTRY.name)
        check(series.index(P_POSTVM.name) == index_27 + 1,
              'post-VM patch must follow the entry patch in the series')
    else:
        SKIP_NOTES.append('0028 not present yet; post-VM checks skipped')
    check(P_RESET.name in series, 'core series missing the pre-MMU/reset checkpoint patch')
    check(P_STAGE.name in series, 'core series missing the ARM/BSD stage marker patch')
    check(series.index(P_STAGE.name) == series.index(P_RESET.name) + 1,
          'stage marker patch must follow the reset/checkpoint patch')
    check(P_LOSSLESS.name in series, 'core series missing the lossless early-log patch')
    check(series.index(P_LOSSLESS.name) == series.index(P_STAGE.name) + 1,
          'lossless early-log patch must follow the stage marker patch')
    check(P_S5.is_file(), '0032 s5 lossless stages patch missing')
    check(P_S5.name in series, 'core series missing the s5 lossless stages patch')
    check(series.index(P_S5.name) == series.index(P_LOSSLESS.name) + 1,
          's5 lossless stages patch must follow the 0031 lossless patch')
    check(P_CAPTURE.is_file(), '0033 s5 capture reset patch missing')
    check(P_CAPTURE.name in series, 'core series missing the s5 capture reset patch')
    check(series.index(P_CAPTURE.name) == series.index(P_S5.name) + 1,
          'capture reset patch must follow the s5 lossless stages patch')
    check(P_S6.is_file(), '0034 s6 storage stage patch missing')
    check(P_S6.name in series, 'core series missing the s6 storage stage patch')
    check(series.index(P_S6.name) == series.index(P_CAPTURE.name) + 1,
          's6 storage stage patch must follow the s5 capture reset patch')
    flags = DEFCONFIG.read_text(encoding='utf-8')
    check('-DXNU_TB710FU_EARLY_LOG=1' in flags,
          'board defconfig must opt into XNU_TB710FU_EARLY_LOG')



def test_stage_markers() -> None:
    entry = P_ENTRY.read_text(encoding='utf-8')
    check('XNUMARK1 v2 stage=entry  seq=01 sum=0x23\\r\\n' in entry,
          'entry marker must be sequence 01 with the fixed checksum')
    reset = P_RESET.read_text(encoding='utf-8')
    check('XNUMARK1 v2 stage=mmupre seq=02 sum=0x66\\r\\n' in reset,
          'pre-MMU checkpoint must be sequence 02 with the fixed checksum')
    check('tb321fu_early_mmupre_checkpoint' in reset and
          'tb321fu_early_log_append' in reset,
          'pre-MMU checkpoint must use the physical ring appender')
    stage = P_STAGE.read_text(encoding='utf-8')
    check('tb710fu_early_log_marker("armini")' in stage,
          'ARM init completion marker missing')
    check('tb710fu_early_log_marker("bsdini")' in stage,
          'BSD init entry marker missing')
    check(stage.index('tb710fu_early_log_marker("armini")') <
          stage.index('machine_startup(args);'),
          'ARM init marker must precede machine_startup')
    check(stage.index('tb710fu_early_log_marker("bsdini")') <
          stage.index('XNU_STAGE_BSD_INIT_START'),
          'BSD init marker must precede BSD failure-injection stage')
    check('tb710fu_early_log_seq = 3' in stage,
          'post-VM C marker sequence must continue at sequence 03')


def test_s5_lossless_stages() -> None:
    text = P_S5.read_text(encoding='utf-8')
    body = added(P_S5)
    check('tb321fu_early_log_lossless("armini", 5);' in body,
          '0032 armini seq=5 lossless hook missing')
    check('tb321fu_early_log_lossless("bsdini", 6);' in body,
          '0032 bsdini seq=6 lossless hook missing')
    check('extern void tb321fu_early_log_lossless(const char *stage, unsigned int seq);' in body,
          '0032 bsd_init.c extern declaration for lossless writer missing')
    check('+++ b/osfmk/arm/arm_init.c' in text and '+++ b/bsd/kern/bsd_init.c' in text,
          '0032 must touch only arm_init.c and bsd_init.c')
    diff_start = text.index('--- a/osfmk/arm/arm_init.c')
    difftext = text[diff_start:]
    armini_marker = difftext.index('tb710fu_early_log_marker("armini")')
    armini_lossless = difftext.index('tb321fu_early_log_lossless("armini", 5)')
    startup = difftext.index('machine_startup(args);')
    check(armini_marker < armini_lossless < startup,
          '0032 armini lossless hook must follow plaintext marker and precede machine_startup')
    bsd_marker = difftext.index('tb710fu_early_log_marker("bsdini")')
    bsd_lossless = difftext.index('tb321fu_early_log_lossless("bsdini", 6)')
    fail_inject = difftext.index('#if HAS_UPSI_FAILURE_INJECTION')
    check(bsd_marker < bsd_lossless < fail_inject,
          '0032 bsdini lossless hook must follow plaintext marker and precede failure injection')
    # Both hooks stay inside the existing XNU_TB710FU_EARLY_LOG guard.
    guard_arm = difftext.index('#if defined(XNU_TB710FU_EARLY_LOG) && XNU_TB710FU_EARLY_LOG',
                               max(0, armini_marker - 200))
    check(guard_arm < armini_lossless < difftext.index('#endif', armini_lossless),
          '0032 armini hook must remain inside the early-log guard')
    guard_bsd = difftext.index('#if defined(XNU_TB710FU_EARLY_LOG) && XNU_TB710FU_EARLY_LOG',
                               max(0, bsd_marker - 200))
    check(guard_bsd < bsd_lossless < difftext.index('#endif', bsd_lossless),
          '0032 bsdini hook must remain inside the early-log guard')


def test_psci_reset_callers() -> None:
    reset_lib = (ROOT / 'port/tb321fu/firmware/overlay/Platforms/Lenovo/tb321fuPkg/Library/Tb321fuResetSystemLib/Tb321fuResetSystemLib.c').read_text(encoding='utf-8')
    check('TB321FU_PSCI_SET_ARGS (Args, FunctionId, FirstArgument);' in reset_lib,
          'UEFI ResetSystemLib must initialize the full monitor argument block')
    check('__asm__ volatile ("dsb sy" ::: "memory");' in reset_lib,
          'UEFI ResetSystemLib must drain memory writes before PSCI')
    exception = UEFI_PATCH.read_text(encoding='utf-8')
    reset_start = exception.index('Publish ramoops writes')
    reset_end = exception.index('CpuDeadLoop', reset_start)
    reset_asm = exception[reset_start:reset_end]
    check(all(token in reset_asm for token in (
        'dsb sy', 'mov x1, xzr', 'mov x2, xzr', 'mov x3, xzr',
        'smc #0', '"x0", "x1", "x2", "x3", "memory"')),
        'UEFI SEC exception reset must DSB and clear x1-x3')
    panic = (PATCH_DIR / '0014-tb710fu-panic-cdc-persist.patch').read_text(encoding='utf-8')
    early = P_ENTRY.read_text(encoding='utf-8') + P_POSTVM.read_text(encoding='utf-8') + P_RESET.read_text(encoding='utf-8')

    def check_direct_system_reset(source: str, label: str) -> None:
        required = (
            'dsb sy', 'movz w0, #0x0009', 'movk w0, #0x8400, lsl #16',
            'mov x1, xzr', 'mov x2, xzr', 'mov x3, xzr', 'smc #0', 'b .',
        )
        check(all(token in source for token in required),
              f'{label} must issue SYSTEM_RESET with DSB and clean x1-x3')

    probe_at = exception.find('diff --git a/BootShim/BootShimProbe.S')
    probe = exception[probe_at:] if probe_at >= 0 else ''
    probe_tokens = ('dsb   sy', 'ldr   w0, =PSCI_SYSTEM_RESET',
                    'mov   x1, xzr', 'mov   x2, xzr', 'mov   x3, xzr', 'smc   #0')
    check(probe_at >= 0 and all(token in probe for token in probe_tokens),
          'BootShimProbe diagnostic reset must drain writes and clear x1-x3 before SMC')
    check_direct_system_reset(exception, 'UEFI SEC exception reset')
    check_direct_system_reset(panic, 'XNU panic reset')
    check_direct_system_reset(early, 'XNU early trap reset')

    # 0014 panic_spin_forever MUST issue PSCI SYSTEM_RESET even when
    # XNU_TB710FU_CDC is disabled (e.g. xnu-early-minimal).
    panic_spin_idx = panic.index('panic_spin_forever(void)')
    panic_loop_idx = panic.index('for (;;)', panic_spin_idx)
    panic_spin_body = panic[panic_spin_idx:panic_loop_idx]
    cdc_end = panic_spin_body.index('+#endif\n+#if defined(XNU_TB710FU_EARLY_LOG)')
    early_idx = panic_spin_body.index('+#if defined(XNU_TB710FU_EARLY_LOG)')
    check(early_idx > cdc_end,
          'XNU panic_spin_forever PSCI reset must not be nested inside XNU_TB710FU_CDC')

    # BootShim _Dead fallback must reset via PSCI rather than looping forever.
    dead_at = exception.index(' _Dead:')
    dead_end = exception.index('\ndiff --git', dead_at)
    dead_body = exception[dead_at:dead_end]
    check(all(token in dead_body for token in (
        'dsb   sy', 'movz  w0, #0x0009', 'movk  w0, #0x8400, lsl #16',
        'mov   x1, xzr', 'mov   x2, xzr', 'mov   x3, xzr', 'smc   #0', 'b     .')),
        'BootShim _Dead path must issue PSCI SYSTEM_RESET')

    # UniXNU skip-second-menu patch must cold-reset if default boot fails or no entries exist.
    skip_menu = (ROOT / 'port/tb321fu/firmware/patches/0005-unixnu-skip-second-menu.patch').read_text(encoding='utf-8')
    check(skip_menu.count('gRT->ResetSystem (EfiResetCold') == 2,
          '0005 skip-second-menu must EfiResetCold on failed default boot and empty config')

    # 0029 contains two distinct XNU direct-reset call paths: the shared
    # MMU-off trap helper and the opt-in arm_init stage reset hook. Check the
    # inline C asm independently; checking only the helper misses this caller.
    reset_patch = P_RESET.read_text(encoding='utf-8')
    reset_body = added(P_RESET)
    check(len(re.findall(r'\bsmc\s+#0', reset_body)) == 2,
          'XNU early reset patch must retain exactly the trap helper and arm_init direct SMC sites')
    start = reset_patch.index('tb321fu_early_maybe_reset(int threshold)')
    end = reset_patch.index('\n+}', start)
    inline_body = reset_patch[start:end].replace('\\n', ' ').replace('\\t', ' ')
    check(start >= 0 and end > start,
          'arm_init opt-in early reset helper missing')
    check_direct_system_reset(inline_body, 'XNU arm_init opt-in reset')
    check('tb321fu_early_maybe_reset(1);' in reset_patch and
          'tb321fu_early_maybe_reset(2);' in reset_patch,
          'postvm/kprint opt-in reset thresholds must both remain wired')
    kprint_marker_at = reset_patch.index('tb710fu_early_log_marker("kprint");')
    kprint_reset_at = reset_patch.index('tb321fu_early_maybe_reset(2);')
    check(kprint_reset_at > kprint_marker_at,
          'threshold-2 PSCI reset must occur after the kprint ramoops marker')

def test_postvm_marker() -> None:
    if not P_POSTVM.is_file():
        SKIP_NOTES.append('0028 not present yet; C marker checks skipped')
        return
    text = P_POSTVM.read_text(encoding='utf-8')
    body = added(P_POSTVM)
    check('#define TB710FU_RAMOOPS_BASE 0xA2000000ULL' in body,
          'C ring base constant wrong')
    check('#define TB710FU_RAMOOPS_BYTES 0x200000ULL' in body,
          'C ring map length wrong (must cover the full 2 MiB region)')
    check('capacity = 0x200000u - 12u;' in body, 'C capacity constant wrong')
    check('(ring[0] != 0x44) || (ring[1] != 0x42) || (ring[2] != 0x47) || (ring[3] != 0x43)' in body,
          'C DBGC sig check wrong')
    check('ml_io_map(TB710FU_RAMOOPS_BASE, TB710FU_RAMOOPS_BYTES)' in body,
          'C mapping must go through ml_io_map')
    check(not re.search(r'phystokv\s*\(', body), 'C path must not call phystokv')
    check('__asm__ volatile("dsb sy"' in body, 'C path must issue dsb sy before returning')
    check('static unsigned int tb710fu_early_log_seq = 2;' in body,
          'base C writer sequence must start at seq=02 before the mmupre normalization patch')
    stage_patch = P_STAGE.read_text(encoding='utf-8')
    check('-static unsigned int tb710fu_early_log_seq = 2;\n+static unsigned int tb710fu_early_log_seq = 3;' in stage_patch,
          'final C writer sequence must start at seq=03 after mmupre')
    check('-static void\n+void\n tb710fu_early_log_marker' in stage_patch,
          'stage marker helper must be externally callable by bsd_init')
    for stage, context in (
            ('postvm', r'\tboot_progress_stage\("arm_vm_init returned"\);'),
            ('kprint', r'\tkprintf\("kprintf initialized\\n"\);')):
        pattern = (context + r'\n \n\+#if defined\(XNU_TB710FU_EARLY_LOG\)[^\n]*\n'
                   r'\+\ttb710fu_early_log_marker\("' + stage + r'"\);\n\+#endif\n')
        check(re.search(pattern, text) is not None,
              '%s marker hook missing or misplaced in arm_init.c' % stage)
    if COMPILER:
        final_body = body.replace('static unsigned int tb710fu_early_log_seq = 2;',
                                  'static unsigned int tb710fu_early_log_seq = 3;')
        final_body = final_body.replace('static void\\ntb710fu_early_log_marker',
                                        'void\\ntb710fu_early_log_marker')
        run_c_behaviour(final_body)
    else:
        SKIP_NOTES.append('no C compiler; C behaviour simulation skipped')


C_HARNESS_PRELUDE = '''
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
typedef unsigned long vm_offset_t;
typedef unsigned long vm_size_t;
static unsigned char fake_ring[0x200000];
static unsigned long last_map_pa;
static unsigned long last_map_bytes;
vm_offset_t ml_io_map(vm_offset_t pa, vm_size_t n) {
    last_map_pa = pa;
    last_map_bytes = n;
    return (vm_offset_t)fake_ring;
}
static void tb710fu_host_barrier(void) { }
static void ring_reset(unsigned start, unsigned size, const char *prefix, unsigned prefix_len) {
    for (unsigned i = 0; i < 0x200000; i++) { fake_ring[i] = 0; }
    fake_ring[0] = 0x44; fake_ring[1] = 0x42; fake_ring[2] = 0x47; fake_ring[3] = 0x43;
    fake_ring[4] = (unsigned char)start; fake_ring[5] = (unsigned char)(start >> 8);
    fake_ring[6] = (unsigned char)(start >> 16); fake_ring[7] = (unsigned char)(start >> 24);
    fake_ring[8] = (unsigned char)size; fake_ring[9] = (unsigned char)(size >> 8);
    fake_ring[10] = (unsigned char)(size >> 16); fake_ring[11] = (unsigned char)(size >> 24);
    for (unsigned i = 0; i < prefix_len; i++) { fake_ring[12 + i] = (unsigned char)prefix[i]; }
}
static unsigned ring_size(void) {
    return (unsigned)fake_ring[8] | ((unsigned)fake_ring[9] << 8) |
           ((unsigned)fake_ring[10] << 16) | ((unsigned)fake_ring[11] << 24);
}
static unsigned ring_start(void) {
    return (unsigned)fake_ring[4] | ((unsigned)fake_ring[5] << 8) |
           ((unsigned)fake_ring[6] << 16) | ((unsigned)fake_ring[7] << 24);
}
static int failures = 0;
#define REQUIRE(cond) do { if (!(cond)) { printf("FAIL line %d\\n", __LINE__); failures++; return 1; } } while (0)
'''


def c_string(data: bytes) -> str:
    out = '"'
    for byte in data:
        char = chr(byte)
        if char == '"':
            out += '\\"'
        elif char == '\\':
            out += '\\\\'
        elif char == '\r':
            out += '\\r'
        elif char == '\n':
            out += '\\n'
        else:
            out += char
    return out + '"'


def run_c_behaviour(c_body: str) -> None:
    simulated = c_body.replace(
        '__asm__ volatile("dsb sy" ::: "memory");', 'tb710fu_host_barrier();')
    expected = {
        'postvm3': c_string(record('postvm', 3)),
        'kprint4': c_string(record('kprint', 4)),
        'armini5': c_string(record('armini', 5)),
        'bsdini6': c_string(record('bsdini', 6)),
        'postvm7': c_string(record('postvm', 7)),
        'postvm8': c_string(record('postvm', 8)),
        'postvm9': c_string(record('postvm', 9)),
        'postvm10': c_string(record('postvm', 10)),
    }
    main = '''
int main(void) {
    /* lazy ml_io_map mapping + monotonic post-VM stage sequence */
    ring_reset(0, 0, "", 0);
    tb710fu_early_log_marker("postvm");
    tb710fu_early_log_marker("kprint");
    tb710fu_early_log_marker("armini");
    tb710fu_early_log_marker("bsdini");
    REQUIRE(last_map_pa == 0xA2000000UL);
    REQUIRE(last_map_bytes == 0x200000UL);
    REQUIRE(ring_size() == 4 * 42);
    REQUIRE(ring_start() == 0);
    for (unsigned i = 0; i < 42; i++) {
        REQUIRE(fake_ring[12 + i] == (unsigned char)expected["postvm3"][i]);
        REQUIRE(fake_ring[12 + 42 + i] == (unsigned char)expected["kprint4"][i]);
        REQUIRE(fake_ring[12 + 84 + i] == (unsigned char)expected["armini5"][i]);
        REQUIRE(fake_ring[12 + 126 + i] == (unsigned char)expected["bsdini6"][i]);
    }

    /* append behind an existing UEFI tail */
    ring_reset(0, 10, "UEFI-TAIL\\n", 10);
    tb710fu_early_log_marker("postvm");
    REQUIRE(ring_size() == 52);
    for (unsigned i = 0; i < 10; i++) {
        REQUIRE(fake_ring[12 + i] == (unsigned char)"UEFI-TAIL\\n"[i]);
    }
    for (unsigned i = 0; i < 42; i++) {
        REQUIRE(fake_ring[12 + 10 + i] == (unsigned char)expected["postvm7"][i]);
    }

    /* tail wrap */
    unsigned capacity = 0x200000u - 12u;
    ring_reset(5, capacity - 10, "UEFI-TAIL\\n", 10);
    tb710fu_early_log_marker("postvm");
    REQUIRE(ring_size() == capacity);
    REQUIRE(ring_start() == 5 + 32);
    for (unsigned i = 0; i < 32; i++) {
        REQUIRE(fake_ring[12 + 5 + i] == (unsigned char)expected["postvm8"][10 + i]);
    }

    /* full-ring wrap right at end of physical buffer (must wrap modulo capacity without OOB) */
    ring_reset(capacity - 5, capacity, "", 0);
    tb710fu_early_log_marker("postvm");
    REQUIRE(ring_size() == capacity);
    REQUIRE(ring_start() == 37);
    for (unsigned i = 0; i < 5; i++) {
        REQUIRE(fake_ring[12 + capacity - 5 + i] == (unsigned char)expected["postvm9"][i]);
    }
    for (unsigned i = 0; i < 37; i++) {
        REQUIRE(fake_ring[12 + i] == (unsigned char)expected["postvm9"][5 + i]);
    }

    /* full-ring wrap at end of buffer starting 10 bytes from tail */
    ring_reset(capacity - 10, capacity, "", 0);
    tb710fu_early_log_marker("postvm");
    REQUIRE(ring_size() == capacity);
    REQUIRE(ring_start() == 32);
    for (unsigned i = 0; i < 10; i++) {
        REQUIRE(fake_ring[12 + capacity - 10 + i] == (unsigned char)expected["postvm10"][i]);
    }
    for (unsigned i = 0; i < 32; i++) {
        REQUIRE(fake_ring[12 + i] == (unsigned char)expected["postvm10"][10 + i]);
    }

    /* corrupt header: fail closed, UEFI content untouched */
    ring_reset(0, 10, "UEFI-TAIL\\n", 10);
    fake_ring[0] = 0x00;
    tb710fu_early_log_marker("kprint");
    REQUIRE(ring_size() == 10);
    REQUIRE(fake_ring[12] == 'U');

    /* oversized size field: fail closed */
    ring_reset(0, 10, "UEFI-TAIL\\n", 10);
    fake_ring[8] = 0x01; fake_ring[10] = 0x20; /* size = 0x200001 */
    tb710fu_early_log_marker("kprint");
    REQUIRE(ring_size() == 0x200001);
    if (failures != 0) { return 1; }
    return 0;
}
'''
    for key, value in expected.items():
        main = main.replace('expected["%s"]' % key, value)
    with tempfile.TemporaryDirectory(prefix='tb321fu-early-log-') as tmp:
        work = Path(tmp)
        source = work / 'early_log.c'
        source.write_text(C_HARNESS_PRELUDE + simulated + main, encoding='utf-8')
        binary = work / 'early_log'
        build = subprocess.run([COMPILER, '-std=c11', '-Wall', '-Wextra', '-Werror',
                                '-fsanitize=address,undefined', '-fno-omit-frame-pointer',
                                str(source), '-o', str(binary)],
                               capture_output=True, text=True)
        check(build.returncode == 0, 'C marker harness failed to compile: %s' % build.stderr[-500:])
        run = subprocess.run([str(binary)], capture_output=True, text=True)
        check(run.returncode == 0, 'C marker behaviour failed: %s%s' % (run.stdout, run.stderr))


def test_s5_capture_reset_hooks() -> None:
    capture = P_CAPTURE.read_text(encoding='utf-8')
    body = added(P_CAPTURE)
    check('tb321fu_early_maybe_reset(5);' in body,
          '0033 missing armini checkpoint reset call')
    check('tb321fu_early_capture_reset(6);' in body,
          '0033 missing bsdini checkpoint reset call')
    check('tb321fu_early_capture_reset(int threshold)' in body,
          '0033 missing capture reset wrapper definition')
    check('tb321fu_early_maybe_reset(threshold);' in body,
          '0033 wrapper must delegate to the threshold helper')
    check('extern void tb321fu_early_capture_reset(int threshold);' in body,
          '0033 missing bsd_init.c extern declaration')
    check('+++ b/osfmk/arm/arm_init.c' in capture and '+++ b/bsd/kern/bsd_init.c' in capture,
          '0033 must touch arm_init.c and bsd_init.c')
    sections = {}
    for part in ('\n' + capture).split('\n--- a/')[1:]:
        sections[part.split('\n', 1)[0].strip()] = '--- a/' + part
    arm_sec = sections.get('osfmk/arm/arm_init.c', '')
    bsd_sec = sections.get('bsd/kern/bsd_init.c', '')
    check(bool(arm_sec) and bool(bsd_sec), '0033 unified diff sections missing')
    arm_armini = arm_sec.index('tb321fu_early_log_lossless("armini", 5);')
    arm_reset = arm_sec.index('tb321fu_early_maybe_reset(5);')
    startup = arm_sec.index('machine_startup(args);')
    check(arm_armini < arm_reset < startup,
          '0033 armini reset must follow lossless frame and precede machine_startup')
    arm_guard = arm_sec.rindex('#if defined(XNU_TB710FU_EARLY_LOG)', 0, arm_reset)
    check(arm_guard < arm_reset < arm_sec.index('#endif', arm_reset),
          '0033 armini reset must stay inside the early-log guard')
    bsd_lossless = bsd_sec.index('tb321fu_early_log_lossless("bsdini", 6);')
    bsd_reset = bsd_sec.index('tb321fu_early_capture_reset(6);')
    bsd_fail = bsd_sec.index('#if HAS_UPSI_FAILURE_INJECTION')
    check(bsd_lossless < bsd_reset < bsd_fail,
          '0033 bsdini reset must follow lossless frame and precede failure injection')
    bsd_guard = bsd_sec.rindex('#if defined(XNU_TB710FU_EARLY_LOG)', 0, bsd_reset)
    check(bsd_guard < bsd_reset < bsd_sec.index('#endif', bsd_reset),
          '0033 bsdini reset must stay inside the early-log guard')
    # The wrapper delegates to the existing boot-arg-gated helper; 0033 adds
    # no direct SMC/asm bypass of the threshold check.
    check('smc' not in body.lower() and 'psci' not in body.lower(),
          '0033 must not add an unconditional device reset')


def test_s6_storage_stage_hooks() -> None:
    s6 = P_S6.read_text(encoding='utf-8')
    body = added(P_S6)
    check('if (stage == 0 || seq == 0 || seq > 8U) {' in body,
          '0034 must raise the lossless writer seq ceiling to 8')
    check('tb321fu_early_log_lossless("vfsini", 7);' in body
          and 'tb321fu_early_log_lossless("srcsto", 8);' in body,
          '0034 missing S6 vfsini/srcsto lossless frames')
    check('tb321fu_early_capture_reset(8);' in body,
          '0034 missing S6 opt-in capture reset checkpoint')
    check('smc' not in body.lower() and 'psci' not in body.lower(),
          '0034 must not add an unconditional device reset')
    sections = {}
    for part in ('\n' + s6).split('\n--- a/')[1:]:
        sections[part.split('\n', 1)[0].strip()] = '--- a/' + part
    bsd_sec = sections.get('bsd/kern/bsd_init.c', '')
    arm_sec = sections.get('osfmk/arm/arm_init.c', '')
    check(bool(bsd_sec) and bool(arm_sec), '0034 unified diff sections missing')
    check(bsd_sec.rindex('+\ttb321fu_early_log_lossless("vfsini", 7);')
          < bsd_sec.index(' \tnative_source_storage_start();')
          < bsd_sec.rindex('+\ttb321fu_early_log_lossless("srcsto", 8);')
          < bsd_sec.rindex('+\ttb321fu_early_capture_reset(8);'),
          '0034 hooks must bracket native_source_storage_start() and reset after srcsto')
    check(bsd_sec.rindex('#if defined(XNU_TB710FU_EARLY_LOG)', 0,
                         bsd_sec.rindex('+\ttb321fu_early_log_lossless("vfsini", 7);'))
          < bsd_sec.rindex('+\ttb321fu_early_log_lossless("vfsini", 7);'),
          '0034 vfsini hook must stay inside the early-log guard')
    check('if (stage == 0 || seq == 0 || seq > 6U) {' in arm_sec
          and 'if (stage == 0 || seq == 0 || seq > 8U) {' in arm_sec,
          '0034 must update the writer seq ceiling in arm_init.c')


def test_apply_against_pinned() -> None:
    sources = {
        'osfmk/arm64/start.s': os.environ.get('TB321FU_XNU_START_S'),
        'osfmk/arm/arm_init.c': os.environ.get('TB321FU_XNU_ARM_INIT'),
        'bsd/kern/bsd_init.c': os.environ.get('TB321FU_XNU_BSD_INIT'),
        'makedefs/MakeInc.def': os.environ.get('TB321FU_XNU_MAKEINC_DEF'),
    }
    if not all(sources.values()):
        SKIP_NOTES.append('pinned XNU files not provided; local patch-stack apply skipped')
        return
    if not shutil.which('patch'):
        SKIP_NOTES.append('patch(1) missing; local patch-stack apply skipped')
        return
    with tempfile.TemporaryDirectory(prefix='tb321fu-xnu-apply-') as tmp:
        tree = Path(tmp)
        for relative, source in sources.items():
            target = tree / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, target)
        for patch_path in (P_ENTRY, P_POSTVM, P_RESET, P_STAGE, P_LOSSLESS, P_S5, P_CAPTURE):
            run = subprocess.run(
                ['patch', '--batch', '--forward', '-p1', '-i', str(patch_path)],
                cwd=str(tree), capture_output=True, text=True)
            check(run.returncode == 0,
                  'patch apply failed for %s: %s%s' % (patch_path.name, run.stdout, run.stderr))
        if 'native_source_storage_start();' in (tree / 'bsd/kern/bsd_init.c').read_text(encoding='utf-8'):
            run = subprocess.run(
                ['patch', '--batch', '--forward', '-p1', '-i', str(P_S6)],
                cwd=str(tree), capture_output=True, text=True)
            check(run.returncode == 0,
                  'patch apply failed for %s: %s%s' % (P_S6.name, run.stdout, run.stderr))
        else:
            SKIP_NOTES.append('pinned bsd_init.c lacks 0006 source-storage hook; 0034 apply skipped')


def main() -> int:
    test_uefi_ring_constants()
    test_entry_marker()
    test_series_and_defconfig()
    test_postvm_marker()
    test_stage_markers()
    test_s5_lossless_stages()
    test_s5_capture_reset_hooks()
    test_s6_storage_stage_hooks()
    test_psci_reset_callers()
    test_apply_against_pinned()
    for note in SKIP_NOTES:
        print('SKIP: ' + note)
    print('PASS: %d XNU early log marker checks' % PASS_COUNT)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
