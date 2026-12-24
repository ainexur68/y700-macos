# TB321FU PSCI reset ABI audit

## Decision

All board-owned PSCI reset calls must initialize the complete argument block before SMC/HVC and drain prior memory writes before invoking reset/off. The TB321FU ResetSystemLib now clears all 18 fields of EDK2 `ARM_MONITOR_ARGS` (Arg0..Arg17), then sets only the function ID in Arg0 and the first PSCI argument in Arg1; it issues `dsb sy` immediately before each monitor call.

This is deliberately stricter than only clearing x1-x3. EDK2 ArmMonitorLib's AArch64 implementation loads x0-x17 from the argument structure before issuing SMC/HVC. An uninitialized structure therefore leaks stale stack contents into registers beyond x3 as well.

## Source audit

| Call site | Source | Finding |
|---|---|---|
| UEFI runtime reset | Board-local `Tb321fuResetSystemLib`, selected by `tb321fu.dsc` | Cold reset, warm reset feature probe/reset2, shutdown, and platform-specific fallback all go through one helper that clears Arg0..Arg17 and executes `dsb sy` before SMC. |
| UEFI SEC exception reset | `firmware/patches/0002-simplefb-tb321fu-diag.patch` / `SecCommonExceptionEntry` | Direct SYSTEM_RESET bypasses ResetSystemLib; now executes `dsb sy` and clears x1-x3 before `smc #0`. |
| BootShim production path | Pinned `uefi-sheng/BootShim/BootShim.S` at `66421cb7bb5694843aec8de1ca3d1de4c20cca38` | No direct PSCI reset call in this file. |
| BootShim diagnostic reset | Pinned `uefi-sheng/BootShim/BootShimProbe.S` at `66421cb7bb5694843aec8de1ca3d1de4c20cca38`; board patch `0002-simplefb-tb321fu-diag.patch` | The diagnostic SYSTEM_RESET path clears x1-x3 and now executes `dsb sy` before SMC. This was an uncovered ordering gap; it is not the production BootShim path. |
| XNU panic reset | `patches/xnu/core/0014-tb710fu-panic-cdc-persist.patch` | Clears x1-x3 before SYSTEM_RESET. |
| XNU early trap reset | `patches/xnu/core/0029-tb321fu-early-sflags-and-trap-reset.patch` | Shared MMU-off trap helper and the separate opt-in `tb321fu_early_maybe_reset(1/2)` path both execute `dsb sy` and clear x1-x3 before SYSTEM_RESET. Host tests now assert the two sites independently. |

The exact EDK2 revision pinned by `port/tb321fu/unixnu.lock` (`cfb93724a06ff86ff5ba971413368a7809ee42a5`) assigns Arg0 (and, for the warm-reset feature probe, Arg1) without first zeroing the remaining ARM_MONITOR_ARGS fields. ArmMonitorLib loads x0-x17 from that structure, so the board-local override removes the dependency on stack contents. The UEFI SEC exception reset bypasses ResetSystemLib, so its direct inline SMC was separately corrected to clear x1-x3 and issue `dsb sy`.

Reference implementations:
- [EDK2 ArmPsciResetSystemLib.c](https://github.com/tianocore/edk2/blob/cfb93724a06ff86ff5ba971413368a7809ee42a5/ArmPkg/Library/ArmPsciResetSystemLib/ArmPsciResetSystemLib.c)
- [EDK2 ArmMonitorLib.S](https://github.com/tianocore/edk2/blob/cfb93724a06ff86ff5ba971413368a7809ee42a5/ArmPkg/Library/ArmMonitorLib/AArch64/ArmMonitorLib.S)
- [EDK2 ARM_MONITOR_ARGS definition](https://github.com/tianocore/edk2/blob/cfb93724a06ff86ff5ba971413368a7809ee42a5/ArmPkg/Include/Library/ArmMonitorLib.h)

## Implementation and tests

- `Library/Tb321fuResetSystemLib/Tb321fuResetSystemLib.c` implements ResetCold, ResetWarm, ResetShutdown, ResetPlatformSpecific, and ResetSystem.
- `Tb321fuPsciArgs.h` contains the shared full-register initializer used by firmware and host tests.
- UEFI `RamoopsAppend` now executes `dsb sy` after updating the DBGC ring header; XNU post-VM marker uses `dsb sy` after publishing its header, so both writers drain records before later reset.
- `Test/psci_host.c` poisons all argument fields with 0xA5 and verifies the initializer clears every field except the explicitly supplied Arg0/Arg1.
- `tests/test_xnu_early_log_marker.py` checks UEFI SEC, BootShimProbe diagnostic reset, XNU panic, XNU trap-helper, and XNU arm_init opt-in reset callsites, plus log-ring persistence barriers. Direct SYSTEM_RESET checks require the ordered ABI ingredients: `dsb sy`, x0 function ID `0x84000009`, zeroed x1-x3, `smc #0`, and the non-returning loop.
- `check-board.py` requires the platform DSC mapping and verifies the production library calls the tested helper.
- Preflight and the UEFI build workflow compile the host ABI test with ASan/UBSan.

## Diagnostic checkpoint semantics

The XNU patch exposes the opt-in boot argument `tb321fu-early-reset=1|2`:

- `1` requests PSCI SYSTEM_RESET immediately after the `postvm` marker.
- `2` requests PSCI SYSTEM_RESET immediately after the `kprint` marker.

Therefore the current B3 diagnostic candidate uses `tb321fu-early-reset=2` deliberately. If XNU reaches `kprint`, it requests a reset at that point; it does **not** continue to `launchd` or a macOS desktop. The inline sequence uses `dsb sy`, PSCI function ID `0x84000009`, zeroed x1-x3, `smc #0`, then a non-returning `b .` loop. If firmware accepts SYSTEM_RESET, the device should reset; if the SMC returns instead, XNU remains in that loop. This is an early-entry/ramoops diagnostic, not a full macOS boot candidate and not a general recovery channel. A hang before the selected checkpoint, or a reset call that does not reset, still requires a person at the device; there is no automatic retry or external recovery controller.

## Evidence boundary

Host tests prove the argument initializer's memory contract. Source review proves the intended caller wiring. UEFI build success is still required to prove integration/compilation. None of these results prove a physical device reset, PSCI firmware behavior, or Android recovery behavior.
