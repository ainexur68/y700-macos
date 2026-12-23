##
# Copyright (c) 2011 - 2022, ARM Limited. All rights reserved.
# Copyright (c) 2014, Linaro Limited. All rights reserved.
# Copyright (c) 2015 - 2020, Intel Corporation. All rights reserved.
# Copyright (c) 2018, Bingxing Wang. All rights reserved.
# Copyright (c) Microsoft Corporation.
# SPDX-License-Identifier: BSD-2-Clause-Patent
#
# Lenovo Legion Y700 Gen 3 (TB321FU) source-only UEFI policy.
# Derived from UniXNU-tb710fu and uefi-sheng@66421cb7.
##

[Defines]
  PLATFORM_NAME                  = tb321fu
  PLATFORM_GUID                  = 6B0C9E5A-7D1F-4E52-9A0B-71F0C0FE321F
  PLATFORM_VERSION               = 0.1
  DSC_SPECIFICATION              = 0x00010005
  OUTPUT_DIRECTORY               = Build/tb321fuPkg
  SUPPORTED_ARCHITECTURES        = AARCH64
  BUILD_TARGETS                  = RELEASE|DEBUG
  SKUID_IDENTIFIER               = DEFAULT
  FLASH_DEFINITION               = tb321fuPkg/tb321fu.fdf

  # Closed gates: source-only volume preserves ABL GOP scanout and loads no
  # proprietary vendor display/clock/PMIC DXE blobs.
  USE_CUSTOM_DISPLAY_DRIVER      = 0
  TB321FU_VENDOR_HW              = 0
  TB321FU_ENABLE_UFS             = 0
  SOC_TYPE                       = 3
  DEVICE_MODEL                   = 0
  ENABLE_SECUREBOOT              = 0

!if $(USE_CUSTOM_DISPLAY_DRIVER) != 0
  !error TB321FU source-only overlay does not implement vendor display initialization
!endif
!if $(TB321FU_VENDOR_HW) != 0
  !error TB321FU source-only overlay does not include qualified vendor hardware inputs
!endif
!if $(ENABLE_SECUREBOOT) != 0
  !error TB321FU overlay has no qualified UEFI Secure Boot key and policy inputs
!endif

# Lanai is the SM8650 platform package.
!include LanaiPkg/LanaiPkg.dsc.inc

[PcdsFixedAtBuild]
  gArmTokenSpaceGuid.PcdSystemMemoryBase|0x80000000
  gArmPlatformTokenSpaceGuid.PcdCPUCoresStackBase|0xA760D000
  gArmPlatformTokenSpaceGuid.PcdCPUCorePrimaryStackSize|0x40000

  # TB321FU has a full 8-core SM8650-AB (verified via live /proc/cpuinfo nproc=8).
  gArmPlatformTokenSpaceGuid.PcdCoreCount|8

  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemManufacturer|"Lenovo"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemRetailModel|"TB321FU"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemModel|"Legion Y700 Gen 3"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemRetailSku|"TB321FU"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemBoardModel|"TB321FU"

  # Verified native portrait panel geometry via live dumpsys display (1600x2560).
  # Actual ABL GOP framebuffer orientation/stride must still be verified at first boot.
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferWidth|1600
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferHeight|2560
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferColorDepth|32

  # Enable DEBUG_INIT|WARN|INFO|ERROR (avoid DEBUG_POOL/PAGE/EVENT flood on FrameBufferSerialPort).
  gEfiMdePkgTokenSpaceGuid.PcdDebugPrintErrorLevel|0x80000043

  # Vendor DXE is absent: do not scan leftover stock XBL HOBs for it.
  gQcomPkgTokenSpaceGuid.PcdBuildXblHobs|FALSE

  gUniXNUPkgTokenSpaceGuid.PcdUniXNUDeviceModel|"TB321FU"

[LibraryClasses]
  MemoryMapLib|tb321fuPkg/Library/MemoryMapLib/MemoryMapLib.inf
  ConfigurationMapLib|tb321fuPkg/Library/ConfigurationMapLib/ConfigurationMapLib.inf
  UniXNULib|UniXNUPkg/Library/UniXNULib/UniXNULib.inf
  FdtLib|MdePkg/Library/BaseFdtLib/BaseFdtLib.inf
  ArmMonitorLib|ArmPkg/Library/ArmMonitorLib/ArmMonitorLib.inf
  ResetSystemLib|tb321fuPkg/Library/Tb321fuResetSystemLib/Tb321fuResetSystemLib.inf
  QrEncoderLib|MsGraphicsPkg/Library/QrEncoderLib/QrEncoderLib.inf

[Components]
  UniXNUPkg/Application/UniXNU/UniXNU.inf
  UniXNUPkg/Driver/UniXNUDxe/UniXNUDxe.inf
  UniXNUPkg/Driver/UniXNURamDiskDxe/UniXNURamDiskDxe.inf
  DarwinBootPkg/Driver/DarwinBoot.inf
  tb321fuPkg/Drivers/Tb321fuKeyInputDxe/Tb321fuKeyInputDxe.inf
  tb321fuPkg/Drivers/Tb321fuRamoopsDxe/Tb321fuRamoopsDxe.inf

!if $(TB321FU_ENABLE_UFS) == 1
  Binaries/tb321fu/QcomPkg/Drivers/SmemDxe/SmemDxe.inf
  Binaries/tb321fu/QcomPkg/Drivers/HWIODxe/HWIODxe.inf
  Binaries/tb321fu/QcomPkg/Drivers/CmdDbDxe/CmdDbDxe.inf
  Binaries/tb321fu/QcomPkg/Drivers/PwrUtilsDxe/PwrUtilsDxe.inf
  Binaries/tb321fu/QcomPkg/Drivers/NpaDxe/NpaDxe.inf
  Binaries/tb321fu/QcomPkg/Drivers/RpmhDxe/RpmhDxe.inf
  Binaries/tb321fu/QcomPkg/Drivers/ClockDxe/ClockDxe.inf
  Binaries/tb321fu/QcomPkg/Drivers/UFSDxe/UFSDxe.inf
!endif
