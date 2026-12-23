/** @file
  OneSend QR exporter for the TB321FU ramoops console snapshot.

  Captures the ramoops console zone (0xAC340000 + 0x40000) into a BootServices
  pool before BDS, then publishes two UniXNU Tools plugins that transmit the
  retained log as a sequence of OneSend QR frames. This replaces the previous
  on-screen paged text viewer: the QR form lets the log be scanned off the panel
  with OneSend and sent to a host for analysis.

  Data source is the ramoops snapshot, NOT the Advanced Logger buffer, so this
  driver does not need gAdvancedLoggerProtocolGuid and does not change the
  firmware DebugLib/FrameBuffer chain.

  SPDX-License-Identifier: BSD-2-Clause-Patent
**/
#include <Uefi.h>
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/DebugLib.h>
#include <Library/FdtLib.h>
#include <Library/HobLib.h>
#include <Library/MemoryAllocationLib.h>
#include <Library/PcdLib.h>
#include <Library/PrintLib.h>
#include <Library/QrEncoderLib.h>
#include <Library/UefiBootServicesTableLib.h>
#include <Library/UefiLib.h>
#include <Library/UefiRuntimeServicesTableLib.h>
#include <Protocol/SimpleTextIn.h>
#include <Protocol/UniXNUMenuPlugin.h>
#include "Ramoops.h"
#include "LiveFdtRamoops.h"

#define RAMOOPS_CONSOLE_BASE  0xAC340000U

/* OneSend wire format (identical to UniXNU AdvancedLogDxe). */
#define ONESEND_BLOCK_LENGTH   720
#define ONESEND_HEADER_LENGTH  28
#define ONESEND_CRC_LENGTH     4
#define ONESEND_FRAME_LENGTH   (ONESEND_HEADER_LENGTH + ONESEND_BLOCK_LENGTH + ONESEND_CRC_LENGTH)
#define NO_LOG_STALL_MS        3000

#define SPEED_BAR_GAP          24
#define SPEED_BAR_MAX_HEIGHT   40
#define SPEED_BAR_SEGMENTS     5
#define SPEED_GEAR_COUNT       5
#define SPEED_GEAR_INITIAL     2

STATIC UNIXNU_MENU_PLUGIN_PROTOCOL  mPluginFdt;
STATIC UINT8  *mSnapshot;
STATIC UINT8  *mLiveFdtSnapshot;
STATIC UINTN  mLiveFdtSize;
#define MAX_LIVE_FDT_BYTES  (64U * 1024U * 1024U)
STATIC EFI_GRAPHICS_OUTPUT_BLT_PIXEL  mBackground = { 0x0F, 0x0C, 0x0B, 0 };
STATIC CONST EFI_GRAPHICS_OUTPUT_BLT_PIXEL  mSpeedColors[SPEED_BAR_SEGMENTS] = {
  { 0xFF, 0xFF, 0xFF, 0 }, { 0xFF, 0x8C, 0x1F, 0 }, { 0x5E, 0xC5, 0x22, 0 },
  { 0x0A, 0xD6, 0xFF, 0 }, { 0x30, 0x3B, 0xFF, 0 }
};
STATIC CONST UINTN  mGearIntervals[SPEED_GEAR_COUNT] = { 5000, 2000, 1000, 500, 250 };

STATIC
VOID
Fill (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL  *Gop,
  IN UINT32                        X,
  IN UINT32                        Y,
  IN UINT32                        Width,
  IN UINT32                        Height,
  IN EFI_GRAPHICS_OUTPUT_BLT_PIXEL Color
  )
{
  Gop->Blt (Gop, &Color, EfiBltVideoFill, 0, 0, X, Y, Width, Height, 0);
}

STATIC
VOID
FillBuffer (
  IN EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Buffer,
  IN UINTN                          Count,
  IN EFI_GRAPHICS_OUTPUT_BLT_PIXEL  Color
  )
{
  UINTN  Index;
  for (Index = 0; Index < Count; Index++) {
    Buffer[Index] = Color;
  }
}

STATIC
VOID
DrawSpeedBar (
  IN EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Buffer,
  IN UINTN                          Stride,
  IN UINT32                         Height,
  IN UINT32                         X,
  IN UINT32                         Width,
  IN UINT32                         Baseline,
  IN UINTN                          Level
  )
{
  UINT32                          SegmentWidth;
  UINT32                          Rem;
  UINT32                          SegmentX;
  UINT32                          SegmentHeight;
  UINT32                          Top;
  UINT32                          Row;
  UINT32                          Col;
  UINTN                           Segment;
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL   Color;

  if ((Baseline > Height) || (SPEED_BAR_MAX_HEIGHT > Baseline)) {
    return;
  }
  SegmentWidth = Width / SPEED_BAR_SEGMENTS;
  if (SegmentWidth == 0) {
    return;
  }
  if (Level > SPEED_BAR_SEGMENTS) {
    Level = SPEED_BAR_SEGMENTS;
  }
  if (Level == 0) {
    return;
  }
  Rem      = Width % SPEED_BAR_SEGMENTS;
  SegmentX = X;
  for (Segment = 0; Segment < SPEED_BAR_SEGMENTS; Segment++) {
    SegmentWidth  = Width / SPEED_BAR_SEGMENTS;
    if (Segment < Rem) {
      SegmentWidth++;
    }
    SegmentHeight = SPEED_BAR_MAX_HEIGHT * (Segment + 1) / SPEED_BAR_SEGMENTS;
    Top           = Baseline - SegmentHeight;
    if ((Segment + 1) > Level) {
      SegmentX += SegmentWidth;
      continue;
    }
    Color = mSpeedColors[Segment];
    for (Row = 0; Row < SegmentHeight; Row++) {
      for (Col = 0; Col < SegmentWidth; Col++) {
        Buffer[(Top + Row) * Stride + SegmentX + Col] = Color;
      }
    }
    SegmentX += SegmentWidth;
  }
}

STATIC
UINT32
Crc32 (
  IN CONST UINT8  *Data,
  IN UINTN        Length
  )
{
  UINT32  Crc;
  UINTN   Index;
  UINTN   Bit;
  Crc = 0xFFFFFFFFu;
  for (Index = 0; Index < Length; Index++) {
    Crc ^= Data[Index];
    for (Bit = 0; Bit < 8; Bit++) {
      Crc = (Crc >> 1) ^ ((0u - (Crc & 1u)) & 0xEDB88320u);
    }
  }
  return Crc ^ 0xFFFFFFFFu;
}

STATIC VOID PutLe16 (OUT UINT8 *Dest, IN UINT16 Value) {
  Dest[0] = (UINT8)Value; Dest[1] = (UINT8)(Value >> 8);
}
STATIC VOID PutLe32 (OUT UINT8 *Dest, IN UINT32 Value) {
  Dest[0] = (UINT8)Value; Dest[1] = (UINT8)(Value >> 8);
  Dest[2] = (UINT8)(Value >> 16); Dest[3] = (UINT8)(Value >> 24);
}

STATIC
UINT8 *
BuildEnvelope (
  IN  CONST UINT8  *Log,
  IN  UINTN        LogLen,
  OUT UINTN        *EnvelopeLen
  )
{
  CONST CHAR8         *Model;
  EFI_TIME            Time;
  CHAR8               FileName[96];
  STATIC CONST CHAR8  Mime[] = "text/plain";
  UINTN               NameLen, MimeLen, Total, DataStart;
  UINT32              Checksum;
  UINT8               *Envelope;

  Model = (CONST CHAR8 *)FixedPcdGetPtr (PcdUniXNUDeviceModel);
  ZeroMem (&Time, sizeof (Time));
  gRT->GetTime (&Time, NULL);
  AsciiSPrint (FileName, sizeof (FileName),
               "%a-%04u%02u%02u-%02u%02u%02u.log", Model,
               (UINT32)Time.Year, (UINT32)Time.Month, (UINT32)Time.Day,
               (UINT32)Time.Hour, (UINT32)Time.Minute, (UINT32)Time.Second);
  NameLen = AsciiStrLen (FileName);
  MimeLen = sizeof (Mime) - 1;
  Total   = 26 + NameLen + MimeLen + LogLen;
  Envelope = AllocatePool (Total);
  if (Envelope == NULL) {
    return NULL;
  }
  Checksum = Crc32 (Log, LogLen);
  Envelope[0] = 'L'; Envelope[1] = 'M'; Envelope[2] = 'S'; Envelope[3] = '1';
  Envelope[4] = 2; Envelope[5] = 0;
  PutLe16 (Envelope + 6, (UINT16)NameLen);
  PutLe16 (Envelope + 8, (UINT16)MimeLen);
  PutLe32 (Envelope + 10, (UINT32)LogLen);
  PutLe32 (Envelope + 14, Checksum);
  PutLe32 (Envelope + 18, (UINT32)LogLen);
  PutLe32 (Envelope + 22, Checksum);
  CopyMem (Envelope + 26, FileName, NameLen);
  DataStart = 26 + NameLen;
  CopyMem (Envelope + DataStart, Mime, MimeLen);
  DataStart += MimeLen;
  CopyMem (Envelope + DataStart, Log, LogLen);
  *EnvelopeLen = Total;
  return Envelope;
}

STATIC
VOID
BuildFrame (
  IN  CONST UINT8  *Payload,
  IN  UINTN        PayloadLen,
  IN  UINTN        BlockIndex,
  IN  UINT32       SessionId,
  IN  UINT32       PayloadChecksum,
  OUT UINT8        *Frame
  )
{
  UINTN   BlockCount, Offset, ChunkLen;
  UINT32  Sequence, Checksum;
  BlockCount = (PayloadLen + ONESEND_BLOCK_LENGTH - 1) / ONESEND_BLOCK_LENGTH;
  Sequence   = (UINT32)(BlockIndex + BlockIndex / 4);
  ZeroMem (Frame, ONESEND_FRAME_LENGTH);
  Frame[0] = 'O'; Frame[1] = 'S'; Frame[2] = 2; Frame[3] = 0;
  PutLe32 (Frame + 4, SessionId);
  PutLe32 (Frame + 8, Sequence);
  PutLe32 (Frame + 12, (UINT32)BlockCount);
  PutLe16 (Frame + 16, ONESEND_BLOCK_LENGTH);
  PutLe16 (Frame + 18, 0);
  PutLe32 (Frame + 20, (UINT32)PayloadLen);
  PutLe32 (Frame + 24, PayloadChecksum);
  Offset   = BlockIndex * ONESEND_BLOCK_LENGTH;
  ChunkLen = MIN ((UINTN)ONESEND_BLOCK_LENGTH, PayloadLen - Offset);
  CopyMem (Frame + ONESEND_HEADER_LENGTH, Payload + Offset, ChunkLen);
  Checksum = Crc32 (Frame, ONESEND_HEADER_LENGTH + ONESEND_BLOCK_LENGTH);
  PutLe32 (Frame + ONESEND_HEADER_LENGTH + ONESEND_BLOCK_LENGTH, Checksum);
}

STATIC
EFI_STATUS
DrawPage (
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL   *Gop,
  IN CONST UNIXNU_PLUGIN_RECT       *Content,
  IN EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *BackBuffer,
  IN CONST UINT8                    *Payload,
  IN UINTN                          PayloadLen,
  IN UINTN                          Page,
  IN UINTN                          PageCount,
  IN UINT32                         SessionId,
  IN UINT32                         PayloadChecksum,
  IN UINTN                          SpeedLevel,
  IN UNIXNU_MENU_PLUGIN_PROTOCOL    *This,
  IN UNIXNU_MENU_PLUGIN_DRAW_STATUS DrawStatus
  )
{
  EFI_STATUS                     Status;
  UINT8                          Frame[ONESEND_FRAME_LENGTH];
  CHAR16                         StatusLine[64];
  INTN                           RegionSize;
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Bitmap;
  UINTN                          Row, Stride;
  UINT32                         X, Y, Baseline;

  Stride = Content->Width;
  FillBuffer (BackBuffer, (UINTN)Content->Width * Content->Height, mBackground);
  if (Payload != NULL) {
    BuildFrame (Payload, PayloadLen, Page, SessionId, PayloadChecksum, Frame);
    RegionSize = (INTN)MIN (Content->Width, Content->Height);
    if (RegionSize > 1200) {
      RegionSize = 1200;
    }
    RegionSize -= RegionSize / 8;
    Bitmap = NULL;
    Status = QrEncodeData (QrAutoVersion, QrECLevel_L, QrByteMode, 0,
                           Frame, ONESEND_FRAME_LENGTH, RegionSize, &Bitmap);
    if (EFI_ERROR (Status) || (Bitmap == NULL)) {
      return Status;
    }
    X = (Content->Width > (UINT32)RegionSize) ? (Content->Width - (UINT32)RegionSize) / 2 : 0;
    Y = (Content->Height > (UINT32)RegionSize) ? (Content->Height - (UINT32)RegionSize) / 2 : 0;
    for (Row = 0; Row < (UINTN)RegionSize; Row++) {
      CopyMem (BackBuffer + (Y + Row) * Stride + X,
               Bitmap + Row * (UINTN)RegionSize,
               (UINTN)RegionSize * sizeof (*Bitmap));
    }
    FreePool (Bitmap);
    Baseline = Y + (UINT32)RegionSize + SPEED_BAR_GAP + SPEED_BAR_MAX_HEIGHT;
    if (Baseline > Content->Height) {
      Baseline = Content->Height;
    }
    DrawSpeedBar (BackBuffer, Stride, Content->Height, X, (UINT32)RegionSize, Baseline, SpeedLevel);
    if (This == &mPluginFdt) {
      UnicodeSPrint (StatusLine, sizeof (StatusLine),
                     L"Live FDT QR  %u/%u  left %u  (vol +/- speed)",
                     (UINT32)(Page + 1), (UINT32)PageCount, (UINT32)(PageCount - Page - 1));
    } else {
      UnicodeSPrint (StatusLine, sizeof (StatusLine),
                     L"XNU log QR  %u/%u  left %u  (vol +/- speed)",
                     (UINT32)(Page + 1), (UINT32)PageCount, (UINT32)(PageCount - Page - 1));
    }
    if (DrawStatus != NULL) {
      DrawStatus (This, 0, StatusLine);
    }
  }
  Gop->Blt (Gop, BackBuffer, EfiBltBufferToVideo, 0, 0,
            Content->X, Content->Y, Content->Width, Content->Height, 0);
  return EFI_SUCCESS;
}

/*
 * Extract the retained ramoops console as plain ASCII text in logical order.
 * TrParse validates the header; TrByte walks data[start:size]+data[0:start].
 * Control bytes are mapped to '.' so the transferred .log stays readable.
 */
STATIC
CHAR8 *
CollectLog (
  IN  UINT32  Ecc,
  OUT UINTN   *LogLen
  )
{
  TR_VIEW  View;
  CHAR8    *Log;
  UINT32    Index;
  UINT8     C;

  *LogLen = 0;
  if (mSnapshot == NULL || !TrParse (mSnapshot, TR_ZONE_BYTES, Ecc, &View)) {
    return NULL;
  }
  if (View.Size == 0) {
    return NULL;
  }
  Log = AllocatePool ((UINTN)View.Size + 1);
  if (Log == NULL) {
    return NULL;
  }
  for (Index = 0; Index < View.Size; Index++) {
    C = TrByte (mSnapshot, &View, Index);
    if (C == '\r') {
      continue;
    }
    Log[*LogLen] = (C >= 32 && C <= 126) ? (CHAR8)C : (C == '\n' ? '\n' : '.');
    (*LogLen)++;
  }
  Log[*LogLen] = '\0';
  return Log;
}

STATIC UNIXNU_MENU_PLUGIN_PROTOCOL  mPlugin0;
STATIC UNIXNU_MENU_PLUGIN_PROTOCOL  mPlugin16;

STATIC
EFI_STATUS
EFIAPI
SendLog (
  IN UNIXNU_MENU_PLUGIN_PROTOCOL    *This,
  IN EFI_GRAPHICS_OUTPUT_PROTOCOL   *Gop,
  IN CONST UNIXNU_PLUGIN_RECT       *Content,
  IN UNIXNU_MENU_PLUGIN_DRAW_STATUS DrawStatus
  )
{
  EFI_STATUS                     Status;
  EFI_EVENT                      Timer, Events[2];
  UINTN                          EventCount, Signaled;
  EFI_INPUT_KEY                  Key;
  CHAR8                          *Log;
  UINTN                          LogLen;
  UINT8                          *Payload;
  UINTN                          PayloadLen, Page, PageCount, Gear;
  UINT32                         SessionId, PayloadChecksum;
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *BackBuffer;
  UINT32                         Ecc;
  CHAR16                         Footer[96];

  /* The two plugin instances select the ECC layout; see mPlugin0/mPlugin16. */
  Ecc = (This == &mPlugin16) ? 16 : 0;
  if ((Gop == NULL) || (Content == NULL) || (Content->Width == 0) || (Content->Height == 0)) {
    return EFI_INVALID_PARAMETER;
  }

  if (This == &mPluginFdt) {
    if ((mLiveFdtSnapshot == NULL) || (mLiveFdtSize == 0)) {
      Fill (Gop, Content->X, Content->Y, Content->Width, Content->Height, mBackground);
      UnicodeSPrint (Footer, sizeof (Footer), L"Live FDT unavailable; x0 HOB or snapshot validation failed.");
      if (DrawStatus != NULL) {
        DrawStatus (This, 0, Footer);
      }
      gBS->Stall (NO_LOG_STALL_MS * 1000);
      return EFI_NOT_FOUND;
    }
    Payload = AllocatePool (mLiveFdtSize);
    if (Payload == NULL) {
      return EFI_OUT_OF_RESOURCES;
    }
    CopyMem (Payload, mLiveFdtSnapshot, mLiveFdtSize);
    PayloadLen = mLiveFdtSize;
  } else {
    Log = CollectLog (Ecc, &LogLen);
    if (LogLen == 0) {
      Fill (Gop, Content->X, Content->Y, Content->Width, Content->Height, mBackground);
      UnicodeSPrint (Footer, sizeof (Footer),
                     L"XNU log (ECC %u): no valid console / empty. sig/start/size unchanged.", Ecc);
      if (DrawStatus != NULL) {
        DrawStatus (This, 0, Footer);
      }
      gBS->Stall (NO_LOG_STALL_MS * 1000);
      if (Log != NULL) {
        FreePool (Log);
      }
      return EFI_NOT_FOUND;
    }

    Payload = BuildEnvelope ((CONST UINT8 *)Log, LogLen, &PayloadLen);
    FreePool (Log);
    if (Payload == NULL) {
      return EFI_OUT_OF_RESOURCES;
    }
  }

  PageCount       = (PayloadLen + ONESEND_BLOCK_LENGTH - 1) / ONESEND_BLOCK_LENGTH;
  PayloadChecksum = Crc32 (Payload, PayloadLen);
  SessionId       = 0x9E3779B9u ^ (UINT32)(UINTN)Gop ^ (UINT32)PayloadLen ^ (Ecc << 16);
  if (SessionId == 0) {
    SessionId = 1;
  }
  Page = 0;
  BackBuffer = AllocatePool ((UINTN)Content->Width * Content->Height * sizeof (*BackBuffer));
  if (BackBuffer == NULL) {
    FreePool (Payload);
    return EFI_OUT_OF_RESOURCES;
  }
  Status = gBS->CreateEvent (EVT_TIMER, TPL_CALLBACK, NULL, NULL, &Timer);
  if (EFI_ERROR (Status)) {
    FreePool (BackBuffer);
    FreePool (Payload);
    return Status;
  }
  Gear = SPEED_GEAR_INITIAL;
  gBS->SetTimer (Timer, TimerPeriodic, EFI_TIMER_PERIOD_MILLISECONDS (mGearIntervals[Gear]));
  EventCount = 0;
  Events[EventCount++] = Timer;
  if (gST->ConIn != NULL) {
    Events[EventCount++] = gST->ConIn->WaitForKey;
  }
  DrawPage (Gop, Content, BackBuffer, Payload, PayloadLen, Page, PageCount,
            SessionId, PayloadChecksum, Gear + 1, This, DrawStatus);
  for ( ; ;) {
    Status = gBS->WaitForEvent (EventCount, Events, &Signaled);
    if (EFI_ERROR (Status)) {
      break;
    }
    if (Signaled == 0) {
      Page = (Page + 1) % PageCount;
      DrawPage (Gop, Content, BackBuffer, Payload, PayloadLen, Page, PageCount,
                SessionId, PayloadChecksum, Gear + 1, This, DrawStatus);
      continue;
    }
    if (gST->ConIn == NULL) {
      continue;
    }
    if (EFI_ERROR (gST->ConIn->ReadKeyStroke (gST->ConIn, &Key))) {
      continue;
    }
    if ((Key.UnicodeChar == CHAR_CARRIAGE_RETURN) ||
        (Key.UnicodeChar == CHAR_LINEFEED) || (Key.ScanCode == SCAN_ESC)) {
      break;
    }
    if ((Key.ScanCode == SCAN_UP) || (Key.UnicodeChar == L'k')) {
      if (Gear < SPEED_GEAR_COUNT - 1) {
        Gear++;
        gBS->SetTimer (Timer, TimerPeriodic, EFI_TIMER_PERIOD_MILLISECONDS (mGearIntervals[Gear]));
      }
      DrawPage (Gop, Content, BackBuffer, Payload, PayloadLen, Page, PageCount,
                SessionId, PayloadChecksum, Gear + 1, This, DrawStatus);
    } else if ((Key.ScanCode == SCAN_DOWN) || (Key.UnicodeChar == L'j')) {
      if (Gear > 0) {
        Gear--;
        gBS->SetTimer (Timer, TimerPeriodic, EFI_TIMER_PERIOD_MILLISECONDS (mGearIntervals[Gear]));
      }
      DrawPage (Gop, Content, BackBuffer, Payload, PayloadLen, Page, PageCount,
                SessionId, PayloadChecksum, Gear + 1, This, DrawStatus);
    }
  }
  gBS->SetTimer (Timer, TimerCancel, 0);
  gBS->CloseEvent (Timer);
  FreePool (BackBuffer);
  FreePool (Payload);
  return EFI_SUCCESS;
}

STATIC UNIXNU_MENU_PLUGIN_PROTOCOL  mPlugin0 = {
  UNIXNU_MENU_PLUGIN_PROTOCOL_SIGNATURE, UNIXNU_MENU_PLUGIN_PROTOCOL_VERSION,
  L"Send XNU log (QR, ECC 0)", SendLog
};
STATIC UNIXNU_MENU_PLUGIN_PROTOCOL  mPlugin16 = {
  UNIXNU_MENU_PLUGIN_PROTOCOL_SIGNATURE, UNIXNU_MENU_PLUGIN_PROTOCOL_VERSION,
  L"Send XNU log (QR, ECC 16)", SendLog
};
STATIC UNIXNU_MENU_PLUGIN_PROTOCOL  mPluginFdt = {
  UNIXNU_MENU_PLUGIN_PROTOCOL_SIGNATURE, UNIXNU_MENU_PLUGIN_PROTOCOL_VERSION,
  L"Send live FDT (raw QR)", SendLog
};

/* Mu-Silicium SEC stores the runtime ABL x0 FDT pointer in this HOB as UINT64. */
STATIC CONST EFI_GUID  mEntryArgHobGuid = {
  0xDAEE82E6, 0x8090, 0x4E72, { 0xBF, 0xB9, 0x78, 0xC1, 0x3C, 0xD4, 0xE3, 0x59 }
};

STATIC
UINT64
ReadFdtBeCells (
  IN CONST UINT8  *Ptr,
  IN UINT32       Cells
  )
{
  if (Cells == 2U) {
    return Fdt64ToCpu (ReadUnaligned64 ((CONST VOID *)Ptr));
  }
  if (Cells == 1U) {
    return (UINT64)Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)Ptr));
  }
  return 0;
}

STATIC
VOID
DumpLiveFdtMemorySummary (
  VOID
  )
{
  EFI_HOB_GUID_TYPE  *Hob;
  UINT64             Dtb;
  CONST UINT8        *Fdt;
  UINT32             TotalSize;
  UINT32             OffStruct;
  UINT32             OffStrings;
  UINT32             SizeStrings;
  UINT32             SizeStruct;
  UINT32             Pos;
  UINT32             StructEnd;
  INT32              Depth;
  UINT32             RootAc;
  UINT32             RootSc;
  UINT32             MemAc;
  UINT32             MemSc;
  UINT32             RsvAc;
  UINT32             RsvSc;
  BOOLEAN            InMem;
  BOOLEAN            InRsv;
  BOOLEAN            InRsvChild;
  CONST CHAR8        *CurNodeName;

  Hob = GetFirstGuidHob (&mEntryArgHobGuid);
  if ((Hob == NULL) || (GET_GUID_HOB_DATA_SIZE (Hob) < sizeof (UINT64))) {
    DEBUG ((DEBUG_ERROR, "LIVEFDT: no entry x0 HOB\n"));
    return;
  }

  Dtb = ReadUnaligned64 ((CONST VOID *)GET_GUID_HOB_DATA (Hob));
  if ((Dtb == 0) || ((Dtb & 3U) != 0) || (FdtCheckHeader ((CONST VOID *)(UINTN)Dtb) != 0)) {
    DEBUG ((DEBUG_ERROR, "LIVEFDT: invalid x0=0x%016lx\n", Dtb));
    return;
  }

  Fdt         = (CONST UINT8 *)(UINTN)Dtb;
  TotalSize   = Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)(Fdt + 4)));
  OffStruct   = Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)(Fdt + 8)));
  OffStrings  = Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)(Fdt + 12)));
  SizeStrings = Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)(Fdt + 32)));
  SizeStruct  = Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)(Fdt + 36)));

  DEBUG ((DEBUG_ERROR, "LIVEFDT: x0=0x%016lx totalsize=%u\n", Dtb, TotalSize));
  if ((OffStruct > TotalSize) || (SizeStruct > TotalSize - OffStruct) ||
      (OffStrings > TotalSize) || (SizeStrings > TotalSize - OffStrings)) {
    DEBUG ((DEBUG_ERROR, "LIVEFDT: malformed bounds\n"));
    return;
  }

  // Preserve the exact ABL x0 FDT bytes before BDS; do not rebuild or
  // normalize the tree. OneSend's payload CRC protects QR reconstruction.
  if ((TotalSize < 40U) || (TotalSize > MAX_LIVE_FDT_BYTES)) {
    DEBUG ((DEBUG_ERROR, "LIVEFDT: snapshot size out of range: %u\n", TotalSize));
  } else {
    mLiveFdtSnapshot = AllocatePool (TotalSize);
    if (mLiveFdtSnapshot == NULL) {
      DEBUG ((DEBUG_ERROR, "LIVEFDT: snapshot allocation failed (%u bytes)\n", TotalSize));
    } else {
      CopyMem (mLiveFdtSnapshot, Fdt, TotalSize);
      mLiveFdtSize = TotalSize;
      DEBUG ((DEBUG_ERROR, "LIVEFDT: exact snapshot captured bytes=%u\n", TotalSize));
    }
  }

  Pos         = OffStruct;
  StructEnd   = OffStruct + SizeStruct;
  Depth       = -1;
  RootAc      = 2U;
  RootSc      = 2U;
  MemAc       = 2U;
  MemSc       = 2U;
  RsvAc       = 2U;
  RsvSc       = 2U;
  InMem       = FALSE;
  InRsv       = FALSE;
  InRsvChild  = FALSE;
  CurNodeName = "";

  while (Pos + 4U <= StructEnd) {
    UINT32  Token = Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)(Fdt + Pos)));
    Pos += 4U;

    if (Token == 1U) {
      CONST CHAR8  *Name = (CONST CHAR8 *)(Fdt + Pos);
      UINT32       Len   = 0;
      while ((Pos + Len < StructEnd) && (Fdt[Pos + Len] != '\0')) {
        Len++;
      }
      if (Pos + Len >= StructEnd) {
        break;
      }
      Pos = (Pos + Len + 4U) & ~3U;
      Depth++;
      if (Depth == 1) {
        CurNodeName = Name;
        InMem       = (AsciiStrCmp (Name, "memory") == 0) || (AsciiStrnCmp (Name, "memory@", 7) == 0);
        InRsv       = (AsciiStrCmp (Name, "reserved-memory") == 0);
        InRsvChild  = FALSE;
        MemAc       = RootAc;
        MemSc       = RootSc;
        if (InRsv) {
          RsvAc = RootAc;
          RsvSc = RootSc;
        }
      } else if ((Depth == 2) && InRsv) {
        CurNodeName = Name;
        InRsvChild  = TRUE;
      }
    } else if (Token == 2U) {
      if (Depth == 2) {
        InRsvChild = FALSE;
      } else if (Depth == 1) {
        InMem = FALSE;
        InRsv = FALSE;
      }
      Depth--;
      if (Depth < 0) {
        break;
      }
    } else if (Token == 3U) {
      UINT32       PropLen;
      UINT32       NameOff;
      CONST CHAR8  *PropName;
      CONST UINT8  *PropVal;

      if (Pos + 8U > StructEnd) {
        break;
      }
      PropLen = Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)(Fdt + Pos)));
      NameOff = Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)(Fdt + Pos + 4)));
      Pos    += 8U;
      if ((PropLen > StructEnd - Pos) || (NameOff >= SizeStrings)) {
        break;
      }
      PropName = (CONST CHAR8 *)(Fdt + OffStrings + NameOff);
      PropVal  = Fdt + Pos;
      Pos      = (Pos + PropLen + 3U) & ~3U;

      if ((Depth == 0) && (PropLen == 4U)) {
        UINT32  Cell = Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)PropVal));
        if (AsciiStrCmp (PropName, "#address-cells") == 0) {
          RootAc = Cell;
        } else if (AsciiStrCmp (PropName, "#size-cells") == 0) {
          RootSc = Cell;
        }
      } else if ((Depth == 1) && InRsv && (PropLen == 4U)) {
        UINT32  Cell = Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)PropVal));
        if (AsciiStrCmp (PropName, "#address-cells") == 0) {
          RsvAc = Cell;
        } else if (AsciiStrCmp (PropName, "#size-cells") == 0) {
          RsvSc = Cell;
        }
      } else if ((Depth == 1) && InMem) {
        if ((PropLen == 4U) && (AsciiStrCmp (PropName, "#address-cells") == 0)) {
          MemAc = Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)PropVal));
        } else if ((PropLen == 4U) && (AsciiStrCmp (PropName, "#size-cells") == 0)) {
          MemSc = Fdt32ToCpu (ReadUnaligned32 ((CONST VOID *)PropVal));
        } else if (AsciiStrCmp (PropName, "reg") == 0) {
          UINT32  Stride = (MemAc + MemSc) * 4U;
          UINT32  Idx;
          DEBUG ((DEBUG_ERROR, "LIVEFDT mem %a ac=%u sc=%u len=%u\n", CurNodeName, MemAc, MemSc, PropLen));
          if ((Stride > 0U) && ((PropLen % Stride) == 0U)) {
            for (Idx = 0; Idx * Stride < PropLen; Idx++) {
              UINT64  Base = ReadFdtBeCells (PropVal + Idx * Stride, MemAc);
              UINT64  Size = ReadFdtBeCells (PropVal + Idx * Stride + MemAc * 4U, MemSc);
              DEBUG ((DEBUG_ERROR, "LIVEFDT mem[%u]: 0x%016lx + 0x%016lx\n", Idx, Base, Size));
            }
          }
        }
      } else if ((Depth == 2) && InRsvChild) {
        if (AsciiStrCmp (PropName, "reg") == 0) {
          UINT32  Stride = (RsvAc + RsvSc) * 4U;
          UINT32  Idx;
          if ((Stride > 0U) && ((PropLen % Stride) == 0U)) {
            for (Idx = 0; Idx * Stride < PropLen; Idx++) {
              UINT64  Base = ReadFdtBeCells (PropVal + Idx * Stride, RsvAc);
              UINT64  Size = ReadFdtBeCells (PropVal + Idx * Stride + RsvAc * 4U, RsvSc);
              DEBUG ((DEBUG_ERROR, "LIVEFDT rsv %a[%u]: 0x%016lx + 0x%016lx\n", CurNodeName, Idx, Base, Size));
            }
          }
        } else if ((AsciiStrCmp (PropName, "size") == 0) && ((PropLen == 4U) || (PropLen == 8U))) {
          UINT64  DynSize = ReadFdtBeCells (PropVal, PropLen / 4U);
          DEBUG ((DEBUG_ERROR, "LIVEFDT rsv %a: dyn=0x%016lx\n", CurNodeName, DynSize));
        }
      }
    } else if (Token == 4U) {
      continue;
    } else if (Token == 9U) {
      break;
    } else {
      break;
    }
  }
}

STATIC
VOID
ExportLiveFdtToRamoops (
  IN UINT64  MailboxMagic
  )
{
  UINT64           Cntfrq = 0;
  UINTN            CompCap;
  UINT8            *CompBuf;
  Y7FDT_LZMA_WORK  *LzmaWork;
  Y7FDT_RS_CTX     *RsCtx;
  INTN             ChosenK;

  if (MailboxMagic == 0x314B44524E584E55ULL) {
    /* Payload boot: keep the 2 MiB DBGC ring free for UEFI/XNU markers. */
    return;
  }
  if ((mLiveFdtSnapshot == NULL) || (mLiveFdtSize < 40U)) {
    return;
  }
#if defined(__aarch64__)
  __asm__ volatile ("mrs %0, cntfrq_el0" : "=r" (Cntfrq));
#endif
  DEBUG ((DEBUG_ERROR, "LIVEFDT: CNTFRQ_EL0=0x%016lx (%lu Hz)\n", Cntfrq, Cntfrq));
  CompCap  = mLiveFdtSize + (mLiveFdtSize / 4U) + 65536U;
  CompBuf  = AllocatePool (CompCap);
  LzmaWork = AllocatePool (sizeof (Y7FDT_LZMA_WORK));
  RsCtx    = AllocatePool (sizeof (Y7FDT_RS_CTX));
  if ((CompBuf != NULL) && (LzmaWork != NULL) && (RsCtx != NULL)) {
    ChosenK = Y7FdtWriteDumpToRingV2 (
                (volatile uint8_t *)(UINTN)0xA2000000ULL,
                mLiveFdtSnapshot,
                mLiveFdtSize,
                Cntfrq,
                CompBuf,
                CompCap,
                LzmaWork,
                RsCtx,
                1U
                );
    DEBUG ((DEBUG_ERROR, "LIVEFDT: Y7FDTBIN v2 rs_k=%d raw=%u\n", (INT32)ChosenK, (UINT32)mLiveFdtSize));
  } else {
    DEBUG ((DEBUG_ERROR, "LIVEFDT: Y7FDTBIN v2 allocation failed\n"));
  }
  if (RsCtx != NULL) { FreePool (RsCtx); }
  if (LzmaWork != NULL) { FreePool (LzmaWork); }
  if (CompBuf != NULL) { FreePool (CompBuf); }
}

EFI_STATUS
EFIAPI
Tb321fuRamoopsEntry (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  EFI_STATUS  Status;
  EFI_HANDLE  Handle0  = NULL;
  EFI_HANDLE  Handle16 = NULL;
  EFI_HANDLE  HandleFdt = NULL;
  (VOID)ImageHandle;
  (VOID)SystemTable;

  DumpLiveFdtMemorySummary ();

  {
    volatile UINT64  *Mailbox;
    volatile UINT8   *Payload;

    Mailbox = (volatile UINT64 *)(UINTN)0xA70FF000ULL;
    Payload = (volatile UINT8 *)(UINTN)0xAC400000ULL;
    DEBUG ((DEBUG_ERROR,
      "TB321FU: shim mailbox=%016lx ptr=%016lx len=%016lx dbg=%016lx/%016lx/%016lx/%016lx\n",
      Mailbox[0], Mailbox[1], Mailbox[2], Mailbox[3], Mailbox[4], Mailbox[5], Mailbox[6]));
    DEBUG ((DEBUG_ERROR,
      "TB321FU: payload head=%02x%02x%02x%02x%02x%02x%02x%02x\n",
      Payload[0], Payload[1], Payload[2], Payload[3],
      Payload[4], Payload[5], Payload[6], Payload[7]));
    ExportLiveFdtToRamoops (Mailbox[0]);
  }

  /* Capture the ramoops console before BDS/payload loading. Never clear it. */
  mSnapshot = AllocatePool (TR_ZONE_BYTES);
  if (mSnapshot == NULL) {
    return EFI_OUT_OF_RESOURCES;
  }
  MemoryFence ();
  CopyMem (mSnapshot, (CONST VOID *)(UINTN)RAMOOPS_CONSOLE_BASE, TR_ZONE_BYTES);
  MemoryFence ();

  Status = gBS->InstallProtocolInterface (&Handle0, &gUniXNUMenuPluginProtocolGuid,
                                          EFI_NATIVE_INTERFACE, &mPlugin0);
  if (EFI_ERROR (Status)) {
    goto Failure;
  }
  Status = gBS->InstallProtocolInterface (&Handle16, &gUniXNUMenuPluginProtocolGuid,
                                          EFI_NATIVE_INTERFACE, &mPlugin16);
  if (EFI_ERROR (Status)) {
    if (EFI_ERROR (gBS->UninstallProtocolInterface (Handle0, &gUniXNUMenuPluginProtocolGuid, &mPlugin0))) {
      return EFI_SUCCESS;
    }
    goto Failure;
  }
  Status = gBS->InstallProtocolInterface (&HandleFdt, &gUniXNUMenuPluginProtocolGuid,
                                          EFI_NATIVE_INTERFACE, &mPluginFdt);
  if (EFI_ERROR (Status)) {
    if (EFI_ERROR (gBS->UninstallProtocolInterface (Handle16, &gUniXNUMenuPluginProtocolGuid, &mPlugin16))) {
      return EFI_SUCCESS;
    }
    if (EFI_ERROR (gBS->UninstallProtocolInterface (Handle0, &gUniXNUMenuPluginProtocolGuid, &mPlugin0))) {
      return EFI_SUCCESS;
    }
    goto Failure;
  }
  DEBUG ((DEBUG_INFO, "Tb321fuRamoops: OneSend QR exporters (log ECC 0/16, raw live FDT) installed\n"));
  return EFI_SUCCESS;

Failure:
  FreePool (mSnapshot);
  mSnapshot = NULL;
  if (mLiveFdtSnapshot != NULL) {
    FreePool (mLiveFdtSnapshot);
    mLiveFdtSnapshot = NULL;
    mLiveFdtSize = 0;
  }
  return Status;
}
