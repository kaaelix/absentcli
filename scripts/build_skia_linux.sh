#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
UPSTREAM="${AMX_UPSTREAM_DIR:-$ROOT/../AbsentMotion}"
JOBS="${JOBS:-$(nproc)}"
SKIA="${SKIA_DIR:-$UPSTREAM/third_party/skia}"

# Auto-fetch pinned Skia commit + minimal externals via upstream tools/skia_sync.py
if [ ! -f "$SKIA/BUILD.gn" ]; then
  BRANCH="$(grep -E '^BRANCH=' "$UPSTREAM/tools/build_skia.sh" | head -n 1 | cut -d= -f2 || echo 'chrome/m156')"
  COMMIT="$(grep -E '^COMMIT=' "$UPSTREAM/tools/build_skia.sh" | head -n 1 | cut -d= -f2 || true)"
  echo "[build_skia_linux] Fetching Skia (branch=$BRANCH, commit=${COMMIT:-HEAD}) into $SKIA ..."
  rm -rf "$SKIA"
  if [ -n "$COMMIT" ]; then
    if ! { git init -q "$SKIA" && git -C "$SKIA" remote add origin https://skia.googlesource.com/skia \
           && git -C "$SKIA" fetch -q --depth 1 origin "$COMMIT" && git -C "$SKIA" checkout -q FETCH_HEAD; }; then
      rm -rf "$SKIA"
      git clone --depth 1 --branch "$BRANCH" https://skia.googlesource.com/skia "$SKIA"
    fi
  else
    git clone --depth 1 --branch "$BRANCH" https://skia.googlesource.com/skia "$SKIA"
  fi
fi

if [ ! -d "$SKIA/third_party/externals/icu" ] || [ ! -d "$SKIA/third_party/externals/harfbuzz" ]; then
  echo "[build_skia_linux] Syncing minimal Skia externals via tools/skia_sync.py ..."
  python3 "$UPSTREAM/tools/skia_sync.py" "$SKIA"
fi

case "$(uname -m)" in
  aarch64|arm64) CPU=arm64 ;;
  x86_64|amd64)  CPU=x64 ;;
  *) echo "Unsupported CPU: $(uname -m)" >&2; exit 1 ;;
esac

OUT="${SKIA_OUT:-$SKIA/out/linux-$CPU}"
FORCE_REBUILD="${FORCE_REBUILD:-0}"

SKIA_HASH="$({ git -C "$SKIA" rev-parse HEAD 2>/dev/null || echo no-git; cat "$UPSTREAM/linux/skia-args.gn" "$UPSTREAM"/tools/skia-patches/*.patch 2>/dev/null; echo "$CPU"; } | sha256sum | awk '{print $1}')"
if [ "$FORCE_REBUILD" = "0" ] && [ -f "$OUT/libskia.a" ] && [ -f "$OUT/libpathops.a" ] && [ -f "$OUT/.amx_skia_hash" ] && [ "$(cat "$OUT/.amx_skia_hash")" = "$SKIA_HASH" ]; then
  echo "[build_skia_linux] Cache HIT: Skia static libs already built for commit/args ($OUT)"
  ls -lh "$OUT/libskia.a" "$OUT/libpathops.a" "$OUT/libskparagraph.a"
  exit 0
fi

GN="${GN:-$("$UPSTREAM/tools/build_gn.sh" | tail -n 1)}"

for p in "$UPSTREAM"/tools/skia-patches/*.patch; do
  [ -f "$p" ] || continue
  if git -C "$SKIA" apply --check "$p" 2>/dev/null; then
    git -C "$SKIA" apply "$p"
  elif git -C "$SKIA" apply --reverse --check "$p" 2>/dev/null; then
    :
  else
    echo "ERROR: cannot apply Skia patch $(basename "$p")" >&2
    exit 1
  fi
done

mkdir -p "$OUT"
{
  printf 'target_os = "linux"\ntarget_cpu = "%s"\ncc = "clang"\ncxx = "clang++"\n' "$CPU"
  if command -v ccache >/dev/null 2>&1; then
    printf 'cc_wrapper = "ccache"\n'
  fi
  cat "$UPSTREAM/linux/skia-args.gn"
} > "$OUT/args.gn"

"$GN" gen "$OUT" --root="$SKIA"
echo "[build_skia_linux] Building Skia static libs with -j$JOBS ..."
ninja -j"$JOBS" -C "$OUT" skia pathops skparagraph skshaper skunicode_core skunicode_icu
ar rcs "$OUT/libpathops.a" "$OUT"/obj/src/pathops/*.o
printf '%s' "$SKIA_HASH" > "$OUT/.amx_skia_hash"
ls -lh "$OUT/libskia.a" "$OUT/libpathops.a" "$OUT/libskparagraph.a"
