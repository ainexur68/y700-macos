import unittest
from scripts.recovery_controller_contract import validate_trace


def valid_trace(simulated=True):
    actions = [
        ("IDENTIFY", {}), ("STATUS", {}), ("ALL_RELEASE", {}),
        ("USB_ISOLATE", {}), ("BUTTON_PULSE", {"button": "power", "duration_ms": 500}),
        ("ALL_RELEASE", {}), ("USB_CONNECT", {}), ("STATUS", {}), ("ALL_RELEASE", {}),
    ]
    return {
        "schema_version": 1, "simulated": simulated, "device_model": "TB321FU",
        "device_instance_fingerprint": "host-observed-device-instance-01",
        "controller": {"controller_id": "fixture-serial-001", "model": "fixture-prototype",
                       "firmware_version": "0.1.0",
                       "transport_instance": "USB\\VID_1234&PID_5678\\FIXTURE001"},
        "events": [{"sequence": i, "elapsed_ms": i * 100, "action": action, "ok": True, **extra}
                   for i, (action, extra) in enumerate(actions)],
    }


class RecoveryControllerContractTests(unittest.TestCase):
    def test_valid_simulator_trace_is_never_hardware_proof(self):
        result = validate_trace(valid_trace(True))
        self.assertEqual(result["status"], "STRUCTURALLY_VALID")
        self.assertFalse(result["hardware_attested"])
        self.assertFalse(result["eligible_for_independent_recovery_proof"])

    def test_even_non_simulated_self_report_is_not_proof(self):
        self.assertFalse(validate_trace(valid_trace(False))["eligible_for_independent_recovery_proof"])

    def test_rejects_forbidden_flash_command(self):
        data = valid_trace()
        data["events"][4] = {"sequence": 4, "elapsed_ms": 400, "action": "FLASH", "ok": True}
        with self.assertRaisesRegex(ValueError, "forbidden"):
            validate_trace(data)

    def test_rejects_unbounded_button_pulse(self):
        data = valid_trace()
        data["events"][4]["duration_ms"] = 1501
        with self.assertRaisesRegex(ValueError, "hard limit"):
            validate_trace(data)

    def test_rejects_non_allowlisted_button(self):
        data = valid_trace()
        data["events"][4]["button"] = "volume_down"
        with self.assertRaisesRegex(ValueError, "not allowlisted"):
            validate_trace(data)

    def test_rejects_button_pulse_while_usb_connected(self):
        data = valid_trace()
        data["events"][4], data["events"][6] = data["events"][6], data["events"][4]
        for index, event in enumerate(data["events"]):
            event["sequence"] = index
            event["elapsed_ms"] = index * 100
        with self.assertRaisesRegex(ValueError, "while USB is isolated"):
            validate_trace(data)

    def test_requires_all_release_at_end(self):
        data = valid_trace()
        data["events"][-1]["action"] = "STATUS"
        with self.assertRaisesRegex(ValueError, "end with ALL_RELEASE"):
            validate_trace(data)

    def test_rejects_failed_controller_acknowledgement(self):
        data = valid_trace()
        data["events"][3]["ok"] = False
        with self.assertRaisesRegex(ValueError, "did not acknowledge"):
            validate_trace(data)

    def test_rejects_non_monotonic_sequence(self):
        data = valid_trace()
        data["events"][5]["sequence"] = 2
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            validate_trace(data)


if __name__ == "__main__":
    unittest.main()
