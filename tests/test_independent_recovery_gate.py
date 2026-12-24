import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.verify_independent_recovery import validate


class IndependentRecoveryGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.evidence = self.root / "recovery-evidence.json"
        self.proof = self.root / "proof.json"
        self.data = {
            "status": "PASS",
            "device_model": "TB321FU",
            "channel": "qualcomm_edl_bootrom",
            "independent_of_normal_boot": True,
            "host_controlled": True,
            "preflight_tested": True,
            "device_identity_verified": True,
            "read_only": True,
            "device_instance_fingerprint": "sha256:" + "a" * 64,
            "controller_id": "host-usb-controller-01",
            "trigger_method": "host-controlled read-only BootROM handshake",
            "triggered_at": "2026-12-24T06:00:00Z",
            "recovered_at": "2026-12-24T06:00:05Z",
            "recovery_state": "bootrom_ready",
            "evidence_path": "recovery-evidence.json",
        }
        self.observed = {
            "evidence_version": 1,
            "source": "host_controller",
            "device_model": "TB321FU",
            "channel": self.data["channel"],
            "controller_id": self.data["controller_id"],
            "device_instance_fingerprint": self.data["device_instance_fingerprint"],
            "trigger_method": self.data["trigger_method"],
            "triggered_at": self.data["triggered_at"],
            "recovered_at": self.data["recovered_at"],
            "recovery_state": self.data["recovery_state"],
            "trigger_observed": True,
            "recovery_observed": True,
            "target_device_correlated": True,
            "no_partition_writes": True,
        }

    def tearDown(self):
        self.tmp.cleanup()

    def write(self):
        self.evidence.write_text(json.dumps(self.observed), encoding="utf-8")
        self.data["evidence_sha256"] = hashlib.sha256(self.evidence.read_bytes()).hexdigest()
        self.proof.write_text(json.dumps(self.data), encoding="utf-8")

    def test_accepts_structured_host_captured_edl_evidence(self):
        self.write()
        result = validate(self.proof)
        self.assertEqual(result["status"], "PASS")
        self.assertTrue(result["captured_evidence"])

    def test_rejects_adb_as_recovery_channel(self):
        self.data["channel"] = "adb"
        self.write()
        with self.assertRaisesRegex(ValueError, "not independent"):
            validate(self.proof)

    def test_rejects_unverified_device_identity(self):
        self.data["device_identity_verified"] = False
        self.write()
        with self.assertRaisesRegex(ValueError, "device_identity_verified"):
            validate(self.proof)

    def test_rejects_unstructured_text_evidence(self):
        self.evidence.write_text("host-controlled recovery self-test: PASS", encoding="utf-8")
        self.data["evidence_sha256"] = hashlib.sha256(self.evidence.read_bytes()).hexdigest()
        self.proof.write_text(json.dumps(self.data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "structured JSON"):
            validate(self.proof)

    def test_rejects_evidence_that_does_not_correlate_target(self):
        self.observed["target_device_correlated"] = False
        self.write()
        with self.assertRaisesRegex(ValueError, "target_device_correlated"):
            validate(self.proof)

    def test_rejects_recovery_state_inconsistent_with_channel(self):
        self.data["recovery_state"] = "reset_acknowledged"
        self.write()
        with self.assertRaisesRegex(ValueError, "recovery_state is invalid"):
            validate(self.proof)

    def test_rejects_evidence_path_traversal(self):
        self.data["evidence_path"] = "../outside.json"
        self.write()
        with self.assertRaisesRegex(ValueError, "stay inside"):
            validate(self.proof)

    def test_rejects_evidence_hash_mismatch(self):
        self.write()
        self.data["evidence_sha256"] = "0" * 64
        self.proof.write_text(json.dumps(self.data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            validate(self.proof)


if __name__ == "__main__":
    unittest.main()
