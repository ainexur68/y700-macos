#!/usr/bin/env bash
# Offline ramoops recovery through the backup slot's recovery_b partition.
# Never erases userdata and never switches slots. Requires --apply to write.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
FASTBOOT="/g/dev-tools/platform-tools/fastboot.exe"
ADB="/g/dev-tools/platform-tools/adb.exe"
TWRP="$ROOT_DIR/inputs/twrp-3.7.1_12-TB321FU-b0006-landscape.img"
BACKUP="$ROOT_DIR/backups/TB321FU-ZUXOS-1.5.10.184/partitions/recovery_b.img"
TWRP_SHA="0d7cf6d0a04afa33e1c8a2f4af11d9afadd6f7a6bff2921890c1ae479812c3c6"
BACKUP_SHA="57da0d3c49a66267094e5a02b5ac1a6c471838f299d7a52bc66c5ed49ad14a47"
APPLY=0
OUTPUT=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) APPLY=1; shift ;;
    --output) OUTPUT="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [[ -z "$OUTPUT" ]]; then
  OUTPUT="$ROOT_DIR/logs/ramoops-recovery-b-$(date +%Y%m%d-%H%M%S).txt"
fi
LOG_DIR="$(dirname "$OUTPUT")"
[[ -d "$LOG_DIR" ]] || mkdir -p "$LOG_DIR"

run_fastboot() { "$FASTBOOT" "$@" < /dev/null; }
run_adb() { "$ADB" "$@" < /dev/null; }
sha() { sha256sum "$1" | awk '{print $1}'; }

die() { echo "ABORT: $*" >&2; exit 1; }

[[ -x "$FASTBOOT" ]] || die "missing $FASTBOOT"
[[ -x "$ADB" ]] || die "missing $ADB"
[[ -f "$TWRP" ]] || die "missing $TWRP"
[[ -f "$BACKUP" ]] || die "missing $BACKUP"
[[ "$(sha "$TWRP")" == "$TWRP_SHA" ]] || die "TWRP image hash mismatch"
[[ "$(sha "$BACKUP")" == "$BACKUP_SHA" ]] || die "recovery_b backup hash mismatch"

DEVICES="$(run_fastboot devices | awk 'NF {print $1}')"
[[ -n "$DEVICES" ]] || die "no device in fastboot"
[[ "$(printf '%s\n' "$DEVICES" | wc -l)" -eq 1 ]] || die "multiple fastboot devices"
SLOT="$(run_fastboot getvar current-slot 2>&1 | awk -F': ' '/current-slot/{print $2}' | tr -d '\r')"
[[ "$SLOT" == "b" ]] || die "current-slot=$SLOT, expected b (backup-slot recovery path)"
UNLOCKED="$(run_fastboot getvar unlocked 2>&1 | awk -F': ' '/unlocked/{print $2}' | tr -d '\r')"
[[ "$UNLOCKED" == "yes" ]] || die "bootloader is locked"

echo "PREFLIGHT OK: device=$DEVICES slot=$SLOT unlocked=$UNLOCKED"
echo "  TWRP:        $TWRP ($TWRP_SHA)"
echo "  recovery_b:  $BACKUP ($BACKUP_SHA)"
echo "  output:      $OUTPUT"
if [[ "$APPLY" -eq 0 ]]; then
  echo "DRY RUN: pass --apply to flash recovery_b, pull ramoops, and restore."
  exit 0
fi

FLASHED=0
RESTORED=0
restore_recovery_b() {
  if [[ "$FLASHED" -eq 1 && "$RESTORED" -eq 0 ]]; then
    echo "Restoring stock recovery_b ..." >&2
    run_adb reboot bootloader > /dev/null 2>&1 || true
    run_fastboot wait-for-device > /dev/null 2>&1 || true
    run_fastboot flash recovery_b "$BACKUP" < /dev/null || true
    RESTORED=1
  fi
}
trap restore_recovery_b EXIT

echo "==> Flashing verified TWRP into recovery_b"
run_fastboot flash recovery_b "$TWRP"
FLASHED=1

echo "==> Booting recovery_b"
run_fastboot reboot recovery
run_adb wait-for-recovery

UID_NOW="$(run_adb shell id -u | tr -d '\r\n')"
[[ "$UID_NOW" == "0" ]] || die "TWRP shell is not root (uid=$UID_NOW)"

echo "==> Pulling ramoops from TWRP"
: > "$OUTPUT"
for node in console-ramoops-0 dmesg-ramoops-0 pmsg-ramoops-0 console-ramoops-1; do
  echo "===== $node =====" >> "$OUTPUT"
  run_adb exec-out "cat /sys/fs/pstore/$node 2>/dev/null || true" >> "$OUTPUT" || true
done
run_adb exec-out 'cat /proc/cmdline 2>/dev/null || true' >> "$OUTPUT" || true
echo "ramoops saved: $OUTPUT ($(stat -c%s "$OUTPUT") bytes)"

echo "==> Restoring stock recovery_b"
run_adb reboot bootloader > /dev/null 2>&1
run_fastboot wait-for-device > /dev/null 2>&1
run_fastboot flash recovery_b "$BACKUP"
RESTORED=1
FINAL_SLOT="$(run_fastboot getvar current-slot 2>&1 | awk -F': ' '/current-slot/{print $2}' | tr -d '\r')"
[[ "$FINAL_SLOT" == "b" ]] || die "slot changed during recovery ($FINAL_SLOT)"
echo "DONE: recovery_b restored, slot remains b, userdata untouched."
