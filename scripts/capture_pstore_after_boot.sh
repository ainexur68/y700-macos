#!/usr/bin/env bash
# Zero-write `fastboot boot` followed by immediate pstore capture.
#
# The UEFI Ramoops buffer is visible through /sys/fs/pstore/console-ramoops-0
# only for a short window right after Android's adbd comes online; a fixed
# sleep or a later `adb shell` usually sees the empty/65-byte file instead.
# This helper polls for the same device serial across adb and fastboot, boots
# the candidate with `fastboot boot`, then immediately polls
# `adb exec-out cat /sys/fs/pstore/console-ramoops-0` until a non-trivial
# payload is returned. It never runs flash/erase/set-active.
#
# Usage:
#   scripts/capture_pstore_after_boot.sh [--serial SERIAL] <candidate.img> <tag> [out-dir]
#
# Options / environment:
#   --serial SERIAL        Target device serial. If omitted, exactly one online
#                          adb device is required; zero or multiple devices
#                          fail closed.
#   CAPTURE_SERIAL         Same as --serial (CLI takes precedence).
#   ADB_BIN                adb executable (default: Windows platform-tools).
#   FASTBOOT_BIN           fastboot executable (default: Windows platform-tools).
#   WSLPATH_BIN            wslpath executable (default: wslpath).
#   *_POLL_TRIES / *_POLL_INTERVAL
#                          Override polling limits (mainly for mock tests).
#
# Outputs (unique run ID; existing files are never overwritten):
#   <out-dir>/<tag>-boot-<runid>.log
#   <out-dir>/<tag>-pstore-<runid>.raw   (only on capture, > 65 bytes)
#   <out-dir>/<tag>-pstore-<runid>.json  (always written on success/failure)
#
# Exit codes:
#   1 usage/input/tool path error
#   2 pstore missing, only empty/<=65-byte placeholder, or read error
#   3 fastboot device enumeration timeout or serial/state mismatch
#   4 fastboot boot returned non-zero
#   5 adb enumeration/serial/reboot/online failure
#   6 slot before/after unknown or changed
#   7 local output/metadata error
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: scripts/capture_pstore_after_boot.sh [--serial SERIAL] <candidate.img> <tag> [out-dir]

Zero-write `fastboot boot` + immediate pstore capture.

Requires an already-booted Android device for slot_before. If --serial is not
given, adb enumeration must show exactly one device in state `device`.
All subsequent adb/fastboot commands are pinned to that same serial.

Outputs (unique run ID, never overwritten):
  <out-dir>/<tag>-boot-<runid>.log
  <out-dir>/<tag>-pstore-<runid>.raw
  <out-dir>/<tag>-pstore-<runid>.json
EOF
}

ADB_BIN=${ADB_BIN:-/mnt/g/dev-tools/platform-tools/adb.exe}
FASTBOOT_BIN=${FASTBOOT_BIN:-/mnt/g/dev-tools/platform-tools/fastboot.exe}
WSLPATH_BIN=${WSLPATH_BIN:-wslpath}

FASTBOOT_POLL_TRIES=${FASTBOOT_POLL_TRIES:-240}
FASTBOOT_POLL_INTERVAL=${FASTBOOT_POLL_INTERVAL:-0.5}
ADB_ONLINE_POLL_TRIES=${ADB_ONLINE_POLL_TRIES:-900}
ADB_ONLINE_POLL_INTERVAL=${ADB_ONLINE_POLL_INTERVAL:-0.2}
PSTORE_POLL_TRIES=${PSTORE_POLL_TRIES:-240}
PSTORE_POLL_INTERVAL=${PSTORE_POLL_INTERVAL:-0.2}
BOOT_COMPLETED_POLL_TRIES=${BOOT_COMPLETED_POLL_TRIES:-600}
BOOT_COMPLETED_POLL_INTERVAL=${BOOT_COMPLETED_POLL_INTERVAL:-0.5}

SERIAL_OPT=${CAPTURE_SERIAL:-}

while [ $# -gt 0 ]; do
  case "$1" in
    --serial)
      if [ $# -lt 2 ] || [ -z "$2" ]; then
        echo "error: --serial requires a non-empty serial" >&2
        usage >&2
        exit 1
      fi
      SERIAL_OPT=$2
      shift 2
      ;;
    --serial=*)
      SERIAL_OPT=${1#*=}
      if [ -z "$SERIAL_OPT" ]; then
        echo "error: --serial requires a non-empty serial" >&2
        usage >&2
        exit 1
      fi
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    --)
      shift
      break
      ;;
    -*)
      echo "error: unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
    *)
      break
      ;;
  esac
done

if [ $# -lt 2 ] || [ $# -gt 3 ]; then
  usage >&2
  exit 1
fi

IMG=$1
TAG=$2
OUT=${3:-logs}

mkdir -p "$OUT"
STARTED_AT=$(date -u +%FT%TZ)
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
RUN_ID="${STAMP}-$$-${RANDOM}"
while [ -e "$OUT/$TAG-boot-$RUN_ID.log" ] || \
      [ -e "$OUT/$TAG-pstore-$RUN_ID.raw" ] || \
      [ -e "$OUT/$TAG-pstore-$RUN_ID.json" ]; do
  RUN_ID="${STAMP}-$$-${RANDOM}"
done
BOOT_LOG="$OUT/$TAG-boot-$RUN_ID.log"
PSTORE_RAW="$OUT/$TAG-pstore-$RUN_ID.raw"
PSTORE_META="$OUT/$TAG-pstore-$RUN_ID.json"
: > "$BOOT_LOG"

STATUS=running
ERROR=""
EXIT_CODE=""
SERIAL=$SERIAL_OPT
IMAGE_BYTES=""
IMAGE_SHA256=""
SLOT_BEFORE="unknown"
SLOT_AFTER="unknown"
BOOT_COMPLETED_BEFORE="unknown"
BOOT_COMPLETED_AFTER="unknown"
FASTBOOT_RC=""
ADB_ONLINE_AT=""
PSTORE_RAW_PATH=""
PSTORE_BYTES=""
PSTORE_SHA256=""
PSTORE_TRY=""
PSTORE_CAPTURED_AT=""
CAPTURED_UNIX=""
TMP_FILE=""
FINISHED_AT=""

now_iso() {
  date -u +%FT%TZ
}

log() {
  printf '%s\n' "$*" | tee -a "$BOOT_LOG"
}

write_meta() {
  local tmp="${PSTORE_META}.tmp.$$"
  python3 - "$PSTORE_META" "$tmp" \
    "test_id" "$RUN_ID" \
    "run_id" "$RUN_ID" \
    "tag" "$TAG" \
    "status" "$STATUS" \
    "error" "$ERROR" \
    "exit_code" "${EXIT_CODE:-}" \
    "image" "$IMG" \
    "image_bytes" "$IMAGE_BYTES" \
    "image_sha256" "$IMAGE_SHA256" \
    "serial" "$SERIAL" \
    "started_at" "$STARTED_AT" \
    "finished_at" "${FINISHED_AT:-}" \
    "adb_online_at" "$ADB_ONLINE_AT" \
    "pstore_raw" "$PSTORE_RAW_PATH" \
    "pstore_bytes" "$PSTORE_BYTES" \
    "pstore_sha256" "$PSTORE_SHA256" \
    "pstore_try" "$PSTORE_TRY" \
    "pstore_captured_at" "$PSTORE_CAPTURED_AT" \
    "captured_unix" "$CAPTURED_UNIX" \
    "slot_before" "$SLOT_BEFORE" \
    "slot_after" "$SLOT_AFTER" \
    "boot_completed_before" "$BOOT_COMPLETED_BEFORE" \
    "boot_completed_after" "$BOOT_COMPLETED_AFTER" \
    "fastboot_rc" "$FASTBOOT_RC" \
    "boot_log" "$BOOT_LOG" \
    "device_operations" "fastboot boot only; no flash/erase/set-active" <<'PY'
import json
import os
import sys

out_path = sys.argv[1]
tmp_path = sys.argv[2]
pairs = sys.argv[3:]

int_fields = {
    'exit_code', 'image_bytes', 'pstore_bytes', 'pstore_try',
    'captured_unix', 'fastboot_rc',
}
nullable_fields = {
    'error', 'finished_at', 'adb_online_at', 'pstore_raw',
    'pstore_sha256', 'pstore_captured_at',
}

meta = {}
for idx in range(0, len(pairs), 2):
    key = pairs[idx]
    val = pairs[idx + 1]
    if key in int_fields:
        meta[key] = int(val) if val != '' else None
    elif key in nullable_fields:
        meta[key] = val if val != '' else None
    else:
        meta[key] = val

with open(tmp_path, 'w', encoding='utf-8') as fh:
    json.dump(meta, fh, indent=2)
    fh.write('\n')
os.replace(tmp_path, out_path)
PY
}

on_exit() {
  local rc=$?
  if [ -n "${TMP_FILE:-}" ] && [ -e "${TMP_FILE:-}" ]; then
    rm -f "$TMP_FILE" || true
  fi
  if [ "${STATUS:-running}" = "running" ]; then
    STATUS=failed
    ERROR="${ERROR:-unexpected_script_exit_rc_${rc}}"
    EXIT_CODE="${EXIT_CODE:-$rc}"
    FINISHED_AT="${FINISHED_AT:-$(now_iso)}"
    set +e
    write_meta || true
  fi
}
trap on_exit EXIT

fail() {
  local code="$1"
  shift
  STATUS=failed
  ERROR="$*"
  EXIT_CODE="$code"
  FINISHED_AT=$(now_iso)
  printf 'ERROR: %s\n' "$ERROR" | tee -a "$BOOT_LOG" >&2 || true
  set +e
  write_meta
  exit "$code"
}

run_and_log() {
  local rc=0
  "$@" 2>&1 | tee -a "$BOOT_LOG" || rc=$?
  return "$rc"
}

adb_target() {
  "$ADB_BIN" -s "$SERIAL" "$@" < /dev/null
}

fastboot_target() {
  "$FASTBOOT_BIN" -s "$SERIAL" "$@" < /dev/null
}

list_adb_devices() {
  local raw=""
  if ! raw=$("$ADB_BIN" devices < /dev/null 2>/dev/null); then
    return 1
  fi
  if ! printf '%s\n' "$raw" | tr -d '\r' | awk 'NF >= 2 && $1 != "List" {print $1 "\t" $2}'; then
    return 1
  fi
  return 0
}

list_fastboot_devices() {
  local raw=""
  if ! raw=$("$FASTBOOT_BIN" devices < /dev/null 2>/dev/null); then
    return 1
  fi
  if ! printf '%s\n' "$raw" | tr -d '\r' | awk 'NF >= 2 {print $1 "\t" $2}'; then
    return 1
  fi
  return 0
}

adb_devices_state_for_serial() {
  local raw="" state=""
  if ! raw=$("$ADB_BIN" devices < /dev/null 2>/dev/null); then
    return 1
  fi
  if ! state=$(printf '%s\n' "$raw" | tr -d '\r' | awk -v s="$SERIAL" '$1 == s {print $2; exit}'); then
    return 1
  fi
  if [ -z "$state" ]; then
    return 1
  fi
  printf '%s' "$state"
  return 0
}

read_prop() {
  local prop="$1"
  local raw=""
  if ! raw=$(adb_target shell getprop "$prop" 2>/dev/null); then
    return 1
  fi
  raw=$(printf '%s' "$raw" | tr -d '\r\n')
  printf '%s' "$raw"
  return 0
}

read_slot() {
  local raw=""
  if ! raw=$(read_prop ro.boot.slot_suffix); then
    printf 'unknown'
    return 0
  fi
  case "$raw" in
    _a|a) printf '_a' ;;
    _b|b) printf '_b' ;;
    *) printf 'unknown' ;;
  esac
  return 0
}

read_boot_completed() {
  local raw=""
  if ! raw=$(read_prop sys.boot_completed); then
    printf 'unknown'
    return 0
  fi
  if [ -z "$raw" ]; then
    printf 'unknown'
  else
    printf '%s' "$raw"
  fi
  return 0
}

# --- Candidate image metadata (host-side, before touching the device) -------
if [ ! -f "$IMG" ]; then
  fail 1 "candidate image not found: $IMG"
fi
if [ ! -s "$IMG" ]; then
  fail 1 "candidate image is empty: $IMG"
fi
IMAGE_BYTES=$(wc -c < "$IMG" | tr -d ' ')
IMAGE_SHA256=$(sha256sum "$IMG" | awk '{print $1}')
if [ -z "$IMAGE_SHA256" ]; then
  fail 1 "failed to hash candidate image: $IMG"
fi

log "== $(now_iso) zero-write boot candidate"
log "test_id=$RUN_ID"
log "image=$IMG"
log "image_bytes=$IMAGE_BYTES"
log "image_sha256=$IMAGE_SHA256"

# --- Device identity: explicit serial or exactly one adb device ------------
if [ -z "$SERIAL" ]; then
  if ! dev_lines=$(list_adb_devices); then
    fail 5 "adb device enumeration failed"
  fi
  count=$(printf '%s\n' "$dev_lines" | awk 'NF > 0 {c++} END {print c + 0}')
  if [ "$count" -eq 0 ]; then
    fail 5 "no adb device in state 'device'; refusing to continue"
  fi
  if [ "$count" -ne 1 ]; then
    fail 5 "multiple adb devices found ($count); pass --serial explicitly"
  fi
  line=$(printf '%s\n' "$dev_lines" | awk 'NF > 0 {print $1 "\t" $2; exit}')
  state=$(printf '%s\n' "$line" | awk '{print $2}')
  if [ "$state" != "device" ]; then
    fail 5 "only adb device is not in state 'device' (state=$state)"
  fi
  SERIAL=$(printf '%s\n' "$line" | awk '{print $1}')
else
  if ! dev_lines=$(list_adb_devices); then
    fail 5 "adb device enumeration failed"
  fi
  line=$(printf '%s\n' "$dev_lines" | awk -v s="$SERIAL" '$1 == s {print $1 "\t" $2; exit}')
  if [ -z "$line" ]; then
    fail 5 "explicit serial $SERIAL not present in adb devices"
  fi
  state=$(printf '%s\n' "$line" | awk '{print $2}')
  if [ "$state" != "device" ]; then
    fail 5 "explicit serial $SERIAL is not in state 'device' (state=$state)"
  fi
fi

log "serial=$SERIAL"

# --- Record pre-boot state; slot must be verifiable ------------------------
SLOT_BEFORE=$(read_slot)
BOOT_COMPLETED_BEFORE=$(read_boot_completed)
log "slot_before=$SLOT_BEFORE"
log "boot_completed_before=$BOOT_COMPLETED_BEFORE"
if [ "$SLOT_BEFORE" = "unknown" ]; then
  fail 6 "slot_before is unknown; refusing to boot without verifiable slot"
fi

# --- Reboot to bootloader (no partition writes) ----------------------------
log "action=adb -s $SERIAL reboot bootloader"
REBOOT_RC=0
set +e
run_and_log adb_target reboot bootloader
REBOOT_RC=$?
set -e
if [ "$REBOOT_RC" -ne 0 ]; then
  fail 5 "adb reboot bootloader failed with rc=$REBOOT_RC"
fi

# --- Wait for the same serial in fastboot ----------------------------------
FB_FOUND=0
for _ in $(seq 1 "$FASTBOOT_POLL_TRIES"); do
  fb_lines=""
  if fb_lines=$(list_fastboot_devices); then
    if [ -n "$fb_lines" ]; then
      if printf '%s\n' "$fb_lines" | awk -v s="$SERIAL" '$1 != s {bad = 1} END {exit bad ? 1 : 0}'; then
        if printf '%s\n' "$fb_lines" | awk -v s="$SERIAL" '$1 == s && $2 == "fastboot" {ok = 1} END {exit ok ? 0 : 1}'; then
          FB_FOUND=1
          break
        fi
        fail 3 "fastboot device $SERIAL is in unexpected state: $(printf '%s\n' "$fb_lines" | tr '\n' ' ')"
      fi
      fail 3 "fastboot enumerated a different device: $(printf '%s\n' "$fb_lines" | tr '\n' ' '); expected $SERIAL"
    fi
  fi
  sleep "$FASTBOOT_POLL_INTERVAL"
done
if [ "$FB_FOUND" -ne 1 ]; then
  fail 3 "timed out waiting for fastboot device $SERIAL"
fi
log "fastboot_device=$SERIAL"

# --- Temp boot (zero-write) ------------------------------------------------
if ! WIN_IMG=$("$WSLPATH_BIN" -w "$IMG" 2>/dev/null); then
  fail 1 "wslpath -w failed for $IMG"
fi
WIN_IMG=$(printf '%s' "$WIN_IMG" | tr -d '\r\n')
if [ -z "$WIN_IMG" ]; then
  fail 1 "wslpath -w returned an empty path for $IMG"
fi

log "action=fastboot -s $SERIAL boot $WIN_IMG"
FASTBOOT_RC=0
set +e
run_and_log fastboot_target boot "$WIN_IMG"
FASTBOOT_RC=$?
set -e
log "fastboot_rc=$FASTBOOT_RC"
if [ "$FASTBOOT_RC" -ne 0 ]; then
  fail 4 "fastboot boot failed with rc=$FASTBOOT_RC"
fi

# --- Wait for adbd to report the same serial online ------------------------
ONLINE=0
for _ in $(seq 1 "$ADB_ONLINE_POLL_TRIES"); do
  state=""
  if state=$(adb_devices_state_for_serial); then
    if [ "$state" = "device" ]; then
      ONLINE=1
      ADB_ONLINE_AT=$(now_iso)
      break
    fi
  fi
  sleep "$ADB_ONLINE_POLL_INTERVAL"
done
log "adb_online_at=${ADB_ONLINE_AT:-unknown}"
if [ "$ONLINE" -ne 1 ]; then
  fail 5 "timed out waiting for adb device $SERIAL to come online"
fi

# --- Capture pstore immediately; reject empty/65-byte placeholders ---------
CAPTURED=0
LAST_PSTORE_SIZE=""
for i in $(seq 1 "$PSTORE_POLL_TRIES"); do
  TMP_FILE=$(mktemp "$OUT/.pstore-$RUN_ID.XXXXXX")
  : > "$TMP_FILE"
  PSTORE_READ_RC=0
  set +e
  adb_target exec-out cat /sys/fs/pstore/console-ramoops-0 > "$TMP_FILE" 2>/dev/null
  PSTORE_READ_RC=$?
  set -e
  sz=$(wc -c < "$TMP_FILE" | tr -d ' ')
  LAST_PSTORE_SIZE=$sz
  if [ "$PSTORE_READ_RC" -eq 0 ] && [ "$sz" -gt 65 ]; then
    if [ -e "$PSTORE_RAW" ]; then
      rm -f "$TMP_FILE"
      TMP_FILE=""
      fail 7 "refusing to overwrite existing pstore raw: $PSTORE_RAW"
    fi
    mv "$TMP_FILE" "$PSTORE_RAW"
    TMP_FILE=""
    PSTORE_RAW_PATH=$PSTORE_RAW
    PSTORE_BYTES=$sz
    PSTORE_SHA256=$(sha256sum "$PSTORE_RAW" | awk '{print $1}')
    PSTORE_CAPTURED_AT=$(now_iso)
    PSTORE_TRY=$i
    CAPTURED_UNIX=$(date +%s)
    CAPTURED=1
    break
  fi
  rm -f "$TMP_FILE"
  TMP_FILE=""
  sleep "$PSTORE_POLL_INTERVAL"
done

if [ "$CAPTURED" -ne 1 ]; then
  fail 2 "pstore capture failed: only empty/<=65-byte placeholder or read error (last_size=${LAST_PSTORE_SIZE:-unavailable}, tries=$PSTORE_POLL_TRIES)"
fi

log "pstore_captured_at=$PSTORE_CAPTURED_AT"
log "pstore_try=$PSTORE_TRY"
log "pstore_bytes=$PSTORE_BYTES"
log "pstore_sha256=$PSTORE_SHA256"
log "pstore_meta=$PSTORE_META"

# --- Wait for Android boot completion, then verify slot stability ----------
for _ in $(seq 1 "$BOOT_COMPLETED_POLL_TRIES"); do
  bc=""
  if bc=$(read_prop sys.boot_completed); then
    if [ "$bc" = "1" ]; then
      break
    fi
  fi
  sleep "$BOOT_COMPLETED_POLL_INTERVAL"
done
BOOT_COMPLETED_AFTER=$(read_boot_completed)
SLOT_AFTER=$(read_slot)
log "boot_completed_after=$BOOT_COMPLETED_AFTER"
log "slot_after=$SLOT_AFTER"

if [ "$SLOT_AFTER" = "unknown" ]; then
  fail 6 "slot_after is unknown; cannot verify slot stability"
fi
if [ "$SLOT_AFTER" != "$SLOT_BEFORE" ]; then
  fail 6 "slot changed during boot test: before=$SLOT_BEFORE after=$SLOT_AFTER"
fi

FINISHED_AT=$(now_iso)
STATUS=pass
EXIT_CODE=0
log "done_at=$FINISHED_AT status=pass slot_before=$SLOT_BEFORE slot_after=$SLOT_AFTER captured=1"
if ! write_meta; then
  fail 7 "failed to write metadata: $PSTORE_META"
fi
echo "$PSTORE_RAW"
exit 0
