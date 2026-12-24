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

The complete current `SYS_MEM + Conv` set also includes low ranges `RAM_Low0`, `RAM_Low1`, `RAM_Low2`, `DXE_Heap`, and `RAM_Low3`. Those low conventional runs are relevant to DarwinBoot's outside table; they must not be omitted from the candidate-memory audit. `DBI_Dump` and two IMEM ranges have `MemoryType=Conv` in the descriptor source but `ResourceType=MMAP_IO`; the HOB/resource classification, not the MemoryType field alone, determines that they are not normal system-memory free runs. The board checker now distinguishes `SYS_MEM + Conv` from `MMAP_IO` and pins the full reviewed set.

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

## 4. Pinned implementation semantics now verified

Sources inspected at the exact pins in `port/tb321fu/upstream.lock.json`:

- UniXNU `0c1bac3d51a3009dca1708b15a5198f4b43d057a`, `scripts/unixnu/devicetree.py`
- DarwinBoot `5243c68ec332a227fe3680cd5da6d5a0e127035c`, `DarwinBootPkg/Driver/DarwinBoot.c`
- XNU profile patches in UniXNU `macos-27.3-26C5035r`: `window-memory-excluded-ranges.patch`, `window-outside-memory-adoption.patch`

### 4.1 `darwinboot-memory-size` and excluded ranges

The window length is not a fixed physical base. Pinned `DarwinWindowStart()` scans the final EFI map for a free ConventionalMemory run that can hold the allocated head at the kernel's required block offset, then ranks candidate spans by usable bytes inside the full window and breaks ties by lower physical address. Thus the 5 GiB `RAM_High` descriptor is the obvious full-usable 5 GiB candidate in the current source map, but the actual `boot_args.physBase` must be read from the selected runtime map/log; it is not encoded by `owned_memory_size`.


The ADT generator writes `darwinboot-memory-size` from `owned_memory_size`. When `darwinboot-memory-excluded` is present, DarwinBoot uses the span allocator: it chooses a window of that size, allocates only the head, then calculates excluded intervals from the final EFI memory map. `boot_args.MemorySizeActual` is set to `WindowSize - ExcludedBytes`.

The XNU excluded-range patch treats those intervals as holes **inside** the managed `boot_args.physBase/memSize` span. Excluded pages retain page-array positions but are not mapped in the physical aperture, are skipped by the boot allocator, never reach the free list, fail `pmap_valid_page()`, and are left out of `max_mem`/sane-size accounting. This is distinct from an EFI descriptor type and distinct from memory outside the span.

### 4.2 `darwinboot-memory-outside` and `outside-kept`

DarwinBoot's pinned `Boot()` calls `DarwinOutsideRanges()` on the final EFI map, with a minimum run of 64 KiB and 1 MiB alignment, and writes the result into `darwinboot-memory-outside`. It refreshes that table immediately before `ExitBootServices`; the accepted map is the one XNU consumes.

The XNU outside-adoption patch:
- accepts only listed runs whose base is at or above `gDramBase` and whose end is below `gPhysBase`;
- subtracts `darwinboot-memory-outside-kept` intervals from those free runs;
- adopts remaining pages one by one after VM startup, mapping and probing each page; a refused load stops adoption of the rest of that run;
- supports `memory-outside=0` as a runtime opt-out.

Therefore this table is not a second contiguous DRAM declaration and is not equivalent to the window's excluded table. EFI ConventionalMemory is only the candidate source; XNU's DRAM lower bound, window upper bound, kept intervals, and page probe all further constrain actual adoption.

### 4.3 Consequences for the two current outside-reserved entries

- `0xd0000000:0x10000` lies inside the current `DXE_Heap` descriptor `[0xb8000000, 0xd3000000)`, which is `Conv`. It is therefore a concrete use-case for `outside-kept`: if DarwinBoot lists the free run, XNU must leave this fixed-address subrange alone.
- `0xa6100000:0xf00000` is the current `DBI_Dump` descriptor, explicitly `NoHob / MMAP_IO`, not ConventionalMemory. It should not appear as a free run in DarwinBoot's outside table under the current descriptor map. Its presence in `outside-kept` is consequently redundant for this map; keep it for now, but flag it for review against the actual final EFI map rather than claiming it protects a current free run.

### 4.4 DRAM envelope and multi-bank limitation

The pinned UniXNU ADT generator reads root-level enabled `device_type = "memory"` nodes and currently requires exactly one such node with exactly one `reg` tuple. It derives `dram-base` and `dram-size` directly from that tuple. This implementation cannot faithfully encode a multi-bank physical topology as separate ranges; a source FDT with multiple banks is rejected by this generator rather than merged.

The XNU outside-adoption patch uses `gDramBase` as the lower bound for outside candidates. Other XNU code also consumes the global DRAM envelope for address classification. Thus the 768 GiB `dram-size` remains unsafe, and the installed 12 GiB capacity cannot be substituted for a contiguous `reg` size. Supporting multiple banks requires an explicit ADT/XNU representation change, not arithmetic in the current generator.

## 5. Safe invariants for the next implementation step

- Keep all current physical addresses unchanged until the pinned implementation semantics and device FDT evidence are available.
- Add host checks only for source-provable invariants: exact range arithmetic, descriptor overlap, profile parity, and exact mapping of declared outside-reserved intervals to reviewed owner records.
- Do not require every outside-reserved range to be a UEFI descriptor: the current D0000000 entry demonstrates that this assumption is not established.
- Do not derive a physical address for a dynamic `size` reservation from `alloc-ranges`; it remains unresolved until allocation is observed.
- Do not equate EFI ConventionalMemory with XNU-usable memory without following the exact DarwinBoot/UniXNU/XNU transformation.
- Keep device qualification false until a clean live FDT, accepted EFI memory map, and XNU-side memory diagnostics are captured.

## 6. Next source-level closure

1. Add fixtures that model final EFI ConventionalMemory runs and apply the pinned outside-kept subtraction semantics to both current entries.
2. Verify the exact EFI descriptor output produced by MemoryMapLib/HOB construction; in particular, confirm that the D0000000 subrange remains inside a free DXE_Heap run at ExitBootServices.
3. Design a truthful multi-bank ADT representation only after specifying the corresponding XNU consumer; do not widen the current single-reg generator's range.
4. Keep the native XNU build independent of strict prelink and large IPSW/kernelcache inputs.


## 2026-12-24 ADT memory-map verifier hardening

The B3 ADT build now validates the generated DarwinBoot memory-map properties against the pinned board contract, not only the source FDT ranges:

| ADT property | Expected contract | Current generated ADT |
| --- | --- | --- |
| `/chosen/dram-base` | selected high contiguous DRAM base | `0x8c0000000` |
| `/chosen/dram-size` | selected contiguous span | `0x240000000` (9 GiB) |
| `/chosen/darwinboot-memory-size` | DarwinBoot-owned window | `0x140000000` (5 GiB) |
| `darwinboot-memory-excluded` | 64 zeroed 16-byte slots | 1,024 B |
| `darwinboot-memory-outside` | 64 zeroed 16-byte slots | 1,024 B |
| `darwinboot-memory-outside-kept` | exact two board-configured ranges | 32 B |
| `memory-map/PackedRAMDisk` | zeroed packed-ramdisk descriptor | 16 B |
| `random-seed` | device-tree entropy field | 256 B |

The distinction between the 9 GiB contiguous DRAM span and the 5 GiB DarwinBoot-owned window is intentional: the former is the FDT memory region exposed to XNU; the latter is the bootloader-owned allocation window within it. The verifier now checks both values independently, the reserved-range bytes exactly, and the placeholder table lengths/content. A mismatch fails the ADT projection and therefore blocks B3 packaging.

**Capture freshness boundary:** the current build consumes the pinned `tb321fu-live-r1.y7fdt` capture (SHA-256 `6d507a2e0e0e25bcd1013ab85186e755b476b7f96674f73e925ece808c00cc2a`) and its paired CNTFRQ capture (SHA-256 `d2cefdb0ed3196b5c2a1dca422296be2a6bbf0eaefc91e91e7dda62ddfb28a6a`). CI verifies these files and their pairing; it does not query the physical tablet during the build. The capture is associated with firmware build `TB321FU_CN_OPEN_USER_Q00002.0_W_ZUI_17.5.10.184_ST_260208`. A firmware/bootloader change or new hardware evidence requires a fresh capture before treating this projection as current.
