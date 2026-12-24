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

    def test_stale_monitor_markers_are_removed_before_launch(self):
        script = (ROOT / "artifacts/tb321fu-s4/stage4_boot.sh").read_text(encoding="utf-8")
        cleanup = script.index('rm -f "$ROOT/usb-monitor.log"')
        launch = script.index("powershell.exe -NoProfile")
        self.assertLess(cleanup, launch)

    def test_monitor_starts_before_the_single_boot_command(self):
        script = (ROOT / "artifacts/tb321fu-s4/stage4_boot.sh").read_text(encoding="utf-8")
        self.assertLess(script.index('powershell.exe -NoProfile'), script.index('"$FB" boot "$WIN_IMAGE"'))
        self.assertIn('grep -q \'monitor_start\'', script)


    def test_stage2_requires_independent_recovery_proof_before_device_commands(self):
        script = (ROOT / "artifacts/tb321fu-s4/stage2_preflight.sh").read_text(encoding="utf-8")
        gate = script.index('python3 "$VALIDATOR" --proof "$PROOF"')
        first_device_command = script.index('"$ADB" devices')
        self.assertLess(gate, first_device_command)
        self.assertIn('BLOCKED: no verified host-controlled recovery path', script)

    def test_stage4_requires_independent_recovery_proof_before_fastboot(self):
        script = (ROOT / "artifacts/tb321fu-s4/stage4_boot.sh").read_text(encoding="utf-8")
        gate = script.index('python3 "$VALIDATOR" --proof "$PROOF"')
        first_device_command = script.index('"$FB" devices')
        boot_command = script.index('"$FB" boot "$WIN_IMAGE"')
        self.assertLess(gate, first_device_command)
        self.assertLess(gate, boot_command)
        self.assertIn('fastboot boot NOT executed', script)


if __name__ == "__main__":
    unittest.main()
