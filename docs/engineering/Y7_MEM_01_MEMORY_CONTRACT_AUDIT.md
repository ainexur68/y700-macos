# Y7-MEM-01 — UEFI / DarwinBoot / XNU memory contract audit

- Date: 2026-12-23
- Baseline: `main` at `21722038f418ecab5ff6afab62bec128e69169db`
- Scope: source/configuration audit only; no device access and no address-map changes.
- Status: **STATIC AUDIT INCOMPLETE — live FDT and pinned runtime-semantics verification remain blockers.**

## 1. Evidence-backed facts at this baseline

### UEFI memory descriptors

`MemoryMapLib.c` declares 50 non-overlapping descriptors. The board checker validates descriptor count, unique names, positive/non-overflowing extents, pairwise non-overlap, selected critical addresses, and that `Conv` descriptors do not overlap eight named protected intervals.

The relevant high DDR descriptors are:

| Descriptor | Physical interval | UEFI kind |
|---|---:|---|
| RAM_Mid0 | [0x880000000, 0x8AFB0000) | Conv |
| RAM_Mid1 | [0x8B0000000, 0x8B9F0000) | Conv |
| RAM_High | [0x8C0000000, 0xA00000000) | Conv |

The two mid descriptors total 922 MiB; RAM_High is exactly 5 GiB. The source comments and `PLATFORM_MEMORY_MAP.md` identify these as provisional/inherited ranges pending a clean live FDT. The checker explicitly reports `hardware_qualified: false`.

### Board ADT policy inputs

Both the normal and `xnu-early-minimal` board profiles currently declare:

- `owned_memory_size = 0x140000000` (5 GiB)
- `owned_memory_excluded_ranges = 64`
- `owned_memory_outside_ranges = 64`
- `owned_memory_outside_reserved = [0xa6100000:0xf00000, 0xd0000000:0x10000]`

The first outside-reserved interval exactly matches `DBI_Dump` in the UEFI descriptor table, which is `NoHob / MMAP_IO`, not a `Conv` descriptor. The second interval has no corresponding named entry in the current 50-entry `MemoryMapLib.c` table. That is a cross-layer fact requiring explicit semantic justification; it must not be silently treated as a conventional-memory bank or a normal UEFI reservation.

### DarwinBoot / XNU handoff boundary

The repository's DarwinBoot execution audit documents a 5 GiB window, `boot_args.physBase` / `memSize`, and runtime population of ADT excluded/outside tables from the memory map accepted at `ExitBootServices`. It also records the pinned DarwinBoot handoff as a one-way `br x1` after `ExitBootServices`.

The existing memory-map report identifies `dram-base=0x80000000` plus `dram-size=0xC000000000` as an erroneous 768 GiB envelope. Its documented risk is that XNU's global DRAM-range predicate can classify non-DRAM reservations/MMIO as DRAM. This value must remain a hard failure; do not replace it with a guessed 12 GiB contiguous range.

## 2. Contract distinctions — do not collapse these concepts

1. **UEFI descriptor type** answers what UEFI exposes as ConventionalMemory, reserved memory, MMIO, or another EFI type at the firmware handoff.
2. **DarwinBoot window** is the bounded allocation/placement region used to construct the kernel handoff. Its size is not proof of total installed RAM or of all physical memory available to XNU.
3. **XNU boot_args physBase/memSize** describe the bootstrap memory window handed to XNU. They are not interchangeable with the full hardware DRAM topology.
4. **ADT excluded ranges** and **outside-reserved ranges** are separate inputs with distinct names and capacities. Their precise selection/adoption semantics must be verified against the exact pinned UniXNU and DarwinBoot implementations before any range is added, removed, or reclassified.
5. **ADT dram-base/dram-size** describe a global DRAM envelope used by XNU address classification. A broad envelope crossing holes, MMIO, or reserved ranges is unsafe even if the bootstrap window itself is only 5 GiB.

## 3. Findings and required closure

| Finding | Evidence | Required action |
|---|---|---|
| RAM_High is 5 GiB and matches `owned_memory_size`; RAM_Mid0/1 are also UEFI ConventionalMemory | Board config + MemoryMapLib source | Verify from pinned DarwinBoot/UniXNU code whether owned size constrains only the main window or participates in other selection logic. Do not assume all three Conv extents are adopted. |
| `0xa6100000:0xf00000` matches DBI_Dump; `0xd0000000:0x10000` is absent from the UEFI descriptor table | Board config + MemoryMapLib source | Trace how outside-reserved entries are validated and adopted, and identify the authoritative owner/source for the D0000000 interval. Keep the existing value unchanged until justified. |
| Excluded/outside arrays are sized to 64 entries each | Board config | Verify exact pinned runtime tuple format, terminator/empty-slot rules, overlap rules, and behavior when capacity is exhausted. |
| The 768 GiB DRAM envelope is unsafe | Existing XNU source audit in PLATFORM_MEMORY_MAP | Keep hard-fail gate; correct only from authoritative physical DRAM bank data, not installed-capacity arithmetic. |
| Dynamic reserved-memory requests are parsed but unresolved | FDT parser implementation/tests and Y7-MEM-01 backlog | Require post-allocation live FDT or authoritative allocator output before treating dynamic reservations as physical intervals. |
| UEFI memory descriptors are provisional for portions of the low map and high bank layout | MemoryMapLib comments + platform report | Obtain two clean matching live FDT captures and reconcile `/memory`, `/reserved-memory`, EFI descriptors, and the actual DarwinBoot ExitBootServices map. |

## 4. Safe invariants for the next implementation step

- Keep all current physical addresses unchanged until the pinned implementation semantics and device FDT evidence are available.
- Add host checks only for source-provable invariants: exact range arithmetic, descriptor overlap, profile parity, and exact mapping of declared outside-reserved intervals to reviewed owner records.
- Do not require every outside-reserved range to be a UEFI descriptor: the current D0000000 entry demonstrates that this assumption is not established.
- Do not derive a physical address for a dynamic `size` reservation from `alloc-ranges`; it remains unresolved until allocation is observed.
- Do not equate EFI ConventionalMemory with XNU-usable memory without following the exact DarwinBoot/UniXNU/XNU transformation.
- Keep device qualification false until a clean live FDT, accepted EFI memory map, and XNU-side memory diagnostics are captured.

## 5. Next source-level closure

1. Read the exact pinned UniXNU/DarwinBoot implementation for `owned_memory_size`, `owned_memory_excluded_ranges`, `owned_memory_outside_ranges`, `owned_memory_outside_reserved`, and ADT `dram-base/dram-size` handling.
2. Trace how DarwinBoot constructs the excluded/outside tables from the final EFI memory map and how UniXNU's XNU patch consumes them.
3. Add a regression fixture for the two current outside-reserved entries, including the intentionally non-descriptor D0000000 interval, only after the source semantics are established.
4. Keep the native XNU build independent of strict prelink and large IPSW/kernelcache inputs.
