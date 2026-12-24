#!/usr/bin/env python3
"""Download the exact host-verified B3 early-entry diagnostic artifact.

This script downloads and extracts a GitHub Actions artifact only. It performs
no ADB, Fastboot, reboot, or device operation.
"""
import hashlib
import json
import os
import subprocess
import urllib.request
import zipfile

RUN_ID = 51604243367
ARTIFACT_ID = 17775716609
ARTIFACT_NAME = "tb321fu-b3-final-51604243367"
ZIP_NAME = "b3-final-51604243367.zip"
EXPECTED_ZIP_SIZE = 114540844
EXPECTED_ZIP_SHA256 = "d2192f1e4a69aabccea6ee28f1ea0627175d95a59406d247c9f83aee8b3b3343"
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
ZIP_PATH = os.path.join(OUT_DIR, ZIP_NAME)
EXTRACT_DIR = os.path.join(OUT_DIR, "artifact-extract")
API = f"https://api.github.com/repos/ainexur68/y700-macos/actions/artifacts/{ARTIFACT_ID}"


def get_token():
    proc = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        text=True,
        capture_output=True,
        check=True,
    )
    token = next((line[len("password="):] for line in proc.stdout.splitlines()
                  if line.startswith("password=")), None)
    if not token:
        raise RuntimeError("no GitHub credential returned by git credential fill")
    return token


class NoAuthOnRedirect(urllib.request.HTTPRedirectHandler):
    """Strip GitHub Authorization on cross-host redirects to blob storage."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if (new_req is not None
                and urllib.request.urlsplit(newurl).netloc != urllib.request.urlsplit(req.full_url).netloc):
            new_req.headers.pop("Authorization", None)
        return new_req


def main():
    token = get_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "tb321fu-s4-verifier",
    }
    opener = urllib.request.build_opener(NoAuthOnRedirect())
    req = urllib.request.Request(API, headers=headers)
    with opener.open(req, timeout=30) as resp:
        meta = json.load(resp)

    if meta.get("expired") or meta.get("name") != ARTIFACT_NAME:
        raise RuntimeError(f"artifact identity/retention mismatch: {meta.get('name')!r}, expired={meta.get('expired')}")
    workflow_run = meta.get("workflow_run") or {}
    if workflow_run.get("id") not in (None, RUN_ID):
        raise RuntimeError(f"artifact belongs to unexpected workflow run {workflow_run.get('id')}")

    print("artifact:", meta["id"], meta["name"], meta["size_in_bytes"], "expired=", meta["expired"])
    if not (os.path.exists(ZIP_PATH) and os.path.getsize(ZIP_PATH) > 0):
        req = urllib.request.Request(meta["archive_download_url"], headers=headers)
        tmp = ZIP_PATH + ".part"
        with opener.open(req, timeout=300) as resp, open(tmp, "wb") as out:
            total = 0
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
                total += len(chunk)
        os.replace(tmp, ZIP_PATH)
        print("downloaded bytes:", total)
    else:
        print("existing zip bytes:", os.path.getsize(ZIP_PATH))

    digest = hashlib.sha256()
    with open(ZIP_PATH, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    actual_zip_sha256 = digest.hexdigest()
    actual_zip_size = os.path.getsize(ZIP_PATH)
    api_digest = (meta.get("digest") or "").removeprefix("sha256:")
    if actual_zip_size != EXPECTED_ZIP_SIZE or actual_zip_size != meta.get("size_in_bytes"):
        raise RuntimeError(f"artifact ZIP size mismatch: {actual_zip_size}")
    if actual_zip_sha256 != EXPECTED_ZIP_SHA256 or (api_digest and api_digest != actual_zip_sha256):
        raise RuntimeError(f"artifact ZIP SHA-256 mismatch: {actual_zip_sha256}")
    print("verified ZIP:", actual_zip_size, actual_zip_sha256)

    os.makedirs(EXTRACT_DIR, exist_ok=True)
    with zipfile.ZipFile(ZIP_PATH) as zf:
        names = zf.namelist()
        required = {
            "candidate/manifest.json",
            "candidate/tb321fu-boot-v4-embedded-payload.img",
            "components/component-manifest.json",
        }
        missing = required.difference(names)
        if missing:
            raise RuntimeError(f"artifact is missing required files: {sorted(missing)}")
        print("zip entries:", len(names))
        for name in names:
            print(" ", name, zf.getinfo(name).file_size)
        zf.extractall(EXTRACT_DIR)
    print("extracted to:", EXTRACT_DIR)


if __name__ == "__main__":
    main()
