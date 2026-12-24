import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from artifacts.tb321fu_s4.verify_independent_recovery import validate


class IndependentRecoveryGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.evidence = self.root / "recovery-evidence.txt"
        self.evidence.write_text("host-controlled recovery self-test: PASS\n", encoding="utf-8")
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
            "device_instance_fingerprint": "sha256:device-instance-fingerprint",
            "evidence_path": "recovery-evidence.txt",
            "evidence_sha256": hashlib.sha256(self.evidence.read_bytes()).hexdigest(),
        }

    def tearDown(self):
        self.tmp.cleanup()

    def write(self):
        self.proof.write_text(json.dumps(self.data), encoding="utf-8")

    def test_accepts_verified_edl_bootrom_channel(self):
        self.write()
        self.assertEqual(validate(self.proof)["status"], "PASS")

    def test_rejects_adb_as_recovery_channel(self):
        self.data["channel"] = "adb"
        self.write()
        with self.assertRaisesRegex(ValueError, "not independent"):
            validate(self.proof)

    def test_rejects_unverified_9008_identity(self):
        self.data["device_identity_verified"] = False
        self.write()
        with self.assertRaisesRegex(ValueError, "device_identity_verified"):
            validate(self.proof)

    def test_rejects_missing_external_evidence(self):
        self.data["evidence_path"] = "missing.txt"
        self.write()
        with self.assertRaisesRegex(ValueError, "does not exist"):
            validate(self.proof)

    def test_rejects_evidence_hash_mismatch(self):
        self.data["evidence_sha256"] = "0" * 64
        self.write()
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            validate(self.proof)


if __name__ == "__main__":
    unittest.main()
