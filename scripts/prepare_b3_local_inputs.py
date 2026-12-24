#!/usr/bin/env python3
"""Assemble the fail-closed B3 input bundle from recovered local TB321FU sources.

The stock vendor_boot_b.img comes from the on-chip SHA-256 verified 9008 EDL
backup of the TB321FU device; the live-FDT capture and CNTFRQ_EL0 reading come
from the matching zero-write pstore recovery. No binary firmware is committed
to Git -- this script regenerates the input bundle and its validation report
from the ignored local inputs.
"""
from __future__ import annotations
import argparse, json, shutil, struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import fdt_dump
from scripts.verify_b3_input_bundle import (
    EXPECTED_FIRMWARE_BUILD,
    LOCAL_EDL_SOURCE,
    STOCK_VENDOR_BOOT_BYTES,
    sha256_file,
    validate_bundle,
    verify_local_edl_provenance,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STOCK = REPO_ROOT / "backups/TB321FU-ZUXOS-1.5.10.184/partitions/vendor_boot_b.img"
DEFAULT_LIVE_FDT = REPO_ROOT / "inputs/livefdt/tb321fu-live-r1.y7fdt"
DEFAULT_CNTFRQ = REPO_ROOT / "inputs/livefdt/tb321fu-cntfrq-r1.json"
BUNDLE_FILES = {
    "stock_vendor_boot_b": "stock-vendor_boot_b.img",
    "live_fdt": "tb321fu-live-r1.y7fdt",
    "cntfrq": "tb321fu-cntfrq-r1.json",
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def prepare(stock: Path, live_fdt: Path, cntfrq: Path, output_dir: Path) -> dict:
    stock = stock.resolve(strict=True)
    live_fdt = live_fdt.resolve(strict=True)
    cntfrq = cntfrq.resolve(strict=True)
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    require(stock.stat().st_size == STOCK_VENDOR_BOOT_BYTES,
            "stock vendor_boot_b size does not match the 96 MiB partition")
    header = stock.read_bytes()[:4096]
    require(header[:8] == b"VNDRBOOT", "stock vendor_boot magic is invalid")
    version, page_size = struct.unpack_from("<2I", header, 8)
    require(version == 4 and page_size == 4096,
            "stock vendor_boot must use header v4 and 4096-byte pages")
    stock_sha256 = sha256_file(stock)
    verify_local_edl_provenance(REPO_ROOT, stock_sha256)

    _raw_fdt, summary = fdt_dump.load_live_fdt_capture(live_fdt)
    require(bool(summary.get("memory_banks")), "live-FDT has no enabled memory banks")
    require((summary.get("cpu_topology") or {}).get("topology_valid") is True,
            "live-FDT CPU topology is invalid")
    cntfrq_data = json.loads(cntfrq.read_text(encoding="utf-8"))
    require(cntfrq_data.get("cntfrq_el0_hz") == 19_200_000,
            "CNTFRQ_EL0 must be 19200000 Hz")
    require(cntfrq_data.get("fdt_sha256") == summary["fdt_sha256"],
            "CNTFRQ JSON does not match the unwrapped live-FDT SHA-256")

    sources = {
        "stock_vendor_boot_b": stock,
        "live_fdt": live_fdt,
        "cntfrq": cntfrq,
    }
    components = {}
    for key, filename in BUNDLE_FILES.items():
        destination = output_dir / filename
        if destination != sources[key]:
            shutil.copyfile(sources[key], destination)
        components[key] = {
            "file": filename,
            "bytes": destination.stat().st_size,
            "sha256": sha256_file(destination),
        }
    manifest = {
        "schema": 1,
        "board": "tb321fu",
        "firmware_build": EXPECTED_FIRMWARE_BUILD,
        "stock_vendor_boot_source": LOCAL_EDL_SOURCE,
        "components": components,
    }
    (output_dir / "input-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return validate_bundle(output_dir, REPO_ROOT)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock", type=Path, default=DEFAULT_STOCK)
    parser.add_argument("--live-fdt", type=Path, default=DEFAULT_LIVE_FDT)
    parser.add_argument("--cntfrq", type=Path, default=DEFAULT_CNTFRQ)
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / ".work/b3-inputs")
    parser.add_argument("--report", type=Path, default=REPO_ROOT / ".work/b3-input-validation.json")
    args = parser.parse_args()
    try:
        report = prepare(args.stock, args.live_fdt, args.cntfrq, args.output_dir)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, KeyError, json.JSONDecodeError, fdt_dump.FdtDumpError) as error:
        parser.exit(1, f"REFUSED: local B3 input preparation failed: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
