#!/usr/bin/env python3
"""Download and hash-verify the exact S5 candidate and prelink artifacts.

This script downloads GitHub Actions artifacts only. It performs no ADB,
Fastboot, reboot or partition operation.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent

CANDIDATE = {
    "run_id": 51646065620,
    "artifact_id": 17792068454,
    "name": "tb321fu-b3-final-51646065620",
    "zip_name": "b3-final-51646065620.zip",
    "zip_size": 114596468,
    "zip_sha256": "b335ff450c04d920935737310c115e762405b5232f205a3bd40c225362f967d9",
    "extract_dir": "artifact-extract",
    "required": (
        "candidate/manifest.json",
        "candidate/payload.fat",
        "candidate/tb321fu-boot-v4-embedded-payload.img",
        "components/component-manifest.json",
        "staged/kernel-report/kernel.json",
    ),
}
PRELINK = {
    "run_id": 51642802418,
    "artifact_id": 17791877769,
    "name": "tb321fu-prelink-51642802418",
    "zip_name": "prelink-51642802418.zip",
    "zip_size": 39132064,
    "zip_sha256": "091bb2d92f87d80cbac9051ccbb46c2defe46a1473cb8a562f771a268043eb11",
    "extract_dir": "prelink-extract",
    "required": (
        "build-result.json",
        "xnu-patches.list",
        "xnu-inputs.json",
        "kernel/kernel.macho",
    ),
}


class NoAuthOnRedirect(urllib.request.HTTPRedirectHandler):
    """Strip GitHub Authorization on cross-host redirects to blob storage."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if (new_req is not None
                and urllib.request.urlsplit(newurl).netloc != urllib.request.urlsplit(req.full_url).netloc):
            new_req.headers.pop("Authorization", None)
        return new_req


def get_token() -> str:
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


def fetch_one(spec: dict, token: str, opener: urllib.request.OpenerDirector) -> None:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "tb321fu-s5-verifier",
    }
    api = f"https://api.github.com/repos/ainexur68/y700-macos/actions/artifacts/{spec['artifact_id']}"
    with opener.open(urllib.request.Request(api, headers=headers), timeout=30) as resp:
        meta = json.load(resp)
    if meta.get("expired") or meta.get("name") != spec["name"]:
        raise RuntimeError(f"artifact identity/retention mismatch: {meta.get('name')!r}, expired={meta.get('expired')}")
    workflow_run = meta.get("workflow_run") or {}
    if workflow_run.get("id") not in (None, spec["run_id"]):
        raise RuntimeError(f"artifact belongs to unexpected run {workflow_run.get('id')}")
    if int(meta.get("size_in_bytes", -1)) != spec["zip_size"]:
        raise RuntimeError(f"artifact API size mismatch: {meta.get('size_in_bytes')}")

    zip_path = ROOT / spec["zip_name"]
    print(spec["name"], meta["id"], meta["size_in_bytes"], "expired=", meta["expired"])
    if not (zip_path.exists() and zip_path.stat().st_size > 0):
        req = urllib.request.Request(meta["archive_download_url"], headers=headers)
        tmp = zip_path.with_suffix(zip_path.suffix + ".part")
        with opener.open(req, timeout=600) as resp, tmp.open("wb") as out:
            total = 0
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
                total += len(chunk)
        tmp.replace(zip_path)
        print("downloaded bytes:", total)
    else:
        print("existing zip bytes:", zip_path.stat().st_size)

    digest = hashlib.sha256()
    with zip_path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    actual_sha = digest.hexdigest()
    actual_size = zip_path.stat().st_size
    api_digest = (meta.get("digest") or "").removeprefix("sha256:")
    if actual_size != spec["zip_size"] or actual_size != meta.get("size_in_bytes"):
        raise RuntimeError(f"ZIP size mismatch for {spec['name']}: {actual_size}")
    if actual_sha != spec["zip_sha256"] or (api_digest and api_digest != actual_sha):
        raise RuntimeError(f"ZIP SHA-256 mismatch for {spec['name']}: {actual_sha}")
    print("verified ZIP:", actual_size, actual_sha)

    extract_dir = ROOT / spec["extract_dir"]
    extract_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        missing = set(spec["required"]).difference(names)
        if missing:
            raise RuntimeError(f"{spec['name']} is missing required files: {sorted(missing)}")
        zf.extractall(extract_dir)
    print("extracted to:", extract_dir)


def main() -> None:
    token = get_token()
    opener = urllib.request.build_opener(NoAuthOnRedirect())
    for spec in (PRELINK, CANDIDATE):
        fetch_one(spec, token, opener)


if __name__ == "__main__":
    main()
