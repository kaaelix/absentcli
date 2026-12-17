from __future__ import annotations

import json
import re
import tempfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SHARE_BUCKET = "alight-creative.appspot.com"
LAYER_TAGS = {"shape", "embedScene", "nullobj", "text", "camera", "image", "video", "audio"}


def _short_fx(fx_id: str) -> str:
    return fx_id.replace("com.alightcreative.effects.", "am:").replace("absent.", "am:")


def _parse_vec(val: str) -> List[float]:
    out: List[float] = []
    for part in str(val).split(","):
        try:
            out.append(round(float(part.strip()), 3))
        except ValueError:
            pass
    return out


def download_public_am_share(share_input: str, out_zip: Path) -> Path:
    m = re.search(r"/u/([^/?#]+)/p/([^/?#]+)", share_input.strip())
    if not m:
        raise ValueError(f"Invalid Alight Motion share URL: {share_input}")
    uid, pid = m.group(1), m.group(2)
    storage_path = f"share/u/{uid}/p/{pid}/projectfiles.zip"
    meta_url = f"https://firebasestorage.googleapis.com/v0/b/{SHARE_BUCKET}/o/{urllib.parse.quote(storage_path, safe='')}"
    meta = json.loads(urllib.request.urlopen(meta_url, timeout=30).read().decode("utf-8"))
    tok = meta.get("downloadTokens", "")
    if isinstance(tok, list):
        tok = tok[0] if tok else ""
    tok = str(tok).split(",")[0]
    if not tok:
        raise RuntimeError("Public download token not available on this share link.")
    dl_url = f"{meta_url}?alt=media&token={urllib.parse.quote(tok, safe='')}"
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(dl_url, timeout=180) as resp, open(out_zip, "wb") as fh:
        while True:
            chunk = resp.read(262144)
            if not chunk:
                break
            fh.write(chunk)
    return out_zip


def resolve_xml_sources(source: str, work_dir: Path, save_xml_dir: Optional[Path] = None) -> List[Path]:
    src_path = Path(source)
    if source.startswith(("http://", "https://")):
        zpath = work_dir / "am_package.zip"
        download_public_am_share(source, zpath)
        src_path = zpath

    if src_path.suffix.lower() == ".kf" and zipfile.is_zipfile(src_path):
        from .keyflow_compat import import_kf_project
        dest_dir = save_xml_dir or work_dir
        dest_dir.mkdir(parents=True, exist_ok=True)
        out_xml = dest_dir / f"{src_path.stem}.xml"
        import_kf_project(src_path, out_xml, media_dir=dest_dir / f"{src_path.stem}_assets")
        return [out_xml]

    if src_path.suffix.lower() in (".zip", ".amproj", ".absproj"):
        dest_dir = save_xml_dir or work_dir
        dest_dir.mkdir(parents=True, exist_ok=True)
        found: List[Path] = []
        with zipfile.ZipFile(src_path) as zf:
            for name in zf.namelist():
                if name.lower().endswith(".xml"):
                    out = dest_dir / Path(name).name
                    out.write_bytes(zf.read(name))
                    found.append(out)
        if not found:
            raise RuntimeError(f"No .xml file found inside {src_path}")
        return found

    if not src_path.is_file():
        raise FileNotFoundError(f"File not found: {source}")
    return [src_path]


def _walk_scene(
    scene_el: ET.Element,
    depth: int,
    records: List[Dict[str, Any]],
    fx_counter: Counter[str],
    ease_counter: Counter[str],
    tag_counts: Counter[str],
    fx_recipes: Dict[str, Dict[str, List[Dict[str, Any]]]],
    target_fps: float,
) -> int:
    max_depth = depth
    for el in scene_el:
        if el.tag not in LAYER_TAGS:
            continue
        tag_counts[el.tag] += 1
        lid = el.attrib.get("id", "")
        pid = el.attrib.get("parent", "")
        lbl = el.attrib.get("label", el.tag)[:80]
        st = int(float(el.attrib.get("startTime", 0)))
        et = int(float(el.attrib.get("endTime", 0)))
        dur_ms = max(0, et - st)
        blend = el.attrib.get("blending", "normal")

        fxs: List[str] = []
        for eff in el.findall("effect"):
            eid = _short_fx(eff.attrib.get("id", ""))
            fxs.append(eid)
            fx_counter[eid] += 1
            for pr in eff.findall("property"):
                pname = pr.attrib.get("name", "")
                kfs = pr.findall("kf")
                if kfs:
                    for k in kfs:
                        if k.attrib.get("e"):
                            ease_counter[k.attrib["e"]] += 1
                    if len(kfs) >= 2:
                        vals = [k.attrib.get("v", "") for k in kfs]
                        sig = (vals[0], vals[-1], len(vals))
                        bucket = fx_recipes[eid][pname]
                        if not any(b.get("_sig") == sig for b in bucket) and len(bucket) < 5:
                            bucket.append({"_sig": sig, "from": vals[0], "to": vals[-1], "kfCount": len(vals)})

        tr_kfs: Dict[str, List[Dict[str, Any]]] = {}
        tr = el.find("transform")
        if tr is not None:
            for pr in tr:
                kfs = pr.findall("kf")
                if kfs:
                    tr_kfs[pr.tag] = [
                        {"t": round(float(k.attrib.get("t", 0)), 3), "v": k.attrib.get("v", ""), "e": k.attrib.get("e", "")}
                        for k in kfs
                    ]
                    for k in kfs:
                        if k.attrib.get("e"):
                            ease_counter[k.attrib["e"]] += 1

        if el.tag in ("shape", "embedScene", "nullobj", "text", "camera") and dur_ms > 0:
            records.append(
                {
                    "id": lid,
                    "parent": pid,
                    "depth": depth,
                    "tag": el.tag,
                    "label": lbl,
                    "startMs": st,
                    "endMs": et,
                    "durMs": dur_ms,
                    "durFrames": round(dur_ms / 1000.0 * target_fps, 1),
                    "blend": blend,
                    "effects": fxs,
                    "transform": tr_kfs,
                }
            )
        if el.tag == "embedScene":
            sub = el.find("scene")
            if sub is not None:
                max_depth = max(
                    max_depth,
                    _walk_scene(sub, depth + 1, records, fx_counter, ease_counter, tag_counts, fx_recipes, target_fps),
                )
    return max_depth


def detect_mirrored_keyflows(easings: List[Dict[str, Any]], tol: float = 0.04) -> List[Dict[str, Any]]:
    parsed: List[Tuple[Tuple[float, float, float, float], int]] = []
    for item in easings:
        m = re.match(r"cubicBezier\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)", str(item.get("raw", "")).strip())
        if m:
            parsed.append((tuple(round(float(m.group(i)), 4) for i in range(1, 5)), int(item.get("count", 1))))  # type: ignore[arg-type]
    pairs = []
    used = set()
    for i, (a, ca) in enumerate(parsed):
        if i in used:
            continue
        mir = (round(1 - a[2], 4), round(1 - a[3], 4), round(1 - a[0], 4), round(1 - a[1], 4))
        for j, (b, cb) in enumerate(parsed):
            if j <= i or j in used:
                continue
            if all(abs(mir[k] - b[k]) <= tol for k in range(4)):
                dep, dc, arr, ac = (a, ca, b, cb) if a[0] >= b[0] else (b, cb, a, ca)
                pairs.append({"depart": list(dep), "departCount": dc, "arrive": list(arr), "arriveCount": ac})
                used.add(i)
                used.add(j)
                break
    return pairs


def decompile_xml(xml_path: Path, target_fps: float = 30.0) -> Dict[str, Any]:
    root = ET.parse(xml_path).getroot()
    w = int(float(root.attrib.get("width", 1080)))
    h = int(float(root.attrib.get("height", 1080)))
    src_fps = float(root.attrib.get("fps", 60))
    total_ms = int(float(root.attrib.get("totalTime", 0)))

    fx_counter: Counter[str] = Counter()
    ease_counter: Counter[str] = Counter()
    tag_counts: Counter[str] = Counter()
    shots: List[Dict[str, Any]] = []
    fx_recipes: Dict[str, Dict[str, List[Dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))

    max_embed = _walk_scene(root, 0, shots, fx_counter, ease_counter, tag_counts, fx_recipes, target_fps)

    beats_raw = [
        s for s in shots
        if s["depth"] == 0 and s["tag"] in ("shape", "embedScene") and "am:lift" not in s["effects"] and 180 <= s["durMs"] <= 2600
    ]
    beats_raw.sort(key=lambda x: (x["startMs"], x["durMs"]))
    rhythm: List[float] = []
    last_st = -9999
    for b in beats_raw:
        if b["startMs"] - last_st >= 120:
            rhythm.append(b["durFrames"])
            last_st = b["startMs"]

    top_easings = []
    for expr, cnt in ease_counter.most_common(20):
        top_easings.append({"count": cnt, "raw": expr})

    clean_recipes = {
        eid: {p: [{k: v for k, v in it.items() if k != "_sig"} for it in lst] for p, lst in pmap.items()}
        for eid, pmap in fx_recipes.items()
    }

    return {
        "title": root.attrib.get("title", xml_path.stem),
        "width": w,
        "height": h,
        "sourceFps": src_fps,
        "totalTimeSec": round(total_ms / 1000.0, 2),
        "maxEmbedDepth": max_embed,
        "totalExtractedLayers": len(shots),
        "layerCounts": dict(tag_counts),
        "beatRhythmFrames": rhythm[:32],
        "topEffects": [{"effect": fx, "count": cnt} for fx, cnt in fx_counter.most_common(20)],
        "topEasings": top_easings[:12],
        "mirroredKeyflows": detect_mirrored_keyflows(top_easings),
        "keyframedEffectRecipes": clean_recipes,
    }


def validate_xml(
    xml_path: Path,
    media_dir: Optional[Path] = None,
    aspect: Optional[str] = None,
    known_effects: Optional[set[str]] = None,
) -> Tuple[bool, List[str], List[str]]:
    """Pure technical XML validation: syntax, canvas dimensions, aspect ratio, media files & effect IDs."""
    errors: List[str] = []
    warnings: List[str] = []
    if not xml_path.is_file():
        return False, [f"XML file not found: {xml_path}"], []

    try:
        root = ET.parse(xml_path).getroot()
    except ET.ParseError as exc:
        return False, [f"Malformed XML: {exc}"], []

    w = int(float(root.attrib.get("width", 0)))
    h = int(float(root.attrib.get("height", 0)))
    if w <= 0 or h <= 0:
        errors.append(f"Invalid canvas size: {w}x{h}")

    if aspect and w > 0 and h > 0:
        expected = {"1:1": 1.0, "4:3": 4 / 3, "9:16": 9 / 16, "16:9": 16 / 9, "4:5": 4 / 5}.get(aspect)
        if expected and abs((w / h) - expected) > 0.05:
            errors.append(f"Aspect mismatch: requested {aspect} but XML is {w}x{h}")

    scene_dir = xml_path.parent
    missing_media: List[str] = []
    unknown_effects: List[str] = []
    invalid_fx_params: List[str] = []
    layer_count = 0

    from .effects_db import get_effect_schema

    for el in root.iter():
        if el.tag not in LAYER_TAGS:
            continue
        layer_count += 1
        img = el.attrib.get("fillImage", "").strip()
        if img and not img.startswith("synthetic"):
            cleaned = re.sub(r"^[a-zA-Z]+://", "", img)
            cleaned = cleaned[7:] if cleaned.startswith("amproj:") else cleaned
            base = Path(cleaned).name
            candidates = [Path(cleaned), scene_dir / cleaned, scene_dir / base]
            if media_dir:
                candidates.extend([media_dir / cleaned, media_dir / base, media_dir / f"{Path(base).stem}_frames"])
            if not any(c.exists() for c in candidates):
                missing_media.append(img)

        for e in el.findall("effect"):
            raw_id = e.attrib.get("id", "")
            norm = raw_id.replace("com.alightcreative.effects.", "").replace("com.alightcreative.", "").replace("absent.", "").lower()
            if known_effects and raw_id and raw_id.lower() not in known_effects and norm not in known_effects:
                unknown_effects.append(raw_id)
            if raw_id.lower().startswith("absent."):
                schema = get_effect_schema(raw_id)
                if schema and schema.get("params"):
                    valid_p = {str(p["id"]) for p in schema["params"]}
                    is_puppet = raw_id.lower() == "absent.puppet"
                    for prop_el in e.findall("property"):
                        pname = prop_el.attrib.get("name", "")
                        if pname and pname not in valid_p and not (is_puppet and re.match(r"^(rest|pin|pinMode|pinWeight)\d+$", pname)):
                            lid = el.attrib.get("id", "?")
                            invalid_fx_params.append(
                                f"layer #{lid} {raw_id}: unknown param '{pname}' (valid: {', '.join(sorted(valid_p)[:8])})"
                            )

    if layer_count == 0:
        errors.append("Scene contains 0 layers.")
    if missing_media:
        errors.append(f"Missing media files ({len(set(missing_media))}): {', '.join(sorted(set(missing_media))[:6])}")
    if invalid_fx_params:
        for msg in invalid_fx_params[:12]:
            errors.append(f"Invalid effect parameter: {msg}")
    if unknown_effects:
        warnings.append(f"Unrecognized effect ID(s): {', '.join(sorted(set(unknown_effects))[:6])}")

    return len(errors) == 0, errors, warnings
