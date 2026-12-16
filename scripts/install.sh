#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
chmod +x "$ROOT/amx" "$ROOT/scripts/build_cli.sh" "$ROOT/scripts/build_skia_linux.sh" "$ROOT/scripts/hook_guard.py" 2>/dev/null || true
chmod +x "$ROOT/build/amx_render" "$ROOT/build/amx_render.bin" "$ROOT/build/runtime_libs/ld-linux-x86-64.so.2" "$ROOT/build/runtime_libs/libc.so.6" 2>/dev/null || true

USE_PIP=0
INSTALL_SKILL=0
INSTALL_PLUGIN=0
PLUGIN_TARGET="auto"
WORKSPACE_DIR=""
UNINSTALL_PLUGIN=0
SKILL_DST="${AMX_SKILL_DIR:-$HOME/.gemini/config/skills/absentcli}"

while [ $# -gt 0 ]; do
  case "$1" in
    --pip) USE_PIP=1 ;;
    --skill) INSTALL_SKILL=1 ;;
    --skill-dir) shift; INSTALL_SKILL=1; SKILL_DST="$1" ;;
    --plugin) INSTALL_PLUGIN=1 ;;
    --all) INSTALL_PLUGIN=1; PLUGIN_TARGET="all" ;;
    --target) shift; INSTALL_PLUGIN=1; PLUGIN_TARGET="$1" ;;
    --workspace) shift; INSTALL_PLUGIN=1; WORKSPACE_DIR="$1" ;;
    --uninstall) INSTALL_PLUGIN=1; UNINSTALL_PLUGIN=1 ;;
    *) echo "Unknown flag: $1" >&2; exit 1 ;;
  esac
  shift
done

if [ "$USE_PIP" = "1" ]; then
  echo "[amx install] Installing editable Python package via pip ..."
  python3 -m pip install --no-build-isolation --no-deps -e "$ROOT"
else
  if [ -w "/usr/local/bin" ]; then
    TARGET="/usr/local/bin/amx"
  else
    mkdir -p "$HOME/.local/bin"
    TARGET="$HOME/.local/bin/amx"
  fi
  ln -sf "$ROOT/amx" "$TARGET"
  echo "[amx install] Symlinked $TARGET -> $ROOT/amx"
  if ! command -v amx >/dev/null 2>&1; then
    echo "[amx install] Add $(dirname "$TARGET") to PATH:"
    echo "  export PATH=\"$(dirname "$TARGET"):\$PATH\""
  else
    echo "[amx install] Verified: $(command -v amx) ($(amx --version))"
  fi
fi

if [ "$INSTALL_SKILL" = "1" ]; then
  mkdir -p "$(dirname "$SKILL_DST")"
  rm -rf "$SKILL_DST"
  cp -r "$ROOT/skills/absentcli" "$SKILL_DST"
  echo "[amx install] Installed skill -> $SKILL_DST"
fi

if [ "$INSTALL_PLUGIN" = "1" ]; then
  PLUGIN_ARGS=(install-plugin --target "$PLUGIN_TARGET")
  if [ -n "$WORKSPACE_DIR" ]; then
    PLUGIN_ARGS+=(--workspace "$WORKSPACE_DIR")
  fi
  if [ "$UNINSTALL_PLUGIN" = "1" ]; then
    PLUGIN_ARGS+=(--uninstall)
  fi
  "$ROOT/amx" "${PLUGIN_ARGS[@]}"
fi
