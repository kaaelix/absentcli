from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .media_tools import check_color_contrast


# ---------------------------------------------------------------------------
# QA Preview Guides Overlay (`--guides tiktok|reels|thirds|center`)
# ---------------------------------------------------------------------------

def draw_guides_on_pil(
    im: Any,
    mode: str = "thirds",
    flagged_boxes: Optional[List[Tuple[float, float, float, float, str]]] = None,
    src_width: Optional[float] = None,
    src_height: Optional[float] = None,
    badge: Optional[str] = None,
) -> Any:
    """Draw non-destructive Safe-Zone / Rule-of-Thirds / Center guides onto a PIL Image copy."""
    from PIL import Image, ImageDraw

    m = (mode or "").strip().lower()
    base = im.convert("RGBA")
    W, H = base.size
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    if m in ("center", "thirds", "tiktok", "reels"):
        # Center crosshair (subtle cyan)
        cx, cy = W // 2, H // 2
        draw.line([(cx, 0), (cx, H)], fill=(0, 230, 255, 95), width=1)
        draw.line([(0, cy), (W, cy)], fill=(0, 230, 255, 95), width=1)

    if m in ("thirds", "tiktok", "reels"):
        # Rule of thirds (subtle white)
        for frac in (1.0 / 3.0, 2.0 / 3.0):
            x = int(round(W * frac))
            y = int(round(H * frac))
            draw.line([(x, 0), (x, H)], fill=(255, 255, 255, 70), width=1)
            draw.line([(0, y), (W, y)], fill=(255, 255, 255, 70), width=1)

    if m in ("tiktok", "reels"):
        # Top status/tabs danger strip (10%)
        top_h = int(round(H * 0.10))
        # Bottom caption/username danger strip (20%)
        bot_y = int(round(H * 0.80))
        # Right Like/Comment/Share danger column (15% width, 42%..80% height)
        right_x = int(round(W * 0.85))
        right_y0 = int(round(H * 0.42))

        danger_fill = (255, 45, 70, 52)
        danger_line = (255, 70, 90, 175)
        draw.rectangle([0, 0, W, top_h], fill=danger_fill, outline=danger_line, width=1)
        draw.rectangle([0, bot_y, W, H], fill=danger_fill, outline=danger_line, width=1)
        draw.rectangle([right_x, right_y0, W, bot_y], fill=danger_fill, outline=danger_line, width=1)

        # Safe-zone green box
        pad_x = int(round(W * 0.06))
        draw.rectangle([pad_x, top_h + 2, right_x - 2, bot_y - 2], outline=(70, 255, 140, 165), width=2)
    elif m == "thirds":
        # General 8% margin safe box
        px, py = int(round(W * 0.08)), int(round(H * 0.08))
        draw.rectangle([px, py, W - px, H - py], outline=(70, 255, 140, 110), width=1)

    # Optional flagged layer bounding boxes mapped from scene coords -> tile coords
    if flagged_boxes:
        sx = W / float(src_width or W)
        sy = H / float(src_height or H)
        for x0, y0, x1, y1, lbl in flagged_boxes:
            rx0, ry0 = max(0, int(round(x0 * sx))), max(0, int(round(y0 * sy)))
            rx1, ry1 = min(W - 1, int(round(x1 * sx))), min(H - 1, int(round(y1 * sy)))
            if rx1 > rx0 and ry1 > ry0:
                draw.rectangle([rx0, ry0, rx1, ry1], outline=(255, 215, 0, 230), width=2)
                draw.rectangle([rx0, max(0, ry0 - 14), min(W - 1, rx0 + 90), ry0], fill=(200, 30, 30, 210))
                draw.text((rx0 + 3, max(0, ry0 - 13)), lbl[:14], fill=(255, 255, 255, 255))

    if badge:
        bw = min(W - 8, max(80, len(badge) * 7 + 12))
        draw.rectangle([4, H - 22, 4 + bw, H - 4], fill=(185, 25, 35, 220))
        draw.text((8, H - 20), badge, fill=(255, 255, 255, 255))

    return Image.alpha_composite(base, overlay).convert("RGB")


def apply_guides_to_file(img_path: Path, out_path: Optional[Path] = None, mode: str = "thirds") -> Path:
    from PIL import Image

    dst = out_path or img_path
    with Image.open(img_path) as im:
        guided = draw_guides_on_pil(im, mode=mode)
    dst.parent.mkdir(parents=True, exist_ok=True)
    guided.save(dst)
    return dst


# ---------------------------------------------------------------------------
# Timeline & Keyframe Evaluation Helpers
# ---------------------------------------------------------------------------

def _parse_floats(raw: str, expected: int, default: List[float]) -> List[float]:
    parts = [p.strip() for p in (raw or "").split(",") if p.strip()]
    out: List[float] = []
    for i in range(expected):
        if i < len(parts):
            try:
                out.append(float(parts[i]))
            except ValueError:
                out.append(default[i])
        else:
            out.append(default[i])
    return out


def _eval_channel(el: Optional[ET.Element], norm_t: float, expected: int, default: List[float]) -> List[float]:
    if el is None:
        return list(default)
    kfs = el.findall("kf")
    if not kfs:
        val = el.attrib.get("value")
        return _parse_floats(val, expected, default) if val is not None else list(default)
    pts: List[Tuple[float, List[float]]] = []
    for kf in kfs:
        try:
            kt = float(kf.attrib.get("t", "0"))
        except ValueError:
            kt = 0.0
        pts.append((kt, _parse_floats(kf.attrib.get("v", ""), expected, default)))
    pts.sort(key=lambda x: x[0])
    if norm_t <= pts[0][0]:
        return pts[0][1]
    if norm_t >= pts[-1][0]:
        return pts[-1][1]
    for i in range(len(pts) - 1):
        t0, v0 = pts[i]
        t1, v1 = pts[i + 1]
        if t0 <= norm_t <= t1:
            span = max(1e-6, t1 - t0)
            u = (norm_t - t0) / span
            return [v0[j] + (v1[j] - v0[j]) * u for j in range(expected)]
    return pts[-1][1]


def _layer_prop(layer: ET.Element, prop_name: str) -> Optional[ET.Element]:
    for p in layer.findall("property"):
        if p.attrib.get("name") == prop_name:
            return p
    return None


def _has_effect(layer: ET.Element, eid: str) -> Optional[ET.Element]:
    for ef in layer.findall("effect"):
        if ef.attrib.get("id") == eid and ef.attrib.get("hidden", "false").lower() != "true":
            return ef
    return None


def _norm_time(time_ms: float, start_ms: float, end_ms: float) -> float:
    dur = max(1.0, end_ms - start_ms)
    return max(0.0, min(1.0, (time_ms - start_ms) / dur))


# ---------------------------------------------------------------------------
# Pixel-Level Defect Analyzer on Rendered Frames
# ---------------------------------------------------------------------------

def _analyze_frame_pixels(png_path: Path, time_ms: float) -> List[Dict[str, Any]]:
    from PIL import Image

    issues: List[Dict[str, Any]] = []
    with Image.open(png_path) as im:
        rgb = im.convert("RGB")
        W, H = rgb.size
        # Downsample slightly for fast exact statistics
        small = rgb.resize((min(W, 240), min(H, 240)), Image.Resampling.BILINEAR)
        sw, sh = small.size
        px = list(small.getdata())
        lumas = [(0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0 for r, g, b in px]
        mean_luma = sum(lumas) / max(1, len(lumas))

        if mean_luma < 0.022:
            issues.append({
                "severity": "warn",
                "code": "BLANK_DARK_FRAME",
                "layerId": None,
                "label": "frame",
                "timeMs": int(round(time_ms)),
                "message": f"Rendered frame at {time_ms:.0f}ms is nearly pitch black (mean luma {mean_luma:.3f}).",
                "fix": "Check layer startTime/endTime gaps, opacity, camera Z position, or exposure offset.",
            })
        elif mean_luma > 0.945:
            issues.append({
                "severity": "warn",
                "code": "BLOWN_OUT_WHITE_FRAME",
                "layerId": None,
                "label": "frame",
                "timeMs": int(round(time_ms)),
                "message": f"Rendered frame at {time_ms:.0f}ms is blown out pure white (mean luma {mean_luma:.3f}).",
                "fix": "Reduce absent.exposure stops, glow intensity, or screen-blended flash opacity.",
            })

        # Check 4-edge black border leak while interior has content
        bw = max(2, sw // 40)
        bh = max(2, sh // 40)
        interior: List[float] = []
        top_e: List[float] = []
        bot_e: List[float] = []
        left_e: List[float] = []
        right_e: List[float] = []
        for y in range(sh):
            row_off = y * sw
            for x in range(sw):
                v = lumas[row_off + x]
                if y < bh:
                    top_e.append(v)
                elif y >= sh - bh:
                    bot_e.append(v)
                elif x < bw:
                    left_e.append(v)
                elif x >= sw - bw:
                    right_e.append(v)
                elif sw // 4 <= x <= (3 * sw) // 4 and sh // 4 <= y <= (3 * sh) // 4:
                    interior.append(v)
        int_luma = sum(interior) / max(1, len(interior))
        if int_luma > 0.14:
            leaked = []
            for side, vals in (("top", top_e), ("bottom", bot_e), ("left", left_e), ("right", right_e)):
                if vals and (sum(vals) / len(vals)) < 0.012:
                    leaked.append(side)
            # Only flag 1-3 sides leaking (if all 4 are black it might be intentional dark vignette/card on black BG)
            if 1 <= len(leaked) <= 3:
                issues.append({
                    "severity": "warn",
                    "code": "BLACK_BORDER_LEAK",
                    "layerId": None,
                    "label": "frame",
                    "timeMs": int(round(time_ms)),
                    "message": f"Pitch-black edge leak detected on {', '.join(leaked)} border(s) at {time_ms:.0f}ms while center is bright.",
                    "fix": "Add absent.tiles (zoom=1.0, mirror=true) to moving/rotated media clips or widen background scale.",
                })
    return issues


# ---------------------------------------------------------------------------
# Main Full-Timeline Scene Auditor
# ---------------------------------------------------------------------------

_HEAVY_STYLIZED_FX = {
    "absent.vhs",
    "absent.halftone",
    "absent.rgbsplit",
    "absent.glitch",
    "absent.chromaticzoomblur",
}


def audit_scene(
    scene_path: Path,
    platform: str = "auto",
    sample_step_ms: int = 250,
    visual: bool = False,
    media_dir: Optional[Path] = None,
    out_sheet: Optional[Path] = None,
    guides: str = "",
    max_frames: int = 16,
    workers: int = 2,
    extra_effects: Optional[Path] = None,
    motion: bool = True,
    audio: Optional[Path] = None,
    beats_json: Optional[Path] = None,
    use_audio: bool = True,
) -> Dict[str, Any]:
    """Run a comprehensive full-timeline coordinate, style, and optional visual pixel audit."""
    tree = ET.parse(scene_path)
    root = tree.getroot()
    W = int(float(root.attrib.get("width", "1080")))
    H = int(float(root.attrib.get("height", "1080")))
    fps = float(root.attrib.get("fps", "30"))
    total_ms = int(float(root.attrib.get("totalTime", "5000")))
    bgcolor = root.attrib.get("bgcolor", "#ff000000")
    depth_order = root.attrib.get("depthOrder", "false").lower() == "true"

    plat = platform.lower().strip()
    if plat == "auto":
        plat = "tiktok" if H > W * 1.3 else "general"
    guide_mode = guides.strip().lower() or ("tiktok" if plat in ("tiktok", "reels") else "thirds")

    issues: List[Dict[str, Any]] = []
    seen_dedup = set()

    def add_issue(
        severity: str,
        code: str,
        layer_id: Optional[str],
        label: str,
        time_ms: Optional[int],
        message: str,
        fix: str,
        bbox: Optional[Tuple[float, float, float, float]] = None,
    ) -> None:
        # Avoid flooding with 50 identical warnings for the same layer+code across adjacent frames
        key = (code, str(layer_id), label if code == "TEXT_OVERLAP" else "")
        if key in seen_dedup:
            return
        seen_dedup.add(key)
        item: Dict[str, Any] = {
            "severity": severity,
            "code": code,
            "layerId": layer_id,
            "label": label,
            "timeMs": time_ms,
            "message": message,
            "fix": fix,
        }
        if bbox:
            item["bbox"] = [round(v, 1) for v in bbox]
        issues.append(item)

    # Index top-level layers
    layer_tags = {"shape", "text", "embedScene", "nullobj", "camera", "light", "model", "drawing", "audio"}
    layers = [ch for ch in list(root) if ch.tag in layer_tags and ch.attrib.get("hidden", "false").lower() != "true"]
    by_id: Dict[str, ET.Element] = {l.attrib.get("id", ""): l for l in layers if l.attrib.get("id")}

    uses_3d = False
    critical_times_ms = {0, min(total_ms, 150), max(0, total_ms - 100)}

    # --- Pass 1: Static / Structural Style & Quality Checks ---
    scene_dir = scene_path.parent
    font_cache: Dict[Tuple[str, int], Any] = {}

    def _measure_text_px(el: ET.Element, txt: str, px_sz: float, wrap_w: float) -> Tuple[float, float]:
        """Measure rendered text width/height using real TTF/OTF glyph metrics via Pillow when font file is available."""
        raw_fp = (el.attrib.get("_fontPath") or "").strip()
        if not raw_fp:
            f_attr = el.attrib.get("font", "")
            if "name=" in f_attr:
                raw_fp = f_attr.split("name=", 1)[1].split("&", 1)[0].strip()
        font_file: Optional[Path] = None
        if raw_fp:
            for cand in [Path(raw_fp), scene_dir / raw_fp, scene_dir / Path(raw_fp).name] + (
                [media_dir / raw_fp, media_dir / Path(raw_fp).name] if media_dir else []
            ):
                if cand.is_file():
                    font_file = cand
                    break
        if font_file is not None:
            try:
                from PIL import ImageFont
                key = (str(font_file), max(8, int(round(px_sz))))
                fnt = font_cache.get(key)
                if fnt is None:
                    fnt = ImageFont.truetype(key[0], key[1])
                    font_cache[key] = fnt
                wrapped_lines: List[str] = []
                for para in (txt or " ").split("\n"):
                    words = para.split(" ")
                    cur = ""
                    for wd in words:
                        test = f"{cur} {wd}".strip()
                        tb = fnt.getbbox(test) if test else (0, 0, 0, 0)
                        tw = float(tb[2] - tb[0])
                        if cur and tw > wrap_w:
                            wrapped_lines.append(cur)
                            cur = wd
                        else:
                            cur = test
                    wrapped_lines.append(cur)
                max_w = 0.0
                for ln in wrapped_lines:
                    lb = fnt.getbbox(ln) if ln else (0, 0, 0, 0)
                    max_w = max(max_w, float(lb[2] - lb[0]))
                est_w = max(px_sz * 0.8, max_w)
                est_h = max(1, len(wrapped_lines)) * px_sz * 1.25
                return est_w, est_h
            except Exception:
                pass
        est_w = min(wrap_w, max(px_sz * 1.5, len(txt) * px_sz * 0.58))
        n_lines = max(1, txt.count("\n") + 1, int(math.ceil((len(txt) * px_sz * 0.58) / max(1.0, wrap_w))))
        return est_w, n_lines * px_sz * 1.25

    visual_seen_so_far = 0
    for el in root.iter():
        if el.tag not in layer_tags or el.attrib.get("hidden", "false").lower() == "true":
            continue
        lid = el.attrib.get("id", "?")
        lbl = el.attrib.get("label", el.tag)
        st = int(float(el.attrib.get("startTime", "0")))
        et = int(float(el.attrib.get("endTime", str(total_ms))))
        dur = max(1, et - st)
        critical_times_ms.add(max(0, min(total_ms, st + min(80, dur // 4))))
        critical_times_ms.add(max(0, min(total_ms, (st + et) // 2)))

        if el.tag in ("camera", "light", "model") or el.attrib.get("threeD", "false").lower() == "true":
            uses_3d = True

        # 0. CC / absent.backdrop ordering checks
        active_effects = [ef for ef in el.findall("effect") if ef.attrib.get("hidden", "false").lower() != "true"]
        bd_indices = [i for i, ef in enumerate(active_effects) if ef.attrib.get("id", "").lower() in ("absent.backdrop", "absent.copybg")]
        if bd_indices:
            if bd_indices[0] != 0:
                add_issue(
                    "error", "BACKDROP_NOT_FIRST_EFFECT", lid, lbl, st,
                    f"Layer {lid} ('{lbl}') has absent.backdrop at effect index {bd_indices[0]} instead of index 0; effects before it will not see the scene backdrop.",
                    "Place <effect id=\"absent.backdrop\"/> as the FIRST effect on adjustment/CC layers.",
                )
            if visual_seen_so_far == 0:
                add_issue(
                    "warn", "BACKDROP_AT_BOTTOM", lid, lbl, st,
                    f"CC/adjustment layer {lid} ('{lbl}') with absent.backdrop has 0 visual layers below it in XML order, so it copies an empty background.",
                    "Move this CC layer above the target visual layers (`amx layer reorder --position top`).",
                )
        elif el.tag in ("shape", "text", "embedScene", "model", "drawing"):
            visual_seen_so_far += 1

        # 1. Text fillType + readability duration + OTF check + WCAG contrast check
        if el.tag == "text":
            txt_body = (el.findtext("content") or "").strip()
            word_count = len([w for w in txt_body.split() if w])
            if txt_body and (dur < 180 or (word_count >= 4 and dur < 450)):
                add_issue(
                    "warn", "TEXT_TOO_BRIEF", lid, lbl, st,
                    f"<text id={lid}> ('{lbl}', {word_count} word(s)) is visible for only {dur}ms, too brief to read comfortably.",
                    "Extend text duration to >=220ms for single punch words or >=500ms for multi-word captions.",
                )
            ft = el.attrib.get("fillType", "").strip()
            if ft not in ("color", "gradient"):
                add_issue(
                    "error", "TEXT_MISSING_FILLTYPE", lid, lbl, st,
                    f"<text id={lid}> ('{lbl}') is missing fillType=\"color\" (Skia will skip drawing text fill).",
                    'Add fillType="color" to the <text> element.',
                )
            for fa in ("_fontPath", "font"):
                fv = el.attrib.get(fa, "").lower()
                if fv.endswith(".otf"):
                    add_issue(
                        "warn", "OTF_FONT_USED", lid, lbl, st,
                        f"<text id={lid}> ('{lbl}') uses .otf font '{el.attrib.get(fa)}'.",
                        "Prefer .ttf or run `amx font-convert <in.otf> -o <out.ttf>` (pack-project also auto-converts).",
                    )
                    break
            fc_el = el.find("fillColor")
            fc_val = fc_el.attrib.get("value", "") if fc_el is not None else ""
            if fc_val.startswith("#") and bgcolor.startswith("#"):
                try:
                    cinfo = check_color_contrast(fc_val, bgcolor)
                    if cinfo["contrastRatio"] < 4.5:
                        add_issue(
                            "warn", "LOW_CONTRAST_TEXT", lid, lbl, st,
                            f"<text id={lid}> ('{lbl}') fill {fc_val} vs scene bgcolor {bgcolor} has low WCAG contrast ({cinfo['contrastRatio']}:1, {cinfo['wcagGrade']}).",
                            "Use `amx palette` to pick a WCAG AA/AAA text color or place a darker card/shadow behind the text.",
                        )
                except Exception:
                    pass

        # 2. Check all animated <kf> blocks for easing-on-kf[0] and robotic linear transforms
        tr = el.find("transform")
        has_motion = False
        for parent_node in list(el.iter()):
            kfs = parent_node.findall("kf")
            if len(kfs) >= 2:
                kfs_sorted = sorted(kfs, key=lambda k: float(k.attrib.get("t", "0")))
                if "e" in kfs_sorted[0].attrib and all("e" not in k.attrib for k in kfs_sorted[1:]):
                    add_issue(
                        "error", "EASING_ON_KF0", lid, lbl, st,
                        f"Layer {lid} ('{lbl}') <{parent_node.tag}> puts e=\"...\" ONLY on kf[0]; AbsentMotion evaluates Ease(b.easing) on kf[i+1], so this motion renders linear.",
                        "Move e=\"cubicBezier ...\" onto the destination keyframe kf[i+1].",
                    )
                if parent_node.tag in ("location", "scale", "rotation", "tilt"):
                    has_motion = True
                    vals = [k.attrib.get("v", "") for k in kfs_sorted]
                    if len(set(vals)) >= 2 and all("e" not in k.attrib for k in kfs_sorted[1:]):
                        add_issue(
                            "warn", "LINEAR_TRANSFORM_MOTION", lid, lbl, st,
                            f"Layer {lid} ('{lbl}') animates <{parent_node.tag}> linearly with zero easing curves on destination keyframes.",
                            "Attach a mirrored Keyflow curve (`amx keyflow`) to destination keyframes kf[i+1].",
                        )
                if parent_node.tag == "location":
                    for k in kfs_sorted:
                        z = _parse_floats(k.attrib.get("v", "0,0,0"), 3, [0, 0, 0])[2]
                        if abs(z) > 1e-3:
                            uses_3d = True
        has_nonzero_z_or_tilt = False
        if tr is not None:
            loc_el = tr.find("location")
            if loc_el is not None and "value" in loc_el.attrib:
                if abs(_parse_floats(loc_el.attrib["value"], 3, [0, 0, 0])[2]) > 1e-3:
                    uses_3d = True
                    has_nonzero_z_or_tilt = True
            if loc_el is not None:
                for k in loc_el.findall("kf"):
                    if abs(_parse_floats(k.attrib.get("v", "0,0,0"), 3, [0, 0, 0])[2]) > 1e-3:
                        has_nonzero_z_or_tilt = True
            tilt_el = tr.find("tilt")
            if tilt_el is not None:
                if "value" in tilt_el.attrib and any(abs(v) > 1e-3 for v in _parse_floats(tilt_el.attrib["value"], 2, [0, 0])):
                    uses_3d = True
                    has_nonzero_z_or_tilt = True
                for k in tilt_el.findall("kf"):
                    if any(abs(v) > 1e-3 for v in _parse_floats(k.attrib.get("v", "0,0"), 2, [0, 0])):
                        uses_3d = True
                        has_nonzero_z_or_tilt = True
        if el.tag in ("shape", "text", "embedScene") and has_nonzero_z_or_tilt and el.attrib.get("threeD", "false").lower() != "true":
            add_issue(
                "warn", "MISSING_3D_FLAG", lid, lbl, st,
                f"Layer {lid} ('{lbl}') uses non-zero Z or <tilt> without threeD=\"true\"; AbsentMotion may flatten or mis-sort it in 3D space.",
                'Add threeD="true" on this layer (or `amx layer flags --three-d`).',
            )

        # 3. Missing absent.tiles on animated/rotated/zoomed-out media clips
        if el.tag == "shape" and el.attrib.get("fillType") == "media":
            need_tiles = False
            if tr is not None:
                rot_el = tr.find("rotation")
                sc_el = tr.find("scale")
                if rot_el is not None:
                    r0 = _eval_channel(rot_el, 0.0, 1, [0.0])[0]
                    r5 = _eval_channel(rot_el, 0.5, 1, [0.0])[0]
                    r1 = _eval_channel(rot_el, 1.0, 1, [0.0])[0]
                    if max(abs(r0), abs(r5), abs(r1)) > 0.5:
                        need_tiles = True
                if sc_el is not None:
                    for frac in (0.0, 0.5, 1.0):
                        sv = _eval_channel(sc_el, frac, 2, [1.0, 1.0])
                        if min(sv[0], sv[1]) < 0.99:
                            need_tiles = True
                if has_motion and _has_effect(el, "absent.oscillate") is not None:
                    need_tiles = True
            if need_tiles and _has_effect(el, "absent.tiles") is None and _has_effect(el, "absent.tile") is None:
                add_issue(
                    "warn", "MISSING_TILES_ON_MOTION", lid, lbl, st,
                    f"Media layer {lid} ('{lbl}') rotates or zooms out (<1.0) without absent.tiles (mirror=true); black corners may leak.",
                    "Add <effect id=\"absent.tiles\"> with zoom=1.0, mirror=true, sizing=2, sampleInset=0.875.",
                )

        # 4. Heavy stylized effects & blinding exposure checks
        for ef in el.findall("effect"):
            if ef.attrib.get("hidden", "false").lower() == "true":
                continue
            eid = ef.attrib.get("id", "")
            if eid in _HEAVY_STYLIZED_FX:
                # Check if static over long clip or idle at 0.0
                kfs_in_ef = ef.findall(".//kf")
                if not kfs_in_ef and dur > 1500:
                    add_issue(
                        "warn", "HEAVY_OR_IDLE_FX", lid, lbl, st,
                        f"Layer {lid} ('{lbl}') keeps heavy/stylized effect '{eid}' static for {dur}ms (risk of over-processed look or 4x slower CPU render).",
                        "Limit intense distortion/chromatic effects to short 3-8 frame transition windows or remove if idle at 0.0.",
                    )
            if eid == "absent.exposure":
                stops_p = _layer_prop(ef, "stops")
                if stops_p is not None:
                    vals = [
                        _eval_channel(stops_p, f, 1, [0.0])[0]
                        for f in (0.0, 0.25, 0.5, 0.75, 1.0)
                    ]
                    if max(vals) > 1.25 and sum(1 for v in vals if v > 1.25) >= 2 and dur > 400:
                        add_issue(
                            "warn", "BLINDING_EXPOSURE", lid, lbl, st,
                            f"Layer {lid} ('{lbl}') holds high absent.exposure stops (peak {max(vals):.2f}) across {dur}ms.",
                            "Keep rhythmic beat flash stops subtle (+0.25 to +0.8) and return to 0.0 within 100-200ms.",
                        )

    if uses_3d and not depth_order:
        add_issue(
            "error", "NO_DEPTH_ORDER", None, "scene", 0,
            "Scene uses 3D layers/camera/Z-depth but root <scene> is missing depthOrder=\"true\" (Z-sorting and 3D tilt will be ignored).",
            'Add depthOrder="true" to the root <scene> element.',
        )

    # --- Pass 2: Full-Timeline Coordinate & Geometry Simulation (0ms -> totalTime) ---
    step = max(50, int(sample_step_ms))
    sim_times = sorted(set(list(range(0, total_ms + 1, step)) + list(critical_times_ms)))

    def world_transform(layer: ET.Element, t_ms: float, depth: int = 0) -> Tuple[float, float, float, float, float, float]:
        """Returns (wx, wy, wz, wsx, wsy, wop) accumulating parent <nullobj> chain."""
        st = float(layer.attrib.get("startTime", "0"))
        et = float(layer.attrib.get("endTime", str(total_ms)))
        nt = _norm_time(t_ms, st, et)
        tr = layer.find("transform")
        loc = _eval_channel(tr.find("location") if tr is not None else None, nt, 3, [0.0, 0.0, 0.0])
        sc = _eval_channel(tr.find("scale") if tr is not None else None, nt, 2, [1.0, 1.0])
        op = _eval_channel(tr.find("opacity") if tr is not None else None, nt, 1, [1.0])[0]
        pid = layer.attrib.get("parent", "").strip()
        if pid and pid in by_id and depth < 16:
            px, py, pz, psx, psy, pop = world_transform(by_id[pid], t_ms, depth + 1)
            return (px + loc[0] * psx, py + loc[1] * psy, pz + loc[2], psx * sc[0], psy * sc[1], pop * op)
        return (loc[0], loc[1], loc[2], sc[0], sc[1], op)

    def active_camera(t_ms: float) -> Optional[Tuple[float, float, float, float]]:
        for l in layers:
            if l.tag == "camera":
                st = float(l.attrib.get("startTime", "0"))
                et = float(l.attrib.get("endTime", str(total_ms)))
                if st <= t_ms <= et:
                    cx, cy, cz, _, _, _ = world_transform(l, t_ms)
                    nt = _norm_time(t_ms, st, et)
                    fov = _eval_channel(l.find("fov"), nt, 1, [45.0])[0]
                    return (cx, cy, cz, fov)
        return None

    flagged_boxes_by_t: Dict[int, List[Tuple[float, float, float, float, str]]] = {}
    layer_vis_stats: Dict[str, Dict[str, Any]] = {}

    for t_ms in sim_times:
        cam = active_camera(t_ms)
        active_text_boxes: List[Tuple[str, str, Tuple[float, float, float, float]]] = []
        active_3d_planes: List[Tuple[str, str, float, Tuple[float, float, float, float]]] = []

        for l in layers:
            if l.tag not in ("shape", "text"):
                continue
            st = float(l.attrib.get("startTime", "0"))
            et = float(l.attrib.get("endTime", str(total_ms)))
            if not (st <= t_ms < et or (t_ms == total_ms and et == total_ms)):
                continue
            # Skip adjustment layers (absent.backdrop) from foreground geometry alarms
            if _has_effect(l, "absent.backdrop") is not None:
                continue

            lid = l.attrib.get("id", "?")
            lbl = l.attrib.get("label", l.tag)
            wx, wy, wz, wsx, wsy, wop = world_transform(l, t_ms)
            if wop <= 0.03 or abs(wsx) < 1e-3 or abs(wsy) < 1e-3:
                continue

            nt = _norm_time(t_ms, st, et)
            lstat = layer_vis_stats.setdefault(lid, {
                "label": lbl,
                "parent": l.attrib.get("parent", "").strip(),
                "active_frames": 0,
                "double_offset_frames": 0,
                "double_offset_sample": None,
                "best_vis_ratio": -1.0,
                "best_vis_canvas_cov": 0.0,
                "worst_sample": None,
                "best_sample": None,
            })
            lstat["active_frames"] += 1

            # Track double-offset parent pattern across active frames (avoids false positives on slide-ins)
            pid = lstat["parent"]
            if pid and pid in by_id:
                tr_local = l.find("transform")
                loc_local = _eval_channel(tr_local.find("location") if tr_local is not None else None, nt, 3, [0.0, 0.0, 0.0])
                p_wx, p_wy, _, _, _, _ = world_transform(by_id[pid], t_ms)
                if (
                    abs(p_wx - W / 2.0) <= W * 0.15
                    and abs(p_wy - H / 2.0) <= H * 0.15
                    and abs(loc_local[0] - W / 2.0) <= W * 0.15
                    and abs(loc_local[1] - H / 2.0) <= H * 0.15
                ):
                    lstat["double_offset_frames"] += 1
                    if lstat["double_offset_sample"] is None:
                        lstat["double_offset_sample"] = (int(t_ms), p_wx, p_wy, loc_local[0], loc_local[1], wx, wy)

            # Project through active 3D camera if layer is threeD="true" and depthOrder is enabled
            proj_x, proj_y, proj_s = wx, wy, 1.0
            is_3d_layer = depth_order and (l.attrib.get("threeD", "false").lower() == "true" or abs(wz) > 1e-3)
            if cam is not None and is_3d_layer:
                cam_x, cam_y, cam_z, fov = cam
                dz = wz - cam_z
                if dz <= 10.0:
                    add_issue(
                        "warn", "OFFSCREEN_LAYER", lid, lbl, int(t_ms),
                        f"3D layer {lid} ('{lbl}') is behind camera (z={wz:.1f} <= cam_z={cam_z:.1f}) at {t_ms}ms.",
                        "Keep 3D layer z > camera z + 100.",
                    )
                    continue
                if dz < 120.0:
                    add_issue(
                        "warn", "NEAR_PLANE_POP", lid, lbl, int(t_ms),
                        f"3D layer {lid} ('{lbl}') is dangerously close to camera lens (dz={dz:.1f}px < 120px) at {t_ms}ms, causing extreme scale pop.",
                        "Keep 3D layer z at least 150+ units in front of camera z.",
                    )
                focal = (H / 2.0) / max(0.05, math.tan(math.radians(max(5.0, min(160.0, fov)) / 2.0)))
                proj_s = focal / dz
                proj_x = W / 2.0 + (wx - cam_x) * proj_s
                proj_y = H / 2.0 + (wy - cam_y) * proj_s

            # Estimate bounding box (x0, y0, x1, y1)
            if l.tag == "shape":
                sz_el = _layer_prop(l, "size")
                if sz_el is None:
                    continue
                hw, hh = _eval_channel(sz_el, nt, 2, [100.0, 100.0])
                ew = abs(hw * wsx * proj_s)
                eh = abs(hh * wsy * proj_s)
                bbox = (proj_x - ew, proj_y - eh, proj_x + ew, proj_y + eh)
            else:
                # <text>: AM points -> px = size * 3 unless textMetrics="pixel"
                raw_sz = float(l.attrib.get("size", "18.0"))
                px_sz = raw_sz if l.attrib.get("textMetrics", "") == "pixel" else raw_sz * 3.0
                content_el = l.find("content")
                txt = (content_el.text or "").strip() if content_el is not None else ""
                wrap_w = float(l.attrib.get("wrapWidth", str(W * 0.85)))
                est_w, est_h = _measure_text_px(l, txt, px_sz, wrap_w)
                ew = abs((est_w / 2.0) * wsx * proj_s)
                eh = abs((est_h / 2.0) * wsy * proj_s)
                bbox = (proj_x - ew, proj_y - eh, proj_x + ew, proj_y + eh)
                active_text_boxes.append((lid, lbl, bbox))

            if is_3d_layer:
                active_3d_planes.append((lid, lbl, wz, bbox))

            x0, y0, x1, y1 = bbox
            box_area = max(1e-6, (x1 - x0) * (y1 - y0))
            vis_w = max(0.0, min(W, x1) - max(0.0, x0))
            vis_h = max(0.0, min(H, y1) - max(0.0, y0))
            vis_area = vis_w * vis_h
            vis_ratio = vis_area / box_area
            canvas_cov = vis_area / max(1.0, float(W * H))
            if vis_ratio > lstat["best_vis_ratio"]:
                lstat["best_vis_ratio"] = vis_ratio
                lstat["best_vis_canvas_cov"] = canvas_cov
                lstat["best_sample"] = (int(t_ms), proj_x, proj_y, bbox)
            if lstat["worst_sample"] is None:
                lstat["worst_sample"] = (int(t_ms), proj_x, proj_y, bbox)

            if x1 < 0 or x0 > W or y1 < 0 or y0 > H:
                continue

            if l.tag == "text":
                # Edge clipping & TikTok/Reels safe-zone check on <text>
                clipped_sides = []
                if x0 < W * 0.03:
                    clipped_sides.append("left")
                if x1 > W * 0.97:
                    clipped_sides.append("right")
                if y0 < H * 0.03:
                    clipped_sides.append("top")
                if y1 > H * 0.97:
                    clipped_sides.append("bottom")
                if clipped_sides:
                    add_issue(
                        "warn", "EDGE_CLIP_OR_SAFEZONE", lid, lbl, int(t_ms),
                        f"<text id={lid}> ('{lbl}') clips near {', '.join(clipped_sides)} edge at {t_ms}ms (bbox={[round(v) for v in bbox]}).",
                        "Reduce font size, narrow wrapWidth, or re-center <location> inside 8% margin.",
                        bbox=bbox,
                    )
                    flagged_boxes_by_t.setdefault(int(t_ms), []).append((x0, y0, x1, y1, f"CLIP #{lid}"))
                elif plat in ("tiktok", "reels"):
                    if y1 > H * 0.80 or y0 < H * 0.10 or (x1 > W * 0.85 and y1 > H * 0.42):
                        add_issue(
                            "warn", "EDGE_CLIP_OR_SAFEZONE", lid, lbl, int(t_ms),
                            f"<text id={lid}> ('{lbl}') enters {plat.upper()} UI overlay danger zone at {t_ms}ms (bbox={[round(v) for v in bbox]}).",
                            f"Keep {plat.upper()} titles inside y=[{int(H*0.10)}..{int(H*0.80)}] and x<={int(W*0.85)}.",
                            bbox=bbox,
                        )
                        flagged_boxes_by_t.setdefault(int(t_ms), []).append((x0, y0, x1, y1, f"SAFE #{lid}"))

        # Text-to-text overlap detection (ignore intentional 2-layer crisp text outline stacks at identical location+content)
        for i in range(len(active_text_boxes)):
            id1, lb1, b1 = active_text_boxes[i]
            c1 = (by_id[id1].findtext("content") or "").strip() if id1 in by_id else ""
            for j in range(i + 1, len(active_text_boxes)):
                id2, lb2, b2 = active_text_boxes[j]
                c2 = (by_id[id2].findtext("content") or "").strip() if id2 in by_id else ""
                if c1 and c1 == c2:
                    continue  # intentional two-layer outline/shadow stack
                ix0, iy0 = max(b1[0], b2[0]), max(b1[1], b2[1])
                ix1, iy1 = min(b1[2], b2[2]), min(b1[3], b2[3])
                if ix1 > ix0 + 8 and iy1 > iy0 + 8:
                    add_issue(
                        "warn", "TEXT_OVERLAP", f"{id1}+{id2}", f"{lb1} vs {lb2}", int(t_ms),
                        f"Active <text> layers {id1} ('{lb1}') and {id2} ('{lb2}') overlap at {t_ms}ms.",
                        "Separate their Y positions or stagger their startTime/endTime windows.",
                        bbox=(ix0, iy0, ix1, iy1),
                    )
                    flagged_boxes_by_t.setdefault(int(t_ms), []).append((ix0, iy0, ix1, iy1, f"OVLP {id1}/{id2}"))

        # 3D Z-fighting detection when depthOrder="true" (two overlapping 3D planes at identical Z)
        if depth_order and len(active_3d_planes) >= 2:
            for i in range(len(active_3d_planes)):
                id1, lb1, z1, b1 = active_3d_planes[i]
                for j in range(i + 1, len(active_3d_planes)):
                    id2, lb2, z2, b2 = active_3d_planes[j]
                    if abs(z1 - z2) > 0.5:
                        continue
                    el1, el2 = by_id.get(id1), by_id.get(id2)
                    if el1 is not None and el2 is not None and el1.tag == "text" and el2.tag == "text":
                        c1 = (el1.findtext("content") or "").strip()
                        c2 = (el2.findtext("content") or "").strip()
                        if c1 and c1 == c2:
                            continue
                    ix0, iy0 = max(b1[0], b2[0]), max(b1[1], b2[1])
                    ix1, iy1 = min(b1[2], b2[2]), min(b1[3], b2[3])
                    if ix1 > ix0 + 12 and iy1 > iy0 + 12:
                        add_issue(
                            "warn", "Z_FIGHTING_3D", f"{id1}+{id2}", f"{lb1} vs {lb2}", int(t_ms),
                            f"3D layers {id1} ('{lb1}') and {id2} ('{lb2}') overlap at identical depth z={z1:.1f} at {t_ms}ms (risk of Z-fighting when camera tilts).",
                            "Separate their Z depths by at least 2-10 units (e.g. z=0 and z=-5).",
                            bbox=(ix0, iy0, ix1, iy1),
                        )

    # Lifecycle-aware visibility & double-offset evaluation (never false-alarms on slide-in/slide-out animations)
    for lid, st_info in layer_vis_stats.items():
        lbl = st_info["label"]
        pid = st_info["parent"]
        n_act = max(1, st_info["active_frames"])
        if st_info["double_offset_frames"] / n_act >= 0.50 and st_info["double_offset_sample"] is not None:
            t_d, p_wx, p_wy, lx, ly, wx, wy = st_info["double_offset_sample"]
            add_issue(
                "error", "DOUBLE_OFFSET_PARENT", lid, lbl, t_d,
                f"Layer {lid} ('{lbl}') is parented to #{pid} at canvas center ({p_wx:.0f},{p_wy:.0f}) AND keeps local location=({lx:.0f},{ly:.0f}), double-offsetting world center to ({wx:.0f},{wy:.0f}).",
                "Child of a centered <nullobj> uses RELATIVE coordinates: set <location value=\"0.0,0.0,0.0\"/> to center on parent.",
            )
        best_vis = st_info["best_vis_ratio"]
        if best_vis < 0.0:
            continue
        if best_vis <= 1e-6 and st_info["worst_sample"] is not None:
            t_o, px, py, bbox = st_info["worst_sample"]
            hint = "Child of <nullobj> uses RELATIVE coordinates (0,0,0 = parent center); check for double offset." if pid else "Move <location> back inside canvas bounds."
            add_issue(
                "error", "OFFSCREEN_LAYER", lid, lbl, t_o,
                f"Layer {lid} ('{lbl}') stays completely off-screen for its entire active lifetime (center=({px:.0f},{py:.0f}), canvas={W}x{H}).",
                hint,
                bbox=bbox,
            )
            flagged_boxes_by_t.setdefault(t_o, []).append((*bbox, f"OFF #{lid}"))
        elif best_vis < 0.50 and st_info["best_vis_canvas_cov"] < 0.65 and st_info["best_sample"] is not None:
            t_m, px, py, bbox = st_info["best_sample"]
            off_pct = (1.0 - best_vis) * 100.0
            hint = "Child of <nullobj> uses RELATIVE coordinates (0,0,0 = parent center); check for double offset." if pid else "Re-center <location> inside canvas bounds."
            add_issue(
                "warn", "MOSTLY_OFFSCREEN", lid, lbl, t_m,
                f"Layer {lid} ('{lbl}') never exceeds {best_vis * 100:.0f}% visibility ({off_pct:.0f}% clipped outside {W}x{H} canvas even at its best frame, center=({px:.0f},{py:.0f}), bbox={[round(v) for v in bbox]}).",
                hint,
                bbox=bbox,
            )
            flagged_boxes_by_t.setdefault(t_m, []).append((*bbox, f"CLIP {int(off_pct)}% #{lid}"))

    # --- Pass 2b: Motion kinematics (velocity continuity, hard stops, beat sync, energy match) ---
    motion_report: Optional[Dict[str, Any]] = None
    if motion:
        from .kinematics import analyze_motion

        k_issues, motion_report = analyze_motion(
            scene_path,
            media_dir=media_dir,
            audio=audio,
            beats_json=beats_json,
            use_audio=use_audio,
        )
        issues.extend(k_issues)

    # --- Pass 3: Optional Full-Timeline Visual Pixel Audit + Annotated QA Sheet ---
    visual_report: Optional[Dict[str, Any]] = None
    if visual:
        import tempfile
        from PIL import Image, ImageDraw
        from .cli import _prepare_scene_for_render, ensure_effects_file, find_render_bin
        from .render_cache import render_frames_cached

        # Pick timestamps covering every flagged moment + even coverage across entire duration
        cap = max(4, min(24, int(max_frames)))
        issue_times = sorted({int(it["timeMs"]) for it in issues if it.get("timeMs") is not None})
        even_times = [int(round(total_ms * i / max(1, cap - 1))) for i in range(cap)]
        picked: List[int] = []
        for t in issue_times + even_times:
            t_clamped = max(0, min(total_ms, t))
            if all(abs(t_clamped - ex) >= max(80, total_ms // (cap * 2)) for ex in picked):
                picked.append(t_clamped)
            if len(picked) >= cap:
                break
        picked.sort()
        times_ms = [float(t) for t in picked]
        times_sec = [round(t / 1000.0, 3) for t in picked]

        render_bin = find_render_bin()
        eff_txt = ensure_effects_file()
        bg_hex = bgcolor.lstrip("#").upper()
        if len(bg_hex) == 6:
            bg_hex = "FF" + bg_hex
        elif len(bg_hex) != 8:
            bg_hex = "FF000000"

        with tempfile.TemporaryDirectory(prefix="amx_audit_vis_") as td:
            scene_use = _prepare_scene_for_render(scene_path, Path(td), False)
            paths, stats = render_frames_cached(
                bin_path=render_bin,
                effects_path=eff_txt,
                scene_path=scene_use,
                timestamps_ms=times_ms,
                width=W,
                height=H,
                bg_hex=bg_hex,
                fast_blur=False,
                media_dir=media_dir,
                extra_effects=[extra_effects] if extra_effects else None,
                quiet=True,
                workers=max(1, int(workers)),
            )
            frames = list(zip(times_sec, paths))
            pixel_issues_by_t: Dict[int, List[str]] = {}
            for t_sec, png_p in frames:
                t_ms = int(round(t_sec * 1000.0))
                p_issues = _analyze_frame_pixels(png_p, t_ms)
                for pi in p_issues:
                    issues.append(pi)
                    pixel_issues_by_t.setdefault(t_ms, []).append(pi["code"])

            sheet_path_str = None
            if out_sheet and frames:
                cols = min(4, len(frames))
                tile_w = 340
                first = Image.open(frames[0][1]).convert("RGB")
                tile_h = max(64, int(round(tile_w * first.height / max(1, first.width))))
                rows = math.ceil(len(frames) / cols)
                canvas = Image.new("RGB", (cols * tile_w, rows * tile_h), (14, 14, 18))
                draw = ImageDraw.Draw(canvas)
                for idx, (t_sec, fp) in enumerate(frames):
                    t_ms = int(round(t_sec * 1000.0))
                    r_i, c_i = divmod(idx, cols)
                    x, y = c_i * tile_w, r_i * tile_h
                    im = Image.open(fp).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
                    boxes: List[Tuple[float, float, float, float, str]] = []
                    for bt, blist in flagged_boxes_by_t.items():
                        if abs(bt - t_ms) <= 150:
                            boxes.extend(blist)
                    p_codes = pixel_issues_by_t.get(t_ms, [])
                    badge = ",".join(p_codes[:2]) if p_codes else (f"{len(boxes)} GEOM WARN" if boxes else None)
                    guided = draw_guides_on_pil(im, mode=guide_mode, flagged_boxes=boxes or None, src_width=W, src_height=H, badge=badge)
                    canvas.paste(guided, (x, y))
                    draw.rectangle([x + 4, y + 4, x + 120, y + 24], fill=(0, 0, 0))
                    draw.text((x + 8, y + 8), f"{t_sec:.2f}s ({t_ms}ms)", fill=(255, 255, 255))
                out_sheet = Path(out_sheet)
                out_sheet.parent.mkdir(parents=True, exist_ok=True)
                canvas.save(out_sheet)
                sheet_path_str = str(out_sheet)

            visual_report = {
                "framesSampled": len(frames),
                "timesSec": times_sec,
                "cacheHits": stats.get("hits", 0),
                "cacheMisses": stats.get("rendered", 0),
                "guideMode": guide_mode,
                "sheetPath": sheet_path_str,
            }

    err_count = sum(1 for it in issues if it["severity"] == "error")
    warn_count = sum(1 for it in issues if it["severity"] == "warn")
    return {
        "scene": str(scene_path),
        "canvas": [W, H],
        "fps": fps,
        "totalTimeMs": total_ms,
        "platform": plat,
        "timestampsSimulated": len(sim_times),
        "pass": err_count == 0 and warn_count == 0,
        "errors": err_count,
        "warnings": warn_count,
        "issueCount": len(issues),
        "issues": issues,
        "motion": motion_report,
        "visualAudit": visual_report,
    }
