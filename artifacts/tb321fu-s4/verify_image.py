#!/usr/bin/env python3
"""Independent host-side verification of the current B3 early-entry diagnostic image."""
import hashlib
import json
import os
import struct
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
EXTRACT = os.path.join(ROOT, "artifact-extract")
IMG = os.path.join(EXTRACT, "candidate", "tb321fu-boot-v4-embedded-payload.img")
MANIFEST = os.path.join(EXTRACT, "candidate", "manifest.json")
COMPONENTS = os.path.join(EXTRACT, "components", "component-manifest.json")

EXPECTED_RUN_ID = 51562344767
EXPECTED_ARTIFACT_ID = 17758965821
EXPECTED_ARTIFACT_NAME = "tb321fu-b3-final-51562344767"
EXPECTED_SIZE = 40943616
EXPECTED_SHA = "72f9a4943d9dc46c1c6c5eb529621cef2d71894dd94ed22375681fe93a0d2aee"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def main():
    with open(IMG, "rb") as stream:
        data = stream.read()
    size = len(data)
    digest = sha256_bytes(data)
    magic, kernel_size, ramdisk_size, os_version, header_size = struct.unpack_from("<8sIIII", data, 0)
    header_version = struct.unpack_from("<I", data, 40)[0]
    cmdline = data[64:64 + 512].split(b"\\0", 1)[0].decode("utf-8", errors="replace")
    with open(MANIFEST, encoding="utf-8") as stream:
        manifest = json.load(stream)
    with open(COMPONENTS, encoding="utf-8") as stream:
        components = json.load(stream)

    embed = manifest["embed_candidate"]
    payload_start = 4096 + embed["payload_offset_in_kernel"]
    payload_end = payload_start + embed["payload_bytes"]
    payload_sha = sha256_bytes(data[payload_start:payload_end])
    args = manifest["payload"]["boot_args"]
    gates = manifest["gates"]
    checkpoint = manifest["early_reset_checkpoint"]

    checks = {
        "file_exists": os.path.isfile(IMG),
        "size_exact": size == EXPECTED_SIZE,
        "sha256_exact": digest == EXPECTED_SHA,
        "boot_magic": magic == b"ANDROID!",
        "header_version_4": header_version == 4,
        "header_size_1584": header_size == 1584,
        "ramdisk_size_0": ramdisk_size == 0,
        "kernel_size_matches_manifest": kernel_size == embed["kernel_size"],
        "manifest_sha256_matches_image": embed["sha256"] == digest,
        "manifest_bytes_matches_image": embed["bytes"] == size,
        "manifest_stage_diagnostic": manifest["stage"] == "b3-early-entry-diagnostic-candidate",
        "candidate_purpose_early_entry": manifest["candidate_purpose"] == "early-entry-diagnostic",
        "candidate_class_not_userspace_boot": manifest["candidate_class"] == "host-verified-early-entry-diagnostic-not-userspace-boot",
        "macos_userspace_not_expected": manifest["macos_userspace_boot_expected"] is False,
        "device_boot_not_automatically_allowed": manifest["device_boot_allowed"] is False,
        "no_device_operation_recorded": manifest["device_operations"] is False,
        "no_flash_recorded": manifest["flash_performed"] is False,
        "hardware_not_claimed_verified": manifest["hardware_boot_verified"] is False,
        "manifest_provisional_false": manifest["provisional"] is False,
        "manifest_provisional_blockers_empty": manifest["provisional_blockers"] == [],
        "payload_sha256_matches_manifest": payload_sha == embed["payload_sha256"],
        "headroom_under_96mib": embed["headroom_to_96mib"] == 100663296 - size and embed["headroom_to_96mib"] > 0,
        "boot_args_under_1020": len(args.encode()) < 1020 and manifest["payload"]["boot_args_bytes"] == len(args.encode()),
        "boot_arg_early_reset_exactly_once": args.split().count("tb321fu-early-reset=2") == 1,
        "checkpoint_manifest_matches": checkpoint == {
            "boot_arg": "tb321fu-early-reset=2",
            "stage": "immediately-after-kprint-marker",
            "action": "PSCI_SYSTEM_RESET",
            "macos_userspace_boot_expected": False,
        },
        "gate_live_fdt_adt_pass": gates.get("a2_live_fdt_adt") == "PASS",
        "gate_xnu_markers_pass": gates.get("b1_b2_xnu_markers") == "PASS",
        "gate_prelinked_kernel_pass": gates.get("prelinked_kernel") == "PASS",
        "gate_early_reset_checkpoint_pass": gates.get("early_reset_checkpoint_contract") == "PASS",
        "gate_boot_arg_matches": gates.get("early_reset_checkpoint_boot_arg") == "tb321fu-early-reset=2",
        "component_board_tb321fu": components.get("board") == "tb321fu",
    }
    result = {
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "run_id": EXPECTED_RUN_ID,
        "artifact_id": EXPECTED_ARTIFACT_ID,
        "artifact_name": EXPECTED_ARTIFACT_NAME,
        "image_path": "artifacts/tb321fu-s4/artifact-extract/candidate/tb321fu-boot-v4-embedded-payload.img",
        "expected_size": EXPECTED_SIZE,
        "actual_size": size,
        "expected_sha256": EXPECTED_SHA,
        "actual_sha256": digest,
        "candidate_purpose": manifest["candidate_purpose"],
        "macos_userspace_boot_expected": manifest["macos_userspace_boot_expected"],
        "boot_v4_header": {
            "magic": magic.decode("ascii"),
            "kernel_size": kernel_size,
            "ramdisk_size": ramdisk_size,
            "os_version": os_version,
            "header_size": header_size,
            "header_version": header_version,
            "cmdline": cmdline,
        },
        "early_reset_checkpoint": checkpoint,
        "manifest_gates": gates,
        "component_manifest": components,
        "checks": checks,
        "all_pass": all(checks.values()),
        "device_status": "NOT CHECKED by this host-only verifier",
    }
    out = os.path.join(ROOT, "image-verification.json")
    with open(out, "w", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\\n")
    print(json.dumps({"all_pass": result["all_pass"], "checks": checks,
                      "image_sha256": digest, "cmdline": cmdline}, indent=2))
    if not result["all_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
