#!/usr/bin/env python3
"""Independent host-side verification of the B3 final candidate image."""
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
EXPECTED_SIZE = 40943616
EXPECTED_SHA = "2d0bca10331cd91eac866b36254269afc10d2726b6fbc00e498ea6a554bd3463"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    data = open(IMG, "rb").read()
    size = len(data)
    digest = hashlib.sha256(data).hexdigest()
    magic, kernel_size, ramdisk_size, os_version, header_size = struct.unpack_from("<8sIIII", data, 0)
    header_version = struct.unpack_from("<I", data, 40)[0]
    cmdline = data[64:64 + 512].split(b"\0", 1)[0].decode("utf-8", errors="replace")
    manifest = json.load(open(MANIFEST, encoding="utf-8"))
    components = json.load(open(COMPONENTS, encoding="utf-8"))
    embed = manifest["embed_candidate"]
    payload_sha = hashlib.sha256(data[4096 + embed["payload_offset_in_kernel"]:
                                      4096 + embed["payload_offset_in_kernel"] + embed["payload_bytes"]]).hexdigest()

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
        "manifest_stage_final": manifest["stage"] == "b3-final-host-verified-candidate",
        "manifest_provisional_false": manifest["provisional"] is False,
        "manifest_provisional_blockers_empty": manifest["provisional_blockers"] == [],
        "payload_sha256_matches_manifest": payload_sha == embed["payload_sha256"],
        "headroom_under_96mib": embed["headroom_to_96mib"] == 100663296 - size and embed["headroom_to_96mib"] > 0,
        "boot_args_under_1020": manifest["payload"]["boot_args_bytes"] < 1020,
        "gates_all_pass": all(str(manifest["gates"][k]) in ("PASS", "HOST-SOURCE PASS")
                              for k in ("a2_live_fdt_adt", "b1_b2_xnu_markers", "prelinked_kernel", "auto_recovery_contract")),
        "component_board_tb321fu": components.get("manifest", components).get("board") == "tb321fu" if "manifest" in components else components.get("board") == "tb321fu",
    }
    result = {
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "artifact_id": 17736846204,
        "artifact_name": "tb321fu-b3-final-51507930134",
        "image_path": "artifacts/tb321fu-s4/artifact-extract/candidate/tb321fu-boot-v4-embedded-payload.img",
        "expected_size": EXPECTED_SIZE,
        "actual_size": size,
        "expected_sha256": EXPECTED_SHA,
        "actual_sha256": digest,
        "boot_v4_header": {
            "magic": magic.decode("ascii"),
            "kernel_size": kernel_size,
            "ramdisk_size": ramdisk_size,
            "os_version": os_version,
            "header_size": header_size,
            "header_version": header_version,
            "cmdline": cmdline,
        },
        "manifest_gates": manifest["gates"],
        "manifest_payload": {k: manifest["payload"].get(k) for k in
                             ("boot_args_bytes", "checks", "adt_sha256", "kernel_sha256", "seed_sha256") if k in manifest["payload"]},
        "input_hashes": manifest["inputs"],
        "checks": checks,
        "all_pass": all(checks.values()),
    }
    out = os.path.join(ROOT, "image-verification.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print(json.dumps({"all_pass": result["all_pass"], "checks": checks, "cmdline": cmdline}, indent=2))
    if not result["all_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
