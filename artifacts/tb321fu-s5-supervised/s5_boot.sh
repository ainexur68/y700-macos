#!/usr/bin/env bash
# Stage 5: single authorized zero-write `fastboot boot` for the S5 progression
# candidate, then passive observation and read-only evidence collection. Never
# runs flash/erase/set-active/GPT writes. Never automatically reboots the device;
# if the candidate hangs, only the human operator may recover the device.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
if [ -z "${ADB:-}" ]; then
  if [ -x /mnt/g/dev-tools/platform-tools/adb.exe ]; then ADB=/mnt/g/dev-tools/platform-tools/adb.exe
  elif [ -x /g/dev-tools/platform-tools/adb.exe ]; then ADB=/g/dev-tools/platform-tools/adb.exe
  else ADB=adb
  fi
fi
if [ -z "${FB:-}" ]; then
  if [ -x /mnt/g/dev-tools/platform-tools/fastboot.exe ]; then FB=/mnt/g/dev-tools/platform-tools/fastboot.exe
  elif [ -x /g/dev-tools/platform-tools/fastboot.exe ]; then FB=/g/dev-tools/platform-tools/fastboot.exe
  else FB=fastboot
  fi
fi
win_path() {
  if command -v wslpath >/dev/null 2>&1; then wslpath -w "$1" | tr -d '\r'
  elif command -v cygpath >/dev/null 2>&1; then cygpath -w "$1" | tr -d '\r'
  else printf '%s\n' "$1"
  fi
}
RUN_REL=$(cat "$ROOT/current-run-dir.txt" 2>/dev/null || true)
case "$RUN_REL" in runs/*) ;; *) echo "BLOCKED: current-run-dir.txt missing or invalid" >&2; exit 10 ;; esac
case "$RUN_REL" in *..*) echo "BLOCKED: invalid run directory" >&2; exit 10 ;; esac
RUN_DIR="$ROOT/$RUN_REL"
if [ ! -d "$RUN_DIR" ] || [ ! -s "$RUN_DIR/pre-boot-audit.txt" ]; then
  echo "BLOCKED: matching stage2 run or pre-boot audit missing" >&2
  exit 10
fi
if [ ! -f "$RUN_DIR/pstore-before/manifest.txt" ] || ! grep -Fxq "snapshot_status=complete" "$RUN_DIR/pstore-before/manifest.txt"; then
  echo "BLOCKED: no pre-candidate pstore baseline; rerun supervised stage2 from Android ADB" >&2
  exit 10
fi
OUT_DIR="$RUN_DIR/stage5"
if [ -e "$OUT_DIR" ]; then
  echo "BLOCKED: stage5 already attempted for this run; no automatic retry" >&2
  exit 10
fi
# Create stage5 relative to RUN_DIR: Git Bash cannot mkdir/redirect to
# //wsl.localhost/... UNC absolute paths (MSYS2 resolves //wsl.localhost as
# a read-only root). All writes below use relative paths inside stage5.
cd "$RUN_DIR" || { echo "BLOCKED: cannot enter run directory" >&2; exit 10; }
mkdir -p stage5
cd stage5
LOGF='operations.log'
IMAGE="$ROOT/artifact-extract/candidate/tb321fu-boot-v4-embedded-payload.img"
EXPECTED_SHA=272003013e7e9980af3929a4bfccbc9da5011d25bb93cac8fa7cd961186cb562
EXPECTED_SIZE=40976384
TIMELINE='device-state-timeline.log'
BOOTLOG='fastboot-boot.log'
PSTORE_DIR='pstore-after'
AUDIT="$RUN_DIR/pre-boot-audit.txt"
RUN_SECONDS=${RUN_SECONDS:-900}

now() { date -u +%FT%TZ; }
log() { printf '%s | %s\n' "$(now)" "$*" >> "$LOGF"; }
tl() { printf '%s | %s\n' "$(now)" "$*" | tee -a "$TIMELINE"; }
clean() { tr -d '\r' | sed -e 's/[[:space:]]*$//'; }
redact() { sed -E 's/([A-Za-z0-9]{8,16})([[:space:]]+(device|fastboot|recovery|sideload|unknown))/<REDACTED_SERIAL>\2/g; s/((p)?serialno[: ]+)[^[:space:]]+/\1<REDACTED_SERIAL>/Ig'; }

MONITOR_PID=""
cleanup_monitor() {
  if [ -n "$MONITOR_PID" ] && kill -0 "$MONITOR_PID" 2>/dev/null; then
    log "phase5 | cleanup: stopping monitor after early stage5 exit"
    kill "$MONITOR_PID" 2>/dev/null || true
    wait "$MONITOR_PID" 2>/dev/null || true
  fi
}
trap cleanup_monitor EXIT

mkdir -p "pstore-after"
: > "$TIMELINE"
: > "$BOOTLOG"

# A human operator must be physically present before the temporary boot.
if [ ! -t 0 ]; then
  log "phase5 | BLOCKED: interactive operator confirmation required; fastboot boot NOT executed"
  exit 10
fi
# --- Final pre-flight gate ------------------------------------------------
SIZE=$(wc -c < "$IMAGE" | tr -d ' ')
SHA=$(sha256sum "$IMAGE" | awk '{print $1}')
if [ "$SIZE" != "$EXPECTED_SIZE" ] || [ "$SHA" != "$EXPECTED_SHA" ]; then
  log "phase5 | ABORT: image integrity mismatch size=$SIZE sha=$SHA"
  exit 1
fi
if ! python3 - "$ROOT/image-verification.json" "$SHA" "$SIZE" <<'PY'
import json, sys
from pathlib import Path
try:
    d=json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    ok=(d.get("all_pass") is True and d.get("actual_sha256")==sys.argv[2]
        and int(d.get("actual_size",-1))==int(sys.argv[3])
        and d.get("stage")=="s5-early-init-progression-candidate"
        and d.get("candidate_purpose")=="s5-early-init-progression"
        and d.get("macos_userspace_boot_expected") is False
        and d.get("supervised_manual_recovery_required") is True)
    raise SystemExit(0 if ok else 1)
except Exception:
    raise SystemExit(1)
PY
then
  log "phase5 | ABORT: S5 independent image-verification.json missing, stale, or failed"
  exit 1
fi
if ! grep -q '^audit_result=PASS' "$AUDIT" \
   || ! grep -Fxq "image_sha256=$SHA" "$AUDIT" \
   || ! grep -Fxq "image_size_bytes=$SIZE" "$AUDIT" \
   || ! grep -Fxq "candidate_purpose=s5-early-init-progression" "$AUDIT" \
   || ! grep -Fxq "no_automatic_early_reset=true" "$AUDIT" \
   || ! grep -Fxq "progression_expected=Y7XNULG1:armini:05,bsdini:06" "$AUDIT"; then
  log "phase5 | ABORT: pre-boot audit missing PASS or bound to a different image/candidate"
  exit 1
fi
fb_now=$("$FB" devices 2>/dev/null | clean)
fb_count=$(printf '%s\n' "$fb_now" | awk 'NF>=2 {c++} END {print c+0}')
if [ "$fb_count" -ne 1 ]; then
  log "phase5 | ABORT: expected exactly one fastboot device, got $fb_count"
  exit 2
fi
SERIAL=$(printf '%s\n' "$fb_now" | awk 'NF>=2 {print $1; exit}')
FB_ALL=$("$FB" -s "$SERIAL" getvar all 2>&1 || true)
fb_getvar() {
  local key="$1"
  printf '%s\n' "$FB_ALL" | awk -v key="$key" '
    tolower($0) ~ tolower(key) ":" {
      sub(/^.*:[[:space:]]*/, "")
      print
      exit
    }' | clean
}
PRODUCT=$(fb_getvar product)
MODELNAME=$(fb_getvar modelname)
SLOT_RAW=$(fb_getvar current-slot)
UNLOCKED=$(fb_getvar unlocked)
SLOT_NORM=$(printf '%s' "$SLOT_RAW" | sed 's/^_//')
if [ "$PRODUCT" != "kirby" ] || [ "$MODELNAME" != "TB321FU" ] || [ "$UNLOCKED" != "yes" ] \
   || [[ "$SLOT_NORM" != "a" && "$SLOT_NORM" != "b" ]]; then
  log "phase5 | ABORT: live Fastboot identity/state invalid product=$PRODUCT model=$MODELNAME slot=$SLOT_NORM unlocked=$UNLOCKED"
  exit 2
fi
for expected in "product=$PRODUCT" "modelname=$MODELNAME" "unlocked=$UNLOCKED" "current_slot=$SLOT_NORM"; do
  if ! grep -Fxq "$expected" "$AUDIT"; then
    log "phase5 | ABORT: pre-boot audit does not match current Fastboot state ($expected)"
    exit 2
  fi
done
# Start the host-side PnP/CDC monitor before the one permitted boot command.
WIN_OUT_DIR=$(win_path "$OUT_DIR")
WIN_MONITOR=$(win_path "$ROOT/monitor_cdc.ps1")
MONITOR_SECONDS=$((RUN_SECONDS + 120))
# Remove stale evidence so monitor_start can only come from this run.

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$WIN_MONITOR" -Seconds "$MONITOR_SECONDS" -OutDir "$WIN_OUT_DIR" > monitor-process.log 2>&1 &
MONITOR_PID=$!
MONITOR_READY=0
for _ in $(seq 1 30); do
  if ! kill -0 "$MONITOR_PID" 2>/dev/null; then
    log "phase5 | BLOCKED: CDC/PnP monitor exited before boot; no device command issued"
    cat "$OUT_DIR/monitor-process.log" >> "$LOGF" 2>/dev/null || true
    exit 11
  fi
  if grep -q 'monitor_start' "$OUT_DIR/usb-monitor.log" 2>/dev/null; then
    MONITOR_READY=1
    break
  fi
  sleep 1
done
if [ "$MONITOR_READY" -ne 1 ]; then
  log "phase5 | BLOCKED: CDC/PnP monitor did not establish startup record; no device command issued"
  kill "$MONITOR_PID" 2>/dev/null || true
  exit 11
fi

WIN_IMAGE=$(win_path "$IMAGE")
log "phase5 | pre-boot gate PASS; device in fastboot, image=$SHA size=$SIZE"

printf 'FINAL CHECK: you are beside the TB321FU, can operate its physical keys and USB cable if it stops responding, and approve this one zero-write fastboot boot. Type YES to continue: '
OPERATOR_CONFIRM=""
if ! read -r OPERATOR_CONFIRM; then
  log "operator confirmation input unavailable"
  exit 10
fi
if [ "$OPERATOR_CONFIRM" != "YES" ]; then
  log "phase5 | BLOCKED: operator did not confirm; fastboot boot NOT executed"
  exit 10
fi
log "phase5 | human operator confirmed physical presence and recovery readiness"
tl "pre_boot slot=$SLOT_NORM sha256=$SHA size=$SIZE state=fastboot"

# --- THE SINGLE AUTHORIZED BOOT COMMAND -----------------------------------
CMD="fastboot boot $WIN_IMAGE"
log "phase5 | EXEC $CMD"
tl "exec_command=$CMD"
printf '%s | exec: %s\n' "$(now)" "$CMD" >> "$BOOTLOG"
"$FB" boot "$WIN_IMAGE" >> "$BOOTLOG" 2>&1
RC=$?
printf '%s | fastboot_rc=%d\n' "$(now)" "$RC" >> "$BOOTLOG"
log "phase5 | fastboot boot rc=$RC"
tl "fastboot_boot_rc=$RC"
if [ "$RC" -ne 0 ]; then
  log "phase5 | fastboot boot rejected image; no device reboot performed"
  exit 3
fi

# --- Passive observation --------------------------------------------------
LAST_STATE=booting
START_UNIX=$(date +%s)
PSTORE_CAPTURED=0
ADB_SEEN=0
FB_RESEEN=0
BOOT_COMPLETED=0
SLOT_AFTER=unknown
MANUAL_RECOVERY_HINTED=0
MANUAL_RECOVERY_HINT_SECONDS=${MANUAL_RECOVERY_HINT_SECONDS:-60}

capture_pstore_once() {
  local tag=${1:-initial}
  local entries
  entries=$("$ADB" -s "$SERIAL" shell 'ls /sys/fs/pstore' 2>/dev/null | clean | grep -v '^$' || true)
  if [ -z "$entries" ]; then
    # SELinux denies /sys/fs/pstore listing on TB321FU ADB shell; direct cat
    # of console-ramoops-0 remains readable and is the verified baseline path.
    entries='console-ramoops-0'
  fi
  for e in $entries; do
    local safe=${e//[^A-Za-z0-9._-]/_}
    local out="$PSTORE_DIR/${tag}__${safe}.raw"
    if [ -e "$out" ]; then continue; fi
    "$ADB" -s "$SERIAL" exec-out "cat /sys/fs/pstore/$e" > "$out" 2>/dev/null || true
    local sz
    sz=$(wc -c < "$out" | tr -d ' ')
    if [ "$sz" -eq 0 ]; then
      rm -f "$out" 2>/dev/null || true
    elif [ -f "$RUN_DIR/pstore-before/$e" ] && cmp -s "$RUN_DIR/pstore-before/$e" "$out"; then
      # Identical pre-boot pstore content is stale evidence, not a post-candidate marker.
      rm -f "$out" 2>/dev/null || true
    fi
  done
  local total
  total=$(find "$PSTORE_DIR" -name "${tag}__*.raw" -printf '%s\n' 2>/dev/null | awk '{s+=$1} END {print s+0}')
  if [ "$total" -gt 0 ]; then
    PSTORE_CAPTURED=1
    tl "pstore_captured tag=$tag total_bytes=$total"
    return 0
  fi
  return 1
}

while true; do
  NOW_UNIX=$(date +%s)
  if [ $((NOW_UNIX - START_UNIX)) -ge "$RUN_SECONDS" ]; then
    tl "observation_timeout seconds=$RUN_SECONDS"
    break
  fi
  if [ "$MANUAL_RECOVERY_HINTED" -eq 0 ] && [ "$ADB_SEEN" -eq 0 ] \
     && [ $((NOW_UNIX - START_UNIX)) -ge "$MANUAL_RECOVERY_HINT_SECONDS" ]; then
    printf 'INFO: no automatic reset exists in this candidate. If the device appears hung/dark, hold Power to reboot it manually; this script never reboots the device.\n' >&2
    tl "manual_recovery_window_open after_seconds=$MANUAL_RECOVERY_HINT_SECONDS"
    MANUAL_RECOVERY_HINTED=1
  fi

  adb_state=$("$ADB" devices 2>/dev/null | awk -v s="$SERIAL" '$1==s {print $2; exit}' | clean)
  fb_state=$("$FB" devices 2>/dev/null | awk -v s="$SERIAL" '$1==s {print $2; exit}' | clean)

  if [ "$fb_state" = "fastboot" ]; then
    if [ "$LAST_STATE" != "fastboot" ]; then
      tl "state_change to=fastboot (candidate exited or recovered to bootloader)"
      "$FB" -s "$SERIAL" getvar all 2>&1 | redact > fastboot-after.txt
      "$FB" -s "$SERIAL" getvar current-slot 2>&1 | redact >> fastboot-after.txt
      "$FB" -s "$SERIAL" getvar unlocked 2>&1 | redact >> fastboot-after.txt
      SLOT_AFTER=$(grep -i '^current-slot *:' fastboot-after.txt | head -1 | sed -E 's/.*: *//' | clean)
      FB_RESEEN=1
      LAST_STATE=fastboot
    fi
    if [ "$FB_RESEEN" -eq 1 ] && [ "$PSTORE_CAPTURED" -eq 1 ]; then
      break
    fi
  elif [ "$adb_state" = "device" ]; then
    if [ "$LAST_STATE" != "adb" ]; then
      tl "state_change to=adb (Android path active)"
      LAST_STATE=adb
    fi
    ADB_SEEN=1
    if [ "$PSTORE_CAPTURED" -eq 0 ]; then
      # Retry on every loop tick until the observation window closes:
      # /sys/fs/pstore/console-ramoops-0 may not be readable immediately
      # after Android comes back, and a short 10-attempt burst can miss it.
      capture_pstore_once "adb" || true
    fi
    bc=$("$ADB" -s "$SERIAL" shell getprop sys.boot_completed 2>/dev/null | clean)
    if [ "$bc" = "1" ]; then
      if [ "$BOOT_COMPLETED" -eq 0 ]; then
        tl "android_boot_completed=1"
        BOOT_COMPLETED=1
      fi
      SLOT_AFTER=$("$ADB" -s "$SERIAL" shell getprop ro.boot.slot_suffix 2>/dev/null | clean)
      if [ "$PSTORE_CAPTURED" -eq 1 ]; then
        break
      fi
    fi
  elif [ -z "$adb_state" ] && [ -z "$fb_state" ]; then
    if [ "$LAST_STATE" != "offline" ]; then
      tl "state_change to=offline (USB CDC/boot transition; monitor continues)"
      LAST_STATE=offline
    fi
  fi

  sleep 1
done

# --- Read-only Android diagnostics if Android is online -------------------
if [ "$ADB_SEEN" -eq 1 ] && [ -n "$("$ADB" devices 2>/dev/null | awk -v s="$SERIAL" '$1==s && $2=="device" {print $1}')" ]; then
  "$ADB" -s "$SERIAL" shell dmesg > dmesg-after.txt 2>/dev/null || true
  "$ADB" -s "$SERIAL" shell getprop > getprop-after.txt 2>/dev/null || true
  "$ADB" -s "$SERIAL" shell cat /proc/cmdline > cmdline-after.txt 2>/dev/null || true
  "$ADB" -s "$SERIAL" shell cat /proc/cpuinfo > cpuinfo-after.txt 2>/dev/null || true
  "$ADB" -s "$SERIAL" shell cat /sys/devices/system/cpu/online > cpu-online-after.txt 2>/dev/null || true
  "$ADB" -s "$SERIAL" shell cat /proc/meminfo > meminfo-after.txt 2>/dev/null || true
  capture_pstore_once "final" || true
fi
if [ ! -s fastboot-after.txt ] && [ "$FB_RESEEN" -eq 1 ]; then
  "$FB" -s "$SERIAL" getvar all 2>&1 | redact > fastboot-after.txt
fi
S5_ARMINI_FOUND=NOT_FOUND
S5_BSDINI_FOUND=NOT_FOUND
S5_VERDICT=FAIL
# Recover every verified Y7XNULG1 frame from all pstore captures. S5 requires
# canonical armini (seq=05) AND bsdini (seq=06); damaged/mispaired frames never
# upgrade the verdict and the plaintext marker alone is not sufficient.
LOSSLESS_JSON='progression-verdict.json'
DECODER_DIR="${XNU_LOSSLESS_SCRIPTS_DIR:-$ROOT/../../port/tb321fu/scripts}"
if [ ! -f "$DECODER_DIR/xnu_lossless_log.py" ]; then
  echo "BLOCKED: XNU lossless decoder not found at $DECODER_DIR; set XNU_LOSSLESS_SCRIPTS_DIR to the checkout port/tb321fu/scripts" > lossless-log-status.txt
  log "phase5 | BLOCKED: cannot decode pstore frames without XNU lossless decoder; refusing to write a false FAIL verdict"
  exit 12
fi
python3 - "$DECODER_DIR" "$PSTORE_DIR" "$LOSSLESS_JSON" > lossless-log-status.txt 2>&1 <<'PY' || true
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import xnu_lossless_log as lossless
sources = {}
stages = {}
frame_count = 0
for raw_path in sorted(Path(sys.argv[2]).glob("*.raw")):
    data = raw_path.read_bytes()
    if not data:
        continue
    res = lossless.recover_frames(data)
    sources[raw_path.name] = {"count": res["count"], "frames": res["frames"]}
    frame_count += res["count"]
    for frame in res["frames"]:
        if not frame.get("canonical_payload"):
            continue
        stage = frame["stage"]
        current = stages.get(stage)
        if current is None or frame["sequence"] > current["sequence"]:
            stages[stage] = {
                key: frame.get(key)
                for key in ("stage", "sequence", "payload_sha256", "header_offset", "canonical_payload")
            }
armini = stages.get("armini")
bsdini = stages.get("bsdini")
armini_ok = bool(armini and armini.get("sequence") == 5)
bsdini_ok = bool(bsdini and bsdini.get("sequence") == 6)
s5_pass = armini_ok and bsdini_ok
verdict = {
    "frame_valid": frame_count > 0,
    "frame_count": frame_count,
    "stages": stages,
    "armini_seq5_valid": armini_ok,
    "bsdini_seq6_valid": bsdini_ok,
    "s5_progression_pass": s5_pass,
    "verdict": "s5_pass" if s5_pass else ("armini_only" if armini_ok else ("bsdini_only" if bsdini_ok else "no_s5_stage")),
    "sources": sources,
}
Path(sys.argv[3]).write_text(json.dumps(verdict, indent=2, sort_keys=True), encoding="utf-8")
print(f"frame_count={frame_count} armini_seq5={armini_ok} bsdini_seq6={bsdini_ok} verdict={verdict['verdict']}")
PY
S5_ARMINI_FOUND=$(python3 - "$LOSSLESS_JSON" <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    print("FOUND" if d.get("armini_seq5_valid") is True else "NOT_FOUND")
except Exception:
    print("NOT_FOUND")
PY
)
S5_BSDINI_FOUND=$(python3 - "$LOSSLESS_JSON" <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    print("FOUND" if d.get("bsdini_seq6_valid") is True else "NOT_FOUND")
except Exception:
    print("NOT_FOUND")
PY
)
S5_VERDICT=$(python3 - "$LOSSLESS_JSON" <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    print("PASS" if d.get("s5_progression_pass") is True else "FAIL")
except Exception:
    print("FAIL")
PY
)
{
  echo "# $(now) stage5 summary"
  echo "candidate_purpose=s5-early-init-progression"
  echo "macos_userspace_boot_expected=false"
  echo "supervised_manual_recovery_required=true"
  echo "image_sha256=$SHA"
  echo "image_size_bytes=$SIZE"
  echo "fastboot_boot_rc=$RC"
  echo "adb_seen=$ADB_SEEN"
  echo "fastboot_reseen=$FB_RESEEN"
  echo "android_boot_completed=$BOOT_COMPLETED"
  echo "pstore_captured=$PSTORE_CAPTURED"
  echo "s5_armini_seq5_found=$S5_ARMINI_FOUND"
  echo "s5_bsdini_seq6_found=$S5_BSDINI_FOUND"
  echo "s5_progression_verdict=$S5_VERDICT"
  echo "slot_after=$SLOT_AFTER"
  echo "device_operations=fastboot boot only; no flash/erase/set-active/partition writes; no automatic reboot"
} > stage5-summary.txt
# The PnP/CDC monitor must complete its own full window; ADB/Fastboot
# polling is not a substitute for PnP/CDC coverage.
wait "$MONITOR_PID"
MONITOR_RC=$?
MONITOR_OK=$(python3 - "$OUT_DIR/cdc-meta.json" "$MONITOR_SECONDS" <<'PY'
import json, sys
from pathlib import Path
p=Path(sys.argv[1])
try:
    d=json.loads(p.read_text(encoding="utf-8"))
    ok=(d.get("status")=="COMPLETED" and d.get("coverage_complete") is True
        and int(d.get("exit_code",-1))==0
        and float(d.get("actual_seconds",0)) >= int(sys.argv[2])-2)
    print("PASS" if ok else "FAIL")
except Exception:
    print("FAIL")
PY
)
if [ "$MONITOR_RC" -ne 0 ] || [ "$MONITOR_OK" != "PASS" ]; then
  log "phase5 | FAIL: CDC/PnP monitor coverage incomplete rc=$MONITOR_RC meta=$MONITOR_OK"
  MONITOR_STATUS=FAIL
else
  MONITOR_STATUS=PASS
fi
echo "cdc_pnp_monitor=$MONITOR_STATUS" >> stage5-summary.txt
log "phase5 | done rc=$RC adb_seen=$ADB_SEEN fb_reseen=$FB_RESEEN boot_completed=$BOOT_COMPLETED pstore=$PSTORE_CAPTURED armini5=$S5_ARMINI_FOUND bsdini6=$S5_BSDINI_FOUND s5=$S5_VERDICT slot_after=$SLOT_AFTER cdc_pnp_monitor=$MONITOR_STATUS"
cat stage5-summary.txt
[ "$MONITOR_STATUS" = "PASS" ] && [ "$S5_VERDICT" = "PASS" ]
