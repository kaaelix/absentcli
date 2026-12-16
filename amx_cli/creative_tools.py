"""Procedural studio SFX sync, audio-driven & editorial vector SVG generation, and XML-vs-XML revision diff helpers."""
from __future__ import annotations

import array
import math
import random
import shutil
import struct
import subprocess
import wave
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _strip_argb_to_svg_color(color: str) -> Tuple[str, float]:
    """Convert #AARRGGBB or #RRGGBB into ('#rrggbb', opacity_float)."""
    s = (color or "#ffffffff").strip().lstrip("#")
    if len(s) == 8:
        aa = int(s[0:2], 16) / 255.0
        return f"#{s[2:].lower()}", round(aa, 4)
    if len(s) == 3:
        return "#" + "".join(c * 2 for c in s.lower()), 1.0
    if len(s) == 6:
        return f"#{s.lower()}", 1.0
    return "#ffffff", 1.0


# ---------------------------------------------------------------------------
# 1. Clean Offline Studio Transition SFX Synthesizer & Auto-SFX Scene Sync
# ---------------------------------------------------------------------------

SFX_STYLES = ("auto", "whoosh", "sub_hit", "shutter_tick")


def synthesize_studio_sfx_wav(out_wav: Path, style: str = "whoosh", sample_rate: int = 44100) -> Dict[str, Any]:
    """Synthesize a clean, clip-free 16-bit mono transition SFX WAV using pure Python stdlib."""
    st = style.strip().lower()
    if st not in ("whoosh", "sub_hit", "shutter_tick"):
        raise ValueError(f"Unknown SFX synthesis style '{style}'. Use whoosh, sub_hit, or shutter_tick.")

    rng = random.Random(4207)
    samples: List[int] = []

    if st == "whoosh":
        dur_s = 0.36
        n = int(round(dur_s * sample_rate))
        lp1 = 0.0
        lp2 = 0.0
        phase = 0.0
        for i in range(n):
            u = i / max(1, n - 1)
            # Asymmetric smooth bell peaking at u=0.42 (lead-in into cut)
            env = math.sin(math.pi * (u ** 0.82)) ** 2.2
            # Swept resonant lowpass cutoff + soft airy tonal body
            cutoff = 0.035 + 0.24 * (math.sin(math.pi * u) ** 1.6)
            white = rng.uniform(-1.0, 1.0)
            lp1 += cutoff * (white - lp1)
            lp2 += cutoff * (lp1 - lp2)
            band = lp1 - lp2 * 0.65
            freq = 135.0 + 290.0 * (math.sin(math.pi * u) ** 1.4)
            phase += 2.0 * math.pi * freq / sample_rate
            sig = (band * 1.45 + 0.24 * math.sin(phase)) * env * 0.78
            samples.append(max(-32760, min(32760, int(round(sig * 32767.0)))))
        peak_offset_ms = int(round(dur_s * 0.42 * 1000.0))
    elif st == "sub_hit":
        dur_s = 0.54
        n = int(round(dur_s * sample_rate))
        phase = 0.0
        lp = 0.0
        for i in range(n):
            u = i / max(1, n - 1)
            t = i / sample_rate
            # Fast 6ms attack, clean exponential decay
            atk = min(1.0, t / 0.006)
            dec = math.exp(-5.4 * u)
            freq = 40.0 + 88.0 * math.exp(-13.0 * u)
            phase += 2.0 * math.pi * freq / sample_rate
            transient = (rng.uniform(-1.0, 1.0) * math.exp(-75.0 * u)) * 0.28
            lp += 0.25 * (transient - lp)
            body = math.sin(phase) + 0.22 * math.sin(2.0 * phase) * math.exp(-9.0 * u)
            sig = math.tanh((body * 0.85 + lp) * atk * dec * 1.15) * 0.84
            samples.append(max(-32760, min(32760, int(round(sig * 32767.0)))))
        peak_offset_ms = 8
    else:  # shutter_tick
        dur_s = 0.11
        n = int(round(dur_s * sample_rate))
        lp = 0.0
        for i in range(n):
            t = i / sample_rate
            # Crisp double mechanical shutter click (0ms and 34ms)
            c1 = math.exp(-t / 0.0045) if t >= 0.0 else 0.0
            c2 = 0.62 * math.exp(-(t - 0.034) / 0.0038) if t >= 0.034 else 0.0
            noise = rng.uniform(-1.0, 1.0)
            lp += 0.48 * (noise - lp)
            hi = noise - lp
            tone = math.sin(2.0 * math.pi * 1650.0 * t) * 0.35 + math.sin(2.0 * math.pi * 620.0 * t) * 0.25
            sig = (hi * 0.75 + tone) * (c1 + c2) * 0.82
            samples.append(max(-32760, min(32760, int(round(sig * 32767.0)))))
        peak_offset_ms = 4

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    pcm = struct.pack(f"<{len(samples)}h", *samples)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)
    return {
        "style": st,
        "path": str(out_wav),
        "durationMs": int(round(len(samples) * 1000.0 / sample_rate)),
        "peakOffsetMs": peak_offset_ms,
    }


def collect_focal_transition_times_ms(
    root: ET.Element,
    scene_path: Path,
    media_dir: Optional[Path] = None,
    audio_path: Optional[Path] = None,
    max_hits: int = 4,
    min_gap_ms: int = 1200,
) -> List[Tuple[int, str]]:
    """Select the top 1..max_hits focal transition timestamps (ms, reason) without spamming every beat."""
    total_ms = int(float(root.attrib.get("totalTime", "5000")))
    candidates: List[Tuple[float, int, str]] = []  # (score, time_ms, kind)

    # 1. Visual clip cut boundaries + animated transition peaks
    layer_tags = {"shape", "text", "embedScene", "model"}
    cut_counts: Dict[int, int] = {}
    for ch in list(root):
        if ch.tag not in layer_tags or ch.attrib.get("hidden", "false").lower() == "true":
            continue
        if any(ef.attrib.get("id") == "absent.backdrop" for ef in ch.findall("effect")):
            continue
        st = int(round(float(ch.attrib.get("startTime", "0"))))
        if 180 <= st <= total_ms - 180:
            bucket = int(round(st / 40.0) * 40)
            cut_counts[bucket] = cut_counts.get(bucket, 0) + (2 if ch.attrib.get("fillType") == "media" else 1)
    for t_b, cnt in cut_counts.items():
        candidates.append((1.0 + 0.45 * cnt, t_b, "cut"))

    # 2. Motion kinematics cut velocity peaks
    try:
        from .kinematics import analyze_motion

        _, mrep = analyze_motion(scene_path, media_dir=media_dir, audio=audio_path, use_audio=bool(audio_path))
        for cut in (mrep or {}).get("cuts", []):
            ct = int(round(float(cut.get("timeMs", 0))))
            vel = float(cut.get("incomingPxPerSec", 0.0)) + float(cut.get("outgoingPxPerSec", 0.0))
            if 180 <= ct <= total_ms - 180 and vel > 150.0:
                candidates.append((2.0 + min(4.0, vel / 900.0), ct, "velocity_cut"))
        for dm in (mrep or {}).get("dropsMs", []) or []:
            dt = int(round(float(dm)))
            if 180 <= dt <= total_ms - 180:
                candidates.append((5.5, dt, "drop"))
    except Exception:
        pass

    # 3. Direct audio drop detection if audio_path was passed and drops not yet added
    if audio_path and audio_path.is_file() and not any(k == "drop" for _, _, k in candidates):
        try:
            from .media_tools import detect_beats

            brep = detect_beats(audio_path)
            for dm in brep.get("dropsMs", []) or []:
                dt = int(round(float(dm)))
                if 180 <= dt <= total_ms - 180:
                    candidates.append((5.5, dt, "drop"))
        except Exception:
            pass

    if not candidates:
        mid = max(200, total_ms // 2)
        return [(mid, "cut")]

    candidates.sort(key=lambda x: (-x[0], x[1]))
    chosen: List[Tuple[int, str]] = []
    for _, t_ms, kind in candidates:
        if any(abs(t_ms - prev_t) < min_gap_ms for prev_t, _ in chosen):
            continue
        chosen.append((t_ms, kind))
        if len(chosen) >= max(1, int(max_hits)):
            break
    chosen.sort(key=lambda x: x[0])
    return chosen


def sync_sfx_on_root(
    root: ET.Element,
    scene_path: Path,
    media_dir: Optional[Path] = None,
    sfx_file: Optional[Path] = None,
    audio_path: Optional[Path] = None,
    style: str = "auto",
    gain: float = 0.22,
    max_hits: int = 4,
    min_gap_ms: int = 1200,
    timestamps_ms: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """Insert restrained, beat/cut-aligned <audio> transition SFX layers onto an in-memory XML root."""
    st_mode = (style or "auto").strip().lower()
    if st_mode not in SFX_STYLES:
        raise ValueError(f"Unknown SFX style '{style}'. Available: {', '.join(SFX_STYLES)}")

    total_ms = int(float(root.attrib.get("totalTime", "5000")))
    assets_dir = media_dir if media_dir is not None else (scene_path.parent / "assets")
    assets_dir.mkdir(parents=True, exist_ok=True)

    if timestamps_ms:
        hits = [(int(t), "manual") for t in sorted(int(x) for x in timestamps_ms if 0 <= int(x) < total_ms)]
    else:
        hits = collect_focal_transition_times_ms(
            root,
            scene_path,
            media_dir=media_dir,
            audio_path=audio_path,
            max_hits=max_hits,
            min_gap_ms=min_gap_ms,
        )

    used_ids = {int(el.attrib["id"]) for el in root.iter() if el.attrib.get("id", "").isdigit()}
    next_id = max(used_ids, default=900) + 1
    synth_cache: Dict[str, Dict[str, Any]] = {}
    added: List[Dict[str, Any]] = []

    custom_src_val: Optional[str] = None
    custom_dur_ms = 420
    if sfx_file is not None:
        sf = Path(sfx_file)
        if not sf.is_file():
            raise FileNotFoundError(f"SFX file not found: {sf}")
        dst = assets_dir / sf.name
        if sf.resolve() != dst.resolve():
            shutil.copy2(sf, dst)
        custom_src_val = dst.name if media_dir is not None else str(dst)
        try:
            from .media_tools import probe_media

            pr = probe_media(dst)
            if pr.get("durationSec"):
                custom_dur_ms = max(80, min(2500, int(round(float(pr["durationSec"]) * 1000.0))))
        except Exception:
            pass

    g_str = f"{max(0.01, min(1.5, float(gain))):.4f}".rstrip("0").rstrip(".") or "0.22"

    for idx, (hit_ms, reason) in enumerate(hits):
        if custom_src_val is not None:
            src_ref = custom_src_val
            dur_ms = custom_dur_ms
            lead_ms = min(80, dur_ms // 4)
            chosen_style = "custom"
        else:
            if st_mode == "auto":
                if reason == "drop" or (idx == 0 and len(hits) >= 2 and reason == "velocity_cut"):
                    chosen_style = "sub_hit"
                elif idx % 3 == 2:
                    chosen_style = "shutter_tick"
                else:
                    chosen_style = "whoosh"
            else:
                chosen_style = st_mode
            if chosen_style not in synth_cache:
                wav_p = assets_dir / f"amx_sfx_{chosen_style}.wav"
                synth_cache[chosen_style] = synthesize_studio_sfx_wav(wav_p, style=chosen_style)
            info = synth_cache[chosen_style]
            src_ref = Path(info["path"]).name if media_dir is not None else info["path"]
            dur_ms = int(info["durationMs"])
            lead_ms = int(info["peakOffsetMs"])

        st_ms = max(0, hit_ms - lead_ms)
        et_ms = min(total_ms, st_ms + dur_ms)
        if et_ms <= st_ms + 20:
            continue

        lid = next_id
        next_id += 1
        el = ET.Element(
            "audio",
            {
                "id": str(lid),
                "label": f"SFX {chosen_style} @{hit_ms}ms",
                "startTime": str(st_ms),
                "endTime": str(et_ms),
                "src": src_ref,
                "fadeIn": "12",
                "fadeOut": str(min(90, max(20, (et_ms - st_ms) // 3))),
            },
        )
        ET.SubElement(el, "gain", {"value": g_str})
        root.append(el)
        added.append(
            {
                "layerId": lid,
                "hitMs": hit_ms,
                "startMs": st_ms,
                "endMs": et_ms,
                "reason": reason,
                "style": chosen_style,
                "src": src_ref,
                "gain": float(g_str),
            }
        )

    return {
        "addedCount": len(added),
        "gain": float(g_str),
        "assetsDir": str(assets_dir),
        "hits": added,
    }


def sync_scene_sfx(
    scene_path: Path,
    out_path: Optional[Path] = None,
    media_dir: Optional[Path] = None,
    sfx_file: Optional[Path] = None,
    audio_path: Optional[Path] = None,
    style: str = "auto",
    gain: float = 0.22,
    max_hits: int = 4,
    min_gap_ms: int = 1200,
    timestamps_ms: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """Read scene XML, insert restrained transition SFX <audio> layers, and write atomically."""
    tree = ET.parse(scene_path)
    root = tree.getroot()
    res = sync_sfx_on_root(
        root,
        scene_path=scene_path,
        media_dir=media_dir,
        sfx_file=sfx_file,
        audio_path=audio_path,
        style=style,
        gain=gain,
        max_hits=max_hits,
        min_gap_ms=min_gap_ms,
        timestamps_ms=timestamps_ms,
    )
    dst = out_path or scene_path
    ET.indent(tree, space="  ")
    dst.parent.mkdir(parents=True, exist_ok=True)
    tree.write(dst, encoding="utf-8", xml_declaration=True)
    res["output"] = str(dst)
    return res


# ---------------------------------------------------------------------------
# 2. Audio Waveform & Editorial Vector SVG Generator (`amx vector-gen`)
# ---------------------------------------------------------------------------

VECTOR_GEN_KINDS = ("waveform", "editorial_grid", "film_frame", "crop_marks")


def _extract_audio_envelope(audio_path: Path, bars: int = 48) -> List[float]:
    """Extract normalized [0.08..1.0] RMS envelope buckets from any audio/video file via ffmpeg."""
    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio file not found for waveform SVG: {audio_path}")
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    proc = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(audio_path), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    raw = proc.stdout
    n_samp = len(raw) // 2
    if n_samp < bars:
        return [0.35 for _ in range(bars)]
    pcm = array.array("h")
    pcm.frombytes(raw[: n_samp * 2])
    chunk = max(1, n_samp // bars)
    rms_vals: List[float] = []
    for b in range(bars):
        i0 = b * chunk
        i1 = n_samp if b == bars - 1 else min(n_samp, (b + 1) * chunk)
        if i1 <= i0:
            rms_vals.append(0.0)
            continue
        acc = 0.0
        for s in pcm[i0:i1]:
            acc += float(s) * float(s)
        rms_vals.append(math.sqrt(acc / (i1 - i0)) ** 0.85)
    peak = max(rms_vals) if rms_vals else 1.0
    if peak <= 1e-6:
        return [0.15 for _ in range(bars)]
    return [round(max(0.08, min(1.0, v / peak)), 4) for v in rms_vals]


def generate_vector_svg(
    kind: str = "waveform",
    out_svg: Optional[Path] = None,
    width: int = 1080,
    height: int = 240,
    color: str = "#ffffffff",
    stroke_width: float = 2.0,
    audio_path: Optional[Path] = None,
    bars: int = 48,
    waveform_style: str = "mirror",
    margin_pct: float = 0.07,
) -> Dict[str, Any]:
    """Generate clean, canvas-exact vector SVGs (audio waveform, editorial hairline grid, 35mm film frame, or corner crop marks) ready for add-svg."""
    k = kind.strip().lower().replace("-", "_")
    if k not in VECTOR_GEN_KINDS:
        raise ValueError(f"Unknown vector-gen kind '{kind}'. Available: {', '.join(VECTOR_GEN_KINDS)}")

    W = max(32, int(width))
    H = max(32, int(height))
    hex_c, op = _strip_argb_to_svg_color(color)
    op_attr = f' opacity="{op}"' if op < 0.999 else ""
    sw = max(0.5, float(stroke_width))
    elems: List[str] = []

    if k == "waveform":
        n_bars = max(8, min(240, int(bars)))
        if audio_path is not None:
            env = _extract_audio_envelope(Path(audio_path), bars=n_bars)
        else:
            # Deterministic musical phrase envelope fallback when previewing layout without audio
            env = [
                round(max(0.10, min(1.0, 0.25 + 0.55 * abs(math.sin(i * 0.37)) * (0.55 + 0.45 * math.sin(i * math.pi / max(1, n_bars - 1))))), 4)
                for i in range(n_bars)
            ]
        wst = waveform_style.strip().lower()
        pad_x = W * 0.04
        usable_w = W - 2.0 * pad_x
        step = usable_w / n_bars
        bar_w = max(2.0, step * 0.56)
        rx = round(bar_w * 0.48, 2)
        if wst == "line":
            pts: List[str] = []
            cy = H * 0.5
            amp = H * 0.42
            for idx, v in enumerate(env):
                x = pad_x + (idx + 0.5) * step
                sign = -1.0 if idx % 2 == 0 else 1.0
                y = cy + sign * v * amp
                pts.append(f"{ 'M' if idx == 0 else 'L' } {x:.2f} {y:.2f}")
            elems.append(f'  <path d="{" ".join(pts)}" fill="none" stroke="{hex_c}" stroke-width="{max(2.0, sw):.2f}" stroke-linecap="round" stroke-linejoin="round"{op_attr}/>')
        else:
            for idx, v in enumerate(env):
                x = pad_x + idx * step + (step - bar_w) * 0.5
                bh = max(bar_w, v * H * 0.84)
                y = (H - bh) * 0.5 if wst != "bars" else (H * 0.92 - bh)
                elems.append(f'  <rect x="{x:.2f}" y="{y:.2f}" width="{bar_w:.2f}" height="{bh:.2f}" rx="{rx}" fill="{hex_c}"{op_attr}/>')

    elif k == "editorial_grid":
        mx = W * max(0.02, min(0.25, float(margin_pct)))
        my = H * max(0.02, min(0.25, float(margin_pct)))
        # Asymmetric editorial columns (left primary rail at 28%, right rail at 68%, upper/lower horizon lines)
        x1 = mx + (W - 2 * mx) * 0.28
        x2 = mx + (W - 2 * mx) * 0.68
        y1 = my + (H - 2 * my) * 0.22
        y2 = my + (H - 2 * my) * 0.78
        elems.append(f'  <rect x="{mx:.1f}" y="{my:.1f}" width="{W - 2*mx:.1f}" height="{H - 2*my:.1f}" fill="none" stroke="{hex_c}" stroke-width="{sw:.2f}"{op_attr}/>')
        for lx0, ly0, lx1, ly1 in ((x1, my, x1, H - my), (x2, my, x2, y2), (mx, y1, W - mx, y1), (mx, y2, W - mx, y2)):
            elems.append(f'  <line x1="{lx0:.1f}" y1="{ly0:.1f}" x2="{lx1:.1f}" y2="{ly1:.1f}" stroke="{hex_c}" stroke-width="{sw:.2f}"{op_attr}/>')

    elif k == "film_frame":
        rail_h = max(24.0, min(W, H) * 0.085)
        hole_w = rail_h * 0.42
        hole_h = rail_h * 0.52
        hole_r = hole_w * 0.22
        n_holes = max(6, int(round(W / (hole_w * 2.1))))
        step_h = W / n_holes
        # Build single compound evenodd border path with top & bottom film perforations
        d_parts = [
            f"M 0 0 H {W} V {H} H 0 Z",
            f"M {rail_h * 0.45:.1f} {rail_h:.1f} H {W - rail_h * 0.45:.1f} V {H - rail_h:.1f} H {rail_h * 0.45:.1f} Z",
        ]
        for i in range(n_holes):
            hx = (i + 0.5) * step_h - hole_w * 0.5
            for hy in ((rail_h - hole_h) * 0.5, H - rail_h + (rail_h - hole_h) * 0.5):
                d_parts.append(f"M {hx + hole_r:.1f} {hy:.1f} H {hx + hole_w - hole_r:.1f} Q {hx + hole_w:.1f} {hy:.1f} {hx + hole_w:.1f} {hy + hole_r:.1f} V {hy + hole_h - hole_r:.1f} Q {hx + hole_w:.1f} {hy + hole_h:.1f} {hx + hole_w - hole_r:.1f} {hy + hole_h:.1f} H {hx + hole_r:.1f} Q {hx:.1f} {hy + hole_h:.1f} {hx:.1f} {hy + hole_h - hole_r:.1f} V {hy + hole_r:.1f} Q {hx:.1f} {hy:.1f} {hx + hole_r:.1f} {hy:.1f} Z")
        elems.append(f'  <path d="{" ".join(d_parts)}" fill="{hex_c}" fill-rule="evenodd"{op_attr}/>')

    else:  # crop_marks
        mx = W * max(0.02, min(0.25, float(margin_pct)))
        my = H * max(0.02, min(0.25, float(margin_pct)))
        arm = max(18.0, min(W, H) * 0.038)
        corners = [
            f"M {mx:.1f} {my + arm:.1f} V {my:.1f} H {mx + arm:.1f}",
            f"M {W - mx - arm:.1f} {my:.1f} H {W - mx:.1f} V {my + arm:.1f}",
            f"M {mx:.1f} {H - my - arm:.1f} V {H - my:.1f} H {mx + arm:.1f}",
            f"M {W - mx - arm:.1f} {H - my:.1f} H {W - mx:.1f} V {H - my - arm:.1f}",
        ]
        elems.append(f'  <path d="{" ".join(corners)}" fill="none" stroke="{hex_c}" stroke-width="{sw:.2f}" stroke-linecap="square"{op_attr}/>')

    svg_text = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">\n'
        + "\n".join(elems)
        + "\n</svg>\n"
    )
    if out_svg is not None:
        out_svg.parent.mkdir(parents=True, exist_ok=True)
        out_svg.write_text(svg_text, encoding="utf-8")

    return {
        "kind": k,
        "width": W,
        "height": H,
        "color": hex_c,
        "opacity": op,
        "elementCount": len(elems),
        "svgPath": str(out_svg) if out_svg is not None else None,
        "svg": svg_text,
    }
