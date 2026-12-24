#!/usr/bin/env python3
"""Fetch GitHub Actions artifact 17736846204 using local git credentials.

Never prints or persists the credential. Downloads only; no device operations.
"""
import json
import os
import subprocess
import sys
import urllib.request
import zipfile

ARTIFACT_ID = 17736846204
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
ZIP_PATH = os.path.join(OUT_DIR, "tb321fu-b3-final-51507930134.zip")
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
    token = None
    for line in proc.stdout.splitlines():
        if line.startswith("password="):
            token = line[len("password="):]
    if not token:
        raise RuntimeError("no GitHub credential returned by git credential fill")
    return token


class NoAuthOnRedirect(urllib.request.HTTPRedirectHandler):
    """Strip the GitHub Authorization header on cross-host redirects to blob storage."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is not None and urllib.request.urlsplit(newurl).netloc != urllib.request.urlsplit(req.full_url).netloc:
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
    print("artifact:", meta["id"], meta["name"], meta["size_in_bytes"], "expired=", meta["expired"])
    url = meta["archive_download_url"]

    if not (os.path.exists(ZIP_PATH) and os.path.getsize(ZIP_PATH) > 0):
        req = urllib.request.Request(url, headers=headers)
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

    os.makedirs(EXTRACT_DIR, exist_ok=True)
    with zipfile.ZipFile(ZIP_PATH) as zf:
        names = zf.namelist()
        print("zip entries:", len(names))
        for n in names:
            info = zf.getinfo(n)
            print(" ", n, info.file_size)
        zf.extractall(EXTRACT_DIR)
    print("extracted to:", EXTRACT_DIR)


if __name__ == "__main__":
    main()
