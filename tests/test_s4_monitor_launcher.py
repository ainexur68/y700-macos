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
        expected = "f72bb52c4987214cb3a48e1e851a37e254d76eb313a2c64274af7010c4015628"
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
        self.assertIn("RUN_ID = 51604243367", script)
        self.assertIn("ARTIFACT_ID = 17775716609", script)
        self.assertIn('ARTIFACT_NAME = "tb321fu-b3-final-51604243367"', script)
        self.assertIn("EXPECTED_ZIP_SIZE = 114540844", script)
        self.assertIn("d2192f1e4a69aabccea6ee28f1ea0627175d95a59406d247c9f83aee8b3b3343", script)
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
        self.assertIn('XNU_LOSSLESS_STAGE', script)
        self.assertIn('lossless-log-verdict.json', script)
        self.assertIn('lossless_y7xnulg1', script)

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

    def test_stage2_and_stage4_use_relative_writes_under_existing_unc_dir(self):
        stage2 = (ROOT / "artifacts/tb321fu-s4/stage2_preflight.sh").read_text(encoding="utf-8")
        stage4 = (ROOT / "artifacts/tb321fu-s4/stage4_boot.sh").read_text(encoding="utf-8")
        # Git Bash resolves //wsl.localhost/... mkdir/redirection as a read-only
        # root, so scripts must cd into an existing dir and write relatively.
        for script in (stage2, stage4):
            self.assertNotIn('mkdir -p "$ROOT/', script)
            self.assertNotIn('> "$ROOT/', script)
            self.assertNotIn('> "$OUT_DIR/', script)
            self.assertNotIn('> "$RUN_DIR/', script)
            self.assertIn("LOGF='operations.log'", script)
        self.assertIn('cd "$ROOT" ||', stage2)
        self.assertIn('mkdir -p runs', stage2)
        self.assertIn('mkdir "runs/$RUN_TAG"', stage2)
        self.assertIn('(cd "$ROOT" && printf \'runs/%s\\n\' "$RUN_TAG" > current-run-dir.txt)', stage2)
        self.assertIn('cd "$RUN_DIR" ||', stage4)
        self.assertIn('mkdir -p stage4', stage4)
        self.assertIn("PSTORE_DIR='pstore-after'", stage4)
        self.assertIn('> monitor-process.log', stage4)

    def test_stage2_pstore_falls_back_closed_when_listing_denied(self):
        script = (ROOT / "artifacts/tb321fu-s4/stage2_preflight.sh").read_text(encoding="utf-8")
        self.assertIn("enumeration_method='direct_cat_console-ramoops-0'", script)
        self.assertIn("PSTORE_ENTRIES='console-ramoops-0'", script)
        self.assertIn("grep -vqE '^[A-Za-z0-9._-]+$'", script)
        self.assertIn("printf 'enumeration_method=%s\\n'", script)
        self.assertIn("grep -c ' bytes='", script)
        self.assertIn("printf 'snapshot_status=blocked\\n'", script)
        self.assertIn("printf 'snapshot_status=complete\\n'", script)
        self.assertIn('exit 6', script)
        # complete must be emitted only after the non-empty capture check.
        self.assertLess(script.index('snapshot_status=blocked'), script.index('snapshot_status=complete'))
        self.assertLess(script.index("grep -c ' bytes='"), script.index('snapshot_status=complete'))

    def test_stage4_pstore_capture_retries_through_observation_window(self):
        script = (ROOT / "artifacts/tb321fu-s4/stage4_boot.sh").read_text(encoding="utf-8")
        self.assertIn("entries='console-ramoops-0'", script)
        self.assertIn('capture_pstore_once "adb" || true', script)
        self.assertNotIn('for attempt in 1 2 3 4 5 6 7 8 9 10; do', script)
        self.assertIn('rm -f "$out" 2>/dev/null || true', script)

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
