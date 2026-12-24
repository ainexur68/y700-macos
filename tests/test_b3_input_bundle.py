#!/usr/bin/env python3
from __future__ import annotations
import hashlib, json, tempfile, unittest
from pathlib import Path
from scripts import build_vendor_boot_b, fdt_dump
from scripts.verify_b3_input_bundle import (
    LOCAL_EDL_PINNED_SHA256,
    LOCAL_EDL_SOURCE,
    validate_bundle,
    verify_local_edl_provenance,
)

STOCK_BYTES = 100_663_296
BUILD = "TB321FU_CN_OPEN_USER_Q00002.0_W_ZUI_17.5.10.184_ST_260208"

def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def fixture_fdt() -> bytes:
    return build_vendor_boot_b.fdt_blob({
        "name": "", "props": {"#address-cells": 2, "#size-cells": 2},
        "children": [
            {"name": "memory@880000000", "props": {
                "device_type": "memory", "reg": [0x8, 0x80000000, 0, 0x2F900000]}},
            {"name": "cpus", "props": {
                "#address-cells": 2, "#size-cells": 0, "timebase-frequency": 19_200_000},
             "children": [
                 {"name": "cpu@0", "props": {
                     "device_type": "cpu", "compatible": "arm,armv8", "reg": [0, 0]}},
                 {"name": "cpu@100", "props": {
                     "device_type": "cpu", "compatible": "arm,armv8", "reg": [0, 0x100]}},
             ]},
        ],
    })

class B3InputBundleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="tb321fu-b3-inputs-")
        self.root = Path(self.temp.name)
        stock = self.root / "stock-vendor_boot_b.img"
        with stock.open("wb") as stream:
            header = bytearray(4096)
            header[:8] = b"VNDRBOOT"
            header[8:16] = (4).to_bytes(4, "little") + (4096).to_bytes(4, "little")
            stream.write(header)
            stream.truncate(STOCK_BYTES)
        live = self.root / "tb321fu-live-r1.y7fdt"
        live.write_bytes(fdt_dump.pack_dump(fixture_fdt()))
        _raw, summary = fdt_dump.load_live_fdt_capture(live)
        cntfrq = self.root / "tb321fu-cntfrq-r1.json"
        cntfrq.write_text(json.dumps({
            "cntfrq_el0_hz": 19_200_000, "fdt_sha256": summary["fdt_sha256"]}))
        self.manifest_path = self.root / "input-manifest.json"
        self.write_manifest()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_manifest(self) -> None:
        files = {"stock_vendor_boot_b": "stock-vendor_boot_b.img",
                 "live_fdt": "tb321fu-live-r1.y7fdt",
                 "cntfrq": "tb321fu-cntfrq-r1.json"}
        components = {}
        for key, filename in files.items():
            path = self.root / filename
            components[key] = {"file": filename, "bytes": path.stat().st_size,
                               "sha256": digest(path)}
        manifest = {"schema": 1, "board": "tb321fu", "firmware_build": BUILD,
            "stock_vendor_boot_source": "https://4pda.to/forum/index.php?showtopic=1098114&st=2100",
            "components": components}
        self.manifest_path.write_text(json.dumps(manifest))

    def test_valid_bundle_passes_and_reports_measured_inputs(self) -> None:
        report = validate_bundle(self.root)
        self.assertEqual(report["checks"], "PASS")
        self.assertEqual(report["cntfrq_el0_hz"], 19_200_000)
        self.assertEqual(report["stock_vendor_boot_b"]["header_version"], 4)
        self.assertTrue(report["live_fdt"]["memory_banks"])

    def test_hash_mismatch_fails_closed(self) -> None:
        manifest = json.loads(self.manifest_path.read_text())
        manifest["components"]["live_fdt"]["sha256"] = "0" * 64
        self.manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            validate_bundle(self.root)

    def test_cntfrq_must_match_fdt_hash(self) -> None:
        cntfrq = self.root / "tb321fu-cntfrq-r1.json"
        cntfrq.write_text(json.dumps({"cntfrq_el0_hz": 19_200_000, "fdt_sha256": "f" * 64}))
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "does not match"):
            validate_bundle(self.root)

    def test_untrusted_firmware_source_is_rejected(self) -> None:
        manifest = json.loads(self.manifest_path.read_text())
        manifest["stock_vendor_boot_source"] = "https://example.invalid/vendor_boot.zip"
        self.manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "not allow-listed"):
            validate_bundle(self.root)

    def test_pinned_local_edl_provenance_matches_repo_checksums(self) -> None:
        repo_root = Path(__file__).resolve().parents[1]
        self.assertIn(
            f"{LOCAL_EDL_PINNED_SHA256}  partitions/vendor_boot_b.img",
            (repo_root / "docs/b3-stock-vendor-boot.sha256").read_text(encoding="utf-8").splitlines())
        provenance = verify_local_edl_provenance(repo_root, LOCAL_EDL_PINNED_SHA256)
        self.assertEqual(provenance["source_type"], "local-edl-backup")
        self.assertEqual(provenance["pinned_sha256"], LOCAL_EDL_PINNED_SHA256)
        with self.assertRaisesRegex(ValueError, "on-chip-verified EDL backup"):
            verify_local_edl_provenance(repo_root, "0" * 64)

    def test_local_edl_source_requires_pinned_stock_hash(self) -> None:
        manifest = json.loads(self.manifest_path.read_text())
        manifest["stock_vendor_boot_source"] = LOCAL_EDL_SOURCE
        self.manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "on-chip-verified EDL backup"):
            validate_bundle(self.root)

    def test_unknown_local_source_is_rejected(self) -> None:
        manifest = json.loads(self.manifest_path.read_text())
        manifest["stock_vendor_boot_source"] = "local-edl-backup:unreviewed/SHA256SUMS.txt#vendor_boot_b.img"
        self.manifest_path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "HTTPS URL or pinned local EDL backup"):
            validate_bundle(self.root)

if __name__ == "__main__":
    unittest.main()
