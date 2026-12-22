#!/usr/bin/env bash
# Zero-write `fastboot boot` followed by immediate pstore capture.
#
# The UEFI Ramoops buffer is visible through /sys/fs/pstore/console-ramoops-0
# only for a short window right after Android's adbd comes online; a fixed
# sleep or a later `adb shell` usually sees the empty/65-byte file instead.
# This helper polls `adb devices` at 0.2 s, then immediately polls
# `adb exec-out cat /sys/fs/pstore/console-ramoops-0` until a non-trivial
# payload is returned. It never runs flash/erase/set-active.
#
# Usage:
#   scripts/capture_pstore_after_boot.sh <candidate.img> <tag> [out-dir]
#
# Requires Windows platform-tools under /mnt/g/dev-tools/platform-tools
# (Windows interop from WSL2). Outputs:
#   <out-dir>/<tag>-boot-<stamp>.log
#   <out-dir>/<tag>-pstore-<stamp>.raw
#   <out-dir>/<tag>-pstore-<stamp>.json
set -u

ADB=/mnt/g/dev-tools/platform-tools/adb.exe
FASTBOOT=/mnt/g/dev-tools/platform-tools/fastboot.exe
IMG=${1:?usage: $0 <candidate.img> <tag> [out-dir]}
TAG=${2:?usage: $0 <candidate.img> <tag> [out-dir]}
OUT=${3:-logs}
mkdir -p "$OUT"

STAMP=$(date -u +%Y%m%dT%H%M%SZ)
BOOT_LOG="$OUT/$TAG-boot-$STAMP.log"
PSTORE_RAW="$OUT/$TAG-pstore-$STAMP.raw"
PSTORE_META="$OUT/$TAG-pstore-$STAMP.json"

{
  echo "== $(date -u +%FT%TZ) zero-write boot candidate"
  echo "image=$IMG"
  ls -l "$IMG"
  sha256sum "$IMG"
  echo "slot_before=$("$ADB" shell getprop ro.boot.slot_suffix < /dev/null 2>/dev/null | tr -d '\r')"
  echo "boot_completed_before=$("$ADB" shell getprop sys.boot_completed < /dev/null 2>/dev/null | tr -d '\r')"
} | tee "$BOOT_LOG"

# fastboot boot needs the bootloader; reboot to fastboot without writing.
"$ADB" reboot bootloader < /dev/null 2>&1 | tee -a "$BOOT_LOG"
FB_DEV=""
for _ in $(seq 1 240); do
  FB_DEV=$("$FASTBOOT" devices < /dev/null 2>/dev/null | tr -d '\r' | awk 'NR==1 {print $1; exit}')
  if [ -n "$FB_DEV" ]; then break; fi
  sleep 0.5
done
echo "fastboot_device=$FB_DEV" | tee -a "$BOOT_LOG"
if [ -z "$FB_DEV" ]; then
  echo "fastboot device did not enumerate; aborting without boot" | tee -a "$BOOT_LOG"
  exit 3
fi

WIN_IMG=$(wslpath -w "$IMG")
"$FASTBOOT" boot "$WIN_IMG" < /dev/null 2>&1 | tee -a "$BOOT_LOG"
FB_RC=${PIPESTATUS[0]}
echo "fastboot_rc=$FB_RC" | tee -a "$BOOT_LOG"

# Wait until adbd reports `device`, then capture pstore immediately.
ONLINE_AT=""
for _ in $(seq 1 900); do
  line=$("$ADB" devices < /dev/null 2>/dev/null | tr -d '\r' | awk 'NR>1 && $2=="device" {print $1; exit}')
  if [ -n "$line" ]; then
    ONLINE_AT=$(date -u +%FT%TZ)
    break
  fi
  sleep 0.2
done
echo "adb_device_at=$ONLINE_AT" | tee -a "$BOOT_LOG"

CAPTURED=0
if [ -n "$ONLINE_AT" ]; then
  for i in $(seq 1 240); do
    tmp=$(mktemp)
    "$ADB" exec-out cat /sys/fs/pstore/console-ramoops-0 < /dev/null > "$tmp" 2>/dev/null
    sz=$(wc -c < "$tmp")
    if [ "$sz" -gt 65 ]; then
      mv "$tmp" "$PSTORE_RAW"
      sha=$(sha256sum "$PSTORE_RAW" | awk '{print $1}')
      captured_at=$(date -u +%FT%TZ)
      python3 - "$TAG" "$IMG" "$PSTORE_RAW" "$sz" "$sha" "$ONLINE_AT" "$captured_at" "$i" "$BOOT_LOG" "$PSTORE_META" <<'PY'
import json, sys, time
(tag, img, raw, sz, sha, online, captured, tries, bootlog, meta_path) = sys.argv[1:11]
meta = {
    'tag': tag,
    'image': img,
    'pstore_raw': raw,
    'pstore_bytes': int(sz),
    'pstore_sha256': sha,
    'adb_online_at': online,
    'pstore_captured_at': captured,
    'pstore_try': int(tries),
    'captured_unix': int(time.time()),
    'boot_log': bootlog,
    'device_operations': 'fastboot boot only; no flash/erase/set-active',
}
with open(meta_path, 'w') as fh:
    json.dump(meta, fh, indent=2)
    fh.write('\n')
PY
      {
        echo "pstore_captured_at=$captured_at"
        echo "pstore_try=$i"
        echo "pstore_bytes=$sz"
        echo "pstore_sha256=$sha"
        echo "pstore_meta=$PSTORE_META"
      } | tee -a "$BOOT_LOG"
      CAPTURED=1
      break
    fi
    rm -f "$tmp"
    sleep 0.2
  done
fi

# Wait for Android to finish booting (read-only getprop).
for _ in $(seq 1 600); do
  bc=$("$ADB" shell getprop sys.boot_completed < /dev/null 2>/dev/null | tr -d '\r')
  if [ "$bc" = "1" ]; then break; fi
  sleep 0.5
done
{
  echo "boot_completed_after=$("$ADB" shell getprop sys.boot_completed < /dev/null 2>/dev/null | tr -d '\r')"
  echo "slot_after=$("$ADB" shell getprop ro.boot.slot_suffix < /dev/null 2>/dev/null | tr -d '\r')"
  echo "done_at=$(date -u +%FT%TZ) captured=$CAPTURED"
} | tee -a "$BOOT_LOG"

if [ "$CAPTURED" = 1 ]; then
  echo "$PSTORE_RAW"
else
  exit 2
fi
