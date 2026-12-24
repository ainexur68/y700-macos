#!/usr/bin/env bash
# Stage 2/3: supervised device identity, explicit bootloader transition, and Fastboot baseline.
# Permitted device commands only: adb devices, adb shell read-only, adb reboot bootloader,
# fastboot devices, fastboot getvar all/product/current-slot/unlocked.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
ADB="${ADB:-/mnt/g/dev-tools/platform-tools/adb.exe}"
FB="${FB:-/mnt/g/dev-tools/platform-tools/fastboot.exe}"
REDDOT='<REDACTED_SERIAL>'

now() { date -u +%FT%TZ; }
log() { printf '%s | %s\n' "$(now)" "$*" >> "$LOGF"; }
redact() { sed -E "s/[A-Za-z0-9]{8,16}([[:space:]]*(device|fastboot|recovery|sideload|unknown))/$REDDOT\1/g; s/(serialno|pserialno)[: ]+[^[:space:]]+/\1: $REDDOT/Ig"; }
clean() { tr -d '\r' | sed -e 's/[[:space:]]*$//'; }

RUN_TAG=$(date -u +%Y%m%dT%H%M%SZ)
# Work relative to ROOT: Git Bash cannot mkdir or redirect to //wsl.localhost/...
# UNC absolute paths (MSYS2 resolves //wsl.localhost as a read-only root).
cd "$ROOT" || { echo "BLOCKED: cannot enter run root" >&2; exit 10; }
# Invalidate any previous successful-run pointer before beginning a new attempt.
printf 'PREFLIGHT_IN_PROGRESS %s\\n' "$RUN_TAG" > current-run-dir.txt
RUN_DIR="$ROOT/runs/$RUN_TAG"
mkdir -p runs
mkdir "runs/$RUN_TAG" || { echo "BLOCKED: run directory already exists" >&2; exit 10; }
LOGF='operations.log'
cd "$RUN_DIR"
IMAGE="$ROOT/artifact-extract/candidate/tb321fu-boot-v4-embedded-payload.img"
EXPECTED_SHA=f72bb52c4987214cb3a48e1e851a37e254d76eb313a2c64274af7010c4015628
EXPECTED_SIZE=40960000
if [ ! -s "$IMAGE" ] || [ "$(wc -c < "$IMAGE" | tr -d ' ')" != "$EXPECTED_SIZE" ] \
   || [ "$(sha256sum "$IMAGE" | awk '{print $1}')" != "$EXPECTED_SHA" ]; then
  log "phase2 | BLOCKED: current diagnostic image missing or hash/size mismatch"
  exit 1
fi
if ! python3 - "$ROOT/image-verification.json" "$EXPECTED_SHA" "$EXPECTED_SIZE" <<'PY'
import json, sys
from pathlib import Path
try:
    d=json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    ok=(d.get("all_pass") is True and d.get("actual_sha256")==sys.argv[2]
        and int(d.get("actual_size",-1))==int(sys.argv[3])
        and d.get("candidate_purpose")=="early-entry-diagnostic")
    raise SystemExit(0 if ok else 1)
except Exception:
    raise SystemExit(1)
PY
then
  log "phase2 | BLOCKED: independent current-candidate verification missing/stale/failed"
  exit 1
fi
# Human operator must remain at the device for the entire state-changing sequence.
if [ ! -t 0 ]; then
  log "phase2 | BLOCKED: interactive operator confirmation required"
  exit 10
fi
printf 'Confirm a human operator is physically present at the TB321FU and can use its power/volume keys and reconnect USB. Type YES: '
OPERATOR_CONFIRM=""
if ! read -r OPERATOR_CONFIRM; then
  log "operator confirmation input unavailable"
  exit 10
fi
if [ "$OPERATOR_CONFIRM" != "YES" ]; then
  log "phase2 | BLOCKED: operator did not confirm"
  exit 10
fi
log "phase2 | human operator presence confirmed"
log "phase2 | begin supervised device identity and bootloader-transition preflight"

# --- ADB phase -----------------------------------------------------------
"$ADB" devices -l > adb-devices-before.raw 2>/dev/null || true
redact < adb-devices-before.raw > adb-devices-before.txt
dev_count=$(awk 'NR>1 && NF>=2 {c++} END {print c+0}' adb-devices-before.raw)
if [ "$dev_count" -gt 1 ]; then
  log "phase2 | ABORT: multiple adb devices ($dev_count)"
  exit 2
fi
SERIAL=""
if [ "$dev_count" -eq 1 ]; then
  SERIAL=$(awk 'NR>1 && NF>=2 {print $1; exit}' adb-devices-before.raw)
  STATE=$(awk -v s="$SERIAL" '$1==s {print $2; exit}' adb-devices-before.raw | clean)
  if [ "$STATE" != "device" ]; then
    log "phase2 | ABORT: adb state=$STATE"
    exit 2
  fi
  MODEL=$("$ADB" -s "$SERIAL" shell getprop ro.product.model | clean)
  DEVICE=$("$ADB" -s "$SERIAL" shell getprop ro.product.device | clean)
  SLOT_ANDROID=$("$ADB" -s "$SERIAL" shell getprop ro.boot.slot_suffix | clean)
  BOOT_COMPLETED=$("$ADB" -s "$SERIAL" shell getprop sys.boot_completed | clean)
  BUILD_ID=$("$ADB" -s "$SERIAL" shell getprop ro.build.display.id | clean)
  BATTERY=$("$ADB" -s "$SERIAL" shell dumpsys battery | grep -E 'level:|status:|temperature:' | clean)
  {
    echo "# $(now) Android-side read-only diagnostics (serial redacted)"
    echo "model=$MODEL"
    echo "device=$DEVICE"
    echo "slot_suffix=$SLOT_ANDROID"
    echo "sys.boot_completed=$BOOT_COMPLETED"
    echo "ro.build.display.id=$BUILD_ID"
    echo "$BATTERY"
  } > android-readonly-before.txt
  log "phase2 | android model=$MODEL device=$DEVICE slot=$SLOT_ANDROID boot_completed=$BOOT_COMPLETED battery=$(echo "$BATTERY" | grep level | tr -d ' ')"
  if [ "$MODEL" != "TB321FU" ] || [ "$DEVICE" != "TB321FU" ]; then
    log "phase2 | ABORT: device identity mismatch model=$MODEL device=$DEVICE"
    exit 3
  fi
  # Preserve pre-candidate pstore for stale-versus-new marker comparison.
  # TB321FU SELinux denies directory listing on uid=2000(shell) while direct
  # cat of console-ramoops-0 succeeds; fall back explicitly and record method.
  PSTORE_BEFORE="$RUN_DIR/pstore-before"
  mkdir -p pstore-before
  : > "$PSTORE_BEFORE/manifest.txt"
  enumeration_method='ls'
  if ! "$ADB" -s "$SERIAL" shell 'ls -1 /sys/fs/pstore' > pstore-before/list.raw 2>&1; then
    enumeration_method='direct_cat_console-ramoops-0'
  fi
  PSTORE_ENTRIES=$(clean < pstore-before/list.raw)
  # adb shell can exit 0 while printing "ls: ... Permission denied" on stdout;
  # never treat error text as pstore entry names.
  if [ -z "$PSTORE_ENTRIES" ] \
     || printf '%s\n' "$PSTORE_ENTRIES" | grep -vqE '^[A-Za-z0-9._-]+$'; then
    enumeration_method='direct_cat_console-ramoops-0'
    PSTORE_ENTRIES='console-ramoops-0'
  fi
  printf 'enumeration_method=%s\n' "$enumeration_method" >> "$PSTORE_BEFORE/manifest.txt"
  for entry in $PSTORE_ENTRIES; do
    safe=$(printf '%s' "$entry" | sed 's/[^A-Za-z0-9._-]/_/g')
    "$ADB" -s "$SERIAL" exec-out "cat /sys/fs/pstore/$entry" > "pstore-before/$safe" 2>/dev/null || true
    if [ -s "pstore-before/$safe" ]; then
      bytes=$(wc -c < "pstore-before/$safe" | tr -d ' ')
      digest=$(sha256sum "pstore-before/$safe" | awk '{print $1}')
      printf '%s bytes=%s sha256=%s\n' "$safe" "$bytes" "$digest" >> "$PSTORE_BEFORE/manifest.txt"
    else
      rm -f "pstore-before/$safe" 2>/dev/null || true
    fi
  done
  captured=$(grep -c ' bytes=' "$PSTORE_BEFORE/manifest.txt" || true)
  if [ "$captured" -eq 0 ]; then
    printf 'snapshot_status=blocked\n' >> "$PSTORE_BEFORE/manifest.txt"
    log "phase2 | ABORT: cannot snapshot pre-candidate /sys/fs/pstore; device remains on Android"
    exit 6
  fi
  printf 'snapshot_status=complete\n' >> "$PSTORE_BEFORE/manifest.txt"
  log "phase2 | preserved pre-candidate pstore entries=$captured method=$enumeration_method"
  log "phase2 | action: adb -s <REDACTED_SERIAL> reboot bootloader"
  "$ADB" -s "$SERIAL" reboot bootloader
  log "phase2 | adb reboot bootloader returned 0"
else
  log "phase2 | no adb device; checking existing fastboot state"
fi

# --- Fastboot enumeration ------------------------------------------------
FB_FOUND=0
for i in $(seq 1 240); do
  "$FB" devices > fastboot-devices.raw 2>/dev/null || true
  clean < fastboot-devices.raw > fastboot-devices.clean
  redact < fastboot-devices.clean > fastboot-devices.txt
  fb_count=$(awk 'NF>=2 {c++} END {print c+0}' fastboot-devices.clean)
  if [ "$fb_count" -eq 1 ]; then
    fb_serial=$(awk 'NF>=2 {print $1; exit}' fastboot-devices.clean)
    fb_state=$(awk 'NF>=2 {print $2; exit}' fastboot-devices.clean)
    if [ -n "$SERIAL" ] && [ "$fb_serial" != "$SERIAL" ]; then
      log "phase2 | ABORT: fastboot serial differs from adb serial"
      exit 4
    fi
    if [ "$fb_state" != "fastboot" ]; then
      log "phase2 | ABORT: fastboot state=$fb_state"
      exit 4
    fi
    SERIAL=$fb_serial
    FB_FOUND=1
    break
  elif [ "$fb_count" -gt 1 ]; then
    log "phase2 | ABORT: multiple fastboot devices"
    exit 4
  fi
  sleep 0.5
done
if [ "$FB_FOUND" -ne 1 ]; then
  log "phase2 | ABORT: fastboot device did not appear within 120s"
  exit 4
fi
log "phase2 | fastboot stable on same device serial"

# --- Read-only getvars ---------------------------------------------------
"$FB" -s "$SERIAL" getvar all > fastboot-getvar-all.raw 2>&1
"$FB" -s "$SERIAL" getvar product > fastboot-getvar-product.raw 2>&1
"$FB" -s "$SERIAL" getvar current-slot > fastboot-getvar-current-slot.raw 2>&1
"$FB" -s "$SERIAL" getvar unlocked > fastboot-getvar-unlocked.raw 2>&1
for f in fastboot-getvar-all fastboot-getvar-product fastboot-getvar-current-slot fastboot-getvar-unlocked; do
  clean < "$f.raw" > "$f.clean"
  redact < "$f.clean" > "$f.txt"
done

{
  echo "# $(now) fastboot baseline (serial/identifiers redacted)"
  echo "## fastboot devices"
  cat fastboot-devices.txt
  echo "## fastboot getvar product"
  cat fastboot-getvar-product.txt
  echo "## fastboot getvar current-slot"
  cat fastboot-getvar-current-slot.txt
  echo "## fastboot getvar unlocked"
  cat fastboot-getvar-unlocked.txt
  echo "## fastboot getvar all"
  cat fastboot-getvar-all.txt
} > fastboot-before.txt

getvar() { grep -i "^(bootloader) $1:" fastboot-getvar-all.txt | head -1 | sed -E 's/.*: *//' | clean; }
PRODUCT=$(grep -i '^product *:' fastboot-getvar-product.txt | head -1 | sed -E 's/.*: *//' | clean)
SLOT=$(grep -i '^current-slot *:' fastboot-getvar-current-slot.txt | head -1 | sed -E 's/.*: *//' | clean)
UNLOCKED=$(grep -i '^unlocked *:' fastboot-getvar-unlocked.txt | head -1 | sed -E 's/.*: *//' | clean)
MODELNAME=$(getvar modelname)
BUILD_ID=$(getvar build.display.id)
BATTERY_SOC_OK=$(getvar battery-soc-ok)
BATTERY_VOLTAGE=$(getvar battery-voltage)
KERNEL_TYPE=$(getvar kernel)
case "$SLOT" in a|_a) SLOT_NORM=a ;; b|_b) SLOT_NORM=b ;; *) SLOT_NORM=unknown ;; esac
log "phase2 | fastboot product=$PRODUCT modelname=$MODELNAME current-slot=$SLOT ($SLOT_NORM) unlocked=$UNLOCKED battery_soc_ok=$BATTERY_SOC_OK voltage=${BATTERY_VOLTAGE}mV kernel=$KERNEL_TYPE"

if [ "$PRODUCT" != "kirby" ] && [[ "$PRODUCT" != *TB321FU* ]]; then
  log "phase2 | ABORT: product mismatch ($PRODUCT)"
  exit 5
fi
if [ "$MODELNAME" != "TB321FU" ]; then
  log "phase2 | ABORT: modelname mismatch ($MODELNAME)"
  exit 5
fi
if [ "$UNLOCKED" != "yes" ]; then
  log "phase2 | ABORT: bootloader not unlocked ($UNLOCKED)"
  exit 5
fi
if [ "$SLOT_NORM" = "unknown" ]; then
  log "phase2 | ABORT: current-slot not readable ($SLOT)"
  exit 5
fi
if [ "$BATTERY_SOC_OK" != "yes" ]; then
  log "phase2 | ABORT: battery SOC not ok ($BATTERY_SOC_OK)"
  exit 5
fi

# --- Redacted device info ------------------------------------------------
{
  echo "# TB321FU device identity (redacted), captured $(now)"
  echo "model=$MODELNAME"
  echo "fastboot_product=$PRODUCT (TB321FU / SM8650 codename kirby)"
  echo "current_slot=$SLOT_NORM (fastboot raw: $SLOT)"
  echo "android_slot_before=${SLOT_ANDROID:-not_read_in_this_resume}"
  echo "bootloader_unlocked=$UNLOCKED"
  echo "flash_lock=$(getvar flash_lock)"
  echo "battery_soc_ok=$BATTERY_SOC_OK"
  echo "battery_voltage_mv=$BATTERY_VOLTAGE"
  echo "boot_completed_before=${BOOT_COMPLETED:-unknown}"
  echo "build_id=$BUILD_ID"
  echo "kernel=$KERNEL_TYPE"
  echo "usb_transport=stable (single fastboot device on same serial)"
} > device-info-redacted.txt

# --- Stage 3: pre-boot safety audit --------------------------------------
IMAGE="$ROOT/artifact-extract/candidate/tb321fu-boot-v4-embedded-payload.img"
SIZE=$(wc -c < "$IMAGE" | tr -d ' ')
SHA=$(sha256sum "$IMAGE" | awk '{print $1}')
WIN_IMAGE=$(wslpath -w "$IMAGE" | tr -d '\r')
BOOT_CMD="fastboot boot $WIN_IMAGE"
{
  echo "# $(now) pre-boot safety audit"
  echo "current_slot=$SLOT_NORM"
  echo "product=$PRODUCT"
  echo "modelname=$MODELNAME"
  echo "unlocked=$UNLOCKED"
  echo "fastboot_devices=$(cat fastboot-devices.txt | tr '\n' ' ')"
  echo "image_sha256=$SHA"
  echo "image_size_bytes=$SIZE"
  echo "boot_command=$BOOT_CMD"
  echo "forbidden_commands=flash,erase,format,set_active,--set-active,GPT/partition writes,unlock/lock,userdata erase"
  echo "audit_result=PASS (single authorized zero-write temp boot only)"
} > pre-boot-audit.txt
log "phase3 | safety audit PASS; image=$SHA size=$SIZE slot=$SLOT_NORM product=$PRODUCT unlocked=$UNLOCKED"
(cd "$ROOT" && printf 'runs/%s\n' "$RUN_TAG" > current-run-dir.txt)
echo "STAGE2_3_PASS slot=$SLOT_NORM product=$PRODUCT model=$MODELNAME unlocked=$UNLOCKED sha256=$SHA size=$SIZE run_dir=runs/$RUN_TAG"
