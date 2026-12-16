from __future__ import annotations

import array
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif", ".gif", ".ico"}


def _parse_ratio(raw: Optional[str]) -> Optional[float]:
    if not raw or raw in ("0/0", "N/A"):
        return None
    if "/" in raw:
        a, b = raw.split("/", 1)
        den = float(b)
        return round(float(a) / den, 4) if den else None
    return round(float(raw), 4)


def probe_media(media_path: Path, auto_install: bool = False) -> Dict[str, Any]:
    """Inspect image, video, or audio metadata (resolution, aspect ratio, FPS, duration, codec, audio stream)."""
    p = Path(media_path)
    if not p.is_file():
        raise FileNotFoundError(f"Media file not found: {p}")

    size_bytes = p.stat().st_size
    ext = p.suffix.lower()
    info: Dict[str, Any] = {
        "path": str(p),
        "ext": ext.lstrip("."),
        "fileSizeBytes": size_bytes,
        "fileSizeMb": round(size_bytes / (1024 * 1024), 3),
    }

    if ext in IMAGE_EXTS:
        from PIL import Image

        with Image.open(p) as im:
            w, h = im.size
            g = math.gcd(w, h) if w > 0 and h > 0 else 1
            n_frames = getattr(im, "n_frames", 1)
            info.update({
                "kind": "image",
                "format": im.format or ext.lstrip(".").upper(),
                "width": w,
                "height": h,
                "aspectRatio": f"{w // g}:{h // g}" if g else None,
                "mode": im.mode,
                "hasAlpha": im.mode in ("RGBA", "LA", "PA") or ("transparency" in im.info),
                "isAnimated": bool(getattr(im, "is_animated", False)),
                "frameCount": int(n_frames),
            })
        return info

    ffprobe = require_tool("ffprobe", auto_install=auto_install)
    out = subprocess.check_output(
        [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(p)],
        text=True,
    )
    data = json.loads(out)
    fmt = data.get("format", {})
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    dur = float(fmt["duration"]) if fmt.get("duration") not in (None, "N/A") else None
    br = int(fmt["bit_rate"]) if fmt.get("bit_rate") not in (None, "N/A") else None
    info["kind"] = "video" if v_stream else ("audio" if a_stream else "media")
    info["format"] = fmt.get("format_name")
    info["durationSec"] = round(dur, 3) if dur is not None else None
    info["bitrateKbps"] = round(br / 1000.0, 1) if br is not None else None

    if v_stream:
        w = int(v_stream.get("width", 0))
        h = int(v_stream.get("height", 0))
        g = math.gcd(w, h) if w > 0 and h > 0 else 1
        fps = _parse_ratio(v_stream.get("avg_frame_rate")) or _parse_ratio(v_stream.get("r_frame_rate"))
        info.update({
            "width": w,
            "height": h,
            "aspectRatio": f"{w // g}:{h // g}" if g else None,
            "fps": fps,
            "videoCodec": v_stream.get("codec_name"),
            "pixFmt": v_stream.get("pix_fmt"),
            "hasAlpha": "a" in str(v_stream.get("pix_fmt", "")).lower(),
        })
    if a_stream:
        abr = int(a_stream["bit_rate"]) if a_stream.get("bit_rate") not in (None, "N/A") else None
        info.update({
            "hasAudio": True,
            "audioCodec": a_stream.get("codec_name"),
            "sampleRate": int(a_stream["sample_rate"]) if a_stream.get("sample_rate") else None,
            "channels": int(a_stream["channels"]) if a_stream.get("channels") else None,
            "audioBitrateKbps": round(abr / 1000.0, 1) if abr is not None else None,
        })
    else:
        info["hasAudio"] = False
    return info


def require_tool(name: str, auto_install: bool = False) -> str:
    from .deps import ensure_system_tool
    return ensure_system_tool(name, auto_install=auto_install)


def detect_beats(media_path: Path, min_gap_ms: float = 240.0, sensitivity: float = 1.35) -> Dict[str, Any]:
    """Extract mono 22050 Hz WAV via ffmpeg and detect transient/beat peaks in pure Python (no librosa needed)."""
    ffmpeg = require_tool("ffmpeg")
    with tempfile.TemporaryDirectory(prefix="amx_beats_") as td:
        wav_path = Path(td) / "audio.wav"
        subprocess.run(
            [ffmpeg, "-y", "-i", str(media_path), "-vn", "-ac", "1", "-ar", "22050", "-f", "wav", str(wav_path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        with wave.open(str(wav_path), "rb") as wf:
            sr = wf.getframerate()
            n_frames = wf.getnframes()
            raw = wf.readframes(n_frames)
        samples = array.array("h")
        samples.frombytes(raw)

    hop = 256  # ~11.6 ms resolution
    win = 512
    energies: List[float] = []
    for i in range(0, max(1, len(samples) - win), hop):
        s = 0.0
        for j in range(i, i + win):
            v = samples[j] / 32768.0
            s += v * v
        energies.append(math.sqrt(s / win))

    flux = [0.0] + [max(0.0, energies[i] - energies[i - 1]) for i in range(1, len(energies))]
    win_loc = 18
    beats_ms: List[float] = []
    last_ms = -min_gap_ms
    for i in range(1, len(flux) - 1):
        lo, hi = max(0, i - win_loc), min(len(flux), i + win_loc + 1)
        avg = sum(flux[lo:hi]) / max(1, hi - lo)
        if flux[i] > avg * sensitivity and flux[i] > 0.015 and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]:
            t_ms = round((i * hop / sr) * 1000.0, 1)
            if t_ms - last_ms >= min_gap_ms:
                beats_ms.append(t_ms)
                last_ms = t_ms

    intervals = [beats_ms[i] - beats_ms[i - 1] for i in range(1, len(beats_ms)) if 220 <= beats_ms[i] - beats_ms[i - 1] <= 1200]
    bpm = round(60000.0 / sorted(intervals)[len(intervals) // 2], 1) if intervals else None
    duration_sec = round(len(samples) / sr, 3)

    # --- Musical Structure & Energy / Drop Analysis (0.5s bins) ---
    bin_sec = 0.5
    hops_per_bin = max(1, int(round((bin_sec * sr) / hop)))
    raw_bins: List[float] = []
    for b_idx in range(0, len(energies), hops_per_bin):
        chunk = energies[b_idx : b_idx + hops_per_bin]
        if chunk:
            raw_bins.append(sum(chunk) / len(chunk))

    sections: List[Dict[str, Any]] = []
    drops_ms: List[float] = []
    energy_curve: List[List[float]] = []

    if raw_bins:
        sorted_b = sorted(raw_bins)
        p95 = sorted_b[min(len(sorted_b) - 1, int(len(sorted_b) * 0.95))]
        norm_denom = p95 if p95 > 1e-6 else (max(sorted_b) or 1.0)
        norm_bins = [min(1.0, v / norm_denom) for v in raw_bins]

        # 3-bin light smoothing for stable section detection
        smooth: List[float] = []
        for i in range(len(norm_bins)):
            lo, hi = max(0, i - 1), min(len(norm_bins), i + 2)
            smooth.append(sum(norm_bins[lo:hi]) / (hi - lo))

        for i, val in enumerate(norm_bins):
            energy_curve.append([round(i * bin_sec, 2), round(val, 3)])

        # Band classification per bin: quiet (<0.36), mid (0.36..0.64), high (>=0.64)
        bands = ["high" if v >= 0.64 else ("quiet" if v < 0.36 else "mid") for v in smooth]

        # De-glitch single-bin spikes (smooth isolated 0.5s flips)
        if len(bands) >= 3:
            cleaned = list(bands)
            for i in range(1, len(bands) - 1):
                if bands[i - 1] == bands[i + 1] and bands[i] != bands[i - 1]:
                    cleaned[i] = bands[i - 1]
            bands = cleaned

        # Merge contiguous bands into raw segments
        raw_segs: List[Dict[str, Any]] = []
        cur_band = bands[0]
        cur_start = 0
        for i in range(1, len(bands) + 1):
            if i == len(bands) or bands[i] != cur_band:
                st_ms = int(round(cur_start * bin_sec * 1000.0))
                et_ms = int(round(min(duration_sec, i * bin_sec) * 1000.0))
                seg_vals = norm_bins[cur_start:i]
                avg_e = sum(seg_vals) / max(1, len(seg_vals))
                peak_e = max(seg_vals) if seg_vals else 0.0
                slope = (seg_vals[-1] - seg_vals[0]) if len(seg_vals) >= 2 else 0.0
                raw_segs.append({
                    "band": cur_band,
                    "startMs": st_ms,
                    "endMs": max(st_ms + 100, et_ms),
                    "avgEnergy": round(avg_e, 3),
                    "peakEnergy": round(peak_e, 3),
                    "slope": slope,
                })
                if i < len(bands):
                    cur_band = bands[i]
                    cur_start = i

        # Assign semantic musical labels (intro / build / drop / calm / outro)
        style_map = {
            "intro": "slow-hold",
            "build": "ramp-tension",
            "drop": "velocity-hit",
            "calm": "clean-settle",
            "outro": "fade-settle",
        }
        for idx, seg in enumerate(raw_segs):
            b = seg["band"]
            nxt_band = raw_segs[idx + 1]["band"] if idx + 1 < len(raw_segs) else None
            if b == "high":
                label = "drop"
            elif idx == 0 and b in ("quiet", "mid") and len(raw_segs) > 1:
                label = "build" if (nxt_band == "high" and seg["slope"] > 0.12) else "intro"
            elif idx == len(raw_segs) - 1 and b in ("quiet", "mid") and len(raw_segs) > 1:
                label = "outro"
            elif nxt_band == "high" and (seg["slope"] > 0.08 or b == "mid"):
                label = "build"
            else:
                label = "calm"

            seg_beats = [t for t in beats_ms if seg["startMs"] <= t < seg["endMs"]]
            sections.append({
                "label": label,
                "startMs": seg["startMs"],
                "endMs": seg["endMs"],
                "avgEnergy": seg["avgEnergy"],
                "peakEnergy": seg["peakEnergy"],
                "beatCount": len(seg_beats),
                "recommendedStyle": style_map[label],
            })

            # Snap drop start to nearest detected beat within +/- 350ms
            if label == "drop" and (idx > 0 or seg["startMs"] > 0):
                t0 = float(seg["startMs"])
                near = [bt for bt in beats_ms if abs(bt - t0) <= 350.0]
                drop_t = min(near, key=lambda bt: abs(bt - t0)) if near else t0
                if not drops_ms or drop_t - drops_ms[-1] >= 1000.0:
                    drops_ms.append(round(drop_t, 1))

    return {
        "source": str(media_path),
        "durationSec": duration_sec,
        "estimatedBpm": bpm,
        "beatCount": len(beats_ms),
        "beatsMs": beats_ms,
        "beatsFrame30": [round(t / 1000.0 * 30.0) for t in beats_ms],
        "beatsFrame60": [round(t / 1000.0 * 60.0) for t in beats_ms],
        "dropsMs": drops_ms,
        "sections": sections,
        "energyCurve": energy_curve,
    }


def _parse_ts_ms(mm: str, ss: str, frac: str) -> int:
    f = frac.ljust(3, "0")[:3]
    return int(mm) * 60000 + int(ss) * 1000 + int(f)


def parse_lyrics_file(
    path: Path,
    fps: float = 30.0,
    clip_start_sec: float = 0.0,
    clip_end_sec: Optional[float] = None,
) -> List[Dict[str, Any]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    ext = path.suffix.lower()
    items: List[Dict[str, Any]] = []

    if ext == ".json":
        data = json.loads(text)
        segs = data.get("segments", data if isinstance(data, list) else [])
        for seg in segs:
            st_ms = int(round(float(seg.get("start", 0)) * 1000))
            et_ms = int(round(float(seg.get("end", st_ms / 1000 + 2.0)) * 1000))
            txt = str(seg.get("text", "")).strip()
            if txt:
                items.append({"startMs": st_ms, "endMs": et_ms, "text": txt})
    elif ext == ".srt":
        blocks = re.split(r"\r?\n\r?\n+", text.strip())
        ts_re = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")
        for blk in blocks:
            lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
            for i, ln in enumerate(lines):
                m = ts_re.search(ln)
                if m:
                    st_ms = (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))) * 1000 + int(m.group(4).ljust(3, "0")[:3])
                    et_ms = (int(m.group(5)) * 3600 + int(m.group(6)) * 60 + int(m.group(7))) * 1000 + int(m.group(8).ljust(3, "0")[:3])
                    body = " ".join(lines[i + 1 :]).strip()
                    if body:
                        items.append({"startMs": st_ms, "endMs": et_ms, "text": body})
                    break
    else:  # .lrc (standard + enhanced word-level)
        line_re = re.compile(r"\[(\d+):(\d+)(?:[.:](\d+))?\]")
        raw_lines: List[Tuple[int, str]] = []
        for ln in text.splitlines():
            tags = list(line_re.finditer(ln))
            if not tags:
                continue
            body = line_re.sub("", ln).strip()
            body = re.sub(r"<\d+:\d+(?:[.:]\d+)?>", "", body).strip()
            if not body:
                continue
            for m in tags:
                raw_lines.append((_parse_ts_ms(m.group(1), m.group(2), m.group(3) or "0"), body))
        raw_lines.sort(key=lambda x: x[0])
        for idx, (st_ms, body) in enumerate(raw_lines):
            et_ms = raw_lines[idx + 1][0] if idx + 1 < len(raw_lines) else st_ms + 3000
            items.append({"startMs": st_ms, "endMs": max(st_ms + 250, et_ms), "text": body})

    clip_st_ms = int(round(clip_start_sec * 1000))
    clip_et_ms = int(round(clip_end_sec * 1000)) if clip_end_sec is not None else None
    out: List[Dict[str, Any]] = []
    for it in items:
        if clip_et_ms is not None and it["startMs"] > clip_et_ms:
            continue
        if it["endMs"] < clip_st_ms:
            continue
        rel_st = max(0, it["startMs"] - clip_st_ms)
        rel_et = max(rel_st + 200, (min(it["endMs"], clip_et_ms) if clip_et_ms else it["endMs"]) - clip_st_ms)
        out.append(
            {
                "startMs": rel_st,
                "endMs": rel_et,
                "startFrame": round(rel_st / 1000.0 * fps),
                "endFrame": round(rel_et / 1000.0 * fps),
                "text": it["text"],
            }
        )
    return out


def list_installed_fonts(filter_q: str = "") -> List[str]:
    fams: List[str] = []
    if shutil.which("fc-list"):
        out = subprocess.check_output(["fc-list", ":", "family"], text=True, stderr=subprocess.DEVNULL)
        fams = sorted({ln.split(",")[0].strip() for ln in out.splitlines() if ln.strip()})
    else:
        font_dirs: List[Path] = []
        if os.name == "nt":
            windir = os.environ.get("WINDIR", r"C:\Windows")
            localapp = os.environ.get("LOCALAPPDATA", "")
            font_dirs.append(Path(windir) / "Fonts")
            if localapp:
                font_dirs.append(Path(localapp) / "Microsoft" / "Windows" / "Fonts")
                font_dirs.append(Path(localapp) / "amx" / "fonts")
        elif sys.platform == "darwin":
            font_dirs.extend([Path("/System/Library/Fonts"), Path("/Library/Fonts"), Path.home() / "Library" / "Fonts"])
        else:
            font_dirs.extend([Path("/usr/share/fonts"), Path.home() / ".local" / "share" / "fonts"])
        seen = set()
        for d in font_dirs:
            if not d.is_dir():
                continue
            for fp in d.rglob("*"):
                if fp.suffix.lower() in (".ttf", ".otf", ".ttc"):
                    seen.add(fp.stem)
        fams = sorted(seen)
    if filter_q:
        q = filter_q.lower()
        fams = [f for f in fams if q in f.lower()]
    return fams


def search_google_fonts(
    query: str = "",
    category: str = "",
    limit: int = 40,
    refresh_cache: bool = False,
) -> List[Dict[str, Any]]:
    """Search Google Fonts' public free catalog (~1,960 families, no API key required).

    Caches metadata locally for 24h so repeated queries are instant.
    """
    cache_dir = Path.home() / ".cache" / "amx"
    cache_file = cache_dir / "google_fonts_metadata.json"
    meta: Optional[Dict[str, Any]] = None
    if not refresh_cache and cache_file.is_file():
        try:
            age = time.time() - cache_file.stat().st_mtime
            if age < 86400:
                meta = json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            meta = None
    if meta is None:
        req = urllib.request.Request(
            "https://fonts.google.com/metadata/fonts",
            headers={"User-Agent": "absentcli/0.1"},
        )
        raw = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", errors="replace")
        idx = raw.find("{")
        if idx < 0:
            raise RuntimeError("Unexpected response from Google Fonts metadata endpoint.")
        meta = json.loads(raw[idx:])
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(meta), encoding="utf-8")
        except Exception:
            pass

    q = query.strip().lower()
    cat_q = category.strip().lower().replace("_", " ").replace("-", " ")
    fams = meta.get("familyMetadataList", [])
    out: List[Dict[str, Any]] = []
    for item in fams:
        fam = str(item.get("family", ""))
        cat = str(item.get("category", ""))
        cls = [str(c) for c in (item.get("classifications") or [])]
        subsets = [str(s) for s in (item.get("subsets") or [])]
        if cat_q:
            norm_cat = cat.lower().replace("-", " ")
            if cat_q != norm_cat and cat_q not in norm_cat:
                continue
        if q:
            hay = f"{fam} {cat} {' '.join(cls)} {' '.join(subsets)}".lower()
            if q not in hay:
                continue
        weights = sorted(str(k) for k in (item.get("fonts") or {}).keys())
        out.append(
            {
                "family": fam,
                "category": cat,
                "classifications": cls,
                "subsets": subsets[:10],
                "weights": weights[:12],
                "popularity": item.get("popularity"),
            }
        )
    out.sort(key=lambda x: (x["popularity"] if isinstance(x["popularity"], (int, float)) else 999999, x["family"]))
    return out[: max(1, int(limit))]


def fetch_google_font(family: str, dest_dir: Optional[Path] = None) -> List[Path]:
    """Download TTF font files from Google Fonts API and refresh fontconfig cache."""
    if dest_dir:
        fonts_dir = dest_dir
    elif os.name == "nt":
        fonts_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "amx" / "fonts"
    else:
        fonts_dir = Path.home() / ".local" / "share" / "fonts" / "amx"
    fonts_dir.mkdir(parents=True, exist_ok=True)
    q = urllib.parse.quote(family.strip())
    css_url = f"https://fonts.googleapis.com/css2?family={q}:wght@400;600;700;900&display=swap"
    # Legacy user-agent returns direct .ttf URLs instead of woff2
    req = urllib.request.Request(css_url, headers={"User-Agent": "Mozilla/4.0 (compatible; MSIE 6.0; Windows NT 5.1)"})
    css = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", errors="replace")
    urls = re.findall(r"url\((https://[^)]+\.(?:ttf|otf))\)", css)
    if not urls:
        # Retry simple family without weight range
        css_url2 = f"https://fonts.googleapis.com/css2?family={q}"
        req2 = urllib.request.Request(css_url2, headers={"User-Agent": "Mozilla/4.0 (compatible; MSIE 6.0; Windows NT 5.1)"})
        css2 = urllib.request.urlopen(req2, timeout=25).read().decode("utf-8", errors="replace")
        urls = re.findall(r"url\((https://[^)]+\.(?:ttf|otf))\)", css2)
    if not urls:
        raise RuntimeError(f"No TTF/OTF URLs found on Google Fonts for '{family}'.")

    saved: List[Path] = []
    safe_base = re.sub(r"[^A-Za-z0-9_-]+", "_", family.strip())
    # Prioritize direct .ttf URLs ahead of .otf
    ordered_urls = sorted(dict.fromkeys(urls), key=lambda u: 0 if u.lower().endswith(".ttf") else 1)
    for idx, u in enumerate(ordered_urls, 1):
        is_otf = u.lower().endswith(".otf")
        out_ttf = fonts_dir / f"{safe_base}_{idx}.ttf"
        data = urllib.request.urlopen(u, timeout=30).read()
        if is_otf:
            tmp_otf = fonts_dir / f"{safe_base}_{idx}.otf"
            tmp_otf.write_bytes(data)
            try:
                convert_font_to_ttf(tmp_otf, out_ttf)
                tmp_otf.unlink(missing_ok=True)
                saved.append(out_ttf)
            except Exception:
                saved.append(tmp_otf)
        else:
            out_ttf.write_bytes(data)
            saved.append(out_ttf)

    if shutil.which("fc-cache"):
        subprocess.run(["fc-cache", "-f", str(fonts_dir)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return saved


def _load_fonttools():
    """Load pure-Python fontTools from env, bundled build/py_vendor, or ~/.cache/amx/py_vendor
    (auto-downloading the official py3-none-any PyPI wheel on demand without pip).
    """
    import io
    import zipfile

    for cand in (
        Path(__file__).resolve().parent.parent / "build" / "py_vendor",
        Path.home() / ".cache" / "amx" / "py_vendor",
    ):
        if (cand / "fontTools").is_dir() and str(cand) not in sys.path:
            sys.path.insert(0, str(cand))
    try:
        import fontTools  # type: ignore
        return fontTools
    except ImportError:
        pass

    meta_req = urllib.request.Request(
        "https://pypi.org/pypi/fonttools/json",
        headers={"User-Agent": "absentcli/0.1 (https://github.com/kaaelix/absentcli)"},
    )
    meta = json.loads(urllib.request.urlopen(meta_req, timeout=20).read().decode("utf-8"))
    wheel_url = next((u.get("url") for u in meta.get("urls", []) if u.get("filename", "").endswith("-none-any.whl")), None)
    if not wheel_url:
        raise RuntimeError("Could not locate pure-Python fonttools wheel on PyPI; install with `pip install fonttools`.")
    cache_vendor = Path.home() / ".cache" / "amx" / "py_vendor"
    cache_vendor.mkdir(parents=True, exist_ok=True)
    raw = urllib.request.urlopen(wheel_url, timeout=45).read()
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        for info in zf.infolist():
            if info.filename.startswith("fontTools/"):
                zf.extract(info, cache_vendor)
    if str(cache_vendor) not in sys.path:
        sys.path.insert(0, str(cache_vendor))
    import fontTools  # type: ignore
    return fontTools


def convert_font_to_ttf(
    in_font: Path,
    out_ttf: Optional[Path] = None,
    max_err: float = 1.0,
) -> Dict[str, Any]:
    """Convert CFF `.otf`, TrueType `.otf`, or `.woff` fonts into clean TrueType `.ttf`
    using Google Fonts' official `fontTools` + `Cu2QuPen` cubic-to-quadratic conversion.
    """
    src = Path(in_font)
    if not src.is_file():
        raise FileNotFoundError(f"Font file not found: {src}")
    dst = Path(out_ttf) if out_ttf else src.with_suffix(".ttf")
    dst.parent.mkdir(parents=True, exist_ok=True)

    _load_fonttools()
    from fontTools.pens.cu2quPen import Cu2QuPen  # type: ignore
    from fontTools.pens.ttGlyphPen import TTGlyphPen  # type: ignore
    from fontTools.ttLib import TTFont, newTable  # type: ignore

    tt = TTFont(str(src))
    orig_flavor = tt.flavor
    if tt.flavor:
        tt.flavor = None

    has_cff = "CFF " in tt or "CFF2" in tt
    glyph_order = tt.getGlyphOrder()

    if has_cff:
        if "CFF2" in tt and "fvar" in tt:
            raise RuntimeError("Variable CFF2 OTF cannot be flattened directly to static TTF; use a static OTF or TTF build.")
        glyph_set = tt.getGlyphSet()
        glyf = newTable("glyf")
        glyf.glyphs = {}
        for gname in glyph_order:
            tt_pen = TTGlyphPen(glyph_set)
            cu2qu_pen = Cu2QuPen(tt_pen, max_err=float(max_err), reverse_direction=True)
            glyph_set[gname].draw(cu2qu_pen)
            glyf.glyphs[gname] = tt_pen.glyph()

        tt["glyf"] = glyf
        tt["loca"] = newTable("loca")

        maxp = newTable("maxp")
        maxp.tableVersion = 0x00010000
        maxp.numGlyphs = len(glyph_order)
        maxp.maxZones = 1
        maxp.maxTwilightPoints = 0
        maxp.maxStorage = 0
        maxp.maxFunctionDefs = 0
        maxp.maxInstructionDefs = 0
        maxp.maxStackElements = 0
        maxp.maxSizeOfInstructions = 0
        maxp.maxComponentElements = 0
        tt["maxp"] = maxp

        if "post" in tt:
            post = tt["post"]
            post.formatType = 2.0
            post.extraNames = []
            post.mapping = {}

        tt.sfntVersion = "\x00\x01\x00\x00"
        for tbl in ("CFF ", "CFF2", "VORG"):
            if tbl in tt:
                del tt[tbl]

        src_fmt = "woff-cff" if orig_flavor else "cff-otf"
        converted = True
    else:
        tt.sfntVersion = "\x00\x01\x00\x00"
        src_fmt = orig_flavor or ("tt-otf" if src.suffix.lower() == ".otf" else "ttf")
        converted = src.suffix.lower() != ".ttf" or bool(orig_flavor)

    tt.save(str(dst))
    tt.close()

    return {
        "input": str(src),
        "output": str(dst),
        "sourceFormat": src_fmt,
        "glyphCount": len(glyph_order),
        "converted": converted,
        "bytes": dst.stat().st_size,
    }


def compute_vision_sheet_layout(
    n_frames: int,
    frame_w: int,
    frame_h: int,
    cols: int = 0,
    tile_w: int = 0,
    max_canvas_px: int = 2048,
) -> Dict[str, int]:
    """Compute Vision-LLM-optimal contact sheet grid (cols, rows, tile_w, tile_h, sheet_w, sheet_h).
    Keeps total PNG within max_canvas_px (2048px) so Gemini/Claude/GPT vision encoders never crush tiles,
    while enforcing readable minimum tile widths (>=320px 9:16, >=360px 1:1, >=440px 16:9).
    """
    n = max(1, int(n_frames))
    fw = max(16, int(frame_w))
    fh = max(16, int(frame_h))
    aspect = fw / float(fh)
    min_tw = 320 if aspect <= 0.72 else (360 if aspect < 1.25 else 440)
    max_tw = min(fw, 720)

    best_cols = max(1, min(n, int(cols))) if cols > 0 else 1
    best_tw = int(tile_w) if tile_w > 0 else min_tw

    # Auto-solve cols/tile_w when unset (0) OR when requested grid would overflow max_canvas_px or violate min_tw
    need_solve = (cols <= 0) or (tile_w <= 0)
    if not need_solve:
        r_chk = math.ceil(n / best_cols)
        th_chk = max(64, int(round(best_tw / aspect)))
        if best_tw < min_tw or (best_cols * best_tw) > int(max_canvas_px * 1.12) or (r_chk * th_chk) > int(max_canvas_px * 1.12):
            need_solve = True

    pad = 3
    if need_solve:
        best_score = -1.0
        for c_cand in range(1, min(n, 8) + 1):
            r_cand = math.ceil(n / c_cand)
            avail_w = max(64, max_canvas_px - (c_cand + 1) * pad)
            avail_h = max(64, max_canvas_px - (r_cand + 1) * pad)
            tw_by_w = avail_w // c_cand
            tw_by_h = int((avail_h // r_cand) * aspect)
            tw_fit = min(max_tw, tw_by_w, tw_by_h)
            fill_eff = n / float(c_cand * r_cand)
            score = tw_fit * (0.88 + 0.12 * fill_eff)
            if score > best_score:
                best_score = score
                best_cols = c_cand
                best_tw = tw_fit
        if tile_w > 0:
            r_cur = math.ceil(n / best_cols)
            avail_w = max(64, max_canvas_px - (best_cols + 1) * pad)
            avail_h = max(64, max_canvas_px - (r_cur + 1) * pad)
            max_fit = min(avail_w // best_cols, int((avail_h // r_cur) * aspect))
            best_tw = max(min_tw, min(int(tile_w), max(min_tw, max_fit)))
        else:
            best_tw = max(min_tw, best_tw)

    rows = math.ceil(n / max(1, best_cols))
    tile_h = max(64, int(best_tw / aspect))
    return {
        "cols": best_cols,
        "rows": rows,
        "tileWidth": best_tw,
        "tileHeight": tile_h,
        "minReadableTileWidth": min_tw,
        "sheetWidth": best_cols * best_tw + (best_cols + 1) * pad,
        "sheetHeight": rows * tile_h + (rows + 1) * pad,
    }


def build_contact_sheet(
    frame_paths: List[Tuple[Path, str]],
    out_path: Path,
    cols: int = 0,
    tile_w: int = 0,
    max_canvas_px: int = 2048,
) -> Dict[str, Any]:
    from PIL import Image, ImageDraw, ImageFont

    if not frame_paths:
        raise RuntimeError("No frames provided for contact sheet.")
    first = Image.open(frame_paths[0][0]).convert("RGB")
    layout = compute_vision_sheet_layout(
        len(frame_paths),
        first.width,
        first.height,
        cols=cols,
        tile_w=tile_w,
        max_canvas_px=max_canvas_px,
    )
    use_cols = layout["cols"]
    use_tw = layout["tileWidth"]
    use_th = layout["tileHeight"]
    rows = layout["rows"]
    pad = 3
    sheet_w = use_cols * use_tw + (use_cols + 1) * pad
    sheet_h = rows * use_th + (rows + 1) * pad
    sheet = Image.new("RGB", (sheet_w, sheet_h), (18, 20, 26))
    draw = ImageDraw.Draw(sheet)
    font_sz = max(13, min(20, use_tw // 24))
    try:
        badge_font = ImageFont.load_default(size=font_sz)
    except TypeError:
        badge_font = ImageFont.load_default()

    for idx, (fp, label) in enumerate(frame_paths):
        im = Image.open(fp).convert("RGB").resize((use_tw, use_th), Image.Resampling.LANCZOS)
        r, c = divmod(idx, use_cols)
        x = pad + c * (use_tw + pad)
        y = pad + r * (use_th + pad)
        sheet.paste(im, (x, y))
        tag_txt = f"#{idx + 1:02d} {label}"
        try:
            tb = draw.textbbox((0, 0), tag_txt, font=badge_font)
            tw_txt, th_txt = tb[2] - tb[0], tb[3] - tb[1]
        except Exception:
            tw_txt, th_txt = len(tag_txt) * (font_sz // 2 + 2), font_sz + 2
        draw.rectangle([x + 6, y + 6, x + 18 + tw_txt, y + 16 + th_txt], fill=(8, 10, 14))
        draw.text((x + 12, y + 10), tag_txt, fill=(245, 248, 255), font=badge_font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    return {
        **layout,
        "sheetWidth": sheet_w,
        "sheetHeight": sheet_h,
        "tileCount": len(frame_paths),
        "out": str(out_path),
    }


def build_compare_sheet(
    pairs: List[Tuple[Path, Path, str]],
    out_path: Path,
    tile_w: int = 320,
    top_label: str = "REF",
    bottom_label: str = "OUT",
    metrics_out: Optional[List[Dict[str, Any]]] = None,
) -> Path:
    """Top row = REF/BEFORE frames, Bottom row = OUT/AFTER frames at identical timestamps, with pixel delta %."""
    from PIL import Image, ImageChops, ImageDraw

    if not pairs:
        raise RuntimeError("No comparison pairs provided.")
    ref0 = Image.open(pairs[0][0]).convert("RGB")
    tile_h = max(64, int(round(tile_w * ref0.height / max(1, ref0.width))))
    cols = len(pairs)
    canvas = Image.new("RGB", (cols * tile_w, tile_h * 2 + 28), (12, 12, 14))
    draw = ImageDraw.Draw(canvas)

    for idx, (ref_p, out_p, label) in enumerate(pairs):
        x = idx * tile_w
        im_r = Image.open(ref_p).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        im_o = Image.open(out_p).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        diff_im = ImageChops.difference(im_r, im_o)
        diff_px = list(diff_im.getdata())
        mean_delta_pct = round(
            100.0 * sum((r + g + b) / (3.0 * 255.0) for r, g, b in diff_px) / max(1, len(diff_px)),
            2,
        )
        if metrics_out is not None:
            metrics_out.append({"label": label, "meanPixelDeltaPct": mean_delta_pct})
        canvas.paste(im_r, (x, 0))
        canvas.paste(im_o, (x, tile_h + 28))
        top_txt = f"{top_label} {label}"
        bot_txt = f"{bottom_label} {label} (d={mean_delta_pct:.1f}%)"
        draw.rectangle([x + 4, 4, x + min(tile_w - 6, max(120, len(top_txt) * 7 + 14)), 26], fill=(0, 0, 0))
        draw.text((x + 8, 8), top_txt, fill=(120, 255, 160))
        draw.rectangle([x + 4, tile_h + 32, x + min(tile_w - 6, max(155, len(bot_txt) * 7 + 14)), tile_h + 54], fill=(0, 0, 0))
        draw.text((x + 8, tile_h + 36), bot_txt, fill=(255, 210, 110))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)
    return out_path


# ---------------------------------------------------------------------------
# Color Palette Extraction & WCAG Contrast Verification
# ---------------------------------------------------------------------------

def _parse_hex_rgb(hex_str: str) -> Tuple[int, int, int]:
    s = hex_str.strip().lstrip("#")
    if len(s) == 8:
        s = s[2:]  # strip AA from #AARRGGBB
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        raise ValueError(f"Invalid hex color '{hex_str}'. Use #RRGGBB or #AARRGGBB.")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def _rgb_to_hex(rgb: Tuple[int, int, int]) -> str:
    r, g, b = (max(0, min(255, int(round(c)))) for c in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def _rgb_to_argb(rgb: Tuple[int, int, int], alpha: int = 255) -> str:
    a = max(0, min(255, int(round(alpha))))
    r, g, b = (max(0, min(255, int(round(c)))) for c in rgb)
    return f"#{a:02x}{r:02x}{g:02x}{b:02x}"


def _relative_luminance(rgb: Tuple[int, int, int]) -> float:
    def chan(v: int) -> float:
        x = v / 255.0
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    return 0.2126 * chan(rgb[0]) + 0.7152 * chan(rgb[1]) + 0.0722 * chan(rgb[2])


def _rgb_to_hsl(rgb: Tuple[int, int, int]) -> Tuple[float, float, float]:
    r, g, b = rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0
    mx, mn = max(r, g, b), min(r, g, b)
    l = (mx + mn) / 2.0
    if mx == mn:
        return (0.0, 0.0, round(l * 100.0, 1))
    d = mx - mn
    s = d / (2.0 - mx - mn) if l > 0.5 else d / (mx + mn)
    if mx == r:
        h = (g - b) / d + (6.0 if g < b else 0.0)
    elif mx == g:
        h = (b - r) / d + 2.0
    else:
        h = (r - g) / d + 4.0
    return (round((h * 60.0) % 360.0, 1), round(s * 100.0, 1), round(l * 100.0, 1))


def _hsl_to_rgb(h_deg: float, s_pct: float, l_pct: float) -> Tuple[int, int, int]:
    h = (h_deg % 360.0) / 360.0
    s = max(0.0, min(1.0, s_pct / 100.0))
    l = max(0.0, min(1.0, l_pct / 100.0))
    if s == 0.0:
        v = int(round(l * 255))
        return (v, v, v)
    q = l * (1.0 + s) if l < 0.5 else l + s - l * s
    p = 2.0 * l - q
    def hue2rgb(t: float) -> float:
        t = t % 1.0
        if t < 1.0 / 6.0:
            return p + (q - p) * 6.0 * t
        if t < 0.5:
            return q
        if t < 2.0 / 3.0:
            return p + (q - p) * (2.0 / 3.0 - t) * 6.0
        return p
    return (
        int(round(hue2rgb(h + 1.0 / 3.0) * 255)),
        int(round(hue2rgb(h) * 255)),
        int(round(hue2rgb(h - 1.0 / 3.0) * 255)),
    )


def check_color_contrast(fg_hex: str, bg_hex: str) -> Dict[str, Any]:
    """Compute exact WCAG 2.1 contrast ratio between foreground and background hex colors."""
    fg = _parse_hex_rgb(fg_hex)
    bg = _parse_hex_rgb(bg_hex)
    l1 = _relative_luminance(fg)
    l2 = _relative_luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    ratio = round((hi + 0.05) / (lo + 0.05), 2)
    grade = "AAA" if ratio >= 7.0 else ("AA" if ratio >= 4.5 else ("AA-Large" if ratio >= 3.0 else "FAIL"))
    return {
        "foreground": _rgb_to_argb(fg),
        "background": _rgb_to_argb(bg),
        "contrastRatio": ratio,
        "wcagGrade": grade,
        "passNormalText": ratio >= 4.5,
        "passLargeText": ratio >= 3.0,
    }


def extract_palette(
    media_path: Path,
    count: int = 6,
    time_sec: Optional[float] = None,
) -> Dict[str, Any]:
    """Extract harmonious dominant colors from an image (or video frame) and generate
    ready-to-use AbsentMotion `#AARRGGBB` role assignments (background, surface, accents,
    WCAG-verified text colors, chromatic shadow, `absent.splittone`, and `absent.fourcolor`).
    """
    src = Path(media_path)
    if not src.is_file():
        raise FileNotFoundError(f"Media file not found: {src}")

    k = max(2, min(12, int(count)))
    video_exts = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".gif"}
    tmp_dir: Optional[tempfile.TemporaryDirectory] = None
    img_path = src
    try:
        if src.suffix.lower() in video_exts:
            ffmpeg = require_tool("ffmpeg")
            tmp_dir = tempfile.TemporaryDirectory(prefix="amx_pal_")
            img_path = Path(tmp_dir.name) / "frame.png"
            t = 1.0 if time_sec is None else max(0.0, float(time_sec))
            subprocess.run(
                [ffmpeg, "-y", "-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1", str(img_path)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        pixels: List[Tuple[int, int, int]] = []
        try:
            from PIL import Image  # type: ignore
            with Image.open(img_path) as im:
                im = im.convert("RGBA")
                im.thumbnail((128, 128), getattr(Image, "Resampling", Image).LANCZOS)
                for r, g, b, a in im.getdata():
                    if a >= 64:
                        pixels.append((r, g, b))
        except ImportError:
            ffmpeg = require_tool("ffmpeg")
            raw = subprocess.check_output(
                [ffmpeg, "-v", "error", "-i", str(img_path), "-vf", "scale=96:96:force_original_aspect_ratio=decrease", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            )
            for idx in range(0, len(raw) - 2, 3):
                pixels.append((raw[idx], raw[idx + 1], raw[idx + 2]))
    finally:
        if tmp_dir is not None:
            tmp_dir.cleanup()

    if not pixels:
        pixels = [(20, 24, 38)]

    # Deterministic farthest-point k-means initialization (reproducible, zero random drift)
    step = max(1, len(pixels) // 1600)
    sample = pixels[::step]
    centroids: List[List[float]] = [[float(sample[0][0]), float(sample[0][1]), float(sample[0][2])]]
    while len(centroids) < k and len(centroids) < len(sample):
        best_px = sample[0]
        best_d = -1.0
        for px in sample:
            d = min((px[0] - c[0]) ** 2 + (px[1] - c[1]) ** 2 + (px[2] - c[2]) ** 2 for c in centroids)
            if d > best_d:
                best_d = d
                best_px = px
        if best_d <= 0.0:
            break
        centroids.append([float(best_px[0]), float(best_px[1]), float(best_px[2])])

    # 12 iterations of k-means
    counts = [0] * len(centroids)
    for _ in range(12):
        sums = [[0.0, 0.0, 0.0] for _ in centroids]
        counts = [0] * len(centroids)
        for px in sample:
            bi = 0
            bd = 1e18
            for ci, c in enumerate(centroids):
                d = (px[0] - c[0]) ** 2 + (px[1] - c[1]) ** 2 + (px[2] - c[2]) ** 2
                if d < bd:
                    bd = d
                    bi = ci
            sums[bi][0] += px[0]
            sums[bi][1] += px[1]
            sums[bi][2] += px[2]
            counts[bi] += 1
        for ci in range(len(centroids)):
            if counts[ci] > 0:
                centroids[ci] = [sums[ci][0] / counts[ci], sums[ci][1] / counts[ci], sums[ci][2] / counts[ci]]

    total_n = max(1, sum(counts))
    swatches: List[Dict[str, Any]] = []
    for c, cnt in zip(centroids, counts):
        if cnt <= 0:
            continue
        rgb = (int(round(c[0])), int(round(c[1])), int(round(c[2])))
        h, s, l = _rgb_to_hsl(rgb)
        swatches.append({
            "hex": _rgb_to_hex(rgb),
            "argb": _rgb_to_argb(rgb),
            "rgb": list(rgb),
            "hsl": [h, s, l],
            "share": round(cnt / total_n, 4),
            "luminance": round(_relative_luminance(rgb), 4),
        })
    swatches.sort(key=lambda x: x["share"], reverse=True)

    # Derive balanced pro roles (avoid generic neon AI colors; anchor directly to source hues)
    darkest = min(swatches, key=lambda x: x["luminance"])
    h_bg, s_bg, l_bg = darkest["hsl"]
    bg_rgb = _hsl_to_rgb(h_bg, min(s_bg, 38.0), min(max(l_bg, 7.0), 14.0))
    surf_rgb = _hsl_to_rgb(h_bg, min(s_bg, 36.0), min(max(l_bg + 8.0, 14.0), 22.0))
    shadow_rgb = _hsl_to_rgb(h_bg, min(s_bg, 45.0), 5.0)

    # Primary accent: highest saturation * visual presence (avoid near-black/near-white)
    def accent_score(sw: Dict[str, Any]) -> float:
        _, s, l = sw["hsl"]
        mid_bonus = 1.0 - abs(l - 55.0) / 55.0
        return (s / 100.0) * max(0.15, mid_bonus) * (0.4 + 0.6 * sw["share"])

    primary = max(swatches, key=accent_score)
    h_p, s_p, l_p = primary["hsl"]

    # Secondary accent: distinct hue away from primary
    def hue_dist(h1: float, h2: float) -> float:
        d = abs(h1 - h2) % 360.0
        return min(d, 360.0 - d)

    secondary = max(
        swatches,
        key=lambda sw: (hue_dist(sw["hsl"][0], h_p) / 180.0) * 0.65 + (sw["hsl"][1] / 100.0) * 0.35,
    )
    if secondary["hex"] == primary["hex"]:
        sec_rgb = _hsl_to_rgb((h_p + 35.0) % 360.0, max(35.0, s_p * 0.85), min(72.0, max(45.0, l_p)))
    else:
        sec_rgb = tuple(secondary["rgb"])

    # Guaranteed WCAG-verified text on background & on primary accent
    bg_hex = _rgb_to_hex(bg_rgb)
    light_text_rgb = _hsl_to_rgb(h_p, 18.0, 96.0)
    dark_text_rgb = _hsl_to_rgb(h_bg, 25.0, 10.0)
    c_light_bg = check_color_contrast(_rgb_to_hex(light_text_rgb), bg_hex)
    c_dark_bg = check_color_contrast(_rgb_to_hex(dark_text_rgb), bg_hex)
    text_on_bg = c_light_bg if c_light_bg["contrastRatio"] >= c_dark_bg["contrastRatio"] else c_dark_bg

    c_light_acc = check_color_contrast(_rgb_to_hex(light_text_rgb), primary["hex"])
    c_dark_acc = check_color_contrast(_rgb_to_hex(dark_text_rgb), primary["hex"])
    text_on_acc = c_light_acc if c_light_acc["contrastRatio"] >= c_dark_acc["contrastRatio"] else c_dark_acc

    brightest = max(swatches, key=lambda x: x["luminance"])
    hl_rgb = _hsl_to_rgb(brightest["hsl"][0], min(65.0, max(20.0, brightest["hsl"][1])), max(72.0, brightest["hsl"][2]))

    four_colors = [sw["argb"] for sw in swatches[:4]]
    while len(four_colors) < 4:
        four_colors.append(_rgb_to_argb(bg_rgb))

    return {
        "source": str(src),
        "count": len(swatches),
        "swatches": swatches,
        "roles": {
            "background": _rgb_to_argb(bg_rgb),
            "surface": _rgb_to_argb(surf_rgb),
            "primaryAccent": primary["argb"],
            "secondaryAccent": _rgb_to_argb(sec_rgb),
            "shadowColor": _rgb_to_argb(shadow_rgb),
            "textOnBackground": {
                "argb": text_on_bg["foreground"],
                "contrastRatio": text_on_bg["contrastRatio"],
                "wcagGrade": text_on_bg["wcagGrade"],
            },
            "textOnAccent": {
                "argb": text_on_acc["foreground"],
                "contrastRatio": text_on_acc["contrastRatio"],
                "wcagGrade": text_on_acc["wcagGrade"],
            },
            "splitTone": {
                "shadows": _rgb_to_argb(surf_rgb),
                "highlights": _rgb_to_argb(hl_rgb),
            },
            "fourColor": four_colors,
        },
    }
