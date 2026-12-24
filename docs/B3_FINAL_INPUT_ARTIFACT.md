# B3 final input artifact contract

The `TB321FU B3 final candidate (host-only)` workflow consumes an Actions artifact
named `tb321fu-b3-inputs` (or a caller-supplied name). The artifact must contain
these four files at its root:

- `input-manifest.json`
- `stock-vendor_boot_b.img`
- `tb321fu-live-r1.y7fdt`
- `tb321fu-cntfrq-r1.json`

The bundle must come from the TB321FU device and its matching CN ZUXOS
1.5.10.184 stock firmware. Do not synthesize or edit the live-FDT capture,
CNTFRQ reading, or stock partition image.

## Manifest schema

```json
{
  "schema": 1,
  "board": "tb321fu",
  "firmware_build": "TB321FU_CN_OPEN_USER_Q00002.0_W_ZUI_17.5.10.184_ST_260208",
  "stock_vendor_boot_source": "https://4pda.to/forum/index.php?showtopic=1098114&st=2100",
  "components": {
    "stock_vendor_boot_b": {
      "file": "stock-vendor_boot_b.img",
      "bytes": 100663296,
      "sha256": "<lowercase SHA-256>"
    },
    "live_fdt": {
      "file": "tb321fu-live-r1.y7fdt",
      "bytes": 1023697,
      "sha256": "<lowercase SHA-256>"
    },
    "cntfrq": {
      "file": "tb321fu-cntfrq-r1.json",
      "bytes": 123,
      "sha256": "<lowercase SHA-256>"
    }
  }
}
```

The byte counts above are schema examples; use actual immutable file sizes.
The source URL must either use HTTPS with one of the reviewed hosts (`4pda.to`,
`ota-cdn.lenovo.com`, or `mirrors.lolinet.com`) or be the exact pinned local EDL
backup identifier
`local-edl-backup:backups/TB321FU-ZUXOS-1.5.10.184/SHA256SUMS.txt#partitions/vendor_boot_b.img`.
The local EDL path additionally requires the stock image SHA-256 to match the
pinned record in `docs/b3-stock-vendor-boot.sha256` and, when present, the
on-chip-verified `SHA256SUMS.txt` entry; see `docs/B3_RECOVERED_INPUTS.md`.
The live-FDT file must be a Y7FDTDMP v1 capture. The CNTFRQ JSON must contain
`cntfrq_el0_hz: 19200000` and `fdt_sha256` equal to the unwrapped FDT digest.

The workflow independently checks file names, lengths, SHA-256, stock
vendor_boot v4 header and partition size, live-FDT memory banks/CPU topology,
and the CNTFRQ-to-FDT digest pairing before building anything.

## Workflow behavior and safety

- The workflow only downloads Actions artifacts and performs host-side builds.
- It creates the vendor_boot payload, ADT and provenance report, registers all
  components in the content-addressed cache, then runs
  `build_boot_payload_candidate.py --stage final --mode embed`.
- EDK2 BaseTools is pinned to commit
  `0f3867fa6ef0553e26c42f7d71ff6bdb98429742`; UniXNU remains pinned by
  `port/tb321fu/upstream.lock.json`.
- The result is a host-verified candidate, not proof of device execution.
  The workflow never connects to a tablet and never runs ADB or fastboot.
- Permanent partition writes, erase operations and slot changes are outside
  this workflow and remain prohibited.
