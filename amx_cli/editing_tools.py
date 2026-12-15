from __future__ import annotations

import json
import math
import subprocess
import tempfile
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .deps import ensure_ai_module
from .media_tools import require_tool


def prep_video_frames(
    video_path: Path,
    media_dir: Path,
    fps: float = 30.0,
    start_sec: Optional[float] = None,
    end_sec: Optional[float] = None,
) -> Dict[str, Any]:
    ffmpeg = require_tool("ffmpeg")
    out_dir = media_dir / f"{video_path.stem}_frames"
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-y"]
    if start_sec is not None:
        cmd.extend(["-ss", f"{start_sec:.3f}"])
    cmd.extend(["-i", str(video_path)])
    if end_sec is not None:
        if start_sec is not None:
            cmd.extend(["-t", f"{max(0.05, end_sec - start_sec):.3f}"])
        else:
            cmd.extend(["-to", f"{end_sec:.3f}"])
    cmd.extend(["-vf", f"fps={fps:g}", str(out_dir / "frame_%06d.png")])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    count = len(list(out_dir.glob("frame_*.png")))
    return {"video": str(video_path), "frameDir": str(out_dir), "fps": fps, "frameCount": count}


def smooth_slowmo(
    in_video: Path,
    out_video: Path,
    speed: float = 0.5,
    fps: float = 60.0,
    crf: int = 17,
) -> Dict[str, Any]:
    """Optical-flow motion-compensated slow-mo / frame interpolation (ffmpeg minterpolate)."""
    ffmpeg = require_tool("ffmpeg")
    if speed <= 0.05 or speed > 8.0:
        raise ValueError("speed must be within (0.05 .. 8.0]")
    out_video.parent.mkdir(parents=True, exist_ok=True)
    pts_factor = 1.0 / speed
    vf = f"setpts={pts_factor:.5f}*PTS,minterpolate=fps={fps:g}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"
    cmd = [
        ffmpeg, "-y", "-i", str(in_video),
        "-vf", vf,
        "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p",
        str(out_video),
    ]
    subprocess.run(cmd, check=True)
    return {"input": str(in_video), "output": str(out_video), "speed": speed, "fps": fps}


def apply_audio_fx(
    in_audio: Path,
    out_audio: Path,
    bass_db: float = 0.0,
    treble_db: float = 0.0,
    lowpass_hz: float = 0.0,
    highpass_hz: float = 0.0,
    speed: float = 1.0,
    pitch_semitones: float = 0.0,
    reverb: float = 0.0,
    echo_ms: float = 0.0,
    vibrato_hz: float = 0.0,
    compressor: bool = False,
    gate: bool = False,
    denoise: bool = False,
    loudnorm: bool = False,
) -> Dict[str, Any]:
    """Audio DSP processing chain via FFmpeg filters (full 12-effect AudioFx rack parity)."""
    ffmpeg = require_tool("ffmpeg")
    out_audio.parent.mkdir(parents=True, exist_ok=True)
    filters: List[str] = []

    if denoise:
        filters.append("afftdn=nf=-25")
    if gate:
        filters.append("agate=threshold=0.00316:attack=5:release=100")
    if highpass_hz > 15.0:
        filters.append(f"highpass=f={min(20000.0, highpass_hz):.1f}")
    if lowpass_hz > 15.0:
        filters.append(f"lowpass=f={min(20000.0, lowpass_hz):.1f}")
    if abs(bass_db) > 0.01:
        filters.append(f"bass=g={bass_db:.2f}:f=110:w=0.6")
    if abs(treble_db) > 0.01:
        filters.append(f"treble=g={treble_db:.2f}:f=4500:w=0.6")
    if abs(pitch_semitones) > 0.01:
        ratio = 2.0 ** (pitch_semitones / 12.0)
        filters.append(f"asetrate=48000*{ratio:.6f},aresample=48000")
        tempo_comp = speed / ratio
        t = tempo_comp
        while t > 2.0:
            filters.append("atempo=2.0")
            t /= 2.0
        while t < 0.5:
            filters.append("atempo=0.5")
            t /= 0.5
        if abs(t - 1.0) > 0.005:
            filters.append(f"atempo={t:.5f}")
    elif abs(speed - 1.0) > 0.005:
        t = speed
        while t > 2.0:
            filters.append("atempo=2.0")
            t /= 2.0
        while t < 0.5:
            filters.append("atempo=0.5")
            t /= 0.5
        if abs(t - 1.0) > 0.005:
            filters.append(f"atempo={t:.5f}")
    if vibrato_hz > 0.1:
        filters.append(f"vibrato=f={min(12.0, vibrato_hz):.2f}:d=0.35")
    if echo_ms > 5.0:
        filters.append(f"aecho=0.8:0.85:{int(round(min(2000.0, echo_ms)))}:0.4")
    if reverb > 0.01:
        r = max(0.05, min(0.9, reverb))
        filters.append(f"aecho=0.8:0.88:45|90:{r:.2f}|{r * 0.6:.2f}")
    if compressor:
        filters.append("acompressor=threshold=0.125:ratio=4:attack=10:release=100:makeup=1.5")
    if loudnorm:
        filters.append("loudnorm=I=-14:TP=-1.5:LRA=11")

    cmd = [ffmpeg, "-y", "-i", str(in_audio), "-vn"]
    if filters:
        cmd.extend(["-af", ",".join(filters)])
    cmd.extend(["-ar", "48000", str(out_audio)])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"input": str(in_audio), "output": str(out_audio), "filters": filters}


def _parse_rgb(hex_color: str) -> Tuple[int, int, int]:
    s = hex_color.strip().lstrip("#")
    if len(s) == 8:
        s = s[2:]
    if len(s) != 6:
        raise ValueError(f"Invalid hex color: {hex_color}")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


def _cutout_video_or_dir(
    in_path: Path,
    out_dir: Path,
    mode: str = "ai",
    color: str = "#00ff00",
    tolerance: float = 42.0,
    feather: float = 16.0,
    invert_key: bool = False,
    ai_model: str = "u2net",
    fps: float = 30.0,
    max_frames: int = 300,
    auto_install: bool = False,
) -> Dict[str, Any]:
    """Batch video/frame-directory rotoscope cutout -> transparent RGBA PNG sequence (`frame_%06d.png`)."""
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="amx_roto_") as td:
        if in_path.is_dir():
            src_frames = sorted(in_path.glob("*.png")) + sorted(in_path.glob("*.jpg"))
            if not src_frames:
                raise FileNotFoundError(f"No PNG/JPG frames found in {in_path}")
        else:
            ffmpeg = require_tool("ffmpeg", auto_install=auto_install)
            tdir = Path(td)
            subprocess.run(
                [ffmpeg, "-y", "-i", str(in_path), "-vf", f"fps={fps:g}", str(tdir / "frame_%06d.png")],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            src_frames = sorted(tdir.glob("frame_*.png"))
            if not src_frames:
                raise RuntimeError(f"No frames extracted from video: {in_path}")

        src_frames = src_frames[:max_frames]

        if mode == "ai":
            py = ensure_ai_module("cutout", auto_install=auto_install)
            worker = (
                "import json, os, sys\n"
                "from pathlib import Path\n"
                "from PIL import Image\n"
                "from rembg import remove, new_session\n"
                "list_json, out_dir, model_name = sys.argv[1], Path(sys.argv[2]), sys.argv[3]\n"
                "files = json.loads(list_json)\n"
                "sess = new_session(model_name)\n"
                "sz = [0, 0]\n"
                "for idx, fp in enumerate(files, 1):\n"
                "    im = Image.open(fp).convert('RGBA')\n"
                "    out = remove(im, session=sess)\n"
                "    sz = [out.width, out.height]\n"
                "    out.save(out_dir / f'frame_{idx:06d}.png')\n"
                "print(json.dumps({'frameCount': len(files), 'size': sz}))\n"
            )
            proc = subprocess.run(
                [py, "-c", worker, json.dumps([str(f) for f in src_frames]), str(out_dir), ai_model],
                check=True,
                stdout=subprocess.PIPE,
                text=True,
            )
            meta = json.loads(proc.stdout.strip().splitlines()[-1])
            return {
                "input": str(in_path),
                "output": str(out_dir),
                "mode": "ai",
                "model": ai_model,
                "videoRotoscope": True,
                "fps": fps,
                "frameCount": meta["frameCount"],
                "size": meta["size"],
            }

        sz = [0, 0]
        for idx, fp in enumerate(src_frames, 1):
            r = cutout_image(
                fp,
                out_dir / f"frame_{idx:06d}.png",
                mode=mode,
                color=color,
                tolerance=tolerance,
                feather=feather,
                invert_key=invert_key,
                ai_model=ai_model,
                auto_install=auto_install,
            )
            sz = r["size"]
        return {
            "input": str(in_path),
            "output": str(out_dir),
            "mode": mode,
            "videoRotoscope": True,
            "fps": fps,
            "frameCount": len(src_frames),
            "size": sz,
        }


def cutout_image(
    in_path: Path,
    out_path: Path,
    mode: str = "chroma",
    color: str = "#00ff00",
    tolerance: float = 42.0,
    feather: float = 16.0,
    invert_key: bool = False,
    ai_model: str = "u2net",
    fps: float = 30.0,
    max_frames: int = 300,
    auto_install: bool = False,
) -> Dict[str, Any]:
    """Remove background to transparent PNG (single image) or RGBA PNG sequence (video / frame directory rotoscope)."""
    if in_path.is_dir() or in_path.suffix.lower() in VIDEO_EXTS:
        return _cutout_video_or_dir(
            in_path,
            out_path,
            mode=mode,
            color=color,
            tolerance=tolerance,
            feather=feather,
            invert_key=invert_key,
            ai_model=ai_model,
            fps=fps,
            max_frames=max_frames,
            auto_install=auto_install,
        )

    if mode == "ai":
        py = ensure_ai_module("cutout", auto_install=auto_install)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        worker = (
            "import json, sys\n"
            "from PIL import Image\n"
            "from rembg import remove, new_session\n"
            "in_p, out_p, model_name = sys.argv[1], sys.argv[2], sys.argv[3]\n"
            "im = Image.open(in_p).convert('RGBA')\n"
            "sess = new_session(model_name)\n"
            "out = remove(im, session=sess)\n"
            "out.save(out_p)\n"
            "print(json.dumps({'size': [out.width, out.height]}))\n"
        )
        proc = subprocess.run(
            [py, "-c", worker, str(in_path), str(out_path), ai_model],
            check=True,
            stdout=subprocess.PIPE,
            text=True,
        )
        meta = json.loads(proc.stdout.strip().splitlines()[-1])
        return {
            "input": str(in_path),
            "output": str(out_path),
            "mode": "ai",
            "model": ai_model,
            "size": meta["size"],
        }

    from PIL import Image

    im = Image.open(in_path).convert("RGBA")
    w, h = im.size
    px = im.load()
    assert px is not None

    if mode == "chroma":
        kr, kg, kb = _parse_rgb(color)
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                dist = math.sqrt((r - kr) ** 2 + (g - kg) ** 2 + (b - kb) ** 2)
                if dist <= tolerance:
                    na = 0
                elif feather > 0 and dist < tolerance + feather:
                    na = int(round(a * ((dist - tolerance) / feather)))
                else:
                    na = a
                if invert_key:
                    na = 255 - na
                px[x, y] = (r, g, b, max(0, min(255, na)))

    elif mode == "luma":
        # Remove dark background (or bright background if invert_key=True)
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                luma = 0.299 * r + 0.587 * g + 0.114 * b
                val = (255.0 - luma) if invert_key else luma
                if val <= tolerance:
                    na = 0
                elif feather > 0 and val < tolerance + feather:
                    na = int(round(a * ((val - tolerance) / feather)))
                else:
                    na = a
                px[x, y] = (r, g, b, max(0, min(255, na)))

    elif mode == "flood":
        # Corner-seeded flood-fill background removal (great for solid/studio backgrounds!)
        corners = [px[0, 0][:3], px[w - 1, 0][:3], px[0, h - 1][:3], px[w - 1, h - 1][:3]]
        kr = sum(c[0] for c in corners) / 4.0
        kg = sum(c[1] for c in corners) / 4.0
        kb = sum(c[2] for c in corners) / 4.0
        visited = bytearray(w * h)
        q: deque[Tuple[int, int]] = deque([(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)])
        tol_sq = tolerance * tolerance
        while q:
            x, y = q.popleft()
            idx = y * w + x
            if visited[idx]:
                continue
            r, g, b, a = px[x, y]
            if (r - kr) ** 2 + (g - kg) ** 2 + (b - kb) ** 2 > tol_sq:
                continue
            visited[idx] = 1
            px[x, y] = (r, g, b, 0)
            if x > 0: q.append((x - 1, y))
            if x + 1 < w: q.append((x + 1, y))
            if y > 0: q.append((x, y - 1))
            if y + 1 < h: q.append((x, y + 1))
    else:
        raise ValueError(f"Unknown cutout mode '{mode}' (expected chroma | luma | flood | ai)")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_path)
    return {"input": str(in_path), "output": str(out_path), "mode": mode, "size": [w, h]}


def transcribe_audio(
    media_path: Path,
    out_json: Optional[Path] = None,
    model: str = "base",
    language: Optional[str] = None,
    fps: float = 30.0,
    auto_install: bool = False,
) -> Dict[str, Any]:
    """AI Speech-to-Text auto-caption via faster-whisper (auto-installable into ~/.cache/amx/venv).
    Outputs Whisper-compatible JSON directly usable by `amx lyrics`.
    """
    py = ensure_ai_module("transcribe", auto_install=auto_install)
    worker = (
        "import json, sys\n"
        "from faster_whisper import WhisperModel\n"
        "media_p, model_name, lang, fps_s = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]\n"
        "fps = float(fps_s)\n"
        "wm = WhisperModel(model_name, device='cpu', compute_type='int8')\n"
        "kw = {'word_timestamps': True, 'vad_filter': True}\n"
        "if lang:\n"
        "    kw['language'] = lang\n"
        "segs_iter, info = wm.transcribe(media_p, **kw)\n"
        "segments = []\n"
        "for s in segs_iter:\n"
        "    st = round(float(s.start), 3)\n"
        "    et = round(float(s.end), 3)\n"
        "    words = []\n"
        "    for w in (s.words or []):\n"
        "        words.append({\n"
        "            'word': w.word.strip(),\n"
        "            'start': round(float(w.start), 3),\n"
        "            'end': round(float(w.end), 3),\n"
        "            'startMs': int(round(float(w.start) * 1000)),\n"
        "            'endMs': int(round(float(w.end) * 1000)),\n"
        "        })\n"
        "    segments.append({\n"
        "        'start': st,\n"
        "        'end': et,\n"
        "        'startMs': int(round(st * 1000)),\n"
        "        'endMs': int(round(et * 1000)),\n"
        "        'startFrame': int(round(st * fps)),\n"
        "        'endFrame': int(round(et * fps)),\n"
        "        'text': s.text.strip(),\n"
        "        'words': words,\n"
        "    })\n"
        "out = {\n"
        "    'source': media_p,\n"
        "    'model': model_name,\n"
        "    'language': getattr(info, 'language', lang or None),\n"
        "    'durationSec': round(float(getattr(info, 'duration', 0.0)), 3),\n"
        "    'fps': fps,\n"
        "    'segmentCount': len(segments),\n"
        "    'segments': segments,\n"
        "}\n"
        "print(json.dumps(out, ensure_ascii=False))\n"
    )
    proc = subprocess.run(
        [py, "-c", worker, str(media_path), model, language or "", f"{fps:g}"],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    if out_json:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        data["savedTo"] = str(out_json)
    return data


def inpaint_media(
    in_path: Path,
    out_path: Path,
    mask_path: Optional[Path] = None,
    rects: Optional[List[Tuple[int, int, int, int]]] = None,
    method: str = "telea",
    radius: int = 5,
    auto_install: bool = False,
) -> Dict[str, Any]:
    """Object/watermark removal & inpainting via OpenCV (`telea` or `ns`) for images AND videos."""
    if not mask_path and not rects:
        raise ValueError("inpaint requires either --mask <mask.png> or --rect x,y,w,h")
    py = ensure_ai_module("inpaint", auto_install=auto_install)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    is_video = in_path.suffix.lower() in VIDEO_EXTS
    worker = (
        "import json, sys\n"
        "import cv2\n"
        "import numpy as np\n"
        "in_p, out_p, mask_p, rects_j, method, rad_s, is_vid_s = sys.argv[1:8]\n"
        "rad = max(1, int(rad_s))\n"
        "flag = cv2.INPAINT_NS if method.lower() == 'ns' else cv2.INPAINT_TELEA\n"
        "rects = json.loads(rects_j)\n"
        "def build_mask(h, w):\n"
        "    if mask_p:\n"
        "        m = cv2.imread(mask_p, cv2.IMREAD_GRAYSCALE)\n"
        "        if m is None:\n"
        "            raise RuntimeError(f'Cannot read mask image: {mask_p}')\n"
        "        if m.shape[0] != h or m.shape[1] != w:\n"
        "            m = cv2.resize(m, (w, h), interpolation=cv2.INTER_NEAREST)\n"
        "        _, m = cv2.threshold(m, 127, 255, cv2.THRESH_BINARY)\n"
        "    else:\n"
        "        m = np.zeros((h, w), dtype=np.uint8)\n"
        "    for x, y, rw, rh in rects:\n"
        "        x0, y0 = max(0, int(x)), max(0, int(y))\n"
        "        x1, y1 = min(w, x0 + max(1, int(rw))), min(h, y0 + max(1, int(rh)))\n"
        "        m[y0:y1, x0:x1] = 255\n"
        "    return m\n"
        "if is_vid_s == '1':\n"
        "    cap = cv2.VideoCapture(in_p)\n"
        "    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0\n"
        "    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))\n"
        "    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))\n"
        "    if w <= 0 or h <= 0:\n"
        "        raise RuntimeError(f'Cannot open video: {in_p}')\n"
        "    m = build_mask(h, w)\n"
        "    fourcc = cv2.VideoWriter_fourcc(*'mp4v')\n"
        "    writer = cv2.VideoWriter(out_p, fourcc, fps, (w, h))\n"
        "    count = 0\n"
        "    while True:\n"
        "        ok, fr = cap.read()\n"
        "        if not ok:\n"
        "            break\n"
        "        writer.write(cv2.inpaint(fr, m, rad, flag))\n"
        "        count += 1\n"
        "    cap.release()\n"
        "    writer.release()\n"
        "    print(json.dumps({'isVideo': True, 'frameCount': count, 'size': [w, h], 'fps': round(fps, 3)}))\n"
        "else:\n"
        "    im = cv2.imread(in_p, cv2.IMREAD_COLOR)\n"
        "    if im is None:\n"
        "        raise RuntimeError(f'Cannot read image: {in_p}')\n"
        "    h, w = im.shape[:2]\n"
        "    m = build_mask(h, w)\n"
        "    res = cv2.inpaint(im, m, rad, flag)\n"
        "    cv2.imwrite(out_p, res)\n"
        "    print(json.dumps({'isVideo': False, 'frameCount': 1, 'size': [w, h]}))\n"
    )
    proc = subprocess.run(
        [
            py, "-c", worker,
            str(in_path), str(out_path),
            str(mask_path) if mask_path else "",
            json.dumps(rects or []),
            method, str(radius), "1" if is_video else "0",
        ],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    meta = json.loads(proc.stdout.strip().splitlines()[-1])
    meta.update({"input": str(in_path), "output": str(out_path), "method": method, "radius": radius})
    return meta


def track_point_2d(
    source_path: Path,
    bbox: Tuple[int, int, int, int],
    fps: float = 30.0,
    search_pad: int = 28,
    stride: int = 2,
    max_frames: int = 300,
) -> Dict[str, Any]:
    """2D template point tracker (pure Pillow SSD patch search) -> JSON + XML <location> keyframes."""
    from PIL import Image

    def load_gray_list(frames: List[Path]) -> Tuple[int, int, List[Tuple[int, int, bytes]]]:
        out = []
        W, H = 0, 0
        for fp in frames[:max_frames]:
            im = Image.open(fp).convert("L")
            W, H = im.size
            out.append((W, H, im.tobytes()))
        return W, H, out

    if source_path.is_dir():
        frame_files = sorted(source_path.glob("*.png")) + sorted(source_path.glob("*.jpg"))
        if not frame_files:
            raise FileNotFoundError(f"No PNG/JPG frames found in {source_path}")
        W, H, grays = load_gray_list(frame_files)
    else:
        ffmpeg = require_tool("ffmpeg")
        with tempfile.TemporaryDirectory(prefix="amx_track_") as td:
            tdir = Path(td)
            subprocess.run(
                [ffmpeg, "-y", "-i", str(source_path), "-vf", f"fps={fps:g}", str(tdir / "f_%05d.png")],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            frame_files = sorted(tdir.glob("f_*.png"))
            if not frame_files:
                raise RuntimeError("No frames decoded from video.")
            W, H, grays = load_gray_list(frame_files)

    bx, by, bw, bh = bbox
    bw = max(8, min(bw, W - 2))
    bh = max(8, min(bh, H - 2))
    cx = max(0, min(bx, W - bw))
    cy = max(0, min(by, H - bh))

    # Extract template sample coordinates (subsampled by stride for speed)
    tpl_pts = [(dx, dy) for dy in range(0, bh, max(1, stride)) for dx in range(0, bw, max(1, stride))]
    first_buf = grays[0][2]
    tpl_vals = [first_buf[(cy + dy) * W + (cx + dx)] for dx, dy in tpl_pts]

    points: List[Dict[str, Any]] = []
    n_frames = len(grays)
    for fi, (_w, _h, buf) in enumerate(grays):
        if fi > 0:
            x0, x1 = max(0, cx - search_pad), min(W - bw, cx + search_pad)
            y0, y1 = max(0, cy - search_pad), min(H - bh, cy + search_pad)
            best_err = 10**18
            best_xy = (cx, cy)
            # Coarse search (step 2)
            for ty in range(y0, y1 + 1, 2):
                for tx in range(x0, x1 + 1, 2):
                    err = 0
                    for (dx, dy), tv in zip(tpl_pts, tpl_vals):
                        d = buf[(ty + dy) * W + (tx + dx)] - tv
                        err += d * d
                        if err >= best_err:
                            break
                    if err < best_err:
                        best_err = err
                        best_xy = (tx, ty)
            # Fine refine (+/- 2px)
            rx0, rx1 = max(0, best_xy[0] - 2), min(W - bw, best_xy[0] + 2)
            ry0, ry1 = max(0, best_xy[1] - 2), min(H - bh, best_xy[1] + 2)
            for ty in range(ry0, ry1 + 1):
                for tx in range(rx0, rx1 + 1):
                    err = 0
                    for (dx, dy), tv in zip(tpl_pts, tpl_vals):
                        d = buf[(ty + dy) * W + (tx + dx)] - tv
                        err += d * d
                        if err >= best_err:
                            break
                    if err < best_err:
                        best_err = err
                        best_xy = (tx, ty)
            cx, cy = best_xy

        t_norm = fi / max(1, n_frames - 1)
        center_x = round(cx + bw / 2.0, 2)
        center_y = round(cy + bh / 2.0, 2)
        points.append({"frame": fi, "t": round(t_norm, 5), "x": center_x, "y": center_y})

    kfs = "\n".join(f'  <kf t="{p["t"]:.5f}" v="{p["x"]:.2f},{p["y"]:.2f},0.0"/>' for p in points)
    xml_snippet = f"<location>\n{kfs}\n</location>"
    return {
        "source": str(source_path),
        "canvas": [W, H],
        "fps": fps,
        "frameCount": n_frames,
        "points": points,
        "xmlLocationSnippet": xml_snippet,
    }


def generate_scene_xml(
    out_path: Path,
    title: str = "AMX Project",
    width: int = 1080,
    height: int = 1080,
    fps: int = 30,
    dur_sec: float = 10.0,
    bg_color: str = "#ff141210",
    camera3d: bool = False,
    null_rig: bool = True,
    beats_ms: Optional[List[float]] = None,
    empty: bool = False,
) -> Path:
    total_ms = int(round(dur_sec * 1000))
    depth_attr = ' depthOrder="true"' if camera3d else ""
    lines = [
        "<?xml version='1.0' encoding='UTF-8' ?>",
        f'<scene title="{title}" width="{width}" height="{height}" exportWidth="{width}" exportHeight="{height}" '
        f'precompose="dynamicResolution" bgcolor="{bg_color}" totalTime="{total_ms}" fps="{fps}"{depth_attr}>',
    ]
    for b in beats_ms or []:
        if 0 <= b <= total_ms:
            lines.append(f'  <bookmark t="{int(round(b))}"/>')

    if not empty:
        if null_rig:
            lines.append(f'  <nullobj id="10" label="Master Rig" startTime="0" endTime="{total_ms}">')
            lines.append(f'    <transform><location value="{width/2:.1f},{height/2:.1f},0.0"/></transform>')
            lines.append("  </nullobj>")

        if camera3d:
            parent_attr = ' parent="10"' if null_rig else ""
            cam_loc = "0.0,0.0,-1250.0" if null_rig else f"{width/2:.1f},{height/2:.1f},-1250.0"
            lines.append(f'  <camera id="20"{parent_attr} label="Camera 3D" startTime="0" endTime="{total_ms}" type="perspective">')
            lines.append('    <fov value="45.0"/>')
            lines.append(f'    <transform><location value="{cam_loc}"/></transform>')
            lines.append("  </camera>")

        parent_attr = ' parent="10"' if null_rig else ""
        main_loc = "0.0,0.0,0.0" if null_rig else f"{width/2:.1f},{height/2:.1f},0.0"
        lines.append(f'  <shape id="100"{parent_attr} label="Main Layer" startTime="0" endTime="{total_ms}" fillType="color" s=".rect">')
        lines.append(f'    <transform><location value="{main_loc}"/></transform>')
        lines.append('    <fillColor value="#ff221d1a"/>')
        lines.append(f'    <property name="size" type="vec2" value="{width/2:.1f},{height/2:.1f}"/>')
        lines.append("  </shape>")
    lines.append("</scene>")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path
