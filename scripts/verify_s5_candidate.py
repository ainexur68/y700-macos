#!/usr/bin/env python3
"""Independent host-only verification of the S5 early-init progression candidate.

Consumes extracted GitHub Actions artifacts (B3 final candidate and the exact
prelink artifact that produced it).  It never opens a device, never modifies
the inputs and fails closed on any provenance, patch-stack, hash or manifest
mismatch.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

PAGE = 4096
ABL_BOOT_BUFFER_BYTES = 0x6000000  # 96 MiB observed ABL fastboot boot limit
BOOT_ARGS_BUDGET = 1020

S5_STAGE = "s5-early-init-progression-candidate"
S5_CLASS = "host-verified-early-init-progression-not-userspace-boot"
S5_PURPOSE = "s5-early-init-progression"
S5_CAPTURE_STAGE = "s5-early-init-capture-candidate"
S5_CAPTURE_CLASS = "host-verified-early-init-capture-diagnostic-not-userspace-boot"
S5_CAPTURE_PURPOSE = "s5-early-init-capture-diagnostic"
S5_EARLY_RESET_FORBIDDEN = "tb321fu-early-reset="
S5_CAPTURE_RESET_ARG = "tb321fu-early-reset=6"
S5_CAPTURE_RESET_STAGE = "after-bsdini-lossless-frame"
S5_CAPTURE_RESET_ACTION = "PSCI_SYSTEM_RESET"
S5_PROGRESSION_STAGES = [
    {"stage": "armini", "sequence": 5},
    {"stage": "bsdini", "sequence": 6},
]
S5_PROGRESSION_EVIDENCE = {
    "banner": "Y7XNULG1",
    "stages": S5_PROGRESSION_STAGES,
}
S5_EARLY_RESET_CHECKPOINT = {
    "boot_arg": None,
    "stage": "disabled-supervised",
    "automatic_early_reset": False,
    "requires_supervised_manual_recovery": True,
    "macos_userspace_boot_expected": False,
}
S5_CAPTURE_EARLY_RESET_CHECKPOINT = {
    "boot_arg": S5_CAPTURE_RESET_ARG,
    "stage": S5_CAPTURE_RESET_STAGE,
    "action": S5_CAPTURE_RESET_ACTION,
    "automatic_early_reset": True,
    "requires_supervised_manual_recovery": True,
    "macos_userspace_boot_expected": False,
}
S5_CORE_PATCHES = (
    "0027-tb321fu-xnu-entry-log-marker.patch",
    "0028-tb321fu-xnu-postvm-log-marker.patch",
    "0029-tb321fu-early-sflags-and-trap-reset.patch",
    "0030-tb321fu-xnu-stage-markers.patch",
    "0031-tb321fu-xnu-lossless-early-log.patch",
    "0032-tb321fu-xnu-lossless-s5-stages.patch",
)
S5_CAPTURE_CORE_PATCHES = S5_CORE_PATCHES + (
    "0033-tb321fu-xnu-s5-capture-reset.patch",
)
S6_CAPTURE_STAGE = "s6-post-bsdini-capture-candidate"
S6_CAPTURE_CLASS = "host-verified-s6-post-bsdini-capture-diagnostic-not-userspace-boot"
S6_CAPTURE_PURPOSE = "s6-post-bsdini-storage-diagnostic"
S6_CAPTURE_RESET_ARG = "tb321fu-early-reset=8"
S6_CAPTURE_RESET_STAGE = "after-srcsto-lossless-frame"
S6_CAPTURE_RESET_ACTION = "PSCI_SYSTEM_RESET"
S6_PROGRESSION_STAGES = S5_PROGRESSION_STAGES + [
    {"stage": "vfsini", "sequence": 7},
    {"stage": "srcsto", "sequence": 8},
]
S6_PROGRESSION_EVIDENCE = {
    "banner": "Y7XNULG1",
    "stages": S6_PROGRESSION_STAGES,
}
S6_EARLY_RESET_CHECKPOINT = {
    "boot_arg": S6_CAPTURE_RESET_ARG,
    "stage": S6_CAPTURE_RESET_STAGE,
    "action": S6_CAPTURE_RESET_ACTION,
    "automatic_early_reset": True,
    "requires_supervised_manual_recovery": True,
    "macos_userspace_boot_expected": False,
}
S6_CORE_PATCHES = S5_CAPTURE_CORE_PATCHES + (
    "0034-tb321fu-xnu-s6-storage-stage.patch",
)
_MODE_SPECS = {
    "progression": {
        "stage": S5_STAGE, "class": S5_CLASS, "purpose": S5_PURPOSE,
        "reset_arg": None, "reset_stage": "disabled-supervised",
        "contract": "PASS_DISABLED_SUPERVISED", "checkpoint": S5_EARLY_RESET_CHECKPOINT,
        "evidence": S5_PROGRESSION_EVIDENCE, "stages": S5_PROGRESSION_STAGES,
        "patches": S5_CORE_PATCHES, "stage_markers": (b"armini", b"bsdini"),
    },
    "capture": {
        "stage": S5_CAPTURE_STAGE, "class": S5_CAPTURE_CLASS, "purpose": S5_CAPTURE_PURPOSE,
        "reset_arg": S5_CAPTURE_RESET_ARG, "reset_stage": S5_CAPTURE_RESET_STAGE,
        "contract": "PASS_CAPTURE_AFTER_BSDINI", "checkpoint": S5_CAPTURE_EARLY_RESET_CHECKPOINT,
        "evidence": S5_PROGRESSION_EVIDENCE, "stages": S5_PROGRESSION_STAGES,
        "patches": S5_CAPTURE_CORE_PATCHES, "stage_markers": (b"armini", b"bsdini"),
    },
    "s6-capture": {
        "stage": S6_CAPTURE_STAGE, "class": S6_CAPTURE_CLASS, "purpose": S6_CAPTURE_PURPOSE,
        "reset_arg": S6_CAPTURE_RESET_ARG, "reset_stage": S6_CAPTURE_RESET_STAGE,
        "contract": "PASS_S6_CAPTURE_AFTER_SRCSTO", "checkpoint": S6_EARLY_RESET_CHECKPOINT,
        "evidence": S6_PROGRESSION_EVIDENCE, "stages": S6_PROGRESSION_STAGES,
        "patches": S6_CORE_PATCHES, "stage_markers": (b"armini", b"bsdini", b"vfsini", b"srcsto"),
    },
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_json(path: Path):
    if not path.is_file():
        raise SystemExit(f"missing required file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def required_file(path: Path, label: str) -> Path:
    if not path.is_file():
        raise SystemExit(f"missing {label}: {path}")
    return path


def _scan_early_reset_strings(value, found: list[str]) -> None:
    if isinstance(value, str):
        if S5_EARLY_RESET_FORBIDDEN.rstrip("=") in value:
            found.append(value)
    elif isinstance(value, dict):
        for item in value.values():
            _scan_early_reset_strings(item, found)
    elif isinstance(value, list):
        for item in value:
            _scan_early_reset_strings(item, found)


def verify_candidate(
    candidate_dir: Path,
    prelink_dir: Path,
    repo_commit: str,
    expected_image_sha256: str | None = None,
    expected_image_bytes: int | None = None,
    *,
    mode: str = "progression",
) -> dict:
    if mode not in _MODE_SPECS:
        raise SystemExit("--mode must be one of: " + ", ".join(_MODE_SPECS))
    spec = _MODE_SPECS[mode]
    is_capture = mode in ("capture", "s6-capture")
    expected_stage = spec["stage"]
    expected_class = spec["class"]
    expected_purpose = spec["purpose"]
    expected_reset_arg = spec["reset_arg"]
    expected_core_patches = spec["patches"]
    repo_commit = repo_commit.strip().lower()
    if len(repo_commit) != 40 or any(c not in "0123456789abcdef" for c in repo_commit):
        raise SystemExit("--repo-commit must be a 40-character lowercase hex commit")

    manifest_path = required_file(candidate_dir / "candidate/manifest.json", "candidate manifest")
    image_path = required_file(
        candidate_dir / "candidate/tb321fu-boot-v4-embedded-payload.img",
        "embedded boot image",
    )
    payload_path = required_file(candidate_dir / "candidate/payload.fat", "payload FAT")
    components_path = required_file(
        candidate_dir / "components/component-manifest.json", "component manifest"
    )
    prelink_report_path = required_file(
        candidate_dir / "staged/kernel-report/kernel.json", "prelink report"
    )
    prelink_report_raw = prelink_report_path.read_bytes()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    components = json.loads(components_path.read_text(encoding="utf-8"))
    prelink_report = json.loads(prelink_report_raw.decode("utf-8"))
    image = image_path.read_bytes()
    payload = payload_path.read_bytes()

    digest = sha256_bytes(image)
    magic, kernel_size, ramdisk_size, os_version, header_size = struct.unpack_from(
        "<8sIIII", image, 0
    )
    header_version = struct.unpack_from("<I", image, 40)[0]

    embed = manifest.get("embed_candidate") or {}
    payload_meta = manifest.get("payload") or {}
    boot_args = payload_meta.get("boot_args") or ""
    tokens = boot_args.split()
    early_reset_tokens = [
        token
        for token in tokens
        if token == "tb321fu-early-reset"
        or token.startswith(S5_EARLY_RESET_FORBIDDEN)
    ]
    manifest_forbidden: list[str] = []
    _scan_early_reset_strings(manifest, manifest_forbidden)

    payload_offset = 4096 + int(embed.get("payload_offset_in_kernel", -1))
    payload_length = int(embed.get("payload_bytes", -1))
    payload_end = payload_offset + payload_length
    embedded_payload = image[payload_offset:payload_end] if payload_offset >= 0 and payload_end >= 0 else b""

    gates = manifest.get("gates") or {}
    kernel_binding = gates.get("kernel_source_binding") or {}
    manifest_kernel = manifest.get("inputs", {}).get("kernel", {})
    manifest_uefi = manifest.get("inputs", {}).get("uefi_boot", {})

    kernel_components = (components.get("components") or {})
    kernel_component = kernel_components.get("kernel") or {}

    kernel_sha = str(manifest_kernel.get("sha256") or "")
    kernel_component_sha = str(kernel_component.get("sha256") or "")
    kernel_component_source = str(kernel_component.get("source_commit") or "").lower()
    kernel_component_bytes = kernel_component.get("bytes")
    kernel_bytes = manifest_kernel.get("bytes")

    checks: dict[str, bool] = {}

    # Image bytes, header and embedded payload.
    checks["size_matches_manifest"] = embed.get("bytes") == len(image)
    checks["sha256_matches_manifest"] = embed.get("sha256") == digest
    checks["size_exact"] = expected_image_bytes is None or len(image) == expected_image_bytes
    checks["sha256_exact"] = expected_image_sha256 is None or digest == expected_image_sha256.lower()
    checks["boot_v4_header"] = (
        magic == b"ANDROID!"
        and header_version == 4
        and header_size == 1584
        and ramdisk_size == 0
    )
    checks["kernel_size_matches_manifest"] = kernel_size == embed.get("kernel_size")
    checks["under_96mib"] = len(image) < ABL_BOOT_BUFFER_BYTES
    checks["headroom_matches"] = embed.get("headroom_to_96mib") == ABL_BOOT_BUFFER_BYTES - len(image)
    checks["embedded_payload_sha256_matches"] = (
        bool(embedded_payload)
        and sha256_bytes(embedded_payload) == embed.get("payload_sha256")
    )

    # S5 candidate semantics; capture mode is a separate, explicitly reset-opt-in
    # diagnostic and must carry exactly the after-bsdini checkpoint token.
    checks["s5_stage"] = manifest.get("stage") == expected_stage
    checks["s5_class"] = manifest.get("candidate_class") == expected_class
    checks["s5_purpose"] = manifest.get("candidate_purpose") == expected_purpose
    checks["provisional_false"] = manifest.get("provisional") is False
    checks["provisional_blockers_empty"] = manifest.get("provisional_blockers") == []
    checks["macos_userspace_not_expected"] = manifest.get("macos_userspace_boot_expected") is False
    checks["supervised_manual_recovery_required"] = (
        manifest.get("supervised_manual_recovery_required") is True
    )
    checks["device_boot_not_allowed"] = manifest.get("device_boot_allowed") is False
    checks["no_device_operation_recorded"] = manifest.get("device_operations") is False
    checks["no_flash_recorded"] = manifest.get("flash_performed") is False
    checks["hardware_not_claimed_verified"] = manifest.get("hardware_boot_verified") is False
    checks["progression_evidence_expected"] = (
        manifest.get("progression_evidence_expected") == spec["evidence"]
    )
    if is_capture:
        checks["capture_early_reset_checkpoint_declared"] = (
            manifest.get("early_reset_checkpoint") == spec["checkpoint"]
        )
        checks["capture_reset_boot_arg_exactly_once"] = (
            early_reset_tokens == [expected_reset_arg]
        )
        checks["capture_reset_only_in_expected_manifest_fields"] = (
            bool(manifest_forbidden)
            and all(value in (expected_reset_arg, boot_args) for value in manifest_forbidden)
            and manifest_forbidden.count(expected_reset_arg) >= 2
        )
    else:
        checks["early_reset_checkpoint_disabled"] = (
            manifest.get("early_reset_checkpoint") == S5_EARLY_RESET_CHECKPOINT
        )
        checks["no_early_reset_boot_arg"] = not early_reset_tokens
        checks["no_early_reset_anywhere_in_manifest"] = not manifest_forbidden
    checks["boot_args_under_1020"] = (
        len(boot_args.encode()) < BOOT_ARGS_BUDGET
        and payload_meta.get("boot_args_bytes") == len(boot_args.encode())
    )

    # Builder gates and kernel source binding to this exact repo commit.
    checks["gate_a2_live_fdt_adt"] = gates.get("a2_live_fdt_adt") == "PASS"
    checks["gate_b1_b2_xnu_markers"] = gates.get("b1_b2_xnu_markers") == "PASS"
    checks["gate_prelinked_kernel"] = gates.get("prelinked_kernel") == "PASS"
    if is_capture:
        checks["gate_early_reset_contract"] = (
            gates.get("early_reset_checkpoint_contract") == spec["contract"]
        )
        checks["gate_early_reset_boot_arg"] = (
            gates.get("early_reset_checkpoint_boot_arg") == expected_reset_arg
        )
        checks["gate_early_reset_stage"] = (
            gates.get("early_reset_checkpoint_stage") == spec["reset_stage"]
        )
    else:
        checks["gate_early_reset_contract"] = (
            gates.get("early_reset_checkpoint_contract") == "PASS_DISABLED_SUPERVISED"
        )
        checks["gate_early_reset_boot_arg_none"] = gates.get("early_reset_checkpoint_boot_arg") is None
        checks["gate_early_reset_stage"] = (
            gates.get("early_reset_checkpoint_stage") == "disabled-supervised"
        )
    checks["gate_supervised_manual_recovery"] = (
        gates.get("supervised_manual_recovery_required") is True
    )
    checks["gate_progression_stages"] = (
        gates.get("progress_lossless_stages") == spec["stages"]
    )
    checks["gate_userspace_not_expected"] = (
        gates.get("macos_userspace_boot_expected") is False
    )
    checks["gate_kernel_source_binding"] = (
        kernel_binding.get("kernel_source_matches_repo") is True
        and kernel_binding.get("kernel_source_commit") == repo_commit
        and kernel_binding.get("current_source_commit") == repo_commit
    )
    checks["component_kernel_source_is_repo_commit"] = kernel_component_source == repo_commit
    checks["component_kernel_is_prelinked"] = kernel_component.get("artifact_type") == "prelinked"
    checks["component_kernel_sha_matches_candidate"] = (
        kernel_component_sha == kernel_sha and bool(kernel_sha)
    )
    checks["component_kernel_bytes_match_candidate"] = (
        kernel_component_bytes == kernel_bytes and isinstance(kernel_bytes, int)
    )
    checks["component_manifest_board"] = components.get("board") == "tb321fu"

    # Prelinked kernel report must bind to the exact kernel and retain qualification limits.
    checks["prelink_report_sha_matches_gate"] = (
        gates.get("prelink_report", {}).get("report_sha256") == sha256_bytes(prelink_report_raw)
    )
    checks["prelink_report_kernel_matches"] = (
        prelink_report.get("candidate_sha256") == kernel_sha
        and prelink_report.get("candidate_bytes") == kernel_bytes
    )
    checks["prelink_report_mapping_complete"] = (
        prelink_report.get("mapping_complete") is True
        and prelink_report.get("missing") == {}
        and prelink_report.get("stubbed") == {}
        and prelink_report.get("stub_symbol") is None
    )
    checks["prelink_report_not_qualified"] = (
        prelink_report.get("runtime_qualified") is False
        and prelink_report.get("loadable") is False
        and prelink_report.get("missing_address_space") == "output collection"
        and prelink_report.get("reference_sha256") is None
    )

    # Runtime evidence constants carried by the exact prelinked XNU binary.
    prelink_kernel_path = required_file(
        prelink_dir / "kernel/kernel.macho", "prelinked kernel"
    )
    prelink_kernel = prelink_kernel_path.read_bytes()
    checks["payload_fat_sha_matches_manifest"] = (
        sha256_bytes(payload) == payload_meta.get("fat_sha256")
    )
    checks["prelink_kernel_file_matches_kernel_sha"] = (
        sha256_bytes(prelink_kernel) == kernel_sha and len(prelink_kernel) == kernel_bytes
    )
    checks["prelink_kernel_has_lossless_banner"] = b"Y7XNULG1" in prelink_kernel
    checks["prelink_kernel_has_xnu_boot_banner"] = b"TB321FU-XNU-BOOT" in prelink_kernel
    checks["prelink_kernel_has_s5_stage_markers"] = all(
        marker in prelink_kernel for marker in spec["stage_markers"]
    )

    # Exact prelink run provenance: the 0027..0032 patch stack must have been applied.
    build_result = load_json(required_file(prelink_dir / "build-result.json", "prelink build result"))
    patches_list_path = required_file(prelink_dir / "xnu-patches.list", "applied XNU patch list")
    xnu_inputs = load_json(required_file(prelink_dir / "xnu-inputs.json", "XNU inputs record"))
    patch_names = [Path(line.strip()).name for line in patches_list_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    xnu_input_names = [Path(str(item.get("path", ""))).name for item in xnu_inputs.get("patches", []) if isinstance(item, dict)]

    checks["prelink_build_result_matches_kernel"] = (
        build_result.get("stage") == "prelinked"
        and build_result.get("bytes") == kernel_bytes
        and build_result.get("sha256") == kernel_sha
        and build_result.get("hardware_boot_verified") is False
        and build_result.get("prelink_skipped") is False
    )
    checks["prelink_applied_all_s5_core_patches"] = all(
        name in patch_names for name in expected_core_patches
    )
    checks["prelink_applied_patch_order"] = (
        patch_names.index(expected_core_patches[-1]) == patch_names.index(expected_core_patches[-2]) + 1
        if all(name in patch_names for name in expected_core_patches[-2:])
        else False
    )
    checks["prelink_xnu_inputs_match_s5_patch_stack"] = all(
        name in xnu_input_names for name in expected_core_patches
    )

    all_pass = all(checks.values())
    return {
        "verifier": "scripts/verify_s5_candidate.py",
        "mode": mode,
        "repo_commit": repo_commit,
        "candidate_dir": str(candidate_dir),
        "prelink_dir": str(prelink_dir),
        "image_sha256": digest,
        "image_bytes": len(image),
        "actual_sha256": digest,
        "actual_size": len(image),
        "kernel_sha256": kernel_sha,
        "kernel_source_commit": kernel_component_source,
        "boot_args": boot_args,
        "boot_args_bytes": len(boot_args.encode()),
        "early_reset_tokens": early_reset_tokens,
        "stage": manifest.get("stage"),
        "candidate_purpose": manifest.get("candidate_purpose"),
        "macos_userspace_boot_expected": manifest.get("macos_userspace_boot_expected"),
        "supervised_manual_recovery_required": manifest.get("supervised_manual_recovery_required"),
        "progression_evidence_expected": manifest.get("progression_evidence_expected"),
        "checks": checks,
        "failed_checks": sorted(name for name, ok in checks.items() if not ok),
        "all_pass": all_pass,
        "device_status": "HOST VERIFICATION ONLY; NO DEVICE OPERATION",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-dir", type=Path, required=True, help="extracted B3 final artifact root")
    parser.add_argument("--prelink-dir", type=Path, required=True, help="extracted prelink artifact root")
    parser.add_argument("--repo-commit", required=True, help="40-hex repo commit bound to the candidate")
    parser.add_argument("--expected-image-sha256", default=None)
    parser.add_argument("--expected-image-bytes", type=int, default=None)
    parser.add_argument("--mode", choices=tuple(_MODE_SPECS), default="progression",
                        help="expected candidate stage semantics (default: progression)")
    parser.add_argument("--out", type=Path, default=None, help="optional JSON report output path")
    args = parser.parse_args(argv)

    report = verify_candidate(
        args.candidate_dir.resolve(),
        args.prelink_dir.resolve(),
        args.repo_commit,
        args.expected_image_sha256,
        args.expected_image_bytes,
        mode=args.mode,
    )
    text = json.dumps(report, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if report["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
