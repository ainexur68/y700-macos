# TB321FU xnu-early-minimal profile

This profile is the first-kernel-entry configuration, not a usable macOS installation.

## Enabled

- SM8650 platform and CPU components
- XNUPrelink and DarwinBoot
- CoreCrypto bootstrap
- 4 KiB XNU kernel configuration and early ramoops marker

## Explicitly disabled

- Native UFS, APFS/root and SourceStorage
- Native RAM block and verified-root probes
- GPU/Metal/A750, DPU and display drivers
- CDC, audio, power, OTG, touch, keys, backlight, camera, sensors, Wi-Fi and Bluetooth
- Timebase overrides and custom SMP/CPU-topology boot arguments

## Configure

From `port/tb321fu`:

```sh
python3 tools/ci_kernel.py configure --device profiles/xnu-early-minimal
```

The dedicated GitHub workflow `TB321FU XNU early-minimal native build` compiles the pinned arm64e kernel with `--skip-prelink`; it does not fetch an IPSW/kernelcache. The package builder can read this board file with `--board profiles/xnu-early-minimal/board.toml`, but packaging remains intentionally blocked until the live-FDT memory map replaces the 768 GiB placeholder. This profile does not authorize partition writes or device tests.

## Native-build acceptance

The dedicated `xnu-early-minimal.yml` workflow is the authoritative native-only compile gate for this profile. A run is accepted only when all of the following are true:

1. The `Build native arm64e kernel without prelink or IPSW` step completes successfully.
2. The uploaded `tb321fu-xnu-early-minimal-native-<run-id>` artifact contains `kernel.macho`, its native build result/provenance JSON, and the collected XNU build logs.
3. The result records `stage=native-only`, the pinned UniXNU/XNU revisions, the `xnu-early-minimal` profile, and a SHA-256 matching the kernel bytes in the artifact.
4. No strict prelink, IPSW, kernelcache, rootfs, or device operation is part of this gate.

A green Preflight, profile configuration, patch-stack test, or successful artifact upload alone is not a native kernel build PASS. The native workflow result must be tied to the exact tested commit and its build step. Native-only output is not a prelinked kernel and must not be registered as the boot candidate's `kernel` component (`artifact_type=prelinked` is mandatory there).

The native-only profile deliberately disables `XNU_BOOT_PROGRESS`: that broader boot-progress subsystem depends on audited UFS/owner-root support, which this profile explicitly excludes. The early ramoops marker remains enabled independently through `XNU_TB710FU_EARLY_LOG=1`.

The native-only build uses `XNU_CRYPTO_BOOTSTRAP=source` alongside `build-corecrypto-14.py` (`--namespace`) and `build-libpthread-kernel.py`: a standalone native kernel has no prelinked `com.apple.kec.corecrypto` or `com.apple.kec.pthread` kext, and UniXNU's `OSKext::start` patch references `source_corecrypto14_*` symbols that `prng_random.c` defines only when `XNU_CRYPTO_BOOTSTRAP=source`. This does not change the artifact stage: the output remains native-only, not prelinked.
