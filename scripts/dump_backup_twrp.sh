#!/usr/bin/env bash
# 在已解锁 Bootloader 并处于 TWRP / Root ADB shell 状态时，只读备份原厂关键分区与硬件信息到 backups/
# 严禁在未确认设备连接与授权的情况下写入任何分区；本脚本只对平板执行只读读取。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
ADB_WIN="/mnt/g/dev-tools/platform-tools/adb.exe"
ADB_LINUX="/home/k/01-code/platform-tools/adb"

if [[ -x "$ADB_WIN" ]]; then
  "$ADB_WIN" start-server < /dev/null >/dev/null 2>&1 || true
fi

ADB_CMD="$ADB_LINUX"
[[ -x "$ADB_CMD" ]] || ADB_CMD="$ADB_WIN"

run_adb() {
  if [[ "$ADB_CMD" == *.exe ]]; then
    "$ADB_CMD" "$@" < /dev/null
  else
    "$ADB_CMD" "$@"
  fi
}

SERIAL="$(run_adb devices | awk 'NR>1 && ($2=="device" || $2=="recovery") {print $1; exit}')"
if [[ -z "$SERIAL" ]]; then
  echo "错误: 未检测到在线 ADB / Recovery 设备" >&2
  exit 1
fi

UID_NOW="$(run_adb -s "$SERIAL" shell id -u | tr -d '\r\n')"
if [[ "$UID_NOW" != "0" ]]; then
  echo "错误: 当前 ADB shell UID=$UID_NOW（非 root），无法读取块设备与 FDT。请先解锁 Bootloader 并引导进入 TWRP 或临时 Root。" >&2
  exit 1
fi

OUT_DIR="$ROOT_DIR/backups/TB321FU-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT_DIR/partitions" "$OUT_DIR/hw"
echo "备份输出目录: $OUT_DIR"

echo "=== 1. 导出 GPT 分区表与设备标识 ==="
run_adb -s "$SERIAL" shell '
  for d in /dev/block/sd[a-f]; do
    echo "### $d ###"
    sgdisk --print "$d" 2>/dev/null || blockdev --getsize64 "$d" 2>/dev/null || true
  done
  ls -la /dev/block/by-name/
' > "$OUT_DIR/hw/gpt-layout.txt"

echo "=== 2. 导出华勤 hw_info、cmdline 与 FDT ==="
run_adb -s "$SERIAL" shell '
  for f in /sys/devices/virtual/huaqin/interface/hw_info/*; do
    if [ -r "$f" ]; then
      echo "=== $(basename "$f") ==="
      cat "$f" 2>/dev/null || true
      echo
    fi
  done
  echo "=== /proc/cmdline ==="
  cat /proc/cmdline 2>/dev/null || true
  echo "=== /proc/iomem ==="
  cat /proc/iomem 2>/dev/null || true
' > "$OUT_DIR/hw/device-hwinfo.txt"

if run_adb -s "$SERIAL" shell 'test -r /sys/firmware/fdt' </dev/null; then
  run_adb -s "$SERIAL" exec-out 'cat /sys/firmware/fdt' > "$OUT_DIR/hw/live-fdt.dtb"
fi

PARTITIONS=(
  boot_a boot_b
  init_boot_a init_boot_b
  vendor_boot_a vendor_boot_b
  dtbo_a dtbo_b
  vbmeta_a vbmeta_b
  vbmeta_system_a vbmeta_system_b
  recovery_a recovery_b
  uefi_a uefi_b
  abl_a abl_b
  xbl_a xbl_b
  xbl_config_a xbl_config_b
  aop_a aop_b
  aop_config_a aop_config_b
  hyp_a hyp_b
  tz_a tz_b
  devcfg_a devcfg_b
  persist modemst1 modemst2 fsg fsc
  devinfo proinfo lenovocust lenovolock lenovoraw
)

echo "=== 3. 只读镜像备份 (${#PARTITIONS[@]} 个关键分区) ==="
for p in "${PARTITIONS[@]}"; do
  if run_adb -s "$SERIAL" shell "test -e /dev/block/by-name/$p" </dev/null; then
    echo "  dumping $p ..."
    run_adb -s "$SERIAL" exec-out "dd if=/dev/block/by-name/$p bs=4M 2>/dev/null" > "$OUT_DIR/partitions/${p}.img"
  else
    echo "  [跳过] 不存在分区 $p"
  fi
done

echo "=== 4. 生成 SHA256SUMS.txt ==="
(cd "$OUT_DIR" && find partitions hw -type f -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS.txt)
echo "完成！校验清单: $OUT_DIR/SHA256SUMS.txt"
