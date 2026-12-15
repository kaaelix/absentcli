from __future__ import annotations

import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .media_tools import require_tool


def _strip_scheme(uri: str) -> str:
    if "://" in uri:
        return uri.split("://", 1)[1]
    if uri.startswith("amproj:"):
        return uri[7:]
    return uri


def _resolve_audio_path(raw_uri: str, media_dir: Optional[Path], scene_dir: Path) -> Optional[Path]:
    cleaned = _strip_scheme(raw_uri.strip())
    if not cleaned:
        return None
    base = Path(cleaned).name
    cands: List[Path] = [Path(cleaned)]
    if media_dir:
        cands.extend([media_dir / cleaned, media_dir / base])
    cands.extend([scene_dir / cleaned, scene_dir / base])
    for c in cands:
        if c.is_file():
            return c
    return None


def _parse_gain_info(elem: ET.Element) -> Tuple[float, List[Tuple[float, float]]]:
    """Return (static_or_avg_gain, sorted_keyframes[(t_norm, gain_val)])."""
    gain_el = elem.find("gain")
    if gain_el is not None:
        kfs = gain_el.findall("kf")
        if kfs:
            parsed: List[Tuple[float, float]] = []
            for kf in kfs:
                try:
                    t = max(0.0, min(1.0, float(kf.attrib.get("t", "0"))))
                    v = max(0.0, float(kf.attrib.get("v", "1").split(",")[0]))
                    parsed.append((t, v))
                except ValueError:
                    pass
            if parsed:
                parsed.sort(key=lambda x: x[0])
                avg = sum(v for _, v in parsed) / len(parsed)
                return avg, parsed
        if "value" in gain_el.attrib:
            try:
                return max(0.0, float(gain_el.attrib["value"])), []
            except ValueError:
                pass
    if "volume" in elem.attrib:
        try:
            return max(0.0, float(elem.attrib["volume"])), []
        except ValueError:
            pass
    return 1.0, []


def _build_dynamic_volume_filter(
    kfs: List[Tuple[float, float]],
    full_dur_sec: float,
    clip_offset_sec: float,
) -> Optional[str]:
    """Build an FFmpeg piecewise-linear `volume='...':eval=frame` filter from `<gain><kf/></gain>`."""
    if len(kfs) < 2 or full_dur_sec <= 0.01:
        return None
    pts: List[Tuple[float, float]] = []
    for t_norm, v in kfs:
        ts = round(t_norm * full_dur_sec - clip_offset_sec, 4)
        if pts and abs(ts - pts[-1][0]) < 1e-4:
            pts[-1] = (ts, v)
        else:
            pts.append((ts, v))
    if len(pts) < 2:
        return f"volume={pts[0][1]:.4f}"

    # Build nested FFmpeg `if(lt(t,t0),v0,if(lt(t,t1),lerp, ...))` expression
    expr = f"{pts[-1][1]:.4f}"
    for i in range(len(pts) - 2, -1, -1):
        t0, v0 = pts[i]
        t1, v1 = pts[i + 1]
        dt = max(1e-4, t1 - t0)
        if abs(v1 - v0) < 1e-4:
            seg = f"{v0:.4f}"
        else:
            seg = f"({v0:.4f}+({v1 - v0:.4f})*(t-({t0:.4f}))/{dt:.4f})"
        expr = f"if(lt(t,{t1:.4f}),{seg},{expr})"
    expr = f"if(lt(t,{pts[0][0]:.4f}),{pts[0][1]:.4f},{expr})"
    return f"volume='{expr}':eval=frame"


def _audio_fx_to_ffmpeg(fx_elem: ET.Element) -> List[str]:
    """Translate AbsentMotion `<fx type="..."/>` (AudioFx.kt, 13 DSP effects) into FFmpeg filter strings."""
    if fx_elem.attrib.get("bypass", "").lower() == "true":
        return []
    kind = fx_elem.attrib.get("type", "").strip().lower()

    def gf(k: str, default: float) -> float:
        try:
            return float(fx_elem.attrib.get(k, default))
        except (TypeError, ValueError):
            return default

    out: List[str] = []
    if kind == "eq":
        for fk, gk, qk, df, dq in (
            ("lowFreq", "lowGain", None, 120.0, 0.7),
            ("mid1Freq", "mid1Gain", "mid1Q", 400.0, 1.0),
            ("mid2Freq", "mid2Gain", "mid2Q", 1500.0, 1.0),
            ("mid3Freq", "mid3Gain", "mid3Q", 5000.0, 1.0),
            ("highFreq", "highGain", None, 10000.0, 0.7),
        ):
            g = gf(gk, 0.0)
            if abs(g) > 0.05:
                freq = max(20.0, min(20000.0, gf(fk, df)))
                q = max(0.1, min(10.0, gf(qk, dq) if qk else dq))
                out.append(f"equalizer=f={freq:.1f}:t=q:w={q:.2f}:g={g:.2f}")
    elif kind == "lowpass":
        freq = max(20.0, min(20000.0, gf("freq", 5000.0)))
        poles = 2 if gf("slope", 12.0) >= 18.0 else 1
        out.append(f"lowpass=f={freq:.1f}:p={poles}")
    elif kind == "highpass":
        freq = max(20.0, min(20000.0, gf("freq", 200.0)))
        poles = 2 if gf("slope", 12.0) >= 18.0 else 1
        out.append(f"highpass=f={freq:.1f}:p={poles}")
    elif kind == "reverb":
        wet = max(0.05, min(0.95, gf("wet", 0.3)))
        room = max(0.1, min(1.0, gf("room", 0.5)))
        d1 = int(round(35 + room * 55))
        d2 = int(round(d1 * 1.9))
        out.append(f"aecho=0.8:0.88:{d1}|{d2}:{wet:.2f}|{wet * 0.6:.2f}")
    elif kind == "echo":
        ms = max(10, min(2000, int(round(gf("time", 250.0)))))
        fb = max(0.05, min(0.9, gf("feedback", 0.35)))
        lvl = max(0.05, min(1.0, gf("level", 0.3)))
        out.append(f"aecho=0.8:{min(0.95, lvl + 0.5):.2f}:{ms}:{fb:.2f}")
    elif kind == "compressor":
        thr_db = max(-60.0, min(0.0, gf("threshold", -18.0)))
        thr = max(0.000977, min(1.0, 10.0 ** (thr_db / 20.0)))
        ratio = max(1.0, min(20.0, gf("ratio", 4.0)))
        att = max(0.1, min(200.0, gf("attack", 10.0)))
        rel = max(5.0, min(2000.0, gf("release", 100.0)))
        mk = max(1.0, min(16.0, 10.0 ** (gf("makeup", 0.0) / 20.0)))
        out.append(f"acompressor=threshold={thr:.5f}:ratio={ratio:.2f}:attack={att:.1f}:release={rel:.1f}:makeup={mk:.2f}")
    elif kind == "gate":
        thr_db = max(-100.0, min(0.0, gf("threshold", -50.0)))
        thr = max(0.0001, min(1.0, 10.0 ** (thr_db / 20.0)))
        att = max(0.1, min(200.0, gf("attack", 5.0)))
        rel = max(5.0, min(2000.0, gf("release", 100.0)))
        out.append(f"agate=threshold={thr:.5f}:attack={att:.1f}:release={rel:.1f}")
    elif kind in ("highpitch", "lowpitch"):
        amt = abs(gf("amount", 5.0))
        semi = amt if kind == "highpitch" else -amt
        ratio = 2.0 ** (semi / 12.0)
        out.append(f"asetrate=48000*{ratio:.6f},aresample=48000")
        out.extend(_atempo_chain(1.0 / ratio))
    elif kind == "voice":
        pitch = gf("pitch", 0.0)
        bass = gf("bass", 0.0)
        treble = gf("treble", 0.0)
        muffle = gf("muffle", 0.0)
        reverb = gf("reverb", 0.0)
        if abs(bass) > 0.1:
            out.append(f"bass=g={bass:.2f}:f=110:w=0.6")
        if abs(treble) > 0.1:
            out.append(f"treble=g={treble:.2f}:f=4500:w=0.6")
        if muffle > 0.05:
            out.append(f"lowpass=f={max(400.0, 8000.0 * (1.0 - muffle * 0.85)):.1f}")
        if abs(pitch) > 0.05:
            ratio = 2.0 ** (pitch / 12.0)
            out.append(f"asetrate=48000*{ratio:.6f},aresample=48000")
            out.extend(_atempo_chain(1.0 / ratio))
        if reverb > 0.05:
            out.append(f"aecho=0.8:0.88:45|90:{min(0.85, reverb):.2f}|{min(0.6, reverb * 0.6):.2f}")
    elif kind == "vibrato":
        rate = max(0.5, min(12.0, gf("rate", 5.0)))
        depth = max(0.0, min(1.0, gf("depth", 0.3)))
        out.append(f"vibrato=f={rate:.2f}:d={depth:.2f}")
    elif kind == "ringmod":
        freq = max(5.0, min(5000.0, gf("freq", 100.0)))
        out.append(f"tremolo=f={min(20000.0, freq):.1f}:d=0.9")
    elif kind == "bassboost":
        amt = max(0.0, min(18.0, gf("amount", 8.0)))
        freq = max(40.0, min(250.0, gf("freq", 110.0)))
        if amt > 0.05:
            out.append(f"bass=g={amt:.2f}:f={freq:.1f}:w=0.6")
    return out


def _extract_audio_effects(audio_el: ET.Element) -> List[str]:
    filters: List[str] = []
    rack = audio_el.find("audioEffects")
    if rack is not None:
        for fx in rack.findall("fx"):
            filters.extend(_audio_fx_to_ffmpeg(fx))
    return filters


def extract_xml_audio_tracks(
    scene_path: Path,
    media_dir: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Recursively collect all non-hidden `<audio>` tracks from an AbsentMotion/AM XML scene."""
    root = ET.parse(scene_path).getroot()
    scene_dir = scene_path.parent
    tracks: List[Dict[str, Any]] = []

    def walk(container: ET.Element, parent_offset_ms: int) -> None:
        for child in container:
            if child.tag == "audio":
                if child.attrib.get("hidden", "").lower() == "true":
                    continue
                src = child.attrib.get("src", "").strip()
                if not src:
                    continue
                st = parent_offset_ms + int(float(child.attrib.get("startTime", 0)))
                et = parent_offset_ms + int(float(child.attrib.get("endTime", st)))
                if et <= st:
                    continue
                gain, gain_kfs = _parse_gain_info(child)
                if not gain_kfs and gain <= 1e-4:
                    continue
                if gain_kfs and max(v for _, v in gain_kfs) <= 1e-4:
                    continue
                in_ms = max(0, int(float(child.attrib.get("inTime", 0))))
                out_ms = max(0, int(float(child.attrib.get("outTime", 0))))
                fade_in_ms = max(0, int(float(child.attrib.get("fadeIn", 0))))
                fade_out_ms = max(0, int(float(child.attrib.get("fadeOut", 0))))
                try:
                    speed = float(child.attrib.get("speed", 1.0))
                except ValueError:
                    speed = 1.0
                if speed <= 0.05 or speed > 8.0:
                    speed = 1.0
                keep_pitch = child.attrib.get("keepPitch", "true").lower() != "false"
                loop = child.attrib.get("loop", "false").lower() == "true"
                resolved = _resolve_audio_path(src, media_dir, scene_dir)
                fx_filters = _extract_audio_effects(child)
                tracks.append(
                    {
                        "id": child.attrib.get("id", ""),
                        "src": src,
                        "resolvedPath": str(resolved) if resolved else None,
                        "startMs": st,
                        "endMs": et,
                        "inTimeMs": in_ms,
                        "outTimeMs": out_ms,
                        "fadeInMs": fade_in_ms,
                        "fadeOutMs": fade_out_ms,
                        "speed": speed,
                        "keepPitch": keep_pitch,
                        "loop": loop,
                        "gain": round(gain, 4),
                        "gainKeyframes": gain_kfs,
                        "fxFilters": fx_filters,
                    }
                )
            elif child.tag == "embedScene":
                if child.attrib.get("hidden", "").lower() == "true":
                    continue
                inner = child.find("scene")
                if inner is not None:
                    grp_st = parent_offset_ms + int(float(child.attrib.get("startTime", 0)))
                    walk(inner, grp_st)

    walk(root, 0)
    return tracks


def _atempo_chain(speed: float) -> List[str]:
    out: List[str] = []
    t = speed
    while t > 2.0:
        out.append("atempo=2.0")
        t /= 2.0
    while t < 0.5:
        out.append("atempo=0.5")
        t /= 0.5
    if abs(t - 1.0) > 0.005:
        out.append(f"atempo={t:.5f}")
    return out


def build_audio_mix_cmd(
    ffmpeg: str,
    tracks: List[Dict[str, Any]],
    out_wav: Path,
    from_ms: float = 0.0,
    to_ms: Optional[float] = None,
    loudnorm: bool = False,
    extra_audio: Optional[Path] = None,
) -> Tuple[List[str], int]:
    """Build FFmpeg filter_complex command to mix XML `<audio>` tracks (+ optional extra audio)."""
    active: List[Dict[str, Any]] = []
    for tr in tracks:
        if not tr.get("resolvedPath"):
            continue
        st, et = float(tr["startMs"]), float(tr["endMs"])
        if to_ms is not None and st >= to_ms:
            continue
        if et <= from_ms:
            continue
        active.append(tr)

    if extra_audio and extra_audio.is_file():
        active.append(
            {
                "resolvedPath": str(extra_audio),
                "startMs": from_ms,
                "endMs": to_ms if to_ms is not None else from_ms + 3600_000.0,
                "inTimeMs": 0,
                "outTimeMs": 0,
                "speed": 1.0,
                "keepPitch": True,
                "loop": False,
                "gain": 1.0,
            }
        )

    if not active:
        return [], 0

    cmd: List[str] = [ffmpeg, "-y"]
    filter_parts: List[str] = []
    labels: List[str] = []

    for idx, tr in enumerate(active):
        cmd.extend(["-i", tr["resolvedPath"]])
        st = float(tr["startMs"])
        et = float(tr["endMs"])
        if to_ms is not None:
            et = min(et, to_ms)
        clip_offset_ms = max(0.0, from_ms - st)
        delay_ms = max(0, int(round(st - from_ms)))
        dur_ms = max(10.0, et - max(st, from_ms))

        in_sec = (float(tr.get("inTimeMs", 0)) + clip_offset_ms * float(tr.get("speed", 1.0))) / 1000.0
        out_ms_attr = float(tr.get("outTimeMs", 0))
        speed = float(tr.get("speed", 1.0))

        chain: List[str] = ["aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"]
        if tr.get("loop") and out_ms_attr > float(tr.get("inTimeMs", 0)):
            seg_dur = (out_ms_attr - float(tr.get("inTimeMs", 0))) / 1000.0
            in_base = float(tr.get("inTimeMs", 0)) / 1000.0
            chain.append(f"atrim=start={in_base:.4f}:duration={max(0.02, seg_dur):.4f},asetpts=PTS-STARTPTS")
            chain.append("aloop=loop=-1:size=2000000000")
            chain.append(f"atrim=duration={dur_ms * speed / 1000.0:.4f},asetpts=PTS-STARTPTS")
        else:
            src_dur_sec = (dur_ms * speed) / 1000.0
            if out_ms_attr > float(tr.get("inTimeMs", 0)):
                max_avail = max(0.01, (out_ms_attr - float(tr.get("inTimeMs", 0))) / 1000.0)
                src_dur_sec = min(src_dur_sec, max_avail)
            chain.append(f"atrim=start={in_sec:.4f}:duration={max(0.01, src_dur_sec):.4f},asetpts=PTS-STARTPTS")

        if abs(speed - 1.0) > 0.005:
            if tr.get("keepPitch", True):
                chain.extend(_atempo_chain(speed))
            else:
                chain.append(f"asetrate=48000*{speed:.6f},aresample=48000")

        for fxf in tr.get("fxFilters") or []:
            chain.append(fxf)

        full_dur_sec = max(0.01, (float(tr["endMs"]) - float(tr["startMs"])) / 1000.0)
        clip_dur_sec = max(0.01, dur_ms / 1000.0)
        gain_kfs = tr.get("gainKeyframes") or []
        if len(gain_kfs) >= 2:
            dyn_vol = _build_dynamic_volume_filter(gain_kfs, full_dur_sec, clip_offset_ms / 1000.0)
            if dyn_vol:
                chain.append(dyn_vol)
        else:
            gain = float(tr.get("gain", 1.0))
            if abs(gain - 1.0) > 0.005:
                chain.append(f"volume={gain:.4f}")

        fade_in_ms = float(tr.get("fadeInMs", 0))
        if fade_in_ms > 5.0 and clip_offset_ms < fade_in_ms:
            fi_sec = min(clip_dur_sec, (fade_in_ms - clip_offset_ms) / 1000.0)
            if fi_sec > 0.005:
                chain.append(f"afade=t=in:st=0:d={fi_sec:.4f}")
        fade_out_ms = float(tr.get("fadeOutMs", 0))
        if fade_out_ms > 5.0:
            fo_sec = min(clip_dur_sec, fade_out_ms / 1000.0)
            fo_st = max(0.0, clip_dur_sec - fo_sec)
            if fo_sec > 0.005:
                chain.append(f"afade=t=out:st={fo_st:.4f}:d={fo_sec:.4f}")

        if delay_ms > 0:
            chain.append(f"adelay={delay_ms}|{delay_ms}")

        lbl = f"a{idx}"
        filter_parts.append(f"[{idx}:a]" + ",".join(chain) + f"[{lbl}]")
        labels.append(f"[{lbl}]")

    if len(labels) == 1:
        mix_chain = f"{labels[0]}anull"
    else:
        mix_chain = "".join(labels) + f"amix=inputs={len(labels)}:duration=longest:normalize=0"
    if loudnorm:
        mix_chain += ",loudnorm=I=-14:TP=-1.5:LRA=11"
    mix_chain += "[aout]"
    filter_parts.append(mix_chain)

    cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[aout]", "-ar", "48000", "-ac", "2", str(out_wav)])
    return cmd, len(active)


def mix_xml_audio(
    scene_path: Path,
    out_wav: Path,
    media_dir: Optional[Path] = None,
    from_ms: float = 0.0,
    to_ms: Optional[float] = None,
    loudnorm: bool = False,
    extra_audio: Optional[Path] = None,
    auto_install: bool = False,
) -> Dict[str, Any]:
    """Extract & mix all XML `<audio>` tracks (+ optional extra audio) into `out_wav`."""
    tracks = extract_xml_audio_tracks(scene_path, media_dir=media_dir)
    ffmpeg = require_tool("ffmpeg", auto_install=auto_install)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd, count = build_audio_mix_cmd(
        ffmpeg=ffmpeg,
        tracks=tracks,
        out_wav=out_wav,
        from_ms=from_ms,
        to_ms=to_ms,
        loudnorm=loudnorm,
        extra_audio=extra_audio,
    )
    if count == 0:
        return {"mixed": False, "trackCount": 0, "tracks": tracks, "output": None}
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"mixed": True, "trackCount": count, "tracks": tracks, "output": str(out_wav)}
