#!/usr/bin/env python3
"""Fail-closed validation for the external, host-only B3 input artifact."""
from __future__ import annotations
import argparse, hashlib, json, struct
from pathlib import Path
from urllib.parse import urlparse
from scripts import fdt_dump

SCHEMA = 1
STOCK_VENDOR_BOOT_BYTES = 100_663_296
EXPECTED_FIRMWARE_BUILD = "TB321FU_CN_OPEN_USER_Q00002.0_W_ZUI_17.5.10.184_ST_260208"
ALLOWED_SOURCE_HOSTS = {"4pda.to", "ota-cdn.lenovo.com", "mirrors.lolinet.com"}
EXPECTED_FILES = {
    "stock_vendor_boot_b": "stock-vendor_boot_b.img",
    "live_fdt": "tb321fu-live-r1.y7fdt",
    "cntfrq": "tb321fu-cntfrq-r1.json",
}

def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()

def validate_bundle(root: Path) -> dict:
    root = root.resolve(strict=True)
    manifest_path = root / "input-manifest.json"
    require(manifest_path.is_file(), "input-manifest.json is missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    require(manifest.get("schema") == SCHEMA, "unsupported input-manifest schema")
    require(manifest.get("board") == "tb321fu", "input bundle board must be tb321fu")
    require(manifest.get("firmware_build") == EXPECTED_FIRMWARE_BUILD,
            f"firmware_build must be {EXPECTED_FIRMWARE_BUILD}")
    source_url = manifest.get("stock_vendor_boot_source")
    require(isinstance(source_url, str) and urlparse(source_url).scheme == "https",
            "stock_vendor_boot_source must be an HTTPS URL")
    require(urlparse(source_url).hostname in ALLOWED_SOURCE_HOSTS,
            "stock vendor_boot source host is not allow-listed")
    components = manifest.get("components")
    require(isinstance(components, dict) and set(components) == set(EXPECTED_FILES),
            "components must contain exactly stock_vendor_boot_b, live_fdt, and cntfrq")
    paths: dict[str, Path] = {}
    for key, expected_name in EXPECTED_FILES.items():
        item = components[key]
        require(isinstance(item, dict), f"{key} metadata must be an object")
        filename = item.get("file")
        require(filename == expected_name, f"{key} file must be named {expected_name}")
        path = (root / filename).resolve(strict=True)
        require(path.parent == root and path.is_file(), f"{key} path is invalid")
        size = path.stat().st_size
        require(type(item.get("bytes")) is int and item["bytes"] == size,
                f"{key} byte count mismatch")
        expected_hash = item.get("sha256")
        require(isinstance(expected_hash, str) and len(expected_hash) == 64
                and all(char in "0123456789abcdef" for char in expected_hash),
                f"{key} sha256 must be lowercase hexadecimal")
        require(sha256_file(path) == expected_hash, f"{key} SHA-256 mismatch")
        paths[key] = path
    stock = paths["stock_vendor_boot_b"]
    require(stock.stat().st_size == STOCK_VENDOR_BOOT_BYTES,
            f"stock vendor_boot_b must be {STOCK_VENDOR_BOOT_BYTES} bytes")
    with stock.open("rb") as stream:
        header = stream.read(4096)
    require(header[:8] == b"VNDRBOOT", "stock vendor_boot magic is invalid")
    version, page_size = struct.unpack_from("<2I", header, 8)
    require(version == 4 and page_size == 4096,
            "stock vendor_boot must use header v4 and 4096-byte pages")
    _raw_fdt, fdt_summary = fdt_dump.load_live_fdt_capture(paths["live_fdt"])
    require(bool(fdt_summary.get("memory_banks")), "live-FDT has no enabled memory banks")
    topology = fdt_summary.get("cpu_topology") or {}
    require(topology.get("topology_valid") is True, "live-FDT CPU topology is invalid")
    cntfrq = json.loads(paths["cntfrq"].read_text(encoding="utf-8"))
    require(type(cntfrq.get("cntfrq_el0_hz")) is int
            and cntfrq["cntfrq_el0_hz"] == 19_200_000,
            "CNTFRQ_EL0 must match the measured TB321FU value 19200000 Hz")
    require(cntfrq.get("fdt_sha256") == fdt_summary["fdt_sha256"],
            "CNTFRQ JSON FDT SHA-256 does not match the live-FDT capture")
    return {
        "schema": SCHEMA, "board": "tb321fu",
        "firmware_build": manifest["firmware_build"],
        "stock_vendor_boot_source": source_url,
        "stock_vendor_boot_b": {"bytes": stock.stat().st_size,
            "sha256": components["stock_vendor_boot_b"]["sha256"],
            "header_version": version, "page_size": page_size},
        "live_fdt": {"bytes": paths["live_fdt"].stat().st_size,
            "capture_sha256": components["live_fdt"]["sha256"],
            "fdt_sha256": fdt_summary["fdt_sha256"],
            "memory_banks": fdt_summary["memory_banks"], "cpu_topology": topology},
        "cntfrq_el0_hz": cntfrq["cntfrq_el0_hz"], "checks": "PASS",
    }

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = validate_bundle(args.input_dir)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, KeyError, json.JSONDecodeError, fdt_dump.FdtDumpError) as error:
        parser.exit(1, f"REFUSED: invalid B3 input bundle: {error}\n")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
