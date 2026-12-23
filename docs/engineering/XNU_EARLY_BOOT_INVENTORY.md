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

- Entry marker: patch `0027-tb321fu-xnu-entry-log-marker.patch`.
- Post-VM marker: patch `0028-tb321fu-xnu-postvm-log-marker.patch`.
- Reset/trap path: patch `0029-tb321fu-early-sflags-and-trap-reset.patch`.
- Panic reset caller: patch `0014-tb710fu-panic-cdc-persist.patch`.

The current host tests cover ring semantics, entry/post-VM marker source behavior, and reset ABI/barriers. They do **not** yet provide a complete stage sequence for `kprint`, `arm_init`, or `bsd_init`. Those remain Y7-XNU-02 work. No marker test implies S4/S5 device evidence.
