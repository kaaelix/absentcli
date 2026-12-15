from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_BLOCKS = "\u2581\u2582\u2583\u2584\u2585\u2586\u2587\u2588"
_VISUAL_TAGS = {"shape", "text", "embedScene", "model", "drawing"}
_LAYER_TAGS = _VISUAL_TAGS | {"nullobj", "camera", "light", "audio"}


def sparkline(vals: List[float], peak: Optional[float] = None) -> str:
    if not vals:
        return ""
    p = peak if peak is not None else max(vals)
    if p <= 1e-9:
        return _BLOCKS[0] * len(vals)
    return "".join(_BLOCKS[max(0, min(7, int(round(max(0.0, v) / p * 7))))] for v in vals)


def _downsample(vals: List[float], width: int) -> List[float]:
    if len(vals) <= width:
        return list(vals)
    out = []
    for i in range(width):
        a = int(i * len(vals) / width)
        b = max(a + 1, int((i + 1) * len(vals) / width))
        out.append(max(vals[a:b]))
    return out


# ---------------------------------------------------------------------------
# Easing (matches AbsentMotion: easing on destination keyframe kf[i+1])
# ---------------------------------------------------------------------------

def _cubic_bezier(x1: float, y1: float, x2: float, y2: float, t: float) -> float:
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0

    def bx(u: float) -> float:
        return 3 * x1 * u * (1 - u) ** 2 + 3 * x2 * u * u * (1 - u) + u ** 3

    def by(u: float) -> float:
        return 3 * y1 * u * (1 - u) ** 2 + 3 * y2 * u * u * (1 - u) + u ** 3

    def dbx(u: float) -> float:
        return 3 * x1 * (1 - u) ** 2 + 6 * (x2 - x1) * u * (1 - u) + 3 * (1 - x2) * u * u

    u = t
    for _ in range(8):
        err = bx(u) - t
        if abs(err) < 1e-6:
            return by(u)
        d = dbx(u)
        if abs(d) < 1e-6:
            break
        u = min(1.0, max(0.0, u - err / d))
    lo, hi = 0.0, 1.0
    u = t
    for _ in range(40):
        x = bx(u)
        if abs(x - t) < 1e-6:
            break
        if x < t:
            lo = u
        else:
            hi = u
        u = (lo + hi) / 2.0
    return by(u)


def _ease_fn(e: str, unsupported: set):
    words = (e or "").split()
    while words and words[0] in ("reverse", "local"):
        words = words[1:]
    if not words:
        return lambda u: u
    if words[0] == "cubicBezier" and len(words) >= 5:
        try:
            x1, y1, x2, y2 = (float(w) for w in words[1:5])
            return lambda u, a=x1, b=y1, c=x2, d=y2: _cubic_bezier(a, b, c, d, u)
        except ValueError:
            pass
    unsupported.add(words[0])
    return lambda u: u


def _floats(raw: str, n: int, default: List[float]) -> List[float]:
    parts = [p.strip() for p in (raw or "").split(",") if p.strip()]
    out = []
    for i in range(n):
        try:
            out.append(float(parts[i]) if i < len(parts) else default[i])
        except ValueError:
            out.append(default[i])
    return out


class _Channel:
    def __init__(self, el: Optional[ET.Element], n: int, default: List[float], unsupported: set):
        self.static = list(default)
        self.pts: List[Tuple[float, List[float], Any]] = []
        if el is None:
            return
        kfs = el.findall("kf")
        if not kfs:
            if el.attrib.get("value") is not None:
                self.static = _floats(el.attrib["value"], n, default)
            return
        for kf in kfs:
            try:
                t = float(kf.attrib.get("t", "0"))
            except ValueError:
                t = 0.0
            self.pts.append((t, _floats(kf.attrib.get("v", ""), n, default), _ease_fn(kf.attrib.get("e", ""), unsupported)))
        self.pts.sort(key=lambda p: p[0])
        self.n = n

    def at(self, nt: float) -> List[float]:
        if not self.pts:
            return self.static
        if nt <= self.pts[0][0]:
            return self.pts[0][1]
        if nt >= self.pts[-1][0]:
            return self.pts[-1][1]
        for i in range(len(self.pts) - 1):
            t0, v0, _ = self.pts[i]
            t1, v1, ease = self.pts[i + 1]
            if t0 <= nt <= t1:
                u = ease((nt - t0) / max(1e-9, t1 - t0))
                return [v0[j] + (v1[j] - v0[j]) * u for j in range(len(v0))]
        return self.pts[-1][1]

    def keyframe_times(self) -> List[float]:
        return [p[0] for p in self.pts]


class _Layer:
    def __init__(self, el: ET.Element, total_ms: float, unsupported: set):
        self.el = el
        self.id = el.attrib.get("id", "?")
        self.label = el.attrib.get("label", el.tag)
        self.tag = el.tag
        self.st = float(el.attrib.get("startTime", "0"))
        self.et = float(el.attrib.get("endTime", str(total_ms)))
        self.parent = el.attrib.get("parent", "").strip()
        tr = el.find("transform")
        g = (lambda name: tr.find(name) if tr is not None else None)
        self.loc = _Channel(g("location"), 3, [0.0, 0.0, 0.0], unsupported)
        self.scale = _Channel(g("scale"), 2, [1.0, 1.0], unsupported)
        self.rot = _Channel(g("rotation"), 1, [0.0], unsupported)
        self.tilt = _Channel(g("tilt"), 2, [0.0, 0.0], unsupported)
        self.opacity = _Channel(g("opacity"), 1, [1.0], unsupported)
        self.is_adjustment = any(
            ef.attrib.get("id") == "absent.backdrop" and ef.attrib.get("hidden", "false").lower() != "true"
            for ef in el.findall("effect")
        )

    def nt(self, t_ms: float) -> float:
        return max(0.0, min(1.0, (t_ms - self.st) / max(1.0, self.et - self.st)))

    def active(self, t_ms: float) -> bool:
        return self.st <= t_ms < self.et


# ---------------------------------------------------------------------------
# Audio helpers
# ---------------------------------------------------------------------------

def _resolve_audio_from_scene(root: ET.Element, scene_path: Path, media_dir: Optional[Path]) -> Optional[Tuple[Path, float, float, float]]:
    for el in root.iter("audio"):
        if el.attrib.get("hidden", "false").lower() == "true":
            continue
        src = el.attrib.get("src", "").strip()
        if not src:
            continue
        if src.startswith("file://"):
            src = src[7:]
        cands = [Path(src)]
        if media_dir:
            cands += [media_dir / src, media_dir / Path(src).name]
        cands += [scene_path.parent / src, scene_path.parent / Path(src).name]
        for c in cands:
            if c.is_file():
                return (
                    c,
                    float(el.attrib.get("startTime", "0")),
                    float(el.attrib.get("inTime", "0")),
                    float(el.attrib.get("speed", "1") or 1.0),
                )
    return None


def _load_beats(
    root: ET.Element,
    scene_path: Path,
    media_dir: Optional[Path],
    audio: Optional[Path],
    beats_json: Optional[Path],
) -> Tuple[Optional[Dict[str, Any]], str]:
    if beats_json:
        return json.loads(Path(beats_json).read_text(encoding="utf-8")), f"beats-json:{beats_json}"
    offset, in_ms, speed = 0.0, 0.0, 1.0
    src = Path(audio) if audio else None
    if src is None:
        found = _resolve_audio_from_scene(root, scene_path, media_dir)
        if not found:
            return None, "none"
        src, offset, in_ms, speed = found
    from .media_tools import detect_beats

    data = detect_beats(src)
    speed = speed if speed > 0 else 1.0

    def m(t_ms: float) -> float:
        return offset + (t_ms - in_ms) / speed

    data = dict(data)
    data["beatsMs"] = [round(m(t), 1) for t in data.get("beatsMs", [])]
    data["dropsMs"] = [round(m(t), 1) for t in data.get("dropsMs", [])]
    data["energyCurve"] = [[round(m(s * 1000.0) / 1000.0, 3), v] for s, v in data.get("energyCurve", [])]
    if data.get("estimatedBpm"):
        data["estimatedBpm"] = data["estimatedBpm"] * speed
    return data, f"audio:{src}"


# ---------------------------------------------------------------------------
# Main kinematics analysis
# ---------------------------------------------------------------------------

def analyze_motion(
    scene_path: Path,
    media_dir: Optional[Path] = None,
    audio: Optional[Path] = None,
    beats_json: Optional[Path] = None,
    sample_fps: Optional[float] = None,
    use_audio: bool = True,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Compute per-frame screen velocity, cut velocity continuity, hard stops,
    beat alignment, and motion-vs-audio energy. Returns (issues, telemetry)."""
    root = ET.parse(scene_path).getroot()
    W = float(root.attrib.get("width", "1080"))
    H = float(root.attrib.get("height", "1080"))
    fps = float(root.attrib.get("fps", "30")) or 30.0
    total_ms = float(root.attrib.get("totalTime", "5000"))
    diag = math.hypot(W, H)
    radius = 0.25 * diag
    sfps = min(60.0, sample_fps or fps)
    dt = 1000.0 / sfps
    frame_ms = 1000.0 / fps

    unsupported: set = set()
    layers = [
        _Layer(el, total_ms, unsupported)
        for el in list(root)
        if el.tag in _LAYER_TAGS and el.attrib.get("hidden", "false").lower() != "true"
    ]
    by_id = {l.id: l for l in layers}
    visual = [l for l in layers if l.tag in _VISUAL_TAGS and not l.is_adjustment]

    def world(l: _Layer, t: float, depth: int = 0) -> Tuple[float, float, float, float, float, float, float, float, float]:
        nt = l.nt(t)
        x, y, z = l.loc.at(nt)
        sx, sy = l.scale.at(nt)
        r = l.rot.at(nt)[0]
        op = l.opacity.at(nt)[0]
        tp, ty = l.tilt.at(nt)
        p = by_id.get(l.parent)
        if p is not None and depth < 16:
            px, py, pz, psx, psy, pr, pop, ptp, pty = world(p, t, depth + 1)
            return (px + x * psx, py + y * psy, pz + z, psx * sx, psy * sy, pr + r, pop * op, ptp + tp, pty + ty)
        return (x, y, z, sx, sy, r, op, tp, ty)

    n_frames = int(total_ms / dt) + 1
    times = [i * dt for i in range(n_frames)]

    def motion_series(l: _Layer) -> List[Optional[float]]:
        series: List[Optional[float]] = [None] * n_frames
        prev = None
        for i, t in enumerate(times):
            if not l.active(t):
                prev = None
                continue
            cur = world(l, t)
            if prev is not None:
                dx, dy, dz = cur[0] - prev[0], cur[1] - prev[1], cur[2] - prev[2]
                d_scale = (abs(cur[3] - prev[3]) + abs(cur[4] - prev[4])) / 2.0 + abs(dz) / 1250.0
                d_rot = abs(math.radians(cur[5] - prev[5]))
                d_tilt = math.hypot(math.radians(cur[7] - prev[7]), math.radians(cur[8] - prev[8]))
                v_px = (math.hypot(dx, dy) + d_scale * radius + (d_rot + d_tilt) * radius) * sfps
                series[i] = v_px / diag * (1.0 if cur[6] > 0.03 else 0.0)
            prev = cur
        return series

    # Camera motion moves every 3D layer on screen
    cam_v = [0.0] * n_frames
    for cl in (l for l in layers if l.tag == "camera"):
        for i, v in enumerate(motion_series(cl)):
            if v is not None:
                cam_v[i] = max(cam_v[i], v)

    # Per-layer per-frame screen velocity (diag/s)
    vel: Dict[str, List[Optional[float]]] = {}
    peak_info: List[Dict[str, Any]] = []
    for l in visual:
        series = motion_series(l)
        if l.el.attrib.get("threeD", "false").lower() == "true" or l.tag == "model":
            series = [None if v is None else v + cam_v[i] for i, v in enumerate(series)]
        vel[l.id] = series
        vals = [(v, times[i]) for i, v in enumerate(series) if v is not None]
        if vals:
            pv, pt = max(vals, key=lambda x: x[0])
            if pv > 0.05:
                peak_info.append({
                    "layerId": l.id, "label": l.label,
                    "peakDiagPerSec": round(pv, 3), "peakPxPerSec": round(pv * diag),
                    "peakTimeMs": int(round(pt)),
                })

    screen = [max([vel[l.id][i] or 0.0 for l in visual] + [cam_v[i]]) for i in range(n_frames)]

    issues: List[Dict[str, Any]] = []
    seen = set()

    def add(sev: str, code: str, lid: Optional[str], label: str, t: Optional[float], msg: str, fix: str) -> None:
        key = (code, lid, int(t // 500) if (t is not None and code in ("CUT_OFF_BEAT", "VELOCITY_MISMATCH_AT_CUT")) else None)
        if key in seen:
            return
        seen.add(key)
        issues.append({"severity": sev, "code": code, "layerId": lid, "label": label,
                       "timeMs": int(round(t)) if t is not None else None, "message": msg, "fix": fix})

    def idx(t: float) -> int:
        return max(0, min(n_frames - 1, int(round(t / dt))))

    # --- Hard stops inside a layer (high speed to ~zero in one frame) ---
    for l in visual:
        s = vel[l.id]
        for i in range(4, n_frames):
            pre, a, mid, b = s[i - 3], s[i - 2], s[i - 1], s[i]
            if pre is None or a is None or mid is None or b is None:
                continue
            t = times[i]
            if t - l.st < 4 * dt or l.et - t < 2 * dt:
                continue
            # Plateau (or accelerating) speed that collapses within 2 frames; eased stops are already decelerating
            if a > 0.3 and b < 0.1 * a and pre <= a * 1.25:
                add("warn", "HARD_STOP", l.id, l.label, t,
                    f"Layer {l.id} ('{l.label}') drops from {a:.2f} to {b:.2f} diag/s ({a*diag:.0f} to {b*diag:.0f} px/s) within 2 frames at {t:.0f}ms; motion reads as a broken stop.",
                    "Ease into the destination keyframe (for example cubicBezier 0.2 0.0 0.0 1.0) or continue the motion through the cut.")
                break

    # --- Cuts: layer end/start boundaries that coincide ---
    tol = 1.5 * frame_ms
    bounds = sorted({round(l.st) for l in visual if l.st > tol} | {round(l.et) for l in visual if l.et < total_ms - tol})
    clusters: List[float] = []
    for b in bounds:
        if clusters and abs(b - clusters[-1]) <= tol:
            continue
        clusters.append(float(b))

    def avg(series: List[Optional[float]], i0: int, i1: int) -> float:
        vals = [series[i] for i in range(max(0, i0), min(n_frames, i1)) if series[i] is not None]
        return sum(vals) / len(vals) if vals else 0.0

    cuts: List[Dict[str, Any]] = []
    for T in clusters:
        outgoing = [l for l in visual if abs(l.et - T) <= tol]
        incoming = [l for l in visual if abs(l.st - T) <= tol]
        if not outgoing or not incoming:
            continue
        exit_v, exit_l = max(((avg(vel[l.id], idx(l.et) - 3, idx(l.et)), l) for l in outgoing), key=lambda x: x[0])
        entry_v, entry_l = max(((avg(vel[l.id], idx(l.st) + 1, idx(l.st) + 4), l) for l in incoming), key=lambda x: x[0])
        w0, w1 = idx(T - 300), idx(T + 300)
        cut = {
            "timeMs": int(round(T)),
            "outLayer": exit_l.id, "inLayer": entry_l.id,
            "exitDiagPerSec": round(exit_v, 3), "entryDiagPerSec": round(entry_v, 3),
            "exitPxPerSec": round(exit_v * diag), "entryPxPerSec": round(entry_v * diag),
            "graph": sparkline(screen[w0:w1 + 1]),
            "graphWindowMs": [int(round(T - 300)), int(round(T + 300))],
        }
        hi, lo = max(exit_v, entry_v), min(exit_v, entry_v)
        cut["continuity"] = "matched" if hi < 0.6 or lo >= hi / 4.0 else "mismatch"
        if cut["continuity"] == "mismatch":
            add("warn", "VELOCITY_MISMATCH_AT_CUT", f"{exit_l.id}>{entry_l.id}", f"{exit_l.label} > {entry_l.label}", T,
                f"Cut at {T:.0f}ms jumps from exit {exit_v:.2f} diag/s ({exit_v*diag:.0f} px/s) to entry {entry_v:.2f} diag/s ({entry_v*diag:.0f} px/s); the transition will feel broken unless it is an intentional impact hit.",
                "Match speed across the cut: mirror the Keyflow curve (`amx keyflow --mirror`) so exit and entry velocities are within 4x of each other.")
        cuts.append(cut)

    # --- Audio / beat alignment ---
    beats_data, beats_src = (None, "disabled")
    audio_err = None
    if use_audio:
        try:
            beats_data, beats_src = _load_beats(root, scene_path, media_dir, audio, beats_json)
        except Exception as exc:  # audio analysis is optional
            audio_err = str(exc)
            beats_src = "error"

    sync: Dict[str, Any] = {"source": beats_src}
    if audio_err:
        sync["error"] = audio_err
    bin_ms = 250.0
    n_bins = max(1, int(math.ceil(total_ms / bin_ms)))
    motion_bins = []
    for b in range(n_bins):
        seg = screen[idx(b * bin_ms): idx((b + 1) * bin_ms) + 1]
        motion_bins.append(sum(seg) / len(seg) if seg else 0.0)
    for c in cuts:
        b = min(n_bins - 1, int(c["timeMs"] // bin_ms))
        motion_bins[b] = max(motion_bins[b], 1.0)
    # Absolute scale: 1.0 diag/s (or a hard cut) counts as full visual energy
    motion_norm = [min(1.0, v) for v in motion_bins]

    timeline: Dict[str, Any] = {"binMs": int(bin_ms), "motion": sparkline(_downsample(motion_norm, 72), 1.0)}

    if beats_data:
        beats = sorted(float(b) for b in beats_data.get("beatsMs", []) if 0 <= float(b) <= total_ms + 50)
        bpm = float(beats_data.get("estimatedBpm") or 0.0)
        if not bpm and len(beats) >= 3:
            diffs = sorted(b - a for a, b in zip(beats, beats[1:]))
            bpm = 60000.0 / diffs[len(diffs) // 2]
        beat_ms = 60000.0 / bpm if bpm > 0 else 0.0
        sync.update({"bpm": round(bpm, 1), "beatMs": round(beat_ms, 1), "beatsInScene": len(beats)})

        on_beat = 0
        if beats and beat_ms > 0:
            btol = max(40.0, 1.2 * frame_ms)
            for c in cuts:
                T = float(c["timeMs"])
                nb = min(beats, key=lambda b: abs(b - T))
                d = T - nb
                c["nearestBeatMs"] = round(nb, 1)
                c["beatOffsetMs"] = round(d, 1)
                c["beatOffsetFrames"] = round(d / frame_ms, 1)
                if abs(d) <= btol:
                    on_beat += 1
                elif abs(d) <= 0.5 * beat_ms:
                    add("warn", "CUT_OFF_BEAT", None, "cut", T,
                        f"Cut at {T:.0f}ms lands {d:+.0f}ms ({d/frame_ms:+.1f} frames) from beat {nb:.0f}ms.",
                        f"Move the layer boundary to {nb:.0f}ms (or shift by {-d:+.0f}ms) so the cut hits the beat.")
                # transition window duration vs tempo
                i_c = idx(T)
                peak = max(screen[max(0, i_c - 3): i_c + 4] or [0.0])
                if peak > 0.6:
                    thr = 0.25 * peak
                    a = i_c
                    while a > 0 and screen[a - 1] > thr:
                        a -= 1
                    b = i_c
                    while b < n_frames - 1 and screen[b + 1] > thr:
                        b += 1
                    win = (b - a) * dt
                    c["transitionWindowMs"] = int(round(win))
                    if win > 2.0 * beat_ms:
                        add("warn", "TRANSITION_SLOW_FOR_TEMPO", None, "cut", T,
                            f"Transition around {T:.0f}ms moves for {win:.0f}ms ({win/beat_ms:.1f} beats at {bpm:.0f} BPM); it will drag behind the music.",
                            f"Compress the transition to 0.5-1 beat ({beat_ms*0.5:.0f}-{beat_ms:.0f}ms).")
            sync["cutsOnBeat"] = on_beat
            sync["cutsTotal"] = len(cuts)

        energy = beats_data.get("energyCurve") or []
        if energy:
            pts = sorted((float(s) * 1000.0, float(v)) for s, v in energy)

            def audio_at(t: float) -> float:
                if t <= pts[0][0]:
                    return pts[0][1]
                if t >= pts[-1][0]:
                    return pts[-1][1]
                lo, hi = 0, len(pts) - 1
                while hi - lo > 1:
                    mid = (lo + hi) // 2
                    if pts[mid][0] <= t:
                        lo = mid
                    else:
                        hi = mid
                (t0, v0), (t1, v1) = pts[lo], pts[hi]
                return v0 + (v1 - v0) * (t - t0) / max(1e-9, t1 - t0)

            audio_bins = [audio_at((b + 0.5) * bin_ms) for b in range(n_bins)]
            mx, ax = sum(motion_norm) / n_bins, sum(audio_bins) / n_bins
            cov = sum((m - mx) * (a - ax) for m, a in zip(motion_norm, audio_bins))
            sm = math.sqrt(sum((m - mx) ** 2 for m in motion_norm))
            sa = math.sqrt(sum((a - ax) ** 2 for a in audio_bins))
            corr = cov / (sm * sa) if sm > 1e-9 and sa > 1e-9 else 0.0
            sync["motionAudioCorrelation"] = round(corr, 3)
            timeline["audio"] = sparkline(_downsample(audio_bins, 72), 1.0)

            def runs(pred) -> List[Tuple[int, int]]:
                out, start = [], None
                for b in range(n_bins + 1):
                    ok = b < n_bins and pred(b)
                    if ok and start is None:
                        start = b
                    elif not ok and start is not None:
                        out.append((start, b))
                        start = None
                return out

            for a, b in runs(lambda k: audio_bins[k] >= 0.7 and motion_norm[k] < 0.12):
                if (b - a) * bin_ms >= 1000:
                    add("warn", "STATIC_DURING_HIGH_ENERGY", None, "timeline", a * bin_ms,
                        f"Audio is loud from {a*bin_ms:.0f}ms to {b*bin_ms:.0f}ms but the frame barely moves (motion {max(motion_norm[a:b]):.2f} vs audio {min(audio_bins[a:b]):.2f}).",
                        "Add beat-linked scale/position hits (`amx beat-link`) or cuts in this section.")
            for a, b in runs(lambda k: audio_bins[k] <= 0.25 and motion_norm[k] >= 0.75):
                if (b - a) * bin_ms >= 1000:
                    add("warn", "BUSY_DURING_CALM", None, "timeline", a * bin_ms,
                        f"Audio is quiet from {a*bin_ms:.0f}ms to {b*bin_ms:.0f}ms but motion stays intense (motion {min(motion_norm[a:b]):.2f}).",
                        "Slow the motion or hold the frame during the calm section; save big moves for the drop.")

        for d in beats_data.get("dropsMs", []) or []:
            d = float(d)
            if not (0 <= d <= total_ms):
                continue
            has_cut = any(abs(c["timeMs"] - d) <= 120 for c in cuts)
            pk = max(screen[idx(d - 150): idx(d + 150) + 1] or [0.0])
            if not has_cut and pk < 0.5:
                add("warn", "DROP_WITHOUT_HIT", None, "timeline", d,
                    f"Music drop at {d:.0f}ms has no cut or strong motion within 150ms (peak {pk:.2f} diag/s).",
                    f"Place a cut or a punch-in scale hit exactly at {d:.0f}ms.")

    # --- Repetitive motion / camera monotony check (3+ consecutive identical moves) ---
    def _dominant_sig(l: _Layer) -> Optional[str]:
        # Compare net delta across the layer's own animated transform channels
        x0, y0, z0 = l.loc.at(0.0)
        x1, y1, z1 = l.loc.at(1.0)
        sx0, sy0 = l.scale.at(0.0)
        sx1, sy1 = l.scale.at(1.0)
        r0, r1 = l.rot.at(0.0)[0], l.rot.at(1.0)[0]
        p0, yw0 = l.tilt.at(0.0)
        p1, yw1 = l.tilt.at(1.0)
        axes = [
            ("pan-x", (x1 - x0) / max(1.0, W)),
            ("pan-y", (y1 - y0) / max(1.0, H)),
            ("dolly-z", (z1 - z0) / 500.0),
            ("zoom", ((sx1 - sx0) + (sy1 - sy0)) * 0.5 / 0.25),
            ("roll", (r1 - r0) / 15.0),
            ("pitch", (p1 - p0) / 10.0),
            ("yaw", (yw1 - yw0) / 10.0),
        ]
        name, val = max(axes, key=lambda kv: abs(kv[1]))
        if abs(val) < 0.12:
            return None
        return f"{name}:{'+' if val > 0 else '-'}"

    def _check_run(seq_layers: List[_Layer], scope: str) -> None:
        sigs = [(l, _dominant_sig(l)) for l in sorted(seq_layers, key=lambda x: (x.st, x.id))]
        sigs = [(l, s) for l, s in sigs if s is not None]
        if len(sigs) < 3:
            return
        run_start = 0
        for i in range(1, len(sigs) + 1):
            if i == len(sigs) or sigs[i][1] != sigs[run_start][1]:
                run_len = i - run_start
                if run_len >= 3:
                    first_l, last_l = sigs[run_start][0], sigs[i - 1][0]
                    sig = sigs[run_start][1]
                    add(
                        "warn", "REPETITIVE_MOTION", first_l.id, f"{scope} ({sig})", first_l.st,
                        f"{run_len} consecutive {scope} segments repeat the exact same motion ({sig}) from {first_l.st:.0f}ms to {last_l.et:.0f}ms; movement feels monotonous.",
                        "Alternate axes/directions or combine camera moves (e.g. `amx rig --type camera3d --sequence crane-up,whip-right,vertigo,orbit`).",
                    )
                run_start = i

    cam_ancestors: List[_Layer] = []
    seen_cam_ids = set()
    for cl in (l for l in layers if l.tag == "camera"):
        cur_pid = cl.parent
        depth = 0
        while cur_pid and cur_pid in by_id and cur_pid not in seen_cam_ids and depth < 24:
            seen_cam_ids.add(cur_pid)
            anc = by_id[cur_pid]
            cam_ancestors.append(anc)
            cur_pid = anc.parent
            depth += 1
    _check_run(cam_ancestors, "camera")
    _check_run([l for l in visual if l.et - l.st < total_ms * 0.85], "clip")

    if unsupported:
        add("info", "EASING_APPROXIMATED", None, "scene", None,
            f"Easing types {sorted(unsupported)} are approximated as linear in motion telemetry.",
            "Velocity numbers for those segments are estimates; cubicBezier curves are exact.")

    peak_info.sort(key=lambda p: -p["peakDiagPerSec"])
    telemetry = {
        "sampleFps": sfps,
        "units": "diag/s = canvas diagonals per second",
        "canvasDiagPx": round(diag),
        "screenPeakDiagPerSec": round(max(screen) if screen else 0.0, 3),
        "fastestLayers": peak_info[:8],
        "cuts": cuts,
        "timeline": timeline,
        "sync": sync,
    }
    return issues, telemetry
