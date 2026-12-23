#!/usr/bin/env python3
"""Host tests for fail-closed CPU/timebase facts and vendor ADT generation."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from hardware_facts import (  # noqa: E402
    HardwareFactsError,
    validate_cpu_topology,
    validate_optional_timebase_frequency,
)


class HardwareFactsTests(unittest.TestCase):
    def test_unique_affinities_are_preserved_without_cluster_inference(self) -> None:
        result = validate_cpu_topology(
            [0x0, 0x100, 0x200],
            ["arm,cortex-a520", "arm,cortex-a520", "arm,cortex-a720"],
        )
        self.assertEqual([item["mpidr_affinity"] for item in result], [0, 0x100, 0x200])
        self.assertTrue(all(item["cluster_type"] is None for item in result))

    def test_duplicate_mpidr_is_rejected(self) -> None:
        with self.assertRaisesRegex(HardwareFactsError, "duplicate MPIDR"):
            validate_cpu_topology([0x100, 0x100], ["arm,cortex-a520", "arm,cortex-a520"])

    def test_missing_or_mismatched_cpu_facts_are_rejected(self) -> None:
        with self.assertRaisesRegex(HardwareFactsError, "required from a clean live FDT"):
            validate_cpu_topology(None, None)
        with self.assertRaisesRegex(HardwareFactsError, "one CPU compatible"):
            validate_cpu_topology([0x0, 0x100], ["arm,cortex-a520"])

    def test_invalid_affinity_width_is_rejected(self) -> None:
        with self.assertRaisesRegex(HardwareFactsError, "unsigned 64-bit"):
            validate_cpu_topology([-1], ["arm,cortex-a520"])
        with self.assertRaisesRegex(HardwareFactsError, "unsigned 64-bit"):
            validate_cpu_topology([1 << 64], ["arm,cortex-a520"])

    def test_cluster_type_must_be_explicit(self) -> None:
        with self.assertRaisesRegex(HardwareFactsError, "explicit P/E"):
            validate_cpu_topology([0x0], ["arm,cortex-a520"], ["big"])
        result = validate_cpu_topology([0x0], ["arm,cortex-a520"], ["E"])
        self.assertEqual(result[0]["cluster_type"], "E")

    def test_timebase_is_optional_but_never_guessed(self) -> None:
        self.assertIsNone(validate_optional_timebase_frequency(None))
        self.assertEqual(validate_optional_timebase_frequency(24_000_000), 24_000_000)
        with self.assertRaisesRegex(HardwareFactsError, "positive 32-bit"):
            validate_optional_timebase_frequency(0)
        with self.assertRaisesRegex(HardwareFactsError, "positive 32-bit"):
            validate_optional_timebase_frequency(1 << 32)

    def test_vendor_builder_has_no_synthetic_fallback(self) -> None:
        builder = (ROOT / "scripts/build_vendor_boot_b.py").read_text(encoding="utf-8")
        self.assertNotIn("affinities = [0x100, 0x100", builder)
        self.assertIn("synthetic DTB generation is disabled", builder)
        self.assertIn("cpu_affinities=None", builder)
        self.assertIn("timebase_frequency_hz=None", builder)


if __name__ == "__main__":
    unittest.main(verbosity=2)
