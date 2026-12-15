from __future__ import annotations

import json
import math
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .catalog import KEYFLOW_PRESETS, compute_keyflow_mirror
from .deps import ensure_ai_module
from .editing_tools import VIDEO_EXTS, cutout_image, inpaint_media
from .media_tools import convert_font_to_ttf, require_tool
from .migrate import export_to_alight_motion_tree


# ---------------------------------------------------------------------------
# 1. AI & Clip Tools (EnhanceImage, SplitLayers, ClipReverse)
# ---------------------------------------------------------------------------

def enhance_media(
    in_path: Path,
    out_path: Path,
    scale: float = 2.0,
    sharpen: float = 1.2,
    denoise: bool = False,
    contrast: float = 1.0,
    crf: int = 17,
    auto_install: bool = False,
) -> Dict[str, Any]:
    """Upscale, sharpen, contrast-enhance, and optionally denoise images or videos."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    is_video = in_path.suffix.lower() in VIDEO_EXTS
    scale = max(0.25, min(4.0, float(scale)))

    if is_video:
        ffmpeg = require_tool("ffmpeg", auto_install=auto_install)
        vf: List[str] = []
        if denoise:
            vf.append("hqdn3d=3:2:4:3")
        if abs(scale - 1.0) > 0.01:
            vf.append(f"scale=trunc(iw*{scale:g}/2)*2:trunc(ih*{scale:g}/2)*2:flags=lanczos")
        if sharpen > 0.05:
            amt = max(0.1, min(3.0, sharpen))
            vf.append(f"unsharp=5:5:{amt:.2f}:5:5:0.0")
        if abs(contrast - 1.0) > 0.01:
            vf.append(f"eq=contrast={contrast:.3f}")
        cmd = [ffmpeg, "-y", "-i", str(in_path)]
        if vf:
            cmd.extend(["-vf", ",".join(vf)])
        cmd.extend(["-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p", "-c:a", "copy", str(out_path)])
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"input": str(in_path), "output": str(out_path), "isVideo": True, "scale": scale, "filters": vf}

    from PIL import Image, ImageEnhance, ImageFilter

    im = Image.open(in_path)
    has_alpha = im.mode in ("RGBA", "LA")
    im = im.convert("RGBA" if has_alpha else "RGB")
    if abs(scale - 1.0) > 0.01:
        nw = max(1, int(round(im.width * scale)))
        nh = max(1, int(round(im.height * scale)))
        im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    if denoise:
        im = im.filter(ImageFilter.MedianFilter(size=3))
    if sharpen > 0.05:
        pct = int(round(max(20, min(300, sharpen * 120))))
        im = im.filter(ImageFilter.UnsharpMask(radius=1.5, percent=pct, threshold=2))
    if abs(contrast - 1.0) > 0.01:
        im = ImageEnhance.Contrast(im).enhance(contrast)
    im.save(out_path)
    return {
        "input": str(in_path),
        "output": str(out_path),
        "isVideo": False,
        "scale": scale,
        "size": [im.width, im.height],
    }


def split_image_layers(
    in_path: Path,
    out_dir: Path,
    mode: str = "ai",
    color: str = "#00ff00",
    tolerance: float = 42.0,
    inpaint_radius: int = 9,
    ai_model: str = "u2net",
    auto_install: bool = False,
) -> Dict[str, Any]:
    """Split a photo into `foreground.png` (transparent subject) + `background.png` (clean inpainted plate)
    plus a ready-to-paste 3D parallax XML snippet (mirrors AbsentMotion's SplitLayers tool).
    """
    from PIL import Image, ImageFilter

    out_dir.mkdir(parents=True, exist_ok=True)
    fg_path = out_dir / "foreground.png"
    bg_path = out_dir / "background.png"

    fg_res = cutout_image(
        in_path,
        fg_path,
        mode=mode,
        color=color,
        tolerance=tolerance,
        ai_model=ai_model,
        auto_install=auto_install,
    )
    fg = Image.open(fg_path).convert("RGBA")
    w, h = fg.size

    # Build slightly dilated binary mask from foreground alpha
    alpha = fg.split()[3]
    mask = alpha.point(lambda a: 255 if a > 96 else 0).filter(ImageFilter.MaxFilter(size=7))

    used_inpaint = "opencv-telea"
    with tempfile.TemporaryDirectory(prefix="amx_split_") as td:
        mask_p = Path(td) / "mask.png"
        mask.save(mask_p)
        try:
            inpaint_media(
                in_path,
                bg_path,
                mask_path=mask_p,
                method="telea",
                radius=inpaint_radius,
                auto_install=auto_install,
            )
        except RuntimeError:
            # Clean fallback when OpenCV is not installed and --auto-install is off:
            # blurred background fill under the subject silhouette
            used_inpaint = "pillow-blur-fill"
            orig = Image.open(in_path).convert("RGB")
            blurred = orig.filter(ImageFilter.GaussianBlur(radius=max(12, min(w, h) // 24)))
            comp = Image.composite(blurred, orig, mask.filter(ImageFilter.GaussianBlur(radius=4)))
            comp.save(bg_path)

    xml_snippet = (
        f'<shape id="701" label="Parallax BG" startTime="0" endTime="5000" fillType="media" fillImage="{bg_path.name}" s=".rect" threeD="true">\n'
        f'  <transform><location value="{w/2:.1f},{h/2:.1f},240.0"/><scale value="1.18,1.18"/></transform>\n'
        f'  <property name="size" type="vec2" value="{w/2:.1f},{h/2:.1f}"/>\n'
        f'</shape>\n'
        f'<shape id="702" label="Parallax FG" startTime="0" endTime="5000" fillType="media" fillImage="{fg_path.name}" s=".rect" threeD="true">\n'
        f'  <transform><location value="{w/2:.1f},{h/2:.1f},-80.0"/><scale value="1.0,1.0"/></transform>\n'
        f'  <property name="size" type="vec2" value="{w/2:.1f},{h/2:.1f}"/>\n'
        f'</shape>'
    )
    return {
        "input": str(in_path),
        "foreground": str(fg_path),
        "background": str(bg_path),
        "size": [w, h],
        "cutoutMode": fg_res["mode"],
        "bgMethod": used_inpaint,
        "xmlParallaxSnippet": xml_snippet,
    }


def reverse_media(
    in_path: Path,
    out_path: Path,
    keep_audio: bool = True,
    crf: int = 17,
    auto_install: bool = False,
) -> Dict[str, Any]:
    """Reverse a video (and optionally its audio) via FFmpeg `reverse` / `areverse`."""
    ffmpeg = require_tool("ffmpeg", auto_install=auto_install)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-y", "-i", str(in_path), "-vf", "reverse"]
    if keep_audio:
        # Check if audio stream exists via ffprobe (if available)
        has_audio = True
        try:
            ffprobe = require_tool("ffprobe", auto_install=False)
            pr = subprocess.run(
                [ffprobe, "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(in_path)],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            )
            has_audio = bool(pr.stdout.strip())
        except Exception:
            pass
        if has_audio:
            cmd.extend(["-af", "areverse", "-c:a", "aac", "-b:a", "192k"])
        else:
            cmd.append("-an")
    else:
        cmd.append("-an")
    cmd.extend(["-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_path)])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"input": str(in_path), "output": str(out_path), "reversedAudio": keep_audio}


# ---------------------------------------------------------------------------
# 2. Home Media Utilities (Compress, Trim, Extract Audio, Merge, Convert Image)
# ---------------------------------------------------------------------------

def compress_video(
    in_path: Path,
    out_path: Path,
    target_mb: Optional[float] = None,
    bitrate: Optional[str] = None,
    crf: int = 24,
    max_height: int = 0,
    fps: float = 0.0,
    codec: str = "h264",
    audio_bitrate: str = "128k",
    auto_install: bool = False,
) -> Dict[str, Any]:
    """Compress video by target file size (MB), explicit bitrate, or CRF."""
    ffmpeg = require_tool("ffmpeg", auto_install=auto_install)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    calc_bitrate = bitrate
    if target_mb and target_mb > 0 and not calc_bitrate:
        ffprobe = require_tool("ffprobe", auto_install=auto_install)
        dur_s = subprocess.check_output(
            [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(in_path)],
            text=True,
        ).strip()
        dur = max(0.5, float(dur_s))
        ab_kbps = int(re.sub(r"[^0-9]", "", audio_bitrate) or "128")
        total_kbps = (target_mb * 8192.0) / dur
        vid_kbps = max(150, int(round(total_kbps - ab_kbps)))
        calc_bitrate = f"{vid_kbps}k"

    vf: List[str] = []
    if max_height > 0:
        vf.append(f"scale=-2:'min({max_height},ih)':flags=lanczos")
    if fps > 0:
        vf.append(f"fps={fps:g}")

    vcodec = {"h264": "libx264", "hevc": "libx265", "h265": "libx265", "av1": "libsvtav1"}.get(codec.lower(), "libx264")
    cmd = [ffmpeg, "-y", "-i", str(in_path)]
    if vf:
        cmd.extend(["-vf", ",".join(vf)])
    cmd.extend(["-c:v", vcodec, "-pix_fmt", "yuv420p"])
    if vcodec in ("libx264", "libx265"):
        cmd.extend(["-preset", "medium"])
    if calc_bitrate:
        cmd.extend(["-b:v", calc_bitrate])
    else:
        cmd.extend(["-crf", str(crf)])
    cmd.extend(["-c:a", "aac", "-b:a", audio_bitrate, "-movflags", "+faststart", str(out_path)])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    size_mb = round(out_path.stat().st_size / (1024 * 1024), 2) if out_path.is_file() else 0.0
    return {"input": str(in_path), "output": str(out_path), "codec": vcodec, "bitrate": calc_bitrate, "sizeMb": size_mb}


def trim_media(
    in_path: Path,
    out_path: Path,
    start_sec: float = 0.0,
    end_sec: Optional[float] = None,
    duration_sec: Optional[float] = None,
    accurate: bool = False,
    auto_install: bool = False,
) -> Dict[str, Any]:
    """Fast lossless (or frame-accurate) clip trim via FFmpeg."""
    ffmpeg = require_tool("ffmpeg", auto_install=auto_install)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-y"]
    if not accurate and start_sec > 0:
        cmd.extend(["-ss", f"{start_sec:.3f}"])
    cmd.extend(["-i", str(in_path)])
    if accurate and start_sec > 0:
        cmd.extend(["-ss", f"{start_sec:.3f}"])
    if duration_sec is not None:
        cmd.extend(["-t", f"{max(0.02, duration_sec):.3f}"])
    elif end_sec is not None:
        dur = max(0.02, end_sec - start_sec)
        cmd.extend(["-t", f"{dur:.3f}"])
    if accurate:
        cmd.extend(["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"])
    else:
        cmd.extend(["-c", "copy"])
    cmd.extend(["-movflags", "+faststart", str(out_path)])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"input": str(in_path), "output": str(out_path), "startSec": start_sec, "endSec": end_sec, "accurate": accurate}


AUDIO_EXPORT_CODECS: Dict[str, List[str]] = {
    "wav16": ["-c:a", "pcm_s16le"],
    "wav": ["-c:a", "pcm_s16le"],
    "wav24": ["-c:a", "pcm_s24le"],
    "flac": ["-c:a", "flac"],
    "mp3": ["-c:a", "libmp3lame"],
    "m4a": ["-c:a", "aac"],
    "aac": ["-c:a", "aac"],
    "ogg": ["-c:a", "libopus"],
    "opus": ["-c:a", "libopus"],
}


def extract_audio(
    in_path: Path,
    out_path: Path,
    fmt: Optional[str] = None,
    bitrate: str = "192k",
    sample_rate: int = 48000,
    channels: int = 2,
    auto_install: bool = False,
) -> Dict[str, Any]:
    """Extract audio from video/media in wav16, wav24, flac, mp3, m4a, or ogg/opus."""
    ffmpeg = require_tool("ffmpeg", auto_install=auto_install)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    key = (fmt or out_path.suffix.lstrip(".") or "mp3").lower()
    if key not in AUDIO_EXPORT_CODECS:
        raise ValueError(f"Unsupported audio format '{key}'. Choose: {', '.join(AUDIO_EXPORT_CODECS.keys())}")
    cmd = [ffmpeg, "-y", "-i", str(in_path), "-vn"] + AUDIO_EXPORT_CODECS[key]
    if key not in ("wav", "wav16", "wav24", "flac"):
        cmd.extend(["-b:a", bitrate])
    rate = 48000 if key in ("ogg", "opus") else sample_rate
    cmd.extend(["-ar", str(rate), "-ac", str(max(1, min(2, channels))), str(out_path)])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"input": str(in_path), "output": str(out_path), "format": key, "sampleRate": rate, "channels": channels}


def merge_videos(
    inputs: List[Path],
    out_path: Path,
    reencode: bool = False,
    crf: int = 17,
    auto_install: bool = False,
) -> Dict[str, Any]:
    """Concatenate multiple video clips sequentially (fast concat demuxer or re-encoded)."""
    if len(inputs) < 2:
        raise ValueError("merge requires at least 2 input video files.")
    ffmpeg = require_tool("ffmpeg", auto_install=auto_install)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="amx_merge_") as td:
        lst = Path(td) / "files.txt"
        lines = []
        for p in inputs:
            esc = str(p.resolve()).replace("\\", "/").replace("'", "'\\''")
            lines.append(f"file '{esc}'")
        lst.write_text("\n".join(lines) + "\n", encoding="utf-8")
        cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(lst)]
        if reencode:
            cmd.extend(["-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"])
        else:
            cmd.extend(["-c", "copy"])
        cmd.extend(["-movflags", "+faststart", str(out_path)])
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"inputs": [str(p) for p in inputs], "output": str(out_path), "count": len(inputs), "reencoded": reencode}


def convert_image(
    in_path: Path,
    out_path: Path,
    width: int = 0,
    height: int = 0,
    quality: int = 92,
    keep_aspect: bool = True,
) -> Dict[str, Any]:
    """Convert & optionally resize images (PNG, JPG, WebP, BMP, TIFF, ICO) using Pillow."""
    from PIL import Image

    out_path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.open(in_path)
    if width > 0 or height > 0:
        tw = width if width > 0 else int(round(im.width * (height / max(1, im.height))))
        th = height if height > 0 else int(round(im.height * (width / max(1, im.width))))
        if keep_aspect and width > 0 and height > 0:
            im.thumbnail((width, height), Image.Resampling.LANCZOS)
        else:
            im = im.resize((max(1, tw), max(1, th)), Image.Resampling.LANCZOS)

    ext = out_path.suffix.lower()
    if ext in (".jpg", ".jpeg") and im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGB")
    save_kw: Dict[str, Any] = {}
    if ext in (".jpg", ".jpeg", ".webp"):
        save_kw["quality"] = max(1, min(100, quality))
    im.save(out_path, **save_kw)
    return {"input": str(in_path), "output": str(out_path), "size": [im.width, im.height], "format": ext.lstrip(".")}


# ---------------------------------------------------------------------------
# 3. Editor Generators (BeatLink XML, SVG Importer, .amproj Package Exporter)
# ---------------------------------------------------------------------------

def generate_beat_link_xml(
    beats_ms: List[float],
    prop: str = "scale",
    dur_sec: float = 10.0,
    base: str = "1.0,1.0",
    peak: str = "1.14,1.14",
    attack_ms: float = 35.0,
    decay_ms: float = 190.0,
    preset: str = "punch",
    prop_type: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate beat-reactive XML `<kf>` animation triggered on every detected audio beat (mirrors BeatLink.kt)."""
    total_ms = max(100.0, dur_sec * 1000.0)
    kf_curve = compute_keyflow_mirror(*KEYFLOW_PRESETS.get(preset.lower(), KEYFLOW_PRESETS["punch"]))
    decay_e = kf_curve["arriveAttr"]

    events: List[Tuple[float, str, Optional[str]]] = [(0.0, base, None)]
    valid_beats = sorted(b for b in beats_ms if 0.0 <= b <= total_ms)
    for idx, b in enumerate(valid_beats):
        nxt = valid_beats[idx + 1] if idx + 1 < len(valid_beats) else total_ms
        t_pre = max(0.0, (b - attack_ms) / total_ms)
        t_pk = min(1.0, b / total_ms)
        dec_end = min(b + decay_ms, max(b + 20.0, nxt - attack_ms - 5.0), total_ms)
        t_dec = min(1.0, dec_end / total_ms)
        if t_pre > events[-1][0] + 1e-4:
            events.append((t_pre, base, None))
        if t_pk > events[-1][0] + 1e-4:
            events.append((t_pk, peak, decay_e))
        if t_dec > events[-1][0] + 1e-4:
            events.append((t_dec, base, None))
    if events[-1][0] < 0.999:
        events.append((1.0, base, None))

    kfs = []
    for t, v, ease in events:
        if ease:
            kfs.append(f'  <kf t="{t:.5f}" v="{v}" {ease}/>')
        else:
            kfs.append(f'  <kf t="{t:.5f}" v="{v}"/>')

    if prop in ("location", "scale", "rotation", "opacity", "pivot", "skew"):
        xml = f"<{prop}>\n" + "\n".join(kfs) + f"\n</{prop}>"
    else:
        ptype = prop_type or ("vec2" if "," in base else "float")
        xml = f'<property name="{prop}" type="{ptype}">\n' + "\n".join(kfs) + "\n</property>"

    return {
        "property": prop,
        "beatCount": len(valid_beats),
        "keyframeCount": len(events),
        "durSec": dur_sec,
        "xml": xml,
    }


def _svg_color_to_argb(raw: Optional[str], opacity: float = 1.0) -> Optional[str]:
    if not raw:
        return None
    s = raw.strip().lower()
    if s in ("none", "transparent"):
        return None
    named = {
        "white": "#ffffff", "black": "#000000", "red": "#ff0000", "green": "#008000",
        "blue": "#0000ff", "yellow": "#ffff00", "cyan": "#00ffff", "magenta": "#ff00ff",
        "gray": "#808080", "grey": "#808080", "orange": "#ffa500", "purple": "#800080",
    }
    s = named.get(s, s)
    if s.startswith("rgb(") and s.endswith(")"):
        parts = [int(float(x.strip())) for x in s[4:-1].split(",")[:3]]
        a = max(0, min(255, int(round(opacity * 255))))
        return f"#{a:02x}{parts[0]:02x}{parts[1]:02x}{parts[2]:02x}"
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) == 6:
            a = max(0, min(255, int(round(opacity * 255))))
            return f"#{a:02x}{h}"
        if len(h) == 8:
            return f"#{h}"
    return None


def _parse_svg_style(el: ET.Element) -> Dict[str, str]:
    st: Dict[str, str] = {}
    raw = el.attrib.get("style", "")
    for decl in raw.split(";"):
        if ":" in decl:
            k, v = decl.split(":", 1)
            st[k.strip().lower()] = v.strip()
    for k in ("fill", "fill-opacity", "stroke", "stroke-width", "stroke-opacity", "opacity"):
        if k in el.attrib:
            st[k] = el.attrib[k]
    return st


def _shape_el_to_path_d(el: ET.Element, tag: str) -> Optional[str]:
    def f(attr: str, default: float = 0.0) -> float:
        raw = re.sub(r"[^0-9eE.+-]", "", el.attrib.get(attr, ""))
        return float(raw) if raw else default

    if tag == "path":
        return el.attrib.get("d", "").strip() or None
    if tag == "rect":
        x, y, w, h = f("x"), f("y"), f("width"), f("height")
        if w <= 0 or h <= 0:
            return None
        return f"M {x:g} {y:g} L {x+w:g} {y:g} L {x+w:g} {y+h:g} L {x:g} {y+h:g} Z"
    if tag == "circle":
        cx, cy, r = f("cx"), f("cy"), f("r")
        if r <= 0:
            return None
        k = r * 0.5522848
        return (
            f"M {cx:g} {cy-r:g} "
            f"C {cx+k:g} {cy-r:g} {cx+r:g} {cy-k:g} {cx+r:g} {cy:g} "
            f"C {cx+r:g} {cy+k:g} {cx+k:g} {cy+r:g} {cx:g} {cy+r:g} "
            f"C {cx-k:g} {cy+r:g} {cx-r:g} {cy+k:g} {cx-r:g} {cy:g} "
            f"C {cx-r:g} {cy-k:g} {cx-k:g} {cy-r:g} {cx:g} {cy-r:g} Z"
        )
    if tag == "ellipse":
        cx, cy, rx, ry = f("cx"), f("cy"), f("rx"), f("ry")
        if rx <= 0 or ry <= 0:
            return None
        kx, ky = rx * 0.5522848, ry * 0.5522848
        return (
            f"M {cx:g} {cy-ry:g} "
            f"C {cx+kx:g} {cy-ry:g} {cx+rx:g} {cy-ky:g} {cx+rx:g} {cy:g} "
            f"C {cx+rx:g} {cy+ky:g} {cx+kx:g} {cy+ry:g} {cx:g} {cy+ry:g} "
            f"C {cx-kx:g} {cy+ry:g} {cx-rx:g} {cy+ky:g} {cx-rx:g} {cy:g} "
            f"C {cx-rx:g} {cy-ky:g} {cx-kx:g} {cy-ry:g} {cx:g} {cy-ry:g} Z"
        )
    if tag in ("polygon", "polyline"):
        nums = [float(x) for x in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", el.attrib.get("points", ""))]
        if len(nums) < 4:
            return None
        pts = [f"{nums[i]:g} {nums[i+1]:g}" for i in range(0, len(nums) - 1, 2)]
        return f"M {pts[0]} " + " ".join(f"L {p}" for p in pts[1:]) + (" Z" if tag == "polygon" else "")
    if tag == "line":
        x1, y1, x2, y2 = f("x1"), f("y1"), f("x2"), f("y2")
        return f"M {x1:g} {y1:g} L {x2:g} {y2:g}"
    return None


def import_svg_to_xml(
    svg_path: Path,
    out_xml: Optional[Path] = None,
    width: int = 1080,
    height: int = 1080,
    dur_sec: float = 5.0,
    base_id: int = 500,
) -> Dict[str, Any]:
    """Convert an `.svg` vector file into native AbsentMotion `<shape s=".path">` layers (mirrors SvgImport.kt)."""
    root = ET.parse(svg_path).getroot()
    vb = root.attrib.get("viewBox", "")
    vb_nums = [float(x) for x in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)", vb)]
    if len(vb_nums) == 4 and vb_nums[2] > 0 and vb_nums[3] > 0:
        vx, vy, vw, vh = vb_nums
    else:
        vw = float(re.sub(r"[^0-9.]", "", root.attrib.get("width", "")) or width)
        vh = float(re.sub(r"[^0-9.]", "", root.attrib.get("height", "")) or height)
        vx, vy = 0.0, 0.0

    fit_scale = min((width * 0.8) / max(1.0, vw), (height * 0.8) / max(1.0, vh))
    total_ms = int(round(dur_sec * 1000))
    shape_xmls: List[str] = []
    cur_id = base_id

    def walk(el: ET.Element, inherited: Dict[str, str]) -> None:
        nonlocal cur_id
        tag = el.tag.split("}")[-1].lower()
        st = dict(inherited)
        st.update(_parse_svg_style(el))
        if tag in ("path", "rect", "circle", "ellipse", "polygon", "polyline", "line"):
            d = _shape_el_to_path_d(el, tag)
            if d:
                op = float(st.get("opacity", "1") or "1")
                fop = float(st.get("fill-opacity", "1") or "1") * op
                sop = float(st.get("stroke-opacity", "1") or "1") * op
                fill_col = _svg_color_to_argb(st.get("fill", "#000000"), fop)
                stroke_col = _svg_color_to_argb(st.get("stroke"), sop)
                stroke_w = float(re.sub(r"[^0-9.]", "", st.get("stroke-width", "1")) or "1")
                fill_type = "color" if fill_col else "none"
                lbl = el.attrib.get("id", f"{tag}_{cur_id}")
                cur_id += 1
                lines = [
                    f'<shape id="{cur_id}" label="{lbl}" startTime="0" endTime="{total_ms}" fillType="{fill_type}" s=".path">',
                    f'  <transform><location value="{width/2 - (vx + vw/2)*fit_scale:.2f},{height/2 - (vy + vh/2)*fit_scale:.2f},0.0"/>'
                    f'<scale value="{fit_scale:.4f},{fit_scale:.4f}"/></transform>',
                ]
                if fill_col:
                    lines.append(f'  <fillColor value="{fill_col}"/>')
                lines.append(f'  <path d="{d}"/>')
                if stroke_col and stroke_w > 0:
                    lines.append('  <path-stroke direction="centered" end-size="1.0">')
                    lines.append(f'    <color value="{stroke_col}"/>')
                    lines.append(f'    <size value="{stroke_w:.2f}"/>')
                    lines.append('  </path-stroke>')
                lines.append("</shape>")
                shape_xmls.append("\n".join(lines))
        for ch in el:
            walk(ch, st)

    walk(root, {"fill": "#ffffff", "opacity": "1"})
    if not shape_xmls:
        raise RuntimeError(f"No drawable SVG vector elements found in {svg_path}")

    if len(shape_xmls) == 1:
        xml_out = shape_xmls[0]
    else:
        inner = "\n".join("    " + ln for blk in shape_xmls for ln in blk.splitlines())
        xml_out = (
            f'<embedScene id="{base_id}" label="{svg_path.stem}" startTime="0" endTime="{total_ms}">\n'
            f'  <transform><location value="{width/2:.1f},{height/2:.1f},0.0"/></transform>\n'
            f'  <scene width="{width}" height="{height}" fps="30" totalTime="{total_ms}">\n'
            f'{inner}\n'
            f'  </scene>\n'
            f'</embedScene>'
        )

    if out_xml:
        out_xml.parent.mkdir(parents=True, exist_ok=True)
        out_xml.write_text(xml_out + "\n", encoding="utf-8")
    return {"svg": str(svg_path), "shapeCount": len(shape_xmls), "viewBox": [vx, vy, vw, vh], "xml": xml_out}


_FONT_EXTS = {".ttf", ".otf", ".ttc", ".woff", ".woff2"}
_INTERNAL_TEXT_ATTRS = ("_fontPath", "_fontFamily", "_fontIndex")


def _safe_pkg_name(name: str) -> str:
    clean = re.sub(r'[<>:"|?*\x00-\x1f/\\]', "_", name).strip(" .")
    return clean or "media"


def _resolve_font_asset(
    font_attr: str,
    font_path_attr: str,
    media_dir: Optional[Path],
    scene_dir: Path,
) -> Optional[Path]:
    """Find a local TTF/OTF font referenced by `_fontPath` or `font=\"imported?name=...\"`."""
    candidates: List[Path] = []
    raw_names: List[str] = []

    if font_path_attr:
        p = Path(font_path_attr.strip())
        candidates.append(p)
        raw_names.append(p.name)

    if font_attr:
        fa = font_attr.strip()
        if fa.startswith("imported?name="):
            fname = fa[len("imported?name="):].strip()
        elif fa.startswith("imported?"):
            fname = fa.split("=", 1)[-1].strip()
        else:
            fname = fa
        if fname:
            raw_names.append(Path(fname).name)
            candidates.append(Path(fname))

    search_dirs: List[Path] = []
    for d in (
        media_dir,
        (media_dir / "fonts") if media_dir else None,
        scene_dir,
        scene_dir / "assets",
        scene_dir / "assets" / "fonts",
        scene_dir / "fonts",
        Path(__file__).resolve().parent.parent.parent / "AbsentMotion" / "shared" / "assets" / "fonts",
        Path.home() / ".local" / "share" / "fonts",
        Path.home() / ".cache" / "amx" / "fonts",
        Path("/usr/share/fonts"),
    ):
        if d and d.is_dir():
            search_dirs.append(d)

    for c in candidates:
        if c.suffix.lower() == ".otf":
            ttf_sib = c.with_suffix(".ttf")
            if ttf_sib.is_file():
                return ttf_sib
        if c.is_file() and c.suffix.lower() in _FONT_EXTS:
            return c

    # Prefer .ttf sibling when looking up by filename
    expanded_names: List[str] = []
    for name in raw_names:
        if not name:
            continue
        p_n = Path(name)
        if p_n.suffix.lower() == ".otf":
            expanded_names.append(p_n.with_suffix(".ttf").name)
        expanded_names.append(name)

    for name in dict.fromkeys(expanded_names):
        for d in search_dirs:
            direct = d / name
            if direct.is_file() and direct.suffix.lower() in _FONT_EXTS:
                return direct
        # Recursive lookup inside font directories (handles AbsentMotion/shared/assets/fonts/<Family>/<File>.ttf)
        lower_name = name.lower()
        for d in search_dirs:
            if d.name == "fonts" or "fonts" in str(d):
                for found in d.rglob("*"):
                    if found.is_file() and found.name.lower() == lower_name and found.suffix.lower() in _FONT_EXTS:
                        return found
    return None


def pack_amproj(
    scene_path: Path,
    out_amproj: Path,
    media_dir: Optional[Path] = None,
    otf_to_ttf: bool = True,
    target: str = "absentmotion",
    drop_unsupported: bool = False,
) -> Dict[str, Any]:
    """Bundle `scene.xml` + all referenced media & fonts into a portable `.amproj` ZIP archive:
      - `target="absentmotion"` (default): official `absentmotion-package` (`project.xml` +
        `media/` + `fonts/` + `manifest.json`, auto-converting `.otf` to `.ttf`).
      - `target="alightmotion"`: Alight Motion Official `.amproj` (`<name>.xml` translated to
        `com.alightcreative.*` + `manifest.txt` with SHA-1 signatures + bundled media/TTF fonts,
        compatible with both Alight Motion Official and AbsentMotion).
    """
    import hashlib
    import mimetypes

    tgt = target.lower().strip()
    if tgt not in ("absentmotion", "alightmotion"):
        raise ValueError("target must be 'absentmotion' or 'alightmotion'")

    tree = ET.parse(scene_path)
    root = tree.getroot()
    scene_dir = scene_path.parent
    media_entries: Dict[Path, Tuple[str, str]] = {}  # resolved_path -> (zip_entry, safe_name)
    font_entries: Dict[Path, Tuple[str, str, bytes]] = {}  # resolved_path -> (zip_entry, imported_font_uri, raw_bytes)
    uri_rewrites: Dict[str, str] = {}                # old_raw_uri -> new amproj:... uri
    missing_media: List[str] = []
    missing_fonts: List[str] = []
    converted_fonts: List[str] = []
    stripped_attrs: List[str] = []
    am_stats: Optional[Dict[str, Any]] = None

    if tgt == "alightmotion":
        am_stats = export_to_alight_motion_tree(root, drop_unsupported=drop_unsupported)

    def resolve_asset(raw: str) -> Optional[Path]:
        s = raw.strip()
        if not s:
            return None
        if s.startswith("blocked-"):
            s = s[8:]
        if "://" in s:
            s = s.split("://", 1)[1]
        if s.startswith("amproj:"):
            s = s[7:]
        if s.startswith("skin:"):
            s = s[5:]
        cands = [Path(s)]
        if media_dir:
            cands.extend([media_dir / s, media_dir / Path(s).name])
        cands.extend([
            scene_dir / s,
            scene_dir / Path(s).name,
            scene_dir / "assets" / s,
            scene_dir / "assets" / Path(s).name,
        ])
        for c in cands:
            if c.is_file():
                return c
        return None

    def register_media(resolved: Path) -> str:
        key = resolved.resolve()
        if key not in media_entries:
            idx = len(media_entries) + 1
            safe = _safe_pkg_name(resolved.name)
            entry = f"{idx}_{safe}" if tgt == "alightmotion" else f"media/{idx}_{safe}"
            media_entries[key] = (entry, safe)
        entry, _ = media_entries[key]
        return f"amproj:{entry}"

    def register_font(resolved: Path) -> str:
        key = resolved.resolve()
        if key not in font_entries:
            idx = len(font_entries) + 1
            if otf_to_ttf and resolved.suffix.lower() in (".otf", ".woff"):
                with tempfile.TemporaryDirectory(prefix="amx_fconv_") as td:
                    tmp_ttf = Path(td) / f"{resolved.stem}.ttf"
                    try:
                        convert_font_to_ttf(resolved, tmp_ttf)
                        safe = _safe_pkg_name(tmp_ttf.name)
                        raw_bytes = tmp_ttf.read_bytes()
                        converted_fonts.append(f"{resolved.name} -> {safe}")
                    except Exception:
                        safe = _safe_pkg_name(resolved.name)
                        raw_bytes = resolved.read_bytes()
            else:
                safe = _safe_pkg_name(resolved.name)
                raw_bytes = resolved.read_bytes()
            entry = f"fonts/{idx}_{safe}"
            font_uri = f"imported?name={safe}"
            font_entries[key] = (entry, font_uri, raw_bytes)
        _, font_uri, _ = font_entries[key]
        return font_uri

    # 1. Rewrite layer media references and bundle fonts on <text>
    for el in root.iter():
        tag = el.tag

        # Handle <text> fonts & strip Skia runtime-only _fontPath/_fontFamily/_fontIndex
        if tag == "text":
            raw_font = el.attrib.get("font", "").strip()
            raw_fpath = el.attrib.get("_fontPath", "").strip()
            if raw_fpath or raw_font.startswith("imported?"):
                resolved_font = _resolve_font_asset(raw_font, raw_fpath, media_dir, scene_dir)
                if resolved_font:
                    el.attrib["font"] = register_font(resolved_font)
                else:
                    missing_fonts.append(raw_fpath or raw_font)
            for internal_attr in _INTERNAL_TEXT_ATTRS:
                if internal_attr in el.attrib:
                    del el.attrib[internal_attr]
                    stripped_attrs.append(f"text {internal_attr}")

        # Strip noisy no-op <audio> attributes not in Importer.KnownAttributes
        if tag == "audio":
            spd_raw = el.attrib.get("speed", "1.0").strip()
            try:
                spd_val = float(spd_raw) if spd_raw else 1.0
            except ValueError:
                spd_val = 1.0
            if "keepPitch" in el.attrib and abs(spd_val - 1.0) < 1e-4:
                del el.attrib["keepPitch"]
                stripped_attrs.append("audio keepPitch")
            for f_attr in ("fadeIn", "fadeOut"):
                if f_attr in el.attrib:
                    try:
                        if float(el.attrib[f_attr]) == 0.0:
                            del el.attrib[f_attr]
                            stripped_attrs.append(f"audio {f_attr}")
                    except ValueError:
                        pass

        # Collect media attributes by tag context (matches AbsentMotion MediaDeclarationTest)
        attrs_to_check: List[str] = []
        if tag == "shape":
            ft = el.attrib.get("fillType", "").strip()
            if ft in ("media", ""):
                attrs_to_check.extend(["fillImage", "fillVideo"])
        elif tag == "image":
            attrs_to_check.append("fillImage")
        elif tag == "video":
            attrs_to_check.append("fillVideo")
        elif tag in ("audio", "model"):
            attrs_to_check.append("src")
        elif tag == "material":
            attrs_to_check.append("picture")
        elif tag in ("spriteFrame", "stabpath"):
            attrs_to_check.append("uri")

        for attr in attrs_to_check:
            val = el.attrib.get(attr, "").strip()
            if not val:
                continue
            resolved = resolve_asset(val)
            if resolved:
                new_uri = register_media(resolved)
                uri_rewrites[val] = new_uri
                el.attrib[attr] = new_uri
            else:
                missing_media.append(val)

    # 2. Synchronize top-level <media> declarations with rewritten amproj:... URIs (+ SHA-1 sig for Alight Motion Official)
    media_sigs: Dict[Path, Tuple[str, int, str]] = {}
    for resolved_path in media_entries:
        raw_b = resolved_path.read_bytes()
        sig = hashlib.sha1(raw_b).hexdigest().upper()
        mime = mimetypes.guess_type(resolved_path.name)[0] or "application/octet-stream"
        media_sigs[resolved_path] = (sig, len(raw_b), mime)

    declared_uris = set()
    for el in list(root):
        if el.tag == "media":
            old_uri = el.attrib.get("uri", "").strip()
            if old_uri in uri_rewrites:
                new_uri = uri_rewrites[old_uri]
                el.attrib["uri"] = new_uri
                el.attrib.pop("missing", None)
                declared_uris.add(new_uri)
            else:
                resolved = resolve_asset(old_uri)
                if resolved:
                    new_uri = register_media(resolved)
                    el.attrib["uri"] = new_uri
                    el.attrib.pop("missing", None)
                    declared_uris.add(new_uri)

    insert_pos = 0
    for resolved_path, (entry, safe) in media_entries.items():
        amproj_uri = f"amproj:{entry}"
        sig, sz, mime = media_sigs[resolved_path]
        if amproj_uri not in declared_uris:
            attrs = {"uri": amproj_uri, "filename": safe}
            if tgt == "alightmotion":
                attrs.update({"type": mime, "size": str(sz), "sig": sig})
            root.insert(insert_pos, ET.Element("media", attrs))
            insert_pos += 1
            declared_uris.add(amproj_uri)
        elif tgt == "alightmotion":
            for el in root:
                if el.tag == "media" and el.attrib.get("uri") == amproj_uri:
                    el.attrib.setdefault("sig", sig)
                    el.attrib.setdefault("size", str(sz))
                    el.attrib.setdefault("type", mime)

    out_amproj.parent.mkdir(parents=True, exist_ok=True)
    xml_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)

    def _write_entry(zf: zipfile.ZipFile, arcname: str, data: bytes) -> None:
        zi = zipfile.ZipInfo(arcname, date_time=(2026, 1, 1, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_STORED
        zf.writestr(zi, data)

    if tgt == "alightmotion":
        manifest_lines = [
            f"{media_sigs[rp][0]}:{entry}"
            for rp, (entry, _) in media_entries.items()
        ]
        manifest_txt_bytes = ("\n".join(manifest_lines) + ("\n" if manifest_lines else "")).encode("utf-8")
        xml_arcname = f"{_safe_pkg_name(scene_path.stem)}.xml"
        with zipfile.ZipFile(out_amproj, "w", compression=zipfile.ZIP_STORED) as zf:
            _write_entry(zf, xml_arcname, xml_bytes)
            _write_entry(zf, "manifest.txt", manifest_txt_bytes)
            for real_path, (entry, _) in media_entries.items():
                _write_entry(zf, entry, real_path.read_bytes())
            for _, (entry, _, font_bytes) in font_entries.items():
                _write_entry(zf, entry, font_bytes)
        pkg_format = "alightmotion-official"
    else:
        manifest = {
            "format": "absentmotion-package",
            "version": 1,
            "project": "project.xml",
            "media": [
                {"uri": f"amproj:{entry}", "file": safe, "entry": entry}
                for entry, safe in media_entries.values()
            ],
            "fonts": [
                {"font": font_uri, "entry": entry}
                for entry, font_uri, _ in font_entries.values()
            ],
        }
        manifest_bytes = json.dumps(manifest, indent=1, ensure_ascii=False).encode("utf-8")
        with zipfile.ZipFile(out_amproj, "w", compression=zipfile.ZIP_STORED) as zf:
            _write_entry(zf, "project.xml", xml_bytes)
            for real_path, (entry, _) in media_entries.items():
                _write_entry(zf, entry, real_path.read_bytes())
            for _, (entry, _, font_bytes) in font_entries.items():
                _write_entry(zf, entry, font_bytes)
            _write_entry(zf, "manifest.json", manifest_bytes)
        pkg_format = "absentmotion-package"

    res: Dict[str, Any] = {
        "scene": str(scene_path),
        "package": str(out_amproj),
        "format": pkg_format,
        "bundledAssets": sorted(e for e, _ in media_entries.values()),
        "bundledFonts": sorted(f for _, f, _ in font_entries.values()),
        "convertedFonts": sorted(converted_fonts),
        "assetCount": len(media_entries),
        "fontCount": len(font_entries),
        "missingAssets": sorted(set(missing_media)),
        "missingFonts": sorted(set(missing_fonts)),
        "strippedAttributes": sorted(set(stripped_attrs)),
    }
    if am_stats is not None:
        res["alightMotionConversion"] = am_stats
    return res


def unpack_amproj(
    amproj_path: Path,
    out_dir: Path,
) -> Dict[str, Any]:
    """Import/unpack a portable `.amproj` / `.absproj` ZIP (both official
    `absentmotion-package` with `manifest.json` and legacy flat archives)
    into `<out_dir>/scene.xml` + `<out_dir>/assets/` (and `assets/fonts/`).
    """
    src = Path(amproj_path)
    if not src.is_file():
        raise FileNotFoundError(f".amproj file not found: {src}")
    out_dir = Path(out_dir)
    assets_dir = out_dir / "assets"
    fonts_dir = assets_dir / "fonts"
    assets_dir.mkdir(parents=True, exist_ok=True)

    extracted_assets: List[str] = []
    extracted_fonts: Dict[str, Path] = {}  # font_uri ("imported?name=...") or filename -> local Path
    entry_to_local_rel: Dict[str, str] = {}
    manifest: Dict[str, Any] = {}
    xml_out: Optional[Path] = None

    with zipfile.ZipFile(src, "r") as zf:
        names = [i.filename for i in zf.infolist() if not i.is_dir()]
        manifest_name = next((n for n in names if Path(n).name == "manifest.json"), None)
        if manifest_name:
            try:
                manifest = json.loads(zf.read(manifest_name).decode("utf-8"))
            except Exception:
                manifest = {}

        project_entry = manifest.get("project")
        font_entry_map = {
            f.get("entry"): f.get("font")
            for f in manifest.get("fonts", [])
            if isinstance(f, dict) and f.get("entry") and f.get("font")
        }
        media_uri_to_entry = {
            m.get("uri"): m.get("entry")
            for m in manifest.get("media", [])
            if isinstance(m, dict) and m.get("uri") and m.get("entry")
        }

        for info in zf.infolist():
            if info.is_dir():
                continue
            norm = info.filename.replace("\\", "/").lstrip("/")
            fname = Path(norm).name
            if not fname or norm == manifest_name:
                continue
            data = zf.read(info.filename)

            if (project_entry and norm == project_entry) or (
                not project_entry and fname.lower().endswith(".xml") and xml_out is None
            ):
                xml_out = out_dir / "scene.xml"
                xml_out.write_bytes(data)
            elif norm in font_entry_map or norm.startswith("fonts/") or Path(fname).suffix.lower() in _FONT_EXTS:
                fonts_dir.mkdir(parents=True, exist_ok=True)
                target = fonts_dir / fname
                target.write_bytes(data)
                extracted_assets.append(f"fonts/{fname}")
                if norm in font_entry_map:
                    extracted_fonts[font_entry_map[norm]] = target
                extracted_fonts[fname] = target
                extracted_fonts[f"imported?name={fname}"] = target
            else:
                target = assets_dir / fname
                target.write_bytes(data)
                extracted_assets.append(fname)
                entry_to_local_rel[norm] = fname
                entry_to_local_rel[f"amproj:{norm}"] = fname
                entry_to_local_rel[f"amproj:{fname}"] = fname

        for uri, entry in media_uri_to_entry.items():
            if entry in entry_to_local_rel:
                entry_to_local_rel[uri] = entry_to_local_rel[entry]

    if xml_out is None:
        raise RuntimeError(f"No .xml scene found inside {src}")

    # Normalize `amproj:` URIs and resolve bundled fonts to `_fontPath` so headless `amx render` works immediately
    tree = ET.parse(xml_out)
    root = tree.getroot()
    rewritten = 0
    fonts_linked = 0
    for el in root.iter():
        for attr in ("fillImage", "fillVideo", "src", "picture", "uri"):
            val = el.attrib.get(attr, "")
            if not val:
                continue
            if val in entry_to_local_rel:
                el.attrib[attr] = entry_to_local_rel[val]
                rewritten += 1
            elif val.startswith("amproj:"):
                stripped = val[7:]
                el.attrib[attr] = entry_to_local_rel.get(stripped, Path(stripped).name)
                rewritten += 1
        if el.tag == "text":
            f_attr = el.attrib.get("font", "").strip()
            if f_attr in extracted_fonts:
                el.attrib["_fontPath"] = str(extracted_fonts[f_attr].resolve())
                fonts_linked += 1
            elif f_attr.startswith("imported?name="):
                f_name = f_attr[len("imported?name="):]
                if f_name in extracted_fonts:
                    el.attrib["_fontPath"] = str(extracted_fonts[f_name].resolve())
                    fonts_linked += 1

    if hasattr(ET, "indent"):
        ET.indent(root, space="  ")
    tree.write(xml_out, encoding="utf-8", xml_declaration=True)

    return {
        "package": str(src),
        "outDir": str(out_dir),
        "sceneXml": str(xml_out),
        "assetsDir": str(assets_dir),
        "assetCount": len(extracted_assets),
        "assets": sorted(extracted_assets),
        "fontsLinked": fonts_linked,
        "urisRewritten": rewritten,
    }


# ---------------------------------------------------------------------------
# 4. Local High-Precision Image -> SVG (vtracer) & Free Online SVG Search
# ---------------------------------------------------------------------------

def _load_vtracer():
    """Load Rust vtracer 1.0+ from environment, bundled build/py_vendor, or ~/.cache/amx/py_vendor
    (auto-fetching the official cp38-abi3 PyPI wheel on demand without requiring pip).
    """
    import io
    import platform
    import sys
    import urllib.request

    for cand in (
        Path(__file__).resolve().parent.parent / "build" / "py_vendor",
        Path.home() / ".cache" / "amx" / "py_vendor",
    ):
        if (cand / "vtracer").is_dir() and str(cand) not in sys.path:
            sys.path.insert(0, str(cand))
    try:
        import vtracer  # type: ignore
        return vtracer
    except ImportError:
        pass

    # Auto-fetch matching cp38-abi3 wheel from PyPI (no pip required)
    sysname = platform.system().lower()
    mach = platform.machine().lower()
    if sysname == "linux" and mach in ("x86_64", "amd64"):
        tag_need = ("manylinux", "x86_64")
    elif sysname == "linux" and mach in ("aarch64", "arm64"):
        tag_need = ("manylinux", "aarch64")
    elif sysname == "darwin" and mach in ("arm64", "aarch64"):
        tag_need = ("macosx", "arm64")
    elif sysname == "darwin":
        tag_need = ("macosx", "x86_64")
    elif sysname == "windows":
        tag_need = ("win_amd64", ".whl")
    else:
        raise RuntimeError(f"Unsupported platform for automatic vtracer download: {sysname}/{mach}")

    meta_req = urllib.request.Request(
        "https://pypi.org/pypi/vtracer/json",
        headers={"User-Agent": "absentcli/0.1 (https://github.com/kaaelix/absentcli)"},
    )
    meta = json.loads(urllib.request.urlopen(meta_req, timeout=20).read().decode("utf-8"))
    wheel_url = None
    for item in meta.get("urls", []):
        fn = item.get("filename", "")
        if "abi3" in fn and all(t in fn for t in tag_need):
            wheel_url = item.get("url")
            break
    if not wheel_url:
        raise RuntimeError("Could not locate matching vtracer wheel on PyPI; install with `pip install vtracer`.")

    cache_vendor = Path.home() / ".cache" / "amx" / "py_vendor"
    cache_vendor.mkdir(parents=True, exist_ok=True)
    raw = urllib.request.urlopen(wheel_url, timeout=45).read()
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        for info in zf.infolist():
            if info.filename.startswith("vtracer/"):
                zf.extract(info, cache_vendor)
    if str(cache_vendor) not in sys.path:
        sys.path.insert(0, str(cache_vendor))
    import vtracer  # type: ignore
    return vtracer


def image_to_svg(
    in_image: Path,
    out_svg: Path,
    preset: str = "ultra",
    max_colors: Optional[int] = None,
    upscale: Optional[float] = None,
    hierarchical: Optional[str] = None,
    adaptive: bool = False,
    to_xml: Optional[Path] = None,
    width: int = 1080,
    height: int = 1080,
    dur_sec: float = 5.0,
    base_id: int = 500,
) -> Dict[str, Any]:
    """Trace a raster PNG/JPG/WebP image into a high-precision local SVG using Rust vtracer,
    with optional direct conversion to native AbsentMotion `<shape s=\".path\">` XML.
    """
    src = Path(in_image)
    if not src.is_file():
        raise FileNotFoundError(f"Input image not found: {src}")

    vtracer = _load_vtracer()
    p = preset.lower().strip()

    if p == "ultra":
        cfg = vtracer.Config(
            clustering="color-cluster",
            hierarchical=hierarchical or "stacked",
            mode="spline",
            filter_speckle=1,
            color_precision=8,
            layer_difference=8,
            corner_threshold=45,
            length_threshold=3.5,
            max_iterations=16,
            splice_threshold=45,
            path_precision=4,
            max_colors=max_colors,
            optimize=2,
        )
        default_scale = 2.0
    elif p == "clean":
        cfg = vtracer.Config(
            clustering="color-cluster",
            hierarchical=hierarchical or "stacked",
            mode="spline",
            filter_speckle=4,
            color_precision=6,
            layer_difference=16,
            corner_threshold=60,
            length_threshold=4.0,
            max_iterations=10,
            splice_threshold=45,
            path_precision=3,
            max_colors=max_colors if max_colors is not None else 24,
            optimize=2,
        )
        default_scale = 1.5
    elif p == "poster":
        cfg = vtracer.Config.poster()
        cfg.optimize = 2
        if max_colors is not None:
            cfg.max_colors = max_colors
        if hierarchical:
            cfg.hierarchical = hierarchical
        default_scale = 1.0
    elif p == "photo":
        cfg = vtracer.Config.photo()
        cfg.optimize = 2
        if max_colors is not None:
            cfg.max_colors = max_colors
        default_scale = 1.0
    elif p == "binary":
        cfg = vtracer.Config(
            clustering="bw",
            mode="spline",
            filter_speckle=2,
            corner_threshold=45,
            length_threshold=3.5,
            max_iterations=12,
            splice_threshold=45,
            path_precision=3,
            adaptive=adaptive,
            optimize=2,
        )
        default_scale = 2.0
    elif p == "pixel":
        cfg = vtracer.Config(
            clustering="color-cluster",
            hierarchical=hierarchical or "stacked",
            mode="pixel",
            filter_speckle=0,
            color_precision=8,
            layer_difference=8,
            max_colors=max_colors,
            optimize=2,
        )
        default_scale = 1.0
    else:
        raise ValueError(f"Unknown preset '{preset}'. Choose from: ultra, clean, poster, photo, binary, pixel.")

    scale = default_scale if upscale is None else float(upscale)
    out_svg = Path(out_svg)
    out_svg.parent.mkdir(parents=True, exist_ok=True)

    trace_input = src
    tmp_dir: Optional[tempfile.TemporaryDirectory] = None
    orig_w, orig_h = 0, 0
    try:
        if scale > 1.01:
            try:
                from PIL import Image  # type: ignore
                with Image.open(src) as im:
                    orig_w, orig_h = im.size
                    if max(orig_w, orig_h) <= 1600:
                        new_size = (int(round(orig_w * scale)), int(round(orig_h * scale)))
                        resamp = getattr(Image, "Resampling", Image).LANCZOS
                        up = im.convert("RGBA").resize(new_size, resamp)
                        tmp_dir = tempfile.TemporaryDirectory(prefix="amx_vtrace_")
                        trace_input = Path(tmp_dir.name) / "upscaled.png"
                        up.save(trace_input, "PNG")
            except ImportError:
                pass
        vtracer.convert_file(str(trace_input), str(out_svg), config=cfg)
    finally:
        if tmp_dir is not None:
            tmp_dir.cleanup()

    svg_text = out_svg.read_text(encoding="utf-8", errors="replace")
    path_count = len(re.findall(r"<path\b", svg_text))
    res: Dict[str, Any] = {
        "input": str(src),
        "svg": str(out_svg),
        "preset": p,
        "upscaleApplied": scale if trace_input != src else 1.0,
        "pathCount": path_count,
        "bytes": out_svg.stat().st_size,
    }
    if orig_w and orig_h:
        res["sourceSize"] = [orig_w, orig_h]

    if to_xml:
        xml_res = import_svg_to_xml(
            out_svg,
            out_xml=Path(to_xml),
            width=width,
            height=height,
            dur_sec=dur_sec,
            base_id=base_id,
        )
        res["xml"] = str(to_xml)
        res["xmlShapeCount"] = xml_res["shapeCount"]
    return res


def search_free_svgs(
    query: str,
    source: str = "all",
    prefix: str = "",
    limit: int = 12,
) -> Dict[str, Any]:
    """Search 100% free, zero-API-key SVG vector libraries:
      - `svgl`    (https://api.svgl.app): official full-color brand/app icons & wordmarks
      - `iconify` (https://api.iconify.design): 250,000+ clean UI & brand SVGs (Fluent, Lucide, Tabler, MDI, Logos, etc.)
    """
    import urllib.parse
    import urllib.request

    q = query.strip()
    if not q:
        raise ValueError("Search query cannot be empty.")
    src_mode = source.lower().strip()
    if src_mode not in ("all", "svgl", "iconify"):
        raise ValueError("source must be 'all', 'svgl', or 'iconify'.")

    ua = {"User-Agent": "absentcli/0.1 (https://github.com/kaaelix/absentcli)"}
    results: List[Dict[str, Any]] = []
    errors: List[str] = []

    if src_mode in ("all", "svgl") and not prefix:
        try:
            url = f"https://api.svgl.app?search={urllib.parse.quote(q)}"
            data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=12).read().decode("utf-8"))
            if isinstance(data, list):
                for item in data[: max(1, min(limit, 20))]:
                    title = str(item.get("title", "")).strip()
                    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or str(item.get("id", "icon"))
                    route = item.get("route")
                    if isinstance(route, dict):
                        icon_url = route.get("dark") or route.get("light") or next(iter(route.values()), "")
                    else:
                        icon_url = str(route or "")
                    if icon_url:
                        results.append({
                            "id": f"svgl:{slug}",
                            "source": "svgl",
                            "title": title,
                            "category": item.get("category", ""),
                            "url": icon_url,
                        })
                    wm = item.get("wordmark")
                    if isinstance(wm, dict):
                        wm_url = wm.get("dark") or wm.get("light") or ""
                    else:
                        wm_url = str(wm or "")
                    if wm_url:
                        results.append({
                            "id": f"svgl:{slug}:wordmark",
                            "source": "svgl",
                            "title": f"{title} Wordmark",
                            "category": item.get("category", ""),
                            "url": wm_url,
                        })
        except Exception as exc:
            errors.append(f"svgl: {exc}")

    if src_mode in ("all", "iconify"):
        try:
            params = {"query": q, "limit": str(max(1, min(limit, 64)))}
            if prefix.strip():
                params["prefix"] = prefix.strip()
            url = f"https://api.iconify.design/search?{urllib.parse.urlencode(params)}"
            data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=12).read().decode("utf-8"))
            for icon_id in data.get("icons", [])[:limit]:
                if ":" not in icon_id:
                    continue
                pref, name = icon_id.split(":", 1)
                results.append({
                    "id": icon_id,
                    "source": "iconify",
                    "prefix": pref,
                    "name": name,
                    "url": f"https://api.iconify.design/{pref}/{name}.svg?height=256",
                })
        except Exception as exc:
            errors.append(f"iconify: {exc}")

    return {
        "query": q,
        "source": src_mode,
        "prefix": prefix,
        "count": len(results),
        "results": results[: max(limit, 1)],
        "errors": errors,
    }


def download_free_svg(
    svg_id_or_url: str,
    out_svg: Path,
    color: Optional[str] = None,
    height: int = 256,
    to_xml: Optional[Path] = None,
    width: int = 1080,
    canvas_height: int = 1080,
    dur_sec: float = 5.0,
    base_id: int = 500,
) -> Dict[str, Any]:
    """Download a clean vector SVG by `svgl:<slug>`, Iconify `<prefix>:<name>`, or direct URL,
    optionally recoloring `currentColor` and converting straight to AbsentMotion `<shape s=\".path\">` XML.
    """
    import urllib.parse
    import urllib.request

    ua = {"User-Agent": "absentcli/0.1 (https://github.com/kaaelix/absentcli)"}
    ref = svg_id_or_url.strip()
    url = ""

    if ref.startswith("http://") or ref.startswith("https://"):
        url = ref
    elif ref.startswith("svgl:"):
        parts = ref.split(":")
        slug = parts[1] if len(parts) > 1 else ""
        want_wm = len(parts) > 2 and parts[2] == "wordmark"
        hits = search_free_svgs(slug.replace("-", " "), source="svgl", limit=20)["results"]
        match = next((h for h in hits if h["id"] == ref), None)
        if not match:
            match = next((h for h in hits if (":wordmark" in h["id"]) == want_wm), None)
        if not match:
            raise ValueError(f"SVG '{ref}' not found on svgl.app")
        url = match["url"]
    elif ":" in ref:
        pref, name = ref.split(":", 1)
        qparams = {"height": str(max(16, int(height)))}
        if color:
            qparams["color"] = color
        url = f"https://api.iconify.design/{urllib.parse.quote(pref)}/{urllib.parse.quote(name)}.svg?{urllib.parse.urlencode(qparams)}"
    else:
        raise ValueError("Provide an Iconify ID (e.g. 'mdi:spotify', 'fluent:play-24-filled'), 'svgl:<slug>', or direct SVG URL.")

    svg_bytes = urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=20).read()
    svg_text = svg_bytes.decode("utf-8", errors="replace")
    if "<svg" not in svg_text.lower():
        raise RuntimeError(f"Downloaded content from {url} is not a valid SVG.")
    if color and "currentColor" in svg_text:
        svg_text = svg_text.replace("currentColor", color)

    out_svg = Path(out_svg)
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    out_svg.write_text(svg_text, encoding="utf-8")

    res: Dict[str, Any] = {
        "id": ref,
        "url": url,
        "svg": str(out_svg),
        "pathCount": len(re.findall(r"<path\b", svg_text)),
        "bytes": out_svg.stat().st_size,
    }
    if to_xml:
        xml_res = import_svg_to_xml(
            out_svg,
            out_xml=Path(to_xml),
            width=width,
            height=canvas_height,
            dur_sec=dur_sec,
            base_id=base_id,
        )
        res["xml"] = str(to_xml)
        res["xmlShapeCount"] = xml_res["shapeCount"]
    return res


# ---------------------------------------------------------------------------
# 5. Free Online SFX Search & Download (Mixkit + BBC Sound Effects, No API Key)
# ---------------------------------------------------------------------------

def search_free_sfx(
    query: str,
    source: str = "all",
    limit: int = 12,
) -> Dict[str, Any]:
    """Search free, zero-API-key online Sound Effects (SFX) libraries:
      - `mixkit` : Motion graphics SFX (whoosh, riser, impact, click, pop, glitch, transition)
      - `bbc`    : 33,000+ BBC Sound Effects studio library (camera shutter, rain, ambience, foley)
    """
    import html as html_lib
    import urllib.parse
    import urllib.request

    q = query.strip()
    if not q:
        raise ValueError("Search query cannot be empty.")
    src_mode = source.lower().strip()
    if src_mode not in ("all", "mixkit", "bbc"):
        raise ValueError("source must be 'all', 'mixkit', or 'bbc'.")

    ua = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) absentcli/0.1"}
    results: List[Dict[str, Any]] = []
    errors: List[str] = []
    lim = max(1, min(40, int(limit)))

    if src_mode in ("all", "mixkit"):
        try:
            url = f"https://mixkit.co/free-sound-effects/discover/{urllib.parse.quote(q)}/"
            body = urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=12).read().decode("utf-8", errors="replace")
            # Pair each preview MP3 URL with its card title
            card_re = re.compile(
                r'data-audio-player-preview-url-value="(https://assets\.mixkit\.co/active_storage/sfx/(\d+)/\2-preview\.mp3)"'
                r'.*?<h2[^>]*class="item-grid-card__title"[^>]*>(.*?)</h2>',
                re.S,
            )
            seen_ids = set()
            mx_cap = lim if src_mode == "mixkit" else max(4, (lim + 1) // 2)
            for m in card_re.finditer(body):
                mp3_url, sid, raw_title = m.group(1), m.group(2), m.group(3)
                if sid in seen_ids:
                    continue
                seen_ids.add(sid)
                title = html_lib.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
                results.append({
                    "id": f"mixkit:{sid}",
                    "source": "mixkit",
                    "title": title,
                    "url": mp3_url,
                })
                if len(seen_ids) >= mx_cap:
                    break
        except Exception as exc:
            errors.append(f"mixkit: {exc}")

    if src_mode in ("all", "bbc"):
        try:
            bbc_cap = lim if src_mode == "bbc" else max(4, lim - len(results))
            payload = json.dumps({"criteria": {"from": 0, "size": bbc_cap, "query": q}}).encode("utf-8")
            req = urllib.request.Request(
                "https://sound-effects-api.bbcrewind.co.uk/api/sfx/search",
                data=payload,
                headers={**ua, "Content-Type": "application/json", "Origin": "https://sound-effects.bbcrewind.co.uk"},
            )
            data = json.loads(urllib.request.urlopen(req, timeout=12).read().decode("utf-8"))
            for item in data.get("results", [])[:bbc_cap]:
                bid = str(item.get("id", "")).strip()
                if not bid:
                    continue
                dur_ms = item.get("duration")
                dur_s = round(float(dur_ms) / 1000.0, 2) if isinstance(dur_ms, (int, float)) else None
                results.append({
                    "id": f"bbc:{bid}",
                    "source": "bbc",
                    "title": str(item.get("description", "")).strip()[:100],
                    "durationSec": dur_s,
                    "url": f"https://sound-effects-media.bbcrewind.co.uk/mp3/{bid}.mp3",
                })
        except Exception as exc:
            errors.append(f"bbc: {exc}")

    return {
        "query": q,
        "source": src_mode,
        "count": len(results[:lim]),
        "results": results[:lim],
        "errors": errors,
    }


def download_free_sfx(
    sfx_id_or_url: str,
    out_path: Path,
) -> Dict[str, Any]:
    """Download a free online SFX (`mixkit:<id>`, `bbc:<id>`, or direct URL).
    If `out_path` ends with `.wav`, automatically transcodes to clean 48kHz stereo PCM WAV via FFmpeg.
    """
    import urllib.request

    ua = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) absentcli/0.1"}
    ref = sfx_id_or_url.strip()

    if ref.startswith("http://") or ref.startswith("https://"):
        url = ref
    elif ref.startswith("mixkit:"):
        sid = ref.split(":", 1)[1].strip()
        if not sid.isdigit():
            raise ValueError(f"Invalid Mixkit SFX ID '{ref}' (expected e.g. 'mixkit:1489')")
        url = f"https://assets.mixkit.co/active_storage/sfx/{sid}/{sid}-preview.mp3"
    elif ref.startswith("bbc:"):
        bid = ref.split(":", 1)[1].strip()
        if not bid:
            raise ValueError(f"Invalid BBC SFX ID '{ref}' (expected e.g. 'bbc:07076038')")
        url = f"https://sound-effects-media.bbcrewind.co.uk/mp3/{bid}.mp3"
    else:
        raise ValueError("Provide a Mixkit ID ('mixkit:1489'), BBC ID ('bbc:07076038'), or direct audio URL.")

    raw = urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=25).read()
    if len(raw) < 512:
        raise RuntimeError(f"Downloaded audio from {url} is too small ({len(raw)} bytes).")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ext = out_path.suffix.lower()

    if ext == ".wav":
        ffmpeg = require_tool("ffmpeg")
        with tempfile.TemporaryDirectory(prefix="amx_sfx_") as td:
            tmp_mp3 = Path(td) / "dl.mp3"
            tmp_mp3.write_bytes(raw)
            subprocess.run(
                [ffmpeg, "-y", "-i", str(tmp_mp3), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_path)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        fmt = "wav48k"
    else:
        out_path.write_bytes(raw)
        fmt = ext.lstrip(".") or "mp3"

    return {
        "id": ref,
        "url": url,
        "output": str(out_path),
        "format": fmt,
        "bytes": out_path.stat().st_size,
    }


# ---------------------------------------------------------------------------
# 6. Editor-Grade Free Texture, HDRI, and Background Search (No API Key)
#    Sources: Poly Haven (CC0), ambientCG (CC0), Wallhaven (SFW curated art)
# ---------------------------------------------------------------------------

def _load_polyhaven_catalog(kind: str = "textures", refresh: bool = False) -> Dict[str, Any]:
    import time
    import urllib.request

    t_param = "hdris" if kind == "hdri" else ("models" if kind == "model" else "textures")
    cache_dir = Path.home() / ".cache" / "amx"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cfile = cache_dir / f"polyhaven_{t_param}.json"
    if not refresh and cfile.is_file() and (time.time() - cfile.stat().st_mtime) < 86400:
        try:
            return json.loads(cfile.read_text(encoding="utf-8"))
        except Exception:
            pass
    ua = {"User-Agent": "absentcli/0.1 (https://github.com/kaaelix/absentcli)"}
    raw = urllib.request.urlopen(urllib.request.Request(f"https://api.polyhaven.com/assets?t={t_param}", headers=ua), timeout=20).read().decode("utf-8")
    data = json.loads(raw)
    try:
        cfile.write_text(raw, encoding="utf-8")
    except Exception:
        pass
    return data


def search_editor_assets(
    query: str,
    kind: str = "texture",
    source: str = "all",
    limit: int = 12,
) -> Dict[str, Any]:
    """Search editor-grade free textures, overlays, HDRI skies, and curated backgrounds (no API key):
      - `ambientcg` : 2,000+ CC0 studio PBR textures (paper, concrete, grunge, fabric, metal, wood)
      - `polyhaven` : CC0 studio PBR textures & HDRI environments (1K/2K direct JPG/PNG)
      - `wallhaven` : Curated SFW high-resolution backgrounds/wallpapers (sorted by favorites)
    """
    import urllib.parse
    import urllib.request

    q = query.strip()
    if not q:
        raise ValueError("Search query cannot be empty.")
    k_mode = kind.lower().strip()
    if k_mode not in ("texture", "hdri", "wallpaper", "all"):
        raise ValueError("kind must be 'texture', 'hdri', 'wallpaper', or 'all'.")
    s_mode = source.lower().strip()
    if s_mode not in ("all", "ambientcg", "polyhaven", "wallhaven"):
        raise ValueError("source must be 'all', 'ambientcg', 'polyhaven', or 'wallhaven'.")

    ua = {"User-Agent": "absentcli/0.1 (https://github.com/kaaelix/absentcli)"}
    lim = max(1, min(36, int(limit)))
    results: List[Dict[str, Any]] = []
    errors: List[str] = []

    use_acg = (s_mode in ("all", "ambientcg")) and (k_mode in ("texture", "all"))
    use_ph_tex = (s_mode in ("all", "polyhaven")) and (k_mode in ("texture", "all"))
    use_ph_hdri = (s_mode in ("all", "polyhaven")) and (k_mode in ("hdri", "all"))
    use_wh = (s_mode in ("all", "wallhaven")) and (k_mode in ("wallpaper", "all"))
    if s_mode == "wallhaven":
        use_wh = True
    if s_mode == "ambientcg":
        use_acg = True

    active_sources = sum(int(x) for x in (use_acg, use_ph_tex or use_ph_hdri, use_wh))
    per_src = lim if active_sources <= 1 else max(4, (lim + active_sources - 1) // active_sources)

    if use_acg:
        try:
            params = urllib.parse.urlencode({"q": q, "include": "imageData", "limit": str(per_src)})
            url = f"https://ambientcg.com/api/v2/full_json?{params}"
            data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=12).read().decode("utf-8"))
            for item in data.get("foundAssets", [])[:per_src]:
                aid = str(item.get("assetId", "")).strip()
                if not aid:
                    continue
                prev = item.get("previewImage", {}) or {}
                prev_url = prev.get("1024-PNG") or prev.get("512-PNG") or prev.get("1024-JPG-242424") or ""
                results.append({
                    "id": f"ambientcg:{aid}",
                    "source": "ambientcg",
                    "kind": "texture",
                    "license": "CC0",
                    "title": aid,
                    "tags": (item.get("tags") or [])[:8],
                    "previewUrl": prev_url,
                })
        except Exception as exc:
            errors.append(f"ambientcg: {exc}")

    if use_ph_tex or use_ph_hdri:
        tokens = [t for t in re.split(r"\s+", q.lower()) if t]
        for ph_kind in ([("texture" if use_ph_tex else None), ("hdri" if use_ph_hdri else None)]):
            if not ph_kind:
                continue
            try:
                cat = _load_polyhaven_catalog(ph_kind)
                scored: List[Tuple[int, str, Dict[str, Any]]] = []
                for pid, meta in cat.items():
                    if not isinstance(meta, dict):
                        continue
                    hay = " ".join([
                        pid.lower(),
                        str(meta.get("name", "")).lower(),
                        " ".join(str(x).lower() for x in (meta.get("tags") or [])),
                        " ".join(str(x).lower() for x in (meta.get("categories") or [])),
                    ])
                    hits = sum(1 for tk in tokens if tk in hay)
                    if hits > 0:
                        scored.append((hits, pid, meta))
                scored.sort(key=lambda x: (-x[0], -int(x[2].get("download_count", 0)), x[1]))
                for _, pid, meta in scored[:per_src]:
                    results.append({
                        "id": f"polyhaven:{ph_kind}:{pid}",
                        "source": "polyhaven",
                        "kind": ph_kind,
                        "license": "CC0",
                        "title": meta.get("name", pid),
                        "tags": (meta.get("tags") or [])[:8],
                        "previewUrl": f"https://cdn.polyhaven.com/asset_img/thumbs/{pid}.png?width=512",
                    })
            except Exception as exc:
                errors.append(f"polyhaven({ph_kind}): {exc}")

    if use_wh:
        try:
            params = urllib.parse.urlencode({"q": q, "purity": "100", "sorting": "favorites", "page": "1"})
            url = f"https://wallhaven.cc/api/v1/search?{params}"
            data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=12).read().decode("utf-8"))
            for item in data.get("data", [])[:per_src]:
                wid = str(item.get("id", "")).strip()
                if not wid:
                    continue
                results.append({
                    "id": f"wallhaven:{wid}",
                    "source": "wallhaven",
                    "kind": "wallpaper",
                    "license": "SFW-curated",
                    "title": f"{wid} ({item.get('resolution', '')})",
                    "resolution": item.get("resolution", ""),
                    "url": item.get("path", ""),
                })
        except Exception as exc:
            errors.append(f"wallhaven: {exc}")

    return {
        "query": q,
        "kind": k_mode,
        "source": s_mode,
        "count": len(results[:lim]),
        "results": results[:lim],
        "errors": errors,
    }


def download_editor_asset(
    asset_id_or_url: str,
    out_path: Path,
    resolution: str = "1k",
) -> Dict[str, Any]:
    """Download a texture, HDRI, or wallpaper by ID (`ambientcg:<id>`, `polyhaven:texture:<id>`,
    `polyhaven:hdri:<id>`, `wallhaven:<id>`) or direct URL.
    """
    import io
    import urllib.parse
    import urllib.request

    ua = {"User-Agent": "absentcli/0.1 (https://github.com/kaaelix/absentcli)"}
    ref = asset_id_or_url.strip()
    res_key = resolution.lower().strip()
    if res_key not in ("1k", "2k", "4k"):
        res_key = "1k"
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    dl_url = ""

    if ref.startswith("http://") or ref.startswith("https://"):
        dl_url = ref
        raw = urllib.request.urlopen(urllib.request.Request(dl_url, headers=ua), timeout=30).read()
        out_path.write_bytes(raw)
    elif ref.startswith("ambientcg:"):
        aid = ref.split(":", 1)[1].strip()
        # Try extracting the Color diffuse texture from the official 1K/2K JPG zip, fallback to 2048-PNG preview
        zip_res = res_key.upper()
        zip_url = f"https://ambientcg.com/get?file={urllib.parse.quote(aid)}_{zip_res}-JPG.zip"
        extracted = False
        try:
            zraw = urllib.request.urlopen(urllib.request.Request(zip_url, headers=ua), timeout=30).read()
            with zipfile.ZipFile(io.BytesIO(zraw)) as zf:
                color_entry = next(
                    (n for n in zf.namelist() if "_Color." in n or "_Color_" in n or n.lower().endswith((".jpg", ".png"))),
                    None,
                )
                if color_entry:
                    out_path.write_bytes(zf.read(color_entry))
                    dl_url = zip_url
                    extracted = True
        except Exception:
            extracted = False
        if not extracted:
            params = urllib.parse.urlencode({"id": aid, "include": "imageData", "limit": "1"})
            meta = json.loads(urllib.request.urlopen(urllib.request.Request(f"https://ambientcg.com/api/v2/full_json?{params}", headers=ua), timeout=15).read().decode("utf-8"))
            found = meta.get("foundAssets") or []
            if not found:
                raise ValueError(f"ambientCG asset '{aid}' not found.")
            prev = found[0].get("previewImage", {}) or {}
            dl_url = prev.get("2048-PNG") or prev.get("1024-PNG") or prev.get("1024-JPG-242424") or ""
            if not dl_url:
                raise RuntimeError(f"No downloadable image URL found for ambientCG asset '{aid}'.")
            out_path.write_bytes(urllib.request.urlopen(urllib.request.Request(dl_url, headers=ua), timeout=30).read())
    elif ref.startswith("polyhaven:"):
        parts = ref.split(":")
        ph_kind = parts[1] if len(parts) >= 3 else "texture"
        pid = parts[-1].strip()
        files_meta = json.loads(urllib.request.urlopen(urllib.request.Request(f"https://api.polyhaven.com/files/{urllib.parse.quote(pid)}", headers=ua), timeout=15).read().decode("utf-8"))
        if ph_kind == "hdri":
            tm = files_meta.get("tonemapped") or {}
            dl_url = tm.get("url", "")
            if not dl_url:
                hd = (files_meta.get("hdri") or {}).get(res_key) or {}
                for fmt_k in ("jpg", "png", "hdr"):
                    if fmt_k in hd and hd[fmt_k].get("url"):
                        dl_url = hd[fmt_k]["url"]
                        break
        else:
            diff = files_meta.get("Diffuse") or files_meta.get("col") or {}
            r_dict = diff.get(res_key) or diff.get("1k") or diff.get("2k") or next(iter(diff.values()), {})
            for fmt_k in ("jpg", "png"):
                if isinstance(r_dict, dict) and fmt_k in r_dict and r_dict[fmt_k].get("url"):
                    dl_url = r_dict[fmt_k]["url"]
                    break
        if not dl_url:
            raise RuntimeError(f"Could not find downloadable {res_key} texture/HDRI URL for Poly Haven asset '{pid}'.")
        out_path.write_bytes(urllib.request.urlopen(urllib.request.Request(dl_url, headers=ua), timeout=30).read())
    elif ref.startswith("wallhaven:"):
        wid = ref.split(":", 1)[1].strip()
        info = json.loads(urllib.request.urlopen(urllib.request.Request(f"https://wallhaven.cc/api/v1/w/{urllib.parse.quote(wid)}", headers=ua), timeout=15).read().decode("utf-8"))
        dl_url = (info.get("data") or {}).get("path", "")
        if not dl_url:
            raise ValueError(f"Wallhaven ID '{wid}' not found.")
        out_path.write_bytes(urllib.request.urlopen(urllib.request.Request(dl_url, headers=ua), timeout=30).read())
    else:
        raise ValueError("Provide an ID ('ambientcg:Paper006', 'polyhaven:texture:cracked_concrete_wall', 'wallhaven:6oqzgq') or direct URL.")

    return {
        "id": ref,
        "url": dl_url,
        "output": str(out_path),
        "resolution": res_key,
        "bytes": out_path.stat().st_size,
    }
