from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional

from .effects_db import find_upstream_dir

KEYFLOW_PRESETS: Dict[str, List[float]] = {
    # --- Core Velocity & AM Graph Curves (11) ---
    "silk": [0.69, 0.0, 1.0, 0.42],
    "whip": [0.90, 0.0, 1.0, 0.0],
    "ballad": [0.68, 0.0, 1.0, 0.30],
    "smooth": [0.68, 0.0, 1.0, 0.49],
    "ripple": [0.51, 0.0, 1.0, 0.69],
    "punch": [0.71, 0.0, 1.0, 0.51],
    "snap": [0.82, 0.0, 1.0, 1.0],
    "sharp": [0.87, 0.0, 1.0, 1.0],
    "streak": [0.42, 0.0, 1.0, 0.0],
    "elastic": [0.60, -0.18, 1.0, 0.35],
    "velocity": [0.49, 0.0, 0.99, 0.48],
    # --- 3D Camera, Z-Dolly, Orbit, Overshoot & 3D Flip Curves (13) ---
    "3d-dolly-in": [0.85, 0.0, 0.15, 1.0],
    "3d-dolly-out": [0.76, 0.0, 0.24, 1.0],
    "3d-crash-zoom": [0.92, 0.0, 0.12, 1.0],
    "3d-whip-pan": [0.88, 0.0, 0.10, 1.0],
    "3d-orbit-smooth": [0.37, 0.0, 0.63, 1.0],
    "3d-overshoot-drop": [0.0, 1.33, 0.58, 1.0],
    "3d-overshoot-punch": [1.0, -0.31, 0.0, 1.37],
    "3d-overshoot-soft": [0.34, 1.56, 0.64, 1.0],
    "3d-tilt-snap": [0.83, 0.0, 0.17, 1.0],
    "3d-swoop": [0.65, 0.0, 0.35, 1.0],
    "3d-pullback": [0.22, 1.0, 0.36, 1.0],
    "3d-flip-snap": [0.77, 0.0, 0.18, 1.0],
    "3d-heavy-settle": [0.16, 1.0, 0.30, 1.0],
    # --- Keyflow Android Human 3D Typography & Overshoot Curves (4) ---
    "kf-overshoot": [0.0, 0.0, 0.0, 1.40],
    "kf-snap-pop": [0.0, 0.0, 0.0, 1.71],
    "kf-whip": [0.40, 0.0, 0.60, 1.0],
    "kf-card-flip": [0.50, 0.0, 0.50, 1.0],
    # --- Complete Easings.net Standard Library (24) ---
    "ease-in-sine": [0.12, 0.0, 0.39, 0.0],
    "ease-out-sine": [0.61, 1.0, 0.88, 1.0],
    "ease-in-out-sine": [0.37, 0.0, 0.63, 1.0],
    "ease-in-quad": [0.11, 0.0, 0.50, 0.0],
    "ease-out-quad": [0.50, 1.0, 0.89, 1.0],
    "ease-in-out-quad": [0.45, 0.0, 0.55, 1.0],
    "ease-in-cubic": [0.32, 0.0, 0.67, 0.0],
    "ease-out-cubic": [0.33, 1.0, 0.68, 1.0],
    "ease-in-out-cubic": [0.65, 0.0, 0.35, 1.0],
    "ease-in-quart": [0.50, 0.0, 0.75, 0.0],
    "ease-out-quart": [0.25, 1.0, 0.50, 1.0],
    "ease-in-out-quart": [0.76, 0.0, 0.24, 1.0],
    "ease-in-quint": [0.64, 0.0, 0.78, 0.0],
    "ease-out-quint": [0.22, 1.0, 0.36, 1.0],
    "ease-in-out-quint": [0.83, 0.0, 0.17, 1.0],
    "ease-in-expo": [0.70, 0.0, 0.84, 0.0],
    "ease-out-expo": [0.16, 1.0, 0.30, 1.0],
    "ease-in-out-expo": [0.87, 0.0, 0.13, 1.0],
    "ease-in-circ": [0.55, 0.0, 1.0, 0.45],
    "ease-out-circ": [0.0, 0.55, 0.45, 1.0],
    "ease-in-out-circ": [0.85, 0.0, 0.15, 1.0],
    "ease-in-back": [0.36, 0.0, 0.66, -0.56],
    "ease-out-back": [0.34, 1.56, 0.64, 1.0],
    "ease-in-out-back": [0.68, -0.60, 0.32, 1.60],
}

KEYFLOW_SPECIAL_CURVES: Dict[str, Dict[str, str]] = {
    "3d-flip-elastic": {
        "arriveAttr": 'e="elastic 0.48 1.0 0.0 1.0"',
        "departAttr": 'e="reverse elastic 0.48 1.0 0.0 0.50"',
        "note": "Springy 3D card turn (absent.flip rotY/axis) with elastic settle and reverse-elastic pullback",
    },
    "3d-card-bounce": {
        "arriveAttr": 'e="bounce 0.55"',
        "departAttr": 'e="reverse bounce 0.55"',
        "note": "Decaying floor bounce for 3D drop-in cards or kinetic headlines",
    },
    "3d-step-elastic": {
        "arriveAttr": 'e="elasticStep 4 0.35"',
        "departAttr": 'e="reverse elasticStep 4 0.35"',
        "note": "Stepped 4-beat elastic stair motion",
    },
}


def resolve_keyflow_preset(name: str) -> Optional[str]:
    """Normalize camelCase (e.g. easeOutBack) or snake_case preset names to KEYFLOW_PRESETS keys."""
    raw = name.strip()
    if not raw:
        return None
    low = raw.lower().replace("_", "-")
    if low in KEYFLOW_PRESETS:
        return low
    # Convert camelCase like easeInOutExpo -> ease-in-out-expo
    import re
    kebab = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", raw).lower().replace("_", "-")
    if kebab in KEYFLOW_PRESETS:
        return kebab
    return None


def keyflow_group_of(name: str) -> str:
    if name.startswith(("3d-", "kf-")):
        return "3d"
    if name.startswith("ease-"):
        return "easings"
    return "velocity"


def compute_keyflow_mirror(x1: float, y1: float, x2: float, y2: float) -> Dict[str, Any]:
    dep = [round(x1, 4), round(y1, 4), round(x2, 4), round(y2, 4)]
    arr = [round(1.0 - x2, 4), round(1.0 - y2, 4), round(1.0 - x1, 4), round(1.0 - y1, 4)]
    return {
        "depart": dep,
        "arrive": arr,
        "departAttr": f'e="cubicBezier {dep[0]} {dep[1]} {dep[2]} {dep[3]}"',
        "arriveAttr": f'e="cubicBezier {arr[0]} {arr[1]} {arr[2]} {arr[3]}"',
        "css": f"cubic-bezier({dep[0]}, {dep[1]}, {dep[2]}, {dep[3]})",
        "aeFlow": f"{dep[0]},{dep[1]},{dep[2]},{dep[3]}",
        "aeInfluence": {
            "outInfluencePct": round(max(0.1, min(100.0, dep[0] * 100.0)), 1),
            "inInfluencePct": round(max(0.1, min(100.0, (1.0 - dep[2]) * 100.0)), 1),
        },
    }


def export_ae_flow_graphs(group: str = "") -> List[Dict[str, str]]:
    """Export Keyflow presets in After Effects Flow / Bezier_Curve_Editor `graphs.json` format."""
    grp_labels = {"velocity": "Velocity / AM", "3d": "3D Camera & Flip", "easings": "Easings.net"}
    g_filter = group.strip().lower()
    out: List[Dict[str, str]] = []
    for name, (x1, y1, x2, y2) in KEYFLOW_PRESETS.items():
        grp = keyflow_group_of(name)
        if g_filter and g_filter != "all" and grp != g_filter:
            continue
        out.append({
            "label": name,
            "value": name.replace("-", "_"),
            "tooltip": f"{grp_labels[grp]}: {name} ({x1}, {y1}, {x2}, {y2})",
            "bezier": f"{x1},{y1},{x2},{y2}",
            "group": grp_labels[grp],
        })
    return out


def load_shapes(query: str = "", upstream: Optional[Path] = None) -> List[Dict[str, Any]]:
    up = upstream or find_upstream_dir()
    sf = up / "shared" / "assets" / "shapes.xml"
    if not sf.is_file():
        raise FileNotFoundError(f"shapes.xml not found at {sf}")
    root = ET.parse(sf).getroot()
    q = query.strip().lower()
    out: List[Dict[str, Any]] = []
    for sh in root.findall("shape"):
        name = sh.attrib.get("name", "")
        sid = sh.attrib.get("s", "")
        hay = f"{name} {sid}".lower()
        if q and q not in hay:
            continue
        xml_str = ET.tostring(sh, encoding="unicode").strip()
        props = [p.attrib.get("name", "") for p in sh.findall("property")]
        out.append({"name": name, "s": sid, "properties": props, "xml": xml_str})
    return out


def load_effect_packs(query: str = "", upstream: Optional[Path] = None) -> List[Dict[str, Any]]:
    up = upstream or find_upstream_dir()
    pf = up / "shared" / "assets" / "effect-packs.json"
    if not pf.is_file():
        raise FileNotFoundError(f"effect-packs.json not found at {pf}")
    data = json.loads(pf.read_text(encoding="utf-8"))
    items = data.get("items", []) if isinstance(data, dict) else []
    q = query.strip().lower()
    out: List[Dict[str, Any]] = []
    for it in items:
        contents = it.get("contents", [])
        matching_fx = [
            {"id": c.get("id"), "name": c.get("name")}
            for c in contents
            if not q or q in f"{c.get('id','')} {c.get('name','')}".lower()
        ]
        pack_match = not q or q in f"{it.get('name','')} {it.get('title','')} {it.get('description','')} {' '.join(it.get('tags',[]))}".lower()
        if not pack_match and not matching_fx:
            continue
        out.append(
            {
                "name": it.get("name"),
                "title": it.get("title"),
                "creator": it.get("creator"),
                "tags": it.get("tags", []),
                "description": it.get("description", ""),
                "effectCount": len(contents),
                "matchingEffects": matching_fx[:25],
            }
        )
    return out


def list_builtin_fonts(query: str = "", upstream: Optional[Path] = None) -> List[Dict[str, str]]:
    up = upstream or find_upstream_dir()
    fdir = up / "shared" / "assets" / "fonts"
    if not fdir.is_dir():
        return []
    q = query.strip().lower()
    out: List[Dict[str, str]] = []
    for fp in sorted(fdir.rglob("*")):
        if fp.suffix.lower() not in (".ttf", ".otf"):
            continue
        rel = str(fp.relative_to(fdir))
        if q and q not in rel.lower():
            continue
        out.append({"name": fp.stem, "relative": rel, "path": str(fp.resolve())})
    return out


SCHEMAS: Dict[str, Dict[str, Any]] = {
    "scene": {
        "title": "Root <scene>, <bookmark> Beats & <media>",
        "summary": "Root canvas, FPS, duration, 3D depth sorting, and native beat bookmarks.",
        "xml": """<scene title="My Project" width="1080" height="1080" fps="30" totalTime="10000" bgcolor="#ff000000" depthOrder="true">
  <bookmark t="500"/>
  <bookmark t="1000"/>
  <media uri="photo.jpg" orientation="0"/>
  <!-- layers go here -->
</scene>""",
    },
    "objects": {
        "title": "All 8 Supported Layer Object Tags (ParseLayer)",
        "summary": "Every layer tag accepted natively by AbsentMotion's C++ parser.",
        "tags": [
            {"tag": "<shape>", "use": "Vector primitives (s='.rect'|'.circle'|'.roundrect'|'.arc'|...) OR image/video media (fillType='media' fillImage='...' / fillVideo='...')"},
            {"tag": "<text>", "use": "Typography with SkParagraph, custom _fontPath/_fontFamily, stroke, shadow & text animators"},
            {"tag": "<nullobj>", "use": "Invisible parent rig controller (camera null chains, global sway, decoupled shake)"},
            {"tag": "<camera>", "use": "3D perspective/orthographic camera with FOV, depth-of-field focus blur & 3D fog"},
            {"tag": "<embedScene>", "use": "Nested precomp/group with inner <scene>, speed/frame retiming & group masking"},
            {"tag": "<drawing>", "use": "Freehand vector brush strokes"},
            {"tag": "<model>", "use": "3D mesh (.glb/.obj) with materials, skin pose & live bone dynamics"},
            {"tag": "<light>", "use": "3D scene lights (type='point'|'directional'|'ambient')"},
        ],
    },
    "camera": {
        "title": "3D <camera> & Parent-Null Dolly Rig",
        "summary": "Real 3D camera parsed by ParseCamera(). Attach parent='<null_id>' to chain multiple Null rigs.",
        "xml": """<!-- 1. Parent Null controls 3D dolly (z) and pan (x,y) -->
<nullobj id="200" label="Cam Null" startTime="0" endTime="5000">
  <transform>
    <location>
      <kf t="0.0" v="540.0,540.0,0.0"/>
      <kf t="0.5" v="540.0,540.0,-650.0" e="cubicBezier 0.0 0.51 0.32 1.0"/>
      <kf t="1.0" v="540.0,540.0,300.0" e="cubicBezier 0.68 0.0 1.0 0.49"/>
    </location>
    <rotation>
      <kf t="0.0" v="0.0"/>
      <kf t="1.0" v="-18.0" e="cubicBezier 0.0 0.51 0.32 1.0"/>
    </rotation>
  </transform>
</nullobj>

<!-- 2. Active 3D Camera attached to Null 200 -->
<camera id="201" parent="200" label="Camera 1" startTime="0" endTime="5000" type="perspective">
  <fov value="45.0"/>
  <focus-blur enabled="true">
    <strength value="0.25"/>
    <depth-of-field value="300.0"/>
    <distance value="1200.0"/>
  </focus-blur>
  <fog enabled="false">
    <color value="#ff101018"/>
    <near-z value="500.0"/>
    <far-z value="3500.0"/>
  </fog>
  <transform>
    <location value="0.0,0.0,-1250.0"/>
  </transform>
</camera>""",
    },
    "null": {
        "title": "Parent-Child <nullobj> Hierarchies",
        "summary": "Separate global sway, camera/zoom motion, and local clip effects cleanly via parent='<id>'.",
        "xml": """<!-- Master sway Null -->
<nullobj id="10" label="Master Sway" startTime="0" endTime="10000">
  <effect id="absent.swing">
    <property name="freq" type="float" value="1.25"/>
    <property name="angle1" type="angle" value="-1.2"/>
    <property name="angle2" type="angle" value="1.2"/>
  </effect>
</nullobj>

<!-- Per-clip Motion Null parented to Master Sway -->
<nullobj id="11" parent="10" label="Clip 1 Zoom Null" startTime="0" endTime="1000">
  <transform>
    <scale>
      <kf t="0.0" v="1.45,1.45"/>
      <kf t="0.5" v="1.0,1.0" e="cubicBezier 0.0 0.51 0.32 1.0"/>
      <kf t="1.0" v="0.82,0.82" e="cubicBezier 0.68 0.0 1.0 0.49"/>
    </scale>
  </transform>
</nullobj>

<!-- Media layer parented to Clip 1 Null (relative location 0,0,0 = parent center) -->
<shape id="12" parent="11" label="Clip 1" startTime="0" endTime="1000" fillType="media" fillImage="shot1.jpg" mediaFillMode="fill" s=".rect">
  <transform><location value="0.0,0.0,0.0"/></transform>
  <property name="size" type="vec2" value="540.0,540.0"/>
  <effect id="absent.tiles"><property name="mirror" type="switch" value="true"/></effect>
  <effect id="absent.motionblur"/>
</shape>""",
    },
    "keyflow": {
        "title": "All 7 Easing Types & 180° Mirrored Keyflow (easing.cpp)",
        "summary": "Keyframe attribute `e=\"...\"` supports 7 curve types + optional `reverse` prefix. Keyframe `t` is normalized 0.0..1.0 across layer duration.",
        "easingTypes": [
            "cubicBezier x1 y1 x2 y2  (e.g. depart='cubicBezier 0.68 0.0 1.0 0.49' <-> arrive='cubicBezier 0.0 0.51 0.32 1.0')",
            "elastic amplitude period ...  (spring overshoot curve)",
            "bounce bounciness ...  (floor bounce curve)",
            "cyclic cycles ...  (periodic wave)",
            "random seed ...  (procedural stepped random)",
            "step count ...  (hold/quantized steps)",
            "elasticStep count magnitude ...  (stepped elastic stairs)",
            "Prefix `reverse ` flips any curve (e.g. `reverse bounce ...`)",
            "Runtime Keyframe Loop attributes on any channel/property: `loop=\"repeat\"` or `loop=\"pingpong\"` with optional `loopPause=\"0.1\"`",
        ],
        "xml": """<scale loop="pingpong" loopPause="0.05">
  <!-- Clip B arrive mirrors Clip A depart (1-x2, 1-y2, 1-x1, 1-y1); e goes on destination kf[i+1] -->
  <kf t="0.0" v="1.6,1.6"/>
  <kf t="0.5" v="1.0,1.0" e="cubicBezier 0.0 0.51 0.32 1.0"/>
  <kf t="1.0" v="1.5,1.5" e="cubicBezier 0.68 0.0 1.0 0.49"/>
</scale>""",
    },
    "transform": {
        "title": "All 7 <transform> Channels",
        "summary": "Every channel accepts either static `value=\"...\"` or animated `<kf t=\"0..1\" v=\"...\" e=\"...\"/>`.",
        "xml": """<transform>
  <location value="540.0,540.0,0.0"/>   <!-- x, y, z -->
  <pivot value="0.0,0.0,0.0"/>          <!-- anchor offset x, y, z -->
  <scale value="1.0,1.0"/>              <!-- scaleX, scaleY -->
  <rotation value="0.0"/>               <!-- Z rotation degrees -->
  <tilt value="0.0,0.0"/>               <!-- 3D pitchX, yawY degrees -->
  <skew value="0.0,0.0"/>               <!-- shear X, Y -->
  <opacity value="1.0"/>                <!-- 0.0..1.0 -->
</transform>""",
    },
    "blend": {
        "title": "Blending Modes & Masking (styles.cpp)",
        "summary": "Set `blending=\"...\"` on any layer. Use `mask`, `exclude`, or `clipping-mask` inside `<embedScene>` groups.",
        "modes": [
            "normal", "darken", "multiply", "color-burn", "linear-burn",
            "lighten", "screen", "color-dodge", "linear-dodge",
            "overlay", "soft-overlay", "hard-light", "difference", "exclusion",
            "hue", "saturation", "color", "luminosity",
            "mask (SkBlendMode::kDstIn)", "exclude (SkBlendMode::kDstOut)", "clipping-mask (SkBlendMode::kSrcATop)",
        ],
        "xml": """<shape id="50" label="Glow Overlay" startTime="0" endTime="3000" blending="linear-dodge" fillType="media" fillImage="ripple.png" s=".rect">
  <transform><location value="540.0,540.0,0.0"/><opacity value="0.8"/></transform>
  <property name="size" type="vec2" value="540.0,540.0"/>
</shape>""",
    },
    "text": {
        "title": "<text> Layer, Custom TTF Fonts & Outlines (text.cpp)",
        "summary": "Use `_fontPath` for direct .ttf/.otf files or `_fontFamily` for FontConfig system fonts. Add `<path-stroke>` for crisp outlines.",
        "xml": """<text id="300" label="Title" startTime="0" endTime="3000" fillType="color" size="24.0" align="center" wrapWidth="920"
      _fontPath="/path/to/font.ttf" _fontFamily="UnifrakturMaguntia" _fontItalic="false">
  <transform><location value="540.0,540.0,0.0"/></transform>
  <fillColor value="#ffffffff"/>
  <path-stroke enabled="true" direction="outside" end-size="1.0">
    <color value="#ff0a0a0a"/>
    <size value="10.0"/>
  </path-stroke>
  <content>YOUR TEXT HERE</content>
</text>""",
    },
    "valuelink": {
        "title": "<valueLink> Property Expressions (scene.cpp)",
        "summary": "Link any transform or effect property to another layer's animated channel with multiply, add & time delay.",
        "xml": """<scale>
  <valueLink layer="11" component="0" sourceComponent="0" kind="transform" property="scale" multiply="1.0" add="0.0" delay="0.05" fallback="1.0"/>
  <valueLink layer="11" component="1" sourceComponent="1" kind="transform" property="scale" multiply="1.0" add="0.0" delay="0.05" fallback="1.0"/>
</scale>""",
    },
    "precomp": {
        "title": "Nested <embedScene> Precomp & Speed/Frame Remapping",
        "summary": "Group multiple layers, apply masks, or drive speed-ramping via `speed`, `<speedMap>`, or `<frame>`.",
        "xml": """<embedScene id="400" label="Group 1" startTime="0" endTime="4000" speed="1.0" inTime="0">
  <transform><location value="540.0,540.0,0.0"/></transform>
  <scene width="1080" height="1080" fps="30" totalTime="4000">
    <!-- inner child layers -->
  </scene>
</embedScene>""",
    },
    "model3d": {
        "title": "3D <model>, <light> & threeD Layers",
        "summary": "Load .glb/.obj 3D meshes with textures, tints, bone dynamics, and 3D lights.",
        "xml": """<light id="500" label="Key Light" type="directional" startTime="0" endTime="5000">
  <transform><location value="800.0,200.0,-900.0"/></transform>
</light>
<model id="501" label="3D Mesh" src="character.glb" pose="skin" startTime="0" endTime="5000">
  <material index="0" picture="albedo.png" tint="#ffffffff"/>
  <transform><location value="540.0,540.0,0.0"/><scale value="1.0,1.0"/></transform>
</model>""",
    },
    "style": {
        "title": "Vector <path>, <path-stroke>, <edge> & <gradient>",
        "summary": "Custom SVG path geometry, animated strokes, borders/shadows, and gradients.",
        "xml": """<shape id="600" label="Custom Vector" startTime="0" endTime="3000" fillType="color" s=".path">
  <transform><location value="540.0,540.0,0.0"/></transform>
  <fillColor value="#ffe8c58a"/>
  <path d="M -200 0 L 0 -200 L 200 0 L 0 200 Z"/>
  <path-stroke direction="centered">
    <color value="#ffffffff"/>
    <size value="8.0"/>
  </path-stroke>
</shape>""",
    },
    "sprite": {
        "title": "2D Sprite Sheet Controller (`absent.spritecontroller`)",
        "summary": "Attach `<effect id=\"absent.spritecontroller\">` with `<spriteState>` / `<spriteFrame>` crops and keyframe `spriteState` (or auto-drive from layer movement).",
        "xml": """<shape id="700" label="Character Sprite" startTime="0" endTime="5000" fillType="media" fillImage="sheet.png" s=".rect">
  <transform><location value="540.0,540.0,0.0"/></transform>
  <property name="size" type="vec2" value="180.0,180.0"/>
  <property name="spriteState" type="float" value="0"/>
  <effect id="absent.spritecontroller">
    <spriteState id="idle" name="Idle" trigger="idle" fps="8.00" loop="true" flipX="false">
      <spriteFrame uri="sheet.png" crop="0.0,0.0,0.25,0.5"/>
      <spriteFrame uri="sheet.png" crop="0.25,0.0,0.5,0.5"/>
    </spriteState>
  </effect>
</shape>""",
    },
    "puppet": {
        "title": "Puppet Pin Deformation (`Puppet.kt` / `warp.cpp`)",
        "summary": "Deform images/shapes using up to 32 puppet pins (`rest1`/`pin1`, `pinMode1` 0=free/1=rotate-scale/2=starch, `falloff`, and optional procedural `sway`).",
        "xml": """<effect id="absent.puppet">
  <property name="falloff" type="float" value="1.0"/>
  <property name="rest1" type="vec2" value="0.0,-180.0"/>
  <property name="pin1" type="vec2">
    <kf t="0.0" v="0.0,-180.0"/>
    <kf t="0.5" v="65.0,-170.0" e="cubicBezier 0.42 0.0 0.58 1.0"/>
    <kf t="1.0" v="0.0,-180.0" e="cubicBezier 0.42 0.0 0.58 1.0"/>
  </property>
  <property name="rest2" type="vec2" value="0.0,180.0"/>
  <property name="pin2" type="vec2" value="0.0,180.0"/>
  <property name="pinMode2" type="float" value="2"/>
</effect>""",
    },
}
