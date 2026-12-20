#!/usr/bin/env bash
# 将参考仓库克隆到 upstream/（已被 .gitignore 忽略），仅做代码与硬件对照参考
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
UPSTREAM_DIR="$ROOT_DIR/upstream"
mkdir -p "$UPSTREAM_DIR"

clone_or_update() {
  local name="$1"
  local url="$2"
  local target="$UPSTREAM_DIR/$name"
  if [[ -d "$target/.git" ]]; then
    echo "[update] $name"
    git -C "$target" fetch --depth 1 origin || true
  else
    echo "[clone] $name <- $url"
    git clone --depth 1 "$url" "$target"
  fi
}

clone_or_update "UniXNU-tb710fu"       "https://github.com/limingerf/UniXNU-tb710fu.git"
clone_or_update "onepluspad-2pro-macos" "https://github.com/yzddmr6/onepluspad-2pro-macos.git"
clone_or_update "tb321fu-linux"         "https://github.com/GUF296/tb321fu-linux.git"
clone_or_update "armada-tb321fu"        "https://github.com/enij90/armada-tb321fu.git"
clone_or_update "UniXNU"                "https://github.com/UniXNU/UniXNU.git"

echo
echo "上游仓库已准备在: $UPSTREAM_DIR"
ls -1 "$UPSTREAM_DIR"
