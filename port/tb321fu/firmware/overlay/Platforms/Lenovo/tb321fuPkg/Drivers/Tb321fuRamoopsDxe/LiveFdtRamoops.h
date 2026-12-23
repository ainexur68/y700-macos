#ifndef TB321FU_LIVE_FDT_RAMOOPS_H
#define TB321FU_LIVE_FDT_RAMOOPS_H

#include <stdint.h>
#include <stddef.h>

#define Y7FDT_BIN_HEADER_BYTES  64U
#define Y7FDT_BIN_HEADER_COPIES 16U
#define Y7FDT_BIN_FOOTER_COPIES 16U
#define Y7FDT_RS_N              255U
#define Y7FDT_RS_K              191U
#define Y7FDT_RS_PARITY         64U
#define Y7FDT_RING_BUDGET       0x1A0000U /* leave ~400 KiB free in 2 MiB DBGC */
#define Y7FDT_MAX_RING_BUDGET   0x1C0000U

static uint32_t
Y7FdtCrc32 (
  const uint8_t  *Data,
  size_t         Length
  )
{
  uint32_t  Crc = 0xFFFFFFFFU;
  for (size_t i = 0; i < Length; i++) {
    Crc ^= Data[i];
    for (int b = 0; b < 8; b++) {
      Crc = (Crc >> 1) ^ ((0U - (Crc & 1U)) & 0xEDB88320U);
    }
  }
  return Crc ^ 0xFFFFFFFFU;
}

static void
Y7FdtSha256 (
  const uint8_t  *Data,
  size_t         Length,
  uint8_t        Out[32]
  )
{
  static const uint32_t  K[64] = {
    0x428a2f98U, 0x71374491U, 0xb5c0fbcfU, 0xe9b5dba5U, 0x3956c25bU, 0x59f111f1U, 0x923f82a4U, 0xab1c5ed5U,
    0xd807aa98U, 0x12835b01U, 0x243185beU, 0x550c7dc3U, 0x72be5d74U, 0x80deb1feU, 0x9bdc06a7U, 0xc19bf174U,
    0xe49b69c1U, 0xefbe4786U, 0x0fc19dc6U, 0x240ca1ccU, 0x2de92c6fU, 0x4a7484aaU, 0x5cb0a9dcU, 0x76f988daU,
    0x983e5152U, 0xa831c66dU, 0xb00327c8U, 0xbf597fc7U, 0xc6e00bf3U, 0xd5a79147U, 0x06ca6351U, 0x14292967U,
    0x27b70a85U, 0x2e1b2138U, 0x4d2c6dfcU, 0x53380d13U, 0x650a7354U, 0x766a0abbU, 0x81c2c92eU, 0x92722c85U,
    0xa2bfe8a1U, 0xa81a664bU, 0xc24b8b70U, 0xc76c51a3U, 0xd192e819U, 0xd6990624U, 0xf40e3585U, 0x106aa070U,
    0x19a4c116U, 0x1e376c08U, 0x2748774cU, 0x34b0bcb5U, 0x391c0cb3U, 0x4ed8aa4aU, 0x5b9cca4fU, 0x682e6ff3U,
    0x748f82eeU, 0x78a5636fU, 0x84c87814U, 0x8cc70208U, 0x90befffaU, 0xa4506cebU, 0xbef9a3f7U, 0xc67178f2U
  };
  uint32_t  H[8] = {
    0x6a09e667U, 0xbb67ae85U, 0x3c6ef372U, 0xa54ff53aU,
    0x510e527fU, 0x9b05688cU, 0x1f83d9abU, 0x5be0cd19U
  };
  uint8_t   Block[64];
  size_t    Pos = 0;
  uint64_t  TotalBits = (uint64_t)Length * 8ULL;
  int       DonePad = 0;
  int       EmitLen = 0;

  while (!EmitLen) {
    size_t  i;
    for (i = 0; i < 64; i++) {
      Block[i] = 0;
    }
    if (Pos + 64 <= Length) {
      for (i = 0; i < 64; i++) {
        Block[i] = Data[Pos + i];
      }
      Pos += 64;
    } else {
      size_t  Rem = Length - Pos;
      if (!DonePad) {
        for (i = 0; i < Rem; i++) {
          Block[i] = Data[Pos + i];
        }
        Pos = Length;
        Block[Rem] = 0x80U;
        DonePad = 1;
        if (Rem <= 55) {
          for (i = 0; i < 8; i++) {
            Block[56 + i] = (uint8_t)(TotalBits >> ((7 - i) * 8));
          }
          EmitLen = 1;
        }
      } else {
        for (i = 0; i < 8; i++) {
          Block[56 + i] = (uint8_t)(TotalBits >> ((7 - i) * 8));
        }
        EmitLen = 1;
      }
    }

    uint32_t  W[64];
    for (int t = 0; t < 16; t++) {
      W[t] = ((uint32_t)Block[t * 4] << 24) |
             ((uint32_t)Block[t * 4 + 1] << 16) |
             ((uint32_t)Block[t * 4 + 2] << 8) |
             (uint32_t)Block[t * 4 + 3];
    }
    for (int t = 16; t < 64; t++) {
      uint32_t  s0 = ((W[t - 15] >> 7) | (W[t - 15] << 25)) ^
                     ((W[t - 15] >> 18) | (W[t - 15] << 14)) ^ (W[t - 15] >> 3);
      uint32_t  s1 = ((W[t - 2] >> 17) | (W[t - 2] << 15)) ^
                     ((W[t - 2] >> 19) | (W[t - 2] << 13)) ^ (W[t - 2] >> 10);
      W[t] = W[t - 16] + s0 + W[t - 7] + s1;
    }
    uint32_t  a = H[0], b = H[1], c = H[2], d = H[3];
    uint32_t  e = H[4], f = H[5], g = H[6], h = H[7];
    for (int t = 0; t < 64; t++) {
      uint32_t  S1 = ((e >> 6) | (e << 26)) ^ ((e >> 11) | (e << 21)) ^ ((e >> 25) | (e << 7));
      uint32_t  ch = (e & f) ^ ((~e) & g);
      uint32_t  temp1 = h + S1 + ch + K[t] + W[t];
      uint32_t  S0 = ((a >> 2) | (a << 30)) ^ ((a >> 13) | (a << 19)) ^ ((a >> 22) | (a << 10));
      uint32_t  maj = (a & b) ^ (a & c) ^ (b & c);
      uint32_t  temp2 = S0 + maj;
      h = g; g = f; f = e; e = d + temp1;
      d = c; c = b; b = a; a = temp1 + temp2;
    }
    H[0] += a; H[1] += b; H[2] += c; H[3] += d;
    H[4] += e; H[5] += f; H[6] += g; H[7] += h;
  }

  for (int i = 0; i < 8; i++) {
    Out[i * 4]     = (uint8_t)(H[i] >> 24);
    Out[i * 4 + 1] = (uint8_t)(H[i] >> 16);
    Out[i * 4 + 2] = (uint8_t)(H[i] >> 8);
    Out[i * 4 + 3] = (uint8_t)(H[i]);
  }
}

/*
 * Byte-aligned LZSS with 11-bit distance (1..2048) and 5-bit length (3..34).
 * Requires ScratchHead[4096] supplied by the caller.
 */
static size_t
Y7FdtLzssCompress (
  const uint8_t  *Src,
  size_t         Len,
  uint8_t        *Dst,
  size_t         DstCap,
  uint32_t       HashHead[4096]
  )
{
  for (size_t i = 0; i < 4096; i++) {
    HashHead[i] = 0xFFFFFFFFU;
  }
  size_t  Sp = 0;
  size_t  Dp = 0;
  while (Sp < Len) {
    if (Dp >= DstCap) {
      return 0;
    }
    size_t   FlagPos = Dp++;
    uint8_t  Flags = 0;
    for (int b = 0; b < 8 && Sp < Len; b++) {
      size_t  BestLen = 0;
      size_t  BestDist = 0;
      if (Sp + 3 <= Len) {
        uint32_t  h = (((uint32_t)Src[Sp] << 4) ^ ((uint32_t)Src[Sp + 1] << 2) ^ (uint32_t)Src[Sp + 2]) & 0xFFFU;
        uint32_t  p = HashHead[h];
        if (p != 0xFFFFFFFFU && p < Sp && (Sp - p) <= 2048U) {
          size_t  Cap = Len - Sp;
          if (Cap > 34U) {
            Cap = 34U;
          }
          size_t  Ml = 0;
          while (Ml < Cap && Src[p + Ml] == Src[Sp + Ml]) {
            Ml++;
          }
          if (Ml >= 3U) {
            BestLen = Ml;
            BestDist = Sp - p;
          }
        }
        HashHead[h] = (uint32_t)Sp;
      }
      if (BestLen >= 3U) {
        if (Dp + 2 > DstCap) {
          return 0;
        }
        Flags |= (uint8_t)(1U << b);
        uint16_t  Token = (uint16_t)(((BestDist - 1U) << 5) | ((BestLen - 3U) & 0x1FU));
        Dst[Dp++] = (uint8_t)(Token & 0xFFU);
        Dst[Dp++] = (uint8_t)(Token >> 8);
        for (size_t k = 1; k < BestLen; k++) {
          if (Sp + k + 3 <= Len) {
            uint32_t  h = (((uint32_t)Src[Sp + k] << 4) ^ ((uint32_t)Src[Sp + k + 1] << 2) ^ (uint32_t)Src[Sp + k + 2]) & 0xFFFU;
            HashHead[h] = (uint32_t)(Sp + k);
          }
        }
        Sp += BestLen;
      } else {
        if (Dp + 1 > DstCap) {
          return 0;
        }
        Dst[Dp++] = Src[Sp++];
      }
    }
    Dst[FlagPos] = Flags;
  }
  return Dp;
}

typedef struct {
  uint8_t  GfExp[512];
  uint8_t  GfLog[256];
  uint8_t  Gen[Y7FDT_RS_PARITY + 1];
} Y7FDT_RS_CTX;

static void
Y7FdtRsInit (
  Y7FDT_RS_CTX  *Ctx
  )
{
  uint16_t  x = 1;
  for (int i = 0; i < 255; i++) {
    Ctx->GfExp[i] = (uint8_t)x;
    Ctx->GfLog[x] = (uint8_t)i;
    x <<= 1;
    if (x & 0x100U) {
      x ^= 0x11dU;
    }
  }
  for (int i = 255; i < 512; i++) {
    Ctx->GfExp[i] = Ctx->GfExp[i - 255];
  }
  Ctx->GfLog[0] = 0;
  for (size_t i = 0; i <= Y7FDT_RS_PARITY; i++) {
    Ctx->Gen[i] = 0;
  }
  Ctx->Gen[0] = 1;
  for (int i = 0; i < (int)Y7FDT_RS_PARITY; i++) {
    uint8_t  Root = Ctx->GfExp[i];
    for (int j = i + 1; j > 0; j--) {
      if (Ctx->Gen[j - 1] != 0 && Root != 0) {
        Ctx->Gen[j] ^= Ctx->GfExp[Ctx->GfLog[Ctx->Gen[j - 1]] + Ctx->GfLog[Root]];
      }
    }
  }
}

static void
Y7FdtRsEncodeBlock (
  const Y7FDT_RS_CTX  *Ctx,
  const uint8_t       Msg[Y7FDT_RS_K],
  uint8_t             Out[Y7FDT_RS_N]
  )
{
  uint8_t  Rem[Y7FDT_RS_PARITY];
  for (size_t i = 0; i < Y7FDT_RS_K; i++) {
    Out[i] = Msg[i];
  }
  for (size_t i = 0; i < Y7FDT_RS_PARITY; i++) {
    Rem[i] = 0;
  }
  for (size_t i = 0; i < Y7FDT_RS_K; i++) {
    uint8_t  Fb = Msg[i] ^ Rem[0];
    for (size_t j = 0; j < Y7FDT_RS_PARITY - 1; j++) {
      Rem[j] = Rem[j + 1];
    }
    Rem[Y7FDT_RS_PARITY - 1] = 0;
    if (Fb != 0) {
      uint8_t  LogFb = Ctx->GfLog[Fb];
      for (size_t j = 0; j < Y7FDT_RS_PARITY; j++) {
        uint8_t  g = Ctx->Gen[j + 1];
        if (g != 0) {
          Rem[j] ^= Ctx->GfExp[LogFb + Ctx->GfLog[g]];
        }
      }
    }
  }
  for (size_t i = 0; i < Y7FDT_RS_PARITY; i++) {
    Out[Y7FDT_RS_K + i] = Rem[i];
  }
}

static void
Y7FdtBuildHeader (
  uint32_t       RawLen,
  uint32_t       CompLen,
  uint16_t       BlockCount,
  uint8_t        Copies,
  uint64_t       CntfrqEl0,
  const uint8_t  Sha256[32],
  uint8_t        Hdr[Y7FDT_BIN_HEADER_BYTES]
  )
{
  static const uint8_t  Magic[8] = { 'Y', '7', 'F', 'D', 'T', 'B', 'I', 'N' };
  for (size_t i = 0; i < 8; i++) {
    Hdr[i] = Magic[i];
  }
  Hdr[8]  = (uint8_t)(RawLen);
  Hdr[9]  = (uint8_t)(RawLen >> 8);
  Hdr[10] = (uint8_t)(RawLen >> 16);
  Hdr[11] = (uint8_t)(RawLen >> 24);
  Hdr[12] = (uint8_t)(CompLen);
  Hdr[13] = (uint8_t)(CompLen >> 8);
  Hdr[14] = (uint8_t)(CompLen >> 16);
  Hdr[15] = (uint8_t)(CompLen >> 24);
  Hdr[16] = (uint8_t)(BlockCount);
  Hdr[17] = (uint8_t)(BlockCount >> 8);
  Hdr[18] = Copies;
  Hdr[19] = 1U;
  for (int i = 0; i < 8; i++) {
    Hdr[20 + i] = (uint8_t)(CntfrqEl0 >> (i * 8));
  }
  for (int i = 0; i < 32; i++) {
    Hdr[28 + i] = Sha256[i];
  }
  uint32_t  Crc = Y7FdtCrc32 (Hdr, 60U);
  Hdr[60] = (uint8_t)(Crc);
  Hdr[61] = (uint8_t)(Crc >> 8);
  Hdr[62] = (uint8_t)(Crc >> 16);
  Hdr[63] = (uint8_t)(Crc >> 24);
}

static void
Y7FdtRingAppend (
  volatile uint8_t  *RingBase,
  const uint8_t     *Buf,
  size_t            Len
  )
{
  volatile uint32_t  *Hdr = (volatile uint32_t *)RingBase;
  volatile uint8_t   *Dst = RingBase + 12U;
  const uint32_t     Sig = 0x43474244U;
  const uint32_t     Cap = 0x200000U - 12U;
  uint32_t           Start;
  uint32_t           Size;

  if (Buf == NULL || Len == 0) {
    return;
  }
  if (Hdr[0] != Sig || Hdr[1] >= Cap || Hdr[2] > Cap) {
    Hdr[0] = Sig;
    Hdr[1] = 0;
    Hdr[2] = 0;
  }
  Start = Hdr[1];
  Size  = Hdr[2];
  for (size_t i = 0; i < Len; i++) {
    if (Size < Cap) {
      Dst[Size] = Buf[i];
      Size++;
    } else {
      Dst[Start] = Buf[i];
      Start = (Start + 1U) % Cap;
    }
  }
  Hdr[1] = Start;
  Hdr[2] = Size;
#if defined(__aarch64__)
  __asm__ volatile ("dsb sy" ::: "memory");
#endif
}

static int
Y7FdtWriteDumpToRing (
  volatile uint8_t  *RingBase,
  const uint8_t     *Fdt,
  size_t            FdtLen,
  uint64_t          CntfrqEl0,
  uint8_t           *CompBuf,
  size_t            CompCap,
  uint32_t          HashHead[4096],
  Y7FDT_RS_CTX      *RsCtx
  )
{
  static const uint8_t  EndMagic[8] = { 'Y', '7', 'F', 'D', 'T', 'E', 'N', 'D' };
  uint8_t               Sha[32];
  uint8_t               Hdr[Y7FDT_BIN_HEADER_BYTES];
  uint8_t               Msg[Y7FDT_RS_K];
  uint8_t               Blk[Y7FDT_RS_N];
  size_t                CompLen;
  size_t                BlockCount;
  size_t                CopyBytes;
  uint8_t               Copies;

  if (Fdt == NULL || FdtLen < 40U || CompBuf == NULL || RsCtx == NULL) {
    return -1;
  }
  CompLen = Y7FdtLzssCompress (Fdt, FdtLen, CompBuf, CompCap, HashHead);
  if (CompLen == 0) {
    return -2;
  }
  BlockCount = (CompLen + Y7FDT_RS_K - 1U) / Y7FDT_RS_K;
  if (BlockCount == 0 || BlockCount > 65535U) {
    return -3;
  }
  CopyBytes = BlockCount * Y7FDT_RS_N;
  if (3U * CopyBytes + 4096U <= Y7FDT_RING_BUDGET) {
    Copies = 3U;
  } else if (2U * CopyBytes + 4096U <= Y7FDT_MAX_RING_BUDGET) {
    Copies = 2U;
  } else if (CopyBytes + 4096U <= Y7FDT_MAX_RING_BUDGET) {
    Copies = 1U;
  } else {
    return -4;
  }

  Y7FdtSha256 (Fdt, FdtLen, Sha);
  Y7FdtRsInit (RsCtx);
  Y7FdtBuildHeader ((uint32_t)FdtLen, (uint32_t)CompLen, (uint16_t)BlockCount, Copies, CntfrqEl0, Sha, Hdr);

  for (uint32_t c = 0; c < Y7FDT_BIN_HEADER_COPIES; c++) {
    Y7FdtRingAppend (RingBase, Hdr, Y7FDT_BIN_HEADER_BYTES);
  }
  for (uint8_t copy = 0; copy < Copies; copy++) {
    for (size_t b = 0; b < BlockCount; b++) {
      size_t  Offset = b * Y7FDT_RS_K;
      size_t  Chunk = (Offset + Y7FDT_RS_K <= CompLen) ? Y7FDT_RS_K : (CompLen - Offset);
      for (size_t i = 0; i < Chunk; i++) {
        Msg[i] = CompBuf[Offset + i];
      }
      for (size_t i = Chunk; i < Y7FDT_RS_K; i++) {
        Msg[i] = 0;
      }
      Y7FdtRsEncodeBlock (RsCtx, Msg, Blk);
      Y7FdtRingAppend (RingBase, Blk, Y7FDT_RS_N);
    }
  }
  for (uint32_t f = 0; f < Y7FDT_BIN_FOOTER_COPIES; f++) {
    Y7FdtRingAppend (RingBase, EndMagic, 8U);
  }
  return (int)Copies;
}

#endif
