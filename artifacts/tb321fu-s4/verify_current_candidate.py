#!/usr/bin/env python3
"""Host-only verification of the current B3 early-entry diagnostic candidate (artifact 17758965821)."""
import hashlib
import io
import json
import os
import struct
import subprocess
import urllib.request
import zipfile

ARTIFACT_ID = 17758965821
RUN_ID = 51562344767
EXPECTED_SHA256 = "72f9a4943d9dc46c1c6c5eb529621cef2d71894dd94ed22375681fe93a0d2aee"
EXPECTED_BYTES = 40943616
ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "current-candidate-verification.json")
IMAGE_OUT = os.path.join(ROOT, "candidate-current.img")
MANIFEST_OUT = os.path.join(ROOT, "candidate-current-manifest.json")


class NoAuthOnRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is not None and urllib.request.urlsplit(newurl).netloc != urllib.request.urlsplit(req.full_url).netloc:
            new_req.headers.pop("Authorization", None)
        return new_req


def main():
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       text=True, capture_output=True, check=True)
    tok = [l[9:] for l in p.stdout.splitlines() if l.startswith("password=")][0]
    h = {"Authorization": "Bearer " + tok, "User-Agent": "tb321fu-s4-verifier"}
    opener = urllib.request.build_opener(NoAuthOnRedirect())
    meta = json.load(opener.open(urllib.request.Request(
        f"https://api.github.com/repos/ainexur68/y700-macos/actions/artifacts/{ARTIFACT_ID}", headers=h), timeout=30))
    blob = opener.open(urllib.request.Request(meta["archive_download_url"], headers=h), timeout=600).read()
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        image = zf.read("candidate/tb321fu-boot-v4-embedded-payload.img")
        manifest = json.loads(zf.read("candidate/manifest.json"))
    digest = hashlib.sha256(image).hexdigest()
    magic, ksize, rsize, _, hsize = struct.unpack_from("<8sIIII", image, 0)
    hver = struct.unpack_from("<I", image, 40)[0]
    args = manifest["payload"]["boot_args"]
    with open(IMAGE_OUT, "wb") as f:
        f.write(image)
    with open(MANIFEST_OUT, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    checks = {
        "size_exact": len(image) == EXPECTED_BYTES,
        "sha256_exact": digest == EXPECTED_SHA256,
        "sha256_matches_manifest": manifest["embed_candidate"]["sha256"] == digest,
        "size_under_96mib": len(image) < 100663296,
        "boot_v4": magic == b"ANDROID!" and hver == 4 and hsize == 1584,
        "ramdisk_size_0": rsize == 0,
        "gates_pass": all(str(manifest["gates"][k]) in ("PASS", "HOST-SOURCE PASS")
                          for k in ("a2_live_fdt_adt", "b1_b2_xnu_markers", "prelinked_kernel", "early_reset_checkpoint_contract")),
        "bounded_auto_reset_arg": "tb321fu-early-reset=2" in args.split(),
        "boot_args_under_1020": len(args.encode()) < 1020,
        "provisional_false": manifest["provisional"] is False,
        "diagnostic_purpose_declared": "early-entry-diagnostic" in str(manifest.get("candidate_purpose", "")),
    }
    result = {
        "run_id": RUN_ID,
        "artifact_id": ARTIFACT_ID,
        "artifact_name": meta["name"],
        "artifact_bytes": meta["size_in_bytes"],
        "image_bytes": len(image),
        "image_sha256": digest,
        "image_local_path": IMAGE_OUT,
        "boot_args_bytes": len(args.encode()),
        "boot_args_early_reset": [t for t in args.split() if t.startswith("tb321fu-early-reset=")],
        "gates": manifest["gates"],
        "checks": checks,
        "all_pass": all(checks.values()),
        "device_status": "HOST VERIFICATION ONLY; NO DEVICE OPERATION",
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print(json.dumps(result, indent=2))
    if not result["all_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
