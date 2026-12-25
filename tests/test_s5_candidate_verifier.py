#!/usr/bin/env python3
"""Host-only tests for the independent S5 candidate verifier."""
from __future__ import annotations

import copy
import json
import struct
import tempfile
import unittest
from pathlib import Path

from scripts import verify_s5_candidate as verifier

REPO_COMMIT = "a" * 40


def _write_json(path: Path, value) -> bytes:
    raw = (json.dumps(value, indent=2) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return raw


def build_fixture(root: Path) -> tuple[Path, Path, dict, dict]:
    candidate = root / "candidate"
    prelink = root / "prelink"
    kernel = (b"XNU-KERNEL" + b"Y7XNULG1" + b"TB321FU-XNU-BOOT"
              + b"armini" + b"bsdini" + b"vfsini" + b"srcsto")
    payload_fat = b"FAT12" + kernel
    payload = b"packed-unxnfat1-payload-bytes"
    kernel_size = 64 + len(payload) + 16
    image = bytearray(4096 + 4096)
    struct.pack_into("<8sIIII", image, 0, b"ANDROID!", kernel_size, 0, 0, 1584)
    struct.pack_into("<I", image, 40, 4)
    image[4096 + 64:4096 + 64 + len(payload)] = payload
    image = bytes(image)

    kernel_sha = verifier.sha256_bytes(kernel)
    image_sha = verifier.sha256_bytes(image)
    payload_sha = verifier.sha256_bytes(payload)
    boot_args = "serial=3 disable-watchdogd=1 gpu-metal=0 dpu-scanout=0 wifi=0 bt=0"

    prelink_report = {
        "candidate_bytes": len(kernel),
        "candidate_sha256": kernel_sha,
        "mapping_complete": True,
        "missing": {},
        "stubbed": {},
        "stub_symbol": None,
        "runtime_qualified": False,
        "loadable": False,
        "missing_address_space": "output collection",
        "reference_sha256": None,
        "inputs": {"kernelcache_sha256": "b" * 64, "native_sha256": "c" * 64},
    }
    report_raw = _write_json(candidate / "staged/kernel-report/kernel.json", prelink_report)

    manifest = {
        "stage": verifier.S5_STAGE,
        "candidate_class": verifier.S5_CLASS,
        "candidate_purpose": verifier.S5_PURPOSE,
        "provisional": False,
        "provisional_blockers": [],
        "macos_userspace_boot_expected": False,
        "supervised_manual_recovery_required": True,
        "early_reset_checkpoint": copy.deepcopy(verifier.S5_EARLY_RESET_CHECKPOINT),
        "progression_evidence_expected": copy.deepcopy(verifier.S5_PROGRESSION_EVIDENCE),
        "device_boot_allowed": False,
        "device_operations": False,
        "flash_performed": False,
        "hardware_boot_verified": False,
        "inputs": {
            "kernel": {"bytes": len(kernel), "sha256": kernel_sha},
            "uefi_boot": {"sha256": "d" * 64},
        },
        "payload": {"boot_args": boot_args, "boot_args_bytes": len(boot_args.encode()),
                    "fat_sha256": verifier.sha256_bytes(payload_fat)},
        "embed_candidate": {
            "bytes": len(image),
            "sha256": image_sha,
            "kernel_size": kernel_size,
            "payload_offset_in_kernel": 64,
            "payload_bytes": len(payload),
            "payload_sha256": payload_sha,
            "headroom_to_96mib": verifier.ABL_BOOT_BUFFER_BYTES - len(image),
        },
        "gates": {
            "a2_live_fdt_adt": "PASS",
            "b1_b2_xnu_markers": "PASS",
            "prelinked_kernel": "PASS",
            "early_reset_checkpoint_contract": "PASS_DISABLED_SUPERVISED",
            "early_reset_checkpoint_boot_arg": None,
            "early_reset_checkpoint_stage": "disabled-supervised",
            "supervised_manual_recovery_required": True,
            "progress_lossless_stages": copy.deepcopy(verifier.S5_PROGRESSION_STAGES),
            "macos_userspace_boot_expected": False,
            "prelink_report": {"report_sha256": verifier.sha256_bytes(report_raw)},
            "kernel_source_binding": {
                "kernel_source_commit": REPO_COMMIT,
                "current_source_commit": REPO_COMMIT,
                "kernel_source_matches_repo": True,
            },
        },
    }
    _write_json(candidate / "candidate/manifest.json", manifest)
    (candidate / "candidate/tb321fu-boot-v4-embedded-payload.img").write_bytes(image)
    (candidate / "candidate/payload.fat").write_bytes(payload_fat)
    (prelink / "kernel").mkdir(parents=True, exist_ok=True)
    (prelink / "kernel/kernel.macho").write_bytes(kernel)
    components = {
        "board": "tb321fu",
        "profile": "macos-27.3-26C5035r",
        "components": {
            "kernel": {
                "artifact_type": "prelinked",
                "bytes": len(kernel),
                "sha256": kernel_sha,
                "source_commit": REPO_COMMIT,
                "version": "run-123",
            }
        },
    }
    _write_json(candidate / "components/component-manifest.json", components)

    _write_json(
        prelink / "build-result.json",
        {
            "stage": "prelinked",
            "bytes": len(kernel),
            "sha256": kernel_sha,
            "hardware_boot_verified": False,
            "prelink_skipped": False,
            "source_commit": "0" * 40,
        },
    )
    patches = verifier.S5_CAPTURE_CORE_PATCHES
    (prelink / "xnu-patches.list").write_text(
        "\n".join(f"/runner/patches/xnu/core/{name}" for name in patches) + "\n",
        encoding="utf-8",
    )
    _write_json(
        prelink / "xnu-inputs.json",
        {"patches": [{"path": f"/runner/patches/xnu/core/{name}", "sha256": "e" * 64}
                     for name in patches]},
    )
    return candidate, prelink, manifest, prelink_report


class S5CandidateVerifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="tb321fu-s5-verify-")
        self.root = Path(self._tmp.name)
        self.candidate, self.prelink, self.manifest, self.report = build_fixture(self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def verify(self, **kwargs):
        return verifier.verify_candidate(self.candidate, self.prelink, REPO_COMMIT, **kwargs)

    def test_valid_s5_candidate_passes_all_checks(self) -> None:
        result = self.verify(expected_image_sha256=self.manifest["embed_candidate"]["sha256"],
                             expected_image_bytes=self.manifest["embed_candidate"]["bytes"])
        self.assertTrue(result["all_pass"], result["failed_checks"])
        self.assertEqual(result["stage"], verifier.S5_STAGE)
        self.assertEqual(result["early_reset_tokens"], [])
        self.assertEqual(result["image_sha256"], self.manifest["embed_candidate"]["sha256"])
        self.assertIn("prelink_applied_all_s5_core_patches", result["checks"])

    def test_early_reset_boot_arg_is_rejected(self) -> None:
        manifest = copy.deepcopy(self.manifest)
        args = manifest["payload"]["boot_args"] + " tb321fu-early-reset=2"
        manifest["payload"]["boot_args"] = args
        manifest["payload"]["boot_args_bytes"] = len(args.encode())
        _write_json(self.candidate / "candidate/manifest.json", manifest)
        result = self.verify()
        self.assertFalse(result["all_pass"])
        self.assertIn("tb321fu-early-reset=2", result["early_reset_tokens"])
        self.assertIn("no_early_reset_boot_arg", result["failed_checks"])
        self.assertIn("no_early_reset_anywhere_in_manifest", result["failed_checks"])

    def test_stale_prelink_source_commit_is_rejected(self) -> None:
        result = verifier.verify_candidate(self.candidate, self.prelink, "b" * 40)
        self.assertFalse(result["all_pass"])
        self.assertIn("gate_kernel_source_binding", result["failed_checks"])
        self.assertIn("component_kernel_source_is_repo_commit", result["failed_checks"])

    def test_missing_0032_patch_is_rejected(self) -> None:
        names = [name for name in verifier.S5_CAPTURE_CORE_PATCHES if not name.startswith("0032")]
        (self.prelink / "xnu-patches.list").write_text(
            "\n".join(f"/runner/{name}" for name in names) + "\n", encoding="utf-8"
        )
        result = self.verify()
        self.assertFalse(result["all_pass"])
        self.assertIn("prelink_applied_all_s5_core_patches", result["failed_checks"])

    def test_s4_diagnostic_manifest_is_rejected(self) -> None:
        manifest = copy.deepcopy(self.manifest)
        manifest["stage"] = "b3-early-entry-diagnostic-candidate"
        manifest["candidate_purpose"] = "early-entry-diagnostic"
        manifest["early_reset_checkpoint"] = {
            "boot_arg": "tb321fu-early-reset=2",
            "stage": "immediately-after-kprint-marker",
            "action": "PSCI_SYSTEM_RESET",
            "macos_userspace_boot_expected": False,
        }
        _write_json(self.candidate / "candidate/manifest.json", manifest)
        result = self.verify()
        self.assertFalse(result["all_pass"])
        for name in ("s5_stage", "s5_purpose", "early_reset_checkpoint_disabled",
                     "no_early_reset_anywhere_in_manifest"):
            self.assertIn(name, result["failed_checks"])

    def test_expected_image_hash_mismatch_is_rejected(self) -> None:
        result = self.verify(expected_image_sha256="0" * 64)
        self.assertFalse(result["all_pass"])
        self.assertIn("sha256_exact", result["failed_checks"])

    def _write_capture_manifest(self, *, include_token: bool = True) -> None:
        manifest = copy.deepcopy(self.manifest)
        manifest["stage"] = verifier.S5_CAPTURE_STAGE
        manifest["candidate_class"] = verifier.S5_CAPTURE_CLASS
        manifest["candidate_purpose"] = verifier.S5_CAPTURE_PURPOSE
        manifest["early_reset_checkpoint"] = copy.deepcopy(verifier.S5_CAPTURE_EARLY_RESET_CHECKPOINT)
        args = manifest["payload"]["boot_args"]
        if include_token:
            args += " " + verifier.S5_CAPTURE_RESET_ARG
        manifest["payload"]["boot_args"] = args
        manifest["payload"]["boot_args_bytes"] = len(args.encode())
        manifest["gates"]["early_reset_checkpoint_contract"] = "PASS_CAPTURE_AFTER_BSDINI"
        manifest["gates"]["early_reset_checkpoint_boot_arg"] = verifier.S5_CAPTURE_RESET_ARG
        manifest["gates"]["early_reset_checkpoint_stage"] = verifier.S5_CAPTURE_RESET_STAGE
        _write_json(self.candidate / "candidate/manifest.json", manifest)

    def test_capture_mode_requires_capture_manifest_and_0033_patch(self) -> None:
        self._write_capture_manifest()
        result = verifier.verify_candidate(
            self.candidate, self.prelink, REPO_COMMIT, mode="capture")
        self.assertTrue(result["all_pass"], result["failed_checks"])
        self.assertEqual(result["mode"], "capture")
        self.assertEqual(result["early_reset_tokens"], [verifier.S5_CAPTURE_RESET_ARG])
        # The same capture manifest must fail the strict S5 progression mode.
        strict = self.verify()
        self.assertFalse(strict["all_pass"])
        for name in ("s5_stage", "s5_purpose", "early_reset_checkpoint_disabled",
                     "no_early_reset_boot_arg", "no_early_reset_anywhere_in_manifest"):
            self.assertIn(name, strict["failed_checks"])

    def test_capture_mode_rejects_missing_or_duplicate_reset_token(self) -> None:
        self._write_capture_manifest(include_token=False)
        result = verifier.verify_candidate(
            self.candidate, self.prelink, REPO_COMMIT, mode="capture")
        self.assertFalse(result["all_pass"])
        self.assertIn("capture_reset_boot_arg_exactly_once", result["failed_checks"])

        self._write_capture_manifest()
        manifest = json.loads((self.candidate / "candidate/manifest.json").read_text(encoding="utf-8"))
        manifest["payload"]["boot_args"] += " " + verifier.S5_CAPTURE_RESET_ARG
        manifest["payload"]["boot_args_bytes"] = len(manifest["payload"]["boot_args"].encode())
        _write_json(self.candidate / "candidate/manifest.json", manifest)
        result = verifier.verify_candidate(
            self.candidate, self.prelink, REPO_COMMIT, mode="capture")
        self.assertFalse(result["all_pass"])
        self.assertIn("capture_reset_boot_arg_exactly_once", result["failed_checks"])

    def test_capture_mode_requires_0033_patch_in_prelink(self) -> None:
        self._write_capture_manifest()
        names = [name for name in verifier.S5_CAPTURE_CORE_PATCHES if not name.startswith("0033")]
        (self.prelink / "xnu-patches.list").write_text(
            "\n".join(f"/runner/{name}" for name in names) + "\n", encoding="utf-8"
        )
        result = verifier.verify_candidate(
            self.candidate, self.prelink, REPO_COMMIT, mode="capture")
        self.assertFalse(result["all_pass"])
        self.assertIn("prelink_applied_all_s5_core_patches", result["failed_checks"])


    def _write_s6_manifest(self, *, include_token: bool = True) -> None:
        manifest = copy.deepcopy(self.manifest)
        manifest["stage"] = verifier.S6_CAPTURE_STAGE
        manifest["candidate_class"] = verifier.S6_CAPTURE_CLASS
        manifest["candidate_purpose"] = verifier.S6_CAPTURE_PURPOSE
        manifest["early_reset_checkpoint"] = copy.deepcopy(verifier.S6_EARLY_RESET_CHECKPOINT)
        manifest["progression_evidence_expected"] = copy.deepcopy(verifier.S6_PROGRESSION_EVIDENCE)
        args = manifest["payload"]["boot_args"]
        if include_token:
            args += " " + verifier.S6_CAPTURE_RESET_ARG
        manifest["payload"]["boot_args"] = args
        manifest["payload"]["boot_args_bytes"] = len(args.encode())
        manifest["gates"]["early_reset_checkpoint_contract"] = "PASS_S6_CAPTURE_AFTER_SRCSTO"
        manifest["gates"]["early_reset_checkpoint_boot_arg"] = verifier.S6_CAPTURE_RESET_ARG
        manifest["gates"]["early_reset_checkpoint_stage"] = verifier.S6_CAPTURE_RESET_STAGE
        manifest["gates"]["progress_lossless_stages"] = copy.deepcopy(verifier.S6_PROGRESSION_STAGES)
        _write_json(self.candidate / "candidate/manifest.json", manifest)
        patches = verifier.S6_CORE_PATCHES
        (self.prelink / "xnu-patches.list").write_text(
            "\n".join(f"/runner/patches/xnu/core/{name}" for name in patches) + "\n",
            encoding="utf-8",
        )
        _write_json(
            self.prelink / "xnu-inputs.json",
            {"patches": [{"path": f"/runner/patches/xnu/core/{name}", "sha256": "e" * 64}
                         for name in patches]},
        )

    def test_s6_capture_mode_requires_s6_manifest_and_0034_patch(self) -> None:
        self._write_s6_manifest()
        result = verifier.verify_candidate(
            self.candidate, self.prelink, REPO_COMMIT, mode="s6-capture")
        self.assertTrue(result["all_pass"], result["failed_checks"])
        self.assertEqual(result["mode"], "s6-capture")
        self.assertEqual(result["early_reset_tokens"], [verifier.S6_CAPTURE_RESET_ARG])
        self.assertEqual(result["progression_evidence_expected"], verifier.S6_PROGRESSION_EVIDENCE)
        for strict_mode, reset_check in (("progression", "no_early_reset_boot_arg"),
                                         ("capture", "capture_reset_boot_arg_exactly_once")):
            strict = verifier.verify_candidate(
                self.candidate, self.prelink, REPO_COMMIT, mode=strict_mode)
            self.assertFalse(strict["all_pass"])
            self.assertIn("s5_stage", strict["failed_checks"])
            self.assertIn(reset_check, strict["failed_checks"])

    def test_s6_capture_mode_rejects_missing_or_duplicate_reset_token(self) -> None:
        self._write_s6_manifest(include_token=False)
        result = verifier.verify_candidate(
            self.candidate, self.prelink, REPO_COMMIT, mode="s6-capture")
        self.assertFalse(result["all_pass"])
        self.assertIn("capture_reset_boot_arg_exactly_once", result["failed_checks"])

        self._write_s6_manifest()
        manifest = json.loads((self.candidate / "candidate/manifest.json").read_text(encoding="utf-8"))
        manifest["payload"]["boot_args"] += " " + verifier.S6_CAPTURE_RESET_ARG
        manifest["payload"]["boot_args_bytes"] = len(manifest["payload"]["boot_args"].encode())
        _write_json(self.candidate / "candidate/manifest.json", manifest)
        result = verifier.verify_candidate(
            self.candidate, self.prelink, REPO_COMMIT, mode="s6-capture")
        self.assertFalse(result["all_pass"])
        self.assertIn("capture_reset_boot_arg_exactly_once", result["failed_checks"])

    def test_s6_capture_mode_requires_0034_patch_in_prelink(self) -> None:
        self._write_s6_manifest()
        names = [name for name in verifier.S6_CORE_PATCHES if not name.startswith("0034")]
        (self.prelink / "xnu-patches.list").write_text(
            "\n".join(f"/runner/{name}" for name in names) + "\n", encoding="utf-8"
        )
        result = verifier.verify_candidate(
            self.candidate, self.prelink, REPO_COMMIT, mode="s6-capture")
        self.assertFalse(result["all_pass"])
        self.assertIn("prelink_applied_all_s5_core_patches", result["failed_checks"])


if __name__ == "__main__":
    unittest.main()
