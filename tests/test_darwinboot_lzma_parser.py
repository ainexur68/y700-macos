#!/usr/bin/env python3
"""Host-side checks for the patched DarwinBoot kernel parser and LZMA wrapper.

The pinned DarwinBoot Test/test-kernel-parser.py harness stops compiling once
firmware/patches/0002-darwinboot-lzma-kernel.patch is applied (RETURN_STATUS,
EFIAPI, IN/OUT and the LZMA/allocator symbols are outside its preamble), so
the patched parser/LZMA path had no host coverage at all. This test is the
replacement: it extracts the patched IsLzmaKernel / ExpandLzmaKernel /
ParseKernel from a DarwinBoot checkout, compiles them with a complete
preamble and deterministic stubs for the EDK2 LZMA decompress library and the
pool allocator, and runs positive plus negative fixtures:

* LZMA probe: valid header, short input, wrong first byte, dictionary below
  0x8000 / above 0x40000000, NULL;
* ExpandLzmaKernel: success, GetInfo failure, zero/oversized destination,
  Decompress failure, scratch allocation failure (destination must be freed),
  allocation balance on every path;
* ParseKernel: the upstream-style Mach-O fixture (arm64/arm64e subtypes,
  malformed ranges, entry bounds) still passes with the LZMA code present.

Set TB321FU_DARWINBOOT_DIR to a DarwinBoot checkout with 0002 applied
(pinned DarwinBoot 5243c68e + the repo patch) to run; otherwise the test
skips cleanly. No device is opened (S0/S1).
"""
from __future__ import annotations

import ctypes
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KERNEL_LIMIT = 0x10000000  # SIZE_256MB, mirrors DarwinBoot.c

PASS_COUNT = 0
SKIP_NOTES: list[str] = []


def check(condition: bool, message: str) -> None:
    global PASS_COUNT
    if not condition:
        raise AssertionError(message)
    PASS_COUNT += 1


def load_source() -> str | None:
    driver_dir = os.environ.get('TB321FU_DARWINBOOT_DIR')
    if not driver_dir:
        SKIP_NOTES.append('TB321FU_DARWINBOOT_DIR not set; skipped patched DarwinBoot checks')
        return None
    source_path = Path(driver_dir) / 'DarwinBootPkg/Driver/DarwinBoot.c'
    if not source_path.is_file():
        SKIP_NOTES.append('DarwinBoot.c missing under TB321FU_DARWINBOOT_DIR; skipped')
        return None
    source = source_path.read_text(encoding='utf-8')
    if 'IsLzmaKernel' not in source or 'LzmaUefiDecompressGetInfo' not in source:
        SKIP_NOTES.append('DarwinBoot.c has no 0002 LZMA patch applied; skipped')
        return None
    return source


PREAMBLE = '''
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t UINT8; typedef uint16_t UINT16; typedef uint32_t UINT32;
typedef uint64_t UINT64; typedef size_t UINTN; typedef int BOOLEAN;
typedef void VOID;
typedef int EFI_STATUS; typedef UINT64 RETURN_STATUS;
#define STATIC static
#define CONST const
#define TRUE 1
#define FALSE 0
#define NULL ((void *)0)
#define EFIAPI
#define IN
#define OUT
#define EFI_SUCCESS 0
#define EFI_LOAD_ERROR 1
#define EFI_INVALID_PARAMETER 2
#define EFI_UNSUPPORTED 3
#define EFI_NO_MEDIA 4
#define EFI_BAD_BUFFER_SIZE 5
#define EFI_OUT_OF_RESOURCES 6
#define EFI_NOT_READY 7
#define EFI_COMPROMISED_DATA 8
#define RETURN_SUCCESS 0
#define RETURN_ERROR(s) ((RETURN_STATUS)(s) != RETURN_SUCCESS)
#define EFI_ERROR(s) ((s) != EFI_SUCCESS)
#define MAX_UINT64 UINT64_MAX
#define WINDOW_SIZE 0x10000000ULL
#define SIZE_256MB 0x10000000ULL
#define SIZE_2MB 0x200000ULL
#define KERNEL_LIMIT SIZE_256MB
#define EFI_PAGE_MASK 4095
#define MAX_SEGMENTS 64
#define MIN(a,b) ((a)<(b)?(a):(b))
#define MAX(a,b) ((a)>(b)?(a):(b))
#define ZeroMem(p,n) memset(p,0,n)
#define CopyMem(a,b,n) memcpy(a,b,n)
#define CompareMem(a,b,n) memcmp(a,b,n)
static UINT32 U32(const void *p) { UINT32 v; memcpy(&v,p,4); return v; }
static UINT64 U64(const void *p) { UINT64 v; memcpy(&v,p,8); return v; }

/* Deterministic stubs for the EDK2 LZMA decompress library and the pool. */
RETURN_STATUS g_info_status;
RETURN_STATUS g_dec_status;
UINT32 g_dest_size;
UINT32 g_scratch_size;
UINT8 g_payload[64 * 1024 * 1024];
UINTN g_payload_bytes;
int g_alloc_balance;
int g_fail_dest;
int g_fail_scratch;

STATIC VOID *AllocatePool(UINTN Size) {
    VOID *p;
    if (Size == 0) { return NULL; }
    p = malloc(Size);
    if (p != NULL) { g_alloc_balance++; }
    if (p != NULL && g_fail_dest) { free(p); g_alloc_balance--; return NULL; }
    if (p != NULL && g_fail_scratch && Size == (UINTN)g_scratch_size) {
        free(p);
        g_alloc_balance--;
        return NULL;
    }
    return p;
}
STATIC VOID FreePool(VOID *p) { if (p != NULL) { g_alloc_balance--; free(p); } }

RETURN_STATUS EFIAPI LzmaUefiDecompressGetInfo(
    IN CONST VOID *Source, IN UINT32 SourceSize,
    OUT UINT32 *DestinationSize, OUT UINT32 *ScratchSize) {
    (VOID)Source; (VOID)SourceSize;
    *DestinationSize = g_dest_size;
    *ScratchSize = g_scratch_size;
    return g_info_status;
}
RETURN_STATUS EFIAPI LzmaUefiDecompress(
    IN CONST VOID *Source, IN UINTN SourceSize,
    IN OUT VOID *Destination, IN OUT VOID *Scratch) {
    (VOID)Source; (VOID)SourceSize; (VOID)Scratch;
    if (RETURN_ERROR(g_dec_status)) { return g_dec_status; }
    if (Destination != NULL && g_payload_bytes != 0) {
        UINTN copy = g_payload_bytes < g_dest_size ? g_payload_bytes : g_dest_size;
        memcpy(Destination, g_payload, copy);
    }
    return g_dec_status;
}
'''


def build_driver(source: str, work: Path):
    types = source[source.index('typedef struct {'):
                   source.index('RETURN_STATUS EFIAPI LzmaUefiDecompressGetInfo')]
    lzma = source[source.index('RETURN_STATUS EFIAPI LzmaUefiDecompressGetInfo'):
                  source.index('STATIC EFI_HANDLE  mImage')]
    parser = source[source.index('STATIC\nEFI_STATUS\nParseKernelHeader'):
                    source.index('STATIC\nBOOLEAN\nAdtNode')]
    entry = '''
int is_lzma(const UINT8 *p, UINTN n) { return IsLzmaKernel(p, n) ? 1 : 0; }
EFI_STATUS expand(void *src, UINTN n, void **img, UINTN *size) {
    return ExpandLzmaKernel(src, n, img, size);
}
int check(const UINT8 *p, UINTN n) { KERNEL k; return ParseKernel(p, n, &k); }
int balance(void) { return g_alloc_balance; }
void release(void *p) { FreePool(p); }
void set_stub(int info, int dec, unsigned dest, unsigned scratch, int fail_dest, int fail_scratch) {
    g_info_status = (RETURN_STATUS)info;
    g_dec_status = (RETURN_STATUS)dec;
    g_dest_size = dest;
    g_scratch_size = scratch;
    g_fail_dest = fail_dest;
    g_fail_scratch = fail_scratch;
}
'''
    text = PREAMBLE + types + lzma + parser + entry
    (work / 'driver.c').write_text(text, encoding='utf-8')
    compiler = shutil.which('cc') or shutil.which('gcc') or shutil.which('clang')
    if compiler is None:
        raise SystemExit('no C compiler found for the DarwinBoot host checks')
    subprocess.run([compiler, '-Wall', '-Wextra', '-Werror', '-shared', '-fPIC',
                    str(work / 'driver.c'), '-o', str(work / 'driver.so')],
                   check=True)
    lib = ctypes.CDLL(str(work / 'driver.so'))
    lib.is_lzma.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    lib.is_lzma.restype = ctypes.c_int
    lib.expand.argtypes = [ctypes.c_void_p, ctypes.c_size_t,
                           ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_size_t)]
    lib.expand.restype = ctypes.c_int
    lib.check.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    lib.check.restype = ctypes.c_int
    lib.balance.restype = ctypes.c_int
    lib.set_stub.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint,
                             ctypes.c_uint, ctypes.c_int, ctypes.c_int]
    lib.set_stub(0, 0, 0x2000, 0x100, 0, 0)
    return lib


def main() -> int:
    source = load_source()
    if source is None:
        for note in SKIP_NOTES:
            print('SKIP: ' + note)
        return 0
    with tempfile.TemporaryDirectory(prefix='tb321fu-lzma-parser-') as tmp:
        work = Path(tmp)
        lib = build_driver(source, work)

        blob = bytearray(64)
        blob[0] = 0x5D
        struct.pack_into('<I', blob, 1, 0x01000000)  # 16 MiB dictionary
        check(lib.is_lzma(ctypes.create_string_buffer(bytes(blob), len(blob)), 64) == 1,
              'valid LZMA probe rejected')
        check(lib.is_lzma(None, 64) == 0, 'NULL probe must be rejected')
        check(lib.is_lzma(ctypes.create_string_buffer(bytes(blob[:20]), 20), 20) == 0,
              'short probe must be rejected')
        short = bytearray(blob)
        short[0] = 0x5C
        check(lib.is_lzma(ctypes.create_string_buffer(bytes(short), len(short)), len(short)) == 0,
              'wrong first byte must be rejected')
        for dictionary in (0x7FFF, 0x50000000):
            bad = bytearray(blob)
            struct.pack_into('<I', bad, 1, dictionary)
            check(lib.is_lzma(ctypes.create_string_buffer(bytes(bad), len(bad)), len(bad)) == 0,
                  'dictionary %#x must be rejected' % dictionary)

        image = ctypes.c_void_p()
        size = ctypes.c_size_t()
        src_buf = ctypes.create_string_buffer(bytes(blob), len(blob))

        # success: GetInfo + Decompress agree, allocation balance returns to 0
        check(lib.expand(src_buf, len(blob), ctypes.byref(image), ctypes.byref(size)) == 0,
              'valid LZMA wrapper failed')
        check(size.value == 0x2000 and image.value is not None, 'unexpected expand result')
        lib.release(image)
        check(lib.balance() == 0, 'allocation balance drifted on success path')

        def reset(info_status=0, dec_status=0, dest=0x2000, scratch=0x100,
                  fail_dest=0, fail_scratch=0):
            lib  # noqa: F821
            return (info_status, dec_status, dest, scratch, fail_dest, fail_scratch)

        # drive the stubs through the same CDLL globals
        def drive(info=0, dec=0, dest=0x2000, scratch=0x100,
                  fail_dest=0, fail_scratch=0):
            lib.set_stub(info, dec, dest, scratch, fail_dest, fail_scratch)

        drive(info=8)
        check(lib.expand(src_buf, len(blob), ctypes.byref(image), ctypes.byref(size)) == 8,
              'GetInfo failure must map to EFI_COMPROMISED_DATA')
        check(lib.balance() == 0, 'GetInfo failure must not leak')

        drive(dest=0)
        check(lib.expand(src_buf, len(blob), ctypes.byref(image), ctypes.byref(size)) == 5,
              'zero destination must map to EFI_BAD_BUFFER_SIZE')
        drive(dest=KERNEL_LIMIT + 1)
        check(lib.expand(src_buf, len(blob), ctypes.byref(image), ctypes.byref(size)) == 5,
              'oversized destination must map to EFI_BAD_BUFFER_SIZE')
        check(lib.balance() == 0, 'rejected destinations must not allocate')

        drive(dec=8)
        check(lib.expand(src_buf, len(blob), ctypes.byref(image), ctypes.byref(size)) == 8,
              'Decompress failure must map to EFI_COMPROMISED_DATA')
        check(lib.balance() == 0, 'Decompress failure must free destination and scratch')

        drive(scratch=0x1000, fail_scratch=1)
        check(lib.expand(src_buf, len(blob), ctypes.byref(image), ctypes.byref(size)) == 6,
              'scratch allocation failure must map to EFI_OUT_OF_RESOURCES')
        check(lib.balance() == 0, 'scratch failure must free destination')

        drive()
        # ParseKernel fixture (upstream-style) still passes with the LZMA code present
        base = 0xfffffff007004000
        segment = struct.pack('<II16sQQQQiiII', 0x19, 72, b'__TEXT', base, 4096, 0, 4096, 5, 5, 0, 0)
        thread = bytearray(288)
        struct.pack_into('<4I', thread, 0, 5, 288, 6, 68)
        struct.pack_into('<Q', thread, 272, base + 1024)
        macho = bytearray(4096)
        struct.pack_into('<8I', macho, 0, 0xfeedfacf, 0x100000c, 0, 2, 2, 360, 0, 0)
        macho[32:392] = segment + thread
        check(lib.check(ctypes.create_string_buffer(bytes(macho), len(macho)), len(macho)) == 0,
              'valid MH_EXECUTE fixture rejected')
        for offset, fmt, value in ((8, '<I', 3), (8, '<I', 1), (12, '<I', 12),
                                   (20, '<I', 4096), (32 + 48, '<Q', 4097),
                                   (32 + 72 + 272, '<Q', base + 4096)):
            bad = bytearray(macho)
            struct.pack_into(fmt, bad, offset, value)
            check(lib.check(ctypes.create_string_buffer(bytes(bad), len(bad)), len(bad)) != 0,
                  'malformed fixture at offset %d was accepted' % offset)
        check(lib.check(ctypes.create_string_buffer(bytes(macho[:31]), 31), 31) != 0,
              'truncated Mach-O was accepted')
        check(lib.balance() == 0, 'final allocation balance drifted')
    for note in SKIP_NOTES:
        print('SKIP: ' + note)
    print('PASS: %d patched DarwinBoot parser/LZMA checks' % PASS_COUNT)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
