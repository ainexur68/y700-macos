#!/usr/bin/env python3
"""Safety and evidence-gate tests for the S5 supervised launcher scripts."""
from __future__ import annotations

import os
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "artifacts/tb321fu-s5-supervised"
PREFLIGHT = DIR / "s5_preflight.sh"
BOOT = DIR / "s5_boot.sh"
EXPECTED_SHA = "272003013e7e9980af3929a4bfccbc9da5011d25bb93cac8fa7cd961186cb562"
EXPECTED_SIZE = 40976384


class S5SupervisedLauncherTests(unittest.TestCase):
    def test_scripts_are_bound_to_the_same_pinned_candidate(self) -> None:
        self.assertRegex(EXPECTED_SHA, r"^[0-9a-f]{64}$")
        self.assertGreater(EXPECTED_SIZE, 0)
        for script in (PREFLIGHT, BOOT):
            text = script.read_text(encoding="utf-8")
            self.assertIn(f"EXPECTED_SHA={EXPECTED_SHA}", text)
            self.assertIn(f"EXPECTED_SIZE={EXPECTED_SIZE}", text)

    def test_preflight_requires_operator_before_device_queries(self) -> None:
        script = PREFLIGHT.read_text(encoding="utf-8")
        gate = script.index('read -r OPERATOR_CONFIRM')
        first_device_command = script.index('"$ADB" devices')
        self.assertLess(gate, first_device_command)
        self.assertIn('[ "$OPERATOR_CONFIRM" != "YES" ]', script)

    def test_boot_requires_operator_confirmation_immediately_before_boot(self) -> None:
        script = BOOT.read_text(encoding="utf-8")
        gate = script.index('read -r OPERATOR_CONFIRM')
        boot_command = script.index('"$FB" boot "$WIN_IMAGE"')
        self.assertLess(gate, boot_command)
        self.assertIn("fastboot boot NOT executed", script)
        self.assertIn("human operator confirmed physical presence", script)

    def test_monitor_starts_before_the_single_boot_command(self) -> None:
        script = BOOT.read_text(encoding="utf-8")
        self.assertLess(script.index("powershell.exe -NoProfile"), script.index('"$FB" boot "$WIN_IMAGE"'))
        self.assertIn("grep -q 'monitor_start'", script)
        self.assertIn("trap cleanup_monitor EXIT", script)
        self.assertIn('kill "$MONITOR_PID"', script)
        self.assertIn('wait "$MONITOR_PID"', script)

    def test_boot_has_no_persistent_write_or_automatic_reboot(self) -> None:
        script = BOOT.read_text(encoding="utf-8")
        for forbidden in (
            '"$FB" flash',
            '"$FB" erase',
            '"$FB" set_active',
            '"$FB" --set-active',
            '"$ADB" reboot',
            '"$ADB" -s "$SERIAL" reboot',
            'fastboot reboot',
            'reboot bootloader',
        ):
            self.assertNotIn(forbidden, script)
        self.assertEqual(script.count('"$FB" boot "$WIN_IMAGE"'), 1)

    def test_preflight_preserves_immutable_pstore_baseline(self) -> None:
        script = PREFLIGHT.read_text(encoding="utf-8")
        self.assertIn('RUN_DIR="$ROOT/runs/$RUN_TAG"', script)
        self.assertIn('PSTORE_BEFORE="$RUN_DIR/pstore-before"', script)
        self.assertIn("snapshot_status=complete", script)
        self.assertIn("snapshot_status=blocked", script)
        self.assertIn("exit 6", script)

    def test_preflight_audit_declares_s5_semantics(self) -> None:
        script = PREFLIGHT.read_text(encoding="utf-8")
        for field in (
            "candidate_purpose=s5-early-init-progression",
            "macos_userspace_boot_expected=false",
            "supervised_manual_recovery_required=true",
            "no_automatic_early_reset=true",
            "progression_expected=Y7XNULG1:armini:05,bsdini:06",
            "audit_result=PASS (single authorized zero-write temp boot only)",
        ):
            self.assertIn(field, script)

    def test_boot_verifies_s5_semantics_and_progression_evidence(self) -> None:
        script = BOOT.read_text(encoding="utf-8")
        for phrase in (
            "s5-early-init-progression-candidate",
            "s5-early-init-progression",
            "macos_userspace_boot_expected",
            "supervised_manual_recovery_required",
            "no_automatic_early_reset=true",
            "progression_expected=Y7XNULG1:armini:05,bsdini:06",
            "recover_frames",
            "progression-verdict.json",
            "armini_seq5_valid",
            "bsdini_seq6_valid",
            "s5_progression_pass",
            "s5_armini_seq5_found",
            "s5_bsdini_seq6_found",
            "s5_progression_verdict",
            'stage5-summary.txt',
            '[ "$MONITOR_STATUS" = "PASS" ] && [ "$S5_VERDICT" = "PASS" ]',
        ):
            self.assertIn(phrase, script)

    def test_boot_uses_fresh_stage5_directory_and_audit_binding(self) -> None:
        script = BOOT.read_text(encoding="utf-8")
        self.assertIn('OUT_DIR="$RUN_DIR/stage5"', script)
        self.assertIn('mkdir -p stage5', script)
        self.assertIn('[ -e "$OUT_DIR" ]', script)
        self.assertIn('image-verification.json', script)
        self.assertIn('image_sha256=$SHA', script)
        self.assertIn('grep -Fxq "candidate_purpose=s5-early-init-progression"', script)
        self.assertIn('grep -Fxq "no_automatic_early_reset=true"', script)

    def test_shell_syntax(self) -> None:
        bash = os.environ.get("CODEBUDDY_CODE_GIT_BASH_PATH") or "bash"
        for script in (PREFLIGHT, BOOT):
            subprocess.run([bash, "-n", str(script)], check=True)


if __name__ == "__main__":
    unittest.main()
