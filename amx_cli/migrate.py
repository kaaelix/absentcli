from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .effects_db import load_all_effects, load_foreign_rules


def _convert_scalar(raw: str, prule: Dict[str, Any]) -> str:
    s = str(raw).strip()
    if "values" in prule and isinstance(prule["values"], dict):
        if s in prule["values"]:
            return str(prule["values"][s])
        # try integer string match (e.g. "0.000000" -> "0")
        try:
            ikey = str(int(round(float(s))))
            if ikey in prule["values"]:
                return str(prule["values"][ikey])
        except ValueError:
            pass

    if "texts" in prule and isinstance(prule["texts"], dict):
        if s in prule["texts"]:
            return str(prule["texts"][s])

    # Vector values (e.g. point "x,y")
    if "," in s:
        parts = [p.strip() for p in s.split(",")]
        scale = prule.get("scale")
        offset = prule.get("offset")
        signs = prule.get("signs")
        out_parts: List[str] = []
        for idx, p in enumerate(parts):
            try:
                v = float(p)
            except ValueError:
                out_parts.append(p)
                continue
            if isinstance(scale, list) and idx < len(scale):
                v *= float(scale[idx])
            elif isinstance(scale, (int, float)):
                v *= float(scale)
            if isinstance(signs, list) and idx < len(signs):
                v *= float(signs[idx])
            if isinstance(offset, list) and idx < len(offset):
                v += float(offset[idx])
            elif isinstance(offset, (int, float)):
                v += float(offset)
            out_parts.append(f"{v:.6f}")
        return ",".join(out_parts)

    if s.lower() in ("true", "false"):
        return s.lower()
    if s.startswith("#"):
        return s

    try:
        v = float(s)
    except ValueError:
        return s

    if "pre" in prule and isinstance(prule["pre"], (int, float)):
        v += float(prule["pre"])
    if "power" in prule and isinstance(prule["power"], (int, float)):
        pw = float(prule["power"])
        v = math.copysign(abs(v) ** pw, v) if v != 0 else 0.0
    if "scale" in prule and isinstance(prule["scale"], (int, float)):
        v *= float(prule["scale"])
    if "offset" in prule and isinstance(prule["offset"], (int, float)):
        v += float(prule["offset"])
    if "wrap" in prule and isinstance(prule["wrap"], (int, float)) and float(prule["wrap"]) > 0:
        w = float(prule["wrap"])
        v = ((v % w) + w) % w
    if "min" in prule and isinstance(prule["min"], (int, float)):
        v = max(float(prule["min"]), v)
    if "max" in prule and isinstance(prule["max"], (int, float)):
        v = min(float(prule["max"]), v)
    return f"{v:.6f}"


def _format_set_val(v: Any) -> Tuple[str, str]:
    if isinstance(v, bool):
        return "bool", ("true" if v else "false")
    if isinstance(v, (int, float)):
        return "float", f"{float(v):.6f}"
    if isinstance(v, list):
        return "vec2", ",".join(f"{float(x):.6f}" for x in v)
    return "string", str(v)


def needs_migration(xml_path: Path) -> bool:
    txt = xml_path.read_text(encoding="utf-8", errors="ignore")
    return "com.alightcreative." in txt


def migrate_xml_file(
    in_path: Path,
    out_path: Path,
    upstream: Optional[Path] = None,
) -> Dict[str, Any]:
    """Migrate Alight Motion XML to AbsentMotion native XML using official foreign.json rules."""
    rules = load_foreign_rules(upstream)
    known = load_all_effects(upstream)
    tree = ET.parse(in_path)
    root = tree.getroot()

    converted = 0
    unmapped: List[str] = []
    texts_normalized = 0

    for el in root.iter():
        if el.tag == "text":
            if el.attrib.get("font") and not el.attrib.get("_fontFamily"):
                fam = el.attrib["font"]
                if not fam.startswith("imported?"):
                    el.attrib["_fontFamily"] = fam
                    texts_normalized += 1

        if el.tag != "effect":
            continue
        raw_id = el.attrib.get("id", "")
        if not raw_id.startswith("com.alightcreative."):
            continue

        rule = rules.get(raw_id)
        if not rule:
            # Fallback: strip prefix and check if direct absent effect exists
            short = raw_id.replace("com.alightcreative.effects.", "").replace("com.alightcreative.", "").lower()
            if short in known:
                el.attrib["id"] = f"absent.{short}"
                converted += 1
            else:
                unmapped.append(raw_id)
            continue

        target_key = str(rule.get("to", ""))
        el.attrib["id"] = f"absent.{target_key}" if target_key and not target_key.startswith("absent.") else target_key
        converted += 1

        param_rules: Dict[str, Any] = rule.get("params", {}) or {}
        existing_target_names = set()
        to_remove = []

        for prop in list(el.findall("property")):
            pname = prop.attrib.get("name", "")
            prule = param_rules.get(pname)
            if not isinstance(prule, dict):
                existing_target_names.add(pname)
                continue
            if prule.get("ignore"):
                to_remove.append(prop)
                continue
            new_name = str(prule.get("to") or pname)
            prop.attrib["name"] = new_name
            existing_target_names.add(new_name)

            if "value" in prop.attrib:
                prop.attrib["value"] = _convert_scalar(prop.attrib["value"], prule)
            for kf in prop.findall("kf"):
                if "v" in kf.attrib:
                    kf.attrib["v"] = _convert_scalar(kf.attrib["v"], prule)

        for rem in to_remove:
            el.remove(rem)

        # Apply rule `set` defaults when not already set by XML
        for sk, sv in (rule.get("set") or {}).items():
            if sk not in existing_target_names:
                ptype, sval = _format_set_val(sv)
                ET.SubElement(el, "property", {"name": str(sk), "type": ptype, "value": sval})
                existing_target_names.add(sk)

        # Apply `absent` default values when a mapped property was omitted
        for _orig, prule in param_rules.items():
            if isinstance(prule, dict) and "absent" in prule:
                tname = str(prule.get("to") or _orig)
                if tname not in existing_target_names:
                    ET.SubElement(el, "property", {"name": tname, "type": "float", "value": str(prule["absent"])})
                    existing_target_names.add(tname)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(out_path, encoding="utf-8", xml_declaration=True)
    return {
        "input": str(in_path),
        "output": str(out_path),
        "effectsConverted": converted,
        "textsNormalized": texts_normalized,
        "unmappedEffects": sorted(set(unmapped)),
    }


# ---------------------------------------------------------------------------
# Reverse Exporter: AbsentMotion XML (`absent.*`) -> Alight Motion Official XML (`com.alightcreative.*`)
# ---------------------------------------------------------------------------

_AM_PROP_TYPE_MAP = {
    "switch": "bool",
    "choice": "int",
    "point": "vec2",
    "angle": "float",
    "bool": "bool",
    "int": "int",
    "float": "float",
    "vec2": "vec2",
    "color": "color",
    "string": "string",
}

_AM_STRIP_SCENE_ATTRS = ("am", "amplatform", "depthOrder", "alightImport", "alightPivots")
_AM_STRIP_LAYER_ATTRS = ("_fontPath", "_fontFamily", "_fontIndex", "threeD", "mixPieces", "blendSource")


def _am_version_rank(am_id: str) -> Tuple[int, int, str]:
    """Prefer newest official `com.alightcreative.effects.*` version (e.g. motionblur4 > motionblur3 > motionblur)."""
    import re
    is_fx = 1 if am_id.startswith("com.alightcreative.effects.") else (0 if am_id.startswith("com.alightcreative.") else -1)
    m = re.search(r"(\d+)$", am_id)
    ver = int(m.group(1)) if m else 1
    # Avoid obsolete aliases like lensblurobs or perlindisplace when cleaner matches exist
    penalty = -10 if ("obs" in am_id or "perlin" in am_id) else 0
    return (is_fx + penalty, ver, am_id)


def _build_reverse_foreign_map(rules: Dict[str, Any]) -> Dict[str, Tuple[str, Dict[str, Any]]]:
    """Invert foreign.json (330 rules) -> map absent short key (e.g. 'exposure') to best official AM ID + rule."""
    grouped: Dict[str, List[Tuple[str, Dict[str, Any]]]] = {}
    for am_id, spec in rules.items():
        if not am_id.startswith("com.alightcreative.") or not isinstance(spec, dict):
            continue
        to_key = str(spec.get("to", "")).strip()
        if not to_key:
            continue
        short = to_key[7:] if to_key.startswith("absent.") else to_key
        grouped.setdefault(short, []).append((am_id, spec))

    best: Dict[str, Tuple[str, Dict[str, Any]]] = {}
    for short, items in grouped.items():
        items.sort(key=lambda pair: _am_version_rank(pair[0]), reverse=True)
        best[short] = items[0]
    return best


def _invert_scalar(raw: str, prule: Dict[str, Any]) -> str:
    """Invert forward `_convert_scalar` transform: y = (((x + pre)^power) * scale + offset) -> solve for x."""
    s = str(raw).strip()

    if "values" in prule and isinstance(prule["values"], dict):
        inv_vals = {str(v): str(k) for k, v in prule["values"].items()}
        if s in inv_vals:
            return inv_vals[s]
        try:
            ikey = str(int(round(float(s))))
            if ikey in inv_vals:
                return inv_vals[ikey]
        except ValueError:
            pass

    if "texts" in prule and isinstance(prule["texts"], dict):
        inv_texts = {str(v): str(k) for k, v in prule["texts"].items()}
        if s in inv_texts:
            return inv_texts[s]

    if "," in s:
        parts = [p.strip() for p in s.split(",")]
        scale = prule.get("scale")
        offset = prule.get("offset")
        signs = prule.get("signs")
        out_parts: List[str] = []
        for idx, p in enumerate(parts):
            try:
                v = float(p)
            except ValueError:
                out_parts.append(p)
                continue
            if isinstance(offset, list) and idx < len(offset):
                v -= float(offset[idx])
            elif isinstance(offset, (int, float)):
                v -= float(offset)
            if isinstance(signs, list) and idx < len(signs) and float(signs[idx]) != 0.0:
                v /= float(signs[idx])
            if isinstance(scale, list) and idx < len(scale) and float(scale[idx]) != 0.0:
                v /= float(scale[idx])
            elif isinstance(scale, (int, float)) and float(scale) != 0.0:
                v /= float(scale)
            out_parts.append(f"{v:.6f}")
        return ",".join(out_parts)

    if s.lower() in ("true", "false"):
        return s.lower()
    if s.startswith("#"):
        return s

    try:
        v = float(s)
    except ValueError:
        return s

    if "offset" in prule and isinstance(prule["offset"], (int, float)):
        v -= float(prule["offset"])
    if "scale" in prule and isinstance(prule["scale"], (int, float)) and float(prule["scale"]) != 0.0:
        v /= float(prule["scale"])
    if "power" in prule and isinstance(prule["power"], (int, float)) and float(prule["power"]) != 0.0:
        inv_pw = 1.0 / float(prule["power"])
        v = math.copysign(abs(v) ** inv_pw, v) if v != 0 else 0.0
    if "pre" in prule and isinstance(prule["pre"], (int, float)):
        v -= float(prule["pre"])
    return f"{v:.6f}"


# Official Alight Motion fallback lowering for AbsentMotion-only effects so `export-am` / `pack-project --target alightmotion`
# preserves visual intent with valid `com.alightcreative.effects.*` shaders instead of leaving broken `absent.*` IDs.
_AM_FALLBACK_LOWERING: Dict[str, Tuple[str, Dict[str, str], Dict[str, str]]] = {
    # absent_short_key -> (target_am_supported_absent_key, param_renames, extra_defaults)
    "blur": ("gaussianblur", {"strength": "strength"}, {}),
    "tile": ("tiles", {"scale": "zoom", "zoom": "zoom", "mirror": "mirror", "offset": "offset", "angle": "angle"}, {}),
    "ripple": ("circularripple", {"strength": "strength", "frequency": "frequency", "radius": "radius", "phase": "phase"}, {}),
    "lightsweep": ("glowscan", {"position": "position", "intensity": "intensity"}, {"width": "0.220000", "softness": "0.150000", "fill": "1.000000"}),
    "liquidglass": ("glass", {"blur": "blur", "refraction": "refraction", "angle": "angle", "highlight": "highlight", "color": "color", "tint": "tint"}, {}),
    "huesaturation": ("hueshift", {"hue": "hue"}, {}),
    "levels": ("exposure", {"gamma": "gamma"}, {"stops": "0.150000"}),
    "warmglow": ("softglow", {"intensity": "brightness", "brightness": "brightness", "radius": "diffusion"}, {"color": "#ffffa858"}),
    "particles": ("starfield", {}, {}),
    "emboss": ("smoothbevel", {"angle": "angle", "strength": "intensity"}, {"blur": "16.000000"}),
    "bumpmap": ("bumpmap2", {}, {}),
    "filmgrain": ("noise", {"amount": "amount", "strength": "amount"}, {"mono": "true"}),
    "static": ("noise", {"amount": "amount", "strength": "amount"}, {"mono": "true"}),
    "retrodither": ("posterize", {}, {}),
    "scanlines": ("stripes", {}, {"count": "90.000000", "width": "0.500000", "angle": "90.000000", "color": "#ff000000"}),
    "shutterblur": ("motionblur", {"strength": "tune", "tune": "tune"}, {"tune": "1.000000", "position": "true", "scale": "true", "rotation": "true"}),
    "smear": ("directionalblur", {"length": "blurLength", "angle": "angle"}, {}),
    "crop": ("wipe", {"top": "start", "left": "start", "feather": "feather"}, {}),
    "duotone": ("colorize", {}, {"amount": "0.650000"}),
    "sepia": ("colorize", {}, {"hue": "34.000000", "amount": "0.450000"}),
    "tint": ("colorize", {"amount": "amount"}, {}),
    "glitch": ("randomdisplace", {"strength": "magnitude", "amount": "magnitude"}, {"magnitude": "28.000000"}),
    "datamosh": ("randomdisplace", {}, {"magnitude": "36.000000"}),
    "pixelsort": ("directionalblur", {}, {"blurLength": "32.000000"}),
    "pixeltiles": ("pixelate", {}, {}),
    "bitwisecorruption": ("randomdisplace", {}, {"magnitude": "30.000000"}),
    "spritecorruption": ("randomdisplace", {}, {"magnitude": "24.000000"}),
    "codedisintegration": ("blockdissolve", {}, {}),
    "vaporize": ("dissolve", {}, {}),
    "noisedisplace": ("turbulentdisplace", {"strength": "strength"}, {}),
    "brokenglass": ("glass", {}, {"refraction": "45.000000"}),
    "fracture3d": ("glass", {}, {"refraction": "35.000000"}),
    "scatter3d": ("starfield", {}, {}),
    "beatshake": ("autoshake", {"magnitude": "magnitude", "frequency": "frequency"}, {}),
    "beatglow": ("softglow", {"intensity": "brightness"}, {}),
    "beatflash": ("exposure", {"intensity": "stops"}, {}),
    "beatblur": ("gaussianblur", {"strength": "strength"}, {}),
    "beatrgbsplit": ("rgbsplit", {"strength": "strength"}, {}),
    "beatpulse": ("pulsesize", {}, {}),
    "beatzoom": ("pulsesize", {}, {}),
    "beatrotate": ("swing", {}, {}),
    "beatglitch": ("randomdisplace", {}, {"magnitude": "25.000000"}),
    "textshake": ("textrandomizer", {}, {}),
    "textblips": ("textprogress", {}, {}),
    "findedges": ("outline", {}, {}),
    "matte": ("lumakey", {}, {}),
    "pinch": ("bulge", {"strength": "amount", "radius": "radius", "center": "center"}, {}),
    "stretchsegment": ("squeeze", {"stretch": "amount", "amount": "amount"}, {}),
    "swirl": ("circularripple", {"strength": "strength", "radius": "radius"}, {}),
    "zoomblur": ("radialblur", {"zoom": "sweep", "strength": "sweep"}, {}),
}


def _lower_effect_for_official_am(el: ET.Element, eff: ET.Element, short: str) -> Optional[str]:
    """Rewrite an AbsentMotion-only `<effect>` in-place to an Official AM-supported `absent.*` key when a clean lowering exists."""
    spec = _AM_FALLBACK_LOWERING.get(short)
    if not spec:
        return None
    target_short, param_map, extra_defaults = spec

    # Special composite case: `huesaturation` -> keep `hueshift` on `eff` AND append `saturationvibrance` if `saturation` is present
    if short == "huesaturation":
        sat_prop = next((p for p in eff.findall("property") if p.attrib.get("name") == "saturation"), None)
        if sat_prop is not None:
            sv_eff = ET.Element("effect", {"id": "absent.saturationvibrance"})
            sv_prop = ET.SubElement(sv_eff, "property", {"name": "saturation", "type": "float"})
            if "value" in sat_prop.attrib:
                try:
                    sv_prop.attrib["value"] = f"{max(-1.0, min(2.0, float(sat_prop.attrib['value']) - 1.0)):.6f}"
                except ValueError:
                    sv_prop.attrib["value"] = "0.000000"
            for kf in sat_prop.findall("kf"):
                nkf = dict(kf.attrib)
                if "v" in nkf:
                    try:
                        nkf["v"] = f"{max(-1.0, min(2.0, float(nkf['v']) - 1.0)):.6f}"
                    except ValueError:
                        pass
                ET.SubElement(sv_prop, "kf", nkf)
            ET.SubElement(sv_eff, "property", {"name": "vibrance", "type": "float", "value": "0.000000"})
            idx_pos = list(el).index(eff)
            el.insert(idx_pos + 1, sv_eff)

    eff.attrib["id"] = f"absent.{target_short}"
    kept_names = set()
    for prop in list(eff.findall("property")):
        pname = prop.attrib.get("name", "")
        if pname in param_map:
            new_name = param_map[pname]
            prop.attrib["name"] = new_name
            kept_names.add(new_name)
        else:
            eff.remove(prop)
    for dname, dval in extra_defaults.items():
        if dname not in kept_names:
            ptype = "color" if dval.startswith("#") else ("switch" if dval in ("true", "false") else "float")
            ET.SubElement(eff, "property", {"name": dname, "type": ptype, "value": dval})
    return target_short


def export_to_alight_motion_tree(
    root: ET.Element,
    upstream: Optional[Path] = None,
    drop_unsupported: bool = False,
) -> Dict[str, Any]:
    """Translate an in-memory AbsentMotion XML `<scene>` tree into Alight Motion Official XML
    (`com.alightcreative.*` effects, inverse parameter math, AM property types `bool`/`int`/`vec2`/`float`,
    and clean AM Official attributes).
    """
    rules = load_foreign_rules(upstream)
    rev_map = _build_reverse_foreign_map(rules)

    converted = 0
    lowered: List[str] = []
    dropped: List[str] = []
    absent_only: List[str] = []
    props_normalized = 0

    # Clean scene root attributes for Alight Motion Official
    for attr in _AM_STRIP_SCENE_ATTRS:
        root.attrib.pop(attr, None)
    root.attrib.setdefault("amver", "273")
    root.attrib.setdefault("ffver", "106")

    for el in list(root.iter()):
        # Clean layer-level AbsentMotion-only internal attributes
        if el.tag in ("shape", "text", "audio", "nullobj", "camera", "embedScene", "drawing", "image", "video"):
            for attr in _AM_STRIP_LAYER_ATTRS:
                el.attrib.pop(attr, None)
            if el.tag == "audio":
                spd = el.attrib.get("speed", "1.0")
                try:
                    if abs(float(spd) - 1.0) < 1e-4:
                        el.attrib.pop("keepPitch", None)
                except ValueError:
                    pass
                for f_a in ("fadeIn", "fadeOut"):
                    if el.attrib.get(f_a) in ("0", "0.0"):
                        el.attrib.pop(f_a, None)

        # Normalize all <property type="..."> to Alight Motion Official types
        if el.tag == "property":
            t = el.attrib.get("type", "")
            if t in _AM_PROP_TYPE_MAP and _AM_PROP_TYPE_MAP[t] != t:
                el.attrib["type"] = _AM_PROP_TYPE_MAP[t]
                props_normalized += 1

        # Pre-pass: lower AbsentMotion-only effects into Official AM-compatible `absent.*` effects when possible
        for eff in list(el.findall("effect")):
            eid0 = eff.attrib.get("id", "").strip()
            if eid0.startswith("absent."):
                sh0 = eid0[len("absent."):]
                if sh0 not in rev_map:
                    low_target = _lower_effect_for_official_am(el, eff, sh0)
                    if low_target and low_target in rev_map:
                        lowered.append(f"{eid0}->absent.{low_target}")

        # Translate child <effect id="absent.*"> elements
        for eff in list(el.findall("effect")):
            eid = eff.attrib.get("id", "").strip()
            if not eid.startswith("absent."):
                continue
            short = eid[len("absent."):]
            match = rev_map.get(short)
            if not match:
                absent_only.append(eid)
                if drop_unsupported:
                    el.remove(eff)
                    dropped.append(eid)
                continue

            am_id, rule = match
            eff.attrib["id"] = am_id
            converted += 1

            # Build reverse param lookup: absent_param_name -> (am_param_name, prule)
            param_rules: Dict[str, Any] = rule.get("params", {}) or {}
            rev_params: Dict[str, Tuple[str, Dict[str, Any]]] = {}
            for am_pname, prule in param_rules.items():
                if not isinstance(prule, dict) or prule.get("ignore"):
                    continue
                ab_name = str(prule.get("to") or am_pname)
                rev_params.setdefault(ab_name, (am_pname, prule))

            set_keys = set((rule.get("set") or {}).keys())

            for prop in list(eff.findall("property")):
                pname = prop.attrib.get("name", "")
                # Normalize type first
                ptype = prop.attrib.get("type", "")
                if ptype in _AM_PROP_TYPE_MAP:
                    prop.attrib["type"] = _AM_PROP_TYPE_MAP[ptype]

                if pname in rev_params:
                    am_pname, prule = rev_params[pname]
                    prop.attrib["name"] = am_pname
                    if "value" in prop.attrib:
                        prop.attrib["value"] = _invert_scalar(prop.attrib["value"], prule)
                    for kf in prop.findall("kf"):
                        if "v" in kf.attrib:
                            kf.attrib["v"] = _invert_scalar(kf.attrib["v"], prule)
                elif pname in set_keys or (pname == "style" and "style" not in param_rules):
                    # Remove AbsentMotion-only injected defaults that AM Official does not use
                    eff.remove(prop)

    return {
        "effectsConverted": converted,
        "propertiesNormalized": props_normalized,
        "loweredForOfficialAm": sorted(set(lowered)),
        "absentOnlyEffects": sorted(set(absent_only)),
        "droppedEffects": sorted(set(dropped)),
    }


def export_to_alight_motion(
    in_path: Path,
    out_path: Path,
    upstream: Optional[Path] = None,
    drop_unsupported: bool = False,
) -> Dict[str, Any]:
    """Export an AbsentMotion XML scene (`absent.*`) into Alight Motion Official XML (`com.alightcreative.*`)."""
    tree = ET.parse(in_path)
    root = tree.getroot()
    stats = export_to_alight_motion_tree(root, upstream=upstream, drop_unsupported=drop_unsupported)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if hasattr(ET, "indent"):
        ET.indent(root, space="  ")
    tree.write(out_path, encoding="utf-8", xml_declaration=True)
    return {"input": str(in_path), "output": str(out_path), **stats}
