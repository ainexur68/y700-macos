#!/usr/bin/env bash
# Stage 2 first boot: write userdata + slot_b images, then activate slot b.
# All destructive actions require --apply. Preflight is always read-only.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
FASTBOOT="/g/dev-tools/platform-tools/fastboot.exe"
ROOT_IMAGE="$ROOT_DIR/inputs/ci/userdata-50805173259/userdata-root.img"
BOOT_IMAGE="$ROOT_DIR/inputs/ci/uefi-50825918802/tb321fu-uefi-lzma-boot.img"
VENDOR_IMAGE="$ROOT_DIR/inputs/vendor_boot_b/stage1-gop-safe/vendor_boot_b.img"
VBMETA_IMAGE="$ROOT_DIR/backups/TB321FU-ZUXOS-1.5.10.184/partitions/vbmeta_b.img"
BACKUP_DIR="$ROOT_DIR/backups/TB321FU-ZUXOS-1.5.10.184"

ROOT_BYTES=17466130432
ROOT_SHA="221d18c76ccd6bcc0ec9141508ef109a254783d029b04e3401993450440ccc7a"
BOOT_BYTES=3153920
BOOT_SHA="87c803655265f70a107ce002279521387374b5c1ac4b687f1b9e64d6d00f8a81"
VENDOR_BYTES=100663296
VENDOR_SHA="6de513ca48e7f8289ad7be0c7de4db671dfdc8f808f6d7a8720b20fd1c7d36c9"
VBMETA_BYTES=65536
VBMETA_SHA="e0a3daad8cf38ca626d2debd390165e5c9319a75f7c004e106509e4f78d4b965"

APPLY=0
[[ "${1:-}" == "--apply" ]] && APPLY=1

run_fastboot() { "$FASTBOOT" "$@" < /dev/null; }
sha() { sha256sum "$1" | awk '{print $1}'; }
die() { echo "ABORT: $*" >&2; exit 1; }

check_image() {
  local path="$1" expected_bytes="$2" expected_sha="$3" label="$4"
  [[ -f "$path" ]] || die "missing $label: $path"
  local actual_bytes actual_sha
  actual_bytes="$(stat -c%s "$path")"
  [[ "$actual_bytes" == "$expected_bytes" ]] || die "$label size $actual_bytes != $expected_bytes"
  actual_sha="$(sha "$path")"
  [[ "$actual_sha" == "$expected_sha" ]] || die "$label SHA-256 mismatch: $actual_sha"
  echo "  OK $label: $actual_bytes bytes, sha256=$actual_sha"
}

[[ -x "$FASTBOOT" ]] || die "missing $FASTBOOT"
echo "==> Verifying local artifacts"
check_image "$ROOT_IMAGE" "$ROOT_BYTES" "$ROOT_SHA" "userdata-root.img"
check_image "$BOOT_IMAGE" "$BOOT_BYTES" "$BOOT_SHA" "boot_b (UEFI)"
check_image "$VENDOR_IMAGE" "$VENDOR_BYTES" "$VENDOR_SHA" "vendor_boot_b (stage1-gop-safe)"
check_image "$VBMETA_IMAGE" "$VBMETA_BYTES" "$VBMETA_SHA" "vbmeta_b (stock backup)"

echo "==> Verifying backup manifest"
(cd "$BACKUP_DIR" && sha256sum -c SHA256SUMS.txt --quiet) || die "backup manifest verification failed"
echo "  OK SHA256SUMS.txt: all entries match"

echo "==> Verifying device state"
DEVICES="$(run_fastboot devices | awk 'NF {print $1}')"
[[ -n "$DEVICES" ]] || die "no device in fastboot"
[[ "$(printf '%s\n' "$DEVICES" | wc -l)" -eq 1 ]] || die "multiple fastboot devices"
SLOT="$(run_fastboot getvar current-slot 2>&1 | awk -F': ' '/current-slot/{print $2}' | tr -d '\r')"
[[ "$SLOT" == "a" ]] || die "current-slot=$SLOT, expected a before first slot_b write"
UNLOCKED="$(run_fastboot getvar unlocked 2>&1 | awk -F': ' '/unlocked/{print $2}' | tr -d '\r')"
[[ "$UNLOCKED" == "yes" ]] || die "bootloader is locked"
echo "  OK device=$DEVICES slot=$SLOT unlocked=$UNLOCKED"

if [[ "$APPLY" -eq 0 ]]; then
  echo "DRY RUN: all checks passed. Pass --apply to execute the writes."
  exit 0
fi

echo "==> Writing stage 2 images"
run_fastboot flash userdata "$ROOT_IMAGE"
run_fastboot flash boot_b "$BOOT_IMAGE"
run_fastboot flash vendor_boot_b "$VENDOR_IMAGE"
run_fastboot --disable-verity --disable-verification flash vbmeta_b "$VBMETA_IMAGE"

echo "==> Activating slot b"
run_fastboot --set-active=b
FINAL_SLOT="$(run_fastboot getvar current-slot 2>&1 | awk -F': ' '/current-slot/{print $2}' | tr -d '\r')"
[[ "$FINAL_SLOT" == "b" ]] || die "slot activation failed: $FINAL_SLOT"

echo "==> Rebooting into macOS first boot"
run_fastboot reboot
echo "DONE: slot_a untouched; userdata + slot_b flashed; active slot b."
echo "Next: collect C1 USB CDC log; if ramoops is needed, use scripts/capture_ramoops_recovery_b.sh --apply."
