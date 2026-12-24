#!/usr/bin/env python3
"""Host-side checks for console-ramoops channel noise diagnostics."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "port/tb321fu/scripts/analyze_pstore_noise.py"
spec = importlib.util.spec_from_file_location("analyze_pstore_noise", SCRIPT)
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)

PARSER = ROOT / "port/tb321fu/scripts/parse_xnu_early_log.py"
p_spec = importlib.util.spec_from_file_location("parse_xnu_early_log", PARSER)
p_mod = importlib.util.module_from_spec(p_spec)
sys.modules[p_spec.name] = p_mod
p_spec.loader.exec_module(p_mod)


def clean_ascii_prefix(size: int = 4096) -> bytes:
    return (b"BOOTSHIM 4.0 Build 2026-12-24\nSEC: HOB list\n" * (size // 45 + 1))[:size]


def inject_control_noise(raw: bytes, every: int = 10) -> bytes:
    out = bytearray(raw)
    for i in range(2, len(out), every):
        out[i] = 0x05
    return bytes(out)


class PstoreNoiseDiagnosticsTests(unittest.TestCase):
    def test_expected_record_matches_parser_protocol(self):
        ring = bytearray(0x200000)
        ring[:4] = b"DBGC"
        offset = 12
        for sequence, stage in mod.STAGES:
            rec = mod.expected_record(stage, sequence)
            self.assertEqual(len(rec), 42)
            ring[offset:offset + 42] = rec
            offset += 42
        ring[8:12] = (offset - 12).to_bytes(4, "little")
        parsed = p_mod.parse_ring(bytes(ring))
        self.assertTrue(parsed["ring_valid"])
        self.assertEqual(parsed["last_stage"], "bsdini")
        self.assertEqual(parsed["invalid_marker_records"], 0)
        self.assertEqual(parsed["diagnostic_code"], "Y7E0007")

    def test_clean_channel_with_valid_marker_is_recognized(self):
        raw = clean_ascii_prefix() + mod.expected_record("kprint", 4)
        result = mod.analyze(raw)
        self.assertEqual(result["channel_class"], "clean")
        self.assertEqual(result["exact_marker_count"], 1)
        self.assertEqual(result["checksum_valid_marker_count"], 1)
        self.assertEqual(result["verdict"], "marker_valid")
        self.assertFalse(result["evidence_upgrade_allowed"])
        self.assertTrue(result["exact_markers"][0]["checksum_valid"])

    def test_single_bit_flip_never_upgrades_to_valid_marker(self):
        rec = bytearray(mod.expected_record("kprint", 4))
        rec[14] ^= 0x01
        result = mod.analyze(clean_ascii_prefix() + bytes(rec))
        self.assertEqual(result["exact_marker_count"], 0)
        self.assertEqual(result["checksum_valid_marker_count"], 0)
        self.assertNotEqual(result["verdict"], "marker_valid")
        self.assertFalse(result["evidence_upgrade_allowed"])

    def test_channel_wide_noise_is_distinguished_from_marker_only_damage(self):
        clean = clean_ascii_prefix(8192)
        noisy = inject_control_noise(clean)
        result = mod.analyze(noisy)
        self.assertEqual(result["channel_class"], "corrupted")
        self.assertTrue(result["channel_wide_noise"])
        self.assertGreater(result["overall_stats"]["control_ratio"], 0.02)
        self.assertEqual(result["verdict"], "marker_absent_noisy_channel")
        self.assertFalse(result["evidence_upgrade_allowed"])
        self.assertEqual(len(result["closest_candidates"]), len(mod.STAGES))

    def test_empty_and_short_inputs_are_handled_without_exception(self):
        for raw in (b"", b"X", b"XNUMARK1", b"DBGC"):
            result = mod.analyze(raw)
            self.assertEqual(result["exact_marker_count"], 0)
            self.assertEqual(result["closest_candidates"], [])
            self.assertFalse(result["evidence_upgrade_allowed"])
            self.assertEqual(result["bytes"], len(raw))


if __name__ == "__main__":
    unittest.main(verbosity=2)
