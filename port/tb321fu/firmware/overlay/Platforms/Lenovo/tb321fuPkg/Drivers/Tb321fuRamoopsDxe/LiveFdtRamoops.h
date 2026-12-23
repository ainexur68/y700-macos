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
#ifdef Y7FDT_ENABLE_V1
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
#endif

typedef struct {
  uint8_t  GfExp[512];
  uint8_t  GfLog[256];
  uint8_t  Gen[Y7FDT_RS_PARITY + 1];
  uint8_t  MsgBuf[3][Y7FDT_RS_N];
  uint8_t  BlkBuf[3][Y7FDT_RS_N];
} Y7FDT_RS_CTX;

static void
Y7FdtRsInitParity (
  Y7FDT_RS_CTX  *Ctx,
  size_t        Parity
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
  for (size_t i = 0; i < Parity; i++) {
    uint8_t  Root = Ctx->GfExp[i];
    for (int j = (int)i + 1; j > 0; j--) {
      if (Ctx->Gen[j - 1] != 0 && Root != 0) {
        Ctx->Gen[j] ^= Ctx->GfExp[Ctx->GfLog[Ctx->Gen[j - 1]] + Ctx->GfLog[Root]];
      }
    }
  }
}

#ifdef Y7FDT_ENABLE_V1
static void
Y7FdtRsInit (
  Y7FDT_RS_CTX  *Ctx
  )
{
  Y7FdtRsInitParity (Ctx, Y7FDT_RS_PARITY);
}
#endif

static void
Y7FdtRsEncodeBlockParity (
  const Y7FDT_RS_CTX  *Ctx,
  const uint8_t       *Msg,
  size_t              RsK,
  size_t              Parity,
  uint8_t             Out[Y7FDT_RS_N]
  )
{
  uint8_t  Rem[Y7FDT_RS_PARITY];
  for (size_t i = 0; i < RsK; i++) {
    Out[i] = Msg[i];
  }
  for (size_t i = 0; i < Parity; i++) {
    Rem[i] = 0;
  }
  for (size_t i = 0; i < RsK; i++) {
    uint8_t  Fb = Msg[i] ^ Rem[0];
    for (size_t j = 0; j < Parity - 1U; j++) {
      Rem[j] = Rem[j + 1U];
    }
    Rem[Parity - 1U] = 0;
    if (Fb != 0) {
      uint8_t  LogFb = Ctx->GfLog[Fb];
      for (size_t j = 0; j < Parity; j++) {
        uint8_t  g = Ctx->Gen[j + 1U];
        if (g != 0) {
          Rem[j] ^= Ctx->GfExp[LogFb + Ctx->GfLog[g]];
        }
      }
    }
  }
  for (size_t i = 0; i < Parity; i++) {
    Out[RsK + i] = Rem[i];
  }
}

#ifdef Y7FDT_ENABLE_V1
static void
Y7FdtRsEncodeBlock (
  const Y7FDT_RS_CTX  *Ctx,
  const uint8_t       Msg[Y7FDT_RS_K],
  uint8_t             Out[Y7FDT_RS_N]
  )
{
  Y7FdtRsEncodeBlockParity (Ctx, Msg, Y7FDT_RS_K, Y7FDT_RS_PARITY, Out);
}
#endif

/* --- Y7FDTBIN v2: LZMA1 (lc=3, lp=0, pb=2) + Cyclic 3-RS + Golay[24,12,8] --- */

static uint32_t
Y7FdtGolay24Encode (
  uint16_t  Msg12
  )
{
  static const uint16_t  Rows[12] = {
    0x8ebU, 0x93eU, 0xa97U, 0xdc6U, 0x367U, 0x6cdU,
    0xd99U, 0x3daU, 0x7b4U, 0xf68U, 0x63bU, 0xc75U
  };
  uint32_t  Par = 0;
  for (int i = 0; i < 12; i++) {
    if ((Msg12 & (1U << i)) != 0U) {
      Par ^= Rows[i];
    }
  }
  return ((uint32_t)(Msg12 & 0xFFFU)) | (Par << 12);
}

typedef struct {
  uint8_t   *Out;
  size_t    OutPos;
  size_t    OutCap;
  uint64_t  Low;
  uint32_t  Range;
  uint8_t   Cache;
  uint64_t  CacheSize;
  int       Overflow;
} Y7FDT_LZMA_RC;

typedef struct {
  uint16_t  Choice;
  uint16_t  Choice2;
  uint16_t  Low[4][8];
  uint16_t  Mid[4][8];
  uint16_t  High[256];
} Y7FDT_LZMA_LEN;

#define Y7FDT_LZMA_HASH_BITS  18U
#define Y7FDT_LZMA_HASH_SIZE  (1U << Y7FDT_LZMA_HASH_BITS)
#define Y7FDT_LZMA_DICT_SIZE  0x100000U

typedef struct {
  uint16_t        IsMatch[12][4];
  uint16_t        IsRep[12];
  uint16_t        IsRepG0[12];
  uint16_t        IsRepG1[12];
  uint16_t        IsRepG2[12];
  uint16_t        IsRep0Long[12][4];
  uint16_t        PosSlot[4][64];
  uint16_t        PosEncoders[116];
  uint16_t        PosAlign[16];
  Y7FDT_LZMA_LEN  MatchLen;
  Y7FDT_LZMA_LEN  RepLen;
  uint16_t        LitProbs[8][0x300];
} Y7FDT_LZMA_PROBS;

typedef struct {
  Y7FDT_LZMA_PROBS  P;
  int32_t           Head[Y7FDT_LZMA_HASH_SIZE];
  int32_t           Prev[Y7FDT_LZMA_DICT_SIZE];
} Y7FDT_LZMA_WORK;

static void
Y7FdtLzmaRcShiftLow (
  Y7FDT_LZMA_RC  *Rc
  )
{
  uint32_t  LowHi = (uint32_t)(Rc->Low >> 32);
  if (((uint32_t)Rc->Low < 0xFF000000U) || (LowHi != 0U)) {
    uint8_t  Temp = Rc->Cache;
    do {
      if (Rc->OutPos >= Rc->OutCap) {
        Rc->Overflow = 1;
        return;
      }
      Rc->Out[Rc->OutPos++] = (uint8_t)(Temp + (uint8_t)LowHi);
      Temp = 0xFFU;
    } while (--Rc->CacheSize != 0U);
    Rc->Cache = (uint8_t)(((uint32_t)Rc->Low) >> 24);
  }
  Rc->CacheSize++;
  Rc->Low = (uint64_t)(((uint32_t)Rc->Low) << 8);
}

static void
Y7FdtLzmaRcBit (
  Y7FDT_LZMA_RC  *Rc,
  uint16_t       *Prob,
  uint32_t       Bit
  )
{
  uint32_t  NewBound = (Rc->Range >> 11) * (*Prob);
  if (Bit == 0U) {
    Rc->Range = NewBound;
    *Prob = (uint16_t)(*Prob + ((2048U - *Prob) >> 5));
  } else {
    Rc->Low += NewBound;
    Rc->Range -= NewBound;
    *Prob = (uint16_t)(*Prob - (*Prob >> 5));
  }
  if (Rc->Range < (1U << 24)) {
    Rc->Range <<= 8;
    Y7FdtLzmaRcShiftLow (Rc);
  }
}

static void
Y7FdtLzmaRcDirect (
  Y7FDT_LZMA_RC  *Rc,
  uint32_t       Val,
  int            NumBits
  )
{
  for (int i = NumBits - 1; i >= 0; i--) {
    Rc->Range >>= 1;
    if (((Val >> i) & 1U) != 0U) {
      Rc->Low += Rc->Range;
    }
    if (Rc->Range < (1U << 24)) {
      Rc->Range <<= 8;
      Y7FdtLzmaRcShiftLow (Rc);
    }
  }
}

static void
Y7FdtLzmaRcTree (
  Y7FDT_LZMA_RC  *Rc,
  uint16_t       *Probs,
  int            NumBits,
  uint32_t       Sym
  )
{
  uint32_t  m = 1U;
  for (int i = NumBits - 1; i >= 0; i--) {
    uint32_t  Bit = (Sym >> i) & 1U;
    Y7FdtLzmaRcBit (Rc, &Probs[m], Bit);
    m = (m << 1) | Bit;
  }
}

static void
Y7FdtLzmaRcTreeRev (
  Y7FDT_LZMA_RC  *Rc,
  uint16_t       *Probs,
  int            NumBits,
  uint32_t       Sym
  )
{
  uint32_t  m = 1U;
  for (int i = 0; i < NumBits; i++) {
    uint32_t  Bit = (Sym >> i) & 1U;
    Y7FdtLzmaRcBit (Rc, &Probs[m], Bit);
    m = (m << 1) | Bit;
  }
}

static void
Y7FdtLzmaLenEncode (
  Y7FDT_LZMA_RC   *Rc,
  Y7FDT_LZMA_LEN  *Le,
  uint32_t        Len,
  uint32_t        PosState
  )
{
  uint32_t  Sym = Len - 2U;
  if (Sym < 8U) {
    Y7FdtLzmaRcBit (Rc, &Le->Choice, 0U);
    Y7FdtLzmaRcTree (Rc, Le->Low[PosState], 3, Sym);
  } else {
    Y7FdtLzmaRcBit (Rc, &Le->Choice, 1U);
    if (Sym < 16U) {
      Y7FdtLzmaRcBit (Rc, &Le->Choice2, 0U);
      Y7FdtLzmaRcTree (Rc, Le->Mid[PosState], 3, Sym - 8U);
    } else {
      Y7FdtLzmaRcBit (Rc, &Le->Choice2, 1U);
      Y7FdtLzmaRcTree (Rc, Le->High, 8, Sym - 16U);
    }
  }
}

static uint32_t
Y7FdtLzmaPosSlot (
  uint32_t  Pos
  )
{
  if (Pos < 4U) {
    return Pos;
  }
  uint32_t  Bits = 1U;
  uint32_t  Tmp  = Pos >> 2;
  while (Tmp >= 2U) {
    Tmp >>= 1;
    Bits++;
  }
  return (Bits << 1) + ((Pos >> Bits) & 1U) + 2U;
}

static uint32_t
Y7FdtLzmaHash (
  const uint8_t  *Src,
  size_t         SrcLen,
  size_t         Pos
  )
{
  uint32_t  B3 = (Pos + 4U <= SrcLen) ? (uint32_t)Src[Pos + 3U] : 0U;
  return (((uint32_t)Src[Pos] * 2654435761U) ^
          ((uint32_t)Src[Pos + 1U] << 8) ^
          ((uint32_t)Src[Pos + 2U] << 16) ^
          (B3 * 2246822519U)) & (Y7FDT_LZMA_HASH_SIZE - 1U);
}

static void
Y7FdtLzmaInsertHash (
  const uint8_t    *Src,
  size_t           SrcLen,
  size_t           Pos,
  Y7FDT_LZMA_WORK  *W
  )
{
  if (Pos + 3U <= SrcLen) {
    uint32_t  H = Y7FdtLzmaHash (Src, SrcLen, Pos);
    W->Prev[Pos & (Y7FDT_LZMA_DICT_SIZE - 1U)] = W->Head[H];
    W->Head[H] = (int32_t)Pos;
  }
}

static void
Y7FdtLzmaFindMatch (
  const uint8_t    *Src,
  size_t           SrcLen,
  size_t           Pos,
  Y7FDT_LZMA_WORK  *W,
  uint32_t         *OutLen,
  uint32_t         *OutDist,
  int              Insert
  )
{
  *OutLen  = 0U;
  *OutDist = 0U;
  if (Pos + 3U > SrcLen) {
    return;
  }
  uint32_t  H    = Y7FdtLzmaHash (Src, SrcLen, Pos);
  int32_t   Cand = W->Head[H];
  if (Insert != 0) {
    W->Prev[Pos & (Y7FDT_LZMA_DICT_SIZE - 1U)] = Cand;
    W->Head[H] = (int32_t)Pos;
  }
  int     Chain = 512;
  size_t  MaxL  = SrcLen - Pos;
  if (MaxL > 273U) {
    MaxL = 273U;
  }
  uint32_t  BestL = 0U;
  while (Cand >= 0 && Chain-- > 0) {
    if ((size_t)Cand < Pos) {
      size_t  Dist = Pos - (size_t)Cand;
      if (Dist > Y7FDT_LZMA_DICT_SIZE) {
        break;
      }
      if (BestL < 3U || Src[(size_t)Cand + BestL] == Src[Pos + BestL]) {
        if (Src[(size_t)Cand] == Src[Pos] && Src[(size_t)Cand + 1U] == Src[Pos + 1U] && Src[(size_t)Cand + 2U] == Src[Pos + 2U]) {
          size_t  L = 3U;
          while (L < MaxL && Src[(size_t)Cand + L] == Src[Pos + L]) {
            L++;
          }
          if (L > BestL) {
            BestL    = (uint32_t)L;
            *OutLen  = BestL;
            *OutDist = (uint32_t)(Dist - 1U);
            if (BestL == MaxL) {
              break;
            }
          }
        }
      }
    }
    Cand = W->Prev[(size_t)Cand & (Y7FDT_LZMA_DICT_SIZE - 1U)];
  }
}

static size_t
Y7FdtLzma1Compress (
  const uint8_t    *Src,
  size_t           SrcLen,
  uint8_t          *Dst,
  size_t           DstCap,
  Y7FDT_LZMA_WORK  *W
  )
{
  if (Src == NULL || Dst == NULL || W == NULL || SrcLen == 0U || DstCap < 14U) {
    return 0U;
  }
  uint16_t  *Pr = (uint16_t *)&W->P;
  for (size_t i = 0; i < sizeof (W->P) / sizeof (uint16_t); i++) {
    Pr[i] = 1024U;
  }
  for (size_t i = 0; i < Y7FDT_LZMA_HASH_SIZE; i++) {
    W->Head[i] = -1;
  }

  Dst[0] = 0x5DU;
  Dst[1] = (uint8_t)(Y7FDT_LZMA_DICT_SIZE);
  Dst[2] = (uint8_t)(Y7FDT_LZMA_DICT_SIZE >> 8);
  Dst[3] = (uint8_t)(Y7FDT_LZMA_DICT_SIZE >> 16);
  Dst[4] = (uint8_t)(Y7FDT_LZMA_DICT_SIZE >> 24);
  for (int i = 0; i < 8; i++) {
    Dst[5 + i] = (uint8_t)(((uint64_t)SrcLen) >> (i * 8));
  }

  Y7FDT_LZMA_RC  Rc;
  Rc.Out       = Dst + 13U;
  Rc.OutPos    = 0U;
  Rc.OutCap    = DstCap - 13U;
  Rc.Low       = 0ULL;
  Rc.Range     = 0xFFFFFFFFU;
  Rc.Cache     = 0U;
  Rc.CacheSize = 1ULL;
  Rc.Overflow  = 0;

  uint32_t  State   = 0U;
  uint32_t  Reps[4] = { 0U, 0U, 0U, 0U };
  size_t    Pos     = 0U;

  while (Pos < SrcLen) {
    uint32_t  PosState   = (uint32_t)(Pos & 3U);
    uint8_t   PrevByte   = (Pos > 0U) ? Src[Pos - 1U] : 0U;
    uint32_t  BestRepIdx = 0U;
    uint32_t  BestRepLen = 0U;
    if (Pos > 0U) {
      for (uint32_t r = 0U; r < 4U; r++) {
        size_t  Dist = (size_t)Reps[r] + 1U;
        if (Dist <= Pos) {
          size_t  L    = 0U;
          size_t  MaxL = SrcLen - Pos;
          if (MaxL > 273U) {
            MaxL = 273U;
          }
          while (L < MaxL && Src[Pos - Dist + L] == Src[Pos + L]) {
            L++;
          }
          if (L >= 2U && L > BestRepLen) {
            BestRepLen = (uint32_t)L;
            BestRepIdx = r;
          }
        }
      }
    }

    uint32_t  BestLen  = 0U;
    uint32_t  BestDist = 0U;
    Y7FdtLzmaFindMatch (Src, SrcLen, Pos, W, &BestLen, &BestDist, 1);

    if (BestLen >= 3U && BestRepLen < BestLen && BestLen < 128U && Pos + 1U < SrcLen) {
      uint32_t  NextLen = 0U, NextDist = 0U;
      Y7FdtLzmaFindMatch (Src, SrcLen, Pos + 1U, W, &NextLen, &NextDist, 0);
      if (NextLen >= BestLen + 2U || (NextLen == BestLen + 1U && NextDist < (BestDist >> 3))) {
        BestLen = 0U;
      }
    }

    if (BestRepLen >= 2U && (BestRepLen >= BestLen || (BestRepLen + 1U >= BestLen && BestDist > 128U))) {
      Y7FdtLzmaRcBit (&Rc, &W->P.IsMatch[State][PosState], 1U);
      Y7FdtLzmaRcBit (&Rc, &W->P.IsRep[State], 1U);
      if (BestRepIdx == 0U) {
        Y7FdtLzmaRcBit (&Rc, &W->P.IsRepG0[State], 0U);
        Y7FdtLzmaRcBit (&Rc, &W->P.IsRep0Long[State][PosState], 1U);
      } else {
        Y7FdtLzmaRcBit (&Rc, &W->P.IsRepG0[State], 1U);
        if (BestRepIdx == 1U) {
          Y7FdtLzmaRcBit (&Rc, &W->P.IsRepG1[State], 0U);
          uint32_t  D = Reps[1]; Reps[1] = Reps[0]; Reps[0] = D;
        } else {
          Y7FdtLzmaRcBit (&Rc, &W->P.IsRepG1[State], 1U);
          if (BestRepIdx == 2U) {
            Y7FdtLzmaRcBit (&Rc, &W->P.IsRepG2[State], 0U);
            uint32_t  D = Reps[2]; Reps[2] = Reps[1]; Reps[1] = Reps[0]; Reps[0] = D;
          } else {
            Y7FdtLzmaRcBit (&Rc, &W->P.IsRepG2[State], 1U);
            uint32_t  D = Reps[3]; Reps[3] = Reps[2]; Reps[2] = Reps[1]; Reps[1] = Reps[0]; Reps[0] = D;
          }
        }
      }
      Y7FdtLzmaLenEncode (&Rc, &W->P.RepLen, BestRepLen, PosState);
      State = (State < 7U) ? 8U : 11U;
      for (uint32_t k = 1U; k < BestRepLen; k++) {
        Y7FdtLzmaInsertHash (Src, SrcLen, Pos + k, W);
      }
      Pos += BestRepLen;
    } else if (BestLen >= 3U) {
      Y7FdtLzmaRcBit (&Rc, &W->P.IsMatch[State][PosState], 1U);
      Y7FdtLzmaRcBit (&Rc, &W->P.IsRep[State], 0U);
      Y7FdtLzmaLenEncode (&Rc, &W->P.MatchLen, BestLen, PosState);
      uint32_t  LenState = (BestLen - 2U < 4U) ? (BestLen - 2U) : 3U;
      uint32_t  Slot     = Y7FdtLzmaPosSlot (BestDist);
      Y7FdtLzmaRcTree (&Rc, W->P.PosSlot[LenState], 6, Slot);
      if (Slot >= 4U) {
        int       FooterBits = (int)((Slot >> 1) - 1U);
        uint32_t  Base       = (2U | (Slot & 1U)) << FooterBits;
        uint32_t  Rem        = BestDist - Base;
        if (Slot < 14U) {
          Y7FdtLzmaRcTreeRev (&Rc, &W->P.PosEncoders[1U] + Base - Slot - 1U, FooterBits, Rem);
        } else {
          Y7FdtLzmaRcDirect (&Rc, Rem >> 4, FooterBits - 4);
          Y7FdtLzmaRcTreeRev (&Rc, W->P.PosAlign, 4, Rem & 0xFU);
        }
      }
      Reps[3] = Reps[2]; Reps[2] = Reps[1]; Reps[1] = Reps[0]; Reps[0] = BestDist;
      State = (State < 7U) ? 7U : 10U;
      for (uint32_t k = 1U; k < BestLen; k++) {
        Y7FdtLzmaInsertHash (Src, SrcLen, Pos + k, W);
      }
      Pos += BestLen;
    } else if (Pos > 0U && ((size_t)Reps[0] + 1U <= Pos) && Src[Pos] == Src[Pos - (size_t)Reps[0] - 1U]) {
      Y7FdtLzmaRcBit (&Rc, &W->P.IsMatch[State][PosState], 1U);
      Y7FdtLzmaRcBit (&Rc, &W->P.IsRep[State], 1U);
      Y7FdtLzmaRcBit (&Rc, &W->P.IsRepG0[State], 0U);
      Y7FdtLzmaRcBit (&Rc, &W->P.IsRep0Long[State][PosState], 0U);
      State = (State < 7U) ? 9U : 11U;
      Pos++;
    } else {
      uint8_t   Sym  = Src[Pos];
      uint16_t  *Sub = W->P.LitProbs[(PrevByte >> 5) & 7U];
      Y7FdtLzmaRcBit (&Rc, &W->P.IsMatch[State][PosState], 0U);
      if (State < 7U) {
        Y7FdtLzmaRcTree (&Rc, Sub, 8, Sym);
      } else {
        uint8_t   MatchByte = Src[Pos - (size_t)Reps[0] - 1U];
        uint32_t  Offset    = 0x100U;
        uint32_t  Idx       = 1U;
        for (int i = 7; i >= 0; i--) {
          uint32_t  MBit = (MatchByte >> i) & 1U;
          uint32_t  Bit  = (Sym >> i) & 1U;
          uint32_t  Ctx  = Offset + (MBit ? Offset : 0U) + Idx;
          Y7FdtLzmaRcBit (&Rc, &Sub[Ctx], Bit);
          Idx = (Idx << 1) | Bit;
          if (MBit != Bit) {
            Offset = 0U;
          }
        }
      }
      State = (State < 4U) ? 0U : ((State < 10U) ? (State - 3U) : (State - 6U));
      Pos++;
    }
  }
  for (int i = 0; i < 5; i++) {
    Y7FdtLzmaRcShiftLow (&Rc);
  }
  if (Rc.Overflow != 0) {
    return 0U;
  }
  return 13U + Rc.OutPos;
}

static void
Y7FdtBuildHeaderVer (
  uint32_t       RawLen,
  uint32_t       CompLen,
  uint16_t       BlockCount,
  uint8_t        Param,
  uint8_t        Version,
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
  Hdr[18] = Param;
  Hdr[19] = Version;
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

#ifdef Y7FDT_ENABLE_V1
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
  Y7FdtBuildHeaderVer (RawLen, CompLen, BlockCount, Copies, 1U, CntfrqEl0, Sha256, Hdr);
}
#endif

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

#ifdef Y7FDT_ENABLE_V1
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

static int
Y7FdtWriteDumpToRingV2 (
  volatile uint8_t  *RingBase,
  const uint8_t     *Fdt,
  size_t            FdtLen,
  uint64_t          CntfrqEl0,
  uint8_t           *CompBuf,
  size_t            CompCap,
  Y7FDT_LZMA_WORK   *LzmaWork,
  Y7FDT_RS_CTX      *RsCtx,
  size_t            ResetRingFirst
  )
{
  static const uint8_t  EndMagic[8]   = { 'Y', '7', 'F', 'D', 'T', 'E', 'N', 'D' };
  static const uint8_t  RsKCands[9]   = { 191U, 199U, 207U, 215U, 223U, 227U, 231U, 235U, 239U };
  const size_t          Budget        = 0x047C00U; /* keep payload under 293,888 B before 0x048000 pad */
  const size_t          MinRetainSize = 0x048000U; /* bit 18 + bit 15 proven intact on cold reset */
  uint8_t               Sha[32];
  uint8_t               Hdr[Y7FDT_BIN_HEADER_BYTES];
  uint8_t               PairBytes[6];
  size_t                CompLen;
  uint8_t               ChosenK    = 0U;
  size_t                GroupCount = 0U;

  if (RingBase == NULL || Fdt == NULL || FdtLen < 40U || CompBuf == NULL || LzmaWork == NULL || RsCtx == NULL) {
    return -1;
  }
  CompLen = Y7FdtLzma1Compress (Fdt, FdtLen, CompBuf, CompCap, LzmaWork);
  if (CompLen == 0U) {
    return -2;
  }
  for (size_t pass = 0U; pass < 2U && ChosenK == 0U; pass++) {
    size_t  CapBudget = (pass == 0U) ? Budget : 0x078000U;
    for (size_t idx = 0U; idx < sizeof (RsKCands); idx++) {
      uint8_t  K            = RsKCands[idx];
      size_t   GroupPayload = 3U * (size_t)K;
      size_t   Groups       = (CompLen + GroupPayload - 1U) / GroupPayload;
      size_t   TotalBytes   = (Y7FDT_BIN_HEADER_COPIES * Y7FDT_BIN_HEADER_BYTES) +
                              (Groups * Y7FDT_RS_N * 6U) +
                              (Y7FDT_BIN_FOOTER_COPIES * 8U);
      if (TotalBytes <= CapBudget && (Groups * 3U) <= 65535U) {
        ChosenK    = K;
        GroupCount = Groups;
        break;
      }
    }
  }
  if (ChosenK == 0U) {
    return -4;
  }

  Y7FdtSha256 (Fdt, FdtLen, Sha);
  Y7FdtRsInitParity (RsCtx, (size_t)(Y7FDT_RS_N - ChosenK));
  Y7FdtBuildHeaderVer (
    (uint32_t)FdtLen,
    (uint32_t)CompLen,
    (uint16_t)(GroupCount * 3U),
    ChosenK,
    2U,
    CntfrqEl0,
    Sha,
    Hdr
    );

  if (ResetRingFirst != 0U) {
    volatile uint32_t  *RingHdr = (volatile uint32_t *)RingBase;
    RingHdr[0] = 0x43474244U;
    RingHdr[1] = 0U;
    RingHdr[2] = 0U;
#if defined(__aarch64__)
    __asm__ volatile ("dsb sy" ::: "memory");
#endif
  }

  for (uint32_t c = 0U; c < Y7FDT_BIN_HEADER_COPIES; c++) {
    Y7FdtRingAppend (RingBase, Hdr, Y7FDT_BIN_HEADER_BYTES);
  }

  for (size_t g = 0U; g < GroupCount; g++) {
    for (size_t r = 0U; r < 3U; r++) {
      size_t  Offset = (g * 3U + r) * (size_t)ChosenK;
      for (size_t j = 0U; j < (size_t)ChosenK; j++) {
        RsCtx->MsgBuf[r][j] = (Offset + j < CompLen) ? CompBuf[Offset + j] : 0U;
      }
      Y7FdtRsEncodeBlockParity (RsCtx, RsCtx->MsgBuf[r], (size_t)ChosenK, (size_t)(Y7FDT_RS_N - ChosenK), RsCtx->BlkBuf[r]);
    }
    for (size_t i = 0U; i < Y7FDT_RS_N; i++) {
      size_t    S0 = i % 3U;
      size_t    S1 = (i + 1U) % 3U;
      size_t    S2 = (i + 2U) % 3U;
      uint8_t   A  = RsCtx->BlkBuf[S0][i];
      uint8_t   B  = RsCtx->BlkBuf[S1][i];
      uint8_t   C  = RsCtx->BlkBuf[S2][i];
      uint16_t  M0 = (uint16_t)((uint16_t)A | (((uint16_t)B & 0x0FU) << 8));
      uint16_t  M1 = (uint16_t)((((uint16_t)B >> 4) & 0x0FU) | ((uint16_t)C << 4));
      uint32_t  G0 = Y7FdtGolay24Encode (M0);
      uint32_t  G1 = Y7FdtGolay24Encode (M1);
      PairBytes[0] = (uint8_t)(G0);
      PairBytes[1] = (uint8_t)(G0 >> 8);
      PairBytes[2] = (uint8_t)(G0 >> 16);
      PairBytes[3] = (uint8_t)(G1);
      PairBytes[4] = (uint8_t)(G1 >> 8);
      PairBytes[5] = (uint8_t)(G1 >> 16);
      Y7FdtRingAppend (RingBase, PairBytes, sizeof (PairBytes));
    }
  }

  for (uint32_t f = 0U; f < Y7FDT_BIN_FOOTER_COPIES; f++) {
    Y7FdtRingAppend (RingBase, EndMagic, 8U);
  }

  if (ResetRingFirst != 0U) {
    volatile uint32_t  *RingHdr = (volatile uint32_t *)RingBase;
    uint8_t            Zeros[64];
    for (size_t z = 0U; z < sizeof (Zeros); z++) {
      Zeros[z] = 0U;
    }
    while ((size_t)RingHdr[2] < MinRetainSize) {
      size_t  Rem = MinRetainSize - (size_t)RingHdr[2];
      Y7FdtRingAppend (RingBase, Zeros, (Rem > sizeof (Zeros)) ? sizeof (Zeros) : Rem);
    }
  }
  return (int)ChosenK;
}

#endif
