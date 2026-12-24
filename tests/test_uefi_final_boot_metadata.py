#!/usr/bin/env python3
"""Regression tests for final UEFI boot-image metadata."""
from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "port/tb321fu/tools"))
from ci_firmware import finalize_uncompressed_boot_metadata


class FinalBootMetadataTests(unittest.TestCase):
    def test_kernel_hash_describes_final_uncompressed_payload(self) -> None:
        payload = bytearray(4096)
        payload[56:60] = b"ARMd"
        payload[0x10:0x18] = (4096).to_bytes(8, "little")
        final_image = b"ANDROID!" + bytes(payload)
        meta = {"kernel_sha256": "stale-gzip-digest"}

        result = finalize_uncompressed_boot_metadata(meta, bytes(payload), final_image, 688)

        self.assertEqual(result["kernel_sha256"], hashlib.sha256(payload).hexdigest())
        self.assertNotEqual(result["kernel_sha256"], "stale-gzip-digest")
        self.assertEqual(result["kernel_compression"], "none")
        self.assertEqual(result["shim_bytes"], 688)
        self.assertEqual(result["image_sha256"], hashlib.sha256(final_image).hexdigest())
        self.assertEqual(result["image_bytes"], len(final_image))

    def test_rejects_payload_without_bootshim_header(self) -> None:
        with self.assertRaisesRegex(ValueError, "ARM64 image header"):
            finalize_uncompressed_boot_metadata({}, b"x" * 128, b"image", 0)


if __name__ == "__main__":
    unittest.main()
