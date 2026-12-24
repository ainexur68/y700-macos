import ast
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class S4MonitorLauncherTests(unittest.TestCase):
    def test_wslpath_conversion_removes_only_carriage_returns(self):
        script = (ROOT / "artifacts/tb321fu-s4/stage4_boot.sh").read_text(encoding="utf-8")
        lines = [line for line in script.splitlines() if "wslpath -w" in line]
        self.assertEqual(len(lines), 3)
        for line in lines:
            self.assertIn(r"tr -d '\r'", line)
            self.assertNotIn(r"tr -d '\\r'", line)

    def test_monitor_is_reaped_on_early_exit(self):
        script = (ROOT / "artifacts/tb321fu-s4/stage4_boot.sh").read_text(encoding="utf-8")
        self.assertIn("trap cleanup_monitor EXIT", script)
        self.assertIn('kill "$MONITOR_PID"', script)
        self.assertIn('wait "$MONITOR_PID"', script)

    def test_monitor_uses_fresh_run_directory_without_overwriting_prior_evidence(self):
        script = (ROOT / "artifacts/tb321fu-s4/stage4_boot.sh").read_text(encoding="utf-8")
        self.assertIn('OUT_DIR="$RUN_DIR/stage4"', script)
        self.assertIn('[ -e "$OUT_DIR" ]', script)
        self.assertIn('grep -q \'monitor_start\' "$OUT_DIR/usb-monitor.log"', script)
        self.assertNotIn('rm -f "$ROOT/usb-monitor.log"', script)

    def test_stage2_and_stage4_are_bound_to_the_current_candidate(self):
        expected = "7666d946b41c9a751db3909474a8c5f4711e01f74da46cc66e589f469a0d340d"
        stage2 = (ROOT / "artifacts/tb321fu-s4/stage2_preflight.sh").read_text(encoding="utf-8")
        stage4 = (ROOT / "artifacts/tb321fu-s4/stage4_boot.sh").read_text(encoding="utf-8")
        verifier = (ROOT / "artifacts/tb321fu-s4/verify_image.py").read_text(encoding="utf-8")
        for script in (stage2, stage4, verifier):
            self.assertIn(expected, script)

    def test_image_verifier_reports_manifest_boot_args(self):
        script = (ROOT / "artifacts/tb321fu-s4/verify_image.py").read_text(encoding="utf-8")
        self.assertIn('"boot_args": args', script)
        self.assertIn('"boot_args_bytes": len(args.encode())', script)
        self.assertNotIn("cmdline = data[", script)

    def test_fetcher_pins_and_hash_verifies_the_exact_artifact_archive(self):
        script = (ROOT / "artifacts/tb321fu-s4/fetch_artifact.py").read_text(encoding="utf-8")
        self.assertIn("RUN_ID = 51574798665", script)
        self.assertIn("ARTIFACT_ID = 17763567633", script)
        self.assertIn('ARTIFACT_NAME = "tb321fu-b3-final-51574798665"', script)
        self.assertIn("EXPECTED_ZIP_SIZE = 114494246", script)
        self.assertIn("d0ff17912800e4d30cff4536b87ee42f54d1eaa5828584c791293d9ffb187398", script)
        self.assertIn("actual_zip_sha256 != EXPECTED_ZIP_SHA256", script)

    def test_stage4_requires_fresh_image_audit_and_pstore_baseline(self):
        script = (ROOT / "artifacts/tb321fu-s4/stage4_boot.sh").read_text(encoding="utf-8")
        self.assertIn('image-verification.json', script)
        self.assertIn('image_sha256=$SHA', script)
        self.assertIn('"$RUN_DIR/pstore-before/manifest.txt"', script)
        self.assertIn('"$RUN_DIR/pstore-before/$e"', script)
        self.assertIn('XNUMARK1 v2 stage=kprint', script)
        self.assertIn('XNU_KPRINT_MARKER=FOUND', script)
        self.assertIn('if [ "$total" -gt 0 ]; then', script)

    def test_stage2_preserves_immutable_per_run_evidence(self):
        script = (ROOT / "artifacts/tb321fu-s4/stage2_preflight.sh").read_text(encoding="utf-8")
        self.assertIn('RUN_DIR="$ROOT/runs/$RUN_TAG"', script)
        self.assertIn('PSTORE_BEFORE="$RUN_DIR/pstore-before"', script)
        self.assertIn('"$PSTORE_BEFORE/manifest.txt"', script)
        self.assertIn('current-run-dir.txt', script)
        self.assertIn('PREFLIGHT_IN_PROGRESS', script)
        self.assertNotIn('rm -f "$ROOT"/*.raw', script)

    def test_monitor_starts_before_the_single_boot_command(self):
        script = (ROOT / "artifacts/tb321fu-s4/stage4_boot.sh").read_text(encoding="utf-8")
        self.assertLess(script.index('powershell.exe -NoProfile'), script.index('"$FB" boot "$WIN_IMAGE"'))
        self.assertIn("grep -q 'monitor_start'", script)

    def test_s4_python_scripts_parse(self):
        for relative in (
            "artifacts/tb321fu-s4/fetch_artifact.py",
            "artifacts/tb321fu-s4/verify_image.py",
            "artifacts/tb321fu-s4/verify_next_candidate.py",
        ):
            source = (ROOT / relative).read_text(encoding="utf-8")
            ast.parse(source, filename=relative)

    def test_stage2_and_stage4_shell_syntax(self):
        for relative in (
            "artifacts/tb321fu-s4/stage2_preflight.sh",
            "artifacts/tb321fu-s4/stage4_boot.sh",
        ):
            subprocess.run(["bash", "-n", str(ROOT / relative)], check=True)

    def test_stage2_requires_interactive_operator_before_device_queries(self):
        script = (ROOT / "artifacts/tb321fu-s4/stage2_preflight.sh").read_text(encoding="utf-8")
        gate = script.index('read -r OPERATOR_CONFIRM')
        first_device_command = script.index('"$ADB" devices')
        self.assertLess(gate, first_device_command)
        self.assertIn('[ "$OPERATOR_CONFIRM" != "YES" ]', script)

    def test_stage4_requires_operator_confirmation_immediately_before_boot(self):
        script = (ROOT / "artifacts/tb321fu-s4/stage4_boot.sh").read_text(encoding="utf-8")
        gate = script.index('read -r OPERATOR_CONFIRM')
        boot_command = script.index('"$FB" boot "$WIN_IMAGE"')
        self.assertLess(gate, boot_command)
        self.assertIn('fastboot boot NOT executed', script)
        self.assertIn("human operator confirmed physical presence", script)


if __name__ == "__main__":
    unittest.main()
