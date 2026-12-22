#!/usr/bin/env bash
# Host-side mock tests for scripts/capture_pstore_after_boot.sh.
# No real device, adb, fastboot, or USB access is used.
set -uo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
SCRIPT="$ROOT/scripts/capture_pstore_after_boot.sh"
WORK=$(mktemp -d "${TMPDIR:-/tmp}/capture-pstore-test.XXXXXX")
cleanup() {
  rm -rf "$WORK"
}
trap cleanup EXIT

mkdir -p "$WORK/bin"

cat > "$WORK/bin/adb" <<'MOCK'
#!/usr/bin/env bash
set -u
d="${MOCK_DIR:?MOCK_DIR not set}"
printf '%s\n' "$*" >> "$d/adb_calls"

if [ "${1:-}" = "devices" ]; then
  if [ -f "$d/adb_rebooted" ] && [ -f "$d/adb_after_fail_remaining" ]; then
    n=$(cat "$d/adb_after_fail_remaining" 2>/dev/null || echo 0)
    if [ "${n:-0}" -gt 0 ]; then
      echo $((n - 1)) > "$d/adb_after_fail_remaining"
      exit 1
    fi
  fi
  if [ -n "${MOCK_ADB_DEVICES_RC:-}" ] && [ "$MOCK_ADB_DEVICES_RC" -ne 0 ]; then
    exit "$MOCK_ADB_DEVICES_RC"
  fi
  if [ -f "$d/adb_rebooted" ]; then
    if [ -f "$d/adb_devices_after" ]; then
      cat "$d/adb_devices_after"
    fi
  else
    if [ -f "$d/adb_devices_before" ]; then
      cat "$d/adb_devices_before"
    fi
  fi
  exit 0
fi

serial=""
if [ "${1:-}" = "-s" ]; then
  serial="${2:-}"
  shift 2
fi
if [ -n "${MOCK_EXPECTED_SERIAL:-}" ] && [ "$serial" != "$MOCK_EXPECTED_SERIAL" ]; then
  echo "mock adb: unexpected serial '$serial' (expected $MOCK_EXPECTED_SERIAL)" >&2
  exit 9
fi

case "${1:-}" in
  reboot)
    if [ "${2:-}" != "bootloader" ]; then
      exit 1
    fi
    if [ -n "${MOCK_ADB_REBOOT_RC:-}" ] && [ "$MOCK_ADB_REBOOT_RC" -ne 0 ]; then
      exit "$MOCK_ADB_REBOOT_RC"
    fi
    touch "$d/adb_rebooted"
    exit 0
    ;;
  shell)
    if [ "${2:-}" = "getprop" ]; then
      case "${3:-}" in
        ro.boot.slot_suffix)
          if [ -n "${MOCK_PROP_SLOT_RC:-}" ] && [ "$MOCK_PROP_SLOT_RC" -ne 0 ]; then
            exit "$MOCK_PROP_SLOT_RC"
          fi
          if [ -f "$d/adb_rebooted" ]; then
            printf '%s\n' "${MOCK_SLOT_AFTER-_a}"
          else
            printf '%s\n' "${MOCK_SLOT_BEFORE-_a}"
          fi
          exit 0
          ;;
        sys.boot_completed)
          printf '%s\n' "${MOCK_BOOT_COMPLETED:-1}"
          exit 0
          ;;
      esac
    fi
    exit 1
    ;;
  exec-out)
    if [ "${2:-}" = "cat" ] && [ "${3:-}" = "/sys/fs/pstore/console-ramoops-0" ]; then
      if [ -n "${MOCK_PSTORE_RC:-}" ] && [ "$MOCK_PSTORE_RC" -ne 0 ]; then
        exit "$MOCK_PSTORE_RC"
      fi
      if [ -f "${MOCK_PSTORE_FILE:-}" ]; then
        cat "$MOCK_PSTORE_FILE"
      fi
      exit 0
    fi
    exit 1
    ;;
esac
exit 1
MOCK

cat > "$WORK/bin/fastboot" <<'MOCK'
#!/usr/bin/env bash
set -u
d="${MOCK_DIR:?MOCK_DIR not set}"
printf '%s\n' "$*" >> "$d/fastboot_calls"

if [ "${1:-}" = "devices" ]; then
  if [ -f "$d/fastboot_fail_remaining" ]; then
    n=$(cat "$d/fastboot_fail_remaining" 2>/dev/null || echo 0)
    if [ "${n:-0}" -gt 0 ]; then
      echo $((n - 1)) > "$d/fastboot_fail_remaining"
      exit 1
    fi
  fi
  if [ -n "${MOCK_FASTBOOT_DEVICES_RC:-}" ] && [ "$MOCK_FASTBOOT_DEVICES_RC" -ne 0 ]; then
    exit "$MOCK_FASTBOOT_DEVICES_RC"
  fi
  if [ -f "$d/fastboot_devices" ]; then
    cat "$d/fastboot_devices"
  fi
  exit 0
fi

serial=""
if [ "${1:-}" = "-s" ]; then
  serial="${2:-}"
  shift 2
fi
if [ -n "${MOCK_EXPECTED_SERIAL:-}" ] && [ "$serial" != "$MOCK_EXPECTED_SERIAL" ]; then
  echo "mock fastboot: unexpected serial '$serial' (expected $MOCK_EXPECTED_SERIAL)" >&2
  exit 9
fi

if [ "${1:-}" = "boot" ]; then
  printf 'Sending boot image %s\n' "${2:-}"
  rc="${MOCK_FASTBOOT_BOOT_RC:-0}"
  if [ "$rc" -eq 0 ]; then
    echo "Booting OKAY"
  else
    echo "Booting FAILED"
  fi
  exit "$rc"
fi
exit 1
MOCK

cat > "$WORK/bin/wslpath" <<'MOCK'
#!/usr/bin/env bash
set -u
if [ "${1:-}" = "-w" ]; then
  printf 'C:\\mock\\%s\n' "$(basename "${2:-candidate.img}")"
  exit 0
fi
printf '%s\n' "${1:-}"
MOCK

chmod +x "$WORK/bin/adb" "$WORK/bin/fastboot" "$WORK/bin/wslpath"

CHECKS=0
FAILURES=0
RC=0

reset_mock_env() {
  unset MOCK_EXPECTED_SERIAL MOCK_SLOT_BEFORE MOCK_SLOT_AFTER MOCK_BOOT_COMPLETED \
    MOCK_PSTORE_FILE MOCK_PSTORE_RC MOCK_FASTBOOT_BOOT_RC MOCK_ADB_REBOOT_RC \
    MOCK_PROP_SLOT_RC MOCK_FASTBOOT_DEVICES_RC MOCK_ADB_DEVICES_RC
  export MOCK_SLOT_BEFORE=_a
  export MOCK_SLOT_AFTER=_a
  export MOCK_BOOT_COMPLETED=1
  export MOCK_PSTORE_FILE="$CASE_DIR/pstore.valid"
  export MOCK_EXPECTED_SERIAL=SER1
}

new_case() {
  local name="$1"
  CASE_DIR="$WORK/cases/$name"
  OUT_DIR="$CASE_DIR/out"
  mkdir -p "$OUT_DIR"
  : > "$CASE_DIR/adb_calls"
  : > "$CASE_DIR/fastboot_calls"
  printf 'List of devices attached\nSER1\tdevice\n\n' > "$CASE_DIR/adb_devices_before"
  printf 'List of devices attached\nSER1\tdevice\n\n' > "$CASE_DIR/adb_devices_after"
  printf 'SER1\tfastboot\n' > "$CASE_DIR/fastboot_devices"
  python3 -c "import sys; sys.stdout.buffer.write(b'VALID_PSTORE_LOG_LINE_' * 6)" > "$CASE_DIR/pstore.valid"
  python3 -c "import sys; sys.stdout.buffer.write(b' ' * 65)" > "$CASE_DIR/pstore.65"
  : > "$CASE_DIR/pstore.empty"
  printf 'mock candidate image payload for %s\n' "$name" > "$CASE_DIR/candidate.img"
  reset_mock_env
}

run_script() {
  env \
    ADB_BIN="$WORK/bin/adb" \
    FASTBOOT_BIN="$WORK/bin/fastboot" \
    WSLPATH_BIN="$WORK/bin/wslpath" \
    MOCK_DIR="$CASE_DIR" \
    FASTBOOT_POLL_TRIES=2 \
    FASTBOOT_POLL_INTERVAL=0 \
    ADB_ONLINE_POLL_TRIES=2 \
    ADB_ONLINE_POLL_INTERVAL=0 \
    PSTORE_POLL_TRIES=2 \
    PSTORE_POLL_INTERVAL=0 \
    BOOT_COMPLETED_POLL_TRIES=1 \
    BOOT_COMPLETED_POLL_INTERVAL=0 \
    "$SCRIPT" "$@" > "$CASE_DIR/stdout.txt" 2> "$CASE_DIR/stderr.txt"
  RC=$?
  return 0
}

meta_get() {
  python3 - "$1" "$2" <<'PY'
import json
import sys

with open(sys.argv[1], encoding='utf-8') as fh:
    meta = json.load(fh)
value = meta.get(sys.argv[2])
if value is None:
    print('')
elif isinstance(value, bool):
    print(str(value).lower())
else:
    print(value)
PY
}

assert_true() {
  local desc="$1"
  shift
  CHECKS=$((CHECKS + 1))
  if ! "$@"; then
    echo "  FAIL: $desc"
    FAILURES=$((FAILURES + 1))
  fi
}

assert_eq() {
  local desc="$1" got="$2" want="$3"
  CHECKS=$((CHECKS + 1))
  if [ "$got" != "$want" ]; then
    echo "  FAIL: $desc (got='$got' want='$want')"
    FAILURES=$((FAILURES + 1))
  fi
}

assert_contains() {
  local desc="$1" haystack="$2" needle="$3"
  CHECKS=$((CHECKS + 1))
  case "$haystack" in
    *"$needle"*) ;;
    *)
      echo "  FAIL: $desc (missing '$needle')"
      FAILURES=$((FAILURES + 1))
      ;;
  esac
}

count_out() {
  find "$OUT_DIR" -maxdepth 1 -type f -name "$1" | wc -l | tr -d ' '
}

first_out() {
  find "$OUT_DIR" -maxdepth 1 -type f -name "$1" | sort | head -n 1
}

# ---------------------------------------------------------------------------
echo "[case] success_auto_single_device"
new_case success
run_script "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
assert_eq "success rc" "$RC" "0"
raw=$(first_out 't1-pstore-*.raw')
meta=$(first_out 't1-pstore-*.json')
bootlog=$(first_out 't1-boot-*.log')
assert_true "raw exists" test -f "$raw"
assert_true "meta exists" test -f "$meta"
assert_true "boot log exists" test -f "$bootlog"
assert_true "raw matches captured payload" cmp -s "$raw" "$CASE_DIR/pstore.valid"
assert_eq "status" "$(meta_get "$meta" status)" "pass"
assert_eq "error is null" "$(meta_get "$meta" error)" ""
assert_eq "exit_code" "$(meta_get "$meta" exit_code)" "0"
assert_eq "image_sha256" "$(meta_get "$meta" image_sha256)" "$(sha256sum "$CASE_DIR/candidate.img" | awk '{print $1}')"
assert_eq "image_bytes" "$(meta_get "$meta" image_bytes)" "$(wc -c < "$CASE_DIR/candidate.img" | tr -d ' ')"
assert_eq "serial" "$(meta_get "$meta" serial)" "SER1"
assert_eq "slot_before" "$(meta_get "$meta" slot_before)" "_a"
assert_eq "slot_after" "$(meta_get "$meta" slot_after)" "_a"
assert_eq "pstore_sha256" "$(meta_get "$meta" pstore_sha256)" "$(sha256sum "$CASE_DIR/pstore.valid" | awk '{print $1}')"
assert_eq "pstore_bytes" "$(meta_get "$meta" pstore_bytes)" "$(wc -c < "$CASE_DIR/pstore.valid" | tr -d ' ')"
assert_true "test_id recorded" test -n "$(meta_get "$meta" test_id)"
assert_true "started_at recorded" test -n "$(meta_get "$meta" started_at)"
assert_true "finished_at recorded" test -n "$(meta_get "$meta" finished_at)"
assert_true "adb_online_at recorded" test -n "$(meta_get "$meta" adb_online_at)"
assert_true "pstore_captured_at recorded" test -n "$(meta_get "$meta" pstore_captured_at)"
assert_eq "stdout final line is raw path" "$(tail -n 1 "$CASE_DIR/stdout.txt")" "$raw"
assert_eq "all adb device commands pinned to SER1" "$(grep -v '^devices$' "$CASE_DIR/adb_calls" | grep -vc '^-s SER1 ' || true)" "0"
assert_true "fastboot boot pinned to SER1" grep -q '^-s SER1 boot ' "$CASE_DIR/fastboot_calls"
assert_eq "fastboot rc logged" "$(grep -c '^fastboot_rc=0$' "$bootlog" || true)" "1"

echo "[case] fastboot_boot_failure_fails_immediately"
new_case fastboot_fail
export MOCK_FASTBOOT_BOOT_RC=1
run_script "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
meta=$(first_out 't1-pstore-*.json')
bootlog=$(first_out 't1-boot-*.log')
assert_true "nonzero rc" test "$RC" -ne 0
assert_true "boot log exists" test -f "$bootlog"
assert_eq "no raw saved" "$(count_out 't1-pstore-*.raw')" "0"
assert_eq "status failed" "$(meta_get "$meta" status)" "failed"
assert_eq "fastboot_rc" "$(meta_get "$meta" fastboot_rc)" "1"
assert_contains "error mentions fastboot" "$(meta_get "$meta" error)" "fastboot boot failed"
assert_eq "no adb pstore read after boot failure" "$(grep -c 'exec-out' "$CASE_DIR/adb_calls" || true)" "0"
assert_contains "boot log records fastboot_rc" "$(cat "$bootlog")" "fastboot_rc=1"

echo "[case] zero_adb_devices_fails_closed"
new_case zero_devices
printf 'List of devices attached\n\n' > "$CASE_DIR/adb_devices_before"
run_script "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
meta=$(first_out 't1-pstore-*.json')
assert_true "nonzero rc" test "$RC" -ne 0
assert_eq "status failed" "$(meta_get "$meta" status)" "failed"
assert_contains "error mentions no adb device" "$(meta_get "$meta" error)" "no adb device"
assert_eq "slot_before unknown" "$(meta_get "$meta" slot_before)" "unknown"
assert_eq "slot_after unknown" "$(meta_get "$meta" slot_after)" "unknown"
assert_eq "no fastboot calls" "$(wc -c < "$CASE_DIR/fastboot_calls" | tr -d ' ')" "0"
assert_eq "no raw saved" "$(count_out 't1-pstore-*.raw')" "0"

echo "[case] multiple_adb_devices_without_serial_fails_closed"
new_case multi_devices
printf 'List of devices attached\nSER1\tdevice\nSER2\tdevice\n\n' > "$CASE_DIR/adb_devices_before"
run_script "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
meta=$(first_out 't1-pstore-*.json')
assert_true "nonzero rc" test "$RC" -ne 0
assert_eq "status failed" "$(meta_get "$meta" status)" "failed"
assert_contains "error mentions multiple" "$(meta_get "$meta" error)" "multiple adb devices"
assert_eq "no fastboot calls" "$(wc -c < "$CASE_DIR/fastboot_calls" | tr -d ' ')" "0"

echo "[case] multiple_adb_devices_with_explicit_serial"
new_case explicit_serial
printf 'List of devices attached\nSER1\tdevice\nSER2\tdevice\n\n' > "$CASE_DIR/adb_devices_before"
printf 'List of devices attached\nSER1\tdevice\nSER2\tdevice\n\n' > "$CASE_DIR/adb_devices_after"
printf 'SER2\tfastboot\n' > "$CASE_DIR/fastboot_devices"
export MOCK_EXPECTED_SERIAL=SER2
run_script --serial SER2 "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
meta=$(first_out 't1-pstore-*.json')
assert_eq "rc" "$RC" "0"
assert_eq "status" "$(meta_get "$meta" status)" "pass"
assert_eq "serial" "$(meta_get "$meta" serial)" "SER2"
assert_eq "adb commands pinned to SER2" "$(grep -v '^devices$' "$CASE_DIR/adb_calls" | grep -vc '^-s SER2 ' || true)" "0"
assert_true "fastboot boot pinned to SER2" grep -q '^-s SER2 boot ' "$CASE_DIR/fastboot_calls"

echo "[case] fastboot_identity_mismatch_fails_closed"
new_case fastboot_mismatch
printf 'OTHER1\tfastboot\n' > "$CASE_DIR/fastboot_devices"
run_script "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
meta=$(first_out 't1-pstore-*.json')
assert_true "nonzero rc" test "$RC" -ne 0
assert_eq "status failed" "$(meta_get "$meta" status)" "failed"
assert_contains "error mentions different device" "$(meta_get "$meta" error)" "different device"
assert_eq "no fastboot boot executed" "$(grep -c ' boot ' "$CASE_DIR/fastboot_calls" || true)" "0"
assert_eq "no raw saved" "$(count_out 't1-pstore-*.raw')" "0"

echo "[case] adb_never_online_fails_closed"
new_case adb_offline
printf 'List of devices attached\n\n' > "$CASE_DIR/adb_devices_after"
run_script "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
meta=$(first_out 't1-pstore-*.json')
bootlog=$(first_out 't1-boot-*.log')
assert_true "nonzero rc" test "$RC" -ne 0
assert_true "boot log preserved" test -f "$bootlog"
assert_eq "status failed" "$(meta_get "$meta" status)" "failed"
assert_contains "error mentions coming online" "$(meta_get "$meta" error)" "come online"
assert_eq "adb_online_at null" "$(meta_get "$meta" adb_online_at)" ""
assert_eq "no raw saved" "$(count_out 't1-pstore-*.raw')" "0"
assert_true "fastboot boot was attempted" grep -q '^-s SER1 boot ' "$CASE_DIR/fastboot_calls"

echo "[case] pstore_placeholder_65_bytes_fails"
new_case pstore_65
export MOCK_PSTORE_FILE="$CASE_DIR/pstore.65"
run_script "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
meta=$(first_out 't1-pstore-*.json')
bootlog=$(first_out 't1-boot-*.log')
assert_true "nonzero rc" test "$RC" -ne 0
assert_true "boot log preserved" test -f "$bootlog"
assert_eq "status failed" "$(meta_get "$meta" status)" "failed"
assert_contains "error mentions pstore capture failed" "$(meta_get "$meta" error)" "pstore capture failed"
assert_eq "pstore_raw null" "$(meta_get "$meta" pstore_raw)" ""
assert_eq "no raw saved" "$(count_out 't1-pstore-*.raw')" "0"
assert_eq "no temp files left" "$(find "$OUT_DIR" -maxdepth 1 -name '.pstore-*' | wc -l | tr -d ' ')" "0"

echo "[case] pstore_empty_0_bytes_fails"
new_case pstore_empty
export MOCK_PSTORE_FILE="$CASE_DIR/pstore.empty"
run_script "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
meta=$(first_out 't1-pstore-*.json')
assert_true "nonzero rc" test "$RC" -ne 0
assert_eq "status failed" "$(meta_get "$meta" status)" "failed"
assert_contains "error mentions pstore capture failed" "$(meta_get "$meta" error)" "pstore capture failed"
assert_eq "no raw saved" "$(count_out 't1-pstore-*.raw')" "0"

echo "[case] slot_changed_fails"
new_case slot_mismatch
export MOCK_SLOT_BEFORE=_a
export MOCK_SLOT_AFTER=_b
run_script "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
meta=$(first_out 't1-pstore-*.json')
bootlog=$(first_out 't1-boot-*.log')
assert_true "nonzero rc" test "$RC" -ne 0
assert_true "boot log preserved" test -f "$bootlog"
assert_eq "status failed" "$(meta_get "$meta" status)" "failed"
assert_eq "slot_before" "$(meta_get "$meta" slot_before)" "_a"
assert_eq "slot_after" "$(meta_get "$meta" slot_after)" "_b"
assert_contains "error mentions slot changed" "$(meta_get "$meta" error)" "slot changed"
assert_eq "captured raw evidence retained" "$(count_out 't1-pstore-*.raw')" "1"

echo "[case] slot_unknown_after_fails"
new_case slot_unknown_after
export MOCK_SLOT_AFTER=""
run_script "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
meta=$(first_out 't1-pstore-*.json')
assert_true "nonzero rc" test "$RC" -ne 0
assert_eq "status failed" "$(meta_get "$meta" status)" "failed"
assert_eq "slot_before" "$(meta_get "$meta" slot_before)" "_a"
assert_eq "slot_after unknown" "$(meta_get "$meta" slot_after)" "unknown"
assert_contains "error mentions unknown" "$(meta_get "$meta" error)" "slot_after is unknown"

echo "[case] slot_unknown_before_fails_before_boot"
new_case slot_unknown_before
export MOCK_SLOT_BEFORE=""
run_script "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
meta=$(first_out 't1-pstore-*.json')
assert_true "nonzero rc" test "$RC" -ne 0
assert_eq "status failed" "$(meta_get "$meta" status)" "failed"
assert_eq "slot_before unknown" "$(meta_get "$meta" slot_before)" "unknown"
assert_eq "slot_after unknown" "$(meta_get "$meta" slot_after)" "unknown"
assert_contains "error mentions slot_before unknown" "$(meta_get "$meta" error)" "slot_before is unknown"
assert_eq "no fastboot calls" "$(wc -c < "$CASE_DIR/fastboot_calls" | tr -d ' ')" "0"

echo "[case] unique_run_id_never_overwrites"
new_case unique_run_id
run_script "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
rc1=$RC
raw1=$(first_out 't1-pstore-*.raw')
rm -f "$CASE_DIR/adb_rebooted"
run_script "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
rc2=$RC
assert_eq "first rc" "$rc1" "0"
assert_eq "second rc" "$rc2" "0"
assert_eq "two distinct raw files" "$(count_out 't1-pstore-*.raw')" "2"
assert_eq "two distinct json files" "$(count_out 't1-pstore-*.json')" "2"
assert_eq "two distinct boot logs" "$(count_out 't1-boot-*.log')" "2"
assert_true "first raw still exists" test -f "$raw1"
assert_true "first raw still matches payload" cmp -s "$raw1" "$CASE_DIR/pstore.valid"

echo "[case] transient_poll_errors_are_retried"
new_case transient_poll_errors
echo 1 > "$CASE_DIR/adb_after_fail_remaining"
echo 1 > "$CASE_DIR/fastboot_fail_remaining"
run_script "$CASE_DIR/candidate.img" t1 "$OUT_DIR"
meta=$(first_out 't1-pstore-*.json')
assert_eq "rc" "$RC" "0"
assert_eq "status" "$(meta_get "$meta" status)" "pass"
assert_eq "raw captured" "$(count_out 't1-pstore-*.raw')" "1"

echo "[case] shell_syntax"
CHECKS=$((CHECKS + 1))
if ! bash -n "$SCRIPT"; then
  echo "  FAIL: bash -n failed for $SCRIPT"
  FAILURES=$((FAILURES + 1))
fi
CHECKS=$((CHECKS + 1))
if ! bash -n "$0"; then
  echo "  FAIL: bash -n failed for $0"
  FAILURES=$((FAILURES + 1))
fi

echo
if [ "$FAILURES" -eq 0 ]; then
  echo "PASS: $CHECKS checks"
  exit 0
fi
echo "FAIL: $FAILURES of $CHECKS checks failed"
exit 1
