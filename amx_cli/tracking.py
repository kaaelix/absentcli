from __future__ import annotations

import json
import math
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .deps import ensure_ai_module
from .media_tools import require_tool


def smooth_zero_phase(values: List[float], radius: int = 2) -> List[float]:
    """Zero-phase symmetric Gaussian smoothing (no temporal lag)."""
    n = len(values)
    if radius <= 0 or n <= 2:
        return list(values)
    sigma = max(0.6, radius * 0.55)
    weights = [math.exp(-0.5 * (k / sigma) ** 2) for k in range(-radius, radius + 1)]
    out: List[float] = []
    for i in range(n):
        acc = 0.0
        wsum = 0.0
        for idx, k in enumerate(range(-radius, radius + 1)):
            j = max(0, min(n - 1, i + k))
            w = weights[idx]
            acc += values[j] * w
            wsum += w
        out.append(acc / wsum)
    return out


def solve_homography_3x3(
    src: List[Tuple[float, float]], dst: List[Tuple[float, float]]
) -> List[List[float]]:
    """Solve 8-DOF planar homography H (3x3, H[2][2]=1) mapping 4 src points -> 4 dst points."""
    A: List[List[float]] = []
    b: List[float] = []
    for (x, y), (u, v) in zip(src, dst):
        A.append([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y])
        b.append(u)
        A.append([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y])
        b.append(v)

    n = 8
    aug = [A[i] + [b[i]] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[piv][col]) < 1e-12:
            return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
        aug[col], aug[piv] = aug[piv], aug[col]
        div = aug[col][col]
        for j in range(col, n + 1):
            aug[col][j] /= div
        for r in range(n):
            if r != col and abs(aug[r][col]) > 1e-15:
                f = aug[r][col]
                for j in range(col, n + 1):
                    aug[r][j] -= f * aug[col][j]

    h = [aug[i][n] for i in range(n)] + [1.0]
    return [
        [round(h[0], 6), round(h[1], 6), round(h[2], 6)],
        [round(h[3], 6), round(h[4], 6), round(h[5], 6)],
        [round(h[6], 8), round(h[7], 8), 1.0],
    ]


def _load_grayscale_frames(source_path: Path, fps: float, max_frames: int) -> Tuple[int, int, List[bytes]]:
    from PIL import Image

    def read_list(paths: List[Path]) -> Tuple[int, int, List[bytes]]:
        bufs: List[bytes] = []
        W, H = 0, 0
        for fp in paths[:max_frames]:
            im = Image.open(fp).convert("L")
            W, H = im.size
            bufs.append(im.tobytes())
        return W, H, bufs

    if source_path.is_dir():
        files = sorted(source_path.glob("*.png")) + sorted(source_path.glob("*.jpg"))
        if not files:
            raise FileNotFoundError(f"No PNG/JPG frames found in {source_path}")
        return read_list(files)

    ffmpeg = require_tool("ffmpeg")
    with tempfile.TemporaryDirectory(prefix="amx_trk_") as td:
        tdir = Path(td)
        subprocess.run(
            [ffmpeg, "-y", "-i", str(source_path), "-vf", f"fps={fps:g}", str(tdir / "f_%05d.png")],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        files = sorted(tdir.glob("f_*.png"))
        if not files:
            raise RuntimeError("No frames decoded from video.")
        return read_list(files)


def _track_single_patch(
    W: int,
    H: int,
    grays: List[bytes],
    bbox: Tuple[int, int, int, int],
    search_pad: int,
    stride: int,
) -> List[Tuple[float, float]]:
    bx, by, bw, bh = bbox
    bw = max(8, min(bw, W - 2))
    bh = max(8, min(bh, H - 2))
    cx = max(0, min(bx, W - bw))
    cy = max(0, min(by, H - bh))

    tpl_pts = [(dx, dy) for dy in range(0, bh, max(1, stride)) for dx in range(0, bw, max(1, stride))]
    first_buf = grays[0]
    tpl_vals = [first_buf[(cy + dy) * W + (cx + dx)] for dx, dy in tpl_pts]

    centers: List[Tuple[float, float]] = []
    for fi, buf in enumerate(grays):
        if fi > 0:
            x0, x1 = max(0, cx - search_pad), min(W - bw, cx + search_pad)
            y0, y1 = max(0, cy - search_pad), min(H - bh, cy + search_pad)
            best_err = 10**18
            best_xy = (cx, cy)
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
        centers.append((cx + bw / 2.0, cy + bh / 2.0))
    return centers


def _track_face_opencv(
    source_path: Path,
    fps: float,
    smooth_radius: int,
    lock_on: bool,
    max_frames: int,
    auto_install: bool = False,
) -> Dict[str, Any]:
    """Auto face detection & tracking via OpenCV Haar cascades (zero manual --bbox needed)."""
    py = ensure_ai_module("face", auto_install=auto_install)
    worker = (
        "import glob, json, math, os, sys\n"
        "import cv2\n"
        "src, fps_s, max_f_s = sys.argv[1], sys.argv[2], sys.argv[3]\n"
        "target_fps, max_f = float(fps_s), int(max_f_s)\n"
        "front = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')\n"
        "alt = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_alt2.xml')\n"
        "prof = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_profileface.xml')\n"
        "frames = []\n"
        "W, H = 0, 0\n"
        "if os.path.isdir(src):\n"
        "    files = sorted(glob.glob(os.path.join(src, '*.png')) + glob.glob(os.path.join(src, '*.jpg')))\n"
        "    for fp in files[:max_f]:\n"
        "        im = cv2.imread(fp, cv2.IMREAD_GRAYSCALE)\n"
        "        if im is not None:\n"
        "            H, W = im.shape[:2]\n"
        "            frames.append(im)\n"
        "else:\n"
        "    cap = cv2.VideoCapture(src)\n"
        "    src_fps = cap.get(cv2.CAP_PROP_FPS) or target_fps\n"
        "    step = max(1.0, src_fps / max(1.0, target_fps))\n"
        "    idx = 0.0\n"
        "    fi = 0\n"
        "    while len(frames) < max_f:\n"
        "        ok, fr = cap.read()\n"
        "        if not ok:\n"
        "            break\n"
        "        if fi >= int(round(idx)):\n"
        "            gray = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)\n"
        "            H, W = gray.shape[:2]\n"
        "            frames.append(gray)\n"
        "            idx += step\n"
        "        fi += 1\n"
        "    cap.release()\n"
        "if not frames:\n"
        "    raise RuntimeError('No frames could be read for face tracking.')\n"
        "raw = []\n"
        "prev = None\n"
        "min_sz = max(24, min(W, H) // 16)\n"
        "for gray in frames:\n"
        "    eq = cv2.equalizeHist(gray)\n"
        "    faces = front.detectMultiScale(eq, scaleFactor=1.12, minNeighbors=4, minSize=(min_sz, min_sz))\n"
        "    if len(faces) == 0:\n"
        "        faces = alt.detectMultiScale(eq, scaleFactor=1.12, minNeighbors=4, minSize=(min_sz, min_sz))\n"
        "    if len(faces) == 0:\n"
        "        faces = prof.detectMultiScale(eq, scaleFactor=1.12, minNeighbors=4, minSize=(min_sz, min_sz))\n"
        "    if len(faces) > 0:\n"
        "        if prev is None:\n"
        "            x, y, w, h = max(faces, key=lambda b: int(b[2]) * int(b[3]))\n"
        "        else:\n"
        "            px, py = prev\n"
        "            x, y, w, h = min(faces, key=lambda b: math.hypot((b[0] + b[2]*0.5) - px, (b[1] + b[3]*0.5) - py))\n"
        "        cx, cy, sz = float(x + w * 0.5), float(y + h * 0.5), float(max(w, h))\n"
        "        prev = (cx, cy)\n"
        "        raw.append([cx, cy, sz, True])\n"
        "    else:\n"
        "        raw.append(None)\n"
        "print(json.dumps({'width': W, 'height': H, 'raw': raw}))\n"
    )
    proc = subprocess.run(
        [py, "-c", worker, str(source_path), f"{fps:g}", str(max_frames)],
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    W, H = int(data["width"]), int(data["height"])
    raw = data["raw"]
    n = len(raw)

    # Interpolate any frames where face was briefly missed
    known = [i for i, v in enumerate(raw) if v is not None]
    if not known:
        raise RuntimeError("No face detected in any frame. Try --mode 1p with explicit --bbox x,y,w,h.")

    xs_raw: List[float] = [0.0] * n
    ys_raw: List[float] = [0.0] * n
    sz_raw: List[float] = [0.0] * n
    detected_flags: List[bool] = [v is not None for v in raw]

    for i in range(n):
        if raw[i] is not None:
            xs_raw[i], ys_raw[i], sz_raw[i] = float(raw[i][0]), float(raw[i][1]), float(raw[i][2])
        else:
            prev_k = [k for k in known if k < i]
            next_k = [k for k in known if k > i]
            if prev_k and next_k:
                a, b = prev_k[-1], next_k[0]
                frac = (i - a) / float(b - a)
                xs_raw[i] = raw[a][0] + (raw[b][0] - raw[a][0]) * frac
                ys_raw[i] = raw[a][1] + (raw[b][1] - raw[a][1]) * frac
                sz_raw[i] = raw[a][2] + (raw[b][2] - raw[a][2]) * frac
            elif prev_k:
                a = prev_k[-1]
                xs_raw[i], ys_raw[i], sz_raw[i] = float(raw[a][0]), float(raw[a][1]), float(raw[a][2])
            else:
                b = next_k[0]
                xs_raw[i], ys_raw[i], sz_raw[i] = float(raw[b][0]), float(raw[b][1]), float(raw[b][2])

    xs = smooth_zero_phase(xs_raw, smooth_radius)
    ys = smooth_zero_phase(ys_raw, smooth_radius)
    szs = smooth_zero_phase(sz_raw, smooth_radius)
    base_sz = max(1.0, szs[0])

    points = []
    loc_kfs = []
    sc_kfs = []
    stab_vals: List[str] = []
    for i in range(n):
        t = i / max(1, n - 1)
        x, y = round(xs[i], 2), round(ys[i], 2)
        sc = round(max(0.2, szs[i] / base_sz), 4)
        if lock_on:
            lx, ly = round(W - x, 2), round(H - y, 2)
            dx, dy = round(W / 2.0 - x, 2), round(H / 2.0 - y, 2)
            lsc = round(1.0 / sc, 4)
            points.append({
                "frame": i, "t": round(t, 5), "detected": detected_flags[i],
                "faceX": x, "faceY": y, "faceSize": round(szs[i], 1),
                "lockX": lx, "lockY": ly, "lockScale": lsc, "dx": dx, "dy": dy,
            })
            loc_kfs.append(f'  <kf t="{t:.5f}" v="{lx:.2f},{ly:.2f},0.0"/>')
            sc_kfs.append(f'  <kf t="{t:.5f}" v="{lsc:.4f},{lsc:.4f}"/>')
            stab_vals.extend([f"{t:.5f}", f"{dx:.2f}", f"{dy:.2f}", "0.00"])
        else:
            points.append({
                "frame": i, "t": round(t, 5), "detected": detected_flags[i],
                "x": x, "y": y, "faceSize": round(szs[i], 1), "scale": sc,
            })
            loc_kfs.append(f'  <kf t="{t:.5f}" v="{x:.2f},{y:.2f},0.0"/>')
            sc_kfs.append(f'  <kf t="{t:.5f}" v="{sc:.4f},{sc:.4f}"/>')

    res: Dict[str, Any] = {
        "mode": "face",
        "lockOn": lock_on,
        "smoothRadius": smooth_radius,
        "canvas": [W, H],
        "fps": fps,
        "frameCount": n,
        "detectedFrames": len(known),
        "points": points,
        "xmlLocationSnippet": "<location>\n" + "\n".join(loc_kfs) + "\n</location>",
        "xmlTransformSnippet": (
            "<transform>\n"
            "  <location>\n" + "\n".join("  " + k for k in loc_kfs) + "\n  </location>\n"
            "  <scale>\n" + "\n".join("  " + k for k in sc_kfs) + "\n  </scale>\n"
            "</transform>"
        ),
    }
    if lock_on:
        max_disp = max(max(abs(p["dx"]) for p in points), max(abs(p["dy"]) for p in points), 0.0)
        rec_zoom = round(1.0 + (2.0 * max_disp) / max(1, min(W, H)), 3)
        res["recommendedZoom"] = rec_zoom
        res["xmlStabPathSnippet"] = f'<stabpath path="{",".join(stab_vals)}" zoom="{rec_zoom:.3f}"/>'
    return res


def track_suite(
    source_path: Path,
    mode: str = "1p",
    bbox: Optional[Tuple[int, int, int, int]] = None,
    bbox2: Optional[Tuple[int, int, int, int]] = None,
    corners: Optional[List[Tuple[int, int]]] = None,
    patch_size: int = 24,
    fps: float = 30.0,
    search_pad: int = 28,
    stride: int = 2,
    smooth_radius: int = 2,
    lock_on: bool = False,
    max_frames: int = 300,
    auto_install: bool = False,
) -> Dict[str, Any]:
    if mode == "face":
        return _track_face_opencv(
            source_path,
            fps=fps,
            smooth_radius=smooth_radius,
            lock_on=lock_on,
            max_frames=max_frames,
            auto_install=auto_install,
        )

    W, H, grays = _load_grayscale_frames(source_path, fps, max_frames)
    n = len(grays)

    if mode == "1p":
        if not bbox:
            raise ValueError("1p mode requires --bbox x,y,w,h")
        raw = _track_single_patch(W, H, grays, bbox, search_pad, stride)
        xs = smooth_zero_phase([p[0] for p in raw], smooth_radius)
        ys = smooth_zero_phase([p[1] for p in raw], smooth_radius)

        points = []
        loc_kfs = []
        stab_vals: List[str] = []
        for i in range(n):
            t = i / max(1, n - 1)
            x, y = round(xs[i], 2), round(ys[i], 2)
            if lock_on:
                # Lock subject to canvas center
                lx, ly = round(W - x, 2), round(H - y, 2)
                dx, dy = round(W / 2.0 - x, 2), round(H / 2.0 - y, 2)
                points.append({"frame": i, "t": round(t, 5), "trackX": x, "trackY": y, "lockX": lx, "lockY": ly, "dx": dx, "dy": dy})
                loc_kfs.append(f'  <kf t="{t:.5f}" v="{lx:.2f},{ly:.2f},0.0"/>')
                stab_vals.extend([f"{t:.5f}", f"{dx:.2f}", f"{dy:.2f}", "0.00"])
            else:
                points.append({"frame": i, "t": round(t, 5), "x": x, "y": y})
                loc_kfs.append(f'  <kf t="{t:.5f}" v="{x:.2f},{y:.2f},0.0"/>')

        res: Dict[str, Any] = {
            "mode": "1p",
            "lockOn": lock_on,
            "smoothRadius": smooth_radius,
            "canvas": [W, H],
            "fps": fps,
            "frameCount": n,
            "points": points,
            "xmlLocationSnippet": "<location>\n" + "\n".join(loc_kfs) + "\n</location>",
        }
        if lock_on:
            max_disp = max(max(abs(p["dx"]) for p in points), max(abs(p["dy"]) for p in points), 0.0)
            rec_zoom = round(1.0 + (2.0 * max_disp) / max(1, min(W, H)), 3)
            res["recommendedZoom"] = rec_zoom
            res["xmlStabPathSnippet"] = f'<stabpath path="{",".join(stab_vals)}" zoom="{rec_zoom:.3f}"/>'
        return res

    if mode == "2p":
        if not bbox or not bbox2:
            raise ValueError("2p mode requires both --bbox x1,y1,w1,h1 and --bbox2 x2,y2,w2,h2")
        p1 = _track_single_patch(W, H, grays, bbox, search_pad, stride)
        p2 = _track_single_patch(W, H, grays, bbox2, search_pad, stride)
        x1s = smooth_zero_phase([p[0] for p in p1], smooth_radius)
        y1s = smooth_zero_phase([p[1] for p in p1], smooth_radius)
        x2s = smooth_zero_phase([p[0] for p in p2], smooth_radius)
        y2s = smooth_zero_phase([p[1] for p in p2], smooth_radius)

        d0 = max(1e-3, math.hypot(x2s[0] - x1s[0], y2s[0] - y1s[0]))
        a0 = math.degrees(math.atan2(y2s[0] - y1s[0], x2s[0] - x1s[0]))

        # Unwrap angle deltas so rotation never jumps across +/-180 deg
        raw_angles = []
        prev_ang = a0
        acc_ang = 0.0
        for i in range(n):
            ang = math.degrees(math.atan2(y2s[i] - y1s[i], x2s[i] - x1s[i]))
            diff = ang - prev_ang
            while diff > 180.0:
                diff -= 360.0
            while diff < -180.0:
                diff += 360.0
            acc_ang += diff
            prev_ang = ang
            raw_angles.append(acc_ang)
        rots = smooth_zero_phase(raw_angles, smooth_radius)
        scales = smooth_zero_phase([math.hypot(x2s[i] - x1s[i], y2s[i] - y1s[i]) / d0 for i in range(n)], smooth_radius)

        points = []
        loc_kfs, sc_kfs, rot_kfs = [], [], []
        stab_vals = []
        for i in range(n):
            t = i / max(1, n - 1)
            mx, my = (x1s[i] + x2s[i]) * 0.5, (y1s[i] + y2s[i]) * 0.5
            sc = max(0.05, scales[i])
            rot = rots[i]
            if lock_on:
                lx, ly = round(W - mx, 2), round(H - my, 2)
                lsc = round(1.0 / sc, 4)
                lrot = round(-rot, 2)
                dx, dy = round(W / 2.0 - mx, 2), round(H / 2.0 - my, 2)
                points.append({"frame": i, "t": round(t, 5), "lockX": lx, "lockY": ly, "lockScale": lsc, "lockRot": lrot})
                loc_kfs.append(f'    <kf t="{t:.5f}" v="{lx:.2f},{ly:.2f},0.0"/>')
                sc_kfs.append(f'    <kf t="{t:.5f}" v="{lsc:.4f},{lsc:.4f}"/>')
                rot_kfs.append(f'    <kf t="{t:.5f}" v="{lrot:.2f}"/>')
                stab_vals.extend([f"{t:.5f}", f"{dx:.2f}", f"{dy:.2f}", f"{lrot:.2f}"])
            else:
                points.append({"frame": i, "t": round(t, 5), "x": round(mx, 2), "y": round(my, 2), "scale": round(sc, 4), "rotation": round(rot, 2)})
                loc_kfs.append(f'    <kf t="{t:.5f}" v="{mx:.2f},{my:.2f},0.0"/>')
                sc_kfs.append(f'    <kf t="{t:.5f}" v="{sc:.4f},{sc:.4f}"/>')
                rot_kfs.append(f'    <kf t="{t:.5f}" v="{rot:.2f}"/>')

        xml_transform = (
            "<transform>\n"
            "  <location>\n" + "\n".join(loc_kfs) + "\n  </location>\n"
            "  <scale>\n" + "\n".join(sc_kfs) + "\n  </scale>\n"
            "  <rotation>\n" + "\n".join(rot_kfs) + "\n  </rotation>\n"
            "</transform>"
        )
        res = {
            "mode": "2p",
            "lockOn": lock_on,
            "smoothRadius": smooth_radius,
            "canvas": [W, H],
            "fps": fps,
            "frameCount": n,
            "points": points,
            "xmlTransformSnippet": xml_transform,
        }
        if lock_on:
            res["xmlStabPathSnippet"] = f'<stabpath path="{",".join(stab_vals)}" zoom="1.150"/>'
        return res

    if mode == "4p":
        if not corners or len(corners) != 4:
            raise ValueError("4p planar mode requires --corners x1,y1,x2,y2,x3,y3,x4,y4 (4 corners TL,TR,BR,BL)")
        half = max(6, patch_size // 2)
        tracks = []
        for cx, cy in corners:
            raw = _track_single_patch(W, H, grays, (cx - half, cy - half, patch_size, patch_size), search_pad, stride)
            xs = smooth_zero_phase([p[0] for p in raw], smooth_radius)
            ys = smooth_zero_phase([p[1] for p in raw], smooth_radius)
            tracks.append(list(zip(xs, ys)))

        src_quad = [(0.0, 0.0), (float(W), 0.0), (float(W), float(H)), (0.0, float(H))]
        frames_out = []
        for i in range(n):
            t = i / max(1, n - 1)
            quad = [(round(tracks[c][i][0], 2), round(tracks[c][i][1], 2)) for c in range(4)]
            H_mat = solve_homography_3x3(src_quad, quad)
            frames_out.append({"frame": i, "t": round(t, 5), "corners": quad, "homography3x3": H_mat})
        return {
            "mode": "4p",
            "smoothRadius": smooth_radius,
            "canvas": [W, H],
            "fps": fps,
            "frameCount": n,
            "frames": frames_out,
        }

    raise ValueError(f"Unknown track mode '{mode}' (expected 1p | 2p | 4p | face)")
