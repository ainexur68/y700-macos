#!/usr/bin/env python3
"""Compile and exercise the UEFI RamoopsAppend producer from patch 0002."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "port/tb321fu/firmware/patches/0002-simplefb-tb321fu-diag.patch"
COMPILER = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")


def added_writer() -> str:
    patch = PATCH.read_text(encoding="utf-8")
    start = patch.index("+#define TB321FU_RAMOOPS_BASE")
    serial_pos = patch.index("SerialPortWrite (", start)
    end = patch.rfind("\n", start, serial_pos)
    lines = patch[start:end].splitlines()
    body = "\n".join(line[1:] for line in lines if line.startswith("+"))
    body = body.replace(
        "#define TB321FU_RAMOOPS_BASE  0xA2000000ULL",
        "#define TB321FU_RAMOOPS_BASE ((UINTN)fake_ring)",
    )
    body = body.replace(
        '__asm__ volatile ("dsb sy" ::: "memory");',
        "host_dsb();",
    )
    if "RamoopsAppend (" not in body or "host_dsb();" not in body:
        raise AssertionError("could not extract the DSB-protected UEFI RamoopsAppend")
    return body


PRELUDE = r"""
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define STATIC static
#define VOID void
#define UINT8 uint8_t
#define UINT32 uint32_t
#define UINTN size_t
#define IN
#define CONST const
_Alignas(16) static uint8_t fake_ring[0x400000];
static unsigned host_dsb_count;
static void host_dsb(void) { host_dsb_count++; }
"""


HARNESS = r"""
static uint32_t read32(unsigned offset) {
  return (uint32_t)fake_ring[offset] |
         ((uint32_t)fake_ring[offset + 1] << 8) |
         ((uint32_t)fake_ring[offset + 2] << 16) |
         ((uint32_t)fake_ring[offset + 3] << 24);
}

static void put32(unsigned offset, uint32_t value) {
  fake_ring[offset] = (uint8_t)value;
  fake_ring[offset + 1] = (uint8_t)(value >> 8);
  fake_ring[offset + 2] = (uint8_t)(value >> 16);
  fake_ring[offset + 3] = (uint8_t)(value >> 24);
}

static void ring_reset(uint32_t start, uint32_t size) {
  memset(fake_ring, 0, sizeof(fake_ring));
  put32(0, 0x43474244U);
  put32(4, start);
  put32(8, size);
}

int main(void) {
  const uint32_t capacity = 0x200000U - 12U;
  const uint8_t first[] = "BOOT";
  const uint8_t second[] = "-UEFI";
  const uint8_t wrap[] = "WXYZ";
  unsigned before;

  /* Fresh ring initializes the DBGC header and appends the first bytes. */
  memset(fake_ring, 0, sizeof(fake_ring));
  RamoopsAppend(first, sizeof(first) - 1);
  assert(read32(0) == 0x43474244U);
  assert(read32(4) == 0);
  assert(read32(8) == 4);
  assert(memcmp(fake_ring + 12, "BOOT", 4) == 0);
  assert(host_dsb_count == 1);

  /* Append preserves the existing UEFI tail and publishes the new size. */
  RamoopsAppend(second, sizeof(second) - 1);
  assert(read32(8) == 9);
  assert(memcmp(fake_ring + 12, "BOOT-UEFI", 9) == 0);
  assert(host_dsb_count == 2);

  /* Full ring wrap overwrites the oldest bytes and advances start. */
  ring_reset(5, capacity - 2);
  memset(fake_ring + 12, 0x5A, capacity);
  RamoopsAppend(wrap, sizeof(wrap) - 1);
  assert(read32(4) == 7);
  assert(read32(8) == capacity);
  assert(fake_ring[12 + capacity - 2] == 'W');
  assert(fake_ring[12 + capacity - 1] == 'X');
  assert(fake_ring[12 + 5] == 'Y');
  assert(fake_ring[12 + 6] == 'Z');
  assert(host_dsb_count == 3);

  /* Invalid signature resets the ring rather than trusting corrupt bounds. */
  memset(fake_ring, 0xA5, sizeof(fake_ring));
  RamoopsAppend((const UINT8 *)"R", 1);
  assert(read32(0) == 0x43474244U);
  assert(read32(4) == 0);
  assert(read32(8) == 1);
  assert(fake_ring[12] == 'R');
  assert(host_dsb_count == 4);

  /* Invalid start/size also resets and remains bounded. */
  ring_reset(capacity, capacity + 1);
  RamoopsAppend((const UINT8 *)"S", 1);
  assert(read32(4) == 0);
  assert(read32(8) == 1);
  assert(fake_ring[12] == 'S');
  assert(host_dsb_count == 5);

  /* Null/empty writes are no-ops and do not issue a barrier. */
  before = host_dsb_count;
  RamoopsAppend(NULL, 1);
  RamoopsAppend((const UINT8 *)"X", 0);
  assert(host_dsb_count == before);
  assert(read32(8) == 1);

  puts("UEFI RamoopsAppend host tests: PASS");
  return 0;
}
"""


def main() -> int:
    if COMPILER is None:
        print("SKIP: no C compiler available")
        return 0
    source = PRELUDE + added_writer() + HARNESS
    with tempfile.TemporaryDirectory(prefix="tb321fu-ramoops-writer-") as directory:
        root = Path(directory)
        c_file = root / "ramoops_writer.c"
        binary = root / "ramoops_writer"
        c_file.write_text(source, encoding="utf-8")
        compile_result = subprocess.run(
            [COMPILER, "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
             "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
             str(c_file), "-o", str(binary)],
            capture_output=True, text=True,
        )
        if compile_result.returncode:
            raise RuntimeError(compile_result.stdout + compile_result.stderr)
        run_result = subprocess.run([str(binary)], capture_output=True, text=True)
        if run_result.returncode:
            raise RuntimeError(run_result.stdout + run_result.stderr)
        print(run_result.stdout, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
