/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#define Y7FDT_ENABLE_V1 1
#include "../LiveFdtRamoops.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint8_t fake_ring[0x200000];

int main(void) {
  uint8_t sample[4096];
  for (size_t i = 0; i < sizeof(sample); i++) {
    sample[i] = (uint8_t)((i * 17U + (i >> 3)) & 0xFFU);
  }
  memset(fake_ring, 0, sizeof(fake_ring));
  /* Pre-seed valid DBGC header as BootShim does. */
  fake_ring[0] = 0x44; fake_ring[1] = 0x42; fake_ring[2] = 0x47; fake_ring[3] = 0x43;

  size_t comp_cap = sizeof(sample) + sizeof(sample) / 4U + 64U;
  uint8_t *comp = malloc(comp_cap);
  uint32_t *hash = malloc(4096U * sizeof(uint32_t));
  Y7FDT_RS_CTX *rs = malloc(sizeof(Y7FDT_RS_CTX));
  assert(comp && hash && rs);

  int copies = Y7FdtWriteDumpToRing(fake_ring, sample, sizeof(sample), 19200000ULL,
                                    comp, comp_cap, hash, rs);
  assert(copies == 3);
  uint32_t size = (uint32_t)fake_ring[8] | ((uint32_t)fake_ring[9] << 8) |
                  ((uint32_t)fake_ring[10] << 16) | ((uint32_t)fake_ring[11] << 24);
  assert(size > Y7FDT_BIN_HEADER_COPIES * Y7FDT_BIN_HEADER_BYTES + Y7FDT_BIN_FOOTER_COPIES * 8U);
  assert(memcmp(fake_ring + 12, "Y7FDTBIN", 8) == 0);

  memset(fake_ring, 0, sizeof(fake_ring));
  size_t v2_cap = sizeof(sample) + 65536U;
  uint8_t *v2_comp = malloc(v2_cap);
  Y7FDT_LZMA_WORK *lzma_w = malloc(sizeof(Y7FDT_LZMA_WORK));
  assert(v2_comp && lzma_w);
  int chosen_k = Y7FdtWriteDumpToRingV2(fake_ring, sample, sizeof(sample), 19200000ULL,
                                        v2_comp, v2_cap, lzma_w, rs, 1U);
  assert(chosen_k == 191);
  uint32_t v2_size = (uint32_t)fake_ring[8] | ((uint32_t)fake_ring[9] << 8) |
                     ((uint32_t)fake_ring[10] << 16) | ((uint32_t)fake_ring[11] << 24);
  assert(v2_size >= 0x048000U);
  assert(memcmp(fake_ring + 12, "Y7FDTBIN", 8) == 0);
  free(lzma_w); free(v2_comp);

  free(rs); free(hash); free(comp);
  puts("PASS: LiveFdtRamoops C encoder (SHA-256 + LZSS/LZMA1 + RS + Golay)");
  return 0;
}
