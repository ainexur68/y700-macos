# TB321FU live-FDT capture and memory-map validation

## Purpose

The current 12 GiB DRAM layout is not known with sufficient precision to expand the XNU memory map. Existing serial/pstore text captures contain bit flips. Do not infer a contiguous 12 GiB range from Android's reported capacity.

This workflow preserves the original ABL x0 FDT bytes, transports them through the existing OneSend QR path, and adds a host-side integrity envelope before parsing.

## Firmware capture

1. Boot the current source-only UEFI image to the UniXNU Tools menu.
2. Select **Send live FDT (raw QR)**. This transfers the byte-for-byte FDT snapshot copied from the Mu-Silicium SEC entry-x0 HOB.
3. Use the existing OneSend receiver to reconstruct the binary payload. The OneSend stream includes payload length and CRC32, and each QR frame has its own CRC32.
4. Save the reconstructed bytes as `live-fdt.raw.dtb`. Do not edit, decompile/recompile, or pass the file through a DT overlay tool.

The firmware refuses to expose a snapshot larger than 64 MiB or one whose FDT header/bounds fail validation. The exporter does not write to flash, partitions, or the live FDT.

## Host-side integrity envelope

Wrap the raw payload without modifying it:

```sh
python3 scripts/fdt_dump.py \
  --input live-fdt.raw.dtb \
  --wrap-raw \
  --output live-fdt.y7fdt
```

The `Y7FDTDMP` v1 envelope is 64 bytes, little-endian:

| Offset | Size | Field |
|---:|---:|---|
| 0 | 8 | Magic: `Y7FDTDMP` |
| 8 | 2 | Version: 1 |
| 10 | 2 | Header size: 64 |
| 12 | 8 | Raw FDT payload length |
| 20 | 4 | Payload CRC32 |
| 24 | 32 | Payload SHA-256 |
| 56 | 8 | Reserved, all zero |
| 64 | N | Original FDT bytes, unchanged |

Parse and produce a JSON inventory:

```sh
python3 scripts/fdt_dump.py \
  --input live-fdt.y7fdt \
  --json-out live-fdt.summary.json
```

The parser checks envelope magic/version/header length, exact file length, CRC32, SHA-256, FDT magic/totalsize/block bounds, and each `reg` tuple's cell widths. It reports every root-level memory bank and every static child of `/reserved-memory` separately; it does not merge adjacent banks or infer dynamic reservations.

## Safety gates

- The known `dram-size=0xC000000000` (768 GiB) placeholder is rejected by the ADT builder.
- Passing the placeholder guard does **not** prove a span is valid or contiguous.
- Do not change `MemoryMapLib.c`, `dram-base`, `dram-size`, `owned_memory_size`, or XNU physmap from a capacity figure alone.
- Dynamic `/reserved-memory` nodes that specify `size` rather than `reg` are not yet resolved by the host inventory. Keep them marked unresolved until the live FDT and allocator semantics are reviewed.
- The first accepted capture must be preserved byte-for-byte together with its SHA-256, OneSend receiver export, device build ID, and capture date.

## Dynamic reserved-memory handling

The host inventory distinguishes two forms under `/reserved-memory`:

- Static reservations with `reg` are emitted in `reserved_memory[]` as physical base/size spans.
- Dynamic reservations with `size` are emitted in `dynamic_reserved_memory[]`. The report preserves requested size, optional power-of-two alignment, optional `alloc-ranges`, and `no-map`/`reusable` flags.

A dynamic reservation is always marked `resolved=false`. Its `size` and `alloc-ranges` describe allocation constraints, not the final physical address. The host parser does not emulate UEFI/ABL allocation, resolve placement, merge it into a DRAM bank, or subtract it from XNU usable memory. A live allocator result or an authoritative post-allocation FDT is required before assigning an address.

Malformed cell widths, zero sizes, invalid allocation spans, and non-power-of-two alignment fail parsing. Do not convert a dynamic reservation into a guessed static `reg` entry.

## CPU topology and timebase evidence

The current `scripts/fdt_dump.py` summary also reports:

- `cpu_topology.cpus[]`: enabled state, raw MPIDR affinity, decoded Aff0–Aff3, compatible strings, and an explicit `unixnu,cluster-type` only if the FDT contains it.
- `duplicate_mpidr_affinities`, missing CPU `reg`, and `topology_valid`. Duplicate values are reported as errors; they are never normalized or rewritten.
- `timebase.sources[]`: exact node path and raw value for `timebase-frequency` and `clock-frequency`, kept as separate properties.
- `timebase.cntfrq_el0.available_in_fdt=false`: `CNTFRQ_EL0` is a CPU system register and requires a separate live register read. Do not infer it from an FDT property or the DVFS XO constant.

For Y7-ADT-02 acceptance, repeat the raw capture twice during the same boot and require identical payload SHA-256 values before treating the FDT as stable evidence. Then require every enabled CPU to have a unique MPIDR `reg`, preserve all memory banks/reserved-memory entries, and record the timer properties without selecting a timebase override by guesswork. The source-level expected MPIDR list is only a comparison reference.

The synthetic `minimal_dtb()` path in `scripts/build_vendor_boot_b.py` is not an acceptable substitute for this capture.
