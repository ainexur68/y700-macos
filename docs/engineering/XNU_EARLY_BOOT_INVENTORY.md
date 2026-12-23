# XNU early-boot host integration inventory

## Pinned inputs

- UniXNU framework: `0c1bac3d51a3009dca1708b15a5198f4b43d057a`
- EDK2 base: `cfb93724a06ff86ff5ba971413368a7809ee42a5`
- XNU revision and feed pins: `port/tb321fu/upstream.lock.json` and profile-local `unixnu.lock`
- Build profile: `port/tb321fu/profiles/xnu-early-minimal/board.toml`

## Early-minimal build contract

The profile includes only `ArmDTPlatform`, `ArmCpu`, `XnuPrelink`, and `DarwinBoot`. Kernel archives are limited to CoreCrypto, platform, and CPU archives. The GPU ABI patch series and all optional driver archives are excluded.

The final config disables SourceStorage, native UFS, native RAM block, verified-root probes, owner root/data/cache features, Adreno, and legacy display. Optional CDC/GPU/A750/power/OTG/input compile macros are absent. Boot arguments are exactly:

- `serial=3`
- `debug=0x14e`
- `-v`

No SMP-count or timebase override is supplied because MPIDR and timebase evidence remain unresolved. This profile is intended to reach XNU entry/early VM only; it is not a complete macOS root/userland configuration.

## Local patch groups

| Group | Role | Early-minimal selection |
|---|---|---|
| `arch:patches/xnu/series` | Pinned architecture baseline | Included |
| `device:../../patches/pre-os/series` | TB321FU pre-OS platform/power context | Included |
| `os:patches/xnu/series` | Pinned macOS/XNU compatibility baseline | Included |
| `device:../../patches/xnu/core/series` | Board core, reset, log and platform integration | Included |
| `device:../../patches/xnu/gpu-abi/series` | GPU/A750/Metal ABI integration | Excluded |

The core series still contains optional code paths, but the profile removes their compile-time feature defines and linked archives. A native build must confirm there are no unconditional references to those archives.

## Evidence and gates

| Gate | Current evidence | Meaning |
|---|---|---|
| Config resolution | Preflight run 51224148676 and later 51224230016 | Both default and early-minimal profiles resolve through the pinned UniXNU framework. |
| Ring writer behavior | `tests/test_uefi_ramoops_writer.py`, `tests/test_xnu_early_log_marker.py` | Host-side ring and marker behavior; not device persistence. |
| Native XNU build | `TB321FU XNU early-minimal native build` workflow | Queued separately; command uses `ci_kernel.py native` / `--skip-prelink`, no IPSW/kernelcache stage. |
| Strict prelink | Not run | Requires verified kernelcache input; do not trigger on cache miss without approval. |
| Device XNU entry | Not run | Requires the user/local device-validation step. |

## Marker coverage

| Sequence | Marker | Patch / callsite |
|---:|---|---|
| 01 | `entry` | 0027, `start_first_cpu` |
| 02 | `mmupre` | 0029, pre-MMU checkpoint using physical byte-store appender |
| 03 | `postvm` | 0028, after `arm_vm_init` returns |
| 04 | `kprint` | 0028, after `STARTUP_SUB_KPRINTF` |
| 05 | `armini` | 0030, before `machine_startup(args)` |
| 06 | `bsdini` | 0030, at `bsd_init` entry |

The fixed 42-byte `XNUMARK1 v2` records carry a two-digit sequence and XOR checksum. The C writer begins at sequence 03 because entry and mmupre are emitted by earlier assembly paths. Patch 0030 exports the post-VM helper for the BSD callsite.

Host tests cover all six stage records (entry/mmupre static records; postvm/kprint/armini/bsdini C writer behavior), ring wrap/fail-closed behavior, and reset ABI/barriers. Preflight run 51226473293 reports 64 XNU marker checks PASS, including applying local patches 0027–0030 to the exact pinned XNU source files. The separate no-prelink native kernel build remains pending. The no-prelink native build workflow is separate and pending.

A host-only snapshot parser now lives at `port/tb321fu/scripts/parse_xnu_early_log.py`. It accepts exactly the raw 2 MiB DBGC region at `0xA2000000..0xA2200000`, validates ring wrap and all marker checksums, and derives Y7E0001–Y7E0010 stage diagnostics. Those codes are **host-derived classifications**, not kernel-emitted panic codes. Preflight run 51226931605 reports 52 parser checks PASS.

No marker or parser test implies S4/S5 device evidence, root mount, or launchd. A real raw ring snapshot has not yet been captured.
