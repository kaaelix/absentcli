"""Bidirectional Keyflow (.kf) <-> AbsentMotion (.xml / .amproj) <-> Alight Motion Official compiler.

Clean-room specification calibrated against Keyflow v1.3-v1.7 project archives:
- `.kf` is a ZIP archive containing `manifest.json`, `project.json`, `fonts/*`, `media/*`, and `thumbnail.jpg`.
- `project.json["layers"]` is ordered TOP-TO-BOTTOM (index 0 draws in front; `ADJUSTMENT` affects layers below it).
  AbsentMotion `<scene>` children are ordered BOTTOM-TO-TOP, so layer order reverses on import/export.
- Keyflow coordinates: `(tx, ty)` is the top-left corner of the layer's intrinsic box `(w, h)` relative to canvas
  center (for root layers) or parent anchor center (for child layers). `NULL` has a virtual `200x200` box (`tx=-100, ty=-100`
  at rest). Anchor center offset is `(tx + w * ax, ty + h * ay)`.
- Keyflow 3D space: `+Z` moves closer to the camera, `-Z` recedes into depth (`Z_am = -Z_kf`); Euler `(rotateX, rotateY)`
  maps directly to AbsentMotion `<tilt value="rotateX,rotateY"/>`.
- Keyflow typography: pixel font height is `fontSize * textPxPerUnit` (`default 2.75`), while AbsentMotion/Alight Motion
  `<text size="...">` uses AM points (`px = size * 3.0`), giving `size_am = (fontSize * textPxPerUnit) / 3.0`.
- Keyflow bezier keyframes split segment handles across endpoints: `kf[k]` holds `(i="BEZIER", eox, eoy)` and
  `kf[k+1]` holds `(eix, eiy)`. AbsentMotion stores `e="cubicBezier eox eoy eix eiy"` on destination `kf[k+1]`.
"""

from __future__ import annotations

import io
import json
import math
import re
import shutil
import time
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .effects_db import get_effect_schema, load_all_effects


# ---------------------------------------------------------------------------
# Color, Blend, Easing, and Coordinate Helpers
# ---------------------------------------------------------------------------

def _int_to_argb_hex(val: Any, default: str = "#ffffffff") -> str:
    if isinstance(val, str):
        s = val.strip()
        if s.startswith("#"):
            if len(s) == 7:
                return f"#ff{s[1:].lower()}"
            if len(s) == 9:
                return s.lower()
        try:
            ival = int(float(s))
            return f"#{ival & 0xFFFFFFFF:08x}"
        except ValueError:
            return default
    if isinstance(val, (int, float)):
        return f"#{int(val) & 0xFFFFFFFF:08x}"
    return default


def _argb_hex_to_int(hex_str: str, default: int = 0xFFFFFFFF) -> int:
    """Convert #AARRGGBB hex string to unsigned 32-bit ARGB int (matching Keyflow optLong)."""
    s = str(hex_str or "").strip().lstrip("#")
    if len(s) == 6:
        s = "ff" + s
    if len(s) != 8:
        return default
    try:
        return int(s, 16) & 0xFFFFFFFF
    except ValueError:
        return default


def _kf_v_contour_to_svg_d(
    v_list: List[Any],
    closed: bool = True,
    shift_x: float = 0.0,
    shift_y: float = 0.0,
) -> str:
    """Convert Keyflow VECTOR contour flat `[x, y, inX, inY, outX, outY, ...]` vertices into SVG path `d`."""
    n_pts = len(v_list) // 6
    if n_pts <= 0:
        return ""
    pts: List[Tuple[float, float, float, float, float, float]] = []
    for k in range(n_pts):
        b = k * 6
        pts.append((
            float(v_list[b]) - shift_x,
            float(v_list[b + 1]) - shift_y,
            float(v_list[b + 2]),
            float(v_list[b + 3]),
            float(v_list[b + 4]),
            float(v_list[b + 5]),
        ))
    segs: List[str] = [f"M {pts[0][0]:.3f} {pts[0][1]:.3f}"]
    for k in range(1, n_pts):
        px, py, _, _, pox, poy = pts[k - 1]
        cx, cy, cix, ciy, _, _ = pts[k]
        if abs(pox) < 1e-4 and abs(poy) < 1e-4 and abs(cix) < 1e-4 and abs(ciy) < 1e-4:
            segs.append(f"L {cx:.3f} {cy:.3f}")
        else:
            segs.append(
                f"C {px + pox:.3f} {py + poy:.3f} {cx + cix:.3f} {cy + ciy:.3f} {cx:.3f} {cy:.3f}"
            )
    if closed and n_pts >= 2:
        lx, ly, _, _, lox, loy = pts[-1]
        fx, fy, fix, fiy, _, _ = pts[0]
        if abs(lox) > 1e-4 or abs(loy) > 1e-4 or abs(fix) > 1e-4 or abs(fiy) > 1e-4:
            segs.append(
                f"C {lx + lox:.3f} {ly + loy:.3f} {fx + fix:.3f} {fy + fiy:.3f} {fx:.3f} {fy:.3f}"
            )
        segs.append("Z")
    return " ".join(segs)


def _svg_d_to_kf_contours(d_str: str, default_closed: bool = True) -> List[Dict[str, Any]]:
    """Convert an SVG path `d` string into Keyflow `VECTOR` contours (`[{closed, v:[x,y,inX,inY,outX,outY,...]}]`)."""
    import re as _re
    tokens = _re.findall(r"[A-Za-z]|[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?", d_str or "")
    if not tokens:
        return []

    contours: List[Dict[str, Any]] = []
    # vertices stored as [x, y, in_dx, in_dy, out_dx, out_dy]
    verts: List[List[float]] = []
    closed_flag = default_closed
    cx, cy = 0.0, 0.0
    sx, sy = 0.0, 0.0
    prev_cp2: Optional[tuple[float, float]] = None
    prev_qcp: Optional[tuple[float, float]] = None

    def _flush(is_closed: bool) -> None:
        nonlocal verts
        if not verts:
            return
        if is_closed and len(verts) > 1:
            dx = verts[-1][0] - verts[0][0]
            dy = verts[-1][1] - verts[0][1]
            if (dx * dx + dy * dy) < 1e-4:
                verts[0][2] = verts[-1][2]
                verts[0][3] = verts[-1][3]
                verts.pop()
        flat: List[float] = []
        for v in verts:
            flat.extend([round(c, 3) for c in v])
        contours.append({"closed": bool(is_closed), "v": flat})
        verts = []

    def _add_line(x: float, y: float) -> None:
        nonlocal cx, cy
        if not verts:
            verts.append([cx, cy, 0.0, 0.0, 0.0, 0.0])
        verts.append([x, y, 0.0, 0.0, 0.0, 0.0])
        cx, cy = x, y

    def _add_cubic(x1: float, y1: float, x2: float, y2: float, x: float, y: float) -> None:
        nonlocal cx, cy, prev_cp2
        if not verts:
            verts.append([cx, cy, 0.0, 0.0, 0.0, 0.0])
        verts[-1][4] = x1 - cx
        verts[-1][5] = y1 - cy
        verts.append([x, y, x2 - x, y2 - y, 0.0, 0.0])
        cx, cy = x, y
        prev_cp2 = (x2, y2)

    def _add_arc(rx: float, ry: float, phi_deg: float, fA: float, fS: float, x2: float, y2: float) -> None:
        nonlocal cx, cy, prev_cp2
        x1, y1 = cx, cy
        if abs(x1 - x2) < 1e-6 and abs(y1 - y2) < 1e-6:
            return
        rx, ry = abs(rx), abs(ry)
        if rx < 1e-6 or ry < 1e-6:
            _add_line(x2, y2)
            return
        phi = math.radians(phi_deg % 360.0)
        cosphi, sinphi = math.cos(phi), math.sin(phi)
        dx2 = (x1 - x2) * 0.5
        dy2 = (y1 - y2) * 0.5
        x1p = cosphi * dx2 + sinphi * dy2
        y1p = -sinphi * dx2 + cosphi * dy2
        lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
        if lam > 1.0:
            sl = math.sqrt(lam)
            rx *= sl
            ry *= sl
        rx2, ry2 = rx * rx, ry * ry
        x1p2, y1p2 = x1p * x1p, y1p * y1p
        num = max(0.0, rx2 * ry2 - rx2 * y1p2 - ry2 * x1p2)
        den = rx2 * y1p2 + ry2 * x1p2
        fac = math.sqrt(num / den) if den > 1e-12 else 0.0
        if (fA > 0.5) == (fS > 0.5):
            fac = -fac
        cxp = fac * rx * y1p / ry
        cyp = -fac * ry * x1p / rx
        cx_abs = cosphi * cxp - sinphi * cyp + (x1 + x2) * 0.5
        cy_abs = sinphi * cxp + cosphi * cyp + (y1 + y2) * 0.5

        def _vec_ang(ux: float, uy: float, vx: float, vy: float) -> float:
            dot = max(-1.0, min(1.0, (ux * vx + uy * vy) / max(1e-12, math.hypot(ux, uy) * math.hypot(vx, vy))))
            ang = math.acos(dot)
            return -ang if (ux * vy - uy * vx) < 0.0 else ang

        ux, uy = (x1p - cxp) / rx, (y1p - cyp) / ry
        vx, vy = (-x1p - cxp) / rx, (-y1p - cyp) / ry
        theta1 = _vec_ang(1.0, 0.0, ux, uy)
        dtheta = _vec_ang(ux, uy, vx, vy)
        if fS < 0.5 and dtheta > 0.0:
            dtheta -= 2.0 * math.pi
        elif fS >= 0.5 and dtheta < 0.0:
            dtheta += 2.0 * math.pi
        segs = max(1, int(math.ceil(abs(dtheta) / (math.pi * 0.5))))
        delta = dtheta / segs
        t = (4.0 / 3.0) * math.tan(delta * 0.25)
        for s_i in range(segs):
            a0 = theta1 + s_i * delta
            a1 = a0 + delta
            ca0, sa0 = math.cos(a0), math.sin(a0)
            ca1, sa1 = math.cos(a1), math.sin(a1)
            ep1x, ep1y = ca0 - t * sa0, sa0 + t * ca0
            ep2x, ep2y = ca1 + t * sa1, sa1 - t * ca1
            epx, epy = ca1, sa1
            p1x = cosphi * (rx * ep1x) - sinphi * (ry * ep1y) + cx_abs
            p1y = sinphi * (rx * ep1x) + cosphi * (ry * ep1y) + cy_abs
            p2x = cosphi * (rx * ep2x) - sinphi * (ry * ep2y) + cx_abs
            p2y = sinphi * (rx * ep2x) + cosphi * (ry * ep2y) + cy_abs
            px = cosphi * (rx * epx) - sinphi * (ry * epy) + cx_abs
            py = sinphi * (rx * epx) + cosphi * (ry * epy) + cy_abs
            _add_cubic(p1x, p1y, p2x, p2y, px, py)
        prev_cp2 = None

    i = 0
    cmd = ""
    n_tok = len(tokens)
    while i < n_tok:
        tk = tokens[i]
        if tk.isalpha():
            cmd = tk
            i += 1
            if cmd in ("Z", "z"):
                _flush(True)
                cx, cy = sx, sy
                prev_cp2 = None
                prev_qcp = None
                closed_flag = default_closed
            continue
        if not cmd:
            i += 1
            continue
        rel = cmd.islower()
        ucmd = cmd.upper()

        def _f() -> float:
            nonlocal i
            val = float(tokens[i])
            i += 1
            return val

        try:
            if ucmd == "M":
                if verts:
                    _flush(False)
                x, y = _f(), _f()
                if rel and contours:
                    x += cx
                    y += cy
                elif rel and not contours and (cx != 0.0 or cy != 0.0):
                    x += cx
                    y += cy
                cx, cy = x, y
                sx, sy = x, y
                verts = [[cx, cy, 0.0, 0.0, 0.0, 0.0]]
                prev_cp2 = None
                prev_qcp = None
                cmd = "l" if rel else "L"
            elif ucmd == "L":
                x, y = _f(), _f()
                if rel:
                    x += cx
                    y += cy
                _add_line(x, y)
                prev_cp2 = None
                prev_qcp = None
            elif ucmd == "H":
                x = _f() + (cx if rel else 0.0)
                _add_line(x, cy)
                prev_cp2 = None
                prev_qcp = None
            elif ucmd == "V":
                y = _f() + (cy if rel else 0.0)
                _add_line(cx, y)
                prev_cp2 = None
                prev_qcp = None
            elif ucmd == "C":
                x1, y1, x2, y2, x, y = _f(), _f(), _f(), _f(), _f(), _f()
                if rel:
                    x1 += cx; y1 += cy; x2 += cx; y2 += cy; x += cx; y += cy
                _add_cubic(x1, y1, x2, y2, x, y)
                prev_qcp = None
            elif ucmd == "S":
                x2, y2, x, y = _f(), _f(), _f(), _f()
                if rel:
                    x2 += cx; y2 += cy; x += cx; y += cy
                if prev_cp2 is not None:
                    x1, y1 = 2.0 * cx - prev_cp2[0], 2.0 * cy - prev_cp2[1]
                else:
                    x1, y1 = cx, cy
                _add_cubic(x1, y1, x2, y2, x, y)
                prev_qcp = None
            elif ucmd == "Q":
                qx, qy, x, y = _f(), _f(), _f(), _f()
                if rel:
                    qx += cx; qy += cy; x += cx; y += cy
                x1 = cx + (2.0 / 3.0) * (qx - cx)
                y1 = cy + (2.0 / 3.0) * (qy - cy)
                x2 = x + (2.0 / 3.0) * (qx - x)
                y2 = y + (2.0 / 3.0) * (qy - y)
                _add_cubic(x1, y1, x2, y2, x, y)
                prev_qcp = (qx, qy)
                prev_cp2 = None
            elif ucmd == "T":
                x, y = _f(), _f()
                if rel:
                    x += cx; y += cy
                if prev_qcp is not None:
                    qx, qy = 2.0 * cx - prev_qcp[0], 2.0 * cy - prev_qcp[1]
                else:
                    qx, qy = cx, cy
                x1 = cx + (2.0 / 3.0) * (qx - cx)
                y1 = cy + (2.0 / 3.0) * (qy - cy)
                x2 = x + (2.0 / 3.0) * (qx - x)
                y2 = y + (2.0 / 3.0) * (qy - y)
                _add_cubic(x1, y1, x2, y2, x, y)
                prev_qcp = (qx, qy)
                prev_cp2 = None
            elif ucmd == "A":
                rx, ry, phi_deg, fA, fS, x, y = _f(), _f(), _f(), _f(), _f(), _f(), _f()
                if rel:
                    x += cx; y += cy
                _add_arc(rx, ry, phi_deg, fA, fS, x, y)
                prev_qcp = None
            else:
                i += 1
        except (IndexError, ValueError):
            break
    if verts:
        _flush(False if not default_closed else closed_flag)
    return contours


def _rgb_floats_to_hex(r: Any, g: Any, b: Any, a: float = 1.0) -> str:
    def _c(x: Any) -> int:
        try:
            fv = float(x)
        except (TypeError, ValueError):
            fv = 1.0
        if fv > 1.001:
            return max(0, min(255, int(round(fv))))
        return max(0, min(255, int(round(fv * 255.0))))
    ai = max(0, min(255, int(round(a * 255.0))))
    return f"#{ai:02x}{_c(r):02x}{_c(g):02x}{_c(b):02x}"


# Includes English & localized (Indonesian, etc.) blend mode labels emitted by Keyflow Android
KF_TO_AM_BLEND: Dict[str, str] = {
    "normal": "normal",
    "darken": "darken",
    "gelapkan": "darken",
    "multiply": "multiply",
    "perbanyak": "multiply",
    "gandakan": "multiply",
    "color burn": "color-burn",
    "color-burn": "color-burn",
    "linear burn": "linear-burn",
    "linear-burn": "linear-burn",
    "darker color": "darker-color",
    "lighten": "lighten",
    "terangkan": "lighten",
    "screen": "screen",
    "layar": "screen",
    "color dodge": "color-dodge",
    "color-dodge": "color-dodge",
    "linear dodge": "linear-dodge",
    "linear dodge (add)": "linear-dodge",
    "linear-dodge": "linear-dodge",
    "add": "linear-dodge",
    "tambah": "linear-dodge",
    "lighter color": "lighter-color",
    "overlay": "overlay",
    "hamparan": "overlay",
    "soft light": "soft-light",
    "soft-light": "soft-light",
    "cahaya lembut": "soft-light",
    "hard light": "hard-light",
    "hard-light": "hard-light",
    "cahaya keras": "hard-light",
    "vivid light": "vivid-light",
    "linear light": "linear-light",
    "pin light": "pin-light",
    "difference": "difference",
    "perbedaan": "difference",
    "exclusion": "exclusion",
    "pengecualian": "exclusion",
    "subtract": "subtract",
    "kurangi": "subtract",
    "divide": "divide",
    "bagi": "divide",
    "hue": "hue",
    "rona": "hue",
    "saturation": "saturation",
    "saturasi": "saturation",
    "color": "color",
    "warna": "color",
    "luminosity": "luminance",
    "luminance": "luminance",
    "luminositas": "luminance",
}

AM_TO_KF_BLEND: Dict[str, str] = {
    "normal": "Normal",
    "darken": "Darken",
    "multiply": "Multiply",
    "color-burn": "Color Burn",
    "linear-burn": "Linear Burn",
    "lighten": "Lighten",
    "screen": "Screen",
    "color-dodge": "Color Dodge",
    "linear-dodge": "Linear Dodge",
    "add": "Linear Dodge",
    "overlay": "Overlay",
    "soft-light": "Soft Light",
    "hard-light": "Hard Light",
    "vivid-light": "Vivid Light",
    "linear-light": "Linear Light",
    "pin-light": "Pin Light",
    "difference": "Difference",
    "exclusion": "Exclusion",
    "subtract": "Subtract",
    "divide": "Divide",
    "hue": "Hue",
    "saturation": "Saturation",
    "color": "Color",
    "luminance": "Luminosity",
}


def _parse_ratio_resolution(ratio: str, res: str) -> Tuple[int, int]:
    res_s = str(res or "1080p").lower().strip()
    base = 1080
    if "2160" in res_s or "4k" in res_s:
        base = 2160
    elif "1440" in res_s or "2k" in res_s:
        base = 1440
    elif "720" in res_s:
        base = 720
    elif "540" in res_s:
        base = 540
    elif "480" in res_s:
        base = 480

    rat = str(ratio or "16:9").strip()
    m = re.match(r"^(\d+(?:\.\d+)?)\s*[:x/]\s*(\d+(?:\.\d+)?)$", rat)
    if m:
        rw, rh = float(m.group(1)), float(m.group(2))
        if rw > 0 and rh > 0:
            if rw >= rh:
                h = base
                w = int(round(base * rw / rh / 2.0)) * 2
            else:
                w = base
                h = int(round(base * rh / rw / 2.0)) * 2
            return w, h
    return 1920, 1080


def _kf_easing_to_am(prev_kf: Dict[str, Any], next_kf: Dict[str, Any]) -> Optional[str]:
    mode = str(prev_kf.get("i", "LINEAR")).upper().strip()
    has_handles = any(k in prev_kf for k in ("eox", "eoy")) or any(k in next_kf for k in ("eix", "eiy"))
    if mode == "BEZIER" or has_handles:
        x1 = max(0.0, min(1.0, float(prev_kf.get("eox", 0.33))))
        y1 = float(prev_kf.get("eoy", 0.0))
        x2 = max(0.0, min(1.0, float(next_kf.get("eix", 0.67))))
        y2 = float(next_kf.get("eiy", 1.0))
        if abs(x1 - y1) < 1e-4 and abs(x2 - y2) < 1e-4:
            return None
        return f"cubicBezier {x1:.4f} {y1:.4f} {x2:.4f} {y2:.4f}"
    if mode in ("HOLD", "STEP"):
        return "step 1.0 0.0"
    if mode == "EASE_IN":
        return "cubicBezier 0.4200 0.0000 1.0000 1.0000"
    if mode == "EASE_OUT":
        return "cubicBezier 0.0000 0.0000 0.5800 1.0000"
    if mode == "EASE_IN_OUT":
        return "cubicBezier 0.4200 0.0000 0.5800 1.0000"
    if mode == "BOUNCE":
        return "cubicBezier 0.3400 1.4500 0.6400 1.0000"
    if mode == "ELASTIC":
        return "cubicBezier 0.2200 1.6500 0.5600 1.0000"
    return None


def _eval_cubic_bezier_at(x: float, x1: float, y1: float, x2: float, y2: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    # Solve x(u) = x via Newton-Raphson + bisection fallback
    lo, hi = 0.0, 1.0
    u = x
    for _ in range(14):
        om = 1.0 - u
        bx = 3.0 * om * om * u * x1 + 3.0 * om * u * u * x2 + u * u * u
        err = bx - x
        if abs(err) < 1e-6:
            break
        if err < 0:
            lo = u
        else:
            hi = u
        dx = 3.0 * om * om * x1 + 6.0 * om * u * (x2 - x1) + 3.0 * u * u * (1.0 - x2)
        if abs(dx) > 1e-6:
            cand = u - err / dx
            u = cand if lo <= cand <= hi else 0.5 * (lo + hi)
        else:
            u = 0.5 * (lo + hi)
    om = 1.0 - u
    return 3.0 * om * om * u * y1 + 3.0 * om * u * u * y2 + u * u * u


def _sample_kf_track(kfs: List[Dict[str, Any]], t_ms: float, default_val: float) -> float:
    if not kfs:
        return default_val
    pts = sorted(kfs, key=lambda item: float(item.get("t", 0.0)))
    if t_ms <= float(pts[0].get("t", 0.0)):
        return float(pts[0].get("v", default_val))
    if t_ms >= float(pts[-1].get("t", 0.0)):
        return float(pts[-1].get("v", default_val))
    for idx in range(len(pts) - 1):
        a, b = pts[idx], pts[idx + 1]
        t0, t1 = float(a.get("t", 0.0)), float(b.get("t", 0.0))
        if t0 <= t_ms <= t1:
            v0, v1 = float(a.get("v", default_val)), float(b.get("v", default_val))
            if t1 - t0 <= 1e-6:
                return v1
            mode = str(a.get("i", "LINEAR")).upper().strip()
            if mode in ("HOLD", "STEP"):
                return v0
            alpha = (t_ms - t0) / (t1 - t0)
            if mode == "BEZIER" or any(k in a for k in ("eox", "eoy")) or any(k in b for k in ("eix", "eiy")):
                x1 = max(0.0, min(1.0, float(a.get("eox", 0.33))))
                y1 = float(a.get("eoy", 0.0))
                x2 = max(0.0, min(1.0, float(b.get("eix", 0.67))))
                y2 = float(b.get("eiy", 1.0))
                prog = _eval_cubic_bezier_at(alpha, x1, y1, x2, y2)
            elif mode == "EASE_IN":
                prog = alpha * alpha
            elif mode == "EASE_OUT":
                prog = 1.0 - (1.0 - alpha) * (1.0 - alpha)
            else:
                prog = alpha
            return v0 + (v1 - v0) * prog
    return float(pts[-1].get("v", default_val))


def _merge_kf_channels(
    tracks: List[Tuple[Optional[List[Dict[str, Any]]], float, Callable[[float], float]]],
    in_ms: int,
    out_ms: int,
    fmt: Callable[[List[float]], str],
) -> Tuple[str, List[Dict[str, str]]]:
    """Merge 1..3 scalar Keyflow tracks across global window `[in_ms, out_ms]` into normalized AbsentMotion `<kf>` nodes.
    Slices global timeline keyframes cleanly at `[in_ms, out_ms]` so split (`_r_`) clips only inherit their active curve window.
    """
    dur = max(1.0, float(out_ms - in_ms))
    has_any = any(bool(tr[0]) for tr in tracks)
    static_vals = [tr[2](tr[1]) for tr in tracks]
    static_str = fmt(static_vals)
    if not has_any:
        return static_str, []

    interior_t: Set[float] = set()
    for kfs, _, _ in tracks:
        if kfs:
            for k in kfs:
                tk = float(k.get("t", in_ms))
                if float(in_ms) + 0.5 < tk < float(out_ms) - 0.5:
                    interior_t.add(tk)
    sorted_t = [float(in_ms)] + sorted(interior_t) + [float(out_ms)]

    out_kfs: List[Dict[str, str]] = []
    for idx, t_ms in enumerate(sorted_t):
        t_norm = 0.0 if idx == 0 else (1.0 if idx == len(sorted_t) - 1 else max(0.0, min(1.0, (t_ms - float(in_ms)) / dur)))
        vals = [tr[2](_sample_kf_track(tr[0] or [], t_ms, tr[1])) for tr in tracks]
        node: Dict[str, str] = {"t": f"{t_norm:.6f}", "v": fmt(vals)}
        if idx > 0:
            prev_t = sorted_t[idx - 1]
            chosen_ease: Optional[str] = None
            for kfs, _, _ in tracks:
                if not kfs:
                    continue
                pts = sorted(kfs, key=lambda item: float(item.get("t", 0.0)))
                for j in range(len(pts) - 1):
                    if abs(float(pts[j].get("t", 0.0)) - prev_t) <= 2.5 and abs(float(pts[j + 1].get("t", 0.0)) - t_ms) <= 2.5:
                        chosen_ease = _kf_easing_to_am(pts[j], pts[j + 1])
                        if chosen_ease:
                            break
                if chosen_ease:
                    break
            if not chosen_ease:
                for kfs, _, _ in tracks:
                    if not kfs:
                        continue
                    pts = sorted(kfs, key=lambda item: float(item.get("t", 0.0)))
                    for j in range(len(pts) - 1):
                        if float(pts[j].get("t", 0.0)) <= prev_t + 1.5 and float(pts[j + 1].get("t", 0.0)) >= t_ms - 1.5:
                            chosen_ease = _kf_easing_to_am(pts[j], pts[j + 1])
                            if chosen_ease:
                                break
                    if chosen_ease:
                        break
            if chosen_ease:
                node["e"] = chosen_ease
        out_kfs.append(node)

    # Collapse to static value if property stays constant throughout [in_ms, out_ms]
    distinct_vals = {k["v"] for k in out_kfs}
    has_overshoot = any(
        "cubicBezier" in k.get("e", "")
        and any(float(tok) < -0.01 or float(tok) > 1.01 for tok in k["e"].split()[1:])
        for k in out_kfs
    )
    if len(distinct_vals) <= 1 and not has_overshoot:
        return (out_kfs[0]["v"] if out_kfs else static_str), []

    out_kfs[0].pop("e", None)
    return out_kfs[0]["v"], out_kfs


# ---------------------------------------------------------------------------
# Comprehensive Keyflow v1.7 Effect Catalog -> AbsentMotion (`absent.*`) Mapper
# ---------------------------------------------------------------------------

# Direct 1:1 & Normalized Keyflow specId -> AbsentMotion short effect key
KF_SPEC_TO_ABSENT_KEY: Dict[str, str] = {
    # Core Blur & Sharpen
    "gaussian_blur": "gaussianblur",
    "fast_box_blur": "boxblur",
    "box_blur": "boxblur",
    "directional_blur": "directionalblur",
    "motion_blur": "motionblur",
    "pixel_motion_blur": "shutterblur",
    "lens_blur": "lensblur",
    "radial_blur": "spinblur",
    "zoom_blur": "chromaticzoomblur",
    "spin_blur": "spinblur",
    "inner_blur": "innerblur",
    "sharpen": "sharpen",
    "unsharp_mask": "unsharpmask",
    # Color & CC
    "gamma_exposure": "exposure",
    "exposure": "exposure",
    "gradient_exposure": "exposure",
    "spot_exposure": "exposure",
    "brightness_contrast": "brightnesscontrast",
    "hue_saturation": "huesaturation",
    "color_balance_hls": "hsl",
    "color_temperature": "temperature",
    "vibrance": "saturationvibrance",
    "levels": "levels",
    "curves": "coloradjust",
    "channel_mixer": "channelmixer",
    "channel_remap": "channelremap",
    "four_color_gradient": "fourcolor",
    "gradient_ramp": "gradientoverlay",
    "palette_map": "palettemap",
    "spectral_map": "spectralmap",
    "tritone": "duotone",
    "tint": "tint",
    "invert": "invert",
    "posterize": "posterize",
    "threshold": "threshold",
    "shadow_highlight": "highlightshadow",
    "neg_bleach_bypass": "coloradjust",
    "fill": "solid",
    "vignette": "vignette",
    # Glow, Bevel, Light & Flare
    "bevel_alpha": "smoothbevel",
    "bevel_emboss": "smoothbevel",
    "emboss": "emboss",
    "color_emboss": "emboss",
    "light_sweep": "lightsweep",
    "lens_flare": "lensflare",
    "haze_flare": "lensflare",
    "glint_glare": "rays",
    "rays": "rays",
    "radial_rays": "radialrays",
    "edge_rays": "rays",
    "glow": "softglow",
    "dark_glow": "darkglow",
    "inner_glow": "innerglow",
    "chromatic_glow": "deepglow",
    "drop_shadow": "dropshadow",
    "inner_shadow": "dropshadow",
    "radial_shadow": "radialshadow",
    "long_shadow": "longshadow",
    "satin": "innerglow",
    "border": "outline",
    # Distortion, Warp & Glass
    "motion_tile": "tiles",
    "tile_rotate": "tilerotate",
    "tile_shift": "tileshift",
    "hexagon_tile_rotate": "hexagontilerotate",
    "hexagon_tile_shift": "hexagontileshift",
    "hexagon_tiling": "hexagontiling",
    "hexagonal_array": "hexgrid",
    "turbulent_displace": "turbulentdisplace",
    "polar_displacement_map": "polardisplacement",
    "prism_displacement": "displacementmap",
    "defocus_prism": "glass",
    "liquid_glass": "liquidglass",
    "glass": "glass",
    "iridescence": "iridescence",
    "circular_ripple": "circularripple",
    "ripple": "ripple",
    "bulge": "bulge",
    "warp_magnify": "bulge",
    "warp_polar": "polar",
    "warp_drops": "ripple",
    "cc_lens": "bulge",
    "optics_compensation": "bulge",
    "cc_cylinder": "cylinder",
    "cc_spotlight": "spotcolor",
    "cc_jaws": "wipe",
    "cc_kernel": "sharpen",
    "squeeze": "squeeze",
    "bend": "bend",
    "bender": "bend",
    "curl": "curl",
    "page_turn": "pagecurl",
    "wave_warp": "wavewarp",
    "wave": "wavewarp",
    "spin_wave": "wavewarp",
    "swirl": "twirl",
    "twist": "twirl",
    "mirror": "mirror",
    "stretch_axis": "stretchaxis",
    "stretch_segment": "stretch",
    "magnify_background": "magnifybackground",
    "copy_background": "backdrop",
    "transform": "rastertransform",
    "crop": "crop",
    "roughen_edges": "roughenedges",
    # Motion, Shake & Glitch
    "oscillate": "oscillate",
    "swing": "swing",
    "camera_shake": "autoshake",
    "twitch": "autoshake",
    "pulse_size": "pulsesize",
    "fade_in_out": "fade",
    "linear_wipe": "wipe",
    "radial_wipe": "radialwipe",
    "venetian_blinds": "stripes",
    "block_dissolve": "blockdissolve",
    "dissolve_luma": "dissolve",
    "dissolve_pixelmosh": "datamosh",
    "digital_glitch": "glitch",
    "rgb_split": "rgbsplit",
    "chromatic_aberration": "rgbsplit",
    "distort_chroma": "rgbsplit",
    "vhs": "vhs",
    "scanlines": "scanlines",
    "film_grain": "filmgrain",
    "film_damage": "grunge",
    "heatwave": "fractalwarp",
    "holomatrix": "scanlines",
    # Matte & Keying
    "chroma_key": "chromakey",
    "luma_key": "lumakey",
    "simple_choker": "mattechoker",
    "edge_softness": "feather",
    # Procedural, Particles, Streaks & Noise
    "particular": "particles",
    "starfield": "starfield",
    "simple_starfield": "simplestarfield",
    "constellation": "scatterfield",
    "drizzle": "particles",
    "water_floor": "fractalwarp",
    "fractal_noise": "clouds",
    "block_noise": "blocknoise",
    "noise": "noise",
    "voronoi_cells": "voronoicells",
    "psyko_blobs": "cartoon",
    "checkerboard": "checker",
    "grid": "grid",
    "dots": "dots",
    "halftone": "halftone",
    "pixelate": "pixelate",
    "find_edges": "edgedetect",
    "electric_edges": "electricedges",
    "edges_colorize": "edgeglow",
    "contour_lines": "contourlines",
    "contour_strips": "contourstrips",
    "contour_gradient": "contourgradient",
    "linear_streaks": "linearstreaks",
    "spin_streaks": "spinstreaks",
    "zoom_streaks": "zoomstreaks",
    "lightning": "lightning",
    "ribbon": "ribbon",
    "tunnel": "tunnel",
    "audio_spectrum": "oscillate",
    "bump_map": "bumpmap2",
    "depth_map": "displacementmap",
    # 3D Procedural Shapes (1:1 with AbsentMotion & Alight Motion)
    "shape_box": "box",
    "shape_cube": "cube",
    "shape_hollow_box": "hollowbox",
    "shape_ellipsoid": "ellipsoid",
    "shape_hexagonal_prism": "hexprism",
    "shape_octahedron": "octahedron",
    "shape_pyramid": "pyramid",
    "shape_star_polyhedron": "starpolyhedron",
    "shape_star_prism": "starprism",
    "shape_three_axis_cross": "cross",
    "shape_torus": "torus",
    "raster_extrude": "rasterextrude",
    "reorient_sphere_360": "reorient360",
    "viewer_360": "viewer360",
    # Repeaters & Text Counters
    "repeater_data": "linearrepeat",
    "repeater_radial": "radialrepeat",
    "repeater_path": "repeatalongpath",
    "repeater_scatter": "scatterrepeat",
    "repeater_grid": "gridrepeat",
    "repeater_morph": "repeat",
    "repeater_proximity": "repeat",
    "repeater_randomize": "repeat",
    "repeater_stagger": "repeat",
    "repeater_color": "repeat",
    "count_up_down": "countupdown",
    "timecode": "timecode",
    # Keyflow v1.7.0 DEX-verified extended VFX, Stylize, Distort, Light, Fog & Matte catalog
    "cc_color_neutralizer": "coloradjust",
    "cc_color_offset": "channelremap",
    "cc_sphere": "spherize",
    "change_to_color": "replacecolor",
    "channel_blur": "gaussianblur",
    "channel_mask": "chromakey",
    "checker_slide": "checker",
    "checker_twist": "checker",
    "color_sweep": "lightsweep",
    "compound_blur": "gaussianblur",
    "constellation_tunnel": "tunnel",
    "corner_pin": "pinch",
    "crackle_glow": "deepglow",
    "cross_star": "lensflare",
    "data_moshing": "datamosh",
    "desaturate_background": "huesaturation",
    "displacement_map": "displacementmap",
    "dreamy_edges": "softglow",
    "edge_wireframe": "findedges",
    "emboss_relief": "emboss",
    "field_audio_pulse": "oscillate",
    "field_sphere": "spherize",
    "field_wave_grid": "wavewarp",
    "fog_3d": "clouds",
    "fog_dark": "clouds",
    "fog_light": "clouds",
    "glass_rim": "glass",
    "glitch_rows": "glitch",
    "glow_fade": "softglow",
    "gold_sparks": "particles",
    "gradient_wipe": "wipe",
    "grayscale_from_green": "huesaturation",
    "heat_aura": "turbulentdisplace",
    "heat_lens": "bulge",
    "holo_foil": "iridescence",
    "infrared_mono": "duotone",
    "light_burst": "rays",
    "light_trail": "echo",
    "long_rays": "rays",
    "long_stretch": "stretchsegment",
    "luminance_to_alpha": "lumakey",
    "matte_choker": "matte",
    "mesh_warp": "turbulentdisplace",
    "molten_glass": "liquidglass",
    "mono_luma": "huesaturation",
    "mosaic_borders": "mosaic",
    "mosaic_spin": "mosaic",
    "mosaic_tiles": "mosaic",
    "neon_outline_echo": "outline",
    "neon_ribbon": "deepglow",
    "oil_slick": "iridescence",
    "particle_field": "particles",
    "pixel_storm": "pixelate",
    "posterize_time": "posterize",
    "prism_rush": "rgbsplit",
    "pulse_wave": "circularripple",
    "purple_plasma": "turbulence",
    "raised_tiles": "tiles",
    "recover_highlights": "exposure",
    "retro_stripes": "stripes",
    "rim_shadow": "dropshadow",
    "ripple_rings": "circularripple",
    "shadow_aura": "dropshadow",
    "shrink_ray": "rays",
    "shrink_ripple": "circularripple",
    "side_light": "lightsweep",
    "slice_wave": "wavewarp",
    "smoke_edge": "turbulence",
    "soft_flow": "turbulentdisplace",
    "soft_haze": "softglow",
    "soft_matte": "matte",
    "soft_mosaic": "mosaic",
    "soft_rays": "rays",
    "spiral_vortex": "swirl",
    "spotlight_floor": "spotcolor",
    "stained_glass": "glass",
    "teal_shadows": "coloradjust",
    "texture_transform": "rastertransform",
    "time_displacement": "turbulentdisplace",
    "time_smear": "echo",
    "time_warp": "wavewarp",
    "tunnel_view": "tunnel",
    "twirl_by_map": "swirl",
    "twitch_pulse": "autoshake",
    "twitch_rgb": "rgbsplit",
    "vhs_glitch": "glitch",
    "warm_flare": "lensflare",
    "warm_rays": "rays",
    "warm_stars": "starfield",
    "warp_speed": "zoomblur",
    "warp_tunnel": "tunnel",
    "water_calm_lake": "ripple",
    "water_drop": "circularripple",
    "water_night": "ripple",
    "water_ocean": "ripple",
    "water_stylized": "ripple",
    "water_sunset": "ripple",
    "z_depth": "displacementmap",
    "zoom_apart": "zoomblur",
}

ABSENT_TO_KF_SPEC: Dict[str, str] = {
    "smoothbevel": "bevel_alpha",
    "exposure": "gamma_exposure",
    "gaussianblur": "gaussian_blur",
    "blur": "gaussian_blur",
    "boxblur": "fast_box_blur",
    "directionalblur": "directional_blur",
    "lensblur": "lens_blur",
    "radialblur": "radial_blur",
    "chromaticzoomblur": "radial_blur",
    "spinblur": "radial_blur",
    "tiles": "motion_tile",
    "tile": "motion_tile",
    "huesaturation": "hue_saturation",
    "hueshift": "hue_saturation",
    "saturationvibrance": "hue_saturation",
    "turbulentdisplace": "turbulent_displace",
    "circularripple": "circular_ripple",
    "ripple": "circular_ripple",
    "bulge": "bulge",
    "squeeze": "squeeze",
    "spherize": "cc_lens",
    "oscillate": "oscillate",
    "swing": "swing",
    "lightsweep": "light_sweep",
    "glowscan": "light_sweep",
    "liquidglass": "liquid_glass",
    "glass": "glass",
    "iridescence": "iridescence",
    "lensflare": "lens_flare",
    "particles": "particular",
    "starfield": "starfield",
    "simplestarfield": "simple_starfield",
    "unsharpmask": "unsharp_mask",
    "sharpen": "unsharp_mask",
    "solid": "fill",
    "crop": "crop",
    "rastertransform": "transform",
    "autoshake": "camera_shake",
    "softglow": "glow",
    "deepglow": "glow",
    "darkglow": "dark_glow",
    "innerglow": "inner_glow",
    "dropshadow": "drop_shadow",
    "longshadow": "long_shadow",
    "radialshadow": "radial_shadow",
    "rays": "rays",
    "radialrays": "radial_rays",
    "rgbsplit": "chromatic_aberration",
    "glitch": "digital_glitch",
    "vhs": "vhs",
    "scanlines": "scanlines",
    "filmgrain": "film_grain",
    "noise": "noise",
    "chromakey": "chroma_key",
    "lumakey": "luma_key",
    "mattechoker": "simple_choker",
    "roughenedges": "roughen_edges",
    "vignette": "vignette",
    "fourcolor": "four_color_gradient",
    "gradientoverlay": "gradient_ramp",
    "palettemap": "palette_map",
    "invert": "invert",
    "posterize": "posterize",
    "brightnesscontrast": "brightness_contrast",
    "temperature": "color_temperature",
    "levels": "levels",
    "bend": "bend",
    "curl": "curl",
    "pagecurl": "page_turn",
    "wavewarp": "wave_warp",
    "twirl": "swirl",
    "mirror": "mirror",
    "wipe": "linear_wipe",
    "radialwipe": "radial_wipe",
    "box": "shape_box",
    "cube": "shape_cube",
    "hollowbox": "shape_hollow_box",
    "ellipsoid": "shape_ellipsoid",
    "hexprism": "shape_hexagonal_prism",
    "octahedron": "shape_octahedron",
    "pyramid": "shape_pyramid",
    "starpolyhedron": "shape_star_polyhedron",
    "starprism": "shape_star_prism",
    "cross": "shape_three_axis_cross",
    "torus": "shape_torus",
    "rasterextrude": "raster_extrude",
    "tunnel": "tunnel",
    "ribbon": "ribbon",
    "linearstreaks": "linear_streaks",
    "spinstreaks": "spin_streaks",
    "zoomstreaks": "zoom_streaks",
    "contourlines": "contour_lines",
    "contourstrips": "contour_strips",
    "contourgradient": "contour_gradient",
    "electricedges": "electric_edges",
    "countupdown": "count_up_down",
    "timecode": "timecode",
}

# Expression / rig control pseudo-effects in Keyflow (carry values for links, no pixel shader needed)
KF_RIG_CONTROL_SPECS: Set[str] = {
    "slider_control",
    "angle_control",
    "checkbox_control",
    "color_control",
    "point_control",
    "point3d_control",
    "layer_control",
}


def _translate_kf_fx_params(
    spec_id: str,
    absent_key: str,
    vals: Dict[str, Any],
    fx_chan_kfs: Dict[str, List[Dict[str, Any]]],
    in_ms: int,
    out_ms: int,
    canvas_w: int,
    canvas_h: int,
) -> Tuple[Dict[str, str], Dict[str, List[Dict[str, str]]]]:
    """Translate Keyflow effect `values` and `kfChannels` into schema-valid AbsentMotion `<property>` values & `<kf>` lists."""
    p_vals: Dict[str, str] = {}
    p_kfs: Dict[str, List[Dict[str, str]]] = {}

    def _bind_scalar(kf_param: str, am_param: str, default_kf: float, fn: Callable[[float], float]) -> None:
        raw = float(vals.get(kf_param, default_kf))
        kfs = fx_chan_kfs.get(kf_param)
        sval, skfs = _merge_kf_channels([(kfs, raw, fn)], in_ms, out_ms, lambda arr: f"{arr[0]:.6f}")
        p_vals[am_param] = sval
        if skfs:
            p_kfs[am_param] = skfs

    def _bind_point(kf_x: str, kf_y: str, am_param: str, def_x: float, def_y: float, fx_fn: Callable[[float], float], fy_fn: Callable[[float], float]) -> None:
        rx = float(vals.get(kf_x, def_x))
        ry = float(vals.get(kf_y, def_y))
        sval, skfs = _merge_kf_channels(
            [(fx_chan_kfs.get(kf_x), rx, fx_fn), (fx_chan_kfs.get(kf_y), ry, fy_fn)],
            in_ms,
            out_ms,
            lambda arr: f"{arr[0]:.6f},{arr[1]:.6f}",
        )
        p_vals[am_param] = sval
        if skfs:
            p_kfs[am_param] = skfs

    if spec_id in ("bevel_alpha", "bevel_emboss"):
        thick = float(vals.get("edgeThickness", 8.0))
        inten = float(vals.get("lightIntensity", 0.85))
        # Must use style=0 (Classic) with translucent shadow: style=1 (Standard) has `if (dotS < -0.004) return black` which blackens bright 3D text!
        p_vals["style"] = "0.000000"
        _bind_scalar("edgeThickness", "blur", thick, lambda v: max(1.0, min(90.0, v * 1.45)))
        p_vals["depth"] = f"{max(0.35, min(2.2, thick / 12.0)):.6f}"
        _bind_scalar("lightIntensity", "intensity", inten, lambda v: max(0.1, min(1.0, v * 0.78)))
        p_vals["highlight"] = "#ffffffff"
        p_vals["shadow"] = "#55000000"
        if "lightAngle" in vals or "angle" in vals:
            k_ang = "lightAngle" if "lightAngle" in vals else "angle"
            _bind_scalar(k_ang, "angle", 135.0, lambda v: v)
        else:
            p_vals["angle"] = "135.000000"
    elif spec_id in ("gamma_exposure", "exposure", "gradient_exposure", "spot_exposure"):
        # Explicit defaults required: AbsentMotion absent.exposure defaults stops=0.7 when omitted!
        exp_v = float(vals.get("exposure", 0.0))
        _bind_scalar("exposure", "stops", exp_v, lambda v: max(-5.0, min(5.0, v)))
        _bind_scalar("gamma", "gamma", float(vals.get("gamma", 1.0)), lambda v: max(0.1, min(5.0, v)))
    elif spec_id == "gaussian_blur":
        _bind_scalar(
            "radius", "strength", float(vals.get("radius", 10.0)),
            lambda v: max(0.0, min(2.0, v * 0.035 if v <= 10.0 else v / 65.0)),
        )
    elif spec_id == "directional_blur":
        _bind_scalar("length", "blurLength", float(vals.get("length", 0.0)), lambda v: max(0.0, v * 200.0 if 0.0 < v <= 1.5 else v))
        if "angle" in vals or "angle" in fx_chan_kfs:
            _bind_scalar("angle", "angle", 0.0, lambda v: v)
    elif spec_id == "lens_blur":
        _bind_scalar(
            "radius", "radius", float(vals.get("radius", 0.25)),
            lambda v: max(0.0, min(1.0, v * 0.42 if v <= 2.5 else v / 100.0)),
        )
    elif spec_id == "radial_blur":
        # Keyflow radial_blur uses `angle` in degrees (rotational spin blur, e.g. 0->30->0)
        _bind_scalar("angle", "sweep", float(vals.get("angle", 10.0)), lambda v: max(0.0, min(45.0, abs(v) * 0.32)))
    elif spec_id == "motion_tile":
        mirror = bool(int(round(float(vals.get("mirrorEdges", 1)))))
        p_vals["mirror"] = "true" if mirror else "false"
        # In Keyflow / AE Motion Tile, `outputWidth`/`outputHeight` (e.g. 5 = 500%) expands the off-screen mirror margin
        # while keeping center content at 1:1 scale (`zoom = 1.0`). Only scale `zoom` when `tileWidth` is explicitly set.
        if "tileWidth" in vals or "tileWidth" in fx_chan_kfs:
            tw = float(vals.get("tileWidth", 100.0))
            _bind_scalar("tileWidth", "zoom", tw, lambda v: max(0.1, 100.0 / max(5.0, v) if v > 3.0 else 1.0 / max(0.05, v)))
        else:
            p_vals["zoom"] = "1.000000"
        if "phase" in vals or "phase" in fx_chan_kfs:
            _bind_scalar("phase", "offset", 0.0, lambda v: v / 360.0)
    elif spec_id == "hue_saturation":
        # Explicit defaults required: AbsentMotion absent.huesaturation defaults hue=60 deg and saturation=1.4 when omitted!
        _bind_scalar("hue", "hue", float(vals.get("hue", 0.0)), lambda v: v)
        sv = float(vals.get("saturation", 0.0))
        _bind_scalar("saturation", "saturation", sv, lambda v: (1.0 + v / 100.0) if abs(v) > 2.5 else max(0.0, 1.0 + v))
        _bind_scalar("lightness", "lightness", float(vals.get("lightness", 0.0)), lambda v: v / 100.0 if abs(v) > 1.5 else v)
        p_vals["vibrance"] = "0.000000"
    elif spec_id == "turbulent_displace":
        _bind_scalar(
            "amount", "strength", float(vals.get("amount", 0.1)),
            lambda v: max(0.0, v * 2.2 if abs(v) <= 2.5 else v / 100.0),
        )
        if "size" in vals or "size" in fx_chan_kfs:
            _bind_scalar(
                "size", "scale", float(vals.get("size", 0.2)),
                lambda v: max(0.15, v * 8.0 if v <= 3.0 else v / 100.0),
            )
        if "evolution" in vals or "evolution" in fx_chan_kfs:
            _bind_scalar("evolution", "evolution", 0.0, lambda v: v / 360.0 if abs(v) > 6.5 else v)
    elif spec_id == "circular_ripple":
        _bind_scalar("radius", "radius", float(vals.get("radius", 0.5)), lambda v: max(0.05, min(2.0, v / 100.0 if v > 5.0 else v * 0.65)))
        _bind_scalar("waveHeight", "strength", float(vals.get("waveHeight", 0.02)), lambda v: v / 150.0 if abs(v) > 1.0 else v * 1.2)
        if "waveWidth" in vals or "waveWidth" in fx_chan_kfs:
            _bind_scalar("waveWidth", "frequency", float(vals.get("waveWidth", 0.16)), lambda v: max(1.0, min(60.0, (3.0 / max(0.03, v)) if v < 2.0 else v)))
        if "phase" in vals or "phase" in fx_chan_kfs:
            _bind_scalar("phase", "phase", float(vals.get("phase", 0.0)), lambda v: v / 12.0)
    elif spec_id in ("bulge", "cc_lens", "optics_compensation"):
        if spec_id == "cc_lens":
            # In Keyflow cc_lens, convergence=0 is neutral flat and 150..250 is strong fisheye pinch at transition peaks
            _bind_scalar("convergence", "amount", float(vals.get("convergence", 0.0)), lambda v: max(-1.0, min(1.0, -v / 280.0)))
            _bind_scalar("size", "radius", float(vals.get("size", 200.0)), lambda v: max(0.25, min(2.4, v / 160.0)))
        else:
            _bind_scalar("height", "amount", float(vals.get("height", 0.0)), lambda v: max(-1.0, min(1.0, v / 100.0 if abs(v) > 2.5 else v)))
            _bind_scalar("radius", "radius", float(vals.get("radius", 0.8)), lambda v: max(0.05, min(2.4, v / max(canvas_w, 1) if v > 3.0 else v)))
        if "centerX" in vals or "centerY" in vals or "centerX" in fx_chan_kfs or "centerY" in fx_chan_kfs:
            _bind_point(
                "centerX", "centerY", "center", 0.5, 0.5,
                lambda vx: vx / canvas_w if abs(vx) > 2.0 else vx,
                lambda vy: vy / canvas_h if abs(vy) > 2.0 else vy,
            )
    elif spec_id == "squeeze":
        _bind_scalar("bend", "amount", float(vals.get("bend", 0.0)), lambda v: max(-1.5, min(1.5, v)))
    elif spec_id == "oscillate":
        # Explicit defaults required: AbsentMotion absent.oscillate defaults angle=45 and magnitude=25 when omitted!
        diag_half = math.hypot(canvas_w, canvas_h) * 0.45
        _bind_scalar("angle", "angle", float(vals.get("angle", 0.0)), lambda v: v)
        _bind_scalar("speed", "frequency", float(vals.get("speed", 1.5)), lambda v: max(0.0, v))
        # Keyflow oscillate.strength is normalized UV fraction (0.07 = 7% screen ~ 77px) when <= 2.5
        _bind_scalar("strength", "magnitude", float(vals.get("strength", 0.0)), lambda v, dh=diag_half: max(0.0, v * dh if abs(v) <= 2.5 else v))
    elif spec_id == "swing":
        # Keyflow swing DEX reads: angle (deg, default 12.0), speed (Hz, default 0.5), phase (deg, default 0.0), decay (default 0.0)
        _bind_scalar("speed", "freq", float(vals.get("speed", 0.5)), lambda v: max(0.0, v))
        _bind_scalar("phase", "phase", float(vals.get("phase", 0.0)), lambda v: v)
        ang_def = float(vals.get("angle", 12.0))
        _bind_scalar("angle", "angle1", ang_def, lambda v: -float(v))
        _bind_scalar("angle", "angle2", ang_def, lambda v: float(v))
    elif spec_id == "light_sweep":
        ref_span = float(vals.get("_word_w") or 420.0)
        char_off = float(vals.get("_char_cx") or 0.0)
        char_bw = float(vals.get("_char_bw") or ref_span)
        w_raw = float(vals.get("width", 0.18))
        w_px = max(10.0, min(400.0, w_raw * ref_span * 0.55 if w_raw <= 3.0 else w_raw))
        p_vals["width"] = f"{w_px:.6f}"
        p_vals["softness"] = f"{max(12.0, min(350.0, w_px * 0.85)):.6f}"
        if "sweepIntensity" in vals or "sweepIntensity" in fx_chan_kfs:
            _bind_scalar("sweepIntensity", "intensity", 1.0, lambda v: max(0.0, min(3.0, v * 0.95)))
        if "centerX" in vals or "centerX" in fx_chan_kfs:
            # Project word-space sweep centerX (-0.2..1.1) into each split glyph's local UV span so the band sweeps cleanly left-to-right across the word
            p_vals["speed"] = "0.000000"
            _bind_scalar(
                "centerX",
                "position",
                float(vals.get("centerX", 0.5)),
                lambda v, rs=ref_span, co=char_off, cb=max(32.0, char_bw): (
                    ((( ((v / max(canvas_w, 1)) if abs(v) > 3.0 else v) - 0.5) * rs - co) / cb + 0.3) / 1.6
                ),
            )
        if "direction" in vals or "angle" in vals:
            k_a = "direction" if "direction" in vals else "angle"
            _bind_scalar(k_a, "angle", 25.0, lambda v: v)
    elif spec_id in ("lens_flare", "haze_flare"):
        p_vals["style"] = "1.000000"
        p_vals["shine"] = "-0.350000"
        if "brightness" in vals or "brightness" in fx_chan_kfs:
            _bind_scalar("brightness", "brightness", 1.0, lambda v: max(0.0, min(4.0, (v / 60.0) if v > 10.0 else v * 0.85)))
        else:
            p_vals["brightness"] = "0.850000"
        if "scale" in vals or "scale" in fx_chan_kfs:
            # In absent.lensflare Standard shader, radius=0.22 matches a normal 1.0x optical flare (radius=1.0 blows out a 760px white disc)
            _bind_scalar("scale", "radius", 1.0, lambda v: max(0.06, min(1.5, (v / 450.0) if v > 5.0 else v * 0.22)))
        else:
            p_vals["radius"] = "0.220000"
        has_light = "lightX" in vals or "lightY" in vals or "lightX" in fx_chan_kfs or "lightY" in fx_chan_kfs
        lx_key = "lightX" if has_light else "centerX"
        ly_key = "lightY" if has_light else "centerY"
        if lx_key in vals or ly_key in vals or lx_key in fx_chan_kfs or ly_key in fx_chan_kfs:
            # Keyflow lightX/lightY uses centered NDC (-1..+1 around 0,0) -> map to [0..1] UV (0.5 + v * 0.5)
            _bind_point(
                lx_key, ly_key, "center", 0.0 if has_light else 0.5, 0.0 if has_light else 0.5,
                lambda vx, hl=has_light: (0.5 + vx * 0.5) if (hl and abs(vx) <= 2.5) else (vx / canvas_w if abs(vx) > 2.5 else vx),
                lambda vy, hl=has_light: (0.5 + vy * 0.5) if (hl and abs(vy) <= 2.5) else (vy / canvas_h if abs(vy) > 2.5 else vy),
            )
        p_vals["blendMode"] = "2.000000"  # Screen
        o1_br = float(vals.get("o1Bright", 0.75) or 0.75)
        p_vals["alpha"] = f"{max(0.15, min(0.68, o1_br * 0.72)):.6f}"
        cr, cg, cb = float(vals.get("colorR", 1.0)), float(vals.get("colorG", 1.0)), float(vals.get("colorB", 1.0))
        if abs(cr - 1.0) < 1e-3 and abs(cg - 1.0) < 1e-3 and abs(cb - 1.0) < 1e-3 and any(k in vals for k in ("o1R", "o1G", "o1B")):
            p_vals["color"] = _rgb_floats_to_hex(vals.get("o1R", 0.7), vals.get("o1G", 0.85), vals.get("o1B", 1.0))
        else:
            p_vals["color"] = _rgb_floats_to_hex(cr, cg, cb)
    elif spec_id == "particular":
        vel0 = float(vals.get("velocity", 0.0))
        # Kind 0 (soft radial bokeh/dust orb) gives crisp visible particles like Keyflow Particular; Kind 1 (Sparks) for fast directional emitters
        p_vals["kind"] = "0.000000" if vel0 <= 5.0 else "1.000000"
        ew = float(vals.get("emitterW", 0.0))
        eh = float(vals.get("emitterH", 0.0))
        ed = float(vals.get("emitterD", 0.0))
        if ew >= 1.5 or eh >= 1.5:
            p_vals["emitter"] = "2.000000"  # Area
            p_vals["emitterSize"] = f"{max(1.2, min(2.2, max(ew, eh) * 0.45)):.6f}"
        if ed >= 0.5:
            p_vals["zSpread"] = f"{max(180.0, min(900.0, ed * 140.0)):.6f}"
        if int(round(float(vals.get("showSource", 0)))) == 0:
            p_vals["layer"] = "2.000000"  # Hidden source solid so black host SOLID never blocks scene below!
        p_vals["prewarm"] = "true" if float(vals.get("preRoll", 0.0)) > 0 else "false"
        if "rate" in vals or "rate" in fx_chan_kfs:
            _bind_scalar("rate", "rate", 40.0, lambda v: max(0.0, min(500.0, v)))
        if "life" in vals or "life" in fx_chan_kfs:
            # Keyflow stores `life` in milliseconds (e.g. 9000 = 9.0s) when > 60
            _bind_scalar("life", "lifetime", 3000.0, lambda v: max(0.1, min(30.0, v / 1000.0 if v > 60.0 else v)))
        if "velocity" in vals or "velocity" in fx_chan_kfs:
            _bind_scalar("velocity", "speed", vel0, lambda v: max(4.0, min(5000.0, v)))
        if "spread" in vals or "spread" in fx_chan_kfs:
            _bind_scalar("spread", "spread", 60.0, lambda v: max(0.0, min(360.0, v)))
        if "gravity" in vals or "gravity" in fx_chan_kfs:
            _bind_scalar("gravity", "gravity", 0.0, lambda v: max(-5000.0, min(5000.0, v)))
        if "windX" in vals or "windX" in fx_chan_kfs:
            _bind_scalar("windX", "wind", 0.0, lambda v: max(-5000.0, min(5000.0, v)))
        if "turbulence" in vals or "turbulence" in fx_chan_kfs:
            _bind_scalar("turbulence", "swirl", 18.0, lambda v: max(0.0, min(500.0, v)))
        if "size" in vals or "size" in fx_chan_kfs:
            _bind_scalar("size", "size", 24.0, lambda v: max(0.15, min(6.0, v / 32.0 if v > 5.0 else v * 0.5)))
        if "sizeEnd" in vals:
            se = float(vals["sizeEnd"])
            p_vals["endSize"] = f"{max(0.1, min(4.0, se / 32.0 if se > 5.0 else se * 0.45)):.6f}"
        p_vals["depth"] = "true"
        p_vals["blend"] = "1.000000" if int(round(float(vals.get("addMode", 1)))) >= 1 else "2.000000"
        p_vals["tint"] = "1.000000"
        if any(k in vals for k in ("colorR", "colorG", "colorB")):
            p_vals["color"] = _rgb_floats_to_hex(vals.get("colorR", 1.0), vals.get("colorG", 1.0), vals.get("colorB", 1.0))
        if any(k in vals for k in ("colorEndR", "colorEndG", "colorEndB")):
            p_vals["color2"] = _rgb_floats_to_hex(vals.get("colorEndR", 1.0), vals.get("colorEndG", 0.8), vals.get("colorEndB", 0.6))
            p_vals["colorMode"] = "2.000000"
    elif spec_id == "unsharp_mask":
        _bind_scalar("amount", "amount", float(vals.get("amount", 100.0)), lambda v: max(0.0, min(3.0, v / 250.0 if v > 5.0 else v)))
        _bind_scalar("radius", "blurRadius", float(vals.get("radius", 2.0)), lambda v: max(0.002, min(0.5, v / 100.0)))
        if "threshold" in vals:
            _bind_scalar("threshold", "threshold", float(vals.get("threshold", 0.0)), lambda v: max(0.0, min(1.0, v / 255.0 if v > 1.0 else v)))
    elif spec_id == "fill":
        p_vals["color"] = _rgb_floats_to_hex(vals.get("colorR", 1.0), vals.get("colorG", 1.0), vals.get("colorB", 1.0))
        if "opacity" in vals or "opacity" in fx_chan_kfs:
            _bind_scalar("opacity", "amount", float(vals.get("opacity", 1.0)), lambda v: max(0.0, min(1.0, v / 100.0 if v > 1.001 else v)))
        else:
            p_vals["amount"] = "1.000000"
    elif spec_id == "crop":
        for side in ("left", "top", "right", "bottom"):
            if side in vals or side in fx_chan_kfs:
                _bind_scalar(side, side, float(vals.get(side, 0.0)), lambda v: max(0.0, min(1.0, v / 100.0 if v > 1.0 else v)))
    elif spec_id == "transform":
        if "scale" in vals or "scale" in fx_chan_kfs:
            _bind_scalar("scale", "scale", float(vals.get("scale", 1.0)), lambda v: max(0.01, v / 100.0 if v > 8.0 else v))
        if "rotation" in vals or "rotation" in fx_chan_kfs or "angle" in vals:
            rk = "rotation" if ("rotation" in vals or "rotation" in fx_chan_kfs) else "angle"
            _bind_scalar(rk, "angle", 0.0, lambda v: v)
        if "positionX" in vals or "positionY" in vals or "positionX" in fx_chan_kfs or "positionY" in fx_chan_kfs:
            # Keyflow transform.positionX/Y uses normalized canvas fractions (-0.5..+0.5) -> convert to rastertransform pixels!
            _bind_point(
                "positionX", "positionY", "offset", 0.0, 0.0,
                lambda vx: vx * canvas_w if abs(vx) <= 3.0 else vx,
                lambda vy: vy * canvas_h if abs(vy) <= 3.0 else vy,
            )
    elif spec_id in ("rgb_split", "chromatic_aberration"):
        _bind_scalar("strength", "strength", float(vals.get("strength", vals.get("amount", 0.0))), lambda v: max(-8.0, min(8.0, v / 100.0 if abs(v) > 4.0 else v)))
        _bind_scalar("angle", "angle", float(vals.get("angle", 0.0)), lambda v: v)
    elif spec_id == "zoom_blur":
        _bind_scalar("amount", "zoom", float(vals.get("amount", vals.get("strength", 0.0))), lambda v: max(0.0, min(1.0, v / 100.0 if v > 1.5 else v)))
        if "centerX" in vals or "centerY" in vals or "centerX" in fx_chan_kfs or "centerY" in fx_chan_kfs:
            _bind_point("centerX", "centerY", "center", 0.5, 0.5, lambda vx: vx / canvas_w if abs(vx) > 2.0 else vx, lambda vy: vy / canvas_h if abs(vy) > 2.0 else vy)
    elif spec_id == "vignette":
        _bind_scalar("strength", "strength", float(vals.get("strength", vals.get("amount", 0.5))), lambda v: max(0.0, min(1.0, v / 100.0 if v > 1.5 else v)))
        if "feather" in vals or "feather" in fx_chan_kfs:
            _bind_scalar("feather", "feather", float(vals.get("feather", 0.5)), lambda v: max(0.01, min(1.0, v / 100.0 if v > 1.5 else v)))
        if "size" in vals or "extent" in vals:
            k_ext = "size" if "size" in vals else "extent"
            _bind_scalar(k_ext, "extent", float(vals.get(k_ext, 0.85)), lambda v: max(0.05, min(2.0, v / 100.0 if v > 3.0 else v)))
    elif spec_id in ("deep_glow", "outer_glow", "glow", "soft_glow", "chromatic_glow"):
        if absent_key == "deepglow":
            p_vals["style"] = "1.000000"
            _bind_scalar("radius", "blur", float(vals.get("radius", vals.get("blur", 80.0))), lambda v: max(1.0, min(500.0, v * 115.0 if v <= 4.0 else v)))
            _bind_scalar("exposure", "exposure", float(vals.get("exposure", 0.0)), lambda v: max(-6.0, min(6.0, v)))
            _bind_scalar("intensity", "intensity", float(vals.get("intensity", 1.0)), lambda v: max(0.0, min(10.0, v * 0.92)))
            _bind_scalar("threshold", "threshold", float(vals.get("threshold", 0.35)), lambda v: max(0.0, min(1.0, v / 100.0 if v > 1.5 else v)))
            if "falloff" in vals or "falloff" in fx_chan_kfs:
                _bind_scalar("falloff", "falloff", float(vals.get("falloff", 0.5)), lambda v: max(0.0, min(1.0, v / 100.0 if v > 1.5 else v)))
            if "knee" in vals or "softness" in vals:
                k_kn = "knee" if "knee" in vals else "softness"
                _bind_scalar(k_kn, "knee", float(vals.get(k_kn, 0.3)), lambda v: max(0.0, min(1.0, v / 100.0 if v > 1.5 else v)))
            if any(k in vals for k in ("colorR", "colorG", "colorB")):
                p_vals["tint"] = _rgb_floats_to_hex(vals.get("colorR", 1.0), vals.get("colorG", 0.9), vals.get("colorB", 0.8))
                p_vals["tintAmount"] = "0.650000"
        elif absent_key == "softglow":
            _bind_scalar("radius", "diffusion", float(vals.get("radius", vals.get("diffusion", 0.15))), lambda v: max(0.0, min(2.0, v / 150.0 if v > 3.0 else v)))
            _bind_scalar("intensity", "brightness", float(vals.get("intensity", vals.get("brightness", 1.0))), lambda v: max(0.0, min(2.0, v)))
            _bind_scalar("threshold", "highlights", float(vals.get("threshold", vals.get("highlights", 0.5))), lambda v: max(0.0, min(1.0, v / 100.0 if v > 1.5 else v)))
            if "opacity" in vals or "opacity" in fx_chan_kfs:
                _bind_scalar("opacity", "opacity", float(vals.get("opacity", 1.0)), lambda v: max(0.0, min(1.0, v / 100.0 if v > 1.001 else v)))
            if any(k in vals for k in ("colorR", "colorG", "colorB")):
                p_vals["color"] = _rgb_floats_to_hex(vals.get("colorR", 1.0), vals.get("colorG", 1.0), vals.get("colorB", 1.0))
        elif absent_key == "glow":
            _bind_scalar("radius", "radius", float(vals.get("radius", 32.0)), lambda v: max(0.0, min(400.0, v * 95.0 if v <= 4.0 else v)))
            _bind_scalar("alpha", "alpha", float(vals.get("opacity", vals.get("alpha", vals.get("intensity", 0.8)))), lambda v: max(0.0, min(1.0, v / 100.0 if v > 1.001 else v)))
            if "hardness" in vals or "hardness" in fx_chan_kfs:
                _bind_scalar("hardness", "hardness", float(vals.get("hardness", 0.5)), lambda v: max(0.0, min(1.0, v / 100.0 if v > 1.5 else v)))
            if any(k in vals for k in ("colorR", "colorG", "colorB")):
                p_vals["color"] = _rgb_floats_to_hex(vals.get("colorR", 1.0), vals.get("colorG", 1.0), vals.get("colorB", 1.0))
    elif spec_id == "brightness_contrast":
        # Explicit neutral 0.0 pinning: AbsentMotion absent.brightnesscontrast defaults brightness=0.1, contrast=0.3 when omitted
        _bind_scalar("brightness", "brightness", float(vals.get("brightness", 0.0)), lambda v: max(-1.0, min(1.0, v / 100.0 if abs(v) > 2.5 else v)))
        _bind_scalar("contrast", "contrast", float(vals.get("contrast", 0.0)), lambda v: max(-1.0, min(5.0, v / 100.0 if abs(v) > 5.0 else v)))
    elif spec_id in ("camera_shake", "shake", "wiggle"):
        diag_half = math.hypot(canvas_w, canvas_h) * 0.45
        m_key = "magnitude" if ("magnitude" in vals or "magnitude" in fx_chan_kfs) else ("amplitude" if ("amplitude" in vals or "amplitude" in fx_chan_kfs) else "strength")
        f_key = "frequency" if ("frequency" in vals or "frequency" in fx_chan_kfs) else "speed"
        _bind_scalar(m_key, "magnitude", float(vals.get(m_key, 0.04)), lambda v, dh=diag_half: max(0.0, min(2000.0, v * dh if abs(v) <= 2.5 else v)))
        _bind_scalar(f_key, "frequency", float(vals.get(f_key, 2.0)), lambda v: max(0.0, min(16.0, v)))
        if "angle" in vals or "angle" in fx_chan_kfs:
            _bind_scalar("angle", "angle", float(vals.get("angle", 45.0)), lambda v: v)
        if "evolution" in vals or "evolution" in fx_chan_kfs:
            _bind_scalar("evolution", "evolution", float(vals.get("evolution", 0.0)), lambda v: max(0.0, min(2000.0, v)))
        if "zShake" in vals or "zshake" in vals:
            zk = "zShake" if "zShake" in vals else "zshake"
            _bind_scalar(zk, "zshake", float(vals.get(zk, 0.0)), lambda v: max(0.0, min(2000.0, v)))
    elif spec_id == "drop_shadow":
        _bind_scalar("blur", "blur", float(vals.get("blur", vals.get("softness", 12.0))), lambda v: max(0.0, min(300.0, v)))
        _bind_scalar("opacity", "opacity", float(vals.get("opacity", 0.6)), lambda v: max(0.0, min(1.0, v / 100.0 if v > 1.001 else v)))
        _bind_scalar("offsetX", "x", float(vals.get("offsetX", vals.get("x", 12.0))), lambda v: v)
        _bind_scalar("offsetY", "y", float(vals.get("offsetY", vals.get("y", 12.0))), lambda v: v)
        if any(k in vals for k in ("colorR", "colorG", "colorB")):
            p_vals["color"] = _rgb_floats_to_hex(vals.get("colorR", 0.0), vals.get("colorG", 0.0), vals.get("colorB", 0.0))
    elif spec_id in ("mosaic", "pixelate"):
        _bind_scalar("blockSize", "blockSize", float(vals.get("blockSize", vals.get("size", 20.0))), lambda v: max(1.0, min(500.0, v * 100.0 if v <= 2.0 else v)))
    elif spec_id == "posterize":
        _bind_scalar("levels", "levels", float(vals.get("levels", 8.0)), lambda v: max(2.0, min(255.0, v)))
    elif spec_id in ("film_grain", "noise"):
        a_key = "amount" if ("amount" in vals or "amount" in fx_chan_kfs) else "strength"
        _bind_scalar(a_key, "amount", float(vals.get(a_key, 0.25)), lambda v: max(0.0, min(1.0, v / 100.0 if v > 1.5 else v)))
        if absent_key == "filmgrain":
            if "size" in vals or "grainSize" in vals or "size" in fx_chan_kfs or "grainSize" in fx_chan_kfs:
                sk = "grainSize" if ("grainSize" in vals or "grainSize" in fx_chan_kfs) else "size"
                _bind_scalar(sk, "grainSize", float(vals.get(sk, 4.0)), lambda v: max(1.0, min(8.0, v)))
            if "speed" in vals or "speed" in fx_chan_kfs:
                _bind_scalar("speed", "speed", float(vals.get("speed", 1.0)), lambda v: max(0.0, min(5.0, v)))
    elif spec_id == "invert":
        _bind_scalar("amount", "amount", float(vals.get("amount", vals.get("blend", 1.0))), lambda v: max(0.0, min(1.0, v / 100.0 if v > 1.001 else v)))
    elif spec_id == "color_temperature":
        _bind_scalar("temperature", "strength", float(vals.get("temperature", vals.get("strength", 0.0))), lambda v: max(-2.0, min(2.0, v / 100.0 if abs(v) > 2.5 else v)))
    elif spec_id == "vibrance":
        _bind_scalar("vibrance", "vibrance", float(vals.get("vibrance", 0.0)), lambda v: max(-1.0, min(2.0, v / 100.0 if abs(v) > 2.5 else v)))
        _bind_scalar("saturation", "saturation", float(vals.get("saturation", 0.0)), lambda v: max(-1.0, min(2.0, v / 100.0 if abs(v) > 2.5 else v)))
    elif spec_id in ("swirl", "twirl"):
        _bind_scalar("angle", "strength", float(vals.get("angle", vals.get("strength", 0.0))), lambda v: max(-2.0, min(2.0, v / 180.0 if abs(v) > 3.0 else v)))
        _bind_scalar("radius", "radius", float(vals.get("radius", 0.5)), lambda v: max(0.05, min(2.0, v / 100.0 if v > 3.0 else v)))
    elif spec_id in ("wave_warp", "spin_wave"):
        _bind_scalar("height", "magnitude", float(vals.get("height", vals.get("magnitude", 0.0))), lambda v: max(0.0, min(100.0, v)))
        _bind_scalar("width", "spacing", float(vals.get("width", vals.get("spacing", 20.0))), lambda v: max(1.0, min(200.0, v)))
        _bind_scalar("direction", "angle", float(vals.get("direction", vals.get("angle", 0.0))), lambda v: v)
        _bind_scalar("phase", "phase", float(vals.get("phase", 0.0)), lambda v: v)
    elif spec_id == "box_blur":
        _bind_scalar("radius", "strength", float(vals.get("radius", vals.get("strength", 0.0))), lambda v: max(0.0, min(2.0, v * 0.035 if v <= 10.0 else v / 65.0)))
    elif spec_id == "mirror":
        _bind_scalar("angle", "angle", float(vals.get("angle", 0.0)), lambda v: v)
    else:
        # Smart Cross-Engine Parameter Resolver for all 187 mapped Keyflow specIds:
        # 1) Exact match, 2) Semantic alias match with range-aware normalization + animated fx_chan_kfs,
        # 3) RGB color triplet & XY point pair assembly, 4) Neutral-default pinning so hidden AbsentMotion defaults never corrupt output.
        sch = get_effect_schema(absent_key)
        if sch and sch.get("params"):
            valid_params = {p["id"]: p for p in sch["params"]}
            _GENERIC_ALIASES: Dict[str, List[str]] = {
                "strength": ["amount", "intensity", "strength", "power", "magnitude", "factor", "mix", "radius"],
                "amount": ["amount", "strength", "intensity", "mix", "factor", "blend", "opacity"],
                "intensity": ["intensity", "strength", "amount", "brightness"],
                "magnitude": ["magnitude", "strength", "amount", "amplitude", "height"],
                "radius": ["radius", "size", "blur", "blurRadius", "spread", "distance"],
                "blur": ["blur", "radius", "softness", "feather"],
                "angle": ["angle", "direction", "rotation", "spin"],
                "rotation": ["rotation", "angle", "spin"],
                "frequency": ["frequency", "freq", "speed", "rate", "count"],
                "freq": ["freq", "frequency", "speed", "rate"],
                "speed": ["speed", "frequency", "rate", "velocity"],
                "scale": ["scale", "size", "zoom", "spacing", "width"],
                "phase": ["phase", "evolution", "offset", "shift"],
                "evolution": ["evolution", "phase", "time", "seed"],
                "threshold": ["threshold", "cutoff", "low"],
                "feather": ["feather", "softness", "falloff", "smoothness"],
                "softness": ["softness", "feather", "falloff", "blur"],
                "opacity": ["opacity", "alpha", "amount", "mix"],
                "alpha": ["alpha", "opacity", "amount"],
                "stops": ["exposure", "stops", "brightness"],
                "hue": ["hue", "hueShift", "shift"],
                "saturation": ["saturation", "sat"],
                "vibrance": ["vibrance"],
                "lightness": ["lightness", "brightness"],
                "seed": ["seed", "randomSeed"],
            }
            all_kf_keys = set(vals.keys()) | set(fx_chan_kfs.keys())

            def _norm_to_schema(raw_v: float, pdef: Dict[str, Any]) -> float:
                pmin = pdef.get("min")
                pmax = pdef.get("max")
                v = float(raw_v)
                if isinstance(pmax, (int, float)) and pmax <= 2.5 and abs(v) > max(3.0, float(pmax) * 2.0):
                    v = v / 100.0
                if isinstance(pmin, (int, float)):
                    v = max(float(pmin), v)
                if isinstance(pmax, (int, float)):
                    v = min(float(pmax), v)
                return v

            for pid, pdef in valid_params.items():
                ptype = pdef.get("type", "float")
                if ptype == "color":
                    if pid in vals:
                        p_vals[pid] = _int_to_argb_hex(vals[pid])
                    elif any(k in vals for k in ("colorR", "colorG", "colorB")) and pid in ("color", "tint", "color1"):
                        p_vals[pid] = _rgb_floats_to_hex(vals.get("colorR", 1.0), vals.get("colorG", 1.0), vals.get("colorB", 1.0))
                    continue
                if ptype == "point":
                    for xk, yk in ((f"{pid}X", f"{pid}Y"), ("centerX", "centerY"), ("offsetX", "offsetY"), ("posX", "posY"), ("positionX", "positionY")):
                        if xk in all_kf_keys or yk in all_kf_keys:
                            dvec = pdef.get("default") if isinstance(pdef.get("default"), list) and len(pdef.get("default")) >= 2 else [0.0, 0.0]
                            is_uv = isinstance(pdef.get("max"), (int, float)) and float(pdef["max"]) <= 3.0
                            _bind_point(
                                xk, yk, pid, float(dvec[0]), float(dvec[1]),
                                (lambda vx: vx / max(1.0, float(canvas_w)) if abs(vx) > 2.5 else vx) if is_uv else (lambda vx: vx * canvas_w if abs(vx) <= 2.0 else vx),
                                (lambda vy: vy / max(1.0, float(canvas_h)) if abs(vy) > 2.5 else vy) if is_uv else (lambda vy: vy * canvas_h if abs(vy) <= 2.0 else vy),
                            )
                            break
                    continue

                matched_kf: Optional[str] = None
                if pid in all_kf_keys:
                    matched_kf = pid
                else:
                    for cand in _GENERIC_ALIASES.get(pid, []):
                        if cand in all_kf_keys:
                            matched_kf = cand
                            break
                if matched_kf is not None:
                    raw_val = vals.get(matched_kf)
                    if ptype == "switch":
                        p_vals[pid] = "true" if bool(raw_val) and str(raw_val).lower() not in ("0", "0.0", "false") else "false"
                    else:
                        d_num = float(pdef.get("default", 0.0)) if isinstance(pdef.get("default"), (int, float)) else 0.0
                        v0 = float(raw_val) if isinstance(raw_val, (int, float)) else d_num
                        _bind_scalar(matched_kf, pid, v0, lambda x, pd=pdef: _norm_to_schema(x, pd))
                elif pid in ("hue", "angle", "rotation", "stops", "vibrance", "lightness"):
                    # Pin non-neutral zero-able AbsentMotion defaults to 0.0 when Keyflow omitted the channel
                    d_def = pdef.get("default", 0.0)
                    if isinstance(d_def, (int, float)) and abs(float(d_def)) > 1e-4:
                        p_vals[pid] = "0.000000"

    return p_vals, p_kfs


def _build_effect_element(
    absent_key: str,
    param_values: Dict[str, str],
    param_kfs: Optional[Dict[str, List[Dict[str, str]]]] = None,
    hidden: bool = False,
) -> Optional[ET.Element]:
    sch = get_effect_schema(absent_key)
    if not sch:
        return None
    attrib = {"id": sch["absentId"]}
    if hidden:
        attrib["hidden"] = "true"
    eff = ET.Element("effect", attrib)
    kfs_map = param_kfs or {}

    for p in sch.get("params", []):
        pid = p["id"]
        ptype = p.get("type", "float")
        if pid in param_values or pid in kfs_map:
            val_str = param_values.get(pid)
            kfs = kfs_map.get(pid, [])
            p_attr: Dict[str, str] = {"name": pid, "type": ptype}
            if not kfs and val_str is not None:
                p_attr["value"] = str(val_str)
            elif not kfs:
                # Default value fallback
                d = p.get("default", 0.0)
                if isinstance(d, list):
                    p_attr["value"] = ",".join(f"{float(x):.6f}" for x in d)
                elif isinstance(d, bool):
                    p_attr["value"] = "true" if d else "false"
                elif isinstance(d, (int, float)):
                    p_attr["value"] = f"{float(d):.6f}"
                else:
                    p_attr["value"] = _int_to_argb_hex(str(d)) if str(d).startswith("#") else str(d)
            prop_el = ET.SubElement(eff, "property", p_attr)
            for kf in kfs:
                ET.SubElement(prop_el, "kf", kf)
        else:
            # Populate canonical default from xmlSnippet/schema only when needed? Keep XML concise:
            # AbsentMotion fills defaults automatically for omitted properties, except choice/style where schema default applies.
            pass

    return eff


# ---------------------------------------------------------------------------
# 3D & 2D Per-Character / Per-Word Text Animator Compiler
# ---------------------------------------------------------------------------

def _measure_glyph_offsets(text: str, font_path: Optional[Path], px_size: float, tracking_px: float = 0.0) -> List[Tuple[str, float, float]]:
    """Return list of `(char, center_x_offset_from_word_center, char_width)` in canvas pixels using FreeType when available."""
    chars = list(text)
    if not chars:
        return []
    advances: List[float] = []
    pil_font = None
    if font_path and font_path.is_file():
        try:
            from PIL import ImageFont
            pil_font = ImageFont.truetype(str(font_path), max(8, int(round(px_size))))
        except Exception:
            pil_font = None
    for ch in chars:
        if pil_font is not None:
            try:
                adv = float(pil_font.getlength(ch))
            except Exception:
                bb = pil_font.getbbox(ch)
                adv = float(bb[2] - bb[0]) if bb else px_size * 0.55
        else:
            adv = px_size * (0.30 if ch == " " else 0.58)
        advances.append(max(1.0, adv))

    total_w = sum(advances) + tracking_px * max(0, len(chars) - 1)
    cursor = -0.5 * total_w
    result: List[Tuple[str, float, float]] = []
    for ch, adv in zip(chars, advances):
        cx = cursor + 0.5 * adv
        result.append((ch, cx, adv))
        cursor += adv + tracking_px
    return result


def _animator_needs_3d_split(anim: Dict[str, Any]) -> bool:
    if not anim.get("isEnabled", True):
        return False
    for k in ("fromRotationX", "fromRotationY", "fromPositionZ", "wigglePositionX", "wigglePositionY"):
        if abs(float(anim.get(k, 0.0) or 0.0)) > 0.5:
            return True
    for k in ("fromRotationXKfs", "fromRotationYKfs", "fromPositionZKfs", "wigglePositionXKfs", "wigglePositionYKfs"):
        if anim.get(k):
            return True
    # Also split if radial/linear gradient + multi-stage strengthKfs (in + hold + out) so per-char opacity/scale matches 100%
    if len(anim.get("strengthKfs") or []) >= 3:
        return True
    return False


def _extract_animator_window(anim: Dict[str, Any], in_ms: int, out_ms: int) -> Tuple[float, float, str]:
    """Extract `[anim_start_ms, anim_end_ms, easing_str]` from Keyflow `strengthKfs` or `keyframes`."""
    skfs = anim.get("strengthKfs") or []
    if len(skfs) >= 2:
        pts = sorted(skfs, key=lambda x: float(x.get("t", in_ms)))
        t0 = float(pts[0].get("t", in_ms))
        t1 = float(pts[1].get("t", out_ms))
        ease = _kf_easing_to_am(pts[0], pts[1]) or "cubicBezier 0.2200 1.0000 0.3600 1.0000"
        return t0, max(t0 + 32.0, t1), ease
    akfs = anim.get("keyframes") or []
    if len(akfs) >= 2:
        t0 = float(in_ms) + float(akfs[0].get("timeMs", 0.0))
        t1 = float(in_ms) + float(akfs[-1].get("timeMs", 600.0))
        x1 = max(0.0, min(1.0, float(akfs[0].get("easeOutTx", 0.33))))
        y1 = float(akfs[0].get("easeOutTy", 0.0))
        x2 = max(0.0, min(1.0, float(akfs[-1].get("easeInTx", 0.66))))
        y2 = float(akfs[-1].get("easeInTy", 1.0))
        return t0, max(t0 + 32.0, t1), f"cubicBezier {x1:.4f} {y1:.4f} {x2:.4f} {y2:.4f}"
    return float(in_ms), min(float(out_ms), float(in_ms) + 700.0), "cubicBezier 0.2200 1.0000 0.3600 1.0000"


def _build_staggered_strength_points(
    anim: Dict[str, Any],
    in_ms: int,
    out_ms: int,
    stagger_offset_ms: float,
) -> List[Tuple[float, float, Optional[str]]]:
    """Build normalized `(t_norm, s_progress_0_to_1, ease_str)` points across `[in_ms, out_ms]` for one staggered glyph.
    Correctly handles multi-keyframe `strengthKfs` (e.g. animate-in -> hold at 100 -> animate-out) AND split layers (`_r_`)
    whose animator keyframes started prior to `in_ms`.
    """
    dur = max(1.0, float(out_ms - in_ms))
    raw_skfs = anim.get("strengthKfs") or []
    shifted: List[Dict[str, Any]] = []
    if len(raw_skfs) >= 2:
        for k in sorted(raw_skfs, key=lambda item: float(item.get("t", 0.0))):
            nk = dict(k)
            nk["t"] = float(k.get("t", 0.0)) + stagger_offset_ms
            shifted.append(nk)
    else:
        t0, t1, _ = _extract_animator_window(anim, in_ms, out_ms)
        akfs = anim.get("keyframes") or []
        x1 = float(akfs[0].get("easeOutTx", 0.33)) if len(akfs) >= 2 else 0.22
        y1 = float(akfs[0].get("easeOutTy", 0.0)) if len(akfs) >= 2 else 1.0
        x2 = float(akfs[-1].get("easeInTx", 0.66)) if len(akfs) >= 2 else 0.36
        y2 = float(akfs[-1].get("easeInTy", 1.0)) if len(akfs) >= 2 else 1.0
        shifted = [
            {"t": t0 + stagger_offset_ms, "v": 0.0, "i": "BEZIER", "eox": x1, "eoy": y1},
            {"t": t1 + stagger_offset_ms, "v": 100.0, "i": "LINEAR", "eix": x2, "eiy": y2},
        ]

    # Sample exact strength at layer start `in_ms` and layer end `out_ms`, plus all interior shifted keyframes
    s_in = _sample_kf_track(shifted, float(in_ms), 100.0) / 100.0
    s_out = _sample_kf_track(shifted, float(out_ms), 100.0) / 100.0

    pts: List[Tuple[float, float, Optional[str]]] = [(0.0, s_in, None)]
    for idx, k in enumerate(shifted):
        tk = float(k["t"])
        if float(in_ms) + 1.0 < tk < float(out_ms) - 1.0:
            tn = max(0.0, min(1.0, (tk - float(in_ms)) / dur))
            ease: Optional[str] = None
            if idx > 0:
                ease = _kf_easing_to_am(shifted[idx - 1], k)
            pts.append((tn, float(k.get("v", 100.0)) / 100.0, ease))

    # Determine easing arriving at out_ms if out_ms lies inside an active segment
    out_ease: Optional[str] = None
    for idx in range(len(shifted) - 1):
        if float(shifted[idx]["t"]) < float(out_ms) <= float(shifted[idx + 1]["t"]):
            out_ease = _kf_easing_to_am(shifted[idx], shifted[idx + 1])
            break
    pts.append((1.0, s_out, out_ease))

    # Deduplicate close timestamps
    dedup: List[Tuple[float, float, Optional[str]]] = []
    for tn, sv, es in pts:
        if dedup and abs(dedup[-1][0] - tn) < 1e-4:
            dedup[-1] = (tn, sv, es or dedup[-1][2])
        else:
            dedup.append((tn, sv, es))
    if dedup:
        dedup[0] = (dedup[0][0], dedup[0][1], None)
    return dedup


# ---------------------------------------------------------------------------
# Import Compiler: Keyflow `.kf` -> AbsentMotion XML (& Official Alight Motion)
# ---------------------------------------------------------------------------

def _intrinsic_layer_box(layer: Dict[str, Any], canvas_w: int, canvas_h: int) -> Tuple[float, float]:
    t = str(layer.get("type", "")).upper()
    c = layer.get("content") or {}
    if t == "NULL":
        return 200.0, 200.0
    if t == "VIDEO" or t == "IMAGE" or t == "DEPTH":
        return float(c.get("originalWidth") or c.get("width") or canvas_w), float(c.get("originalHeight") or c.get("height") or canvas_h)
    if t in ("TEXT", "SOLID"):
        return float(c.get("width") or 0.0), float(c.get("height") or 0.0)
    if t in ("SHAPE", "VECTOR"):
        return float(c.get("width") or (canvas_w if t == "VECTOR" else 200.0)), float(c.get("height") or (canvas_h if t == "VECTOR" else 200.0))
    return 0.0, 0.0


def _kf_points_to_svg_d(points: List[Any], closed: bool = True, box_w: float = 0.0, box_h: float = 0.0) -> str:
    """Convert Keyflow Bezier/polygon point lists `[{x, y, inX, inY, outX, outY}]` or `[[x, y]]` into centered SVG path `d`."""
    if not points:
        return ""
    pts: List[Tuple[float, float, float, float, float, float]] = []
    cx, cy = box_w * 0.5, box_h * 0.5
    for pt in points:
        if isinstance(pt, dict):
            x = float(pt.get("x", 0.0)) - cx
            y = float(pt.get("y", 0.0)) - cy
            ix = float(pt.get("inX", pt.get("cp1x", x + cx))) - cx
            iy = float(pt.get("inY", pt.get("cp1y", y + cy))) - cy
            ox = float(pt.get("outX", pt.get("cp2x", x + cx))) - cx
            oy = float(pt.get("outY", pt.get("cp2y", y + cy))) - cy
            pts.append((x, y, ix, iy, ox, oy))
        elif isinstance(pt, (list, tuple)) and len(pt) >= 2:
            x = float(pt[0]) - cx
            y = float(pt[1]) - cy
            pts.append((x, y, x, y, x, y))
    if not pts:
        return ""
    cmds = [f"M {pts[0][0]:.2f} {pts[0][1]:.2f}"]
    n = len(pts)
    limit = n if closed else (n - 1)
    for i in range(limit):
        p0 = pts[i]
        p1 = pts[(i + 1) % n]
        has_curve = (
            abs(p0[4] - p0[0]) > 1e-3
            or abs(p0[5] - p0[1]) > 1e-3
            or abs(p1[2] - p1[0]) > 1e-3
            or abs(p1[3] - p1[1]) > 1e-3
        )
        if has_curve:
            cmds.append(f"C {p0[4]:.2f} {p0[5]:.2f} {p1[2]:.2f} {p1[3]:.2f} {p1[0]:.2f} {p1[1]:.2f}")
        else:
            cmds.append(f"L {p1[0]:.2f} {p1[1]:.2f}")
    if closed:
        cmds.append("Z")
    return " ".join(cmds)


def _apply_text_style_and_fill(
    el: ET.Element,
    content: Dict[str, Any],
    px_per_unit: float,
    word_w: Optional[float] = None,
    char_cx_off: Optional[float] = None,
    char_box_w: Optional[float] = None,
    grad_overrides: Optional[Dict[str, float]] = None,
    grad_kfs: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    in_ms: int = 0,
    out_ms: int = 1000,
    char_box_h: Optional[float] = None,
) -> None:
    grad = content.get("gradient")
    has_anim_grad = False
    if isinstance(grad, dict) and grad.get("enabled") and grad_kfs:
        for gk in ("cx", "cy", "end", "angle"):
            trk = grad_kfs.get(gk)
            if trk and len(trk) >= 2:
                v0 = _sample_kf_track(trk, float(in_ms), float(grad.get(gk, 50.0)))
                v1 = _sample_kf_track(trk, float(out_ms), float(grad.get(gk, 50.0)))
                if abs(v1 - v0) > 1e-2 or any(
                    float(in_ms) + 1.0 < float(k.get("t", 0.0)) < float(out_ms) - 1.0
                    for k in trk
                ):
                    has_anim_grad = True
                    break

    if isinstance(grad, dict) and grad.get("enabled") and has_anim_grad and grad_kfs:
        # True keyframe-animated gradient via `absent.gradientoverlay` (100% supported in AbsentMotion & Official AM!)
        el.attrib["fillType"] = "color"
        ET.SubElement(el, "fillColor", {"value": "#ffffffff"})
        gtype = str(grad.get("type", "LINEAR")).lower()
        shape_choice = "1.000000" if gtype == "radial" else ("3.000000" if gtype == "sweep" else "0.000000")
        sc = _int_to_argb_hex(grad.get("startColor"), "#ffffffff")
        ec = _int_to_argb_hex(grad.get("endColor"), "#ff888888")
        ref_w = float(word_w or content.get("width") or 400.0)
        ref_h = float(char_box_h or content.get("height") or (float(content.get("fontSize") or 48.0) * px_per_unit * 1.25))
        c_off = float(char_cx_off or 0.0)

        off_val, off_kfs = _merge_kf_channels(
            [
                (grad_kfs.get("cx"), float(grad.get("cx", 50.0)), lambda vx, rw=ref_w, co=c_off: (vx / 100.0 - 0.5) * rw - co),
                (grad_kfs.get("cy"), float(grad.get("cy", 50.0)), lambda vy, rh=ref_h: (vy / 100.0 - 0.5) * rh),
            ],
            in_ms,
            out_ms,
            lambda arr: f"{arr[0]:.4f},{arr[1]:.4f}",
        )
        sc_ratio = (ref_w / max(32.0, float(char_box_w))) if (word_w and char_box_w and char_box_w > 1.0) else 1.0
        scl_val, scl_kfs = _merge_kf_channels(
            [(grad_kfs.get("end"), float(grad.get("end", 100.0)), lambda ve, sr=sc_ratio: max(0.1, min(10.0, (ve / 100.0) * sr)))],
            in_ms,
            out_ms,
            lambda arr: f"{arr[0]:.6f}",
        )
        ang_val, ang_kfs = _merge_kf_channels(
            [(grad_kfs.get("angle"), float(grad.get("angle", 90.0)), lambda va: va)],
            in_ms,
            out_ms,
            lambda arr: f"{arr[0]:.4f}",
        )
        go_vals = {
            "color1": sc,
            "color2": ec,
            "shape": shape_choice,
            "angle": ang_val,
            "scale": scl_val,
            "opacity": "1.000000",
            "blend": "0.000000",
            "offset": off_val,
            "style": "0.000000",
            "look": "0.000000",
        }
        go_kfs: Dict[str, List[Dict[str, str]]] = {}
        if off_kfs:
            go_kfs["offset"] = off_kfs
        if scl_kfs:
            go_kfs["scale"] = scl_kfs
        if ang_kfs:
            go_kfs["angle"] = ang_kfs
        go_el = _build_effect_element("gradientoverlay", go_vals, go_kfs)
        if go_el is not None:
            el.append(go_el)
    elif isinstance(grad, dict) and grad.get("enabled"):
        gov = grad_overrides or {}
        el.attrib["fillType"] = "gradient"
        gtype = str(grad.get("type", "LINEAR")).lower()
        if gtype not in ("linear", "radial", "sweep"):
            gtype = "linear"
        sc = _int_to_argb_hex(grad.get("startColor"), "#ffffffff")
        ec = _int_to_argb_hex(grad.get("endColor"), "#ff888888")
        cx = float(gov.get("cx", grad.get("cx", 50.0))) / 100.0
        cy = float(gov.get("cy", grad.get("cy", 50.0))) / 100.0
        g_end = float(gov.get("end", grad.get("end", 100.0)))
        g_ang = float(gov.get("angle", grad.get("angle", 90.0)))

        # Project word-space gradient UV into this split character's local [0..1] box when split!
        if word_w and char_cx_off is not None and char_box_w and char_box_w > 1.0:
            word_cx_px = (cx - 0.5) * word_w
            local_cx = 0.5 + (word_cx_px - char_cx_off) / char_box_w
            if gtype == "radial":
                rad_px = max(24.0, (g_end / 100.0) * (word_w * 0.52))
                local_rad = rad_px / char_box_w
                start_pt = f"{local_cx:.4f},{cy:.4f}"
                end_pt = f"{local_cx + local_rad:.4f},{cy:.4f}"
            else:
                ang = math.radians(g_ang)
                dx_px, dy_u = 0.5 * word_w * math.cos(ang), 0.5 * math.sin(ang)
                start_pt = f"{local_cx - dx_px / char_box_w:.4f},{0.5 - dy_u:.4f}"
                end_pt = f"{local_cx + dx_px / char_box_w:.4f},{0.5 + dy_u:.4f}"
        else:
            if gtype == "radial":
                end_r = max(0.05, (g_end / 100.0) * 0.52)
                start_pt = f"{cx:.4f},{cy:.4f}"
                end_pt = f"{cx + end_r:.4f},{cy:.4f}"
            else:
                ang = math.radians(g_ang)
                dx, dy = 0.5 * math.cos(ang), 0.5 * math.sin(ang)
                start_pt = f"{0.5 - dx:.4f},{0.5 - dy:.4f}"
                end_pt = f"{0.5 + dx:.4f},{0.5 + dy:.4f}"
        ET.SubElement(el, "gradient", {
            "type": gtype,
            "startColor": sc,
            "endColor": ec,
            "start": start_pt,
            "end": end_pt,
        })
    else:
        el.attrib["fillType"] = "color"
        ET.SubElement(el, "fillColor", {"value": _int_to_argb_hex(content.get("color"), "#ffffffff")})

    sw = float(content.get("strokeWidth") or 0.0)
    if sw > 0.05:
        bd = ET.SubElement(el, "border", {"enabled": "true", "direction": "outside"})
        ET.SubElement(bd, "color", {"value": _int_to_argb_hex(content.get("strokeColor"), "#ff000000")})
        ET.SubElement(bd, "size", {"value": f"{sw * px_per_unit * 0.5:.2f}"})
        ET.SubElement(bd, "opacity", {"value": "1.0"})
        ET.SubElement(bd, "hardness", {"value": "1.0"})
        ET.SubElement(bd, "offset", {"value": "0.0,0.0"})


def import_kf_project(
    kf_path: Path,
    out_xml: Path,
    media_dir: Optional[Path] = None,
    amproj_out: Optional[Path] = None,
    target: str = "absentmotion",
    drop_unsupported: bool = False,
    bloom: bool = False,
    bloom_intensity: float = 1.0,
) -> Dict[str, Any]:
    """Import a Keyflow Android `.kf` ZIP archive into an AbsentMotion `.xml` (and optional `.amproj` / Official AM)."""
    kf_path = Path(kf_path)
    if not kf_path.is_file() or not zipfile.is_zipfile(kf_path):
        raise ValueError(f"Not a valid Keyflow .kf ZIP archive: {kf_path}")

    out_xml = Path(out_xml)
    out_xml.parent.mkdir(parents=True, exist_ok=True)
    assets_dir = Path(media_dir) if media_dir else (out_xml.parent / f"{out_xml.stem}_assets")
    assets_dir.mkdir(parents=True, exist_ok=True)
    fonts_dir = assets_dir / "fonts"
    fonts_dir.mkdir(parents=True, exist_ok=True)

    extracted_media: Dict[str, Path] = {}
    extracted_fonts: Dict[str, Path] = {}

    with zipfile.ZipFile(kf_path, "r") as zf:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8")) if "manifest.json" in zf.namelist() else {}
        if "project.json" not in zf.namelist():
            raise ValueError(f"Missing project.json inside {kf_path}")
        proj = json.loads(zf.read("project.json").decode("utf-8"))

        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            base = Path(name).name
            if name.startswith("media/") and base:
                dest = assets_dir / base
                dest.write_bytes(zf.read(name))
                extracted_media[base] = dest
            elif name.startswith("fonts/") and base:
                dest = fonts_dir / base
                dest.write_bytes(zf.read(name))
                # Also copy to assets_dir root so flat --media-dir lookups resolve immediately
                flat_dest = assets_dir / base
                if not flat_dest.exists():
                    shutil.copy2(dest, flat_dest)
                extracted_fonts[base] = dest

    p_meta = manifest.get("project") or {}
    title = str(p_meta.get("name") or kf_path.stem)
    fps = int(round(float(p_meta.get("fps") or 60)))
    canvas_w, canvas_h = _parse_ratio_resolution(p_meta.get("ratio", "16:9"), p_meta.get("resolution", "1080p"))
    # Detect exact video resolution when full-screen media has 1072p hardware alignment
    layers_raw: List[Dict[str, Any]] = list(proj.get("layers") or [])
    total_ms = max([int(l.get("outPointMs", 0)) for l in layers_raw] + [1000])
    bg_hex = _int_to_argb_hex(proj.get("backgroundColor", 0xFF000000), "#ff000000")
    px_per_unit = float(proj.get("textPxPerUnit") or 2.75)
    shutter_angle = float(proj.get("shutterAngle") or 180.0)
    motion_blur_map: Dict[str, Any] = proj.get("motionBlur") or {}

    has_any_3d = any(
        bool(l.get("is3D")) or str(l.get("type", "")).upper() in ("CAMERA", "LIGHT", "MODEL")
        for l in layers_raw
    ) or bool(proj.get("kfPosZ")) or bool(proj.get("kfRotateX")) or bool(proj.get("kfRotateY"))

    scene_attrib: Dict[str, str] = {
        "title": title,
        "width": str(canvas_w),
        "height": str(canvas_h),
        "exportWidth": str(canvas_w),
        "exportHeight": str(canvas_h),
        "precompose": "dynamicResolution",
        "bgcolor": bg_hex,
        "totalTime": str(total_ms),
        "fps": str(fps),
        "modifiedTime": str(int(time.time() * 1000)),
        "amver": "273",
        "ffver": "106",
    }
    if has_any_3d:
        scene_attrib["depthOrder"] = "true"

    root = ET.Element("scene", scene_attrib)

    # Bookmarks / markers
    for mk in proj.get("markers") or []:
        if isinstance(mk, (int, float)):
            ET.SubElement(root, "bookmark", {"t": str(max(0, int(round(float(mk)))))})
        elif isinstance(mk, dict) and "t" in mk:
            b_attr = {"t": str(max(0, int(round(float(mk["t"])))))}
            if mk.get("name"):
                b_attr["label"] = str(mk["name"])
            ET.SubElement(root, "bookmark", b_attr)

    # Declare <media> tags
    for m_name in sorted(extracted_media.keys()):
        if not m_name.startswith("vidthumb_"):
            ET.SubElement(root, "media", {"uri": m_name, "orientation": "0"})

    # Allocate deterministic integer IDs for every Keyflow string layer ID
    id_map: Dict[str, int] = {}
    next_id = 100
    for l in layers_raw:
        lid = str(l.get("id", ""))
        if lid and lid not in id_map:
            id_map[lid] = next_id
            next_id += 1

    by_kf_id: Dict[str, Dict[str, Any]] = {str(l.get("id")): l for l in layers_raw if l.get("id")}
    fx_map: Dict[str, List[Dict[str, Any]]] = proj.get("fx") or {}
    kf_channels: Dict[str, Dict[str, List[Dict[str, Any]]]] = proj.get("kfChannels") or {}
    mask_modes: Dict[str, str] = proj.get("maskMode") or {}
    blend_modes: Dict[str, str] = proj.get("blendMode") or {}
    visibility_map: Dict[str, Any] = proj.get("visibility") or {}

    # Identify pass-through 3D groups vs Precomp (<embedScene>) groups (masked, FX-bearing, or non-collapsed)
    group_has_mask: Set[str] = set()
    for mask_lid in mask_modes.keys():
        gid = (by_kf_id.get(mask_lid) or {}).get("groupId")
        if gid:
            group_has_mask.add(str(gid))

    precomp_groups: Set[str] = set(group_has_mask)
    for l in layers_raw:
        if str(l.get("type", "")).upper() == "GROUP":
            glid = str(l.get("id", ""))
            gcontent = l.get("content") or {}
            gblend = str(blend_modes.get(glid, "Normal")).strip().lower()
            if (
                bool(fx_map.get(glid))
                or not bool(gcontent.get("collapse", True))
                or (gblend and gblend != "normal")
            ):
                precomp_groups.add(glid)

    explicit_audio_assets: Set[str] = {
        Path(str((l.get("content") or {}).get("assetPath") or "").replace("keyflow:/asset/", "")).name
        for l in layers_raw
        if str(l.get("type", "")).upper() == "AUDIO"
    }
    explicit_audio_assets.discard("")

    # Index fx animated channels, audio volume, blend opacity/strength, time remap, gradient, camera DOF/zoom, and 3D extrude/bevel
    fx_kfs_lookup: Dict[Tuple[str, str], Dict[str, List[Dict[str, Any]]]] = {}
    audio_vol_kfs: Dict[str, List[Dict[str, Any]]] = {}
    blend_op_kfs: Dict[str, List[Dict[str, Any]]] = {}
    blend_strength_kfs: Dict[str, List[Dict[str, Any]]] = {}
    time_remap_kfs: Dict[str, List[Dict[str, Any]]] = {}
    grad_kfs_lookup: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    cam_kfs_lookup: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    extrude_kfs_lookup: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    light_kfs_lookup: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
    for chan_key, per_layer in kf_channels.items():
        if not isinstance(per_layer, dict):
            continue
        parts = chan_key.split(":")
        if len(parts) == 3 and parts[0] == "fx":
            _, inst_id, param_name = parts
            for lid, klist in per_layer.items():
                fx_kfs_lookup.setdefault((lid, inst_id), {})[param_name] = klist
        elif len(parts) >= 2 and parts[0] == "audio" and parts[-1] == "volume":
            for lid, klist in per_layer.items():
                audio_vol_kfs[lid] = klist
        elif len(parts) >= 2 and parts[0] == "blend" and parts[-1] == "opacity":
            for lid, klist in per_layer.items():
                blend_op_kfs[lid] = klist
        elif len(parts) >= 2 and parts[0] == "blend" and parts[-1] == "strength":
            for lid, klist in per_layer.items():
                blend_strength_kfs[lid] = klist
        elif len(parts) >= 2 and parts[0] == "time" and parts[-1] == "remap":
            for lid, klist in per_layer.items():
                time_remap_kfs[lid] = klist
        elif len(parts) == 2 and parts[0] == "grad":
            g_prop = parts[1]
            for lid, klist in per_layer.items():
                grad_kfs_lookup.setdefault(lid, {})[g_prop] = klist
        elif len(parts) == 2 and parts[0] == "camera":
            c_prop = parts[1]
            for lid, klist in per_layer.items():
                cam_kfs_lookup.setdefault(lid, {})[c_prop] = klist
        elif len(parts) == 2 and parts[0] in ("text", "shape") and parts[1] in ("depth", "bevel", "relief"):
            e_prop = parts[1]
            for lid, klist in per_layer.items():
                extrude_kfs_lookup.setdefault(lid, {})[e_prop] = klist
        elif len(parts) >= 2 and parts[0] == "light":
            l_prop = ":".join(parts[1:])
            for lid, klist in per_layer.items():
                light_kfs_lookup.setdefault(lid, {})[l_prop] = klist

    # Default focal length matching shared/cpp/camera.cpp (kDefaultFov = 60 deg)
    default_focal = max(canvas_w, canvas_h) / (2.0 * math.tan(math.radians(30.0)))

    stats = {
        "layersImported": 0,
        "effectsMapped": 0,
        "unmappedEffects": [],
        "split3dTextLayers": 0,
        "maskedGroups": 0,
        "shutterAngle": shutter_angle,
        "hasMotionBlur": any(str(v).lower() == "true" for v in motion_blur_map.values()),
    }

    def _fget(map_name: str, lid: str, default: float) -> float:
        raw = (proj.get(map_name) or {}).get(lid)
        if raw is None:
            return default
        try:
            return float(raw)
        except (TypeError, ValueError):
            return default

    def _effective_parent_kf_id(layer: Dict[str, Any], inside_precomp_group: bool) -> Optional[str]:
        pid = layer.get("parentId")
        if pid and str(pid) in id_map:
            if inside_precomp_group:
                # Only keep parent if parent is inside the same embedScene
                if (by_kf_id.get(str(pid)) or {}).get("groupId") == layer.get("groupId"):
                    return str(pid)
                return None
            return str(pid)
        gid = layer.get("groupId")
        if gid and not inside_precomp_group and str(gid) in id_map and str(gid) not in precomp_groups:
            # Attach unparented members of a pass-through group to the group's null controller if group is animated
            g_id_s = str(gid)
            g_moved = (
                abs(_fget("transformX", g_id_s, 0.0)) > 0.5
                or abs(_fget("transformY", g_id_s, 0.0)) > 0.5
                or g_id_s in (proj.get("kfPosX") or {})
                or g_id_s in (proj.get("kfPosY") or {})
                or g_id_s in (proj.get("kfScale") or {})
                or g_id_s in (proj.get("kfRotate") or {})
            )
            if g_moved:
                return g_id_s
        return None

    def _ancestor_passthrough_groups(layer: Dict[str, Any], inside_precomp_group: bool) -> List[Dict[str, Any]]:
        if inside_precomp_group:
            return []
        res_grps: List[Dict[str, Any]] = []
        seen_g: Set[str] = set()
        cur_gid = layer.get("groupId")
        while cur_gid:
            gs = str(cur_gid)
            if gs in seen_g or gs in precomp_groups:
                break
            seen_g.add(gs)
            g_obj = by_kf_id.get(gs)
            if not g_obj:
                break
            res_grps.append(g_obj)
            cur_gid = g_obj.get("groupId")
        return res_grps

    def _eval_single_layer_opacity_at(olid: str, t_ms: float) -> float:
        op_b = _fget("opacity", olid, 1.0)
        op_b = op_b / 100.0 if op_b > 1.001 else op_b
        bop_b = _fget("blendOpacity", olid, 1.0)
        bop_b = bop_b / 100.0 if bop_b > 1.001 else bop_b
        bst_b = _fget("blendStrength", olid, 1.0)
        bst_b = bst_b / 100.0 if bst_b > 1.001 else bst_b
        kop_list = (proj.get("kfOpacity") or {}).get(olid)
        if kop_list:
            v1 = _sample_kf_track(kop_list, t_ms, op_b)
            v1 = v1 / 100.0 if v1 > 1.001 else v1
        else:
            v1 = op_b
        bop_list = blend_op_kfs.get(olid)
        if bop_list:
            v2 = _sample_kf_track(bop_list, t_ms, bop_b)
            v2 = v2 / 100.0 if v2 > 1.001 else v2
        else:
            v2 = bop_b
        bst_list = blend_strength_kfs.get(olid)
        if bst_list:
            v3 = _sample_kf_track(bst_list, t_ms, bst_b)
            v3 = v3 / 100.0 if v3 > 1.001 else v3
        else:
            v3 = bst_b
        return max(0.0, min(1.0, v1 * v2 * v3))

    def _build_combined_opacity(
        opacity_lids: List[str],
        in_ms: int,
        out_ms: int,
        char_s_pts: Optional[List[Tuple[float, float, Optional[str]]]] = None,
        from_op: float = 1.0,
    ) -> Tuple[str, List[Dict[str, str]]]:
        dur = max(1.0, float(out_ms - in_ms))
        t_norms: List[Tuple[float, Optional[str]]] = [(0.0, None), (1.0, None)]
        for olid in opacity_lids:
            for track in ((proj.get("kfOpacity") or {}).get(olid), blend_op_kfs.get(olid), blend_strength_kfs.get(olid)):
                if not track:
                    continue
                s_trk = sorted(track, key=lambda item: float(item.get("t", 0.0)))
                for idx, k in enumerate(s_trk):
                    tk = float(k.get("t", 0.0))
                    if float(in_ms) + 0.5 < tk < float(out_ms) - 0.5:
                        tn = max(0.0, min(1.0, (tk - float(in_ms)) / dur))
                        es = _kf_easing_to_am(s_trk[idx - 1], k) if idx > 0 else None
                        t_norms.append((tn, es))
                for idx in range(len(s_trk) - 1):
                    if float(s_trk[idx].get("t", 0.0)) < float(out_ms) <= float(s_trk[idx + 1].get("t", 0.0)):
                        t_norms.append((1.0, _kf_easing_to_am(s_trk[idx], s_trk[idx + 1])))
                        break
        if char_s_pts:
            for tn, _, es in char_s_pts:
                t_norms.append((max(0.0, min(1.0, tn)), es))

        t_norms.sort(key=lambda pair: pair[0])
        merged_pts: List[Tuple[float, Optional[str]]] = []
        for tn, es in t_norms:
            if merged_pts and abs(merged_pts[-1][0] - tn) < 1e-4:
                merged_pts[-1] = (tn, es or merged_pts[-1][1])
            else:
                merged_pts.append((tn, es))
        if merged_pts:
            merged_pts[0] = (merged_pts[0][0], None)

        def _interp_char_sv(tn_q: float) -> float:
            if not char_s_pts:
                return 1.0
            if tn_q <= char_s_pts[0][0]:
                return char_s_pts[0][1]
            if tn_q >= char_s_pts[-1][0]:
                return char_s_pts[-1][1]
            for i in range(len(char_s_pts) - 1):
                t0, s0, _ = char_s_pts[i]
                t1, s1, _ = char_s_pts[i + 1]
                if t0 <= tn_q <= t1:
                    u = (tn_q - t0) / max(1e-6, t1 - t0)
                    return s0 + (s1 - s0) * u
            return char_s_pts[-1][1]

        samples: List[Tuple[float, str, Optional[str]]] = []
        for tn, es in merged_pts:
            t_ms = float(in_ms) + tn * dur
            prod = 1.0
            for olid in opacity_lids:
                prod *= _eval_single_layer_opacity_at(olid, t_ms)
            if char_s_pts is not None:
                sv = _interp_char_sv(tn)
                prod *= max(0.0, min(1.0, from_op + (1.0 - from_op) * sv))
            samples.append((tn, f"{max(0.0, min(1.0, prod)):.4f}", es))

        uniq_vals = {v for _, v, _ in samples}
        if len(uniq_vals) <= 1:
            return (samples[0][1] if samples else "1.0000"), []
        kfs_out: List[Dict[str, str]] = []
        for idx, (tn, v_str, es) in enumerate(samples):
            d: Dict[str, str] = {"t": f"{tn:.6f}", "v": v_str}
            if idx > 0 and es:
                d["e"] = es
            kfs_out.append(d)
        return samples[0][1], kfs_out

    def _populate_transform(
        el: ET.Element,
        layer: Dict[str, Any],
        parent_kf_id: Optional[str],
        local_w: int,
        local_h: int,
        is_camera: bool = False,
        opacity_lids: Optional[List[str]] = None,
        emit_opacity: bool = True,
    ) -> bool:
        lid = str(layer["id"])
        in_ms = int(layer.get("inPointMs", 0))
        out_ms = max(in_ms + 1, int(layer.get("outPointMs", total_ms)))
        lw, lh = _intrinsic_layer_box(layer, local_w, local_h)
        ax = _fget("anchorX", lid, 0.5)
        ay = _fget("anchorY", lid, 0.5)

        tx0 = _fget("transformX", lid, -lw * ax)
        ty0 = _fget("transformY", lid, -lh * ay)
        tz0 = _fget("transformZ", lid, 0.0)
        scx0 = _fget("scale", lid, 100.0)
        scy_raw = (proj.get("scaleY") or {}).get(lid)
        scy0 = float(scy_raw) if scy_raw is not None else scx0
        rz0 = _fget("rotate", lid, 0.0)
        rx0 = _fget("rotateX", lid, 0.0)
        ry0 = _fget("rotateY", lid, 0.0)
        op0 = _fget("opacity", lid, 1.0)
        bop0 = _fget("blendOpacity", lid, 1.0)

        base_cx = 0.0 if parent_kf_id else (local_w * 0.5)
        base_cy = 0.0 if parent_kf_id else (local_h * 0.5)
        cam_z_bias = -default_focal if is_camera else 0.0

        tr = ET.SubElement(el, "transform")

        # 1. Location (X, Y, Z) - both Keyflow and AbsentMotion use +Z = into screen (away from camera), -Z = toward camera!
        loc_val, loc_kfs = _merge_kf_channels(
            [
                ((proj.get("kfPosX") or {}).get(lid), tx0, lambda vx: base_cx + vx + lw * ax),
                ((proj.get("kfPosY") or {}).get(lid), ty0, lambda vy: base_cy + vy + lh * ay),
                ((proj.get("kfPosZ") or {}).get(lid), tz0, lambda vz: vz + cam_z_bias),
            ],
            in_ms,
            out_ms,
            lambda arr: f"{arr[0]:.2f},{arr[1]:.2f},{arr[2]:.2f}",
        )
        loc_el = ET.SubElement(tr, "location", {} if loc_kfs else {"value": loc_val})
        for kf in loc_kfs:
            ET.SubElement(loc_el, "kf", kf)

        # 2. Pivot if anchor != (0.5, 0.5)
        kfax = (proj.get("kfAnchorX") or {}).get(lid)
        kfay = (proj.get("kfAnchorY") or {}).get(lid)
        if abs(ax - 0.5) > 1e-3 or abs(ay - 0.5) > 1e-3 or kfax or kfay:
            piv_val, piv_kfs = _merge_kf_channels(
                [
                    (kfax, ax, lambda vx: (vx - 0.5) * lw),
                    (kfay, ay, lambda vy: (vy - 0.5) * lh),
                ],
                in_ms,
                out_ms,
                lambda arr: f"{arr[0]:.2f},{arr[1]:.2f}",
            )
            piv_el = ET.SubElement(tr, "pivot", {} if piv_kfs else {"value": piv_val})
            for kf in piv_kfs:
                ET.SubElement(piv_el, "kf", kf)

        # 3. Scale
        kf_scx = (proj.get("kfScale") or {}).get(lid)
        kf_scy = (proj.get("kfScaleY") or {}).get(lid) or kf_scx
        if abs(scx0 - 100.0) > 1e-3 or abs(scy0 - 100.0) > 1e-3 or kf_scx or (proj.get("kfScaleY") or {}).get(lid):
            sc_val, sc_kfs = _merge_kf_channels(
                [
                    (kf_scx, scx0, lambda vx: vx / 100.0),
                    (kf_scy, scy0 if (proj.get("scaleY") or {}).get(lid) is not None else scx0, lambda vy: vy / 100.0),
                ],
                in_ms,
                out_ms,
                lambda arr: f"{arr[0]:.4f},{arr[1]:.4f}",
            )
            sc_el = ET.SubElement(tr, "scale", {} if sc_kfs else {"value": sc_val})
            for kf in sc_kfs:
                ET.SubElement(sc_el, "kf", kf)

        # 4. Rotation Z
        kf_rz = (proj.get("kfRotate") or {}).get(lid)
        if abs(rz0) > 1e-3 or kf_rz:
            rz_val, rz_kfs = _merge_kf_channels(
                [(kf_rz, rz0, lambda vz: vz)],
                in_ms,
                out_ms,
                lambda arr: f"{arr[0]:.2f}",
            )
            rz_el = ET.SubElement(tr, "rotation", {} if rz_kfs else {"value": rz_val})
            for kf in rz_kfs:
                ET.SubElement(rz_el, "kf", kf)

        # 4b. Skew (from `transform` effect's `skew` / `skewX` / `skewY` parameter if present)
        for tfx in fx_map.get(lid) or []:
            if str(tfx.get("specId", "")).strip() == "transform" and bool(tfx.get("enabled", True)):
                tvals = tfx.get("values") or {}
                tkfs = fx_kfs_lookup.get((lid, str(tfx.get("instanceId", ""))), {})
                sk_x0 = float(tvals.get("skew", tvals.get("skewX", 0.0)) or 0.0)
                sk_y0 = float(tvals.get("skewY", 0.0) or 0.0)
                sk_xk = tkfs.get("skew") or tkfs.get("skewX")
                sk_yk = tkfs.get("skewY")
                if abs(sk_x0) > 1e-3 or abs(sk_y0) > 1e-3 or sk_xk or sk_yk:
                    sk_val, sk_kfs = _merge_kf_channels(
                        [
                            (sk_xk, sk_x0, lambda vx: math.radians(vx) if abs(vx) > 1.5 else vx),
                            (sk_yk, sk_y0, lambda vy: math.radians(vy) if abs(vy) > 1.5 else vy),
                        ],
                        in_ms,
                        out_ms,
                        lambda arr: f"{arr[0]:.4f},{arr[1]:.4f}",
                    )
                    sk_el = ET.SubElement(tr, "skew", {} if sk_kfs else {"value": sk_val})
                    for kf in sk_kfs:
                        ET.SubElement(sk_el, "kf", kf)
                break

        # 5. 3D Tilt (rotateX, rotateY)
        kf_rx = (proj.get("kfRotateX") or {}).get(lid)
        kf_ry = (proj.get("kfRotateY") or {}).get(lid)
        uses_3d = bool(layer.get("is3D")) or abs(tz0) > 1e-3 or bool((proj.get("kfPosZ") or {}).get(lid)) or abs(rx0) > 1e-3 or abs(ry0) > 1e-3 or bool(kf_rx) or bool(kf_ry)
        if abs(rx0) > 1e-3 or abs(ry0) > 1e-3 or kf_rx or kf_ry:
            tl_val, tl_kfs = _merge_kf_channels(
                [
                    (kf_rx, rx0, lambda vx: vx),
                    (kf_ry, ry0, lambda vy: vy),
                ],
                in_ms,
                out_ms,
                lambda arr: f"{arr[0]:.2f},{arr[1]:.2f}",
            )
            tl_el = ET.SubElement(tr, "tilt", {} if tl_kfs else {"value": tl_val})
            for kf in tl_kfs:
                ET.SubElement(tl_el, "kf", kf)

        # 6. Opacity (combines transform opacity, blendOpacity, and any pass-through ancestor GROUP opacity)
        if emit_opacity:
            op_chain = opacity_lids if opacity_lids is not None else [lid]
            op_val, op_kfs = _build_combined_opacity(op_chain, in_ms, out_ms)
            if op_kfs or abs(float(op_val) - 1.0) > 1e-3:
                op_el = ET.SubElement(tr, "opacity", {} if op_kfs else {"value": op_val})
                for kf in op_kfs:
                    ET.SubElement(op_el, "kf", kf)

        return uses_3d

    def _attach_layer_effects(
        el: ET.Element,
        layer: Dict[str, Any],
        skip_specs: Optional[Set[str]] = None,
        include_motion_blur: bool = True,
        word_w: Optional[float] = None,
        char_cx_off: Optional[float] = None,
        char_box_w: Optional[float] = None,
    ) -> int:
        lid = str(layer["id"])
        in_ms = int(layer.get("inPointMs", 0))
        out_ms = max(in_ms + 1, int(layer.get("outPointMs", total_ms)))
        added_count = 0

        for fx_item in fx_map.get(lid) or []:
            spec_id = str(fx_item.get("specId", "")).strip()
            if not spec_id or spec_id in KF_RIG_CONTROL_SPECS or (skip_specs and spec_id in skip_specs):
                continue
            enabled = bool(fx_item.get("enabled", True))
            absent_key = KF_SPEC_TO_ABSENT_KEY.get(spec_id)
            if not absent_key:
                # Try stripping underscores to match AbsentMotion short key directly
                cand = spec_id.replace("_", "").lower()
                if get_effect_schema(cand):
                    absent_key = cand
            if not absent_key:
                if spec_id not in stats["unmappedEffects"]:
                    stats["unmappedEffects"].append(spec_id)
                continue

            inst_id = str(fx_item.get("instanceId", ""))
            chan_kfs = fx_kfs_lookup.get((lid, inst_id), {})
            fx_vals = dict(fx_item.get("values") or {})
            if word_w and char_cx_off is not None and char_box_w:
                fx_vals["_word_w"] = word_w
                fx_vals["_char_cx"] = char_cx_off
                fx_vals["_char_bw"] = char_box_w
            p_vals, p_kfs = _translate_kf_fx_params(
                spec_id,
                absent_key,
                fx_vals,
                chan_kfs,
                in_ms,
                out_ms,
                canvas_w,
                canvas_h,
            )
            eff_el = _build_effect_element(absent_key, p_vals, p_kfs, hidden=not enabled)
            if eff_el is not None:
                el.append(eff_el)
                stats["effectsMapped"] += 1
                added_count += 1

            # For `twitch`, complement `autoshake` with exposure `flicker` for authentic AE Twitch look
            if spec_id == "twitch" and enabled:
                fl_el = _build_effect_element("flicker", {"speed": "9.000000", "intensity": "0.350000"})
                if fl_el is not None:
                    el.append(fl_el)
                    added_count += 1

        # Attach per-layer True Motion Blur (`absent.shutterblur` matching Keyflow `shutterAngle`; fast-path SIMD blur under `--fast-blur`)
        has_heavy_gen = any(str(f.get("specId", "")).strip() in ("particular", "lens_flare") for f in (fx_map.get(lid) or []))
        if include_motion_blur and not has_heavy_gen and str(motion_blur_map.get(lid, "false")).lower() == "true" and el.tag in ("shape", "text", "embedScene"):
            mb_el = _build_effect_element("shutterblur", {
                "shutter": f"{max(0.0, min(360.0, shutter_angle)):.6f}",
                "samples": "4.000000",
            })
            if mb_el is not None:
                el.append(mb_el)
                added_count += 1
        return added_count

    def _resolve_clip_timing(lid: str, in_ms: int, out_ms: int, start_off_ms: int) -> Dict[str, str]:
        """Resolve `inTime`, `outTime`, and `speed` from either `time:remap` keyframes or static `startOffsetMs`."""
        res: Dict[str, str] = {}
        tr_kfs = time_remap_kfs.get(lid)
        clip_dur = max(1.0, float(out_ms - in_ms))
        if tr_kfs and len(tr_kfs) >= 2:
            src_in = max(0.0, _sample_kf_track(tr_kfs, float(in_ms), float(start_off_ms)))
            src_out = max(src_in + 1.0, _sample_kf_track(tr_kfs, float(out_ms), src_in + clip_dur))
            spd = max(0.05, min(16.0, (src_out - src_in) / clip_dur))
            res["inTime"] = str(int(round(src_in)))
            res["outTime"] = str(int(round(src_out)))
            if abs(spd - 1.0) > 1e-3:
                res["speed"] = f"{spd:.4f}"
        elif start_off_ms > 0:
            res["inTime"] = str(start_off_ms)
            res["outTime"] = str(start_off_ms + (out_ms - in_ms))
        return res

    def _is_curved_time_remap(lid: str, in_ms: int, out_ms: int) -> bool:
        tr_kfs = time_remap_kfs.get(lid)
        if not tr_kfs or len(tr_kfs) < 2:
            return False
        s_trk = sorted(tr_kfs, key=lambda item: float(item.get("t", 0.0)))
        interior = [k for k in s_trk if float(in_ms) + 1.0 < float(k.get("t", 0.0)) < float(out_ms) - 1.0]
        if interior:
            return True
        for k in s_trk:
            if str(k.get("i", "LINEAR")).upper() in ("BEZIER", "HOLD"):
                return True
        return False

    def _build_remap_frame_kfs(lid: str, in_ms: int, out_ms: int, start_off_ms: int) -> Tuple[str, List[Dict[str, str]], int]:
        tr_kfs = time_remap_kfs.get(lid) or []
        f_val, f_kfs = _merge_kf_channels(
            [(tr_kfs, float(start_off_ms), lambda ms_v: max(0.0, float(ms_v) * float(fps) / 1000.0))],
            in_ms,
            out_ms,
            lambda arr: f"{arr[0]:.4f}",
        )
        max_src_ms = max(
            [float(start_off_ms) + float(out_ms - in_ms)]
            + [float(k.get("v", 0.0)) for k in tr_kfs]
        )
        return f_val, f_kfs, max(1000, int(math.ceil(max_src_ms)) + 1000)

    def _emit_single_layer(
        container: ET.Element,
        layer: Dict[str, Any],
        local_w: int,
        local_h: int,
        inside_precomp_group: bool = False,
        mask_mode: Optional[str] = None,
        xml_time_shift_ms: int = 0,
    ) -> None:
        nonlocal next_id
        lid = str(layer["id"])
        am_id = id_map[lid]
        ltype = str(layer.get("type", "")).upper()
        content = layer.get("content") or {}
        # Intersect `[in_ms, out_ms]` and opacity/visibility with any pass-through ancestor GROUP containers!
        anc_groups = _ancestor_passthrough_groups(layer, inside_precomp_group)
        in_ms = max(0, int(layer.get("inPointMs", 0)))
        out_ms = max(in_ms + 1, int(layer.get("outPointMs", total_ms)))
        for grp in anc_groups:
            in_ms = max(in_ms, max(0, int(grp.get("inPointMs", 0))))
            out_ms = min(out_ms, max(1, int(grp.get("outPointMs", total_ms))))
        if out_ms <= in_ms:
            if ltype == "NULL":
                out_ms = in_ms + 1
            else:
                return

        eff_layer = dict(layer)
        eff_layer["inPointMs"] = in_ms
        eff_layer["outPointMs"] = out_ms
        opacity_chain = [lid] + [str(g["id"]) for g in anc_groups if g.get("id")]

        # Keyflow `[inPointMs, outPointMs)` is half-open (exclusive end); AbsentMotion `activeAt` is `timeMs < endTime + 1.0`
        xml_start = max(0, in_ms - xml_time_shift_ms)
        raw_rel_end = out_ms - xml_time_shift_ms
        excl_trim = 1 if (out_ms < total_ms and raw_rel_end > xml_start + 1) else 0
        xml_end = max(xml_start + 1, raw_rel_end - excl_trim)
        label = str(layer.get("name") or content.get("text") or ltype.title())[:80]
        parent_kf = _effective_parent_kf_id(eff_layer, inside_precomp_group)

        base_attr: Dict[str, str] = {
            "id": str(am_id),
            "label": label,
            "startTime": str(xml_start),
            "endTime": str(xml_end),
        }
        if parent_kf and parent_kf in id_map:
            base_attr["parent"] = str(id_map[parent_kf])

        is_hidden = any(str(visibility_map.get(oid, "true")).lower() == "false" for oid in opacity_chain)
        if is_hidden:
            base_attr["hidden"] = "true"

        luma_mask_invert: Optional[bool] = None
        if mask_mode:
            mm_norm = str(mask_mode).strip().lower()
            if mm_norm in ("alpha inverted", "invert", "alpha_inverted"):
                base_attr["blending"] = "exclude"
            elif mm_norm in ("luma", "luma inverted", "luma_inverted"):
                base_attr["blending"] = "mask"
                luma_mask_invert = "invert" in mm_norm
            else:
                base_attr["blending"] = "mask"
        else:
            raw_blend = str(blend_modes.get(lid, "Normal")).strip().lower()
            mapped_blend = KF_TO_AM_BLEND.get(raw_blend, "normal")
            if mapped_blend != "normal":
                base_attr["blending"] = mapped_blend

        def _finish_mask_fx(target_el: ET.Element) -> None:
            if luma_mask_invert is not None:
                lk_el = _build_effect_element("lumakey", {
                    "threshold": "0.100000",
                    "softness": "0.250000",
                    "invert": "true" if luma_mask_invert else "false",
                })
                if lk_el is not None:
                    target_el.append(lk_el)
                    stats["effectsMapped"] += 1

        if ltype == "AUDIO":
            asset_raw = str(content.get("assetPath") or "")
            asset_name = Path(asset_raw.replace("keyflow:/asset/", "")).name
            if not asset_name:
                return
            a_attr = {
                "id": str(am_id),
                "label": label,
                "startTime": str(xml_start),
                "endTime": str(xml_end),
                "src": asset_name,
            }
            start_off = int(content.get("startOffsetMs") or 0)
            a_attr.update(_resolve_clip_timing(lid, in_ms, out_ms, start_off))
            aud_el = ET.SubElement(container, "audio", a_attr)
            vol0 = _fget("volume", lid, 1.0)
            vkfs = audio_vol_kfs.get(lid)
            g_val, g_kfs = _merge_kf_channels([(vkfs, vol0, lambda v: max(0.0, v / 100.0 if v > 2.5 else v))], in_ms, out_ms, lambda arr: f"{arr[0]:.4f}")
            g_el = ET.SubElement(aud_el, "gain", {} if g_kfs else {"value": g_val})
            for kf in g_kfs:
                ET.SubElement(g_el, "kf", kf)
            stats["layersImported"] += 1
            return

        if ltype == "NULL":
            el = ET.SubElement(container, "nullobj", base_attr)
            _populate_transform(el, eff_layer, parent_kf, local_w, local_h, emit_opacity=False)
            _attach_layer_effects(el, eff_layer)
            stats["layersImported"] += 1
            return

        def _attach_extrude_bevel(target_el: ET.Element, target_lid: str, l_content: Dict[str, Any], l_in: int, l_out: int) -> None:
            ex_chans = extrude_kfs_lookup.get(target_lid) or {}
            depth_kfs = ex_chans.get("depth")
            depth_static = float(l_content.get("depth") or l_content.get("extrudeDepth") or 0.0)
            if depth_kfs or depth_static > 1e-3:
                def _norm_extrude_d(v: float) -> float:
                    val = v / 100.0 if v > 5.0 else v
                    return max(0.005, min(5.0, val))

                d_val, d_kf_list = _merge_kf_channels(
                    [(depth_kfs, depth_static if depth_static > 1e-3 else 0.25, _norm_extrude_d)],
                    l_in,
                    l_out,
                    lambda arr: f"{arr[0]:.6f}",
                )
                ex_vals: Dict[str, str] = {
                    "rotX": "0.000000",
                    "rotY": "0.000000",
                    "rotZ": "0.000000",
                    "depth": d_val,
                }
                ex_kfs: Dict[str, List[Dict[str, str]]] = {"depth": d_kf_list} if d_kf_list else {}
                ex_el = _build_effect_element("rasterextrude", ex_vals, ex_kfs)
                if ex_el is not None:
                    target_el.append(ex_el)
                    stats["effectsMapped"] += 1

            bevel_kfs = ex_chans.get("bevel")
            relief_kfs = ex_chans.get("relief")
            bevel_static = float(l_content.get("bevel") or 0.0)
            relief_static = float(l_content.get("relief") or 0.0)
            if bevel_kfs or relief_kfs or bevel_static > 1e-3 or relief_static > 1e-3:
                def _norm_bevel_d(v: float) -> float:
                    val = v / 20.0 if v > 5.0 else v
                    return max(0.0, min(5.0, val))

                def _norm_relief_i(v: float) -> float:
                    val = v / 100.0 if v > 1.001 else v
                    return max(0.0, min(1.0, val))

                b_val, b_kf_list = _merge_kf_channels(
                    [(bevel_kfs, bevel_static if bevel_static > 1e-3 else 1.0, _norm_bevel_d)],
                    l_in,
                    l_out,
                    lambda arr: f"{arr[0]:.6f}",
                )
                r_val, r_kf_list = _merge_kf_channels(
                    [(relief_kfs, relief_static if relief_static > 1e-3 else 0.6, _norm_relief_i)],
                    l_in,
                    l_out,
                    lambda arr: f"{arr[0]:.6f}",
                )
                bv_vals: Dict[str, str] = {"depth": b_val, "intensity": r_val}
                bv_kfs: Dict[str, List[Dict[str, str]]] = {}
                if b_kf_list:
                    bv_kfs["depth"] = b_kf_list
                if r_kf_list:
                    bv_kfs["intensity"] = r_kf_list
                bv_el = _build_effect_element("smoothbevel", bv_vals, bv_kfs)
                if bv_el is not None:
                    target_el.append(bv_el)
                    stats["effectsMapped"] += 1

        if ltype == "CAMERA":
            c_attr = dict(base_attr)
            c_attr["type"] = "perspective"
            el = ET.SubElement(container, "camera", c_attr)
            cam_chans = cam_kfs_lookup.get(lid) or {}

            # Animated camera:zoom -> native <camera><fov>
            zoom_kfs = cam_chans.get("zoom")
            static_zoom = max(0.05, float(content.get("zoom") or 1.0))

            def _zoom_to_fov_deg(z: float) -> float:
                zz = max(0.05, float(z))
                fdeg = 2.0 * math.degrees(math.atan(math.tan(math.radians(30.0)) / zz))
                return max(5.0, min(160.0, fdeg))

            if zoom_kfs:
                fov_val, fov_kf_list = _merge_kf_channels(
                    [(zoom_kfs, static_zoom, _zoom_to_fov_deg)],
                    in_ms,
                    out_ms,
                    lambda arr: f"{arr[0]:.3f}",
                )
                fov_el = ET.SubElement(el, "fov", {} if fov_kf_list else {"value": fov_val})
                for kf in fov_kf_list:
                    ET.SubElement(fov_el, "kf", kf)
            else:
                ET.SubElement(el, "fov", {"value": f"{_zoom_to_fov_deg(static_zoom):.3f}"})

            # Camera DOF channels: camera:focus, camera:aperture, camera:highlightBoost -> native <camera><focus-blur>
            focus_kfs = cam_chans.get("focus")
            ap_kfs = cam_chans.get("aperture")
            hb_static = float(content.get("highlightBoost") or 0.0)
            hb_boost = 1.0 + max(0.0, min(0.4, (hb_static / 100.0 if hb_static > 2.0 else hb_static) * 0.25))
            static_focus = float(content.get("focus") or content.get("focusDistance") or default_focal)
            static_ap = float(content.get("aperture") or 0.0)
            dof_on = bool(content.get("dofEnabled")) or bool(focus_kfs) or bool(ap_kfs) or static_ap > 1e-3
            if dof_on:
                def _norm_aperture(v: float, hbb: float = hb_boost) -> float:
                    val = v / 100.0 if v > 1.001 else v
                    return max(0.0, min(1.0, val * hbb))

                fb_el = ET.SubElement(el, "focus-blur", {"enabled": "true"})
                st_val, st_kf_list = _merge_kf_channels(
                    [(ap_kfs, static_ap if static_ap > 1e-3 else 0.35, _norm_aperture)],
                    in_ms,
                    out_ms,
                    lambda arr: f"{arr[0]:.4f}",
                )
                st_el = ET.SubElement(fb_el, "strength", {} if st_kf_list else {"value": st_val})
                for kf in st_kf_list:
                    ET.SubElement(st_el, "kf", kf)

                dist_val, dist_kf_list = _merge_kf_channels(
                    [(focus_kfs, static_focus, lambda v: max(1.0, float(v)))],
                    in_ms,
                    out_ms,
                    lambda arr: f"{arr[0]:.2f}",
                )
                dist_el = ET.SubElement(fb_el, "distance", {} if dist_kf_list else {"value": dist_val})
                for kf in dist_kf_list:
                    ET.SubElement(dist_el, "kf", kf)

                dof_val, dof_kf_list = _merge_kf_channels(
                    [(ap_kfs, static_ap if static_ap > 1e-3 else 0.35, lambda v: max(40.0, 800.0 * (1.0 - min(0.95, _norm_aperture(v)))))],
                    in_ms,
                    out_ms,
                    lambda arr: f"{arr[0]:.2f}",
                )
                dof_el = ET.SubElement(fb_el, "depth-of-field", {} if dof_kf_list else {"value": dof_val})
                for kf in dof_kf_list:
                    ET.SubElement(dof_el, "kf", kf)

            _populate_transform(el, eff_layer, parent_kf, local_w, local_h, is_camera=True, emit_opacity=False)
            stats["layersImported"] += 1
            return

        if ltype == "LIGHT":
            l_attr = dict(base_attr)
            l_attr["type"] = str(content.get("lightType", "point")).lower()
            if l_attr["type"] not in ("ambient", "directional", "point"):
                l_attr["type"] = "point"
            l_chans = light_kfs_lookup.get(lid) or {}
            if "ambient:intensity" in l_chans and "lightType" not in content:
                l_attr["type"] = "ambient"
            el = ET.SubElement(container, "light", l_attr)
            _populate_transform(el, eff_layer, parent_kf, local_w, local_h, emit_opacity=False)
            ET.SubElement(el, "property", {"name": "color", "type": "color", "value": _int_to_argb_hex(content.get("color"), "#ffffffff")})
            int_kfs = l_chans.get("ambient:intensity") or l_chans.get("intensity")
            base_int = float(content.get("intensity", 1.2))
            if int_kfs:
                iv, ikf_list = _merge_kf_channels(
                    [(int_kfs, base_int, lambda v: max(0.0, float(v)))],
                    in_ms,
                    out_ms,
                    lambda arr: f"{arr[0]:.4f}",
                )
                ip_el = ET.SubElement(el, "property", {"name": "intensity", "type": "float"} if ikf_list else {"name": "intensity", "type": "float", "value": iv})
                for kf in ikf_list:
                    ET.SubElement(ip_el, "kf", kf)
            else:
                ET.SubElement(el, "property", {"name": "intensity", "type": "float", "value": f"{base_int:.4f}"})
            stats["layersImported"] += 1
            return

        if ltype == "MODEL":
            asset_name = Path(str(content.get("assetPath") or "").replace("keyflow:/asset/", "")).name
            if not asset_name:
                return
            m_attr = dict(base_attr)
            m_attr["src"] = asset_name
            m_attr["pose"] = "skin"
            el = ET.SubElement(container, "model", m_attr)
            _populate_transform(el, eff_layer, parent_kf, local_w, local_h, opacity_lids=opacity_chain)
            ET.SubElement(el, "property", {"name": "size", "type": "float", "value": f"{float(content.get('size', 240.0)):.2f}"})
            stats["layersImported"] += 1
            return

        if ltype in ("ADJUSTMENT", "EFFECT"):
            layer_fx_list = fx_map.get(lid) or []
            non_crop_fx = [f for f in layer_fx_list if str(f.get("specId", "")).strip() not in ("", "crop") and str(f.get("specId", "")).strip() not in KF_RIG_CONTROL_SPECS]
            crop_fx_items = [f for f in layer_fx_list if str(f.get("specId", "")).strip() == "crop" and bool(f.get("enabled", True))]

            if non_crop_fx or not crop_fx_items:
                s_attr = dict(base_attr)
                s_attr["fillType"] = "color"
                s_attr["s"] = ".rect"
                el = ET.SubElement(container, "shape", s_attr)
                tr = ET.SubElement(el, "transform")
                ET.SubElement(tr, "location", {"value": f"{local_w * 0.5:.2f},{local_h * 0.5:.2f},0.00"})
                adj_strength = _fget("kfStrength", lid, 1.0)
                adj_bst = _fget("blendStrength", lid, 1.0)
                adj_op = (
                    _fget("opacity", lid, 1.0)
                    * _fget("blendOpacity", lid, 1.0)
                    * (adj_bst / 100.0 if adj_bst > 1.001 else adj_bst)
                    * (adj_strength / 100.0 if adj_strength > 1.001 else adj_strength)
                )
                kf_op = (proj.get("kfOpacity") or {}).get(lid) or blend_op_kfs.get(lid) or blend_strength_kfs.get(lid)
                if abs(adj_op - 1.0) > 1e-3 or kf_op:
                    op_val, op_kfs = _merge_kf_channels(
                        [(kf_op, adj_op, lambda vo: max(0.0, min(1.0, (vo / 100.0 if vo > 1.001 else vo))))],
                        in_ms,
                        out_ms,
                        lambda arr: f"{arr[0]:.4f}",
                    )
                    op_el = ET.SubElement(tr, "opacity", {} if op_kfs else {"value": op_val})
                    for kf in op_kfs:
                        ET.SubElement(op_el, "kf", kf)
                ET.SubElement(el, "fillColor", {"value": "#00000000"})
                ET.SubElement(el, "property", {"name": "size", "type": "vec2", "value": f"{local_w * 0.5:.2f},{local_h * 0.5:.2f}"})
                # absent.backdrop MUST be the first effect on an adjustment layer
                ET.SubElement(el, "effect", {"id": "absent.backdrop"})
                _attach_layer_effects(el, eff_layer, skip_specs={"crop"})

            # Lower `crop` on an ADJUSTMENT layer into real animated cinema letterbox bars (works 1:1 in AbsentMotion & Official AM!)
            for c_fx in crop_fx_items:
                inst_id = str(c_fx.get("instanceId", ""))
                c_vals = c_fx.get("values") or {}
                c_kfs = fx_kfs_lookup.get((lid, inst_id), {})
                for edge_name, axis_is_y, pos_fn in (
                    ("top", True, lambda f: (f - 0.5) * local_h),
                    ("bottom", True, lambda f: (1.5 - f) * local_h),
                    ("left", False, lambda f: (f - 0.5) * local_w),
                    ("right", False, lambda f: (1.5 - f) * local_w),
                ):
                    v0 = float(c_vals.get(edge_name, 0.0) or 0.0)
                    ekfs = c_kfs.get(edge_name)
                    if abs(v0) <= 1e-4 and not ekfs:
                        continue
                    bar_id = next_id
                    next_id += 1
                    bar_el = ET.SubElement(container, "shape", {
                        "id": str(bar_id),
                        "label": f"Letterbox {edge_name.title()}",
                        "startTime": str(xml_start),
                        "endTime": str(xml_end),
                        "fillType": "color",
                        "s": ".rect",
                    })
                    if base_attr.get("hidden"):
                        bar_el.attrib["hidden"] = "true"
                    b_tr = ET.SubElement(bar_el, "transform")
                    if axis_is_y:
                        l_val, l_kfs = _merge_kf_channels(
                            [
                                (None, local_w * 0.5, lambda vx: vx),
                                (ekfs, v0, lambda vy, fn=pos_fn: fn(max(0.0, min(0.5, float(vy))))),
                                (None, 0.0, lambda vz: vz),
                            ],
                            in_ms,
                            out_ms,
                            lambda arr: f"{arr[0]:.2f},{arr[1]:.2f},{arr[2]:.2f}",
                        )
                    else:
                        l_val, l_kfs = _merge_kf_channels(
                            [
                                (ekfs, v0, lambda vx, fn=pos_fn: fn(max(0.0, min(0.5, float(vx))))),
                                (None, local_h * 0.5, lambda vy: vy),
                                (None, 0.0, lambda vz: vz),
                            ],
                            in_ms,
                            out_ms,
                            lambda arr: f"{arr[0]:.2f},{arr[1]:.2f},{arr[2]:.2f}",
                        )
                    loc_el = ET.SubElement(b_tr, "location", {} if l_kfs else {"value": l_val})
                    for kf in l_kfs:
                        ET.SubElement(loc_el, "kf", kf)
                    ET.SubElement(bar_el, "fillColor", {"value": bg_hex})
                    ET.SubElement(bar_el, "property", {"name": "size", "type": "vec2", "value": f"{local_w * 0.5:.2f},{local_h * 0.5:.2f}"})
                    stats["effectsMapped"] += 1

            stats["layersImported"] += 1
            return

        if ltype in ("VIDEO", "IMAGE", "DEPTH"):
            asset_name = Path(str(content.get("assetPath") or "").replace("keyflow:/asset/", "")).name
            if not asset_name:
                return
            is_img = ltype == "IMAGE" or asset_name.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp"))
            start_off = int(content.get("startOffsetMs") or 0)
            clip_timing = _resolve_clip_timing(lid, in_ms, out_ms, start_off) if not is_img else {}
            vw, vh = _intrinsic_layer_box(eff_layer, local_w, local_h)

            if not is_img and ltype == "VIDEO" and _is_curved_time_remap(lid, in_ms, out_ms):
                # True curved / multi-keyframe speed ramp via native AbsentMotion `<embedScene><frame>`!
                f_val, f_kfs, inner_total_ms = _build_remap_frame_kfs(lid, in_ms, out_ms, start_off)
                emb_attr = dict(base_attr)
                emb_attr["fillType"] = "intrinsic"
                el = ET.SubElement(container, "embedScene", emb_attr)
                uses_3d = _populate_transform(el, eff_layer, parent_kf, local_w, local_h, opacity_lids=opacity_chain)
                if uses_3d or (has_any_3d and parent_kf):
                    el.attrib["threeD"] = "true"
                fr_el = ET.SubElement(el, "frame", {} if f_kfs else {"value": f_val})
                for kf in f_kfs:
                    ET.SubElement(fr_el, "kf", kf)
                _attach_layer_effects(el, eff_layer)
                _finish_mask_fx(el)
                sub_sc = ET.SubElement(el, "scene", {
                    "title": f"Retimed: {label[:48]}",
                    "width": str(int(round(vw))),
                    "height": str(int(round(vh))),
                    "totalTime": str(inner_total_ms),
                    "fps": str(fps),
                    "precompose": "dynamicResolution",
                })
                inner_id = next_id
                next_id += 1
                in_sh = ET.SubElement(sub_sc, "shape", {
                    "id": str(inner_id),
                    "label": label,
                    "startTime": "0",
                    "endTime": str(inner_total_ms),
                    "fillType": "media",
                    "fillVideo": asset_name,
                    "mediaFillMode": "fill",
                    "s": ".rect",
                })
                in_tr = ET.SubElement(in_sh, "transform")
                ET.SubElement(in_tr, "location", {"value": f"{vw * 0.5:.2f},{vh * 0.5:.2f},0.00"})
                ET.SubElement(in_sh, "property", {"name": "size", "type": "vec2", "value": f"{vw * 0.5:.2f},{vh * 0.5:.2f}"})
            else:
                s_attr = dict(base_attr)
                s_attr["fillType"] = "media"
                s_attr["fillImage" if is_img else "fillVideo"] = asset_name
                s_attr["mediaFillMode"] = "fill"
                s_attr["s"] = ".rect"
                s_attr.update(clip_timing)
                el = ET.SubElement(container, "shape", s_attr)
                uses_3d = _populate_transform(el, eff_layer, parent_kf, local_w, local_h, opacity_lids=opacity_chain)
                if uses_3d or ltype == "DEPTH" or (has_any_3d and parent_kf):
                    el.attrib["threeD"] = "true"
                ET.SubElement(el, "property", {"name": "size", "type": "vec2", "value": f"{vw * 0.5:.2f},{vh * 0.5:.2f}"})
                if ltype == "DEPTH":
                    # Depth-Map 3D parallax displacement using native `absent.displacementmap`
                    d_str = float(content.get("depthStrength", content.get("parallax", 35.0)) or 35.0)
                    dm_el = _build_effect_element("displacementmap", {
                        "offset": f"{d_str:.4f},{d_str * 0.65:.4f}",
                        "fromCenter": "true",
                    })
                    if dm_el is not None:
                        el.append(dm_el)
                        stats["effectsMapped"] += 1
                _attach_layer_effects(el, eff_layer)
                _finish_mask_fx(el)

            # Companion <audio> track on root <scene> for non-muted VIDEO clips (even when video eye icon is hidden for music-only playback!)
            if not is_img and ltype == "VIDEO" and asset_name not in explicit_audio_assets:
                vol0 = _fget("volume", lid, 1.0)
                vkfs = audio_vol_kfs.get(lid)
                if vol0 > 0.001 or vkfs:
                    aud_id = next_id
                    next_id += 1
                    va_attr = {
                        "id": str(aud_id),
                        "label": f"Audio: {label[:64]}",
                        "startTime": str(in_ms),
                        "endTime": str(out_ms),
                        "src": asset_name,
                    }
                    va_attr.update(clip_timing)
                    va_el = ET.SubElement(root, "audio", va_attr)
                    g_val, g_kfs = _merge_kf_channels(
                        [(vkfs, vol0, lambda v: max(0.0, v / 100.0 if v > 2.5 else v))],
                        in_ms,
                        out_ms,
                        lambda arr: f"{arr[0]:.4f}",
                    )
                    g_el = ET.SubElement(va_el, "gain", {} if g_kfs else {"value": g_val})
                    for kf in g_kfs:
                        ET.SubElement(g_el, "kf", kf)

            stats["layersImported"] += 1
            return

        if ltype == "PARTICLES":
            p_attr = dict(base_attr)
            p_attr["fillType"] = "color"
            p_attr["s"] = ".rect"
            if "blending" not in p_attr:
                p_attr["blending"] = "screen"
            el = ET.SubElement(container, "shape", p_attr)
            uses_3d = _populate_transform(el, eff_layer, parent_kf, local_w, local_h, opacity_lids=opacity_chain)
            if uses_3d or has_any_3d:
                el.attrib["threeD"] = "true"
            ET.SubElement(el, "fillColor", {"value": "#ff000000"})
            ET.SubElement(el, "property", {"name": "size", "type": "vec2", "value": f"{local_w * 0.5:.2f},{local_h * 0.5:.2f}"})
            p_vals: Dict[str, str] = {
                "kind": "0.000000",
                "emitter": "2.000000",
                "layer": "2.000000",
                "rate": f"{max(1.0, min(500.0, float(content.get('rate') or content.get('birthRate') or 40.0))):.6f}",
                "lifetime": f"{max(0.1, min(30.0, float(content.get('lifetime') or content.get('life') or 5.0))):.6f}",
                "speed": f"{max(0.0, min(5000.0, float(content.get('speed') or content.get('velocity') or 45.0))):.6f}",
                "spread": f"{max(0.0, min(360.0, float(content.get('spread') or 60.0))):.6f}",
                "gravity": f"{max(-5000.0, min(5000.0, float(content.get('gravity') or 0.0))):.6f}",
                "wind": f"{max(-5000.0, min(5000.0, float(content.get('wind') or content.get('windX') or 0.0))):.6f}",
                "size": f"{max(0.1, min(10.0, float(content.get('size') or 1.2))):.6f}",
                "color": _int_to_argb_hex(content.get("color"), "#ffffffff"),
                "color2": _int_to_argb_hex(content.get("color2") or content.get("colorEnd"), "#ff8fd3ff"),
                "tint": "1.000000",
                "depth": "true",
                "prewarm": "true",
            }
            p_fx = _build_effect_element("particles", p_vals)
            if p_fx is not None:
                el.append(p_fx)
                stats["effectsMapped"] += 1
            _attach_layer_effects(el, eff_layer)
            _finish_mask_fx(el)
            stats["layersImported"] += 1
            return

        if ltype in ("SOLID", "SHAPE", "VECTOR", "BRUSH", "MASK"):
            s_attr = dict(base_attr)
            s_attr["fillType"] = "color"
            fill_c = content.get("color") if ltype in ("SOLID", "BRUSH") else content.get("fillColor", 0xFFFFFFFF)
            fill_hex = "#00000000" if ltype == "BRUSH" else _int_to_argb_hex(fill_c, "#ffffffff")

            # Auto-screen dark SOLID layers hosting additive generators (lens_flare, rays, or hidden-source particular)
            if ltype == "SOLID" and "blending" not in s_attr:
                rgb_sum = int(fill_hex[3:5], 16) + int(fill_hex[5:7], 16) + int(fill_hex[7:9], 16)
                if rgb_sum < 30:
                    for fxi in fx_map.get(lid) or []:
                        if not bool(fxi.get("enabled", True)):
                            continue
                        fspec = str(fxi.get("specId", "")).strip()
                        fvals = fxi.get("values") or {}
                        if fspec in ("lens_flare", "haze_flare", "glint_glare", "rays", "light_sweep") or (
                            fspec == "particular" and float(fvals.get("showSource", 0) or 0) == 0.0
                        ):
                            s_attr["blending"] = "screen"
                            break

            raw_stype = str(content.get("shapeType", "RECTANGLE")).upper()
            raw_path_d = str(content.get("pathData") or content.get("svgPath") or content.get("d") or "").strip()
            raw_points = content.get("points") or content.get("vertices") or content.get("pathPoints")
            raw_contours = content.get("contours") or content.get("subPaths") or content.get("strokes")
            is_custom_path = bool(
                raw_path_d
                or (isinstance(raw_points, list) and len(raw_points) >= 2)
                or (isinstance(raw_contours, list) and len(raw_contours) >= 1)
                or ltype in ("VECTOR", "BRUSH")
                or raw_stype in ("PATH", "CUSTOM", "BEZIER", "PEN", "VECTOR", "BRUSH")
            )
            cr = float(content.get("cornerRadius") or 0.0)
            if is_custom_path:
                s_attr["s"] = ".path"
            elif ltype == "SOLID" or raw_stype in ("RECT", "RECTANGLE", "SQUARE"):
                s_attr["s"] = ".roundrect" if cr > 0.5 else ".rect"
            elif raw_stype in ("CIRCLE", "ELLIPSE", "OVAL"):
                s_attr["s"] = ".circle"
            elif raw_stype == "STAR":
                s_attr["s"] = ".star"
            elif raw_stype in ("POLYGON", "TRIANGLE", "HEXAGON"):
                s_attr["s"] = ".poly"
            elif raw_stype in ("ARC", "PIE", "RING"):
                s_attr["s"] = ".arc"
            else:
                s_attr["s"] = ".rect"

            el = ET.SubElement(container, "shape", s_attr)
            uses_3d = _populate_transform(el, eff_layer, parent_kf, local_w, local_h, opacity_lids=opacity_chain)
            if uses_3d or (has_any_3d and parent_kf):
                el.attrib["threeD"] = "true"

            sw_box, sh_box = _intrinsic_layer_box(eff_layer, local_w, local_h)
            stroke_w = float(content.get("strokeWidth") or content.get("brushSize") or (content.get("size") if ltype == "BRUSH" else 0.0) or (8.0 if ltype == "BRUSH" else 0.0))
            stroke_hex = _int_to_argb_hex(content.get("strokeColor") or (content.get("color") if ltype == "BRUSH" else None), "#ffffffff" if ltype == "BRUSH" else fill_hex)
            if raw_stype in ("ARC", "RING") and stroke_w <= 0.05:
                # Ring / open arc uses ringThickness around its perimeter instead of solid fill
                ring_th = max(2.0, float(content.get("ringThickness") or 0.2) * min(sw_box, sh_box) * 0.5)
                ET.SubElement(el, "fillColor", {"value": "#00000000"})
                stroke_w = ring_th
                stroke_hex = fill_hex
            else:
                ET.SubElement(el, "fillColor", {"value": fill_hex})

            if s_attr["s"] == ".path":
                ET.SubElement(el, "property", {"name": "size", "type": "vec2", "value": f"{sw_box * 0.5:.2f},{sh_box * 0.5:.2f}"})
                is_closed = bool(content.get("closed", content.get("isClosed", True)))
                p_attr: Dict[str, str] = {"closed": "true" if is_closed else "false"}
                if content.get("fillRule"):
                    p_attr["fillRule"] = str(content["fillRule"]).lower()
                d_str = raw_path_d
                if not d_str and isinstance(raw_points, list) and len(raw_points) >= 2:
                    d_str = _kf_points_to_svg_d(raw_points, closed=is_closed, box_w=sw_box, box_h=sh_box)
                # Keyflow VECTOR rasterizer draws `contours[*].v` in [0..sw_box, 0..sh_box] (top-left origin);
                # shift back by (-sw_box*0.5, -sh_box*0.5) so AbsentMotion `.path` sits centered at (0, 0).
                _v_shift_x, _v_shift_y = 0.0, 0.0
                if isinstance(raw_contours, list):
                    _all_xs: List[float] = []
                    _all_ys: List[float] = []
                    for _ci in raw_contours:
                        if isinstance(_ci, dict) and isinstance(_ci.get("v"), list) and len(_ci["v"]) >= 6:
                            _vl = _ci["v"]
                            _all_xs.extend(float(_vl[j]) for j in range(0, len(_vl) - 5, 6))
                            _all_ys.extend(float(_vl[j + 1]) for j in range(0, len(_vl) - 5, 6))
                    if _all_xs and _all_ys and min(_all_xs) >= -1e-3 and min(_all_ys) >= -1e-3:
                        _v_shift_x, _v_shift_y = sw_box * 0.5, sh_box * 0.5
                p_el = ET.SubElement(el, "path", p_attr)
                if d_str:
                    p_el.attrib["d"] = d_str
                elif isinstance(raw_contours, list):
                    for c_item in raw_contours:
                        if isinstance(c_item, dict):
                            cd = str(c_item.get("d") or c_item.get("pathData") or "").strip()
                            if not cd and isinstance(c_item.get("v"), list) and len(c_item["v"]) >= 6:
                                cd = _kf_v_contour_to_svg_d(
                                    c_item["v"],
                                    closed=bool(c_item.get("closed", is_closed)),
                                    shift_x=_v_shift_x,
                                    shift_y=_v_shift_y,
                                )
                            if not cd and isinstance(c_item.get("points"), list):
                                cd = _kf_points_to_svg_d(c_item["points"], closed=bool(c_item.get("closed", True)), box_w=sw_box, box_h=sh_box)
                            if cd:
                                ca = {"d": cd, "closed": "true" if c_item.get("closed", True) else "false"}
                                if c_item.get("exclude"):
                                    ca["exclude"] = "true"
                                ET.SubElement(p_el, "contour", ca)
                        elif isinstance(c_item, str) and c_item.strip():
                            ET.SubElement(p_el, "contour", {"d": c_item.strip(), "closed": "true"})
            elif s_attr["s"] in (".rect", ".roundrect", ".circle"):
                ET.SubElement(el, "property", {"name": "size", "type": "vec2", "value": f"{sw_box * 0.5:.2f},{sh_box * 0.5:.2f}"})
                if s_attr["s"] == ".roundrect":
                    ET.SubElement(el, "property", {"name": "cornerRadius", "type": "float", "value": f"{cr:.2f}"})
            elif s_attr["s"] == ".star":
                outer_r = min(sw_box, sh_box) * 0.5
                inner_ratio = float(content.get("innerRatio") or 0.45)
                ET.SubElement(el, "property", {"name": "pointCount", "type": "float", "value": f"{float(content.get('pointCount') or 5):.1f}"})
                ET.SubElement(el, "property", {"name": "outerRadius", "type": "float", "value": f"{outer_r:.2f}"})
                ET.SubElement(el, "property", {"name": "innerRadius", "type": "float", "value": f"{outer_r * inner_ratio:.2f}"})
            elif s_attr["s"] == ".poly":
                sides = 3.0 if raw_stype == "TRIANGLE" else (6.0 if raw_stype == "HEXAGON" else float(content.get("pointCount") or 6))
                ET.SubElement(el, "property", {"name": "sideCount", "type": "float", "value": f"{sides:.1f}"})
                ET.SubElement(el, "property", {"name": "radius", "type": "float", "value": f"{min(sw_box, sh_box) * 0.5:.2f}"})
            elif s_attr["s"] == ".arc":
                sweep = 360.0 if raw_stype == "RING" else float(content.get("sweepAngle") or 270.0)
                ET.SubElement(el, "property", {"name": "radius", "type": "float", "value": f"{min(sw_box, sh_box) * 0.5:.2f}"})
                ET.SubElement(el, "property", {"name": "startAngle", "type": "float", "value": "0.0"})
                ET.SubElement(el, "property", {"name": "endAngle", "type": "float", "value": f"{sweep:.2f}"})
                ET.SubElement(el, "property", {"name": "closed", "type": "bool", "value": "true" if raw_stype == "PIE" else "false"})

            if stroke_w > 0.05:
                ps = ET.SubElement(el, "path-stroke", {"enabled": "true", "direction": "centered", "cap": "round", "join": "round"})
                ET.SubElement(ps, "color", {"value": stroke_hex})
                ET.SubElement(ps, "size", {"value": f"{stroke_w:.2f}"})

            _attach_extrude_bevel(el, lid, content, in_ms, out_ms)
            _attach_layer_effects(el, eff_layer)
            _finish_mask_fx(el)
            stats["layersImported"] += 1
            return

        if ltype in ("TEXT", "CAPTION"):
            txt_str = str(content.get("text") or content.get("caption") or content.get("value") or "")
            kf_fsize = float(content.get("fontSize") or 48.0)
            px_fsize = kf_fsize * px_per_unit
            am_fsize = px_fsize / 3.0
            font_name = Path(str(content.get("fontFamily") or "")).name
            font_file = extracted_fonts.get(font_name)
            font_weight = int(round(float(content.get("fontWeight") or 400)))
            is_italic = str(content.get("fontStyle") or "").strip().upper() == "ITALIC"
            align = str(content.get("textAlign") or "CENTER").lower()
            if align not in ("left", "center", "right", "justify"):
                align = "center"
            wrap_w = max(int(canvas_w * 2), int(round(float(content.get("width") or canvas_w) * 1.35)))
            letter_sp = float(content.get("letterSpacing") or 0.0)

            # Sample animated gradient tracks (`grad:cx`, `grad:cy`, `grad:end`, `grad:angle`) at clip midpoint
            grad_ov: Dict[str, float] = {}
            if lid in grad_kfs_lookup:
                mid_t = 0.5 * (float(in_ms) + float(out_ms))
                g_def = content.get("gradient") or {}
                for gk, gklist in grad_kfs_lookup[lid].items():
                    grad_ov[gk] = _sample_kf_track(gklist, mid_t, float(g_def.get(gk, 50.0)))

            animators = [a for a in (content.get("textAnimators") or []) if isinstance(a, dict) and a.get("isEnabled", True)]
            split_3d_anim = next((a for a in animators if _animator_needs_3d_split(a)), None)

            # True 3D Per-Character Animator Lowering: parent <nullobj> + staggered 3D character <text> children
            if split_3d_anim is not None and len(txt_str.strip()) > 1 and str(split_3d_anim.get("animatorType", "PER_CHARACTER")).upper() == "PER_CHARACTER":
                word_null_attr = {
                    "id": str(am_id),
                    "label": f"3D Word: {txt_str[:24]}",
                    "startTime": str(xml_start),
                    "endTime": str(xml_end),
                }
                if parent_kf and parent_kf in id_map:
                    word_null_attr["parent"] = str(id_map[parent_kf])
                word_null = ET.SubElement(container, "nullobj", word_null_attr)
                # <nullobj> does NOT inherit opacity to child <text> layers in AbsentMotion/AM; opacity is baked onto each character below!
                _populate_transform(word_null, eff_layer, parent_kf, local_w, local_h, emit_opacity=False)

                delay_ms = float(split_3d_anim.get("delayMs") or 40.0)
                from_op = max(0.0, min(1.0, float(split_3d_anim.get("fromOpacity", 100.0)) / 100.0))
                from_px = float(split_3d_anim.get("fromPositionX", 0.0))
                from_py = float(split_3d_anim.get("fromPositionY", 0.0))
                from_pz = float(split_3d_anim.get("fromPositionZ", 0.0))
                from_sc = float(split_3d_anim.get("fromScale", 100.0)) / 100.0
                from_scy = (float(split_3d_anim.get("fromScaleY", 100.0)) / 100.0) if split_3d_anim.get("scaleSeparated") else from_sc
                from_rz = float(split_3d_anim.get("fromRotation", 0.0))
                from_rx = float(split_3d_anim.get("fromRotationX", 0.0))
                from_ry = float(split_3d_anim.get("fromRotationY", 0.0))
                from_trk = float(split_3d_anim.get("fromTracking", 0.0))
                wig_px = float(split_3d_anim.get("wigglePositionX", 0.0) or 0.0)
                wig_py = float(split_3d_anim.get("wigglePositionY", 0.0) or 0.0)
                wig_rot = float(split_3d_anim.get("wiggleRotation", 0.0) or 0.0)
                wig_sc = float(split_3d_anim.get("wiggleScale", 0.0) or 0.0)
                wig_spd = float(split_3d_anim.get("wiggleSpeed", 2.0) or 2.0)
                reverse_order = bool(split_3d_anim.get("reverse", False))

                def _anim_val_at(static_v: float, kfs_key: str, t_norm: float, scale_div: float = 1.0) -> float:
                    k_list = split_3d_anim.get(kfs_key)
                    if not k_list:
                        return static_v
                    t_q = float(in_ms) + t_norm * max(1.0, float(out_ms - in_ms))
                    return _sample_kf_track(k_list, t_q, static_v * scale_div) / scale_div

                glyphs = _measure_glyph_offsets(txt_str, font_file, px_fsize, tracking_px=letter_sp)
                word_total_w = max(
                    float(content.get("width") or 0.0),
                    sum(adv for _, _, adv in glyphs) + letter_sp * max(0, len(glyphs) - 1),
                    64.0,
                )
                non_space_total = max(1, sum(1 for ch, _, _ in glyphs if ch != " "))
                vis_idx = 0
                center_idx = (len(glyphs) - 1) * 0.5

                for g_i, (ch, cx_off, ch_w) in enumerate(glyphs):
                    if ch == " ":
                        continue
                    order_i = (non_space_total - 1 - vis_idx) if reverse_order else vis_idx
                    vis_idx += 1
                    cid = next_id
                    next_id += 1

                    s_pts = _build_staggered_strength_points(split_3d_anim, in_ms, out_ms, order_i * delay_ms)
                    trk_shift = (g_i - center_idx) * (from_trk * 0.35)
                    char_wrap_w = max(64, int(round(ch_w * 1.25)))

                    c_attr: Dict[str, str] = {
                        "id": str(cid),
                        "parent": str(am_id),
                        "label": f"ch:{ch}",
                        "startTime": str(xml_start),
                        "endTime": str(xml_end),
                        "threeD": "true",
                        "size": f"{am_fsize:.2f}",
                        "align": "center",
                        "wrapWidth": str(char_wrap_w),
                    }
                    if base_attr.get("blending"):
                        c_attr["blending"] = base_attr["blending"]
                    if base_attr.get("hidden"):
                        c_attr["hidden"] = "true"
                    if font_name:
                        c_attr["font"] = f"imported?name={font_name}"
                        if font_file:
                            c_attr["_fontPath"] = str(font_file)
                    if font_weight != 400:
                        c_attr["_fontWeight"] = str(font_weight)
                    if is_italic:
                        c_attr["_fontItalic"] = "true"

                    ch_el = ET.SubElement(container, "text", c_attr)
                    ctr = ET.SubElement(ch_el, "transform")

                    def _emit_char_curve(tag_name: str, eval_fn: Callable[[float, float], str]) -> None:
                        vals = [eval_fn(sv, tn) for tn, sv, _ in s_pts]
                        if len(set(vals)) <= 1:
                            ET.SubElement(ctr, tag_name, {"value": vals[0]})
                            return
                        p_el = ET.SubElement(ctr, tag_name)
                        for p_i, (tn, sv, es) in enumerate(s_pts):
                            kf_a = {"t": f"{tn:.6f}", "v": eval_fn(sv, tn)}
                            if p_i > 0 and es:
                                kf_a["e"] = es
                            ET.SubElement(p_el, "kf", kf_a)

                    _emit_char_curve(
                        "location",
                        lambda sv, tn, cx=cx_off, gi=g_i: (
                            f"{cx + (1.0 - sv) * (_anim_val_at(from_px, 'fromPositionXKfs', tn) + (gi - center_idx) * (_anim_val_at(from_trk, 'fromTrackingKfs', tn) * 0.35)):.2f},"
                            f"{(1.0 - sv) * _anim_val_at(from_py, 'fromPositionYKfs', tn):.2f},"
                            f"{(1.0 - sv) * _anim_val_at(from_pz, 'fromPositionZKfs', tn):.2f}"
                        ),
                    )
                    if abs(from_sc - 1.0) > 1e-3 or abs(from_scy - 1.0) > 1e-3 or split_3d_anim.get("fromScaleKfs") or split_3d_anim.get("fromScaleYKfs"):
                        _emit_char_curve(
                            "scale",
                            lambda sv, tn: (
                                f"{_anim_val_at(from_sc, 'fromScaleKfs', tn, 100.0) + (1.0 - _anim_val_at(from_sc, 'fromScaleKfs', tn, 100.0)) * sv:.4f},"
                                f"{_anim_val_at(from_scy, 'fromScaleYKfs' if split_3d_anim.get('scaleSeparated') else 'fromScaleKfs', tn, 100.0) + (1.0 - _anim_val_at(from_scy, 'fromScaleYKfs' if split_3d_anim.get('scaleSeparated') else 'fromScaleKfs', tn, 100.0)) * sv:.4f}"
                            ),
                        )
                    if abs(from_rz) > 1e-3 or split_3d_anim.get("fromRotationKfs"):
                        _emit_char_curve("rotation", lambda sv, tn: f"{(1.0 - sv) * _anim_val_at(from_rz, 'fromRotationKfs', tn):.2f}")
                    if abs(from_rx) > 1e-3 or abs(from_ry) > 1e-3 or split_3d_anim.get("fromRotationXKfs") or split_3d_anim.get("fromRotationYKfs"):
                        _emit_char_curve(
                            "tilt",
                            lambda sv, tn: (
                                f"{(1.0 - sv) * _anim_val_at(from_rx, 'fromRotationXKfs', tn):.2f},"
                                f"{(1.0 - sv) * _anim_val_at(from_ry, 'fromRotationYKfs', tn):.2f}"
                            ),
                        )
                    ch_op_val, ch_op_kfs = _build_combined_opacity(opacity_chain, in_ms, out_ms, char_s_pts=s_pts, from_op=from_op)
                    if ch_op_kfs or abs(float(ch_op_val) - 1.0) > 1e-3:
                        ch_op_el = ET.SubElement(ctr, "opacity", {} if ch_op_kfs else {"value": ch_op_val})
                        for kf in ch_op_kfs:
                            ET.SubElement(ch_op_el, "kf", kf)

                    _apply_text_style_and_fill(
                        ch_el,
                        content,
                        px_per_unit,
                        word_w=word_total_w,
                        char_cx_off=cx_off,
                        char_box_w=float(char_wrap_w),
                        grad_overrides=grad_ov,
                        grad_kfs=grad_kfs_lookup.get(lid),
                        in_ms=in_ms,
                        out_ms=out_ms,
                        char_box_h=px_fsize * 1.25,
                    )
                    ET.SubElement(ch_el, "content").text = ch
                    _attach_extrude_bevel(ch_el, lid, content, in_ms, out_ms)
                    if wig_px > 0.5 or wig_py > 0.5:
                        osc_el = _build_effect_element("oscillate", {
                            "frequency": f"{max(0.2, wig_spd):.4f}",
                            "magnitude": f"{math.hypot(wig_px, wig_py) * 1.5:.4f}",
                            "angle": f"{(g_i * 47) % 360:.2f}",
                            "phase": f"{(g_i * 0.27) % 1.0:.4f}",
                        })
                        if osc_el is not None:
                            ch_el.append(osc_el)
                    if abs(wig_rot) > 0.25:
                        sw_el = _build_effect_element("swing", {
                            "freq": f"{max(0.2, min(16.0, wig_spd)):.4f}",
                            "angle1": f"{-abs(wig_rot):.4f}",
                            "angle2": f"{abs(wig_rot):.4f}",
                            "phase": f"{(g_i * 0.31) % 2.0:.4f}",
                        })
                        if sw_el is not None:
                            ch_el.append(sw_el)
                    if abs(wig_sc) > 0.25:
                        sc_frac = min(0.85, abs(wig_sc) / 100.0 if abs(wig_sc) > 1.0 else abs(wig_sc))
                        ps_el = _build_effect_element("pulsesize", {
                            "frequency": f"{max(0.2, min(16.0, wig_spd)):.4f}",
                            "shrink": f"{max(0.05, 1.0 - sc_frac):.4f}",
                            "grow": f"{min(2.0, 1.0 + sc_frac):.4f}",
                            "phase": f"{(g_i * 0.23) % 2.0:.4f}",
                        })
                        if ps_el is not None:
                            ch_el.append(ps_el)
                    _attach_layer_effects(
                        ch_el,
                        eff_layer,
                        include_motion_blur=False,
                        word_w=word_total_w,
                        char_cx_off=cx_off,
                        char_box_w=float(char_wrap_w),
                    )
                    _finish_mask_fx(ch_el)
                    stats["split3dTextLayers"] += 1

                stats["layersImported"] += 1
                return

            # Standard single-layer <text> (with optional 2D absent.texttransform animator)
            t_attr = dict(base_attr)
            t_attr["size"] = f"{am_fsize:.2f}"
            t_attr["align"] = align
            t_attr["wrapWidth"] = str(wrap_w)
            if font_name:
                t_attr["font"] = f"imported?name={font_name}"
                if font_file:
                    t_attr["_fontPath"] = str(font_file)
            if font_weight != 400:
                t_attr["_fontWeight"] = str(font_weight)
            if is_italic:
                t_attr["_fontItalic"] = "true"
            if abs(letter_sp) > 1e-3:
                t_attr["_letterSpacing"] = f"{letter_sp:.2f}"

            el = ET.SubElement(container, "text", t_attr)
            uses_3d = _populate_transform(el, eff_layer, parent_kf, local_w, local_h, opacity_lids=opacity_chain)
            if uses_3d or (has_any_3d and parent_kf):
                el.attrib["threeD"] = "true"
            _apply_text_style_and_fill(
                el,
                content,
                px_per_unit,
                grad_overrides=grad_ov,
                grad_kfs=grad_kfs_lookup.get(lid),
                in_ms=in_ms,
                out_ms=out_ms,
                char_box_h=px_fsize * 1.25,
            )
            ET.SubElement(el, "content").text = txt_str
            _attach_extrude_bevel(el, lid, content, in_ms, out_ms)

            # 2D textAnimators -> native absent.texttransform (100% compatible with Official Alight Motion!)
            for anim in animators:
                anim_t0, anim_t1, anim_ease = _extract_animator_window(anim, in_ms, out_ms)
                dur = max(1.0, float(out_ms - in_ms))
                nt0 = max(0.0, min(0.98, (anim_t0 - in_ms) / dur))
                nt1 = max(nt0 + 0.02, min(1.0, (anim_t1 - in_ms) / dur))
                atype = str(anim.get("animatorType", "PER_CHARACTER")).upper()
                unit_val = "1.000000" if atype == "PER_WORD" else ("2.000000" if atype == "PER_LINE" else "0.000000")
                from_px = float(anim.get("fromPositionX", 0.0))
                from_py = float(anim.get("fromPositionY", 0.0))
                from_rz = float(anim.get("fromRotation", 0.0))
                from_sc = (float(anim.get("fromScale", 100.0)) / 100.0) - 1.0
                from_op = (float(anim.get("fromOpacity", 100.0)) / 100.0) - 1.0
                if any(abs(x) > 1e-3 for x in (from_px, from_py, from_rz, from_sc, from_op)):
                    tt_vals = {
                        "unit": unit_val,
                        "anchorTo": "1.000000",
                        "position": f"{from_px:.4f},{from_py:.4f}",
                        "rotation": f"{from_rz:.4f}",
                        "scaleBy": f"{from_sc:.4f}",
                        "alpha": f"{from_op:.4f}",
                        "overlap": "1.500000",
                        "curve": "1.000000",
                    }
                    tt_kfs = {
                        "start": [
                            {"t": f"{nt0:.6f}", "v": "0.000000"},
                            {"t": f"{nt1:.6f}", "v": "1.000000", "e": anim_ease},
                        ]
                    }
                    tt_el = _build_effect_element("texttransform", tt_vals, tt_kfs)
                    if tt_el is not None:
                        el.append(tt_el)
                        stats["effectsMapped"] += 1

            _attach_layer_effects(el, eff_layer)
            _finish_mask_fx(el)
            stats["layersImported"] += 1

    # Emit implicit fallback 3D perspective camera at the BOTTOM of <scene> whenever scene uses 3D space.
    # ActiveCamera() in AbsentMotion picks the topmost active <camera> at timeMs, so explicit CAMERA layers override this
    # during their active spans while uncovered spans & 3D scenes without explicit cameras keep clean centered perspective
    # and flush 3D depth runs below 2D Adjustment Layers!
    cam_intervals = sorted(
        (max(0, int(ly.get("inPointMs", 0))), min(total_ms, int(ly.get("outPointMs", total_ms))))
        for ly in layers_raw
        if str(ly.get("type", "")).upper() == "CAMERA"
        and int(ly.get("outPointMs", total_ms)) > int(ly.get("inPointMs", 0))
    )
    cam_fully_covered = False
    if cam_intervals:
        cur_end = 0
        for cs, ce in cam_intervals:
            if cs > cur_end:
                break
            cur_end = max(cur_end, ce)
        if cur_end >= total_ms:
            cam_fully_covered = True

    if has_any_3d and not cam_fully_covered:
        cam_id = next_id
        next_id += 1
        imp_cam = ET.SubElement(root, "camera", {
            "id": str(cam_id),
            "label": "Default 3D Camera",
            "startTime": "0",
            "endTime": str(total_ms),
            "type": "perspective",
        })
        ET.SubElement(imp_cam, "fov", {"value": "60.0"})
        cam_tr = ET.SubElement(imp_cam, "transform")
        ET.SubElement(cam_tr, "location", {"value": f"{canvas_w * 0.5:.2f},{canvas_h * 0.5:.2f},{-default_focal:.2f}"})

    # Emit scene layers in BOTTOM-TO-TOP order (reverse of Keyflow's top-to-bottom list)
    # Precomp groups (`precomp_groups`: masked, FX-bearing, or non-collapsed) are emitted as `<embedScene>` precomps.
    emitted_ids: Set[str] = set()
    for layer in reversed(layers_raw):
        lid = str(layer.get("id", ""))
        if not lid or lid in emitted_ids:
            continue
        ltype = str(layer.get("type", "")).upper()
        gid = layer.get("groupId")

        # Skip members of a precomp group here; they are emitted together inside their group's <embedScene>
        if gid and str(gid) in precomp_groups:
            continue

        if ltype == "GROUP":
            if lid in precomp_groups:
                in_ms = max(0, int(layer.get("inPointMs", 0)))
                out_ms = max(in_ms + 1, int(layer.get("outPointMs", total_ms)))
                emb_excl = 1 if (out_ms < total_ms and out_ms > in_ms + 1) else 0
                emb_attr: Dict[str, str] = {
                    "id": str(id_map[lid]),
                    "label": str(layer.get("name") or "Precomp Group"),
                    "startTime": str(in_ms),
                    "endTime": str(out_ms - emb_excl),
                    "fillType": "intrinsic",
                }
                if str(visibility_map.get(lid, "true")).lower() == "false":
                    emb_attr["hidden"] = "true"
                g_blend = KF_TO_AM_BLEND.get(str(blend_modes.get(lid, "Normal")).strip().lower(), "normal")
                if g_blend != "normal":
                    emb_attr["blending"] = g_blend

                emb_parent_kf: Optional[str] = None
                parent_kf = layer.get("parentId")
                if parent_kf and str(parent_kf) in id_map:
                    emb_parent_kf = str(parent_kf)
                    emb_attr["parent"] = str(id_map[emb_parent_kf])
                # If any child of a masked group was parented to an external 3D null, inherit that 3D parent on the embedScene!
                child_ids = list((layer.get("content") or {}).get("childIds") or [])
                if not emb_parent_kf:
                    for cid in child_ids:
                        cp = (by_kf_id.get(str(cid)) or {}).get("parentId")
                        if cp and str(cp) in id_map and (by_kf_id.get(str(cp)) or {}).get("groupId") != lid:
                            emb_parent_kf = str(cp)
                            emb_attr["parent"] = str(id_map[emb_parent_kf])
                            emb_attr["threeD"] = "true"
                            break

                emb_el = ET.SubElement(root, "embedScene", emb_attr)
                uses_3d_grp = _populate_transform(emb_el, layer, emb_parent_kf, canvas_w, canvas_h)
                if uses_3d_grp:
                    emb_el.attrib["threeD"] = "true"
                _attach_layer_effects(emb_el, layer)

                sub_scene = ET.SubElement(emb_el, "scene", {
                    "title": emb_attr["label"],
                    "width": str(canvas_w),
                    "height": str(canvas_h),
                    "totalTime": str(out_ms - in_ms),
                    "fps": str(fps),
                    "precompose": "dynamicResolution",
                })
                # Emit group children bottom-to-top inside sub_scene while keeping global keyframe timestamps via xml_time_shift_ms!
                group_members = [l for l in layers_raw if str(l.get("groupId") or "") == lid]
                for gm in reversed(group_members):
                    gm_id = str(gm["id"])
                    _emit_single_layer(
                        sub_scene,
                        gm,
                        canvas_w,
                        canvas_h,
                        inside_precomp_group=True,
                        mask_mode=mask_modes.get(gm_id),
                        xml_time_shift_ms=in_ms,
                    )
                    emitted_ids.add(gm_id)
                emitted_ids.add(lid)
                stats["maskedGroups"] += 1
                stats["layersImported"] += 1
            else:
                # Pass-through 3D group -> emit as `<nullobj>` controller if referenced/moved
                in_ms = max(0, int(layer.get("inPointMs", 0)))
                out_ms = max(in_ms + 1, int(layer.get("outPointMs", total_ms)))
                g_null = ET.SubElement(root, "nullobj", {
                    "id": str(id_map[lid]),
                    "label": str(layer.get("name") or "Group Null"),
                    "startTime": str(in_ms),
                    "endTime": str(out_ms),
                })
                _populate_transform(g_null, layer, layer.get("parentId"), canvas_w, canvas_h)
                emitted_ids.add(lid)
            continue

        _emit_single_layer(root, layer, canvas_w, canvas_h, inside_precomp_group=False, mask_mode=mask_modes.get(lid))
        emitted_ids.add(lid)

    # Emit native AbsentMotion `<valueLink>` bindings when Keyflow project defines property/rig-control links
    raw_links = proj.get("propertyLinks") or proj.get("links") or proj.get("expressions") or []
    if isinstance(raw_links, list) and raw_links:
        el_by_am_id: Dict[str, ET.Element] = {}
        for node in root.iter():
            nid = node.attrib.get("id")
            if nid:
                el_by_am_id[nid] = node
        _KF_PROP_TO_AM = {
            "x": ("location", "0"), "y": ("location", "1"), "z": ("location", "2"),
            "posX": ("location", "0"), "posY": ("location", "1"), "posZ": ("location", "2"),
            "scale": ("scale", "0"), "scaleX": ("scale", "0"), "scaleY": ("scale", "1"),
            "rotate": ("rotation", "0"), "rotation": ("rotation", "0"),
            "rotateX": ("tilt", "0"), "rotateY": ("tilt", "1"),
            "opacity": ("opacity", "0"),
        }
        for lnk in raw_links:
            if not isinstance(lnk, dict):
                continue
            tgt_kf = str(lnk.get("targetLayerId") or lnk.get("layerId") or "")
            src_kf = str(lnk.get("sourceLayerId") or lnk.get("driverId") or "")
            if tgt_kf not in id_map or src_kf not in id_map:
                continue
            tgt_el = el_by_am_id.get(str(id_map[tgt_kf]))
            if tgt_el is None:
                continue
            tr_el = tgt_el.find("transform")
            if tr_el is None:
                continue
            t_prop, t_comp = _KF_PROP_TO_AM.get(str(lnk.get("targetProp") or lnk.get("prop") or "rotation"), ("rotation", "0"))
            s_prop, s_comp = _KF_PROP_TO_AM.get(str(lnk.get("sourceProp") or "rotation"), ("rotation", "0"))
            prop_node = tr_el.find(t_prop)
            if prop_node is None:
                prop_node = ET.SubElement(tr_el, t_prop, {"value": "0"})
            vl_attr = {
                "source": str(id_map[src_kf]),
                "sourceKind": "transform",
                "sourceProperty": s_prop,
                "sourceComponent": s_comp,
                "component": t_comp,
                "multiply": f"{float(lnk.get('multiply', lnk.get('multiplier', 1.0))):.4f}",
                "add": f"{float(lnk.get('add', lnk.get('offset', 0.0))):.4f}",
            }
            ET.SubElement(prop_node, "valueLink", vl_attr)

    # Optional Optical Deep Glow post-pass (matches Project_57.mp4 optical bloom & exports 1:1 to Official AM deepglow2)
    if bloom:
        bloom_id = next_id
        next_id += 1
        b_adj = ET.SubElement(root, "shape", {
            "id": str(bloom_id),
            "label": "Optical Deep Glow",
            "startTime": "0",
            "endTime": str(total_ms),
            "fillType": "color",
            "s": ".rect",
        })
        b_tr = ET.SubElement(b_adj, "transform")
        ET.SubElement(b_tr, "location", {"value": f"{canvas_w * 0.5:.2f},{canvas_h * 0.5:.2f},0.00"})
        ET.SubElement(b_adj, "fillColor", {"value": "#00000000"})
        ET.SubElement(b_adj, "property", {"name": "size", "type": "vec2", "value": f"{canvas_w * 0.5:.2f},{canvas_h * 0.5:.2f}"})
        ET.SubElement(b_adj, "effect", {"id": "absent.backdrop"})
        b_exp = max(-2.5, min(2.0, -0.55 + math.log2(max(0.15, float(bloom_intensity)))))
        dg_el = _build_effect_element("deepglow", {
            "style": "1.000000",
            "blur": "175.000000",
            "exposure": f"{b_exp:.6f}",
            "falloff": "0.700000",
            "threshold": "0.150000",
            "knee": "0.350000",
            "opacity": f"{max(0.1, min(1.0, 0.90 * float(bloom_intensity))):.6f}",
            "original": "1.000000",
            "outside": "1.000000",
            "vibrance": "0.180000",
        })
        if dg_el is not None:
            b_adj.append(dg_el)
            stats["effectsMapped"] += 1

    tree = ET.ElementTree(root)
    if hasattr(ET, "indent"):
        ET.indent(root, space="  ")

    target_norm = str(target or "absentmotion").strip().lower()
    am_export_stats: Optional[Dict[str, Any]] = None
    if target_norm == "alightmotion" and not amproj_out:
        from .migrate import export_to_alight_motion_tree
        am_export_stats = export_to_alight_motion_tree(root, drop_unsupported=drop_unsupported)

    tree.write(out_xml, encoding="utf-8", xml_declaration=True)

    pkg_result: Optional[Dict[str, Any]] = None
    if amproj_out:
        from .android_tools import pack_amproj
        pkg_result = pack_amproj(
            scene_path=out_xml,
            out_amproj=Path(amproj_out),
            media_dir=assets_dir,
            target=target_norm if target_norm in ("absentmotion", "alightmotion") else "absentmotion",
            drop_unsupported=drop_unsupported,
        )

    return {
        "input": str(kf_path),
        "outputXml": str(out_xml),
        "assetsDir": str(assets_dir),
        "title": title,
        "width": canvas_w,
        "height": canvas_h,
        "fps": fps,
        "totalTimeMs": total_ms,
        "target": target_norm,
        "extractedMediaCount": len(extracted_media),
        "extractedFontsCount": len(extracted_fonts),
        **stats,
        **({"alightMotionExport": am_export_stats} if am_export_stats else {}),
        **({"package": pkg_result} if pkg_result else {}),
    }


# ---------------------------------------------------------------------------
# Export Compiler: AbsentMotion / Alight Motion XML (or .amproj) -> Keyflow `.kf`
# ---------------------------------------------------------------------------

def _parse_am_vec(val: str, count: int, defaults: List[float]) -> List[float]:
    parts = [p.strip() for p in str(val or "").split(",") if p.strip()]
    out = list(defaults)
    for i in range(min(count, len(parts))):
        try:
            out[i] = float(parts[i])
        except ValueError:
            pass
    if len(parts) == 1 and count == 2:
        out[1] = out[0]
    return out


def _am_kfs_to_kf_channel(
    prop_el: Optional[ET.Element],
    comp_idx: int,
    in_ms: int,
    out_ms: int,
    val_fn: Callable[[float], float],
) -> List[Dict[str, Any]]:
    if prop_el is None:
        return []
    kfs = prop_el.findall("kf")
    if len(kfs) < 2:
        return []
    dur = max(1, out_ms - in_ms)
    parsed: List[Tuple[int, float, Optional[Tuple[float, float, float, float]], bool]] = []
    for k in kfs:
        t_norm = float(k.attrib.get("t", 0.0))
        t_ms = int(round(in_ms + t_norm * dur))
        vec = _parse_am_vec(k.attrib.get("v", "0"), comp_idx + 1, [0.0] * (comp_idx + 1))
        v = val_fn(vec[comp_idx])
        ease_raw = str(k.attrib.get("e", "")).strip()
        bez: Optional[Tuple[float, float, float, float]] = None
        is_hold = False
        m = re.match(r"cubicBezier\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)", ease_raw)
        if m:
            bez = (float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4)))
        elif ease_raw.startswith("step"):
            is_hold = True
        parsed.append((t_ms, v, bez, is_hold))

    out: List[Dict[str, Any]] = []
    for idx, (t_ms, v, bez, is_hold) in enumerate(parsed):
        item: Dict[str, Any] = {"t": t_ms, "v": round(v, 5), "i": "LINEAR"}
        # Incoming handle from this destination keyframe
        if idx > 0 and bez is not None:
            item["eix"] = round(bez[2], 5)
            item["eiy"] = round(bez[3], 5)
        # Outgoing handle placed on kf[idx] comes from kf[idx+1]'s ease
        if idx + 1 < len(parsed):
            next_bez = parsed[idx + 1][2]
            next_hold = parsed[idx + 1][3]
            if next_hold:
                item["i"] = "HOLD"
            elif next_bez is not None:
                item["i"] = "BEZIER"
                item["eox"] = round(next_bez[0], 5)
                item["eoy"] = round(next_bez[1], 5)
        out.append(item)
    return out


def export_kf_project(
    scene_or_pkg: Path,
    out_kf: Path,
    media_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Export an AbsentMotion or Official Alight Motion `.xml` / `.amproj` into a Keyflow Android `.kf` archive."""
    src = Path(scene_or_pkg)
    out_kf = Path(out_kf)
    out_kf.parent.mkdir(parents=True, exist_ok=True)

    temp_unpack: Optional[Path] = None
    try:
        xml_path = src
        search_dirs: List[Path] = []
        if media_dir:
            search_dirs.append(Path(media_dir))
        search_dirs.append(src.parent)

        if src.suffix.lower() in (".amproj", ".zip", ".absproj") and zipfile.is_zipfile(src):
            from .android_tools import unpack_amproj
            temp_unpack = out_kf.parent / f".tmp_kf_export_{uuid.uuid4().hex[:8]}"
            info = unpack_amproj(src, temp_unpack)
            xml_path = Path(info["sceneXml"])
            search_dirs.insert(0, temp_unpack)
            for _sub in ("assets", "assets/media", "assets/fonts", "media", "fonts"):
                _sd = temp_unpack / _sub
                if _sd.is_dir():
                    search_dirs.insert(0, _sd)

        from .migrate import migrate_xml_file, needs_migration
        if needs_migration(xml_path):
            mig_tmp = (temp_unpack or out_kf.parent) / f".tmp_mig_{uuid.uuid4().hex[:8]}.xml"
            migrate_xml_file(xml_path, mig_tmp)
            root = ET.parse(mig_tmp).getroot()
            if not temp_unpack and mig_tmp.exists():
                mig_tmp.unlink()
        else:
            root = ET.parse(xml_path).getroot()

        canvas_w = int(float(root.attrib.get("width", 1920)))
        canvas_h = int(float(root.attrib.get("height", 1080)))
        fps = int(round(float(root.attrib.get("fps", 60))))
        total_ms = int(float(root.attrib.get("totalTime", 10000)))
        title = str(root.attrib.get("title") or src.stem)
        bg_int = _argb_hex_to_int(root.attrib.get("bgcolor", "#ff000000"), 0xFF000000)
        px_per_unit = 2.75
        default_focal = max(canvas_w, canvas_h) / (2.0 * math.tan(math.radians(30.0)))

        def _find_asset(uri_or_path: str) -> Optional[Path]:
            if not uri_or_path:
                return None
            clean = uri_or_path.replace("imported?name=", "").split("?")[0]
            cand = Path(clean)
            if cand.is_file():
                return cand
            bname = cand.name
            for d in search_dirs:
                for sub in (d / bname, d / "fonts" / bname, d / "media" / bname):
                    if sub.is_file():
                        return sub
            return None

        kf_layers: List[Dict[str, Any]] = []
        transformX: Dict[str, str] = {}
        transformY: Dict[str, str] = {}
        transformZ: Dict[str, str] = {}
        scale_map: Dict[str, str] = {}
        scaleY_map: Dict[str, str] = {}
        rotate_map: Dict[str, str] = {}
        rotateX_map: Dict[str, str] = {}
        rotateY_map: Dict[str, str] = {}
        anchorX_map: Dict[str, str] = {}
        anchorY_map: Dict[str, str] = {}
        opacity_map: Dict[str, str] = {}
        visibility_map: Dict[str, str] = {}
        blend_map: Dict[str, str] = {}
        mask_mode_map: Dict[str, str] = {}
        motion_blur_map: Dict[str, str] = {}
        volume_map: Dict[str, str] = {}

        kfPosX: Dict[str, List[Dict[str, Any]]] = {}
        kfPosY: Dict[str, List[Dict[str, Any]]] = {}
        kfPosZ: Dict[str, List[Dict[str, Any]]] = {}
        kfScale: Dict[str, List[Dict[str, Any]]] = {}
        kfScaleY: Dict[str, List[Dict[str, Any]]] = {}
        kfRotate: Dict[str, List[Dict[str, Any]]] = {}
        kfRotateX: Dict[str, List[Dict[str, Any]]] = {}
        kfRotateY: Dict[str, List[Dict[str, Any]]] = {}
        kfOpacity: Dict[str, List[Dict[str, Any]]] = {}
        kfAnchorX: Dict[str, List[Dict[str, Any]]] = {}
        kfAnchorY: Dict[str, List[Dict[str, Any]]] = {}
        kfChannels: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        fx_out: Dict[str, List[Dict[str, Any]]] = {}

        bundled_media: Dict[str, Path] = {}
        bundled_fonts: Dict[str, Path] = {}

        markers: List[Any] = []
        for bm in root.findall("bookmark"):
            t_bm = int(float(bm.attrib.get("t", 0)))
            if bm.attrib.get("label"):
                markers.append({"t": t_bm, "name": bm.attrib["label"]})
            else:
                markers.append(t_bm)

        # Pre-assign Keyflow IDs recursively across root and nested <embedScene><scene> layers
        xml_to_kf_id: Dict[int, str] = {}
        str_id_to_kf: Dict[str, str] = {}
        id_counter = [0]

        def _register_ids(container_el: ET.Element) -> None:
            for ch in container_el:
                if ch.tag not in ("shape", "text", "nullobj", "camera", "audio", "light", "model", "embedScene"):
                    continue
                id_counter[0] += 1
                xid = ch.attrib.get("id", str(id_counter[0]))
                prefix = {
                    "nullobj": "null",
                    "camera": "cam",
                    "text": "text",
                    "audio": "aud",
                    "embedScene": "group",
                    "shape": "layer",
                    "light": "light",
                    "model": "model",
                }.get(ch.tag, ch.tag)
                kfid = f"{prefix}_{xid}"
                xml_to_kf_id[id(ch)] = kfid
                if xid not in str_id_to_kf:
                    str_id_to_kf[xid] = kfid
                if ch.tag == "embedScene":
                    sub_sc = ch.find("scene")
                    if sub_sc is not None:
                        _register_ids(sub_sc)

        _register_ids(root)

        def _export_effect_to_kf(lid: str, eff: ET.Element, in_ms: int, out_ms: int) -> Optional[Dict[str, Any]]:
            eid = eff.attrib.get("id", "")
            short = eid[7:] if eid.startswith("absent.") else eid
            if short == "backdrop":
                return None
            if short in ("motionblur", "shutterblur"):
                motion_blur_map[lid] = "true"
                return None
            kf_spec = ABSENT_TO_KF_SPEC.get(short)
            if not kf_spec:
                return None
            inst_id = str(uuid.uuid4())
            vals_out: Dict[str, Any] = {}
            props = {p.attrib.get("name", ""): p for p in eff.findall("property")}

            def _p_float(name: str, default: float) -> float:
                pel = props.get(name)
                if pel is None:
                    return default
                if "value" in pel.attrib:
                    return _parse_am_vec(pel.attrib["value"], 1, [default])[0]
                kfs = pel.findall("kf")
                if kfs:
                    return _parse_am_vec(kfs[0].attrib.get("v", str(default)), 1, [default])[0]
                return default

            def _bind_rev(am_name: str, kf_name: str, default: float, fn: Callable[[float], float], comp: int = 0) -> None:
                pel = props.get(am_name)
                if pel is None:
                    return
                if "value" in pel.attrib:
                    v0 = _parse_am_vec(pel.attrib["value"], comp + 1, [default] * (comp + 1))[comp]
                    vals_out[kf_name] = round(fn(v0), 5)
                kfs = _am_kfs_to_kf_channel(pel, comp, in_ms, out_ms, fn)
                if kfs:
                    vals_out[kf_name] = round(float(kfs[0]["v"]), 5)
                    kfChannels.setdefault(f"fx:{inst_id}:{kf_name}", {})[lid] = kfs

            def _hex_to_rgb_vals(hex_s: str, prefix: str = "color") -> None:
                ci = _argb_hex_to_int(hex_s, 0xFFFFFFFF)
                vals_out[f"{prefix}R"] = round(((ci >> 16) & 255) / 255.0, 4)
                vals_out[f"{prefix}G"] = round(((ci >> 8) & 255) / 255.0, 4)
                vals_out[f"{prefix}B"] = round((ci & 255) / 255.0, 4)

            if kf_spec == "bevel_alpha":
                _bind_rev("blur", "edgeThickness", 16.0, lambda v: v / 1.45)
                _bind_rev("intensity", "lightIntensity", 0.78, lambda v: v / 0.78)
                _bind_rev("angle", "lightAngle", 135.0, lambda v: v)
            elif kf_spec == "gamma_exposure":
                _bind_rev("stops", "exposure", 0.0, lambda v: v)
                _bind_rev("gamma", "gamma", 1.0, lambda v: v)
            elif kf_spec == "gaussian_blur":
                _bind_rev("strength", "radius", 0.15, lambda v: v * 65.0)
            elif kf_spec == "lens_blur":
                _bind_rev("radius", "radius", 0.2, lambda v: v / 0.42)
            elif kf_spec == "directional_blur":
                _bind_rev("blurLength", "length", 0.0, lambda v: v)
                _bind_rev("angle", "angle", 0.0, lambda v: v)
            elif kf_spec == "radial_blur":
                _bind_rev("sweep", "angle", 0.0, lambda v: v / 0.32)
            elif kf_spec == "motion_tile":
                mir = props["mirror"].attrib.get("value", "true") == "true" if "mirror" in props else True
                vals_out["mirrorEdges"] = 1 if mir else 0
                zm = _p_float("zoom", 1.0)
                if abs(zm - 1.0) > 1e-3:
                    vals_out["tileWidth"] = round(100.0 / max(0.05, zm), 2)
                _bind_rev("offset", "phase", 0.0, lambda v: v * 360.0)
            elif kf_spec == "hue_saturation":
                _bind_rev("hue", "hue", 0.0, lambda v: v)
                _bind_rev("saturation", "saturation", 1.0, lambda v: v - 1.0)
                _bind_rev("lightness", "lightness", 0.0, lambda v: v)
            elif kf_spec == "turbulent_displace":
                _bind_rev("strength", "amount", 0.0, lambda v: v / 2.2)
                _bind_rev("scale", "size", 1.0, lambda v: v / 8.0)
                _bind_rev("evolution", "evolution", 0.0, lambda v: v * 360.0)
            elif kf_spec == "circular_ripple":
                _bind_rev("radius", "radius", 0.5, lambda v: v / 0.65)
                _bind_rev("strength", "waveHeight", 0.0, lambda v: v / 1.2)
                _bind_rev("frequency", "waveWidth", 15.0, lambda v: 3.0 / max(1.0, v))
                _bind_rev("phase", "phase", 0.0, lambda v: v * 12.0)
            elif kf_spec == "bulge":
                _bind_rev("amount", "height", 0.0, lambda v: v)
                _bind_rev("radius", "radius", 0.8, lambda v: v)
                _bind_rev("center", "centerX", 0.5, lambda v: v, comp=0)
                _bind_rev("center", "centerY", 0.5, lambda v: v, comp=1)
            elif kf_spec == "squeeze":
                _bind_rev("amount", "bend", 0.0, lambda v: v)
            elif kf_spec == "oscillate":
                dh = max(1.0, math.hypot(canvas_w, canvas_h) * 0.45)
                _bind_rev("angle", "angle", 0.0, lambda v: v)
                _bind_rev("frequency", "speed", 1.5, lambda v: v)
                _bind_rev("magnitude", "strength", 0.0, lambda v, d=dh: v / d)
            elif kf_spec == "swing":
                # Keyflow swing DEX ONLY reads: angle (deg, default 12.0), speed (Hz, default 0.5), phase (deg, default 0.0), decay
                _bind_rev("freq", "speed", 0.5, lambda v: max(0.0, v))
                _bind_rev("phase", "phase", 0.0, lambda v: v)
                vals_out.setdefault("decay", 0.0)
                a1_el = next((p for p in eff.findall("property") if p.attrib.get("name") == "angle1"), None)
                a2_el = next((p for p in eff.findall("property") if p.attrib.get("name") == "angle2"), None)
                a1_kfs = a1_el.findall("kf") if a1_el is not None else []
                a2_kfs = a2_el.findall("kf") if a2_el is not None else []
                a1_def = float(a1_el.attrib.get("value", "-12.0")) if (a1_el is not None and a1_el.attrib.get("value") is not None) else -12.0
                a2_def = float(a2_el.attrib.get("value", "12.0")) if (a2_el is not None and a2_el.attrib.get("value") is not None) else 12.0
                a1_v0 = float(a1_kfs[0].attrib.get("v", a1_def)) if a1_kfs else a1_def
                a2_v0 = float(a2_kfs[0].attrib.get("v", a2_def)) if a2_kfs else a2_def
                vals_out["angle"] = round(0.5 * (a2_v0 - a1_v0), 4)
                if a2_kfs:
                    _bind_rev("angle2", "angle", a2_def, lambda v, a1v=a1_v0: 0.5 * (v - a1v))
                elif a1_kfs:
                    _bind_rev("angle1", "angle", a1_def, lambda v, a2v=a2_v0: 0.5 * (a2v - v))
            elif kf_spec == "light_sweep":
                _bind_rev("width", "width", 90.0, lambda v: v / 450.0)
                _bind_rev("intensity", "sweepIntensity", 1.0, lambda v: v)
                _bind_rev("position", "centerX", 0.5, lambda v: v * 1.6 - 0.3)
                _bind_rev("angle", "direction", 25.0, lambda v: v)
            elif kf_spec == "lens_flare":
                _bind_rev("brightness", "brightness", 0.85, lambda v: v / 0.85)
                _bind_rev("radius", "scale", 0.22, lambda v: v / 0.22)
                _bind_rev("center", "lightX", 0.5, lambda v: (v - 0.5) * 2.0, comp=0)
                _bind_rev("center", "lightY", 0.5, lambda v: (v - 0.5) * 2.0, comp=1)
                if "color" in props and "value" in props["color"].attrib:
                    _hex_to_rgb_vals(props["color"].attrib["value"], "color")
            elif kf_spec == "particular":
                _bind_rev("rate", "rate", 40.0, lambda v: v)
                _bind_rev("lifetime", "life", 3.0, lambda v: v * 1000.0)
                _bind_rev("speed", "velocity", 0.0, lambda v: v)
                _bind_rev("spread", "spread", 40.0, lambda v: v)
                _bind_rev("gravity", "gravity", 0.0, lambda v: v)
                _bind_rev("wind", "windX", 0.0, lambda v: v)
                _bind_rev("swirl", "turbulence", 18.0, lambda v: v)
                _bind_rev("size", "size", 1.0, lambda v: v * 32.0)
                if "color" in props and "value" in props["color"].attrib:
                    _hex_to_rgb_vals(props["color"].attrib["value"], "color")
                if "color2" in props and "value" in props["color2"].attrib:
                    _hex_to_rgb_vals(props["color2"].attrib["value"], "colorEnd")
                vals_out["showSource"] = 0 if _p_float("layer", 0.0) >= 1.5 else 1
            elif kf_spec == "unsharp_mask":
                _bind_rev("amount", "amount", 0.5, lambda v: v * 250.0)
                _bind_rev("blurRadius", "radius", 0.02, lambda v: v * 100.0)
                _bind_rev("threshold", "threshold", 0.0, lambda v: v * 255.0)
            elif kf_spec == "fill":
                if "color" in props and "value" in props["color"].attrib:
                    _hex_to_rgb_vals(props["color"].attrib["value"], "color")
                _bind_rev("amount", "opacity", 1.0, lambda v: v)
            elif kf_spec == "transform":
                _bind_rev("scale", "scale", 1.0, lambda v: v)
                _bind_rev("angle", "rotation", 0.0, lambda v: v)
                _bind_rev("offset", "positionX", 0.0, lambda v: v / max(1.0, float(canvas_w)), comp=0)
                _bind_rev("offset", "positionY", 0.0, lambda v: v / max(1.0, float(canvas_h)), comp=1)
            elif kf_spec in ("rgb_split", "chromatic_aberration"):
                _bind_rev("strength", "strength", 0.0, lambda v: v)
                _bind_rev("angle", "angle", 0.0, lambda v: v)
            elif kf_spec == "zoom_blur":
                _bind_rev("zoom", "amount", 0.0, lambda v: v)
                _bind_rev("center", "centerX", 0.5, lambda v: v, comp=0)
                _bind_rev("center", "centerY", 0.5, lambda v: v, comp=1)
            elif kf_spec == "vignette":
                _bind_rev("strength", "strength", 0.5, lambda v: v)
                _bind_rev("feather", "feather", 0.5, lambda v: v)
                _bind_rev("extent", "size", 0.85, lambda v: v)
            elif kf_spec == "deep_glow":
                _bind_rev("blur", "radius", 60.0, lambda v: v)
                _bind_rev("exposure", "exposure", 0.0, lambda v: v)
                _bind_rev("intensity", "intensity", 1.0, lambda v: v)
                _bind_rev("threshold", "threshold", 0.35, lambda v: v)
            elif kf_spec == "drop_shadow":
                _bind_rev("blur", "blur", 12.0, lambda v: v)
                _bind_rev("opacity", "opacity", 0.6, lambda v: v)
                _bind_rev("x", "offsetX", 12.0, lambda v: v)
                _bind_rev("y", "offsetY", 12.0, lambda v: v)
                if "color" in props and "value" in props["color"].attrib:
                    _hex_to_rgb_vals(props["color"].attrib["value"], "color")
            else:
                for pname, pel in props.items():
                    ptype = pel.attrib.get("type", "float")
                    if ptype in ("float", "angle", "choice"):
                        _bind_rev(pname, pname, 0.0, lambda v: v)
                    elif ptype == "switch" and "value" in pel.attrib:
                        vals_out[pname] = 1 if pel.attrib["value"] == "true" else 0

            return {
                "instanceId": inst_id,
                "specId": kf_spec,
                "name": kf_spec.replace("_", " ").title(),
                "enabled": eff.attrib.get("hidden") != "true",
                "values": vals_out,
            }

        def _export_layer_el(
            el: ET.Element,
            time_offset_ms: int = 0,
            group_kf_id: Optional[str] = None,
        ) -> Optional[str]:
            lid = xml_to_kf_id[id(el)]
            in_ms = time_offset_ms + int(float(el.attrib.get("startTime", 0)))
            out_ms = max(in_ms + 1, time_offset_ms + int(float(el.attrib.get("endTime", total_ms))))
            label = str(el.attrib.get("label", el.tag))
            parent_xml = el.attrib.get("parent")
            parent_kf = str_id_to_kf.get(parent_xml) if parent_xml else None
            is_3d = el.attrib.get("threeD") == "true" or el.tag in ("camera", "nullobj", "light", "model")

            visibility_map[lid] = "false" if el.attrib.get("hidden") == "true" else "true"
            am_blend = el.attrib.get("blending", "normal")
            if am_blend == "mask":
                mask_mode_map[lid] = "Alpha"
            elif am_blend == "exclude":
                mask_mode_map[lid] = "Alpha Inverted"
            elif am_blend in AM_TO_KF_BLEND and am_blend != "normal":
                blend_map[lid] = AM_TO_KF_BLEND[am_blend]

            effs = el.findall("effect")
            has_backdrop = any(e.attrib.get("id") == "absent.backdrop" for e in effs)

            ltype = "SHAPE"
            content: Dict[str, Any] = {}
            box_w, box_h = 200.0, 200.0

            # Unwrap curved `<embedScene><frame>` speed-ramp wrapper back into a single Keyflow `VIDEO` with `time:remap`!
            if el.tag == "embedScene":
                frame_el = el.find("frame")
                sub_sc = el.find("scene")
                sub_children = [
                    c for c in (sub_sc if sub_sc is not None else [])
                    if c.tag in ("shape", "text", "nullobj", "camera", "audio", "light", "model", "embedScene")
                ]
                if frame_el is not None and len(sub_children) == 1 and sub_children[0].attrib.get("fillVideo"):
                    vid_el = sub_children[0]
                    vid_u = vid_el.attrib.get("fillVideo", "")
                    ap = _find_asset(vid_u)
                    aname = ap.name if ap else Path(vid_u).name
                    if ap:
                        bundled_media[aname] = ap
                    box_w = float(sub_sc.attrib.get("width", canvas_w)) if sub_sc is not None else float(canvas_w)
                    box_h = float(sub_sc.attrib.get("height", canvas_h)) if sub_sc is not None else float(canvas_h)
                    sub_fps = float(sub_sc.attrib.get("fps", fps)) if sub_sc is not None else float(fps)
                    ltype = "VIDEO"
                    content = {
                        "kind": "VIDEO",
                        "assetPath": f"keyflow:/asset/{aname}",
                        "originalWidth": int(round(box_w)),
                        "originalHeight": int(round(box_h)),
                        "durationMs": out_ms - in_ms,
                        "startOffsetMs": 0,
                        "endOffsetMs": 0,
                    }
                    tr_chan = _am_kfs_to_kf_channel(frame_el, 0, in_ms, out_ms, lambda f_idx, sf=sub_fps: f_idx * 1000.0 / max(1.0, sf))
                    if tr_chan:
                        kfChannels.setdefault("time:remap", {})[lid] = tr_chan
                else:
                    ltype = "GROUP"
                    child_kf_ids: List[str] = []
                    for ch in reversed(sub_children):
                        cid = _export_layer_el(ch, time_offset_ms=in_ms, group_kf_id=lid)
                        if cid:
                            child_kf_ids.append(cid)
                    content = {
                        "kind": "GROUP",
                        "childIds": child_kf_ids,
                        "collapse": False,
                        "cameraPassThrough": False,
                    }
                    box_w, box_h = 0.0, 0.0
            elif el.tag == "audio":
                src_uri = el.attrib.get("src", "")
                ap = _find_asset(src_uri)
                aname = ap.name if ap else Path(src_uri).name
                if ap:
                    bundled_media[aname] = ap
                ltype = "AUDIO"
                in_t = int(float(el.attrib.get("inTime", 0)))
                out_t = int(float(el.attrib.get("outTime", in_t + (out_ms - in_ms))))
                spd = float(el.attrib.get("speed", 1.0))
                content = {
                    "kind": "AUDIO",
                    "assetPath": f"keyflow:/asset/{aname}",
                    "durationMs": out_ms - in_ms,
                    "title": label,
                    "startOffsetMs": in_t,
                }
                if abs(spd - 1.0) > 1e-3 or in_t > 0:
                    kfChannels.setdefault("time:remap", {})[lid] = [
                        {"t": in_ms, "v": in_t, "i": "LINEAR"},
                        {"t": out_ms, "v": out_t, "i": "LINEAR"},
                    ]
                gain_el = el.find("gain")
                if gain_el is not None:
                    g0 = _parse_am_vec(gain_el.attrib.get("value", "1.0"), 1, [1.0])[0]
                    volume_map[lid] = f"{g0:.4f}"
                    gkfs = _am_kfs_to_kf_channel(gain_el, 0, in_ms, out_ms, lambda g: g)
                    if gkfs:
                        kfChannels.setdefault("audio:volume", {})[lid] = gkfs
            elif el.tag == "nullobj":
                ltype = "NULL"
                content = {"kind": "NULL"}
                box_w, box_h = 200.0, 200.0
            elif el.tag == "camera":
                ltype = "CAMERA"
                fov_el = el.find("fov")
                fov_deg = float(fov_el.attrib.get("value", 60.0)) if fov_el is not None and "value" in fov_el.attrib else 60.0

                def _fov_to_zoom(fd: float) -> float:
                    return math.tan(math.radians(30.0)) / max(0.05, math.tan(math.radians(max(5.0, min(160.0, fd)) * 0.5)))

                zoom = _fov_to_zoom(fov_deg)
                content = {"kind": "CAMERA", "zoom": round(zoom, 4)}
                if fov_el is not None:
                    fkfs = _am_kfs_to_kf_channel(fov_el, 0, in_ms, out_ms, _fov_to_zoom)
                    if fkfs:
                        kfChannels.setdefault("camera:zoom", {})[lid] = fkfs
                fb_el = el.find("focus-blur")
                if fb_el is not None and fb_el.attrib.get("enabled", "false").lower() == "true":
                    st_el = fb_el.find("strength")
                    dist_el = fb_el.find("distance")
                    ap_val = 0.35
                    if st_el is not None:
                        s0 = _parse_am_vec(st_el.attrib.get("value", "0.35"), 1, [0.35])[0]
                        ap_val = round(s0, 4)
                        skfs = _am_kfs_to_kf_channel(st_el, 0, in_ms, out_ms, lambda s: s)
                        if skfs:
                            kfChannels.setdefault("camera:aperture", {})[lid] = skfs
                    if dist_el is not None:
                        d0 = _parse_am_vec(dist_el.attrib.get("value", "1500.0"), 1, [1500.0])[0]
                        dkfs = _am_kfs_to_kf_channel(dist_el, 0, in_ms, out_ms, lambda d: d)
                        if dkfs:
                            kfChannels.setdefault("camera:focus", {})[lid] = dkfs
                    content["dof"] = {"enabled": True, "aperture": ap_val, "focusOffset": 0.0}
                box_w, box_h = 0.0, 0.0
            elif el.tag == "light":
                ltype = "LIGHT"
                lprops = {p.attrib.get("name", ""): p.attrib.get("value", "") for p in el.findall("property")}
                lt_str = str(el.attrib.get("type", "point")).upper()
                content = {
                    "kind": "LIGHT",
                    "lightType": lt_str,
                    "color": _argb_hex_to_int(lprops.get("color", "#ffffffff")),
                    "intensity": float(lprops.get("intensity", 1.2) or 1.2),
                }
                int_el = next((p for p in el.findall("property") if p.attrib.get("name") == "intensity"), None)
                if int_el is not None:
                    ikfs = _am_kfs_to_kf_channel(int_el, 0, in_ms, out_ms, lambda v: v)
                    if ikfs:
                        chan_name = "light:ambient:intensity" if lt_str == "AMBIENT" else "light:intensity"
                        kfChannels.setdefault(chan_name, {})[lid] = ikfs
                box_w, box_h = 0.0, 0.0
            elif el.tag == "model":
                ltype = "MODEL3D"
                src_uri = el.attrib.get("src", "")
                ap = _find_asset(src_uri)
                aname = ap.name if ap else Path(src_uri).name
                if ap:
                    bundled_media[aname] = ap
                mprops = {p.attrib.get("name", ""): p.attrib.get("value", "") for p in el.findall("property")}
                content = {
                    "kind": "MODEL3D",
                    "assetPath": f"keyflow:/asset/{aname}",
                    "size": float(mprops.get("size", 240.0) or 240.0),
                }
                box_w, box_h = 200.0, 200.0
            elif has_backdrop:
                ltype = "ADJUSTMENT"
                content = {"kind": "ADJUSTMENT", "affectsAllBelow": True, "targetLayerIds": []}
                box_w, box_h = 0.0, 0.0
            elif el.tag == "text":
                ltype = "TEXT"
                txt_val = (el.findtext("content") or "")
                am_sz = float(el.attrib.get("size", 48.0))
                px_sz = am_sz * 3.0
                kf_sz = px_sz / px_per_unit
                font_attr = el.attrib.get("_fontPath") or el.attrib.get("font") or ""
                fp = _find_asset(font_attr)
                fname = fp.name if fp else (Path(font_attr.replace("imported?name=", "")).name or "Roboto-Regular.ttf")
                if fp:
                    bundled_fonts[fname] = fp
                est_w = max(64.0, len(txt_val) * px_sz * 0.56)
                est_h = max(48.0, px_sz)
                box_w, box_h = est_w, est_h
                fc_el = el.find("fillColor")
                col_int = _argb_hex_to_int(fc_el.attrib.get("value", "#ffffffff") if fc_el is not None else "#ffffffff")
                bd_el = el.find("border")
                st_col, st_w = 0, 0.0
                if bd_el is not None and bd_el.attrib.get("enabled") != "false":
                    bc = bd_el.find("color")
                    bs = bd_el.find("size")
                    if bc is not None:
                        st_col = _argb_hex_to_int(bc.attrib.get("value", "#ff000000"))
                    if bs is not None:
                        st_w = round(_parse_am_vec(bs.attrib.get("value", "0"), 1, [0.0])[0] / (px_per_unit * 0.5), 3)
                content = {
                    "kind": "TEXT",
                    "text": txt_val,
                    "fontSize": round(kf_sz, 3),
                    "color": col_int,
                    "strokeColor": st_col,
                    "strokeWidth": st_w,
                    "fontWeight": int(float(el.attrib.get("_fontWeight", 400))),
                    "textAlign": str(el.attrib.get("align", "center")).upper(),
                    "fontStyle": "ITALIC" if el.attrib.get("_fontItalic") == "true" else "NORMAL",
                    "width": int(round(box_w)),
                    "height": int(round(box_h)),
                    "lineHeight": 1.2,
                    "letterSpacing": float(el.attrib.get("_letterSpacing", 0.0)),
                    "fontFamily": fname,
                }
                grad_el = el.find("gradient")
                if grad_el is not None:
                    content["gradient"] = {
                        "enabled": True,
                        "type": str(grad_el.attrib.get("type", "linear")).upper(),
                        "startColor": _argb_hex_to_int(grad_el.attrib.get("startColor", "#ffffffff")),
                        "endColor": _argb_hex_to_int(grad_el.attrib.get("endColor", "#ff888888")),
                        "angle": 90,
                        "cx": 50,
                        "cy": 50,
                        "start": 0,
                        "end": 100,
                    }
            elif el.tag == "shape":
                sprops = {p.attrib.get("name", ""): p.attrib.get("value", "") for p in el.findall("property")}
                hw_hh = _parse_am_vec(sprops.get("size", f"{canvas_w/2},{canvas_h/2}"), 2, [canvas_w / 2.0, canvas_h / 2.0])
                box_w, box_h = hw_hh[0] * 2.0, hw_hh[1] * 2.0
                if el.attrib.get("fillType") == "media":
                    vid_u = el.attrib.get("fillVideo")
                    img_u = el.attrib.get("fillImage")
                    u = vid_u or img_u or ""
                    ap = _find_asset(u)
                    aname = ap.name if ap else Path(u).name
                    if ap:
                        bundled_media[aname] = ap
                    ltype = "VIDEO" if vid_u else "IMAGE"
                    in_t = int(float(el.attrib.get("inTime", 0)))
                    out_t = int(float(el.attrib.get("outTime", in_t + (out_ms - in_ms))))
                    spd = float(el.attrib.get("speed", 1.0))
                    content = {
                        "kind": ltype,
                        "assetPath": f"keyflow:/asset/{aname}",
                        "originalWidth": int(round(box_w)),
                        "originalHeight": int(round(box_h)),
                        "durationMs": out_ms - in_ms,
                        "startOffsetMs": in_t,
                        "endOffsetMs": 0,
                    }
                    if ltype == "VIDEO" and abs(spd - 1.0) > 1e-3:
                        kfChannels.setdefault("time:remap", {})[lid] = [
                            {"t": in_ms, "v": in_t, "i": "LINEAR"},
                            {"t": out_ms, "v": out_t, "i": "LINEAR"},
                        ]
                else:
                    fc_el = el.find("fillColor")
                    col_int = _argb_hex_to_int(fc_el.attrib.get("value", "#ffffffff") if fc_el is not None else "#ffffffff")
                    ps_el = el.find("path-stroke")
                    st_col, st_w = 0, 0.0
                    if ps_el is not None and ps_el.attrib.get("enabled") != "false":
                        psc = ps_el.find("color")
                        pss = ps_el.find("size")
                        if psc is not None:
                            st_col = _argb_hex_to_int(psc.attrib.get("value", "#ffffffff"))
                        if pss is not None:
                            st_w = round(_parse_am_vec(pss.attrib.get("value", "0"), 1, [0.0])[0], 3)
                    stype = el.attrib.get("s", ".rect")
                    if stype == ".path":
                        ltype = "VECTOR"
                        p_el = el.find("path")
                        d_val = p_el.attrib.get("d", "") if p_el is not None else ""
                        is_closed_def = (p_el.attrib.get("closed", "true") != "false") if p_el is not None else True
                        kf_contours: List[Dict[str, Any]] = []
                        for c_el in (p_el.findall("contour") if p_el is not None else []):
                            cd = c_el.attrib.get("d", "")
                            if cd:
                                kf_contours.extend(_svg_d_to_kf_contours(cd, c_el.attrib.get("closed", "true") != "false"))
                        if not kf_contours and d_val:
                            kf_contours = _svg_d_to_kf_contours(d_val, is_closed_def)
                        # Keyflow VECTOR rasterizer (LxMKMokL3J -> Lt78RT -> LlpDEzQ097) draws raw contours directly
                        # in [0..width, 0..height] WITHOUT centering at (w/2, h/2). Shift AM center-relative contours
                        # by (+box_w*0.5, +box_h*0.5) and size the bitmap symmetrically so negative coords never clip!
                        if kf_contours:
                            xs: List[float] = []
                            ys: List[float] = []
                            for _c in kf_contours:
                                _v = _c.get("v") or []
                                for _idx in range(0, len(_v) - 5, 6):
                                    _vx, _vy = float(_v[_idx]), float(_v[_idx + 1])
                                    _ix, _iy = float(_v[_idx + 2]), float(_v[_idx + 3])
                                    _ox, _oy = float(_v[_idx + 4]), float(_v[_idx + 5])
                                    xs.extend((_vx, _vx + _ix, _vx + _ox))
                                    ys.extend((_vy, _vy + _iy, _vy + _oy))
                            if xs and ys:
                                _pad = max(16.0, float(st_w or 0.0) + 8.0)
                                _max_ax = max(abs(min(xs)), abs(max(xs))) + _pad
                                _max_ay = max(abs(min(ys)), abs(max(ys))) + _pad
                                _req_w = float(max(64, 2 * int(math.ceil(_max_ax))))
                                _req_h = float(max(64, 2 * int(math.ceil(_max_ay))))
                                _has_sz = any(pr.attrib.get("name") == "size" for pr in el.findall("property"))
                                box_w = max(_req_w, float(2 * int(math.ceil(box_w * 0.5)))) if _has_sz else _req_w
                                box_h = max(_req_h, float(2 * int(math.ceil(box_h * 0.5)))) if _has_sz else _req_h
                                _cx_off = box_w * 0.5
                                _cy_off = box_h * 0.5
                                for _c in kf_contours:
                                    _v = _c.get("v") or []
                                    for _idx in range(0, len(_v) - 5, 6):
                                        _v[_idx] = round(float(_v[_idx]) + _cx_off, 3)
                                        _v[_idx + 1] = round(float(_v[_idx + 1]) + _cy_off, 3)
                        raw_fr = (p_el.attrib.get("fillRule", "") if p_el is not None else "").lower()
                        kf_fill_rule = "EVEN_ODD" if raw_fr in ("evenodd", "even_odd") else "NON_ZERO"
                        content = {
                            "kind": "VECTOR",
                            "contours": kf_contours,
                            "fillRule": kf_fill_rule,
                            "strokeOutside": False,
                            "width": int(round(box_w)),
                            "height": int(round(box_h)),
                            "fillColor": col_int,
                            "strokeColor": st_col,
                            "strokeWidth": st_w,
                            "pathData": d_val,
                        }
                    elif stype == ".rect" and abs(box_w - canvas_w) < 4 and abs(box_h - canvas_h) < 4 and st_w <= 0.01:
                        ltype = "SOLID"
                        content = {"kind": "SOLID", "color": col_int, "width": int(round(box_w)), "height": int(round(box_h))}
                    else:
                        ltype = "SHAPE"
                        kf_stype = {
                            ".circle": "ELLIPSE",
                            ".ellipse": "ELLIPSE",
                            ".roundrect": "ROUNDED_RECTANGLE",
                            ".star": "STAR",
                            ".poly": "POLYGON",
                            ".arc": "RING",
                        }.get(stype, "RECTANGLE")
                        if stype == ".poly" and abs(float(sprops.get("sideCount", 6) or 6) - 3.0) < 0.1:
                            kf_stype = "TRIANGLE"
                        content = {
                            "kind": "SHAPE",
                            "shapeType": kf_stype,
                            "width": int(round(box_w)),
                            "height": int(round(box_h)),
                            "fillColor": col_int,
                            "strokeColor": st_col,
                            "strokeWidth": st_w,
                            "cornerRadius": float(sprops.get("cornerRadius", 0.0) or 0.0),
                            "pointCount": int(round(float(sprops.get("pointCount", sprops.get("sideCount", 5)) or 5))),
                            "innerRatio": 0.4,
                            "ringThickness": 0.2,
                            "sweepAngle": float(sprops.get("endAngle", 270.0) or 270.0),
                        }
            else:
                ltype = "NULL"
                content = {"kind": "NULL"}
                box_w, box_h = 200.0, 200.0

            layer_entry: Dict[str, Any] = {
                "id": lid,
                "name": label,
                "type": ltype,
                "isLocked": False,
                "inPointMs": in_ms,
                "outPointMs": out_ms,
                "content": content,
            }
            if parent_kf:
                layer_entry["parentId"] = parent_kf
            if group_kf_id:
                layer_entry["groupId"] = group_kf_id
            if is_3d:
                layer_entry["is3D"] = True
            kf_layers.append(layer_entry)

            # Convert <transform>
            if ltype != "AUDIO":
                tr = el.find("transform")
                base_cx = 0.0 if parent_kf else canvas_w * 0.5
                base_cy = 0.0 if parent_kf else canvas_h * 0.5
                cam_z_bias = -default_focal if ltype == "CAMERA" else 0.0

                piv_el = tr.find("pivot") if tr is not None else None
                piv_v = _parse_am_vec(piv_el.attrib.get("value", "0,0") if piv_el is not None else "0,0", 2, [0.0, 0.0])
                ax0 = 0.5 + (piv_v[0] / box_w if box_w > 1.0 else 0.0)
                ay0 = 0.5 + (piv_v[1] / box_h if box_h > 1.0 else 0.0)
                anchorX_map[lid] = f"{ax0:.4f}"
                anchorY_map[lid] = f"{ay0:.4f}"
                if piv_el is not None and box_w > 1.0 and box_h > 1.0:
                    kax = _am_kfs_to_kf_channel(piv_el, 0, in_ms, out_ms, lambda px, bw=box_w: 0.5 + px / bw)
                    kay = _am_kfs_to_kf_channel(piv_el, 1, in_ms, out_ms, lambda py, bh=box_h: 0.5 + py / bh)
                    if kax:
                        kfAnchorX[lid] = kax
                    if kay:
                        kfAnchorY[lid] = kay

                loc_el = tr.find("location") if tr is not None else None
                loc_v = _parse_am_vec(loc_el.attrib.get("value", f"{base_cx},{base_cy},{cam_z_bias}") if loc_el is not None else f"{base_cx},{base_cy},{cam_z_bias}", 3, [base_cx, base_cy, cam_z_bias])
                # Keyflow rj2oTU decodes transformX/Y/Z, scale/Y, rotate/X/Y via Kotlin toIntOrNull(10)!! (decimals throw NPE!)
                transformX[lid] = str(int(round(loc_v[0] - base_cx - box_w * ax0)))
                transformY[lid] = str(int(round(loc_v[1] - base_cy - box_h * ay0)))
                transformZ[lid] = str(int(round(loc_v[2] - cam_z_bias)))

                kx = _am_kfs_to_kf_channel(loc_el, 0, in_ms, out_ms, lambda vx, bc=base_cx, bw=box_w, a=ax0: vx - bc - bw * a)
                ky = _am_kfs_to_kf_channel(loc_el, 1, in_ms, out_ms, lambda vy, bc=base_cy, bh=box_h, a=ay0: vy - bc - bh * a)
                kz = _am_kfs_to_kf_channel(loc_el, 2, in_ms, out_ms, lambda vz, cb=cam_z_bias: (vz - cb))
                if kx:
                    kfPosX[lid] = kx
                if ky:
                    kfPosY[lid] = ky
                if kz:
                    kfPosZ[lid] = kz

                sc_el = tr.find("scale") if tr is not None else None
                sc_v = _parse_am_vec(sc_el.attrib.get("value", "1,1") if sc_el is not None else "1,1", 2, [1.0, 1.0])
                scale_map[lid] = str(int(round(sc_v[0] * 100.0)))
                if abs(sc_v[1] - sc_v[0]) > 1e-3:
                    scaleY_map[lid] = str(int(round(sc_v[1] * 100.0)))
                ksc = _am_kfs_to_kf_channel(sc_el, 0, in_ms, out_ms, lambda s: s * 100.0)
                kscy = _am_kfs_to_kf_channel(sc_el, 1, in_ms, out_ms, lambda s: s * 100.0)
                if ksc:
                    kfScale[lid] = ksc
                if kscy and kscy != ksc:
                    kfScaleY[lid] = kscy

                rz_el = tr.find("rotation") if tr is not None else None
                rz_v = _parse_am_vec(rz_el.attrib.get("value", "0") if rz_el is not None else "0", 1, [0.0])[0]
                rotate_map[lid] = str(int(round(rz_v)))
                krz = _am_kfs_to_kf_channel(rz_el, 0, in_ms, out_ms, lambda r: r)
                if krz:
                    kfRotate[lid] = krz

                tl_el = tr.find("tilt") if tr is not None else None
                if tl_el is not None:
                    tl_v = _parse_am_vec(tl_el.attrib.get("value", "0,0"), 2, [0.0, 0.0])
                    rotateX_map[lid] = str(int(round(tl_v[0])))
                    rotateY_map[lid] = str(int(round(tl_v[1])))
                    krx = _am_kfs_to_kf_channel(tl_el, 0, in_ms, out_ms, lambda r: r)
                    kry = _am_kfs_to_kf_channel(tl_el, 1, in_ms, out_ms, lambda r: r)
                    if krx:
                        kfRotateX[lid] = krx
                    if kry:
                        kfRotateY[lid] = kry

                op_el = tr.find("opacity") if tr is not None else None
                op_v = _parse_am_vec(op_el.attrib.get("value", "1") if op_el is not None else "1", 1, [1.0])[0]
                opacity_map[lid] = f"{op_v:.4f}"
                kop = _am_kfs_to_kf_channel(op_el, 0, in_ms, out_ms, lambda o: o)
                if kop:
                    kfOpacity[lid] = kop

            # Convert effects (including animated effect keyframe channels + extrude/bevel/grad symmetry into kfChannels!)
            layer_fx_list: List[Dict[str, Any]] = []
            for eff in effs:
                eid_raw = eff.attrib.get("id", "")
                if eid_raw == "absent.flip":
                    # Preserve AbsentMotion absent.flip 3D card rotations on native Keyflow rotateX/rotateY/rotate channels
                    for _fp_name, _base_map, _kf_map in (
                        ("rotX", rotateX_map, kfRotateX),
                        ("rotY", rotateY_map, kfRotateY),
                        ("rotZ", rotate_map, kfRotate),
                    ):
                        _fp = next((p for p in eff.findall("property") if p.attrib.get("name") == _fp_name), None)
                        if _fp is None:
                            continue
                        _fkfs = _am_kfs_to_kf_channel(_fp, 0, in_ms, out_ms, lambda r: r)
                        _fval = _parse_am_vec(_fp.attrib.get("value", "0"), 1, [0.0])[0]
                        if _fkfs and lid not in _kf_map:
                            _kf_map[lid] = _fkfs
                            _base_map[lid] = str(int(round(float(_fkfs[0].get("v", _fval)))))
                        elif abs(_fval) > 1e-3 and lid not in _kf_map and lid not in _base_map:
                            _base_map[lid] = str(int(round(_fval)))
                    continue
                if ltype in ("TEXT", "SHAPE") and eid_raw == "absent.rasterextrude":
                    d_prop = next((p for p in eff.findall("property") if p.attrib.get("name") == "depth"), None)
                    if d_prop is not None:
                        dkfs = _am_kfs_to_kf_channel(d_prop, 0, in_ms, out_ms, lambda d: d)
                        if dkfs:
                            kfChannels.setdefault(f"{ltype.lower()}:depth", {})[lid] = dkfs
                        elif "value" in d_prop.attrib:
                            content["depth"] = float(d_prop.attrib["value"])
                elif ltype in ("TEXT", "SHAPE") and eid_raw == "absent.smoothbevel":
                    b_prop = next((p for p in eff.findall("property") if p.attrib.get("name") == "depth"), None)
                    r_prop = next((p for p in eff.findall("property") if p.attrib.get("name") == "intensity"), None)
                    if b_prop is not None:
                        bkfs = _am_kfs_to_kf_channel(b_prop, 0, in_ms, out_ms, lambda d: d)
                        if bkfs:
                            kfChannels.setdefault(f"{ltype.lower()}:bevel", {})[lid] = bkfs
                        elif "value" in b_prop.attrib:
                            content["bevel"] = float(b_prop.attrib["value"])
                    if r_prop is not None and ltype == "SHAPE":
                        rkfs = _am_kfs_to_kf_channel(r_prop, 0, in_ms, out_ms, lambda d: d)
                        if rkfs:
                            kfChannels.setdefault("shape:relief", {})[lid] = rkfs
                        elif "value" in r_prop.attrib:
                            content["relief"] = float(r_prop.attrib["value"])
                elif eid_raw == "absent.gradientoverlay":
                    for gp_name, kf_gkey in (("angle", "grad:angle"), ("offset", "grad:cx")):
                        gp = next((p for p in eff.findall("property") if p.attrib.get("name") == gp_name), None)
                        if gp is not None:
                            gkfs = _am_kfs_to_kf_channel(gp, 0, in_ms, out_ms, lambda v: v)
                            if gkfs:
                                kfChannels.setdefault(kf_gkey, {})[lid] = gkfs
                fx_entry = _export_effect_to_kf(lid, eff, in_ms, out_ms)
                if fx_entry is not None:
                    layer_fx_list.append(fx_entry)
            if layer_fx_list:
                fx_out[lid] = layer_fx_list
            return lid

        scene_children = [el for el in root if el.tag in ("shape", "text", "nullobj", "camera", "audio", "light", "model", "embedScene")]
        # Reverse XML bottom-to-top -> Keyflow top-to-bottom
        for el in reversed(scene_children):
            _export_layer_el(el)

        # Export <valueLink> property links symmetrically
        value_links_out: List[Dict[str, Any]] = []
        for vl in root.findall(".//valueLink"):
            s_id = vl.attrib.get("sourceId") or vl.attrib.get("source")
            t_id = vl.attrib.get("targetId") or vl.attrib.get("target")
            if s_id and t_id:
                value_links_out.append({
                    "sourceLayerId": id_map.get(str(s_id), str(s_id)),
                    "sourceProperty": vl.attrib.get("sourceProp", ""),
                    "targetLayerId": id_map.get(str(t_id), str(t_id)),
                    "targetProperty": vl.attrib.get("targetProp", ""),
                    "scale": float(vl.attrib.get("scale", 1.0) or 1.0),
                    "offset": float(vl.attrib.get("offset", 0.0) or 0.0),
                })

        ratio_str = "9:16" if canvas_h > canvas_w else ("1:1" if canvas_w == canvas_h else "16:9")
        now_ms = int(time.time() * 1000)
        manifest_obj = {
            "format": 1,
            "exportedAt": now_ms,
            "app": "1.7.0",
            "build": 41,
            "includesMedia": True,
            "device": "absentcli Keyflow Exporter (clean-room format v1)",
            "project": {
                "name": title,
                "fps": fps,
                "ratio": ratio_str,
                "resolution": f"{min(canvas_w, canvas_h)}p",
                "createdAt": now_ms,
            },
            "assets": {
                name: f"/data/user/0/com.angkin.keyflow/files/{name}"
                for name in sorted(bundled_media.keys())
            },
        }

        project_obj = {
            "layers": kf_layers,
            "transformX": transformX,
            "transformY": transformY,
            "scale": scale_map,
            "transformZ": transformZ,
            "rotateX": rotateX_map,
            "rotateY": rotateY_map,
            "scaleY": scaleY_map,
            "rotate": rotate_map,
            "anchorX": anchorX_map,
            "anchorY": anchorY_map,
            "opacity": opacity_map,
            "visibility": visibility_map,
            "blendMode": blend_map,
            "blendOpacity": {},
            "blendStrength": {},
            "maskMode": mask_mode_map,
            "motionBlur": motion_blur_map,
            "shutterAngle": 360 if motion_blur_map else 180,
            "backgroundColor": bg_int,
            "textPxPerUnit": px_per_unit,
            "markers": markers,
            "volume": volume_map,
            "gridVisible": False,
            "previewQuality": "Full",
            "groupSpanGates": True,
            "kfPosX": kfPosX,
            "kfPosY": kfPosY,
            "kfPosZ": kfPosZ,
            "kfScale": kfScale,
            "kfScaleY": kfScaleY,
            "kfRotate": kfRotate,
            "kfRotateX": kfRotateX,
            "kfRotateY": kfRotateY,
            "kfOpacity": kfOpacity,
            "kfAnchorX": kfAnchorX,
            "kfAnchorY": kfAnchorY,
            "kfStrength": {},
            "kfChannels": kfChannels,
            "fx": fx_out,
        }
        if value_links_out:
            project_obj["valueLinks"] = value_links_out

        # Build lightweight thumbnail.jpg via PIL
        thumb_bytes = b""
        try:
            from PIL import Image
            tw = 256
            th = max(144, int(round(256 * canvas_h / max(canvas_w, 1))))
            im = Image.new("RGB", (tw, th), ((bg_int >> 16) & 255, (bg_int >> 8) & 255, bg_int & 255))
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=82)
            thumb_bytes = buf.getvalue()
        except Exception:
            thumb_bytes = b""

        with zipfile.ZipFile(out_kf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(manifest_obj, ensure_ascii=False))
            zf.writestr("project.json", json.dumps(project_obj, ensure_ascii=False))
            if thumb_bytes:
                zf.writestr("thumbnail.jpg", thumb_bytes)
            for fname, fpath in sorted(bundled_fonts.items()):
                zf.write(fpath, f"fonts/{fname}")
            for mname, mpath in sorted(bundled_media.items()):
                zf.write(mpath, f"media/{mname}")

        return {
            "input": str(src),
            "outputKf": str(out_kf),
            "title": title,
            "width": canvas_w,
            "height": canvas_h,
            "fps": fps,
            "layersExported": len(kf_layers),
            "bundledFonts": sorted(bundled_fonts.keys()),
            "bundledMedia": sorted(bundled_media.keys()),
        }
    finally:
        if temp_unpack and temp_unpack.exists():
            shutil.rmtree(temp_unpack, ignore_errors=True)
