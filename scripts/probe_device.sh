#!/usr/bin/env bash
# 只读探测连接的 Android / Fastboot 设备状态与硬件基础信息，不修改设备任何内容
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
LOG_DIR="$ROOT_DIR/logs"
mkdir -p "$LOG_DIR"
OUT_FILE="$LOG_DIR/probe-$(date +%Y%m%d-%H%M%S).txt"

ADB_WIN="/mnt/g/dev-tools/platform-tools/adb.exe"
FASTBOOT_WIN="/mnt/g/dev-tools/platform-tools/fastboot.exe"
ADB_LINUX="/home/k/01-code/platform-tools/adb"

exec > >(tee "$OUT_FILE") 2>&1

echo "=== y700-macos 只读设备探测 ($(date -Is)) ==="
echo "输出日志: $OUT_FILE"
echo

# 优先确保 Windows ADB Server 起来（WSL2 无直通 USB）
ADB_CMD=""
if [[ -x "$ADB_WIN" ]]; then
  if "$ADB_WIN" start-server < /dev/null >/dev/null 2>&1; then
    ADB_CMD="$ADB_LINUX"
    [[ -x "$ADB_CMD" ]] || ADB_CMD="$ADB_WIN"
  fi
fi
if [[ -z "$ADB_CMD" && -x "$ADB_LINUX" ]]; then
  ADB_CMD="$ADB_LINUX"
fi

echo "=== 1. ADB 设备列表 ==="
if [[ -n "$ADB_CMD" ]]; then
  if [[ "$ADB_CMD" == *.exe ]]; then
    "$ADB_CMD" devices -l < /dev/null || true
  else
    "$ADB_CMD" devices -l || true
  fi
else
  echo "未找到可用的 adb（检查 $ADB_WIN 与 $ADB_LINUX）"
fi
echo

echo "=== 2. Fastboot 设备列表（Windows 侧） ==="
if [[ -x "$FASTBOOT_WIN" ]]; then
  "$FASTBOOT_WIN" devices < /dev/null || true
else
  echo "未找到 $FASTBOOT_WIN"
fi
echo

# 若有在线 ADB 设备，执行只读信息采集
run_adb() {
  if [[ "$ADB_CMD" == *.exe ]]; then
    "$ADB_CMD" "$@" < /dev/null
  else
    "$ADB_CMD" "$@"
  fi
}

ADB_SERIAL=""
if [[ -n "$ADB_CMD" ]]; then
  ADB_SERIAL="$(run_adb devices | awk 'NR>1 && $2=="device" {print $1; exit}')"
fi

if [[ -n "$ADB_SERIAL" ]]; then
  echo "=== 3. 检测到在线 ADB 设备: $ADB_SERIAL ==="
  run_adb -s "$ADB_SERIAL" shell '
    echo "-- 基础标识 --"
    for p in \
      ro.product.manufacturer \
      ro.product.model \
      ro.product.name \
      ro.product.device \
      ro.board.platform \
      ro.boot.hardware \
      ro.build.display.id \
      ro.build.version.release \
      ro.build.version.sdk \
      ro.boot.slot_suffix \
      ro.boot.flash.locked \
      ro.boot.verifiedbootstate \
      ro.boot.vbmeta.device_state; do
      printf "%-32s = %s\n" "$p" "$(getprop "$p")"
    done
    echo
    echo "-- 内核与架构 --"
    uname -a
    echo
    echo "-- 内存与存储 --"
    grep -E "MemTotal|MemAvailable" /proc/meminfo
    df -h /data /vendor /system 2>/dev/null || df -h
    echo
    echo "-- Root 探测 --"
    id
    which su 2>/dev/null || echo "no su in PATH"
    echo
    echo "-- 屏幕/显示节点（只读尝试） --"
    ls -la /sys/class/drm/ 2>/dev/null || echo "无权读取 /sys/class/drm"
    for f in /sys/class/drm/*/modes /sys/class/drm/card*-DSI-*/panel_name /proc/cmdline; do
      if [ -r "$f" ]; then
        echo "[$f]"
        cat "$f" 2>/dev/null | head -n 5
      fi
    done
  ' || true
else
  echo "=== 3. 当前未检测到处于 device 状态的 ADB 设备 ==="
  echo "请确认："
  echo "  1) 平板已接入主板后置 USB 3.x 接口"
  echo "  2) 已开启 USB 调试并在平板屏幕点击【始终允许】"
  echo "  3) 若运行在受限沙箱中，请在允许 WSL interop 访问 Windows USB 的环境中执行本脚本"
fi
