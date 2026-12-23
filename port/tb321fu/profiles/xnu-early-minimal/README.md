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
