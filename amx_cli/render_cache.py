from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

DEFAULT_CACHE_DIR = Path.home() / ".cache" / "amx" / "render_cache"
LAYER_TAGS = {"shape", "text", "embedScene", "nullobj", "drawing", "camera", "model", "light"}
TEMPORAL_MARGIN_MS = 300.0


def _cache_root(custom_dir: Optional[Path] = None) -> Path:
    if custom_dir:
        return custom_dir
    env = os.environ.get("AMX_RENDER_CACHE_DIR")
    return Path(env) if env else DEFAULT_CACHE_DIR


def _file_fingerprint(p: Path) -> str:
    try:
        st = p.stat()
        return f"{p.name}:{st.st_size}:{st.st_mtime_ns}"
    except OSError:
        return f"{p.name}:missing"


def _strip_uri(uri: str) -> str:
    s = uri.strip()
    if "://" in s:
        s = s.split("://", 1)[1]
    if s.startswith("amproj:"):
        s = s[7:]
    if s.startswith("skin:"):
        s = s[5:]
    return s


def _resolve_asset_fp(raw_uri: str, media_dir: Optional[Path], scene_dir: Path) -> str:
    cleaned = _strip_uri(raw_uri)
    if not cleaned:
        return ""
    base = Path(cleaned).name
    stem = Path(base).stem
    # Check pre-extracted video frame dir first
    for d in [media_dir, scene_dir]:
        if d:
            fdir = d / f"{stem}_frames"
            if fdir.is_dir():
                try:
                    st = fdir.stat()
                    cnt = sum(1 for _ in fdir.glob("frame_*.png"))
                    return f"vdir:{fdir.name}:{cnt}:{st.st_mtime_ns}"
                except OSError:
                    pass
    cands = [Path(cleaned)]
    if media_dir:
        cands.extend([media_dir / cleaned, media_dir / base])
    cands.extend([scene_dir / cleaned, scene_dir / base])
    for c in cands:
        if c.is_file():
            return _file_fingerprint(c)
    return f"unresolved:{cleaned}"


def _canonical_xml(el: ET.Element) -> bytes:
    return ET.tostring(el, encoding="utf-8")


class SceneFrameHasher:
    """Computes per-frame active-layer SHA-256 signatures for incremental rendering."""

    def __init__(
        self,
        scene_path: Path,
        width: int,
        height: int,
        bg_hex: str,
        fast_blur: bool,
        effects_path: Path,
        extra_effects: Optional[List[Path]] = None,
        media_dir: Optional[Path] = None,
    ) -> None:
        self.scene_path = scene_path
        self.scene_dir = scene_path.parent
        self.media_dir = media_dir
        root = ET.parse(scene_path).getroot()

        # Global scene header + bookmarks + effects bundle fingerprints
        g = hashlib.sha256()
        g.update(b"amx_rc_v1|")
        g.update(
            f"{width}x{height}|{bg_hex.upper()}|{int(fast_blur)}|"
            f"{root.attrib.get('width','')}|{root.attrib.get('height','')}|"
            f"{root.attrib.get('fps','')}|{root.attrib.get('bgcolor','')}|"
            f"{root.attrib.get('depthOrder','')}|{root.attrib.get('depthSort','')}|"
            f"{root.attrib.get('alightImport','')}|".encode("utf-8")
        )
        g.update(_file_fingerprint(effects_path).encode("utf-8"))
        for ex in extra_effects or []:
            g.update(b"|")
            g.update(_file_fingerprint(ex).encode("utf-8"))
        for bm in root.findall("bookmark"):
            g.update(f"|bm:{bm.attrib.get('t','')}".encode("utf-8"))
        for md in root.findall("media"):
            g.update(f"|md:{md.attrib.get('uri','')}:{md.attrib.get('orientation','')}".encode("utf-8"))
        self.global_digest = g.hexdigest()

        # Pre-hash every top-level layer + collect its time window, dependencies & asset fingerprints
        self.layers: List[Dict[str, Any]] = []
        self.by_id: Dict[int, int] = {}
        asset_cache: Dict[str, str] = {}

        for idx, ch in enumerate(list(root)):
            if ch.tag not in LAYER_TAGS:
                continue
            if ch.attrib.get("hidden", "").lower() == "true":
                continue
            try:
                lid = int(ch.attrib.get("id", "0"))
            except ValueError:
                lid = 0
            st = float(ch.attrib.get("startTime", 0))
            et = float(ch.attrib.get("endTime", st))
            deps: Set[int] = set()
            asset_fps: List[str] = []

            for sub in ch.iter():
                if "parent" in sub.attrib:
                    try:
                        deps.add(int(sub.attrib["parent"]))
                    except ValueError:
                        pass
                if sub.tag == "valueLink" and "layer" in sub.attrib:
                    try:
                        deps.add(int(sub.attrib["layer"]))
                    except ValueError:
                        pass
                for attr in ("fillImage", "fillVideo", "src", "picture", "_fontPath"):
                    val = sub.attrib.get(attr, "").strip()
                    if val:
                        if val not in asset_cache:
                            asset_cache[val] = _resolve_asset_fp(val, media_dir, self.scene_dir)
                        asset_fps.append(f"{attr}={asset_cache[val]}")

            lh = hashlib.sha256()
            lh.update(_canonical_xml(ch))
            if asset_fps:
                lh.update(b"|assets:")
                lh.update("|".join(sorted(set(asset_fps))).encode("utf-8"))

            entry = {
                "order": idx,
                "id": lid,
                "tag": ch.tag,
                "start": st,
                "end": et,
                "deps": deps,
                "digest": lh.hexdigest(),
            }
            if lid:
                self.by_id[lid] = len(self.layers)
            self.layers.append(entry)

    def frame_key(self, time_ms: float) -> str:
        """Compute deterministic SHA-256 cache key for a specific timestamp `time_ms`."""
        active_indices: Set[int] = set()
        for idx, lyr in enumerate(self.layers):
            # Include layers active at time_ms (with +/- TEMPORAL_MARGIN_MS for echo/trails/shutter)
            if lyr["start"] - TEMPORAL_MARGIN_MS <= time_ms <= lyr["end"] + TEMPORAL_MARGIN_MS:
                active_indices.add(idx)

        # Transitively pull in any referenced parent/valueLink layers (even outside window)
        stack = list(active_indices)
        while stack:
            cur = stack.pop()
            for dep_id in self.layers[cur]["deps"]:
                didx = self.by_id.get(dep_id)
                if didx is not None and didx not in active_indices:
                    active_indices.add(didx)
                    stack.append(didx)

        h = hashlib.sha256()
        h.update(self.global_digest.encode("utf-8"))
        h.update(f"|t={time_ms:.2f}".encode("utf-8"))
        for idx in sorted(active_indices):
            h.update(b"|")
            h.update(self.layers[idx]["digest"].encode("utf-8"))
        return h.hexdigest()


def cache_path_for(key: str, cache_dir: Optional[Path] = None) -> Path:
    root = _cache_root(cache_dir)
    return root / "frames" / key[:2] / f"{key}.png"


def prune_cache(cache_dir: Optional[Path] = None, max_mb: Optional[float] = None) -> Dict[str, Any]:
    """Prune oldest-accessed cached PNG frames when total cache exceeds `max_mb` (default 2048 MB)."""
    root = _cache_root(cache_dir) / "frames"
    limit_mb = max_mb if max_mb is not None else float(os.environ.get("AMX_CACHE_MAX_MB", "2048"))
    if not root.is_dir():
        return {"pruned": 0, "remainingMb": 0.0}
    files: List[Tuple[float, int, Path]] = []
    total_bytes = 0
    for fp in root.rglob("*.png"):
        try:
            st = fp.stat()
            files.append((st.st_atime, st.st_size, fp))
            total_bytes += st.st_size
        except OSError:
            pass
    limit_bytes = int(limit_mb * 1024 * 1024)
    pruned = 0
    if total_bytes > limit_bytes:
        files.sort(key=lambda x: x[0])  # oldest accessed first
        for _, sz, fp in files:
            if total_bytes <= limit_bytes:
                break
            try:
                fp.unlink()
                total_bytes -= sz
                pruned += 1
            except OSError:
                pass
    return {"pruned": pruned, "remainingMb": round(total_bytes / (1024 * 1024), 2)}


def cache_status(cache_dir: Optional[Path] = None) -> Dict[str, Any]:
    root = _cache_root(cache_dir)
    fdir = root / "frames"
    count = 0
    total_bytes = 0
    if fdir.is_dir():
        for fp in fdir.rglob("*.png"):
            try:
                total_bytes += fp.stat().st_size
                count += 1
            except OSError:
                pass
    return {
        "cacheDir": str(root),
        "cachedFrames": count,
        "totalMb": round(total_bytes / (1024 * 1024), 2),
        "maxMb": float(os.environ.get("AMX_CACHE_MAX_MB", "2048")),
    }


def cache_clear(cache_dir: Optional[Path] = None) -> Dict[str, Any]:
    root = _cache_root(cache_dir)
    before = cache_status(cache_dir)
    fdir = root / "frames"
    if fdir.is_dir():
        shutil.rmtree(fdir, ignore_errors=True)
    return {"cacheDir": str(root), "removedFrames": before["cachedFrames"], "freedMb": before["totalMb"]}


def _is_valid_png(p: Path) -> bool:
    """Verify file is a complete, non-corrupt PNG (has PNG header + trailing IEND chunk)."""
    try:
        st = p.stat()
        if st.st_size < 32:
            return False
        with p.open("rb") as f:
            head = f.read(8)
            if head != b"\x89PNG\r\n\x1a\n":
                return False
            f.seek(max(0, st.st_size - 32))
            tail = f.read(32)
            return b"IEND" in tail
    except OSError:
        return False


def _atomic_store_frame(src: Path, dst: Path) -> bool:
    """Move a verified PNG frame into the cache atomically so cancelled runs never leave corrupt files."""
    if not _is_valid_png(src):
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.{os.getpid()}.tmp")
    try:
        shutil.move(str(src), str(tmp))
        os.replace(str(tmp), str(dst))
        return True
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return False


def _resolve_workers(requested: int, dirty_count: int) -> int:
    if dirty_count <= 1:
        return 1
    if requested > 0:
        return max(1, min(requested, dirty_count))
    env = os.environ.get("AMX_WORKERS", "").strip()
    if env.isdigit() and int(env) > 0:
        return max(1, min(int(env), dirty_count))
    if dirty_count < 6:
        return 1
    cpus = os.cpu_count() or 1
    return max(1, min(cpus, 4, dirty_count))


def render_frames_cached(
    bin_path: Path,
    effects_path: Path,
    scene_path: Path,
    timestamps_ms: List[float],
    width: int,
    height: int,
    bg_hex: str = "FF000000",
    fast_blur: bool = False,
    media_dir: Optional[Path] = None,
    extra_effects: Optional[List[Path]] = None,
    cache_dir: Optional[Path] = None,
    quiet: bool = False,
    workers: int = 0,
) -> Tuple[List[Path], Dict[str, Any]]:
    """Resolve every timestamp via Smart Render Cache; render ONLY dirty frames in parallel `amx_render --mode times` workers.

    Cancel-safe & auto-resumable: if interrupted (Ctrl+C) or killed mid-render, every completed PNG frame
    is salvaged atomically into the cache so re-running immediately resumes from the remaining frames!
    """
    hasher = SceneFrameHasher(
        scene_path=scene_path,
        width=width,
        height=height,
        bg_hex=bg_hex,
        fast_blur=fast_blur,
        effects_path=effects_path,
        extra_effects=extra_effects,
        media_dir=media_dir,
    )

    keys: List[str] = [hasher.frame_key(t) for t in timestamps_ms]
    paths: List[Path] = [cache_path_for(k, cache_dir) for k in keys]

    # Deduplicate dirty timestamps by key (static/frozen frames only render once!)
    dirty_key_to_time: Dict[str, float] = {}
    dirty_order: List[str] = []
    hits = 0
    now = time.time()
    for t, k, cp in zip(timestamps_ms, keys, paths):
        if cp.is_file() and cp.stat().st_size > 0:
            hits += 1
            try:
                os.utime(cp, (now, cp.stat().st_mtime))
            except OSError:
                pass
        elif k not in dirty_key_to_time:
            dirty_key_to_time[k] = t
            dirty_order.append(k)

    total = len(timestamps_ms)
    pct = (100.0 * hits / max(1, total))
    n_workers = _resolve_workers(workers, len(dirty_order))
    if not quiet:
        w_note = f" across {n_workers} workers" if n_workers > 1 else ""
        print(
            f"[amx cache] {hits}/{total} frames cached ({pct:.1f}% hit), rendering {len(dirty_order)} dirty frame(s){w_note}",
            file=sys.stderr,
        )

    if dirty_order:
        with tempfile.TemporaryDirectory(prefix="amx_rc_") as td:
            tdir = Path(td)
            # Round-robin shard dirty frames across workers for even load balancing
            shards: List[List[str]] = [[] for _ in range(n_workers)]
            for i, k in enumerate(dirty_order):
                shards[i % n_workers].append(k)

            worker_jobs: List[Tuple[subprocess.Popen[Any], Path, List[str]]] = []
            interrupted = False
            saved_count = 0
            try:
                for wi, shard_keys in enumerate(shards):
                    if not shard_keys:
                        continue
                    times_file = tdir / f"times_{wi}.txt"
                    out_dir = tdir / f"out_{wi}"
                    out_dir.mkdir(parents=True, exist_ok=True)
                    times_file.write_text(
                        "\n".join(f"{dirty_key_to_time[k]:.4f}" for k in shard_keys) + "\n",
                        encoding="utf-8",
                    )
                    cmd = [
                        str(bin_path),
                        "--mode", "times",
                        "--effects", str(effects_path),
                        "--scene", str(scene_path),
                        "--times-file", str(times_file),
                        "--out-dir", str(out_dir),
                        "--width", str(width),
                        "--height", str(height),
                        "--bg", bg_hex,
                    ]
                    if quiet or n_workers > 1:
                        cmd.append("--quiet")
                    for ex in extra_effects or []:
                        cmd.extend(["--extra-effects", str(ex)])
                    if media_dir:
                        cmd.extend(["--media-dir", str(media_dir)])
                    if fast_blur:
                        cmd.append("--fast-blur")

                    proc = subprocess.Popen(cmd)
                    worker_jobs.append((proc, out_dir, shard_keys))

                t_start = time.monotonic()
                last_report = t_start
                while True:
                    alive = [p for p, _, _ in worker_jobs if p.poll() is None]
                    if not alive:
                        break
                    # Periodically report live multi-worker progress & ETA
                    now_m = time.monotonic()
                    if not quiet and len(dirty_order) >= 8 and (now_m - last_report) >= 1.5:
                        done_now = sum(
                            sum(1 for _ in od.glob("frame_*.png"))
                            for _, od, _ in worker_jobs
                        )
                        elapsed = max(0.01, now_m - t_start)
                        rate = done_now / elapsed
                        eta = (len(dirty_order) - done_now) / rate if rate > 0.05 else 0.0
                        print(
                            f"[amx render] {done_now}/{len(dirty_order)} dirty frames ({100.0 * done_now / len(dirty_order):.0f}% | ETA {eta:.0f}s)",
                            file=sys.stderr,
                        )
                        last_report = now_m
                    time.sleep(0.1)

                failed_rc = [p.returncode for p, _, _ in worker_jobs if p.returncode != 0]
                if failed_rc:
                    raise subprocess.CalledProcessError(failed_rc[0], str(bin_path))
            except BaseException:
                interrupted = True
                for proc, _, _ in worker_jobs:
                    if proc.poll() is None:
                        try:
                            proc.terminate()
                        except OSError:
                            pass
                for proc, _, _ in worker_jobs:
                    if proc.poll() is None:
                        try:
                            proc.wait(timeout=3.0)
                        except subprocess.TimeoutExpired:
                            try:
                                proc.kill()
                                proc.wait(timeout=1.0)
                            except OSError:
                                pass
                raise
            finally:
                # ALWAYS salvage every completed valid PNG frame into cache (even on Ctrl+C / error!)
                for _, out_dir, shard_keys in worker_jobs:
                    for idx, k in enumerate(shard_keys):
                        src = out_dir / f"frame_{idx:06d}.png"
                        if src.is_file():
                            dst = cache_path_for(k, cache_dir)
                            if _atomic_store_frame(src, dst):
                                saved_count += 1
                if saved_count > 0:
                    prune_cache(cache_dir)
                if interrupted and not quiet:
                    print(
                        f"[amx cache] Interrupted: salvaged {saved_count}/{len(dirty_order)} completed frame(s) into cache (re-run to auto-resume)",
                        file=sys.stderr,
                    )

    stats = {
        "totalFrames": total,
        "cacheHits": hits,
        "renderedFrames": len(dirty_order),
        "workers": n_workers,
        "hitRatePct": round(pct, 1),
    }
    return paths, stats
