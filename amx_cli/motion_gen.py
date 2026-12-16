from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .catalog import KEYFLOW_PRESETS, compute_keyflow_mirror


def build_dual_phase_xml(
    prop_name: str,
    in_peak: str,
    mid_val: str,
    out_peak: str,
    preset: str = "silk",
    custom_bezier: Optional[Tuple[float, float, float, float]] = None,
    mid_t: float = 0.45,
    prop_type: Optional[str] = None,
    as_transform: bool = False,
) -> Dict[str, Any]:
    """Generate 3-keyframe dual-phase Keyflow XML (arrive curve in -> depart curve out)."""
    if custom_bezier:
        kf = compute_keyflow_mirror(*custom_bezier)
    else:
        k = preset.lower()
        if k not in KEYFLOW_PRESETS:
            raise ValueError(f"Unknown Keyflow preset '{preset}'. Available: {', '.join(KEYFLOW_PRESETS.keys())}")
        kf = compute_keyflow_mirror(*KEYFLOW_PRESETS[k])

    mt = max(0.05, min(0.95, float(mid_t)))
    inner = (
        f'  <kf t="0.000000" v="{in_peak}"/>\n'
        f'  <kf t="{mt:.6f}" v="{mid_val}" {kf["arriveAttr"]}/>\n'
        f'  <kf t="1.000000" v="{out_peak}" {kf["departAttr"]}/>'
    )
    if as_transform or prop_name in ("location", "scale", "rotation", "tilt", "skew", "opacity", "pivot"):
        xml = f"<{prop_name}>\n{inner}\n</{prop_name}>"
    else:
        pt = prop_type or ("vec2" if "," in str(in_peak) else "float")
        xml = f'<property name="{prop_name}" type="{pt}">\n{inner}\n</property>'
    return {"property": prop_name, "preset": preset if not custom_bezier else "custom", "keyflow": kf, "xml": xml}


def _smoothstep(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def build_speedramp_xml(
    dur_sec: float,
    speed_keys: List[Tuple[float, float]],
    fps: float = 30.0,
    samples: int = 24,
    start_frame: float = 0.0,
) -> Dict[str, Any]:
    """Integrate a smooth speed-multiplier curve into AbsentMotion `<frame>` retiming keyframes."""
    if not speed_keys:
        raise ValueError("Provide at least 2 speed keys, e.g. '0:3.6,0.22:0.22,0.72:0.28,1.0:3.8'")
    keys = sorted((max(0.0, min(1.0, float(t))), max(0.02, float(sp))) for t, sp in speed_keys)
    if keys[0][0] > 0.0:
        keys.insert(0, (0.0, keys[0][1]))
    if keys[-1][0] < 1.0:
        keys.append((1.0, keys[-1][1]))

    def speed_at(u: float) -> float:
        for i in range(len(keys) - 1):
            t0, s0 = keys[i]
            t1, s1 = keys[i + 1]
            if u <= t1 or i == len(keys) - 2:
                span = max(1e-6, t1 - t0)
                return s0 + (s1 - s0) * _smoothstep((u - t0) / span)
        return keys[-1][1]

    # Fine trapezoidal integration (400 steps)
    steps = 400
    total_out_frames = dur_sec * fps
    du = 1.0 / steps
    cum = [start_frame]
    prev_s = speed_at(0.0)
    for i in range(1, steps + 1):
        cur_s = speed_at(i * du)
        df = 0.5 * (prev_s + cur_s) * du * total_out_frames
        cum.append(cum[-1] + df)
        prev_s = cur_s

    n_kf = max(4, min(120, int(samples)))
    kf_list = []
    xml_lines = ["<frame>"]
    for j in range(n_kf + 1):
        u = j / n_kf
        idx = min(steps, int(round(u * steps)))
        src_f = round(cum[idx], 3)
        sp = round(speed_at(u), 3)
        kf_list.append({"t": round(u, 5), "sourceFrame": src_f, "speed": sp})
        xml_lines.append(f'  <kf t="{u:.5f}" v="{src_f:.3f}"/>')
    xml_lines.append("</frame>")

    return {
        "durSec": dur_sec,
        "fps": fps,
        "totalOutputFrames": round(total_out_frames, 2),
        "totalSourceFramesConsumed": round(cum[-1] - start_frame, 2),
        "keyframes": kf_list,
        "xml": "\n".join(xml_lines),
    }


# Waypoint tuple: (t_norm, x, y, z, roll_deg[, pitch_deg, yaw_deg, fov_deg])
CAMERA_MOVE_PRESETS: Dict[str, List[Tuple[float, ...]]] = {
    "dolly-in": [(0.0, 0, 0, 0, 0, 0, 0), (1.0, 0, 0, -520, 0, 0, 0)],
    "dolly-out": [(0.0, 0, 0, -520, 0, 0, 0), (1.0, 0, 0, 0, 0, 0, 0)],
    "crash-zoom": [(0.0, 0, 0, 0, 0, 0, 0, 45.0), (0.35, 0, 0, -780, -6, 2, -3, 52.0), (1.0, 0, 0, -420, 0, 0, 0, 45.0)],
    "pan-left": [(0.0, 260, 0, -120, 0, 0, 6), (1.0, -260, 0, -120, 0, 0, -6)],
    "pan-right": [(0.0, -260, 0, -120, 0, 0, -6), (1.0, 260, 0, -120, 0, 0, 6)],
    "orbit": [(0.0, -180, -40, -180, -5, 3, -12), (0.5, 0, 30, -340, 0, -2, 0), (1.0, 180, -40, -180, 5, 3, 12)],
    "swoop": [(0.0, -180, -120, -140, -10, -8, -10), (0.45, 140, 70, -420, 8, 5, 8), (1.0, 0, 0, -100, 0, 0, 0)],
    "handheld": [(0.0, 0, 0, -60, 0, 0, 0), (0.33, 28, -22, -95, -1.8, 1.2, -1.5), (0.66, -24, 18, -50, 1.5, -1.0, 1.2), (1.0, 0, 0, -60, 0, 0, 0)],
    "vertigo": [(0.0, 0, 0, 80, 0, 0, 0, 34.0), (1.0, 0, 0, -380, 0, 0, 0, 60.0)],
    "whip-left": [(0.0, 180, 0, -100, 4, 0, 12), (0.40, -180, 0, -140, -4, 0, -12), (1.0, -120, 0, -100, 0, 0, -6)],
    "whip-right": [(0.0, -180, 0, -100, -4, 0, -12), (0.40, 180, 0, -140, 4, 0, 12), (1.0, 120, 0, -100, 0, 0, 6)],
    "crane-up": [(0.0, 0, 140, -100, 0, 10, 0), (1.0, 0, -140, -240, 0, -12, 0)],
    "dutch-push": [(0.0, -90, 60, -60, 0, 4, -8, 48.0), (1.0, 70, -30, -360, -10, -3, 8, 38.0)],
    "rack-focus": [(0.0, -70, 0, -120, -1.5, 0, -3), (1.0, 70, 0, -220, 1.5, 0, 3)],
    "orbit-thirds": [(0.0, -165, -35, -80, -3.5, 2.5, -10), (0.5, 145, 25, -320, 3.0, -2.0, 9), (1.0, 165, -20, -240, 1.5, 1.0, 10)],
    "editorial-drift": [(0.0, -85, 45, -40, -1.2, 2.0, -4.5, 44.0), (1.0, 65, -30, -190, 1.4, -1.5, 4.0, 42.0)],
    "dutch-pendulum": [(0.0, -110, 20, -90, -7.0, 1.5, -6), (0.5, 110, -25, -310, 7.0, -2.0, 6), (1.0, 0, 0, -180, -2.0, 0, 0)],
}

CAMERA_CHOREOGRAPHIES: Tuple[str, ...] = (
    "orbit_thirds",
    "whip_relay",
    "editorial_drift",
    "dutch_pendulum",
)


def build_camera_choreography_waypoints(
    choreography: str,
    beats_ms: Optional[List[float]] = None,
    dur_sec: float = 10.0,
) -> List[Tuple[float, ...]]:
    """Generate non-repeating multi-shot 3D camera waypoints anchored to beat timestamps (or musical phrases) so camera motion never stalls in dead-center push-in."""
    key = choreography.strip().lower().replace("-", "_")
    if key not in CAMERA_CHOREOGRAPHIES:
        raise ValueError(f"Unknown camera choreography '{choreography}'. Available: {', '.join(CAMERA_CHOREOGRAPHIES)}")
    total_ms = max(500.0, float(dur_sec) * 1000.0)
    anchors: List[float] = [0.0]
    if beats_ms:
        for b in sorted(float(x) for x in beats_ms):
            u = b / total_ms
            if 0.06 <= u <= 0.94 and (u - anchors[-1]) >= 0.10:
                anchors.append(round(u, 5))
    if len(anchors) < 3:
        n_seg = 3 if key == "editorial_drift" else 4
        anchors = [round(i / n_seg, 5) for i in range(n_seg + 1)]
    elif anchors[-1] < 0.96:
        anchors.append(1.0)
    else:
        anchors[-1] = 1.0

    # Pose palette per archetype: (x, y, z, roll, pitch, yaw, fov) - cycles axes so back-to-back segments never clone
    if key == "orbit_thirds":
        poses = [
            (-170.0, -35.0, -90.0, -3.0, 2.2, -10.5, 44.0),
            (160.0, 40.0, -310.0, 2.8, -2.5, 9.5, 42.0),
            (-135.0, 75.0, -440.0, -2.2, -4.0, -8.0, 46.0),
            (175.0, -55.0, -210.0, 3.2, 3.0, 11.0, 43.0),
        ]
    elif key == "whip_relay":
        # Cycles: +X lateral whip -> -Z depth punch -> -Y crane drop -> dutch roll pull-back
        poses = [
            (-190.0, 0.0, -80.0, -3.5, 0.0, -11.0, 45.0),
            (185.0, 10.0, -120.0, 4.0, -1.0, 11.0, 46.0),
            (40.0, -20.0, -520.0, -1.5, 1.5, 2.5, 50.0),
            (-60.0, -155.0, -280.0, 2.0, 9.5, -4.0, 44.0),
            (95.0, 55.0, -160.0, -8.5, -3.5, 6.0, 42.0),
        ]
    elif key == "editorial_drift":
        poses = [
            (-95.0, 45.0, -30.0, -1.2, 2.2, -4.5, 44.0),
            (75.0, -25.0, -175.0, 1.4, -1.6, 3.8, 42.0),
            (-55.0, -40.0, -260.0, -0.9, 1.8, -2.8, 41.0),
            (85.0, 20.0, -140.0, 1.1, -1.2, 4.0, 43.0),
        ]
    else:  # dutch_pendulum
        poses = [
            (-115.0, 25.0, -90.0, -7.0, 1.8, -6.5, 45.0),
            (120.0, -30.0, -340.0, 7.2, -2.2, 6.8, 47.0),
            (-95.0, -45.0, -210.0, -5.8, 2.6, -5.2, 43.0),
            (80.0, 30.0, -410.0, 6.4, -1.8, 4.8, 46.0),
        ]

    wps: List[Tuple[float, ...]] = []
    for idx, t_u in enumerate(anchors):
        px, py, pz, pr, pp, pyw, pfov = poses[idx % len(poses)]
        wps.append((t_u, px, py, pz, pr, pp, pyw, pfov))
    return wps


def _unpack_waypoint(wp: Tuple[float, ...]) -> Tuple[float, float, float, float, float, float, float, Optional[float]]:
    t = float(wp[0])
    x = float(wp[1]) if len(wp) > 1 else 0.0
    y = float(wp[2]) if len(wp) > 2 else 0.0
    z = float(wp[3]) if len(wp) > 3 else 0.0
    r = float(wp[4]) if len(wp) > 4 else 0.0
    pitch = float(wp[5]) if len(wp) > 5 else 0.0
    yaw = float(wp[6]) if len(wp) > 6 else 0.0
    fov_v = float(wp[7]) if len(wp) > 7 and wp[7] is not None else None
    return (t, x, y, z, r, pitch, yaw, fov_v)


def build_camera_sequence_waypoints(moves: List[str]) -> List[Tuple[float, ...]]:
    """Combine multiple CAMERA_MOVE_PRESETS continuously across [0.0..1.0] using relative deltas so consecutive moves flow without teleport jumps."""
    cleaned = [m.strip().lower() for m in moves if m.strip()]
    if not cleaned:
        raise ValueError("Provide at least one camera move in sequence.")
    for m in cleaned:
        if m not in CAMERA_MOVE_PRESETS:
            raise ValueError(f"Unknown camera move '{m}'. Available: {', '.join(sorted(CAMERA_MOVE_PRESETS.keys()))}")
    n = len(cleaned)
    cur_x = cur_y = cur_z = cur_r = cur_p = cur_yw = 0.0
    cur_fov: Optional[float] = None
    out: List[Tuple[float, ...]] = [(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, None)]
    for idx, m in enumerate(cleaned):
        t_start = idx / n
        t_span = 1.0 / n
        seg_wps = [_unpack_waypoint(w) for w in CAMERA_MOVE_PRESETS[m]]
        base = seg_wps[0]
        if idx == 0 and base[7] is not None:
            out[0] = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, base[7])
            cur_fov = base[7]
        for raw in seg_wps[1:]:
            t_local, x, y, z, r, pitch, yaw, fov_v = raw
            t_global = round(t_start + t_local * t_span, 5)
            nx = cur_x + (x - base[1])
            ny = cur_y + (y - base[2])
            nz = cur_z + (z - base[3])
            nr = cur_r + (r - base[4])
            np_ = cur_p + (pitch - base[5])
            nyw = cur_yw + (yaw - base[6])
            nfov = fov_v if fov_v is not None else cur_fov
            out.append((t_global, nx, ny, nz, nr, np_, nyw, nfov))
        # Advance accumulated pose to end of this move
        last = out[-1]
        cur_x, cur_y, cur_z, cur_r, cur_p, cur_yw, cur_fov = last[1], last[2], last[3], last[4], last[5], last[6], last[7]
    return out


def _norm_argb(color: str) -> str:
    c = str(color).strip()
    if c.startswith("#") and len(c) == 7:
        return "#ff" + c[1:]
    return c


def build_camera3d_rig(
    waypoints: List[Tuple[float, ...]],
    dur_sec: float = 10.0,
    width: int = 1080,
    height: int = 1080,
    fov: float = 45.0,
    camera_z: float = -1250.0,
    preset: str = "smooth",
    with_shake_null: bool = True,
    with_focus_blur: bool = True,
    base_id: int = 200,
    shake_mode: str = "subtle",
    rack_focus: Optional[List[float]] = None,
    focus_blur: Optional[Dict[str, Any]] = None,
    fog: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate a Multi-Null 3D Camera Rig XML (`<nullobj>` chain with location/rotation/tilt + `<camera>` with optional FOV & rack-focus animation)."""
    if len(waypoints) < 2:
        raise ValueError("Provide at least 2 waypoints: 't:x,y,z,rot[,pitch,yaw,fov];...'")
    wps = sorted((_unpack_waypoint(w) for w in waypoints), key=lambda x: x[0])
    total_ms = int(round(dur_sec * 1000))
    kf = compute_keyflow_mirror(*KEYFLOW_PRESETS.get(preset.lower(), KEYFLOW_PRESETS["smooth"]))

    smode = (shake_mode or ("subtle" if with_shake_null else "none")).strip().lower()
    if not with_shake_null:
        smode = "none"

    lines: List[str] = []
    cur_parent: Optional[int] = None
    next_id = base_id

    # 1. Root anchor Null (with optional shake mode: none | subtle | impact | handheld)
    sid = next_id
    next_id += 1
    lines.append(f'<nullobj id="{sid}" label="Cam Root ({smode})" startTime="0" endTime="{total_ms}">')
    lines.append(f'  <transform><location value="{width/2:.1f},{height/2:.1f},0.0"/></transform>')
    if smode == "subtle":
        lines.extend([
            '  <effect id="absent.swing">',
            '    <property name="freq" type="float" value="0.65"/>',
            '    <property name="angle1" type="angle" value="-0.6"/>',
            '    <property name="angle2" type="angle" value="0.6"/>',
            '  </effect>',
            '  <effect id="absent.oscillate">',
            '    <property name="angle" type="angle" value="35.0"/>',
            '    <property name="frequency" type="float" value="0.8"/>',
            '    <property name="magnitude" type="float" value="4.0"/>',
            '  </effect>',
        ])
    elif smode == "handheld":
        lines.extend([
            '  <effect id="absent.swing">',
            '    <property name="freq" type="float" value="1.35"/>',
            '    <property name="angle1" type="angle" value="-1.4"/>',
            '    <property name="angle2" type="angle" value="1.4"/>',
            '  </effect>',
            '  <effect id="absent.oscillate">',
            '    <property name="angle" type="angle" value="62.0"/>',
            '    <property name="frequency" type="float" value="1.7"/>',
            '    <property name="magnitude" type="float" value="11.0"/>',
            '  </effect>',
        ])
    elif smode == "impact":
        lines.extend([
            '  <effect id="absent.oscillate">',
            '    <property name="angle" type="angle" value="90.0"/>',
            '    <property name="frequency" type="float" value="9.0"/>',
            '    <property name="magnitude" type="float">',
            '      <kf t="0.000000" v="26.0"/>',
            f'      <kf t="0.120000" v="0.0" {kf["arriveAttr"]}/>',
            '      <kf t="1.000000" v="0.0"/>',
            '    </property>',
            '  </effect>',
        ])
    lines.append("</nullobj>")
    cur_parent = sid
    root_null_id = sid
    move_null_ids: List[int] = []

    # 2. Additive Chained Camera Move Nulls (1 Null per segment, easing on destination kf[1])
    sx_canvas = width / 1080.0
    sy_canvas = height / 1080.0
    for idx in range(len(wps) - 1):
        t0, x0, y0, z0, r0, p0, yw0, _ = wps[idx]
        t1, x1, y1, z1, r1, p1, yw1, _ = wps[idx + 1]
        x0, x1 = x0 * sx_canvas, x1 * sx_canvas
        y0, y1 = y0 * sy_canvas, y1 * sy_canvas
        st = int(round(t0 * total_ms))
        et = max(st + 100, int(round(t1 * total_ms)))
        nid = next_id
        next_id += 1
        move_null_ids.append(nid)
        p_attr = f' parent="{cur_parent}"' if cur_parent is not None else ""
        dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
        dr, dp, dyw = r1 - r0, p1 - p0, yw1 - yw0
        # Decelerate cleanly into each segment's resting pose (arriveAttr = ease-out, avoids hard stops)
        ease_attr = kf["arriveAttr"]
        end_u = min(1.0, (et - st) / max(1.0, total_ms - st))

        init_x, init_y, init_z = (x0, y0, z0) if idx == 0 else (0.0, 0.0, 0.0)
        end_x, end_y, end_z = init_x + dx, init_y + dy, init_z + dz
        init_r = r0 if idx == 0 else 0.0
        end_r = init_r + dr
        init_p, init_yw = (p0, yw0) if idx == 0 else (0.0, 0.0)
        end_p, end_yw = init_p + dp, init_yw + dyw

        lines.append(f'<nullobj id="{nid}"{p_attr} label="Cam Move {idx + 1}" startTime="{st}" endTime="{total_ms}">')
        lines.append("  <transform>")
        if abs(dx) > 0.01 or abs(dy) > 0.01 or abs(dz) > 0.01 or (idx == 0 and (abs(init_x) > 0.01 or abs(init_y) > 0.01 or abs(init_z) > 0.01)):
            lines.append("    <location>")
            lines.append(f'      <kf t="0.000000" v="{init_x:.2f},{init_y:.2f},{init_z:.2f}"/>')
            lines.append(f'      <kf t="{end_u:.6f}" v="{end_x:.2f},{end_y:.2f},{end_z:.2f}" {ease_attr}/>')
            lines.append("    </location>")
        if abs(dr) > 0.01 or (idx == 0 and abs(init_r) > 0.01):
            lines.append("    <rotation>")
            lines.append(f'      <kf t="0.000000" v="{init_r:.2f}"/>')
            lines.append(f'      <kf t="{end_u:.6f}" v="{end_r:.2f}" {ease_attr}/>')
            lines.append("    </rotation>")
        if abs(dp) > 0.01 or abs(dyw) > 0.01 or (idx == 0 and (abs(init_p) > 0.01 or abs(init_yw) > 0.01)):
            lines.append("    <tilt>")
            lines.append(f'      <kf t="0.000000" v="{init_p:.2f},{init_yw:.2f}"/>')
            lines.append(f'      <kf t="{end_u:.6f}" v="{end_p:.2f},{end_yw:.2f}" {ease_attr}/>')
            lines.append("    </tilt>")
        lines.append("  </transform>")
        lines.append("</nullobj>")
        cur_parent = nid

    # 3. 3D Camera attached to end of Null chain (supports animated <fov> and rack-focus <distance>)
    cam_id = next_id
    p_attr = f' parent="{cur_parent}"' if cur_parent is not None else ""
    lines.append(f'<camera id="{cam_id}"{p_attr} label="Camera 3D" startTime="0" endTime="{total_ms}" type="perspective">')

    fov_pts = [(w[0], w[7] if w[7] is not None else fov) for w in wps]
    if any(abs(fv - fov_pts[0][1]) > 0.05 for _, fv in fov_pts):
        lines.append("  <fov>")
        for k_i, (ft, fv) in enumerate(fov_pts):
            e_part = f' {kf["arriveAttr"]}' if k_i > 0 else ""
            lines.append(f'    <kf t="{ft:.6f}" v="{fv:.2f}"{e_part}/>')
        lines.append("  </fov>")
    else:
        lines.append(f'  <fov value="{fov_pts[0][1]:.2f}"/>')

    fb_cfg = focus_blur if isinstance(focus_blur, dict) else {}
    fb_enabled = bool(fb_cfg.get("enabled", with_focus_blur or bool(rack_focus) or bool(fb_cfg)))
    fb_rack = rack_focus
    if not fb_rack and isinstance(fb_cfg.get("distance"), list) and len(fb_cfg["distance"]) >= 2:
        fb_rack = [float(x) for x in fb_cfg["distance"]]
    if fb_enabled or fb_cfg:
        fb_strength = float(fb_cfg.get("strength", 0.22))
        fb_dof = float(fb_cfg.get("depth_of_field", fb_cfg.get("depth-of-field", fb_cfg.get("dof", 280.0))))
        fb_dist_raw = fb_cfg.get("distance", abs(camera_z))
        fb_dist = float(fb_dist_raw[0]) if isinstance(fb_dist_raw, list) else float(fb_dist_raw)
        lines.append(f'  <focus-blur enabled="{"true" if fb_enabled else "false"}">')
        lines.append(f'    <strength value="{fb_strength:.3f}"/>')
        lines.append(f'    <depth-of-field value="{fb_dof:.1f}"/>')
        if fb_rack and len(fb_rack) >= 2:
            lines.append("    <distance>")
            for r_i, dist_v in enumerate(fb_rack):
                rt = r_i / max(1, len(fb_rack) - 1)
                e_part = f' {kf["arriveAttr"]}' if r_i > 0 else ""
                lines.append(f'      <kf t="{rt:.6f}" v="{float(dist_v):.1f}"{e_part}/>')
            lines.append("    </distance>")
        else:
            lines.append(f'    <distance value="{fb_dist:.1f}"/>')
        lines.append("  </focus-blur>")

    fog_enabled = False
    if isinstance(fog, dict):
        fog_enabled = bool(fog.get("enabled", True))
        fog_color = _norm_argb(str(fog.get("color", "#ff000000")))
        fog_near = float(fog.get("near_z", fog.get("near-z", fog.get("near", fog.get("start", abs(camera_z))))))
        fog_far = float(fog.get("far_z", fog.get("far-z", fog.get("far", fog.get("end", max(fog_near + 500.0, abs(camera_z) * 3.0))))))
        lines.append(f'  <fog enabled="{"true" if fog_enabled else "false"}">')
        lines.append(f'    <color value="{fog_color}"/>')
        lines.append(f'    <near-z value="{fog_near:.1f}"/>')
        lines.append(f'    <far-z value="{fog_far:.1f}"/>')
        lines.append("  </fog>")
    elif fog is True:
        fog_enabled = True
        lines.append('  <fog enabled="true">')
        lines.append('    <color value="#ff000000"/>')
        lines.append(f'    <near-z value="{abs(camera_z):.1f}"/>')
        lines.append(f'    <far-z value="{abs(camera_z) * 3.0:.1f}"/>')
        lines.append("  </fog>")

    lines.append(f'  <transform><location value="0.0,0.0,{camera_z:.1f}"/></transform>')
    lines.append("</camera>")

    return {
        "type": "camera3d",
        "nullCount": cam_id - base_id,
        "cameraId": cam_id,
        "rootNullId": root_null_id,
        "lastNullId": cur_parent,
        "moveNullIds": move_null_ids,
        "shakeMode": smode,
        "hasFovAnimation": any(abs(fv - fov_pts[0][1]) > 0.05 for _, fv in fov_pts),
        "hasRackFocus": bool(fb_rack and len(fb_rack) >= 2),
        "hasFocusBlur": fb_enabled,
        "hasFog": fog_enabled,
        "xml": "\n".join(lines),
    }


def build_velocity_rig(
    beats_ms: List[float],
    dur_sec: float = 10.0,
    width: int = 1080,
    height: int = 1080,
    preset: str = "smooth",
    base_id: int = 300,
) -> Dict[str, Any]:
    """Generate a 2-Level Velocity Null Rig (`OMBANG` Master Sway -> Per-Beat Alternating Zoom/Pan Nulls)."""
    total_ms = int(round(dur_sec * 1000))
    cuts = sorted(set(int(round(b)) for b in beats_ms if 0 <= b < total_ms))
    if not cuts or cuts[0] > 0:
        cuts.insert(0, 0)
    cuts.append(total_ms)
    kf = compute_keyflow_mirror(*KEYFLOW_PRESETS.get(preset.lower(), KEYFLOW_PRESETS["smooth"]))

    master_id = base_id
    lines = [
        f'<nullobj id="{master_id}" label="OMBANG Master" startTime="0" endTime="{total_ms}">',
        f'  <transform><location value="{width/2:.1f},{height/2:.1f},0.0"/></transform>',
        '  <effect id="absent.swing">',
        '    <property name="freq" type="float" value="1.25"/>',
        '    <property name="angle1" type="angle" value="-0.9"/>',
        '    <property name="angle2" type="angle" value="0.9"/>',
        "  </effect>",
        '  <effect id="absent.oscillate">',
        '    <property name="angle" type="angle" value="45.0"/>',
        '    <property name="frequency" type="float" value="1.35"/>',
        '    <property name="magnitude" type="float" value="5.0"/>',
        "  </effect>",
        "</nullobj>",
    ]

    null_ids = []
    for idx in range(len(cuts) - 1):
        st, et = cuts[idx], cuts[idx + 1]
        if et - st < 80:
            continue
        nid = base_id + 1 + idx
        null_ids.append(nid)
        # Alternate zoom-in / zoom-out with mirrored Keyflow
        if idx % 2 == 0:
            s0, sm, s1 = "1.52,1.52", "1.00,1.00", "0.84,0.84"
            rot = (-6.0, 0.0, 5.0)
        else:
            s0, sm, s1 = "0.78,0.78", "1.04,1.04", "1.48,1.48"
            rot = (6.0, 0.0, -5.0)
        lines.extend([
            f'<nullobj id="{nid}" parent="{master_id}" label="Beat Null {idx + 1}" startTime="{st}" endTime="{et}">',
            "  <transform>",
            "    <scale>",
            f'      <kf t="0.000000" v="{s0}"/>',
            f'      <kf t="0.480000" v="{sm}" {kf["arriveAttr"]}/>',
            f'      <kf t="1.000000" v="{s1}" {kf["departAttr"]}/>',
            "    </scale>",
            "    <rotation>",
            f'      <kf t="0.000000" v="{rot[0]:.1f}"/>',
            f'      <kf t="0.480000" v="{rot[1]:.1f}" {kf["arriveAttr"]}/>',
            f'      <kf t="1.000000" v="{rot[2]:.1f}" {kf["departAttr"]}/>',
            "    </rotation>",
            "  </transform>",
            "</nullobj>",
        ])

    return {
        "type": "velocity",
        "masterNullId": master_id,
        "beatNullIds": null_ids,
        "xml": "\n".join(lines),
    }


# ---------------------------------------------------------------------------
# Native Vector Shape Morphing (<path closed="true"><knot><p><kf/></p>...</knot></path>)
# ---------------------------------------------------------------------------

MORPH_SHAPES = ("circle", "square", "triangle", "diamond", "pentagon", "hexagon", "star", "heart", "pill", "cross")


_MORPH_SHAPE_ALIASES: Dict[str, str] = {
    "rect": "square",
    "roundrect": "square",
    "oval": "circle",
    "ellipse": "circle",
    "tri": "triangle",
    "poly": "hexagon",
    "hex": "hexagon",
    "plus": "cross",
}


def _sample_builtin_polygon(name: str, r: float, dense: int = 128) -> List[Tuple[float, float]]:
    raw = name.strip().lower().lstrip(".")
    k = _MORPH_SHAPE_ALIASES.get(raw, raw)
    if k == "circle":
        return [(r * math.cos(2 * math.pi * i / dense), r * math.sin(2 * math.pi * i / dense)) for i in range(dense)]
    if k == "square":
        verts = [(-r, -r), (r, -r), (r, r), (-r, r)]
    elif k == "triangle":
        verts = [(r * math.cos(-math.pi / 2 + 2 * math.pi * i / 3), r * math.sin(-math.pi / 2 + 2 * math.pi * i / 3)) for i in range(3)]
    elif k == "diamond":
        verts = [(0.0, -r * 1.15), (r * 0.9, 0.0), (0.0, r * 1.15), (-r * 0.9, 0.0)]
    elif k == "pentagon":
        verts = [(r * math.cos(-math.pi / 2 + 2 * math.pi * i / 5), r * math.sin(-math.pi / 2 + 2 * math.pi * i / 5)) for i in range(5)]
    elif k == "hexagon":
        verts = [(r * math.cos(-math.pi / 2 + 2 * math.pi * i / 6), r * math.sin(-math.pi / 2 + 2 * math.pi * i / 6)) for i in range(6)]
    elif k == "star":
        verts = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            rad = r if i % 2 == 0 else r * 0.44
            verts.append((rad * math.cos(ang), rad * math.sin(ang)))
    elif k == "heart":
        pts = []
        for i in range(dense):
            t = 2 * math.pi * i / dense
            x = 16 * (math.sin(t) ** 3)
            y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
            pts.append((x * r / 17.0, y * r / 17.0))
        return pts
    elif k == "pill":
        pts = []
        for i in range(dense):
            ang = 2 * math.pi * i / dense
            pts.append((r * 1.25 * math.cos(ang), r * 0.62 * math.sin(ang)))
        return pts
    elif k == "cross":
        a, b = r * 0.34, r
        verts = [(-a, -b), (a, -b), (a, -a), (b, -a), (b, a), (a, a), (a, b), (-a, b), (-a, a), (-b, a), (-b, -a), (-a, -a)]
    else:
        raise ValueError(f"Unknown built-in shape '{name}'. Choose: {', '.join(MORPH_SHAPES)} or path to .svg")
    return verts


def _sample_svg_contour(svg_path: Path, r: float) -> List[Tuple[float, float]]:
    root = ET.parse(svg_path).getroot()
    pts: List[Tuple[float, float]] = []
    for el in root.iter():
        tag = el.tag.split("}")[-1].lower()
        if tag in ("polygon", "polyline"):
            nums = [float(x) for x in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)", el.attrib.get("points", ""))]
            pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            if len(pts) >= 3:
                break
        elif tag == "path" and el.attrib.get("d"):
            tokens = re.findall(r"[A-Za-z]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", el.attrib["d"])
            cx, cy = 0.0, 0.0
            i = 0
            cmd = ""
            while i < len(tokens):
                if tokens[i].isalpha():
                    cmd = tokens[i]
                    i += 1
                    continue
                if cmd in ("M", "L") and i + 1 < len(tokens):
                    cx, cy = float(tokens[i]), float(tokens[i + 1]); pts.append((cx, cy)); i += 2
                elif cmd in ("m", "l") and i + 1 < len(tokens):
                    cx += float(tokens[i]); cy += float(tokens[i + 1]); pts.append((cx, cy)); i += 2
                elif cmd == "H" and i < len(tokens):
                    cx = float(tokens[i]); pts.append((cx, cy)); i += 1
                elif cmd == "h" and i < len(tokens):
                    cx += float(tokens[i]); pts.append((cx, cy)); i += 1
                elif cmd == "V" and i < len(tokens):
                    cy = float(tokens[i]); pts.append((cx, cy)); i += 1
                elif cmd == "v" and i < len(tokens):
                    cy += float(tokens[i]); pts.append((cx, cy)); i += 1
                elif cmd == "C" and i + 5 < len(tokens):
                    cx, cy = float(tokens[i + 4]), float(tokens[i + 5]); pts.append((cx, cy)); i += 6
                elif cmd == "c" and i + 5 < len(tokens):
                    cx += float(tokens[i + 4]); cy += float(tokens[i + 5]); pts.append((cx, cy)); i += 6
                elif cmd == "Q" and i + 3 < len(tokens):
                    cx, cy = float(tokens[i + 2]), float(tokens[i + 3]); pts.append((cx, cy)); i += 4
                elif cmd == "q" and i + 3 < len(tokens):
                    cx += float(tokens[i + 2]); cy += float(tokens[i + 3]); pts.append((cx, cy)); i += 4
                else:
                    i += 1
            if len(pts) >= 3:
                break
        elif tag == "circle":
            return _sample_builtin_polygon("circle", r)
        elif tag == "rect":
            return _sample_builtin_polygon("square", r)
    if len(pts) < 3:
        raise ValueError(f"Could not extract a closed polygon/path contour from SVG: {svg_path}")
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    mx, my = 0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys))
    span = max(max(xs) - min(xs), max(ys) - min(ys), 1e-4)
    sc = (2.0 * r) / span
    return [((x - mx) * sc, (y - my) * sc) for x, y in pts]


def _resample_closed_polygon(pts: List[Tuple[float, float]], n: int) -> List[Tuple[float, float]]:
    closed = list(pts) + [pts[0]]
    seg_lens = [math.hypot(closed[i + 1][0] - closed[i][0], closed[i + 1][1] - closed[i][1]) for i in range(len(pts))]
    total = sum(seg_lens)
    if total < 1e-6:
        return [pts[0]] * n
    out: List[Tuple[float, float]] = []
    for k in range(n):
        target = (k / float(n)) * total
        acc = 0.0
        for i, sl in enumerate(seg_lens):
            if acc + sl >= target or i == len(seg_lens) - 1:
                frac = (target - acc) / max(1e-6, sl)
                out.append((
                    closed[i][0] + (closed[i + 1][0] - closed[i][0]) * frac,
                    closed[i][1] + (closed[i + 1][1] - closed[i][1]) * frac,
                ))
                break
            acc += sl
    return out


def _align_rings(a: List[Tuple[float, float]], b: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    n = len(a)
    best_cost = float("inf")
    best_ring = b
    for cand in (b, list(reversed(b))):
        for shift in range(n):
            cost = sum((a[i][0] - cand[(i + shift) % n][0]) ** 2 + (a[i][1] - cand[(i + shift) % n][1]) ** 2 for i in range(n))
            if cost < best_cost:
                best_cost = cost
                best_ring = [cand[(i + shift) % n] for i in range(n)]
    return best_ring


def _catmull_handles(ring: List[Tuple[float, float]], tension: float = 0.22) -> List[Tuple[Tuple[float, float], Tuple[float, float]]]:
    n = len(ring)
    out = []
    for i in range(n):
        prev_p = ring[(i - 1) % n]
        next_p = ring[(i + 1) % n]
        tx = (next_p[0] - prev_p[0]) * tension
        ty = (next_p[1] - prev_p[1]) * tension
        out.append(((-tx, -ty), (tx, ty)))
    return out


def build_shape_morph_xml(
    shape_a: str,
    shape_b: str,
    dur_sec: float = 2.0,
    width: int = 1080,
    height: int = 1080,
    radius: float = 240.0,
    knots: int = 16,
    keyflow: str = "silk",
    fill_color: str = "#ffe8c58a",
    layer_id: int = 620,
    pingpong: bool = False,
    out_xml: Optional[Path] = None,
) -> Dict[str, Any]:
    """Generate native AbsentMotion `<shape s=".path">` with animated `<knot>` keyframes morphing Shape A -> Shape B."""
    def load_ring(spec: str) -> List[Tuple[float, float]]:
        p = Path(spec)
        if p.suffix.lower() == ".svg" and p.is_file():
            return _sample_svg_contour(p, radius)
        return _sample_builtin_polygon(spec, radius)

    n_k = max(6, min(64, int(knots)))
    ring_a = _resample_closed_polygon(load_ring(shape_a), n_k)
    ring_b = _align_rings(ring_a, _resample_closed_polygon(load_ring(shape_b), n_k))
    h_a = _catmull_handles(ring_a)
    h_b = _catmull_handles(ring_b)

    kf = compute_keyflow_mirror(*KEYFLOW_PRESETS.get(keyflow.lower(), KEYFLOW_PRESETS["silk"]))
    ease_attr = kf["arriveAttr"]
    total_ms = int(round(dur_sec * 1000))
    loop_attr = ' loop="pingpong"' if pingpong else ""

    lines = [
        f'<shape id="{layer_id}" label="Morph {Path(shape_a).stem}->{Path(shape_b).stem}" startTime="0" endTime="{total_ms}" fillType="color" s=".path">',
        f'  <transform><location value="{width/2:.1f},{height/2:.1f},0.0"/></transform>',
        f'  <fillColor value="{fill_color}"/>',
        '  <path closed="true">',
    ]
    for i in range(n_k):
        ax, ay = ring_a[i]
        bx, by = ring_b[i]
        (ina_x, ina_y), (outa_x, outa_y) = h_a[i]
        (inb_x, inb_y), (outb_x, outb_y) = h_b[i]
        lines.extend([
            "    <knot>",
            f'      <p{loop_attr}><kf t="0.000000" v="{ax:.2f},{ay:.2f}"/><kf t="1.000000" v="{bx:.2f},{by:.2f}" {ease_attr}/></p>',
            f'      <in{loop_attr}><kf t="0.000000" v="{ina_x:.2f},{ina_y:.2f}"/><kf t="1.000000" v="{inb_x:.2f},{inb_y:.2f}" {ease_attr}/></in>',
            f'      <out{loop_attr}><kf t="0.000000" v="{outa_x:.2f},{outa_y:.2f}"/><kf t="1.000000" v="{outb_x:.2f},{outb_y:.2f}" {ease_attr}/></out>',
            "    </knot>",
        ])
    lines.extend(["  </path>", "</shape>"])
    xml = "\n".join(lines)
    if out_xml:
        out_xml.parent.mkdir(parents=True, exist_ok=True)
        out_xml.write_text(xml + "\n", encoding="utf-8")
    return {
        "shapeA": shape_a,
        "shapeB": shape_b,
        "knotCount": n_k,
        "durSec": dur_sec,
        "pingpong": pingpong,
        "xml": xml,
    }


# ---------------------------------------------------------------------------
# 5. SVG Motion Path Follower (`amx path-follow`)
# ---------------------------------------------------------------------------

def _eval_svg_path_points(d_str: str, steps_per_seg: int = 24) -> List[Tuple[float, float]]:
    """Evaluate SVG `<path d="...">` commands (M/L/H/V/C/S/Q/T/Z, absolute & relative) into dense polyline points."""
    import re

    tokens = re.findall(r"[MmLlHhVvCcSsQqTtZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", d_str or "")
    pts: List[Tuple[float, float]] = []
    i = 0
    cmd = ""
    cx, cy = 0.0, 0.0
    sx, sy = 0.0, 0.0
    prev_ctrl: Optional[Tuple[float, float]] = None

    def next_f() -> float:
        nonlocal i
        v = float(tokens[i])
        i += 1
        return v

    while i < len(tokens):
        tk = tokens[i]
        if re.match(r"^[A-Za-z]$", tk):
            cmd = tk
            i += 1
            if cmd in ("Z", "z"):
                pts.append((sx, sy))
                cx, cy = sx, sy
                prev_ctrl = None
                continue
        elif not cmd:
            break

        if cmd in ("M", "m"):
            x, y = next_f(), next_f()
            if cmd == "m":
                x += cx
                y += cy
            cx, cy = x, y
            sx, sy = x, y
            pts.append((cx, cy))
            prev_ctrl = None
            cmd = "L" if cmd == "M" else "l"
        elif cmd in ("L", "l"):
            x, y = next_f(), next_f()
            if cmd == "l":
                x += cx
                y += cy
            for s in range(1, steps_per_seg + 1):
                u = s / steps_per_seg
                pts.append((cx + (x - cx) * u, cy + (y - cy) * u))
            cx, cy = x, y
            prev_ctrl = None
        elif cmd in ("H", "h"):
            x = next_f() + (cx if cmd == "h" else 0.0)
            for s in range(1, steps_per_seg + 1):
                u = s / steps_per_seg
                pts.append((cx + (x - cx) * u, cy))
            cx = x
            prev_ctrl = None
        elif cmd in ("V", "v"):
            y = next_f() + (cy if cmd == "v" else 0.0)
            for s in range(1, steps_per_seg + 1):
                u = s / steps_per_seg
                pts.append((cx, cy + (y - cy) * u))
            cy = y
            prev_ctrl = None
        elif cmd in ("C", "c"):
            x1, y1, x2, y2, x, y = next_f(), next_f(), next_f(), next_f(), next_f(), next_f()
            if cmd == "c":
                x1 += cx; y1 += cy; x2 += cx; y2 += cy; x += cx; y += cy
            for s in range(1, steps_per_seg + 1):
                u = s / steps_per_seg
                mt = 1.0 - u
                px = (mt ** 3) * cx + 3 * (mt ** 2) * u * x1 + 3 * mt * (u ** 2) * x2 + (u ** 3) * x
                py = (mt ** 3) * cy + 3 * (mt ** 2) * u * y1 + 3 * mt * (u ** 2) * y2 + (u ** 3) * y
                pts.append((px, py))
            prev_ctrl = (x2, y2)
            cx, cy = x, y
        elif cmd in ("S", "s"):
            x2, y2, x, y = next_f(), next_f(), next_f(), next_f()
            if cmd == "s":
                x2 += cx; y2 += cy; x += cx; y += cy
            if prev_ctrl is not None:
                x1, y1 = 2 * cx - prev_ctrl[0], 2 * cy - prev_ctrl[1]
            else:
                x1, y1 = cx, cy
            for s in range(1, steps_per_seg + 1):
                u = s / steps_per_seg
                mt = 1.0 - u
                px = (mt ** 3) * cx + 3 * (mt ** 2) * u * x1 + 3 * mt * (u ** 2) * x2 + (u ** 3) * x
                py = (mt ** 3) * cy + 3 * (mt ** 2) * u * y1 + 3 * mt * (u ** 2) * y2 + (u ** 3) * y
                pts.append((px, py))
            prev_ctrl = (x2, y2)
            cx, cy = x, y
        elif cmd in ("Q", "q"):
            x1, y1, x, y = next_f(), next_f(), next_f(), next_f()
            if cmd == "q":
                x1 += cx; y1 += cy; x += cx; y += cy
            for s in range(1, steps_per_seg + 1):
                u = s / steps_per_seg
                mt = 1.0 - u
                px = (mt ** 2) * cx + 2 * mt * u * x1 + (u ** 2) * x
                py = (mt ** 2) * cy + 2 * mt * u * y1 + (u ** 2) * y
                pts.append((px, py))
            prev_ctrl = (x1, y1)
            cx, cy = x, y
        elif cmd in ("T", "t"):
            x, y = next_f(), next_f()
            if cmd == "t":
                x += cx; y += cy
            if prev_ctrl is not None:
                x1, y1 = 2 * cx - prev_ctrl[0], 2 * cy - prev_ctrl[1]
            else:
                x1, y1 = cx, cy
            for s in range(1, steps_per_seg + 1):
                u = s / steps_per_seg
                mt = 1.0 - u
                px = (mt ** 2) * cx + 2 * mt * u * x1 + (u ** 2) * x
                py = (mt ** 2) * cy + 2 * mt * u * y1 + (u ** 2) * y
                pts.append((px, py))
            prev_ctrl = (x1, y1)
            cx, cy = x, y
        else:
            break
    return pts


def build_path_follow_xml(
    svg_or_d: str,
    width: int = 1080,
    height: int = 1080,
    samples: int = 24,
    z_value: float = 0.0,
    auto_orient: bool = True,
    angle_offset: float = 0.0,
    margin_frac: float = 0.12,
    out_xml: Optional[Path] = None,
) -> Dict[str, Any]:
    """Sample an `.svg` file (first `<path d="...">`) or raw SVG `d` string along uniform arc-length
    into AbsentMotion `<location>` (+ optional auto-oriented `<rotation>`) keyframes XML.
    """
    import xml.etree.ElementTree as ET

    d_str = ""
    vb = None
    p = Path(svg_or_d)
    if p.is_file() and p.suffix.lower() == ".svg":
        root = ET.parse(p).getroot()
        vb_raw = root.attrib.get("viewBox", "").strip()
        if vb_raw:
            nums = [float(x) for x in vb_raw.replace(",", " ").split() if x]
            if len(nums) == 4:
                vb = nums
        for el in root.iter():
            if el.tag.endswith("path") and el.attrib.get("d"):
                d_str = el.attrib["d"]
                break
        if not d_str:
            raise ValueError(f"No <path d='...'> found inside {p}")
    else:
        d_str = svg_or_d.strip()

    dense = _eval_svg_path_points(d_str, steps_per_seg=24)
    if len(dense) < 2:
        raise ValueError("SVG path yielded fewer than 2 points.")

    # Map SVG coordinate bounds into canvas with safe margin
    if vb:
        vx, vy, vw, vh = vb
    else:
        xs = [pt[0] for pt in dense]
        ys = [pt[1] for pt in dense]
        vx, vy = min(xs), min(ys)
        vw = max(1e-3, max(xs) - vx)
        vh = max(1e-3, max(ys) - vy)

    usable_w = width * (1.0 - 2.0 * margin_frac)
    usable_h = height * (1.0 - 2.0 * margin_frac)
    scale = min(usable_w / max(1e-3, vw), usable_h / max(1e-3, vh))
    ox = (width - vw * scale) / 2.0
    oy = (height - vh * scale) / 2.0
    mapped = [(ox + (x - vx) * scale, oy + (y - vy) * scale) for x, y in dense]

    # Uniform arc-length resampling
    cum = [0.0]
    for idx in range(1, len(mapped)):
        dx = mapped[idx][0] - mapped[idx - 1][0]
        dy = mapped[idx][1] - mapped[idx - 1][1]
        cum.append(cum[-1] + math.hypot(dx, dy))
    total_len = cum[-1]
    n_s = max(2, min(120, int(samples)))

    sampled: List[Tuple[float, float, float]] = []
    for k in range(n_s):
        t = k / (n_s - 1)
        target_d = t * total_len
        j = 0
        while j < len(cum) - 2 and cum[j + 1] < target_d:
            j += 1
        seg = max(1e-9, cum[j + 1] - cum[j])
        u = max(0.0, min(1.0, (target_d - cum[j]) / seg))
        px = mapped[j][0] + (mapped[j + 1][0] - mapped[j][0]) * u
        py = mapped[j][1] + (mapped[j + 1][1] - mapped[j][1]) * u
        sampled.append((t, px, py))

    # Compute smooth unwrapped tangent angles for auto-orient
    angles: List[float] = []
    prev_ang: Optional[float] = None
    for idx in range(len(sampled)):
        i0 = max(0, idx - 1)
        i1 = min(len(sampled) - 1, idx + 1)
        dx = sampled[i1][1] - sampled[i0][1]
        dy = sampled[i1][2] - sampled[i0][2]
        ang = math.degrees(math.atan2(dy, dx)) + angle_offset
        if prev_ang is not None:
            while ang - prev_ang > 180.0:
                ang -= 360.0
            while ang - prev_ang < -180.0:
                ang += 360.0
        prev_ang = ang
        angles.append(ang)

    loc_lines = ["<location>"]
    for t, px, py in sampled:
        loc_lines.append(f'  <kf t="{t:.5f}" v="{px:.2f},{py:.2f},{z_value:.2f}"/>')
    loc_lines.append("</location>")

    xml_parts = ["\n".join(loc_lines)]
    if auto_orient:
        rot_lines = ["<rotation>"]
        for (t, _, _), ang in zip(sampled, angles):
            rot_lines.append(f'  <kf t="{t:.5f}" v="{ang:.2f}"/>')
        rot_lines.append("</rotation>")
        xml_parts.append("\n".join(rot_lines))

    xml = "\n".join(xml_parts)
    if out_xml:
        out_xml.parent.mkdir(parents=True, exist_ok=True)
        out_xml.write_text(xml + "\n", encoding="utf-8")

    return {
        "source": svg_or_d,
        "samples": n_s,
        "arcLengthPx": round(total_len, 2),
        "autoOrient": auto_orient,
        "xml": xml,
    }
