# CPU MPIDR and timebase evidence audit

**Date:** 2026-12-23  
**Scope:** Y7-ADT-02 source-level audit. This document does not claim device validation.

## Executive ruling

CPU affinity and timer-frequency facts are not yet cleanly established from the TB321FU live FDT or live system-register reads. The source tree contains an expected SM8650 topology and a proposed 19.2-to-24 MHz timebase scaling design, but neither is a substitute for device evidence.

Do not use the synthetic topology/timebase values in `scripts/build_vendor_boot_b.py` as boot inputs. The generator's old CPU affinity list contains duplicates, its cluster classification is wrong, its `/cpus/#size-cells` is not the CPU-node convention, and its 24 MHz property is hardcoded. The existing 768 GiB DRAM guard blocks the current call path, but that guard does not make the synthetic CPU/timebase data valid.

## Evidence ledger

| Item | Repository/source evidence | Evidence class | Ruling |
|---|---|---|---|
| Expected SM8650 CPU map | `port/tb321fu/package/Tb710fuCpuFreq.cpp:71-80` lists MPIDR affinities `0x000,0x100,0x200,0x300,0x400,0x500,0x600,0x700` and EPSS domain mapping. | Source-level driver comment | Useful comparison reference; not a clean live MPIDR capture. |
| XO frequency | `Tb710fuCpuFreq.cpp:92` defines `kXoKHz = 19200`. | DVFS driver constant | This is an XO/reference-clock constant in the CPU-frequency driver. It does not by itself prove `CNTFRQ_EL0`. |
| Synthetic CPU list | `scripts/build_vendor_boot_b.py:216-266` used `[0x100,0x100,0x200,0x200,0x200,0x200,0x200,0x0]`, and classified only affinity zero as P while all others became E. | Generated placeholder | Invalid: duplicate affinities, wrong cluster inference, and fabricated CPU compatibility. Must not be used. |
| Synthetic CPU reg layout | The same generator sets `/cpus/#size-cells = 1` and emits `reg = [0, affinity, 0]`. | Generated placeholder | Not accepted as a CPU MPIDR contract; CPU nodes conventionally use address cells with zero size cells. |
| Synthetic timebase | The generator writes `timebase-frequency = 24000000`. | Hardcoded placeholder | Not hardware evidence; remove from any candidate path unless sourced from a reviewed capture. |
| Board timebase args | `port/tb321fu/board.toml:106-107` sets `timebase-hz=24000000` and `timebase-user=1`. | Boot-argument override | Unverified override. The `xnu-early-minimal` profile intentionally omits both. |
| Timebase scaling design | Pinned UniXNU `profiles/os/macos-27.3-26C5035r/patches/xnu-12377/timebase-user-scaled-read.patch` describes a 19.2 MHz counter and 24 MHz target, and explicitly notes it has not run on hardware. | Proposed XNU patch behavior | Design hypothesis, not measured silicon behavior. |
| Board DTS | `port/tb321fu/dts/sm8650-lenovo-tb321fu.dts` includes external `sm8650.dtsi`; the board overlay itself does not declare the full CPU MPIDR list or a TB321FU-specific `timebase-frequency`. | Board DTS overlay | Do not attribute inherited SoC values to a measured TB321FU live FDT. |
| Live FDT evidence | Previous text captures contained bit flips. The raw-FDT exporter and integrity envelope are available, but no clean, repeatable device capture is attached. | Device evidence absent | MPIDR, memory-bank, and FDT timer values remain BLOCKED. |
| `CNTFRQ_EL0` | This is an architectural CPU system register, not an FDT property. | Live register evidence required | Must be read on device; never infer it from `timebase-frequency`, `clock-frequency`, or XO constants. |

## Frequency semantics — keep separate

The following values are different sources and must not be collapsed into one number:

1. `CNTFRQ_EL0`: the architectural counter frequency reported by the CPU. It requires a live register read.
2. FDT `timebase-frequency`: a property found at a particular FDT node, if present. The new FDT parser reports the exact node path and raw value.
3. FDT `clock-frequency`: a separate property, reported independently; it is not silently treated as `timebase-frequency`.
4. XNU `timebase-hz` / `timebase-user` boot arguments: a software override/target path, not a hardware measurement.
5. `kXoKHz=19200`: a CPU-frequency driver reference constant, not proof of `CNTFRQ_EL0`.

The proposed 19.2 MHz → 24 MHz 5/4 scaling remains unverified until the register value and XNU read-path behavior are measured together on the target device.

## Source-level safeguards added

- `scripts/fdt_dump.py` now reports each enabled CPU node's raw MPIDR affinity and Aff0–Aff3 fields, duplicate affinities, missing `reg`, and any explicit `unixnu,cluster-type`. It does not infer P/E from affinity.
- The same parser reports `timebase-frequency` and `clock-frequency` with their exact node paths and values, separately. It explicitly reports that `CNTFRQ_EL0` is unavailable from FDT.
- Host fixtures include unique and duplicate MPIDR sets, a missing CPU `reg`, and deliberately different 19.2/24 MHz properties to ensure the parser does not conflate them.
- Preflight run [51227866193](https://github.com/ainexur68/y700-macos/actions/runs/51227866193) passed the expanded FDT test suite.

## Acceptance gates for Y7-ADT-02

1. Capture the raw live FDT twice through the lossless exporter; both raw payload SHA-256 values must match.
2. Require the FDT parser to report a non-empty CPU set, a `reg` for every enabled CPU, and unique MPIDR affinities. Preserve duplicates as failures; never normalize them.
3. Preserve the complete memory-bank and reserved-memory lists. Do not collapse them into one contiguous DRAM span.
4. Record `CNTFRQ_EL0` separately from FDT properties using a live EL1 register capture.
5. Only select a user-visible timebase target after the hardware counter and XNU scaling semantics are reconciled. Until then, keep timebase override arguments out of the early-minimal profile.
6. Generate an ADT only from reviewed live hardware facts; reject synthetic CPU topology, inferred cluster types, and hardcoded timebase values.

## Current status

**Source audit:** PASS.  
**FDT parser host tests:** PASS.  
**Clean live FDT / CNTFRQ capture:** BLOCKED on device capture.  
**Production CPU topology/timebase values:** BLOCKED; no inferred fallback is accepted.
