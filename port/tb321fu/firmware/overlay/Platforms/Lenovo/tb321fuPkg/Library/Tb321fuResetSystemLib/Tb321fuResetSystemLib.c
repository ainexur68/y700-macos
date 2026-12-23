/** @file
  TB321FU ResetSystemLib. Clear every ARM_MONITOR_ARGS register before PSCI.

  SPDX-License-Identifier: BSD-2-Clause-Patent
**/
#include <PiDxe.h>
#include <IndustryStandard/ArmStdSmc.h>
#include <Library/ArmMonitorLib.h>
#include <Library/DebugLib.h>
#include <Library/ResetSystemLib.h>

#include "Tb321fuPsciArgs.h"

RETURN_STATUS
EFIAPI
Tb321fuResetSystemLibConstructor (
  VOID
  )
{
  return EFI_SUCCESS;
}

STATIC
UINTN
Tb321fuPsciCall (
  IN UINTN  FunctionId,
  IN UINTN  FirstArgument
  )
{
  ARM_MONITOR_ARGS  Args;

  TB321FU_PSCI_SET_ARGS (Args, FunctionId, FirstArgument);
  // Complete prior device-memory writes (including ramoops) before reset/off.
  __asm__ volatile ("dsb sy" ::: "memory");
  ArmMonitorCall (&Args);
  return Args.Arg0;
}

VOID
EFIAPI
ResetCold (
  VOID
  )
{
  Tb321fuPsciCall (ARM_SMC_ID_PSCI_SYSTEM_RESET, 0);
}

VOID
EFIAPI
ResetWarm (
  VOID
  )
{
  UINTN  Result;

  Result = Tb321fuPsciCall (ARM_SMC_ID_PSCI_FEATURES,
                            ARM_SMC_ID_PSCI_SYSTEM_RESET2_AARCH64);
  if (Result == ARM_SMC_PSCI_RET_SUCCESS) {
    Tb321fuPsciCall (ARM_SMC_ID_PSCI_SYSTEM_RESET2_AARCH64, 0);
  } else {
    DEBUG ((DEBUG_INFO, "TB321FU: PSCI SYSTEM_RESET2 unavailable; using SYSTEM_RESET\n"));
    ResetCold ();
  }

}

VOID
EFIAPI
ResetShutdown (
  VOID
  )
{
  Tb321fuPsciCall (ARM_SMC_ID_PSCI_SYSTEM_OFF, 0);
}

VOID
EFIAPI
ResetPlatformSpecific (
  IN UINTN  DataSize,
  IN VOID   *ResetData
  )
{
  (VOID)DataSize;
  (VOID)ResetData;
  ResetCold ();
}

VOID
EFIAPI
ResetSystem (
  IN EFI_RESET_TYPE  ResetType,
  IN EFI_STATUS      ResetStatus,
  IN UINTN           DataSize,
  IN VOID            *ResetData OPTIONAL
  )
{
  (VOID)ResetStatus;
  switch (ResetType) {
    case EfiResetWarm:
      ResetWarm ();
      break;
    case EfiResetCold:
      ResetCold ();
      break;
    case EfiResetShutdown:
      ResetShutdown ();
      break;
    case EfiResetPlatformSpecific:
      ResetPlatformSpecific (DataSize, ResetData);
      break;
    default:
      DEBUG ((DEBUG_WARN, "TB321FU: unsupported EFI reset type %u\n", ResetType));
      break;
  }
}
