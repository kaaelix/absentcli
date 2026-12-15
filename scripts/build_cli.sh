#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
UPSTREAM="${AMX_UPSTREAM_DIR:-$ROOT/../AbsentMotion}"
SRC="$UPSTREAM/shared/cpp"
SKIA="${SKIA_DIR:-$UPSTREAM/third_party/skia}"
OUT="$ROOT/build"
HASH_DIR="$OUT/.hash_cache"
JOBS="${JOBS:-$(nproc)}"
FORCE_REBUILD="${FORCE_REBUILD:-0}"

case "$(uname -m)" in
  aarch64|arm64) CPU=arm64 ;;
  x86_64|amd64)  CPU=x64 ;;
  *) echo "Unsupported CPU: $(uname -m)" >&2; exit 1 ;;
esac

LIBS="${SKIA_OUT:-$SKIA/out/linux-$CPU}"

if [ ! -f "$LIBS/libskia.a" ]; then
  echo "ERROR: Skia static libs not found at $LIBS/libskia.a" >&2
  echo "Run ./scripts/build_skia_linux.sh or download a prebuilt binary from GitHub Releases." >&2
  exit 1
fi

mkdir -p "$OUT/obj" "$HASH_DIR"

CXX=(clang++)
if command -v ccache >/dev/null 2>&1; then
  CXX=(ccache clang++)
  echo "[build_cli] Build cache: ccache enabled + SHA-256 object hash cache"
else
  echo "[build_cli] Build cache: SHA-256 object hash cache (tip: install ccache for cross-branch speed)"
fi

FLAGS=(
  -std=c++20 -O2 -fno-rtti -fno-exceptions -fPIC -w
  -DNDEBUG -DSK_DISABLE_TRACING -DSK_R32_SHIFT=16
  -DXML_STATIC -DU_DISABLE_RENAMING=1 -DU_STATIC_IMPLEMENTATION -DU_USING_ICU_NAMESPACE=0
  -I"$SRC"
  -I"$SKIA"
  -I"$SKIA/third_party/externals/expat/expat/lib"
  -I"$SKIA/third_party/externals/icu/source/common"
)

# Hash shared local headers + compiler flags once so header edits invalidate cleanly
HDR_HASH="$({ clang++ --version | head -n 1; printf '%s\n' "${FLAGS[@]}"; sha256sum "$SRC"/*.h 2>/dev/null | sort; } | sha256sum | awk '{print $1}')"

unit_needs_build() {
  local src_file="$1" obj_file="$2" hash_file="$3"
  local cur_hash
  cur_hash="$({ printf '%s\n' "$HDR_HASH"; sha256sum "$src_file"; } | sha256sum | awk '{print $1}')"
  if [ "$FORCE_REBUILD" = "0" ] && [ -f "$obj_file" ] && [ -f "$hash_file" ] && [ "$(cat "$hash_file")" = "$cur_hash" ]; then
    return 1
  fi
  printf '%s' "$cur_hash" > "${hash_file}.next"
  return 0
}

ENGINE_UNITS=(
  camera depth drawing easing effects model motion particles
  pieces3d scene shapes styles text textanim warp xml
)

COMPILED=0
SKIPPED=0
PIDS=()
PENDING_HASHES=()

for unit in "${ENGINE_UNITS[@]}"; do
  src_file="$SRC/$unit.cpp"
  [ -f "$src_file" ] || continue
  obj_file="$OUT/obj/$unit.o"
  hash_file="$HASH_DIR/$unit.sha256"
  if unit_needs_build "$src_file" "$obj_file" "$hash_file"; then
    "${CXX[@]}" "${FLAGS[@]}" -c "$src_file" -o "$obj_file" &
    PIDS+=($!)
    PENDING_HASHES+=("$hash_file")
    COMPILED=$((COMPILED + 1))
    if [ "${#PIDS[@]}" -ge "$JOBS" ]; then
      wait "${PIDS[0]}"
      mv "${PENDING_HASHES[0]}.next" "${PENDING_HASHES[0]}"
      PIDS=("${PIDS[@]:1}")
      PENDING_HASHES=("${PENDING_HASHES[@]:1}")
    fi
  else
    SKIPPED=$((SKIPPED + 1))
  fi
done
for i in "${!PIDS[@]}"; do
  wait "${PIDS[$i]}"
  mv "${PENDING_HASHES[$i]}.next" "${PENDING_HASHES[$i]}"
done

echo "[build_cli] Engine units: compiled=$COMPILED, cached=$SKIPPED"

AMX_HASH="$HASH_DIR/amx_render.sha256"
if unit_needs_build "$ROOT/src/amx_render.cpp" "$OUT/amx_render.o" "$AMX_HASH"; then
  echo "[build_cli] Compiling src/amx_render.cpp ..."
  "${CXX[@]}" "${FLAGS[@]}" -c "$ROOT/src/amx_render.cpp" -o "$OUT/amx_render.o"
  mv "${AMX_HASH}.next" "$AMX_HASH"
  COMPILED=$((COMPILED + 1))
else
  echo "[build_cli] Cache HIT: src/amx_render.cpp"
fi

if [ "$FORCE_REBUILD" = "0" ] && [ "$COMPILED" -eq 0 ] && [ -x "$OUT/amx_render" ]; then
  echo "[build_cli] Cache HIT: $OUT/amx_render is already up to date (skipped link)"
else
  SKIA_ARCHIVES=(
    skparagraph skshaper skunicode_icu skunicode_core skia pathops
    skcms harfbuzz freetype2 icu png jpeg webp wuffs zlib expat
  )
  LINK_LIBS=()
  for lib in "${SKIA_ARCHIVES[@]}"; do
    if [ -f "$LIBS/lib${lib}.a" ]; then
      LINK_LIBS+=("$LIBS/lib${lib}.a")
    fi
  done

  echo "[build_cli] Linking $OUT/amx_render ..."
  clang++ -o "$OUT/amx_render.tmp" \
    "$OUT/amx_render.o" "$OUT"/obj/*.o \
    -Wl,--start-group "${LINK_LIBS[@]}" -Wl,--end-group \
    $(pkg-config --libs fontconfig) -ldl -lpthread -lm
  mv "$OUT/amx_render.tmp" "$OUT/amx_render"
  chmod +x "$OUT/amx_render"
fi

FX_HASH_FILE="$HASH_DIR/effects_bundle.sha256"
CUR_FX_HASH="$(find "$UPSTREAM/shared/assets/effects" -maxdepth 2 -type f | sort | xargs sha256sum 2>/dev/null | sha256sum | awk '{print $1}')"
if [ "$FORCE_REBUILD" = "0" ] && [ -f "$OUT/effects.txt" ] && [ -f "$FX_HASH_FILE" ] && [ "$(cat "$FX_HASH_FILE")" = "$CUR_FX_HASH" ]; then
  echo "[build_cli] Cache HIT: $OUT/effects.txt is up to date"
else
  echo "[build_cli] Generating effects bundle -> $OUT/effects.txt ..."
  python3 "$ROOT/amx" effects --bundle "$OUT/effects.txt"
  printf '%s' "$CUR_FX_HASH" > "$FX_HASH_FILE"
fi

ls -lh "$OUT/amx_render" "$OUT/effects.txt"
