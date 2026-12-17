from __future__ import annotations

import copy
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .catalog import KEYFLOW_PRESETS, compute_keyflow_mirror

LAYER_TAGS = {"shape", "text", "embedScene", "nullobj", "drawing", "camera", "model", "light", "audio"}
VISUAL_TAGS = {"shape", "text", "embedScene", "drawing", "model"}


def _all_ids(root: ET.Element) -> Set[int]:
    ids: Set[int] = set()
    for el in root.iter():
        if el.tag in LAYER_TAGS and "id" in el.attrib:
            try:
                ids.add(int(el.attrib["id"]))
            except ValueError:
                pass
    return ids


def _next_id(used: Set[int], preferred: Optional[int] = None) -> int:
    if preferred is not None and preferred not in used:
        used.add(preferred)
        return preferred
    cand = (max(used) + 1) if used else 100
    while cand in used:
        cand += 1
    used.add(cand)
    return cand


def _reassign_ids_recursive(el: ET.Element, used: Set[int]) -> int:
    new_id = _next_id(used)
    el.attrib["id"] = str(new_id)
    inner = el.find("scene")
    if inner is not None:
        for ch in inner:
            if ch.tag in LAYER_TAGS:
                _reassign_ids_recursive(ch, used)
    return new_id


def _find_layer(root: ET.Element, layer_id: int) -> Tuple[Optional[ET.Element], Optional[ET.Element], int]:
    """Return (parent_container, layer_elem, child_index) searching root and nested <embedScene>/<scene>."""
    target = str(layer_id)
    for idx, ch in enumerate(list(root)):
        if ch.tag in LAYER_TAGS and ch.attrib.get("id") == target:
            return root, ch, idx
        if ch.tag == "embedScene":
            inner = ch.find("scene")
            if inner is not None:
                p, found, fidx = _find_layer(inner, layer_id)
                if found is not None:
                    return p, found, fidx
    return None, None, -1


_BATCH_TREE_CTX: Optional[ET.ElementTree] = None


def _load_tree(scene_path: Path) -> ET.ElementTree:
    if _BATCH_TREE_CTX is not None:
        return _BATCH_TREE_CTX
    return ET.parse(scene_path)


def _write_xml(tree: ET.ElementTree, out_path: Path, force: bool = False) -> None:
    if _BATCH_TREE_CTX is not None and not force:
        return
    import os
    import tempfile

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if hasattr(ET, "indent"):
        ET.indent(tree, space="  ")
    fd, tmp_name = tempfile.mkstemp(prefix=".amx_tmp_", suffix=".xml", dir=str(out_path.parent))
    try:
        os.close(fd)
        tree.write(tmp_name, encoding="utf-8", xml_declaration=True)
        os.replace(tmp_name, out_path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


# ---------------------------------------------------------------------------
# 1. Group / Group & Mask / Group & Exclude Mask / Ungroup
# ---------------------------------------------------------------------------

def group_layers(
    scene_path: Path,
    out_path: Path,
    layer_ids: List[int],
    mode: str = "group",
    label: str = "Group",
    new_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Group selected root-level layers into an `<embedScene>` (mirrors StructureActions.kt::grouped).

    Modes:
      - `group`   : Plain precomp/group
      - `mask`    : Group & Mask (top-most visual layer gets `blending="mask"`)
      - `exclude` : Group & Exclude Mask (top-most visual layer gets `blending="exclude"`)
    """
    if mode not in ("group", "mask", "exclude"):
        raise ValueError(f"Unknown group mode '{mode}' (expected group | mask | exclude)")
    if not layer_ids:
        raise ValueError("Provide at least one layer ID to group.")

    tree = _load_tree(scene_path)
    root = tree.getroot()
    used_ids = _all_ids(root)
    wanted = {str(i) for i in layer_ids}

    children = list(root)
    members: List[Tuple[int, ET.Element]] = [
        (idx, el)
        for idx, el in enumerate(children)
        if el.tag in LAYER_TAGS and el.tag != "camera" and el.attrib.get("id") in wanted
    ]
    if not members:
        raise ValueError(f"None of the requested layer IDs {layer_ids} were found at scene root.")

    starts = [int(float(el.attrib.get("startTime", 0))) for _, el in members]
    ends = [int(float(el.attrib.get("endTime", 0))) for _, el in members]
    grp_start = min(starts)
    grp_end = max(ends)
    inner_dur = max(1, grp_end - grp_start)

    w = root.attrib.get("width", "1080")
    h = root.attrib.get("height", "1080")
    fps = root.attrib.get("fps", "30")
    grp_id = _next_id(used_ids, new_id)

    # Identify top-most visual layer for mask/exclude blending
    masked_el: Optional[ET.Element] = None
    if mode in ("mask", "exclude"):
        visuals = [el for _, el in members if el.tag in VISUAL_TAGS]
        if len(visuals) < 2:
            raise ValueError(f"Group mode '{mode}' requires at least 2 visual layers (content + mask shape).")
        masked_el = visuals[-1]

    embed = ET.Element(
        "embedScene",
        {
            "id": str(grp_id),
            "label": label,
            "startTime": str(grp_start),
            "endTime": str(grp_end),
        },
    )
    tr = ET.SubElement(embed, "transform")
    ET.SubElement(tr, "location", {"value": f"{float(w)/2:.1f},{float(h)/2:.1f},0.0"})
    inner_scene = ET.SubElement(
        embed,
        "scene",
        {
            "width": str(w),
            "height": str(h),
            "fps": str(fps),
            "totalTime": str(inner_dur),
            "precompose": "dynamicResolution",
        },
    )

    member_set = {el for _, el in members}
    top_idx = members[-1][0]

    for _, el in members:
        moved = copy.deepcopy(el)
        st = int(float(moved.attrib.get("startTime", 0)))
        et = int(float(moved.attrib.get("endTime", st)))
        moved.attrib["startTime"] = str(st - grp_start)
        moved.attrib["endTime"] = str(et - grp_start)
        if el is masked_el:
            moved.attrib["blending"] = "mask" if mode == "mask" else "exclude"
        inner_scene.append(moved)

    # Rebuild root children placing the new <embedScene> at the top-most grouped layer's Z position
    new_children: List[ET.Element] = []
    for idx, el in enumerate(children):
        if idx == top_idx:
            new_children.append(embed)
        elif el in member_set:
            continue
        else:
            new_children.append(el)
    root[:] = new_children

    _write_xml(tree, out_path)
    return {
        "action": "group",
        "mode": mode,
        "groupId": grp_id,
        "label": label,
        "groupedIds": [int(el.attrib["id"]) for _, el in members],
        "maskLayerId": int(masked_el.attrib["id"]) if masked_el is not None else None,
        "startTime": grp_start,
        "endTime": grp_end,
        "output": str(out_path),
    }


def ungroup_layer(
    scene_path: Path,
    out_path: Path,
    group_id: int,
    clear_mask_blend: bool = True,
) -> Dict[str, Any]:
    """Ungroup an `<embedScene>` back into its parent scene, restoring absolute layer timing."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    parent, grp, idx = _find_layer(root, group_id)
    if parent is None or grp is None or grp.tag != "embedScene":
        raise ValueError(f"Group <embedScene id=\"{group_id}\"> not found in {scene_path}")
    inner = grp.find("scene")
    if inner is None:
        raise ValueError(f"<embedScene id=\"{group_id}\"> has no inner <scene>.")

    grp_start = int(float(grp.attrib.get("startTime", 0)))
    grp_end = int(float(grp.attrib.get("endTime", grp_start)))
    in_cut = int(float(grp.attrib.get("inTime", 0)))

    restored: List[ET.Element] = []
    restored_ids: List[int] = []
    for ch in list(inner):
        if ch.tag not in LAYER_TAGS:
            continue
        item = copy.deepcopy(ch)
        st = int(float(item.attrib.get("startTime", 0))) + grp_start - in_cut
        et = int(float(item.attrib.get("endTime", 0))) + grp_start - in_cut
        item.attrib["startTime"] = str(max(0, st))
        item.attrib["endTime"] = str(max(max(0, st) + 1, min(grp_end, et) if grp_end > grp_start else et))
        if clear_mask_blend and item.attrib.get("blending") in ("mask", "exclude"):
            del item.attrib["blending"]
        restored.append(item)
        if "id" in item.attrib:
            try:
                restored_ids.append(int(item.attrib["id"]))
            except ValueError:
                pass

    p_children = list(parent)
    parent[:] = p_children[:idx] + restored + p_children[idx + 1 :]
    _write_xml(tree, out_path)
    return {
        "action": "ungroup",
        "groupId": group_id,
        "restoredIds": restored_ids,
        "count": len(restored),
        "output": str(out_path),
    }


# ---------------------------------------------------------------------------
# 2. Split Layer (with Exact Keyframe Re-Normalization)
# ---------------------------------------------------------------------------

def _parse_vec(raw: str) -> Optional[List[float]]:
    parts = [p.strip() for p in raw.split(",")]
    try:
        return [float(p) for p in parts]
    except ValueError:
        return None


def _format_vec(vals: List[float]) -> str:
    return ",".join(f"{v:.4f}".rstrip("0").rstrip(".") if "." in f"{v:.4f}" else f"{v:.4f}" for v in vals)


def _eval_kf_at(kfs: List[ET.Element], u: float) -> str:
    parsed = sorted((float(k.attrib.get("t", 0.0)), k.attrib.get("v", "0")) for k in kfs)
    if not parsed:
        return "0"
    if u <= parsed[0][0]:
        return parsed[0][1]
    if u >= parsed[-1][0]:
        return parsed[-1][1]
    for i in range(len(parsed) - 1):
        t0, v0 = parsed[i]
        t1, v1 = parsed[i + 1]
        if t0 <= u <= t1:
            vec0, vec1 = _parse_vec(v0), _parse_vec(v1)
            if vec0 and vec1 and len(vec0) == len(vec1) and t1 > t0:
                frac = (u - t0) / (t1 - t0)
                return _format_vec([a + (b - a) * frac for a, b in zip(vec0, vec1)])
            return v0
    return parsed[-1][1]


def _split_keyframes_in_element(el: ET.Element, u_cut: float, side: str) -> None:
    """Re-normalize all `<kf>` lists inside a layer (skipping nested `<embedScene>/<scene>` internals)."""
    for child in list(el):
        if child.tag == "scene":
            continue
        kfs = [k for k in list(child) if k.tag == "kf"]
        if kfs:
            cut_val = _eval_kf_at(kfs, u_cut)
            new_kfs: List[ET.Element] = []
            if side == "left":
                for k in kfs:
                    t = float(k.attrib.get("t", 0.0))
                    if t < u_cut - 1e-5:
                        nk = copy.deepcopy(k)
                        nk.attrib["t"] = f"{max(0.0, t / u_cut):.6f}"
                        new_kfs.append(nk)
                new_kfs.append(ET.Element("kf", {"t": "1.000000", "v": cut_val}))
            else:
                # Preserve easing of keyframe immediately preceding u_cut
                prev_ease = None
                for k in kfs:
                    if float(k.attrib.get("t", 0.0)) <= u_cut + 1e-5:
                        prev_ease = k.attrib.get("e")
                start_attr = {"t": "0.000000", "v": cut_val}
                if prev_ease:
                    start_attr["e"] = prev_ease
                new_kfs.append(ET.Element("kf", start_attr))
                span = max(1e-6, 1.0 - u_cut)
                for k in kfs:
                    t = float(k.attrib.get("t", 0.0))
                    if t > u_cut + 1e-5:
                        nk = copy.deepcopy(k)
                        nk.attrib["t"] = f"{min(1.0, (t - u_cut) / span):.6f}"
                        new_kfs.append(nk)
            # Replace only <kf> children while keeping any other nodes (e.g. <valueLink>)
            non_kfs = [x for x in list(child) if x.tag != "kf"]
            child[:] = non_kfs + new_kfs
        else:
            _split_keyframes_in_element(child, u_cut, side)


def split_layer(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    at_ms: int,
) -> Dict[str, Any]:
    """Split a layer at `at_ms` into two layers with exact keyframe re-normalization & `inTime` advance."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    used_ids = _all_ids(root)
    parent, layer, idx = _find_layer(root, layer_id)
    if parent is None or layer is None:
        raise ValueError(f"Layer id={layer_id} not found in {scene_path}")

    st = int(float(layer.attrib.get("startTime", 0)))
    et = int(float(layer.attrib.get("endTime", 0)))
    if not (st < at_ms < et):
        raise ValueError(f"Split time {at_ms}ms must be strictly inside layer range ({st}..{et}ms).")

    u_cut = (at_ms - st) / float(et - st)
    left = copy.deepcopy(layer)
    right = copy.deepcopy(layer)

    left.attrib["endTime"] = str(at_ms)
    right_id = _reassign_ids_recursive(right, used_ids)
    right.attrib["startTime"] = str(at_ms)
    right.attrib["endTime"] = str(et)

    # Advance inTime for video/audio/embedScene clips on right half
    if right.tag in ("audio", "embedScene") or "fillVideo" in right.attrib:
        in_old = int(float(right.attrib.get("inTime", 0)))
        spd = float(right.attrib.get("speed", 1.0))
        right.attrib["inTime"] = str(int(round(in_old + (at_ms - st) * spd)))

    _split_keyframes_in_element(left, u_cut, "left")
    _split_keyframes_in_element(right, u_cut, "right")

    p_children = list(parent)
    parent[:] = p_children[:idx] + [left, right] + p_children[idx + 1 :]
    _write_xml(tree, out_path)
    return {
        "action": "split",
        "leftId": layer_id,
        "rightId": right_id,
        "splitAtMs": at_ms,
        "uCut": round(u_cut, 5),
        "output": str(out_path),
    }


# ---------------------------------------------------------------------------
# 3. Duplicate, Copy Effects, Parent, Clipping Mask, Loop & Motion Presets
# ---------------------------------------------------------------------------

def duplicate_layer(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    offset_ms: int = 0,
    label: Optional[str] = None,
) -> Dict[str, Any]:
    """Deep-duplicate a layer (assigning fresh IDs recursively) with optional time shift."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    used_ids = _all_ids(root)
    parent, layer, idx = _find_layer(root, layer_id)
    if parent is None or layer is None:
        raise ValueError(f"Layer id={layer_id} not found in {scene_path}")

    dup = copy.deepcopy(layer)
    new_id = _reassign_ids_recursive(dup, used_ids)
    if label:
        dup.attrib["label"] = label
    elif "label" in dup.attrib:
        dup.attrib["label"] = f"{dup.attrib['label']} Copy"
    if offset_ms != 0:
        st = max(0, int(float(dup.attrib.get("startTime", 0))) + offset_ms)
        et = max(st + 1, int(float(dup.attrib.get("endTime", st))) + offset_ms)
        dup.attrib["startTime"] = str(st)
        dup.attrib["endTime"] = str(et)

    p_children = list(parent)
    parent[:] = p_children[: idx + 1] + [dup] + p_children[idx + 1 :]
    _write_xml(tree, out_path)
    return {"action": "duplicate", "sourceId": layer_id, "newId": new_id, "offsetMs": offset_ms, "output": str(out_path)}


def copy_effects(
    scene_path: Path,
    out_path: Path,
    from_id: int,
    to_ids: List[int],
    replace: bool = False,
) -> Dict[str, Any]:
    """Copy all `<effect>` nodes from `from_id` onto each layer in `to_ids`."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, src, _ = _find_layer(root, from_id)
    if src is None:
        raise ValueError(f"Source layer id={from_id} not found.")
    effects = [el for el in list(src) if el.tag == "effect"]
    if not effects:
        raise ValueError(f"Source layer id={from_id} has no <effect> nodes to copy.")

    updated: List[int] = []
    for tid in to_ids:
        _, dst, _ = _find_layer(root, tid)
        if dst is None:
            raise ValueError(f"Target layer id={tid} not found.")
        if replace:
            for old in [el for el in list(dst) if el.tag == "effect"]:
                dst.remove(old)
        for ef in effects:
            dst.append(copy.deepcopy(ef))
        updated.append(tid)

    _write_xml(tree, out_path)
    return {
        "action": "copy-fx",
        "fromId": from_id,
        "toIds": updated,
        "effectsCopied": len(effects),
        "replaced": replace,
        "output": str(out_path),
    }


def set_layer_parent(
    scene_path: Path,
    out_path: Path,
    layer_ids: List[int],
    parent_id: Optional[int] = None,
    clipping_mask: Optional[bool] = None,
) -> Dict[str, Any]:
    """Set/clear `parent` (pass 0 to unparent) and/or `clippingMask` on target layers."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    changed: List[int] = []
    for lid in layer_ids:
        _, el, _ = _find_layer(root, lid)
        if el is None:
            raise ValueError(f"Layer id={lid} not found.")
        if parent_id is not None:
            if parent_id == 0:
                el.attrib.pop("parent", None)
            else:
                el.attrib["parent"] = str(parent_id)
        if clipping_mask is not None:
            if clipping_mask:
                el.attrib["clippingMask"] = "true"
            else:
                el.attrib.pop("clippingMask", None)
        changed.append(lid)

    _write_xml(tree, out_path)
    return {
        "action": "parent",
        "layerIds": changed,
        "parentId": parent_id,
        "clippingMask": clipping_mask,
        "output": str(out_path),
    }


def set_keyframe_loop(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    prop: str,
    mode: str = "repeat",
    pause_ms: float = 0.0,
) -> Dict[str, Any]:
    """Set native AbsentMotion keyframe loop (`repeat`, `pingpong`, or `off`) + `loopPause` (mirrors CycleLoop.kt)."""
    if mode not in ("repeat", "pingpong", "off"):
        raise ValueError(f"Unknown loop mode '{mode}' (expected repeat | pingpong | off)")
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found.")

    target: Optional[ET.Element] = None
    tr = layer.find("transform")
    if tr is not None:
        target = tr.find(prop)
    if target is None:
        for p in layer.findall("property"):
            if p.attrib.get("name") == prop:
                target = p
                break
    if target is None:
        for ef in layer.findall("effect"):
            for p in ef.findall("property"):
                if p.attrib.get("name") == prop:
                    target = p
                    break
            if target is not None:
                break
    if target is None:
        raise ValueError(f"Property '{prop}' not found on layer id={layer_id}.")

    if mode == "off":
        target.attrib.pop("loop", None)
        target.attrib.pop("loopPause", None)
    else:
        st = int(float(layer.attrib.get("startTime", 0)))
        et = int(float(layer.attrib.get("endTime", st + 1000)))
        dur = max(1.0, float(et - st))
        pause_norm = max(0.0, min(0.95, pause_ms / dur))
        target.attrib["loop"] = mode
        if pause_norm > 0:
            target.attrib["loopPause"] = f"{pause_norm:.4f}"
        else:
            target.attrib.pop("loopPause", None)

    _write_xml(tree, out_path)
    return {"action": "loop", "layerId": layer_id, "prop": prop, "mode": mode, "pauseMs": pause_ms, "output": str(out_path)}


MOTION_PRESETS = (
    "zoom-in", "zoom-out", "pop-in", "fade-in", "fade-out",
    "slide-left", "slide-right", "slide-up", "slide-down",
    "spin-in", "spin-out", "whip-left", "whip-right",
)


def apply_motion_preset(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    preset: str,
    dur_frac: float = 0.35,
    keyflow: str = "silk",
) -> Dict[str, Any]:
    """Inject a Keyflow-curved motion animation preset directly onto a layer's `<transform>`."""
    p = preset.lower()
    if p not in MOTION_PRESETS:
        raise ValueError(f"Unknown motion preset '{preset}'. Available: {', '.join(MOTION_PRESETS)}")

    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found.")

    w = float(root.attrib.get("width", 1080))
    h = float(root.attrib.get("height", 1080))
    kf = compute_keyflow_mirror(*KEYFLOW_PRESETS.get(keyflow.lower(), KEYFLOW_PRESETS["silk"]))
    arrive_e = _bezier_expr(kf["arrive"])
    depart_e = _bezier_expr(kf["depart"])
    df = max(0.1, min(0.9, float(dur_frac)))

    tr = layer.find("transform")
    if tr is None:
        tr = ET.SubElement(layer, "transform")

    # Read current anchor location
    loc_el = tr.find("location")
    cx, cy, cz = w / 2.0, h / 2.0, 0.0
    if loc_el is not None and "value" in loc_el.attrib:
        v = _parse_vec(loc_el.attrib["value"])
        if v and len(v) >= 2:
            cx, cy = v[0], v[1]
            cz = v[2] if len(v) > 2 else 0.0

    def set_chan(tag: str, keys: List[Tuple[float, str, Optional[str]]]) -> None:
        old = tr.find(tag)
        if old is not None:
            tr.remove(old)
        ch = ET.SubElement(tr, tag)
        for t, v, ease in keys:
            attr = {"t": f"{t:.6f}", "v": v}
            if ease:
                attr["e"] = ease
            ET.SubElement(ch, "kf", attr)

    if p == "zoom-in":
        set_chan("scale", [(0.0, "1.45,1.45", None), (df, "1.0,1.0", arrive_e), (1.0, "1.0,1.0", None)])
    elif p == "zoom-out":
        set_chan("scale", [(0.0, "1.0,1.0", None), (1.0 - df, "1.0,1.0", None), (1.0, "1.45,1.45", depart_e)])
    elif p == "pop-in":
        pop_e = _bezier_expr(compute_keyflow_mirror(*KEYFLOW_PRESETS["elastic"])["arrive"])
        set_chan("scale", [(0.0, "0.62,0.62", None), (df, "1.0,1.0", pop_e), (1.0, "1.0,1.0", None)])
        set_chan("opacity", [(0.0, "0.0", None), (df * 0.6, "1.0", arrive_e), (1.0, "1.0", None)])
    elif p == "fade-in":
        set_chan("opacity", [(0.0, "0.0", None), (df, "1.0", arrive_e), (1.0, "1.0", None)])
    elif p == "fade-out":
        set_chan("opacity", [(0.0, "1.0", None), (1.0 - df, "1.0", None), (1.0, "0.0", depart_e)])
    elif p == "slide-left":
        set_chan("location", [(0.0, f"{cx + w*0.65:.1f},{cy:.1f},{cz:.1f}", None), (df, f"{cx:.1f},{cy:.1f},{cz:.1f}", arrive_e), (1.0, f"{cx:.1f},{cy:.1f},{cz:.1f}", None)])
    elif p == "slide-right":
        set_chan("location", [(0.0, f"{cx - w*0.65:.1f},{cy:.1f},{cz:.1f}", None), (df, f"{cx:.1f},{cy:.1f},{cz:.1f}", arrive_e), (1.0, f"{cx:.1f},{cy:.1f},{cz:.1f}", None)])
    elif p == "slide-up":
        set_chan("location", [(0.0, f"{cx:.1f},{cy + h*0.55:.1f},{cz:.1f}", None), (df, f"{cx:.1f},{cy:.1f},{cz:.1f}", arrive_e), (1.0, f"{cx:.1f},{cy:.1f},{cz:.1f}", None)])
    elif p == "slide-down":
        set_chan("location", [(0.0, f"{cx:.1f},{cy - h*0.55:.1f},{cz:.1f}", None), (df, f"{cx:.1f},{cy:.1f},{cz:.1f}", arrive_e), (1.0, f"{cx:.1f},{cy:.1f},{cz:.1f}", None)])
    elif p == "spin-in":
        set_chan("rotation", [(0.0, "-90.0", None), (df, "0.0", arrive_e), (1.0, "0.0", None)])
    elif p == "spin-out":
        set_chan("rotation", [(0.0, "0.0", None), (1.0 - df, "0.0", None), (1.0, "90.0", depart_e)])
    elif p == "whip-left":
        wh = compute_keyflow_mirror(*KEYFLOW_PRESETS["whip"])
        set_chan("location", [(0.0, f"{cx + w:.1f},{cy:.1f},{cz:.1f}", None), (0.45, f"{cx:.1f},{cy:.1f},{cz:.1f}", _bezier_expr(wh["arrive"])), (1.0, f"{cx - w:.1f},{cy:.1f},{cz:.1f}", _bezier_expr(wh["depart"]))])
    elif p == "whip-right":
        wh = compute_keyflow_mirror(*KEYFLOW_PRESETS["whip"])
        set_chan("location", [(0.0, f"{cx - w:.1f},{cy:.1f},{cz:.1f}", None), (0.45, f"{cx:.1f},{cy:.1f},{cz:.1f}", _bezier_expr(wh["arrive"])), (1.0, f"{cx + w:.1f},{cy:.1f},{cz:.1f}", _bezier_expr(wh["depart"]))])

    _write_xml(tree, out_path)
    return {"action": "motion", "layerId": layer_id, "preset": p, "keyflow": keyflow, "output": str(out_path)}


# ---------------------------------------------------------------------------
# 4. Extended Layer Menu Ops (Flip, Fit/Fill/Stretch, Crop, Trim, Copy-Style, Reorder, Flags, Delete, Reset)
# ---------------------------------------------------------------------------

def flip_layer(scene_path: Path, out_path: Path, layer_id: int, axis: str = "h") -> Dict[str, Any]:
    """Flip layer horizontally (`h`) or vertically (`v`) by negating scale X or Y."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found.")
    tr = layer.find("transform")
    if tr is None:
        tr = ET.SubElement(layer, "transform")
    sc = tr.find("scale")
    if sc is None:
        sc = ET.SubElement(tr, "scale", {"value": "1.0,1.0"})
    idx = 0 if axis.lower().startswith("h") else 1

    def negate(vstr: str) -> str:
        vec = _parse_vec(vstr) or [1.0, 1.0]
        while len(vec) < 2:
            vec.append(1.0)
        vec[idx] = -vec[idx]
        return _format_vec(vec)

    kfs = sc.findall("kf")
    if kfs:
        for k in kfs:
            k.attrib["v"] = negate(k.attrib.get("v", "1,1"))
    else:
        sc.attrib["value"] = negate(sc.attrib.get("value", "1,1"))
    _write_xml(tree, out_path)
    return {"action": "flip", "layerId": layer_id, "axis": "h" if idx == 0 else "v", "output": str(out_path)}


def fit_layer_to_canvas(scene_path: Path, out_path: Path, layer_id: int, mode: str = "fill") -> Dict[str, Any]:
    """Fit, fill, or stretch layer to canvas center & dimensions."""
    if mode not in ("fit", "fill", "stretch"):
        raise ValueError("fit mode must be fit | fill | stretch")
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found.")
    w = float(root.attrib.get("width", 1080))
    h = float(root.attrib.get("height", 1080))
    if layer.attrib.get("fillType") == "media":
        layer.attrib["mediaFillMode"] = mode
    tr = layer.find("transform")
    if tr is None:
        tr = ET.SubElement(layer, "transform")
    for tag, val in (("location", f"{w/2:.1f},{h/2:.1f},0.0"), ("scale", "1.0,1.0"), ("rotation", "0.0")):
        old = tr.find(tag)
        if old is not None:
            tr.remove(old)
        ET.SubElement(tr, tag, {"value": val})
    sz = next((p for p in layer.findall("property") if p.attrib.get("name") == "size"), None)
    if sz is not None:
        sz.attrib["value"] = f"{w/2:.1f},{h/2:.1f}"
    elif layer.tag == "shape":
        ET.SubElement(layer, "property", {"name": "size", "type": "vec2", "value": f"{w/2:.1f},{h/2:.1f}"})
    _write_xml(tree, out_path)
    return {"action": "fit", "layerId": layer_id, "mode": mode, "canvas": [int(w), int(h)], "output": str(out_path)}


def crop_layer(scene_path: Path, out_path: Path, layer_id: int, crop: Tuple[float, float, float, float]) -> Dict[str, Any]:
    """Set normalized `mediaCrop="left,top,right,bottom"` on a media layer."""
    l, t, r, b = crop
    l = max(0.0, min(0.99, l))
    t = max(0.0, min(0.99, t))
    r = max(l + 0.01, min(1.0, r))
    b = max(t + 0.01, min(1.0, b))
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found.")
    layer.attrib["mediaCrop"] = f"{l:.4f},{t:.4f},{r:.4f},{b:.4f}"
    _write_xml(tree, out_path)
    return {"action": "crop", "layerId": layer_id, "mediaCrop": [l, t, r, b], "output": str(out_path)}


def trim_layer_time(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    start_ms: Optional[int] = None,
    end_ms: Optional[int] = None,
    shift_ms: int = 0,
) -> Dict[str, Any]:
    """Adjust or shift a layer's `startTime` and/or `endTime` in scene XML."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found.")
    old_st = int(float(layer.attrib.get("startTime", 0)))
    old_et = int(float(layer.attrib.get("endTime", old_st + 1000)))
    new_st = max(0, start_ms) if start_ms is not None else max(0, old_st + int(shift_ms))
    new_et = max(new_st + 1, end_ms) if end_ms is not None else max(new_st + 1, old_et + int(shift_ms))
    layer.attrib["startTime"] = str(new_st)
    layer.attrib["endTime"] = str(new_et)
    if new_st > old_st and (layer.tag in ("audio", "embedScene") or "fillVideo" in layer.attrib):
        in_old = int(float(layer.attrib.get("inTime", 0)))
        spd = float(layer.attrib.get("speed", 1.0))
        layer.attrib["inTime"] = str(int(round(in_old + (new_st - old_st) * spd)))
    _write_xml(tree, out_path)
    return {"action": "trim", "layerId": layer_id, "startTime": new_st, "endTime": new_et, "output": str(out_path)}


def copy_layer_style(scene_path: Path, out_path: Path, from_id: int, to_ids: List[int]) -> Dict[str, Any]:
    """Copy fillColor, gradient, path-stroke, border/shadow edges, and blending mode between layers."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, src, _ = _find_layer(root, from_id)
    if src is None:
        raise ValueError(f"Source layer id={from_id} not found.")
    style_tags = ("fillColor", "gradient", "path-stroke", "border", "shadow")
    src_nodes = [copy.deepcopy(el) for el in list(src) if el.tag in style_tags]
    src_blend = src.attrib.get("blending")
    for tid in to_ids:
        _, dst, _ = _find_layer(root, tid)
        if dst is None:
            raise ValueError(f"Target layer id={tid} not found.")
        for old in [el for el in list(dst) if el.tag in style_tags]:
            dst.remove(old)
        for n in src_nodes:
            dst.append(copy.deepcopy(n))
        if src_blend:
            dst.attrib["blending"] = src_blend
    _write_xml(tree, out_path)
    return {"action": "copy-style", "fromId": from_id, "toIds": to_ids, "copiedTags": [n.tag for n in src_nodes], "output": str(out_path)}


def reorder_layer(scene_path: Path, out_path: Path, layer_id: int, position: str) -> Dict[str, Any]:
    """Change layer Z-order (`up`, `down`, `top`, `bottom`, or integer index)."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    parent, layer, idx = _find_layer(root, layer_id)
    if parent is None or layer is None:
        raise ValueError(f"Layer id={layer_id} not found.")
    children = list(parent)
    children.pop(idx)
    pos_l = position.strip().lower()
    if pos_l == "up":
        new_idx = min(len(children), idx + 1)
    elif pos_l == "down":
        new_idx = max(0, idx - 1)
    elif pos_l == "top":
        new_idx = len(children)
    elif pos_l == "bottom":
        new_idx = 0
    else:
        new_idx = max(0, min(len(children), int(pos_l)))
    children.insert(new_idx, layer)
    parent[:] = children
    _write_xml(tree, out_path)
    return {"action": "reorder", "layerId": layer_id, "fromIndex": idx, "toIndex": new_idx, "output": str(out_path)}


def update_layer_flags(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    three_d: Optional[bool] = None,
    hidden: Optional[bool] = None,
    delete: bool = False,
    reset_transform: bool = False,
    label: Optional[str] = None,
    blending: Optional[str] = None,
    locked: Optional[bool] = None,
    clipping_mask: Optional[bool] = None,
) -> Dict[str, Any]:
    """Toggle `threeD`, `hidden`, `locked`, `clippingMask`, `label`, `blending`, reset `<transform>`, or delete a layer."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    parent, layer, idx = _find_layer(root, layer_id)
    if parent is None or layer is None:
        raise ValueError(f"Layer id={layer_id} not found.")
    if delete:
        parent.remove(layer)
        _write_xml(tree, out_path)
        return {"action": "delete", "layerId": layer_id, "output": str(out_path)}
    if label is not None:
        layer.attrib["label"] = str(label)
    if blending is not None:
        if str(blending).strip().lower() in ("", "normal"):
            layer.attrib.pop("blending", None)
        else:
            layer.attrib["blending"] = str(blending)
    for attr_name, flag_val in (("threeD", three_d), ("hidden", hidden), ("locked", locked), ("clippingMask", clipping_mask)):
        if flag_val is not None:
            if flag_val:
                layer.attrib[attr_name] = "true"
            else:
                layer.attrib.pop(attr_name, None)
    if reset_transform:
        w = float(root.attrib.get("width", 1080))
        h = float(root.attrib.get("height", 1080))
        old = layer.find("transform")
        if old is not None:
            layer.remove(old)
        tr = ET.SubElement(layer, "transform")
        ET.SubElement(tr, "location", {"value": f"{w/2:.1f},{h/2:.1f},0.0"})
    _write_xml(tree, out_path)
    return {
        "action": "flags",
        "layerId": layer_id,
        "label": label,
        "blending": blending,
        "threeD": three_d,
        "hidden": hidden,
        "locked": locked,
        "clippingMask": clipping_mask,
        "resetTransform": reset_transform,
        "output": str(out_path),
    }


def delete_layer(scene_path: Path, out_path: Path, layer_id: int) -> Dict[str, Any]:
    """Delete a layer by ID."""
    return update_layer_flags(scene_path, out_path, layer_id, delete=True)


# ---------------------------------------------------------------------------
# 5. Reusable Elements Library (`~/.cache/amx/elements/`)
# ---------------------------------------------------------------------------

ELEMENTS_DIR = Path.home() / ".cache" / "amx" / "elements"


def save_element(scene_path: Path, layer_id: int, name: str, store_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Save a layer or `<embedScene>` group into the reusable Elements library."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found in {scene_path}")
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in name.strip()).strip("_") or f"element_{layer_id}"
    edir = store_dir or ELEMENTS_DIR
    edir.mkdir(parents=True, exist_ok=True)
    out = edir / f"{safe}.xml"
    el_copy = copy.deepcopy(layer)
    t_el = ET.ElementTree(el_copy)
    _write_xml(t_el, out)
    return {"action": "save", "name": safe, "tag": layer.tag, "path": str(out)}


def list_elements(store_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    edir = store_dir or ELEMENTS_DIR
    if not edir.is_dir():
        return []
    out = []
    for fp in sorted(edir.glob("*.xml")):
        try:
            r = ET.parse(fp).getroot()
            out.append({"name": fp.stem, "tag": r.tag, "label": r.attrib.get("label", fp.stem), "path": str(fp)})
        except Exception:
            out.append({"name": fp.stem, "tag": "unknown", "label": fp.stem, "path": str(fp)})
    return out


def insert_element(
    scene_path: Path,
    out_path: Path,
    name: str,
    start_ms: int = 0,
    store_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Insert a saved Element into `scene.xml` at `start_ms` with fresh unique layer IDs."""
    edir = store_dir or ELEMENTS_DIR
    src_fp = edir / f"{name}.xml"
    if not src_fp.is_file():
        raise FileNotFoundError(f"Saved element '{name}' not found in {edir}")
    tree = _load_tree(scene_path)
    root = tree.getroot()
    used_ids = _all_ids(root)
    elem = copy.deepcopy(ET.parse(src_fp).getroot())
    new_id = _reassign_ids_recursive(elem, used_ids)
    old_st = int(float(elem.attrib.get("startTime", 0)))
    old_et = int(float(elem.attrib.get("endTime", old_st + 2000)))
    dur = max(1, old_et - old_st)
    elem.attrib["startTime"] = str(max(0, start_ms))
    elem.attrib["endTime"] = str(max(0, start_ms) + dur)
    root.append(elem)
    _write_xml(tree, out_path)
    return {"action": "insert", "name": name, "newId": new_id, "startTime": max(0, start_ms), "endTime": max(0, start_ms) + dur, "output": str(out_path)}


def delete_element(name: str, store_dir: Optional[Path] = None) -> Dict[str, Any]:
    edir = store_dir or ELEMENTS_DIR
    fp = edir / f"{name}.xml"
    if not fp.is_file():
        raise FileNotFoundError(f"Saved element '{name}' not found in {edir}")
    fp.unlink()
    return {"action": "delete", "name": name, "deleted": True}


# ---------------------------------------------------------------------------
# 6. Alight Motion v5 Parenting Helper (Auto-Orient to Path & Weighted Follow)
# ---------------------------------------------------------------------------

def _eval_bezier_y(x1: float, y1: float, x2: float, y2: float, u: float) -> float:
    x1 = max(0.0, min(1.0, x1))
    x2 = max(0.0, min(1.0, x2))
    lo, hi = 0.0, 1.0
    for _ in range(28):
        s = 0.5 * (lo + hi)
        bx = 3 * (1 - s) ** 2 * s * x1 + 3 * (1 - s) * s ** 2 * x2 + s ** 3
        if bx < u:
            lo = s
        else:
            hi = s
    s = 0.5 * (lo + hi)
    return 3 * (1 - s) ** 2 * s * y1 + 3 * (1 - s) * s ** 2 * y2 + s ** 3


def _sample_location_at(kfs: List[Tuple[float, List[float], Optional[str]]], u: float) -> Tuple[float, float]:
    if u <= kfs[0][0]:
        return kfs[0][1][0], kfs[0][1][1]
    if u >= kfs[-1][0]:
        return kfs[-1][1][0], kfs[-1][1][1]
    for i in range(len(kfs) - 1):
        t0, v0, e0 = kfs[i]
        t1, v1, _ = kfs[i + 1]
        if t0 <= u <= t1:
            span = max(1e-6, t1 - t0)
            frac = (u - t0) / span
            if e0 and e0.startswith("cubicBezier"):
                parts = e0.split()
                if len(parts) >= 5:
                    frac = _eval_bezier_y(float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4]), frac)
            return v0[0] + (v1[0] - v0[0]) * frac, v0[1] + (v1[1] - v0[1]) * frac
    return kfs[-1][1][0], kfs[-1][1][1]


def auto_orient_to_path(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    angle_offset: float = 0.0,
    samples: int = 24,
) -> Dict[str, Any]:
    """Alight Motion v5 Auto-Orient along Motion Path: compute unwrapped tangent `<rotation>` keyframes from `<location>`."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found.")
    tr = layer.find("transform")
    loc = tr.find("location") if tr is not None else None
    if tr is None or loc is None:
        raise ValueError(f"Layer id={layer_id} has no <transform>/<location>.")
    raw_kfs = loc.findall("kf")
    if len(raw_kfs) < 2:
        raise ValueError(f"Layer id={layer_id} needs at least 2 <location> keyframes for auto-orient.")

    kfs: List[Tuple[float, List[float], Optional[str]]] = []
    for k in raw_kfs:
        vec = _parse_vec(k.attrib.get("v", "0,0,0"))
        if vec and len(vec) >= 2:
            kfs.append((float(k.attrib.get("t", 0.0)), vec, k.attrib.get("e")))
    kfs.sort(key=lambda x: x[0])

    n = max(6, min(120, int(samples)))
    eps = 1e-3
    angles: List[Tuple[float, float]] = []
    prev_ang: Optional[float] = None
    acc_ang = 0.0
    for i in range(n + 1):
        u = i / float(n)
        u0, u1 = max(0.0, u - eps), min(1.0, u + eps)
        x0, y0 = _sample_location_at(kfs, u0)
        x1, y1 = _sample_location_at(kfs, u1)
        dx, dy = x1 - x0, y1 - y0
        if math.hypot(dx, dy) < 1e-5:
            ang = prev_ang if prev_ang is not None else angle_offset
        else:
            ang = math.degrees(math.atan2(dy, dx)) + angle_offset
        if prev_ang is None:
            acc_ang = ang
            prev_ang = ang
        else:
            diff = ang - prev_ang
            while diff > 180.0:
                diff -= 360.0
            while diff < -180.0:
                diff += 360.0
            acc_ang += diff
            prev_ang = ang
        angles.append((u, round(acc_ang, 2)))

    old_rot = tr.find("rotation")
    if old_rot is not None:
        tr.remove(old_rot)
    rot_el = ET.SubElement(tr, "rotation")
    for u, deg in angles:
        ET.SubElement(rot_el, "kf", {"t": f"{u:.6f}", "v": f"{deg:.2f}"})

    _write_xml(tree, out_path)
    return {"action": "auto-orient", "layerId": layer_id, "keyframeCount": len(angles), "angleOffset": angle_offset, "output": str(out_path)}


def parent_helper_weights(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    parent_id: int,
    pos_weight: float = 1.0,
    rot_weight: float = 1.0,
    scale_weight: float = 1.0,
    delay_sec: float = 0.0,
) -> Dict[str, Any]:
    """Alight Motion v5 Parenting Helper: weighted/delayed follow via native `<valueLink>` (Position/Rotation/Scale weight + lag)."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found.")
    tr = layer.find("transform")
    if tr is None:
        tr = ET.SubElement(layer, "transform")

    linked: List[str] = []
    if abs(pos_weight) > 1e-4:
        el = tr.find("location")
        if el is None:
            el = ET.SubElement(tr, "location")
        for c in (0, 1):
            ET.SubElement(el, "valueLink", {
                "layer": str(parent_id), "component": str(c), "sourceComponent": str(c),
                "kind": "transform", "property": "location",
                "multiply": f"{pos_weight:.4f}", "add": "0.0", "delay": f"{delay_sec:.4f}", "fallback": "0.0",
            })
        linked.append("location")
    if abs(rot_weight) > 1e-4:
        el = tr.find("rotation")
        if el is None:
            el = ET.SubElement(tr, "rotation")
        ET.SubElement(el, "valueLink", {
            "layer": str(parent_id), "component": "0", "sourceComponent": "0",
            "kind": "transform", "property": "rotation",
            "multiply": f"{rot_weight:.4f}", "add": "0.0", "delay": f"{delay_sec:.4f}", "fallback": "0.0",
        })
        linked.append("rotation")
    if abs(scale_weight) > 1e-4:
        el = tr.find("scale")
        if el is None:
            el = ET.SubElement(tr, "scale")
        for c in (0, 1):
            ET.SubElement(el, "valueLink", {
                "layer": str(parent_id), "component": str(c), "sourceComponent": str(c),
                "kind": "transform", "property": "scale",
                "multiply": f"{scale_weight:.4f}", "add": f"{1.0 - scale_weight:.4f}",
                "delay": f"{delay_sec:.4f}", "fallback": "1.0",
            })
        linked.append("scale")

    _write_xml(tree, out_path)
    return {
        "action": "parent-weight",
        "layerId": layer_id,
        "parentId": parent_id,
        "linked": linked,
        "weights": {"pos": pos_weight, "rot": rot_weight, "scale": scale_weight},
        "delaySec": delay_sec,
        "output": str(out_path),
    }


# ---------------------------------------------------------------------------
# 7. Multi-Layer Discovery & Authoring (list, inspect, add, add-fx)
# ---------------------------------------------------------------------------

def list_layers(scene_path: Path) -> Dict[str, Any]:
    """List all layers (Layer 1, 2, 3, ...) in Z-order, including nested `<embedScene>` children."""
    root = ET.parse(scene_path).getroot()
    items: List[Dict[str, Any]] = []

    def walk(container: ET.Element, depth: int, parent_group_id: Optional[int]) -> None:
        num = 0
        for ch in list(container):
            if ch.tag not in LAYER_TAGS:
                continue
            num += 1
            lid = int(ch.attrib["id"]) if ch.attrib.get("id", "").lstrip("-").isdigit() else 0
            effs = [ef.attrib.get("id", "") for ef in ch.findall("effect")]
            media = ch.attrib.get("fillImage") or ch.attrib.get("fillVideo") or ch.attrib.get("src") or ""
            inner = ch.find("scene") if ch.tag == "embedScene" else None
            child_cnt = sum(1 for x in list(inner) if x.tag in LAYER_TAGS) if inner is not None else 0
            items.append({
                "layerNum": num,
                "depth": depth,
                "groupId": parent_group_id,
                "id": lid,
                "tag": ch.tag,
                "label": ch.attrib.get("label", ""),
                "startMs": int(float(ch.attrib.get("startTime", 0))),
                "endMs": int(float(ch.attrib.get("endTime", 0))),
                "parent": int(ch.attrib["parent"]) if ch.attrib.get("parent", "").lstrip("-").isdigit() else None,
                "blending": ch.attrib.get("blending", "normal"),
                "hidden": ch.attrib.get("hidden", "").lower() == "true",
                "threeD": ch.attrib.get("threeD", "").lower() == "true",
                "media": media or None,
                "effects": effs,
                "childCount": child_cnt,
            })
            if inner is not None:
                walk(inner, depth + 1, lid)

    walk(root, 0, None)
    return {
        "scene": str(scene_path),
        "width": int(float(root.attrib.get("width", 1080))),
        "height": int(float(root.attrib.get("height", 1080))),
        "fps": float(root.attrib.get("fps", 30)),
        "totalTimeMs": int(float(root.attrib.get("totalTime", 0))),
        "layerCount": len(items),
        "layers": items,
    }


def inspect_layer(scene_path: Path, layer_id: int) -> Dict[str, Any]:
    """Return full structured details + XML of a single layer by ID."""
    root = ET.parse(scene_path).getroot()
    _, layer, idx = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found in {scene_path}")

    transform: Dict[str, Any] = {}
    tr = layer.find("transform")
    if tr is not None:
        for ch in list(tr):
            kfs = ch.findall("kf")
            if kfs:
                transform[ch.tag] = {
                    "loop": ch.attrib.get("loop"),
                    "keyframes": [{"t": k.attrib.get("t"), "v": k.attrib.get("v"), "e": k.attrib.get("e")} for k in kfs],
                }
            else:
                transform[ch.tag] = {"value": ch.attrib.get("value")}

    effects = []
    for ef in layer.findall("effect"):
        params = {}
        for p in ef.findall("property"):
            pname = p.attrib.get("name", "")
            kfs = p.findall("kf")
            params[pname] = f"{len(kfs)} kf(s)" if kfs else p.attrib.get("value")
        effects.append({"id": ef.attrib.get("id", ""), "hidden": ef.attrib.get("hidden") == "true", "params": params})

    el_copy = copy.deepcopy(layer)
    if hasattr(ET, "indent"):
        ET.indent(el_copy, space="  ")
    return {
        "id": layer_id,
        "zIndex": idx,
        "tag": layer.tag,
        "attrib": dict(layer.attrib),
        "transform": transform,
        "effects": effects,
        "xml": ET.tostring(el_copy, encoding="unicode"),
    }


ADD_LAYER_KINDS = ("image", "video", "text", "shape", "null", "camera", "audio", "model", "light")


def _resolve_target_container(root: ET.Element, group_id: Optional[int]) -> ET.Element:
    if group_id is None:
        return root
    _, grp, _ = _find_layer(root, int(group_id))
    if grp is None:
        raise ValueError(f"Group layer id={group_id} not found.")
    if grp.tag != "embedScene":
        raise ValueError(f"Layer id={group_id} is <{grp.tag}>, expected <embedScene> for group_id.")
    inner = grp.find("scene")
    if inner is None:
        inner = ET.SubElement(grp, "scene", {
            "title": grp.attrib.get("label", "Group"),
            "width": root.attrib.get("width", "1080"),
            "height": root.attrib.get("height", "1080"),
            "exportWidth": root.attrib.get("width", "1080"),
            "exportHeight": root.attrib.get("height", "1080"),
            "bgcolor": "#00000000",
            "totalTime": root.attrib.get("totalTime", "5000"),
            "fps": root.attrib.get("fps", "30"),
            "retime": "off",
        })
    return inner


def add_layer(
    scene_path: Path,
    out_path: Path,
    kind: str,
    label: Optional[str] = None,
    start_ms: int = 0,
    end_ms: Optional[int] = None,
    src: Optional[str] = None,
    text: Optional[str] = None,
    shape: str = ".rect",
    color: str = "#ffffffff",
    font_path: Optional[str] = None,
    font_family: Optional[str] = None,
    font_size: float = 72.0,
    blending: Optional[str] = None,
    parent_id: Optional[int] = None,
    three_d: bool = False,
    layer_id: Optional[int] = None,
    insert_index: Optional[int] = None,
    gain: float = 1.0,
    fade_in_ms: int = 0,
    fade_out_ms: int = 0,
    keep_pitch: bool = True,
    group_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Add a new layer (image, video, text, shape, null, camera, audio, model, light) directly into `scene.xml`."""
    k = kind.strip().lower()
    if k not in ADD_LAYER_KINDS:
        raise ValueError(f"Unknown layer kind '{kind}'. Choose: {', '.join(ADD_LAYER_KINDS)}")

    tree = _load_tree(scene_path)
    root = tree.getroot()
    used_ids = _all_ids(root)
    new_id = _next_id(used_ids, layer_id)

    w = float(root.attrib.get("width", 1080))
    h = float(root.attrib.get("height", 1080))
    total_ms = int(float(root.attrib.get("totalTime", 5000)))
    st = max(0, int(start_ms))
    et = max(st + 1, int(end_ms) if end_ms is not None else max(st + 1000, total_ms))
    lbl = label or f"{k.capitalize()} {new_id}"

    base_attr: Dict[str, str] = {"id": str(new_id), "label": lbl, "startTime": str(st), "endTime": str(et)}
    if parent_id:
        base_attr["parent"] = str(parent_id)
    if blending and blending != "normal":
        base_attr["blending"] = blending
    if three_d:
        base_attr["threeD"] = "true"

    if k in ("image", "video"):
        if not src:
            raise ValueError(f"--kind {k} requires --src <path>")
        base_attr["fillType"] = "media"
        base_attr["fillImage" if k == "image" else "fillVideo"] = src
        base_attr["mediaFillMode"] = "fill"
        base_attr["s"] = shape or ".rect"
        el = ET.Element("shape", base_attr)
        tr = ET.SubElement(el, "transform")
        ET.SubElement(tr, "location", {"value": f"{w/2:.1f},{h/2:.1f},0.0"})
        ET.SubElement(el, "property", {"name": "size", "type": "vec2", "value": f"{w/2:.1f},{h/2:.1f}"})
    elif k == "shape":
        base_attr["fillType"] = "color"
        base_attr["s"] = shape if shape.startswith(".") else f".{shape}"
        el = ET.Element("shape", base_attr)
        tr = ET.SubElement(el, "transform")
        ET.SubElement(tr, "location", {"value": f"{w/2:.1f},{h/2:.1f},0.0"})
        ET.SubElement(el, "fillColor", {"value": color})
        ET.SubElement(el, "property", {"name": "size", "type": "vec2", "value": f"{min(w, h)*0.22:.1f},{min(w, h)*0.22:.1f}"})
    elif k == "text":
        base_attr["fillType"] = "color"
        base_attr["size"] = f"{font_size:.1f}"
        base_attr["align"] = "center"
        base_attr["wrapWidth"] = f"{int(w * 0.85)}"
        if font_path:
            base_attr["font"] = f"imported?name={Path(font_path).name}"
            base_attr["_fontPath"] = font_path
        if font_family:
            base_attr["_fontFamily"] = font_family
        el = ET.Element("text", base_attr)
        tr = ET.SubElement(el, "transform")
        ET.SubElement(tr, "location", {"value": f"{w/2:.1f},{h/2:.1f},0.0"})
        ET.SubElement(el, "fillColor", {"value": color})
        content = ET.SubElement(el, "content")
        content.text = text or "TITLE"
    elif k == "null":
        el = ET.Element("nullobj", base_attr)
        tr = ET.SubElement(el, "transform")
        ET.SubElement(tr, "location", {"value": f"{w/2:.1f},{h/2:.1f},0.0"})
    elif k == "camera":
        base_attr["type"] = "perspective"
        el = ET.Element("camera", base_attr)
        ET.SubElement(el, "fov", {"value": "45.0"})
        tr = ET.SubElement(el, "transform")
        ET.SubElement(tr, "location", {"value": f"{w/2:.1f},{h/2:.1f},-1250.0"})
        root.attrib["depthOrder"] = "true"
    elif k == "audio":
        if not src:
            raise ValueError("--kind audio requires --src <audio_path>")
        base_attr["src"] = src
        if not keep_pitch:
            base_attr["keepPitch"] = "false"
        if fade_in_ms > 0:
            base_attr["fadeIn"] = str(int(fade_in_ms))
        if fade_out_ms > 0:
            base_attr["fadeOut"] = str(int(fade_out_ms))
        el = ET.Element("audio", base_attr)
        ET.SubElement(el, "gain", {"value": f"{max(0.0, float(gain)):.4f}".rstrip("0").rstrip(".") or "0"})
    elif k == "model":
        if not src:
            raise ValueError("--kind model requires --src <model.glb|model.obj>")
        base_attr["src"] = src
        base_attr["pose"] = "skin"
        el = ET.Element("model", base_attr)
        tr = ET.SubElement(el, "transform")
        ET.SubElement(tr, "location", {"value": f"{w/2:.1f},{h/2:.1f},0.0"})
        ET.SubElement(el, "property", {"name": "size", "type": "float", "value": f"{min(w, h)*0.3:.1f}"})
    elif k == "light":
        base_attr["type"] = "directional"
        el = ET.Element("light", base_attr)
        tr = ET.SubElement(el, "transform")
        ET.SubElement(tr, "location", {"value": f"{w*0.75:.1f},{h*0.2:.1f},-900.0"})
    else:
        raise ValueError(f"Unsupported layer kind: {k}")

    target_container = _resolve_target_container(root, group_id)
    if insert_index is not None:
        idx = max(0, min(len(target_container), int(insert_index)))
        target_container.insert(idx, el)
    else:
        target_container.append(el)

    _write_xml(tree, out_path)
    out_res: Dict[str, Any] = {"action": "add", "kind": k, "id": new_id, "label": lbl, "startTime": st, "endTime": et, "output": str(out_path)}
    if group_id is not None:
        out_res["groupId"] = int(group_id)
    return out_res


_DYNAMIC_PUPPET_PARAM_RE = re.compile(r"^(rest|pin|pinMode|pinWeight)\d+$")


def _validate_effect_params(schema: Dict[str, Any], overrides: Dict[str, Any]) -> None:
    """Strictly reject unknown parameter names for built-in effects so typos never pass silently."""
    valid_ids = [str(p["id"]) for p in schema.get("params") or []]
    if not valid_ids or not overrides:
        return
    valid_set = set(valid_ids)
    is_puppet = str(schema.get("absentId", "")).lower() == "absent.puppet"
    bad = [
        str(k) for k in overrides.keys()
        if str(k) not in valid_set and not (is_puppet and _DYNAMIC_PUPPET_PARAM_RE.match(str(k)))
    ]
    if bad:
        raise ValueError(
            f"Unknown parameter(s) {bad} for effect '{schema['absentId']}'. "
            f"Valid params: {valid_ids}. Inspect with `amx effects --info {schema['absentId']}`."
        )


def add_effect_to_layer(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    effect_query: str,
    params: Optional[Dict[str, str]] = None,
    hidden: Optional[bool] = None,
    locally_applied: Optional[bool] = None,
    apply_to_children: Optional[bool] = None,
) -> Dict[str, Any]:
    """Attach any of the 251 AbsentMotion effects (or AM alias) with valid default + strictly validated overridden params to a layer."""
    from .effects_db import get_effect_schema

    schema = get_effect_schema(effect_query)
    if not schema:
        raise ValueError(f"Effect not found: '{effect_query}'. Search with `amx effects --search <keyword>`.")

    overrides = params or {}
    _validate_effect_params(schema, overrides)

    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found in {scene_path}")

    ef_attrs: Dict[str, str] = {"id": schema["absentId"]}
    if hidden is True:
        ef_attrs["hidden"] = "true"
    if locally_applied is True:
        ef_attrs["locallyApplied"] = "true"
    if apply_to_children is True:
        ef_attrs["applyToChildren"] = "true"
    ef_el = ET.SubElement(layer, "effect", ef_attrs)
    applied: Dict[str, str] = {}
    for p in schema["params"]:
        pid = p["id"]
        ptype = p.get("type", "float")
        val = str(overrides[pid]) if pid in overrides else str(p.get("default", "0"))
        ET.SubElement(ef_el, "property", {"name": pid, "type": ptype, "value": val})
        applied[pid] = val
    for k, v in overrides.items():
        if k not in applied:
            ET.SubElement(ef_el, "property", {"name": k, "type": "float", "value": str(v)})
            applied[k] = str(v)

    ef_idx = len(layer.findall("effect")) - 1
    _write_xml(tree, out_path)
    return {
        "action": "add-fx",
        "layerId": layer_id,
        "effectId": schema["absentId"],
        "effectName": schema["name"],
        "effectIndex": ef_idx,
        "params": applied,
        "output": str(out_path),
    }


def remove_effect_from_layer(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    effect_id: str,
    effect_index: int = 0,
    remove_all: bool = False,
) -> Dict[str, Any]:
    """Remove one matching `<effect>` (by `effect_index`) or all matching effects from a layer."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found in {scene_path}")

    removed_ids: List[str] = []
    if remove_all:
        matches = _find_all_effect_elements(layer, effect_id)
        for ef in matches:
            removed_ids.append(ef.attrib.get("id", ""))
            layer.remove(ef)
    else:
        ef = _find_effect_element(layer, effect_id, effect_index=effect_index)
        if ef is None:
            raise ValueError(f"Effect '{effect_id}' (index={effect_index}) not found on layer id={layer_id}.")
        removed_ids.append(ef.attrib.get("id", ""))
        layer.remove(ef)

    _write_xml(tree, out_path)
    return {"action": "remove-fx", "layerId": layer_id, "removed": removed_ids, "count": len(removed_ids), "output": str(out_path)}


def update_effect_flags(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    effect_id: str,
    effect_index: int = 0,
    hidden: Optional[bool] = None,
    locally_applied: Optional[bool] = None,
    apply_to_children: Optional[bool] = None,
) -> Dict[str, Any]:
    """Toggle `hidden`, `locallyApplied`, or `applyToChildren` attributes on an existing `<effect>`."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found in {scene_path}")
    ef = _find_effect_element(layer, effect_id, effect_index=effect_index)
    if ef is None:
        raise ValueError(f"Effect '{effect_id}' (index={effect_index}) not found on layer id={layer_id}.")

    updated: Dict[str, bool] = {}
    for attr_name, flag_val in (("hidden", hidden), ("locallyApplied", locally_applied), ("applyToChildren", apply_to_children)):
        if flag_val is not None:
            on = bool(flag_val)
            if on:
                ef.attrib[attr_name] = "true"
            else:
                ef.attrib.pop(attr_name, None)
            updated[attr_name] = on

    _write_xml(tree, out_path)
    return {"action": "fx-flags", "layerId": layer_id, "effectId": ef.attrib.get("id", ""), "effectIndex": effect_index, "updated": updated, "output": str(out_path)}


TRANSFORM_CHANNELS = ("location", "scale", "rotation", "opacity", "pivot", "tilt", "skew")
LAYER_ATTR_PROPS = (
    "label", "blending", "src", "fillImage", "fillVideo",
    "align", "wrapWidth", "font", "_fontPath", "_fontFamily",
    "_fontWeight", "_fontItalic", "_fontAxes", "_fontVariation",
    "_letterSpacing", "_lineSpacing",
    "speed", "inTime", "outTime", "loop", "keepPitch", "fadeIn", "fadeOut",
    "mediaFillMode", "s", "pose",
    "pathLayer", "textMetrics", "mixPieces", "noiseId", "blendSource", "retimeLength",
)

AUDIO_FX_DEFAULTS: Dict[str, Dict[str, str]] = {
    "eq": {"lowFreq": "120", "lowGain": "0", "mid1Freq": "400", "mid1Gain": "0", "mid1Q": "1.0", "mid2Freq": "1500", "mid2Gain": "0", "mid2Q": "1.0", "mid3Freq": "5000", "mid3Gain": "0", "mid3Q": "1.0", "highFreq": "10000", "highGain": "0"},
    "lowpass": {"freq": "3500", "slope": "12"},
    "highpass": {"freq": "200", "slope": "12"},
    "reverb": {"wet": "0.35", "room": "0.6"},
    "echo": {"time": "250", "feedback": "0.35", "level": "0.35"},
    "compressor": {"threshold": "-18", "ratio": "4", "attack": "10", "release": "100", "makeup": "2"},
    "gate": {"threshold": "-45", "attack": "5", "release": "100"},
    "highpitch": {"amount": "4"},
    "lowpitch": {"amount": "4"},
    "voice": {"pitch": "0", "bass": "2", "treble": "2", "muffle": "0", "reverb": "0.15"},
    "vibrato": {"rate": "5", "depth": "0.35"},
    "ringmod": {"freq": "100"},
    "bassboost": {"amount": "8", "freq": "110"},
}


def add_audio_effect_to_layer(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    fx_type: str,
    params: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Attach any of the 13 AbsentMotion `<audioEffects><fx type=\"...\"/>` DSP effects to an `<audio>` layer."""
    key = fx_type.strip().lower()
    if key not in AUDIO_FX_DEFAULTS:
        raise ValueError(f"Unknown audio effect '{fx_type}'. Available: {', '.join(AUDIO_FX_DEFAULTS.keys())}")
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found in {scene_path}")
    if layer.tag != "audio":
        raise ValueError(f"Layer id={layer_id} is <{layer.tag}>, expected <audio> for add-audio-fx.")

    rack = layer.find("audioEffects")
    if rack is None:
        rack = ET.SubElement(layer, "audioEffects")

    attrs = {"type": key}
    attrs.update(AUDIO_FX_DEFAULTS[key])
    for k, v in (params or {}).items():
        attrs[str(k)] = str(v)
    ET.SubElement(rack, "fx", attrs)

    _write_xml(tree, out_path)
    return {
        "action": "add-audio-fx",
        "layerId": layer_id,
        "fxType": key,
        "params": {k: v for k, v in attrs.items() if k != "type"},
        "output": str(out_path),
    }


def remove_audio_effect_from_layer(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    fx_type: str,
    fx_index: int = 0,
    remove_all: bool = False,
) -> Dict[str, Any]:
    """Remove one or all matching `<fx type=\"...\"/>` DSP nodes from an `<audio>` layer's `<audioEffects>` rack."""
    key = fx_type.strip().lower()
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found in {scene_path}")
    if layer.tag != "audio":
        raise ValueError(f"Layer id={layer_id} is <{layer.tag}>, expected <audio> for remove-audio-fx.")
    rack = layer.find("audioEffects")
    if rack is None:
        raise ValueError(f"Layer id={layer_id} has no <audioEffects> rack.")

    matches = [fx for fx in rack.findall("fx") if fx.attrib.get("type", "").lower() == key]
    if not matches:
        raise ValueError(f"Audio effect '{fx_type}' not found on layer id={layer_id}.")
    removed = 0
    if remove_all:
        for fx in matches:
            rack.remove(fx)
            removed += 1
    else:
        try:
            target = matches[fx_index]
        except IndexError:
            raise ValueError(f"Audio effect '{fx_type}' index={fx_index} out of range on layer id={layer_id}.")
        rack.remove(target)
        removed = 1

    _write_xml(tree, out_path)
    return {"action": "remove-audio-fx", "layerId": layer_id, "fxType": key, "removed": removed, "output": str(out_path)}


def _apply_model_materials(layer: ET.Element, materials: List[Dict[str, Any]]) -> List[int]:
    """Apply or remove `<material index=\"N\" [picture=\"...\"] [tint=\"#AARRGGBB\"]/>` overrides on a 3D `<model>` layer (`scene.cpp:588-596`)."""
    if layer.tag != "model":
        raise ValueError(f"Material overrides require a <model> layer, got <{layer.tag}>.")
    touched: List[int] = []
    for spec in materials:
        if not isinstance(spec, dict):
            continue
        idx = int(spec.get("index", 0))
        existing = [m for m in layer.findall("material") if m.attrib.get("index") == str(idx)]
        if spec.get("remove"):
            for m in existing:
                layer.remove(m)
            touched.append(idx)
            continue
        mat_el = existing[0] if existing else ET.SubElement(layer, "material", {"index": str(idx)})
        if spec.get("picture") is not None or spec.get("texture") is not None:
            pic = str(spec.get("picture", spec.get("texture")))
            if pic:
                mat_el.attrib["picture"] = pic
            else:
                mat_el.attrib.pop("picture", None)
        if spec.get("tint") is not None:
            t_val = str(spec["tint"])
            if t_val:
                mat_el.attrib["tint"] = _norm_argb(t_val)
            else:
                mat_el.attrib.pop("tint", None)
        touched.append(idx)
    return touched


def _bezier_expr(vals: List[float]) -> str:
    return f"cubicBezier {vals[0]} {vals[1]} {vals[2]} {vals[3]}"


def _resolve_easing_value(easing: Optional[str], t: float) -> Optional[str]:
    if not easing:
        return None
    raw = easing.strip()
    if not raw:
        return None
    low = raw.lower()
    if ":" in low:
        pname, phase = low.split(":", 1)
        if pname in KEYFLOW_PRESETS and phase in ("arrive", "depart"):
            return _bezier_expr(compute_keyflow_mirror(*KEYFLOW_PRESETS[pname])[phase])
    if low in KEYFLOW_PRESETS:
        phase = "arrive" if t < 0.5 else "depart"
        return _bezier_expr(compute_keyflow_mirror(*KEYFLOW_PRESETS[low])[phase])
    return raw


def _find_all_effect_elements(layer: ET.Element, effect_id: str) -> List[ET.Element]:
    q = effect_id.strip().lower()
    if not q:
        return []
    effects = layer.findall("effect")
    exact = [ef for ef in effects if ef.attrib.get("id", "").lower() == q or ef.attrib.get("id", "").lower().endswith("." + q)]
    if exact:
        return exact
    try:
        from .effects_db import get_effect_schema
        schema = get_effect_schema(effect_id)
        if schema:
            target_id = schema["absentId"].lower()
            by_schema = [ef for ef in effects if ef.attrib.get("id", "").lower() == target_id]
            if by_schema:
                return by_schema
    except Exception:
        pass
    return [ef for ef in effects if q in ef.attrib.get("id", "").lower()]


def _find_effect_element(layer: ET.Element, effect_id: str, effect_index: int = 0) -> Optional[ET.Element]:
    matches = _find_all_effect_elements(layer, effect_id)
    if not matches:
        return None
    try:
        return matches[effect_index]
    except IndexError:
        return None


def _guess_prop_type(value: str, prop: str) -> str:
    s = value.strip()
    if s.startswith("#") and len(s) in (7, 9):
        return "color"
    if s.lower() in ("true", "false"):
        return "bool"
    if "," in s:
        n = len([x for x in s.split(",") if x.strip()])
        return "vec3" if n >= 3 else "vec2"
    if prop in ("color", "fillColor", "tint"):
        return "color"
    return "float"


def _norm_argb(val: str) -> str:
    s = str(val).strip()
    if s.startswith("#") and len(s) == 7:
        return "#ff" + s[1:]
    return s


def _ensure_camera_block(layer: ET.Element, block: str, defaults: Dict[str, str], enable_if_new: bool = True) -> ET.Element:
    el = layer.find(block)
    if el is None:
        el = ET.SubElement(layer, block, {"enabled": "true" if enable_if_new else "false"})
    for child_tag, def_val in defaults.items():
        if el.find(child_tag) is None:
            ET.SubElement(el, child_tag, {"value": def_val})
    return el


_CAMERA_SUBPROP_MAP: Dict[str, Tuple[str, str]] = {
    "focus-blur.strength": ("focus-blur", "strength"),
    "focus-blur/strength": ("focus-blur", "strength"),
    "focus_blur.strength": ("focus-blur", "strength"),
    "focus_strength": ("focus-blur", "strength"),
    "focus-blur.depth-of-field": ("focus-blur", "depth-of-field"),
    "focus-blur/depth-of-field": ("focus-blur", "depth-of-field"),
    "focus-blur.dof": ("focus-blur", "depth-of-field"),
    "focus-blur/dof": ("focus-blur", "depth-of-field"),
    "focus_blur.depth_of_field": ("focus-blur", "depth-of-field"),
    "focus_blur.dof": ("focus-blur", "depth-of-field"),
    "focus_dof": ("focus-blur", "depth-of-field"),
    "focus-blur.distance": ("focus-blur", "distance"),
    "focus-blur/distance": ("focus-blur", "distance"),
    "focus_blur.distance": ("focus-blur", "distance"),
    "focus_distance": ("focus-blur", "distance"),
    "fog.color": ("fog", "color"),
    "fog/color": ("fog", "color"),
    "fog_color": ("fog", "color"),
    "fog.near-z": ("fog", "near-z"),
    "fog/near-z": ("fog", "near-z"),
    "fog.near": ("fog", "near-z"),
    "fog/near": ("fog", "near-z"),
    "fog.start": ("fog", "near-z"),
    "fog_near": ("fog", "near-z"),
    "fog_near_z": ("fog", "near-z"),
    "fog.far-z": ("fog", "far-z"),
    "fog/far-z": ("fog", "far-z"),
    "fog.far": ("fog", "far-z"),
    "fog/far": ("fog", "far-z"),
    "fog.end": ("fog", "far-z"),
    "fog_far": ("fog", "far-z"),
    "fog_far_z": ("fog", "far-z"),
}

_FOCUS_BLUR_DEFAULTS = {"strength": "0.22", "depth-of-field": "280.0", "distance": "1250.0"}
_FOG_DEFAULTS = {"color": "#ff000000", "near-z": "1250.0", "far-z": "3750.0"}


_STYLE_SUBPROP_RE = re.compile(
    r"^(path-stroke|stroke|border|shadow)(?:\[(\d+)\])?[./](color|size|width|opacity|hardness|offset)$",
    re.I,
)


def _ensure_style_block(layer: ET.Element, block: str, index: int = 0) -> ET.Element:
    tag = "path-stroke" if block in ("path-stroke", "stroke") else block
    existing = layer.findall(tag)
    if tag == "border":
        while len(existing) <= max(0, index):
            bd = ET.SubElement(layer, "border", {"enabled": "true", "direction": "outside"})
            ET.SubElement(bd, "color", {"value": "#ffffffff"})
            ET.SubElement(bd, "size", {"value": "6.0"})
            ET.SubElement(bd, "opacity", {"value": "1.0"})
            ET.SubElement(bd, "hardness", {"value": "1.0"})
            ET.SubElement(bd, "offset", {"value": "0.0,0.0"})
            existing.append(bd)
        return existing[index]
    if existing:
        return existing[0]
    if tag == "path-stroke":
        ps = ET.SubElement(layer, "path-stroke", {"enabled": "true", "direction": "centered", "cap": "round", "join": "round"})
        ET.SubElement(ps, "color", {"value": "#ffffffff"})
        ET.SubElement(ps, "size", {"value": "6.0"})
        return ps
    sd = ET.SubElement(layer, "shadow", {"enabled": "true", "direction": "outside"})
    ET.SubElement(sd, "color", {"value": "#ff000000"})
    ET.SubElement(sd, "size", {"value": "20.0"})
    ET.SubElement(sd, "opacity", {"value": "0.65"})
    ET.SubElement(sd, "hardness", {"value": "0.4"})
    ET.SubElement(sd, "offset", {"value": "0.0,8.0"})
    return sd


def _resolve_or_create_prop_el(
    layer: ET.Element,
    prop: str,
    value_hint: str,
    effect_id: Optional[str] = None,
    prop_type: Optional[str] = None,
    effect_index: int = 0,
) -> Tuple[ET.Element, str]:
    p = prop.strip()
    if effect_id:
        ef = _find_effect_element(layer, effect_id, effect_index=effect_index)
        if ef is None:
            raise ValueError(f"Effect '{effect_id}' (index={effect_index}) not found on layer id={layer.attrib.get('id')}.")
        for el in ef.findall("property"):
            if el.attrib.get("name") == p:
                return el, f"effect:{ef.attrib.get('id')}[{effect_index}].{p}"
        from .effects_db import get_effect_schema
        ef_schema = get_effect_schema(ef.attrib.get("id", ""))
        if ef_schema and ef_schema.get("params"):
            _validate_effect_params(ef_schema, {p: value_hint})
            schema_type = next((sp.get("type") for sp in ef_schema["params"] if sp["id"] == p), None)
            ptype = prop_type or schema_type or _guess_prop_type(value_hint, p)
        else:
            ptype = prop_type or _guess_prop_type(value_hint, p)
        el = ET.SubElement(ef, "property", {"name": p, "type": ptype})
        return el, f"effect:{ef.attrib.get('id')}[{effect_index}].{p}"

    cam_key = _CAMERA_SUBPROP_MAP.get(p.lower())
    if cam_key is not None:
        block, child_tag = cam_key
        defaults = _FOCUS_BLUR_DEFAULTS if block == "focus-blur" else _FOG_DEFAULTS
        blk_el = _ensure_camera_block(layer, block, defaults, enable_if_new=True)
        if blk_el.attrib.get("enabled") == "false":
            blk_el.attrib["enabled"] = "true"
        ch = blk_el.find(child_tag)
        if ch is None:
            ch = ET.SubElement(blk_el, child_tag)
        return ch, f"{block}.{child_tag}"

    sm = _STYLE_SUBPROP_RE.match(p)
    if sm:
        blk_raw = sm.group(1).lower()
        idx_val = int(sm.group(2)) if sm.group(2) is not None else 0
        child_raw = sm.group(3).lower()
        child_tag = "size" if child_raw == "width" else child_raw
        blk_el = _ensure_style_block(layer, blk_raw, index=idx_val)
        ch = blk_el.find(child_tag)
        if ch is None:
            ch = ET.SubElement(blk_el, child_tag)
        desc_blk = f"{blk_el.tag}[{idx_val}]" if blk_el.tag == "border" and idx_val > 0 else blk_el.tag
        return ch, f"{desc_blk}.{child_tag}"

    if p in TRANSFORM_CHANNELS:
        tr = layer.find("transform")
        if tr is None:
            tr = ET.SubElement(layer, "transform")
        ch = tr.find(p)
        if ch is None:
            ch = ET.SubElement(tr, p)
        return ch, f"transform.{p}"

    if p in ("fillColor", "color"):
        fc = layer.find("fillColor")
        if fc is None:
            fc = ET.SubElement(layer, "fillColor")
        return fc, "fillColor"

    if p in ("fov", "gain"):
        sub = layer.find(p)
        if sub is None:
            sub = ET.SubElement(layer, p)
        return sub, p

    for el in layer.findall("property"):
        if el.attrib.get("name") == p:
            return el, f"property.{p}"

    for ef in layer.findall("effect"):
        for el in ef.findall("property"):
            if el.attrib.get("name") == p:
                return el, f"effect:{ef.attrib.get('id')}.{p}"

    ptype = prop_type or _guess_prop_type(value_hint, p)
    el = ET.SubElement(layer, "property", {"name": p, "type": ptype})
    return el, f"property.{p}"


def set_layer_property(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    prop: str,
    value: str,
    effect_id: Optional[str] = None,
    prop_type: Optional[str] = None,
    effect_index: int = 0,
) -> Dict[str, Any]:
    """Set a static property on an existing layer: transform channel, text content, fillColor, camera focus-blur/fog, style sub-prop, attribute, or effect param."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found in {scene_path}")

    p = prop.strip()
    pl = p.lower()
    val = str(value)

    if not effect_id and pl in ("focus-blur.enabled", "focus-blur/enabled", "focus_blur.enabled"):
        on = val.strip().lower() not in ("false", "0", "no", "off")
        blk = _ensure_camera_block(layer, "focus-blur", _FOCUS_BLUR_DEFAULTS, enable_if_new=on)
        blk.attrib["enabled"] = "true" if on else "false"
        val = blk.attrib["enabled"]
        target_desc = "focus-blur.enabled"
    elif not effect_id and pl in ("fog.enabled", "fog/enabled"):
        on = val.strip().lower() not in ("false", "0", "no", "off")
        blk = _ensure_camera_block(layer, "fog", _FOG_DEFAULTS, enable_if_new=on)
        blk.attrib["enabled"] = "true" if on else "false"
        val = blk.attrib["enabled"]
        target_desc = "fog.enabled"
    elif not effect_id and p in ("text", "content"):
        c = layer.find("content")
        if c is None:
            c = ET.SubElement(layer, "content")
        c.text = val
        target_desc = "content"
    elif not effect_id and (p in LAYER_ATTR_PROPS or (p == "size" and layer.tag == "text") or (p == "type" and layer.tag in ("camera", "light"))):
        layer.attrib[p] = val
        target_desc = f"attr.{p}"
    else:
        if not effect_id and (pl.endswith(".color") or pl.endswith("/color") or pl in ("fog_color", "fillcolor", "color")):
            val = _norm_argb(val)
        el, target_desc = _resolve_or_create_prop_el(layer, p, val, effect_id=effect_id, prop_type=prop_type, effect_index=effect_index)
        for kf in list(el.findall("kf")):
            el.remove(kf)
        el.attrib["value"] = val

    _write_xml(tree, out_path)
    return {
        "action": "set",
        "layerId": layer_id,
        "target": target_desc,
        "value": val,
        "output": str(out_path),
    }


def set_layer_keyframe(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    prop: str,
    t: float,
    value: str,
    easing: Optional[str] = None,
    effect_id: Optional[str] = None,
    prop_type: Optional[str] = None,
    clear: bool = False,
    effect_index: int = 0,
) -> Dict[str, Any]:
    """Add or update a sorted `<kf t=\"...\" v=\"...\" [e=\"...\"]/>` on any layer transform, camera, style, or effect property."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found in {scene_path}")

    tn = max(0.0, min(1.0, float(t)))
    val = str(value)
    pl = prop.strip().lower()
    if not effect_id and (pl.endswith(".color") or pl.endswith("/color") or pl in ("fog_color", "fillcolor", "color")):
        val = _norm_argb(val)
    ease_str = _resolve_easing_value(easing, tn)

    el, target_desc = _resolve_or_create_prop_el(layer, prop, val, effect_id=effect_id, prop_type=prop_type, effect_index=effect_index)
    el.attrib.pop("value", None)

    if clear:
        for old_kf in list(el.findall("kf")):
            el.remove(old_kf)

    existing_kfs = list(el.findall("kf"))
    non_kfs = [ch for ch in list(el) if ch.tag != "kf"]
    matched = None
    for kf in existing_kfs:
        try:
            kt = float(kf.attrib.get("t", -1.0))
        except ValueError:
            kt = -1.0
        if abs(kt - tn) < 1e-4:
            matched = kf
            break

    if matched is not None:
        matched.attrib["t"] = f"{tn:.6f}"
        matched.attrib["v"] = val
        if ease_str:
            matched.attrib["e"] = ease_str
        elif easing is not None and easing.strip() == "":
            matched.attrib.pop("e", None)
    else:
        attr: Dict[str, str] = {"t": f"{tn:.6f}", "v": val}
        if ease_str:
            attr["e"] = ease_str
        existing_kfs.append(ET.Element("kf", attr))

    existing_kfs.sort(key=lambda k: float(k.attrib.get("t", 0.0)))
    el[:] = existing_kfs + non_kfs

    _write_xml(tree, out_path)
    return {
        "action": "set-kf",
        "layerId": layer_id,
        "target": target_desc,
        "t": round(tn, 6),
        "value": val,
        "easing": ease_str,
        "keyframeCount": len(existing_kfs),
        "output": str(out_path),
    }


CREATE_RES_PRESETS: Dict[str, Tuple[int, int]] = {
    "720p": (1280, 720),
    "1080p": (1920, 1080),
    "1440p": (2560, 1440),
    "4k": (3840, 2160),
    "square-720": (720, 720),
    "square": (1080, 1080),
    "square-1080": (1080, 1080),
    "square-1440": (1440, 1440),
    "vertical": (1080, 1920),
    "tiktok": (1080, 1920),
    "reels": (1080, 1920),
    "shorts": (1080, 1920),
    "vertical-4k": (2160, 3840),
    "4:3": (1440, 1080),
    "4:5": (1080, 1350),
}


def _natural_sort_key(p: Path) -> List[Any]:
    import re
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", p.name)]


def create_project(
    target: Path,
    title: Optional[str] = None,
    res: Optional[str] = None,
    width: int = 1080,
    height: int = 1080,
    fps: int = 30,
    dur_sec: float = 10.0,
    bg_color: str = "#ff141210",
    camera3d: bool = False,
    null_rig: bool = True,
    audio: Optional[str] = None,
    media: Optional[List[str]] = None,
    media_dir: Optional[Path] = None,
    text: Optional[str] = None,
    beats_ms: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """Create a complete project folder (`<dir>/scene.xml` + `assets/`) or `.xml` file with optional starter media/audio/text layers.

    If `media_dir` is given, automatically imports ALL image/video/audio assets in natural sorted order
    (e.g. `foto1.png`, `foto2.png`, `foto3.png`, `foto4.png`, `audio.mp3`).
    """
    from .editing_tools import VIDEO_EXTS, generate_scene_xml
    from .media_tools import IMAGE_EXTS

    AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}

    if res:
        rk = res.strip().lower()
        if rk not in CREATE_RES_PRESETS:
            raise ValueError(f"Unknown --res '{res}'. Available: {', '.join(CREATE_RES_PRESETS.keys())}")
        width, height = CREATE_RES_PRESETS[rk]

    t_path = Path(target)
    if t_path.suffix.lower() == ".xml":
        scene_xml = t_path
        project_dir = t_path.parent
        assets_dir: Optional[Path] = None
        proj_title = title or t_path.stem
    else:
        project_dir = t_path
        assets_dir = t_path / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)
        scene_xml = t_path / "scene.xml"
        proj_title = title or t_path.name

    media_list = list(media or [])
    audio_list: List[str] = [audio] if audio else []
    if media_dir:
        mdir = Path(media_dir)
        if not mdir.is_dir():
            raise FileNotFoundError(f"Media directory not found: {mdir}")
        for fp in sorted(mdir.iterdir(), key=_natural_sort_key):
            if not fp.is_file():
                continue
            ext = fp.suffix.lower()
            if ext in IMAGE_EXTS or ext in VIDEO_EXTS:
                media_list.append(str(fp))
            elif ext in AUDIO_EXTS:
                audio_list.append(str(fp))

    generate_scene_xml(
        scene_xml,
        title=proj_title,
        width=width,
        height=height,
        fps=fps,
        dur_sec=dur_sec,
        bg_color=bg_color,
        camera3d=camera3d,
        null_rig=null_rig,
        beats_ms=beats_ms,
    )

    total_ms = max(100, int(round(dur_sec * 1000)))
    layers_added: List[Dict[str, Any]] = []

    if media_list:
        n = len(media_list)
        seg_ms = max(100, total_ms // n)
        for idx, mpath in enumerate(media_list):
            ext = Path(mpath).suffix.lower()
            kind = "video" if ext in VIDEO_EXTS else "image"
            st = idx * seg_ms
            et = total_ms if idx == n - 1 else (idx + 1) * seg_ms
            res_l = add_layer(
                scene_xml, scene_xml, kind=kind, label=Path(mpath).stem or f"Clip {idx + 1}",
                start_ms=st, end_ms=et, src=mpath,
            )
            layers_added.append({"id": res_l["id"], "kind": kind, "src": mpath, "startMs": st, "endMs": et})

    if text:
        res_t = add_layer(
            scene_xml, scene_xml, kind="text", label="Title",
            start_ms=0, end_ms=total_ms, text=text,
        )
        layers_added.append({"id": res_t["id"], "kind": "text", "text": text, "startMs": 0, "endMs": total_ms})

    for a_idx, apath in enumerate(audio_list, 1):
        res_a = add_layer(
            scene_xml, scene_xml, kind="audio", label=Path(apath).stem or f"Audio {a_idx}",
            start_ms=0, end_ms=total_ms, src=apath,
        )
        layers_added.append({"id": res_a["id"], "kind": "audio", "src": apath, "startMs": 0, "endMs": total_ms})

    return {
        "projectDir": str(project_dir),
        "sceneXml": str(scene_xml),
        "assetsDir": str(assets_dir) if assets_dir else None,
        "title": proj_title,
        "width": width,
        "height": height,
        "fps": fps,
        "durSec": dur_sec,
        "camera3d": camera3d,
        "layersAdded": layers_added,
    }


def _add_captions_bulk(scene_path: Path, out_path: Path, op: Dict[str, Any]) -> Dict[str, Any]:
    """Create many kinetic typography/lyric layers in a single XML pass (with optional 2-layer crisp outline, backdrop flash, motion preset, and validated effects)."""
    import json
    from .effects_db import get_effect_schema

    items = list(op.get("items") or [])
    if op.get("lyrics_file"):
        lp = Path(op["lyrics_file"])
        raw = json.loads(lp.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            raw = raw.get("lines") or raw.get("cues") or raw.get("words") or raw.get("segments") or []
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            txt = entry.get("text") or entry.get("word") or entry.get("line") or ""
            st = entry.get("startMs") if "startMs" in entry else entry.get("start_ms")
            et = entry.get("endMs") if "endMs" in entry else entry.get("end_ms")
            if st is None and "start" in entry:
                st = int(round(float(entry["start"]) * 1000))
            if et is None and "end" in entry:
                et = int(round(float(entry["end"]) * 1000))
            if txt and st is not None and et is not None:
                items.append({"start_ms": int(st), "end_ms": int(et), "text": str(txt)})

    if not items:
        raise ValueError("add-captions requires non-empty 'items' or 'lyrics_file'.")

    tree = _load_tree(scene_path)
    root = tree.getroot()
    used = _all_ids(root)
    group_id = int(op["group_id"]) if op.get("group_id") is not None else None
    target_container = _resolve_target_container(root, group_id)
    w = float(root.attrib.get("width", "1080"))
    h = float(root.attrib.get("height", "1080"))
    total_ms = int(float(root.attrib.get("totalTime", "10000")))

    def_font = str(op.get("font") or "")
    def_size = float(op.get("font_size", 24.0))
    def_color = str(op.get("color", "#ffffffff"))
    def_align = str(op.get("align", "center"))
    def_wrap = float(op.get("wrap_width", w * 0.85))
    def_x = op.get("x")
    def_y = op.get("y")
    def_z = float(op.get("z", 0.0))
    def_3d = bool(op.get("three_d", False))
    def_parent = op.get("parent_id")
    def_motion = op.get("motion")
    def_kf = str(op.get("keyflow", "silk"))
    def_dur_frac = float(op.get("dur_frac", 0.35))
    def_outline_color = op.get("outline_color")
    def_outline_width = float(op.get("outline_width", 8.0))
    def_bg_color = op.get("bg_color")
    def_effects = list(op.get("effects") or [])
    kf_info = compute_keyflow_mirror(*KEYFLOW_PRESETS.get(def_kf.lower(), KEYFLOW_PRESETS["silk"]))
    arrive_e = _bezier_expr(kf_info["arrive"])
    depart_e = _bezier_expr(kf_info["depart"])

    created_ids: List[int] = []
    for idx, item in enumerate(items):
        st = int(item.get("start_ms", item.get("startMs", 0)))
        et = int(item.get("end_ms", item.get("endMs", min(total_ms, st + 600))))
        if et <= st:
            et = st + 100
        text_val = str(item.get("text", ""))
        lbl = str(item.get("label") or f"Caption {idx + 1}: {text_val[:18]}")
        color = str(item.get("color", def_color))
        fsize = float(item.get("font_size", item.get("size", def_size)))
        font = str(item.get("font", def_font))
        align = str(item.get("align", def_align))
        wrap_w = float(item.get("wrap_width", def_wrap))
        parent_id = item.get("parent_id", def_parent)
        is_3d = bool(item.get("three_d", def_3d))
        lz = float(item.get("z", def_z))
        # Relative (0,0) when parented, canvas center otherwise
        if item.get("x") is not None:
            lx = float(item["x"])
        elif def_x is not None:
            lx = float(def_x)
        else:
            lx = 0.0 if parent_id is not None else w / 2.0
        if item.get("y") is not None:
            ly = float(item["y"])
        elif def_y is not None:
            ly = float(def_y)
        else:
            ly = 0.0 if parent_id is not None else h / 2.0

        # Optional per-segment full-frame background card (great for monochrome invert flips)
        bg_c = item.get("bg_color", def_bg_color)
        if bg_c:
            bg_id = _next_id(used)
            bg_el = ET.SubElement(
                target_container,
                "shape",
                {
                    "id": str(bg_id),
                    "label": f"BG {idx + 1}",
                    "startTime": str(st),
                    "endTime": str(et),
                    "fillType": "color",
                    "s": ".rect",
                },
            )
            bg_tr = ET.SubElement(bg_el, "transform")
            ET.SubElement(bg_tr, "location", {"value": f"{w/2:.1f},{h/2:.1f},0.0"})
            ET.SubElement(bg_el, "fillColor", {"value": str(bg_c)})
            ET.SubElement(bg_el, "property", {"name": "size", "type": "vec2", "value": f"{w/2:.1f},{h/2:.1f}"})

        def _make_text_node(lid: int, node_label: str, is_outline: bool = False) -> ET.Element:
            attrs: Dict[str, str] = {
                "id": str(lid),
                "label": node_label,
                "startTime": str(st),
                "endTime": str(et),
                "fillType": "color",
                "size": f"{fsize:.2f}",
                "align": align,
                "wrapWidth": f"{wrap_w:.1f}",
            }
            if parent_id is not None:
                attrs["parent"] = str(parent_id)
            if is_3d or abs(lz) > 1e-3:
                attrs["threeD"] = "true"
            if font:
                if font.endswith((".ttf", ".otf")) or "/" in font or "\\" in font:
                    attrs["_fontPath"] = font
                else:
                    attrs["font"] = font
            t_el = ET.SubElement(target_container, "text", attrs)
            c_el = ET.SubElement(t_el, "content")
            c_el.text = text_val
            ET.SubElement(t_el, "fillColor", {"value": str(item.get("outline_color", def_outline_color)) if is_outline else color})
            if is_outline:
                ps = ET.SubElement(t_el, "path-stroke", {"enabled": "true", "direction": "centered", "cap": "round", "join": "round"})
                ET.SubElement(ps, "color", {"value": str(item.get("outline_color", def_outline_color))})
                ET.SubElement(ps, "size", {"value": f"{float(item.get('outline_width', def_outline_width)):.1f}"})
            tr = ET.SubElement(t_el, "transform")
            ET.SubElement(tr, "location", {"value": f"{lx:.2f},{ly:.2f},{lz:.2f}"})

            # Apply optional motion preset with destination-keyframe easing
            mp = (item.get("motion", def_motion) or "").strip().lower()
            df = max(0.1, min(0.9, float(item.get("dur_frac", def_dur_frac))))
            if mp:
                item_kf_name = str(item.get("keyflow", def_kf)).lower()
                ikf = compute_keyflow_mirror(*KEYFLOW_PRESETS.get(item_kf_name, KEYFLOW_PRESETS["silk"]))
                arr = _bezier_expr(ikf["arrive"])
                dep = _bezier_expr(ikf["depart"])

                def _kfs(tag: str, pts: List[Tuple[float, str, Optional[str]]]) -> None:
                    old = tr.find(tag)
                    if old is not None:
                        tr.remove(old)
                    ch = ET.SubElement(tr, tag)
                    for kt, kv, ke in pts:
                        ka = {"t": f"{kt:.6f}", "v": kv}
                        if ke:
                            ka["e"] = ke
                        ET.SubElement(ch, "kf", ka)

                if mp == "pop-in":
                    pop_e = _bezier_expr(compute_keyflow_mirror(*KEYFLOW_PRESETS["elastic"])["arrive"])
                    _kfs("scale", [(0.0, "0.68,0.68", None), (df, "1.0,1.0", pop_e), (1.0, "1.0,1.0", None)])
                    _kfs("opacity", [(0.0, "0.0", None), (df * 0.5, "1.0", arr), (1.0, "1.0", None)])
                elif mp == "zoom-in":
                    _kfs("scale", [(0.0, "1.42,1.42", None), (df, "1.0,1.0", arr), (1.0, "1.0,1.0", None)])
                elif mp == "zoom-out":
                    _kfs("scale", [(0.0, "1.0,1.0", None), (1.0 - df, "1.0,1.0", None), (1.0, "1.42,1.42", dep)])
                elif mp == "slide-up":
                    _kfs("location", [(0.0, f"{lx:.1f},{ly + h*0.18:.1f},{lz:.1f}", None), (df, f"{lx:.1f},{ly:.1f},{lz:.1f}", arr), (1.0, f"{lx:.1f},{ly:.1f},{lz:.1f}", None)])
                elif mp == "slide-down":
                    _kfs("location", [(0.0, f"{lx:.1f},{ly - h*0.18:.1f},{lz:.1f}", None), (df, f"{lx:.1f},{ly:.1f},{lz:.1f}", arr), (1.0, f"{lx:.1f},{ly:.1f},{lz:.1f}", None)])
                elif mp == "slide-left":
                    _kfs("location", [(0.0, f"{lx + w*0.25:.1f},{ly:.1f},{lz:.1f}", None), (df, f"{lx:.1f},{ly:.1f},{lz:.1f}", arr), (1.0, f"{lx:.1f},{ly:.1f},{lz:.1f}", None)])
                elif mp == "slide-right":
                    _kfs("location", [(0.0, f"{lx - w*0.25:.1f},{ly:.1f},{lz:.1f}", None), (df, f"{lx:.1f},{ly:.1f},{lz:.1f}", arr), (1.0, f"{lx:.1f},{ly:.1f},{lz:.1f}", None)])
                elif mp == "fade-in":
                    _kfs("opacity", [(0.0, "0.0", None), (df, "1.0", arr), (1.0, "1.0", None)])
                elif mp == "whip-left":
                    wh = compute_keyflow_mirror(*KEYFLOW_PRESETS["whip"])
                    _kfs("location", [(0.0, f"{lx + w*0.7:.1f},{ly:.1f},{lz:.1f}", None), (0.45, f"{lx:.1f},{ly:.1f},{lz:.1f}", _bezier_expr(wh["arrive"])), (1.0, f"{lx - w*0.7:.1f},{ly:.1f},{lz:.1f}", _bezier_expr(wh["depart"]))])
                elif mp == "whip-right":
                    wh = compute_keyflow_mirror(*KEYFLOW_PRESETS["whip"])
                    _kfs("location", [(0.0, f"{lx - w*0.7:.1f},{ly:.1f},{lz:.1f}", None), (0.45, f"{lx:.1f},{ly:.1f},{lz:.1f}", _bezier_expr(wh["arrive"])), (1.0, f"{lx + w*0.7:.1f},{ly:.1f},{lz:.1f}", _bezier_expr(wh["depart"]))])

            # Attach validated effects (shared + per-item)
            for ef_spec in def_effects + list(item.get("effects") or []):
                eid = ef_spec.get("effect") or ef_spec.get("id")
                if not eid:
                    continue
                schema = get_effect_schema(str(eid))
                if not schema:
                    raise ValueError(f"Unknown effect '{eid}' in add-captions item #{idx + 1}. Use `amx effects --search`.")
                overrides = ef_spec.get("params") or {}
                _validate_effect_params(schema, overrides)
                ef_el = ET.SubElement(t_el, "effect", {"id": schema["absentId"]})
                applied_p = set()
                for sp in schema["params"]:
                    pid = sp["id"]
                    val = str(overrides[pid]) if pid in overrides else str(sp.get("default", "0"))
                    ET.SubElement(ef_el, "property", {"name": pid, "type": sp.get("type", "float"), "value": val})
                    applied_p.add(pid)
                for k, v in overrides.items():
                    if k not in applied_p:
                        ET.SubElement(ef_el, "property", {"name": k, "type": "float", "value": str(v)})
            return t_el

        # Two-layer crisp outline stack (outline underneath, fill on top)
        if item.get("outline_color", def_outline_color):
            out_id = _next_id(used)
            _make_text_node(out_id, f"{lbl} (Outline)", is_outline=True)
        tid = _next_id(used)
        _make_text_node(tid, lbl, is_outline=False)
        created_ids.append(tid)

    _write_xml(tree, out_path)
    return {
        "action": "add-captions",
        "count": len(created_ids),
        "ids": created_ids,
        "id": created_ids[-1] if created_ids else None,
        "output": str(out_path),
    }


def _apply_layer_styles(layer: ET.Element, op: Dict[str, Any]) -> List[str]:
    """Apply full AbsentMotion layer styles (corner_radius, fill_type, gradient, path-stroke, border, shadow) matching styles.cpp."""
    applied: List[str] = []

    if op.get("corner_radius") is not None:
        cr = float(op["corner_radius"])
        if layer.tag == "shape" and layer.attrib.get("s", ".rect") == ".rect":
            layer.attrib["s"] = ".roundrect"
        cr_el = None
        for p in layer.findall("property"):
            if p.attrib.get("name") == "cornerRadius":
                cr_el = p
                break
        if cr_el is None:
            cr_el = ET.SubElement(layer, "property", {"name": "cornerRadius", "type": "float"})
        cr_el.attrib["value"] = f"{cr:.2f}"
        applied.append("cornerRadius")

    if op.get("fill_type") is not None:
        layer.attrib["fillType"] = str(op["fill_type"])
        applied.append("fillType")

    if op.get("fill_color") is not None:
        if layer.attrib.get("fillType") in (None, "", "none"):
            layer.attrib["fillType"] = "color"
        fc = layer.find("fillColor")
        if fc is None:
            fc = ET.SubElement(layer, "fillColor")
        fc.attrib["value"] = str(op["fill_color"])
        applied.append("fillColor")

    grad = op.get("gradient")
    if isinstance(grad, dict):
        layer.attrib["fillType"] = "gradient"
        old_fc = layer.find("fillColor")
        if old_fc is not None:
            layer.remove(old_fc)
        old_g = layer.find("gradient")
        if old_g is not None:
            layer.remove(old_g)
        ET.SubElement(
            layer,
            "gradient",
            {
                "type": str(grad.get("type", "linear")),
                "startColor": str(grad.get("start_color", grad.get("startColor", "#ffff2e88"))),
                "endColor": str(grad.get("end_color", grad.get("endColor", "#ff140424"))),
                "start": str(grad.get("start", grad.get("start_pt", "0.0,0.0"))),
                "end": str(grad.get("end", grad.get("end_pt", "1.0,1.0"))),
            },
        )
        applied.append("gradient")

    if op.get("stroke_color") is not None or op.get("stroke_width") is not None:
        ps = layer.find("path-stroke")
        if ps is None:
            ps = ET.SubElement(layer, "path-stroke")
        ps.attrib["enabled"] = "true"
        ps.attrib["direction"] = str(op.get("stroke_direction", ps.attrib.get("direction", "centered")))
        ps.attrib["cap"] = str(op.get("stroke_cap", ps.attrib.get("cap", "round")))
        ps.attrib["join"] = str(op.get("stroke_join", ps.attrib.get("join", "round")))
        if op.get("stroke_start") is not None:
            ps.attrib["start"] = str(op["stroke_start"])
        if op.get("stroke_end") is not None:
            ps.attrib["end"] = str(op["stroke_end"])
        if op.get("stroke_end_size") is not None:
            ps.attrib["end-size"] = f"{float(op['stroke_end_size']):.2f}"
        if op.get("stroke_color") is not None:
            c_el = ps.find("color") or ET.SubElement(ps, "color")
            c_el.attrib["value"] = str(op["stroke_color"])
        if op.get("stroke_width") is not None:
            s_el = ps.find("size") or ET.SubElement(ps, "size")
            s_el.attrib["value"] = f"{float(op['stroke_width']):.2f}"
        elif ps.find("size") is None:
            ET.SubElement(ps, "size", {"value": "6.0"})
        applied.append("path-stroke")

    if op.get("border_color") is not None or op.get("border_width") is not None:
        bd = None if op.get("border_append") else layer.find("border")
        if bd is None:
            bd = ET.SubElement(layer, "border")
        bd.attrib["enabled"] = "true"
        bd.attrib["direction"] = str(op.get("border_direction", bd.attrib.get("direction", "outside")))
        if op.get("border_color") is not None:
            (bd.find("color") or ET.SubElement(bd, "color")).attrib["value"] = _norm_argb(str(op["border_color"]))
        if op.get("border_width") is not None:
            (bd.find("size") or ET.SubElement(bd, "size")).attrib["value"] = f"{float(op['border_width']):.2f}"
        elif bd.find("size") is None:
            ET.SubElement(bd, "size", {"value": "6.0"})
        (bd.find("opacity") or ET.SubElement(bd, "opacity")).attrib["value"] = f"{float(op.get('border_opacity', 1.0)):.2f}"
        (bd.find("hardness") or ET.SubElement(bd, "hardness")).attrib["value"] = f"{float(op.get('border_hardness', 1.0)):.2f}"
        (bd.find("offset") or ET.SubElement(bd, "offset")).attrib["value"] = str(op.get("border_offset", "0.0,0.0"))
        applied.append("border")

    if isinstance(op.get("borders"), list):
        for old_bd in list(layer.findall("border")):
            layer.remove(old_bd)
        for b_cfg in op["borders"]:
            if not isinstance(b_cfg, dict):
                continue
            bd = ET.SubElement(layer, "border", {
                "enabled": "true" if b_cfg.get("enabled", True) else "false",
                "direction": str(b_cfg.get("direction", "outside")),
            })
            ET.SubElement(bd, "color", {"value": _norm_argb(str(b_cfg.get("color", "#ffffffff")))})
            ET.SubElement(bd, "size", {"value": f"{float(b_cfg.get('width', b_cfg.get('size', 6.0))):.2f}"})
            ET.SubElement(bd, "opacity", {"value": f"{float(b_cfg.get('opacity', 1.0)):.2f}"})
            ET.SubElement(bd, "hardness", {"value": f"{float(b_cfg.get('hardness', 1.0)):.2f}"})
            ET.SubElement(bd, "offset", {"value": _format_vec2(b_cfg.get("offset", "0.0,0.0"), scalar_dup=False)})
        applied.append(f"borders({len(op['borders'])})")

    sh = op.get("shadow")
    if isinstance(sh, dict):
        sd = layer.find("shadow")
        if sd is None:
            sd = ET.SubElement(layer, "shadow")
        sd.attrib["enabled"] = "true"
        sd.attrib["direction"] = str(sh.get("direction", "outside"))
        (sd.find("color") or ET.SubElement(sd, "color")).attrib["value"] = _norm_argb(str(sh.get("color", "#ff000000")))
        (sd.find("size") or ET.SubElement(sd, "size")).attrib["value"] = f"{float(sh.get('size', 20.0)):.2f}"
        (sd.find("opacity") or ET.SubElement(sd, "opacity")).attrib["value"] = f"{float(sh.get('opacity', 0.65)):.2f}"
        (sd.find("hardness") or ET.SubElement(sd, "hardness")).attrib["value"] = f"{float(sh.get('hardness', 0.4)):.2f}"
        (sd.find("offset") or ET.SubElement(sd, "offset")).attrib["value"] = _format_vec2(sh.get("offset", "0.0,8.0"), scalar_dup=False)
        applied.append("shadow")

    return applied


def _format_vec2(val: Any, scalar_dup: bool = False) -> str:
    if isinstance(val, (int, float)):
        v = float(val)
        return f"{v:.4f}".rstrip("0").rstrip(".") + ("," + f"{v:.4f}".rstrip("0").rstrip(".") if scalar_dup else ",0")
    if isinstance(val, (list, tuple)) and len(val) >= 2:
        a = f"{float(val[0]):.4f}".rstrip("0").rstrip(".") or "0"
        b = f"{float(val[1]):.4f}".rstrip("0").rstrip(".") or "0"
        return f"{a},{b}"
    return str(val).strip()


def _apply_inline_transform(
    layer: ET.Element,
    op: Dict[str, Any],
    w: float,
    h: float,
    parent_id: Optional[int],
) -> List[str]:
    """Apply inline transform fields (x, y, z, scale, rotation, opacity, pivot, tilt/pitch/yaw, skew) to a layer."""
    applied: List[str] = []
    has_loc = op.get("x") is not None or op.get("y") is not None or op.get("z") is not None
    has_tilt = op.get("tilt") is not None or op.get("pitch") is not None or op.get("yaw") is not None or op.get("rotX") is not None or op.get("rotY") is not None
    has_any = has_loc or has_tilt or any(op.get(k) is not None for k in ("scale", "rotation", "opacity", "pivot", "skew"))
    if not has_any:
        return applied

    tr = layer.find("transform")
    if tr is None:
        tr = ET.SubElement(layer, "transform")

    if has_loc:
        def_x = 0.0 if parent_id is not None else w / 2.0
        def_y = 0.0 if parent_id is not None else h / 2.0
        def_z = -1250.0 if layer.tag == "camera" else 0.0
        cur_loc = tr.find("location")
        if cur_loc is not None and "value" in cur_loc.attrib:
            parts = [p.strip() for p in cur_loc.attrib["value"].split(",")]
            try:
                if len(parts) >= 2:
                    def_x, def_y = float(parts[0]), float(parts[1])
                if len(parts) >= 3:
                    def_z = float(parts[2])
            except ValueError:
                pass
        lx = float(op["x"]) if op.get("x") is not None else def_x
        ly = float(op["y"]) if op.get("y") is not None else def_y
        lz = float(op["z"]) if op.get("z") is not None else def_z
        loc_el = cur_loc if cur_loc is not None else ET.SubElement(tr, "location")
        for kf in list(loc_el.findall("kf")):
            loc_el.remove(kf)
        loc_el.attrib["value"] = f"{lx:.2f},{ly:.2f},{lz:.2f}"
        if abs(lz) > 1e-3 and layer.tag not in ("camera", "light", "nullobj", "audio"):
            layer.attrib["threeD"] = "true"
        applied.append("location")

    if op.get("scale") is not None:
        sc_el = tr.find("scale") or ET.SubElement(tr, "scale")
        for kf in list(sc_el.findall("kf")):
            sc_el.remove(kf)
        sc_el.attrib["value"] = _format_vec2(op["scale"], scalar_dup=True)
        applied.append("scale")

    if op.get("rotation") is not None:
        rot_el = tr.find("rotation") or ET.SubElement(tr, "rotation")
        for kf in list(rot_el.findall("kf")):
            rot_el.remove(kf)
        rot_v = op["rotation"]
        rot_el.attrib["value"] = f"{float(rot_v):.2f}" if isinstance(rot_v, (int, float)) else str(rot_v)
        applied.append("rotation")

    if op.get("opacity") is not None:
        op_el = tr.find("opacity") or ET.SubElement(tr, "opacity")
        for kf in list(op_el.findall("kf")):
            op_el.remove(kf)
        ov = op["opacity"]
        op_el.attrib["value"] = f"{float(ov):.4f}".rstrip("0").rstrip(".") or "0" if isinstance(ov, (int, float)) else str(ov)
        applied.append("opacity")

    if op.get("pivot") is not None:
        pv_el = tr.find("pivot") or ET.SubElement(tr, "pivot")
        for kf in list(pv_el.findall("kf")):
            pv_el.remove(kf)
        pv_el.attrib["value"] = _format_vec2(op["pivot"], scalar_dup=False)
        applied.append("pivot")

    if has_tilt:
        tl_el = tr.find("tilt") or ET.SubElement(tr, "tilt")
        for kf in list(tl_el.findall("kf")):
            tl_el.remove(kf)
        if op.get("tilt") is not None:
            tl_el.attrib["value"] = _format_vec2(op["tilt"], scalar_dup=False)
        else:
            px = float(op.get("pitch", op.get("rotX", 0.0)))
            py = float(op.get("yaw", op.get("rotY", 0.0)))
            tl_el.attrib["value"] = f"{px:.2f},{py:.2f}"
        if layer.tag not in ("camera", "light", "nullobj", "audio"):
            layer.attrib["threeD"] = "true"
        applied.append("tilt")

    if op.get("skew") is not None:
        sk_el = tr.find("skew") or ET.SubElement(tr, "skew")
        for kf in list(sk_el.findall("kf")):
            sk_el.remove(kf)
        sk_el.attrib["value"] = _format_vec2(op["skew"], scalar_dup=False)
        applied.append("skew")

    return applied


def _apply_camera_blocks(layer: ET.Element, op: Dict[str, Any]) -> List[str]:
    """Apply camera-specific settings (`fov`, `camera_type`, `focus_blur`, `fog`, or flat shorthand keys) to a `<camera>` element."""
    applied: List[str] = []
    if op.get("camera_type") is not None or op.get("projection") is not None:
        layer.attrib["type"] = str(op.get("camera_type", op.get("projection")))
        applied.append("type")
    if op.get("fov") is not None:
        fov_el = layer.find("fov") or ET.SubElement(layer, "fov")
        for kf in list(fov_el.findall("kf")):
            fov_el.remove(kf)
        fov_el.attrib["value"] = f"{float(op['fov']):.2f}"
        applied.append("fov")

    fb = op.get("focus_blur")
    has_fb_flat = any(op.get(k) is not None for k in ("focus_strength", "focus_dof", "focus_distance"))
    if fb is not None or has_fb_flat:
        fb_dict = fb if isinstance(fb, dict) else {}
        fb_on = bool(fb) if isinstance(fb, bool) else bool(fb_dict.get("enabled", True))
        blk = _ensure_camera_block(layer, "focus-blur", _FOCUS_BLUR_DEFAULTS, enable_if_new=fb_on)
        blk.attrib["enabled"] = "true" if fb_on else "false"
        s_val = fb_dict.get("strength", op.get("focus_strength"))
        d_val = fb_dict.get("depth_of_field", fb_dict.get("depth-of-field", fb_dict.get("dof", op.get("focus_dof"))))
        dist_val = fb_dict.get("distance", op.get("focus_distance"))
        if s_val is not None:
            el = blk.find("strength") or ET.SubElement(blk, "strength")
            for kf in list(el.findall("kf")):
                el.remove(kf)
            el.attrib["value"] = f"{float(s_val):.3f}"
        if d_val is not None:
            el = blk.find("depth-of-field") or ET.SubElement(blk, "depth-of-field")
            for kf in list(el.findall("kf")):
                el.remove(kf)
            el.attrib["value"] = f"{float(d_val):.1f}"
        if dist_val is not None:
            el = blk.find("distance") or ET.SubElement(blk, "distance")
            for kf in list(el.findall("kf")):
                el.remove(kf)
            el.attrib["value"] = f"{float(dist_val):.1f}"
        applied.append("focus-blur")

    fg = op.get("fog")
    has_fg_flat = any(op.get(k) is not None for k in ("fog_color", "fog_near", "fog_near_z", "fog_far", "fog_far_z"))
    if fg is not None or has_fg_flat:
        fg_dict = fg if isinstance(fg, dict) else {}
        fg_on = bool(fg) if isinstance(fg, bool) else bool(fg_dict.get("enabled", True))
        blk = _ensure_camera_block(layer, "fog", _FOG_DEFAULTS, enable_if_new=fg_on)
        blk.attrib["enabled"] = "true" if fg_on else "false"
        c_val = fg_dict.get("color", op.get("fog_color"))
        n_val = fg_dict.get("near_z", fg_dict.get("near-z", fg_dict.get("near", fg_dict.get("start", op.get("fog_near", op.get("fog_near_z"))))))
        f_val = fg_dict.get("far_z", fg_dict.get("far-z", fg_dict.get("far", fg_dict.get("end", op.get("fog_far", op.get("fog_far_z"))))))
        if c_val is not None:
            el = blk.find("color") or ET.SubElement(blk, "color")
            for kf in list(el.findall("kf")):
                el.remove(kf)
            el.attrib["value"] = _norm_argb(str(c_val))
        if n_val is not None:
            el = blk.find("near-z") or ET.SubElement(blk, "near-z")
            for kf in list(el.findall("kf")):
                el.remove(kf)
            el.attrib["value"] = f"{float(n_val):.1f}"
        if f_val is not None:
            el = blk.find("far-z") or ET.SubElement(blk, "far-z")
            for kf in list(el.findall("kf")):
                el.remove(kf)
            el.attrib["value"] = f"{float(f_val):.1f}"
        applied.append("fog")

    return applied


def set_scene_attributes(
    scene_path: Path,
    out_path: Path,
    title: Optional[str] = None,
    bgcolor: Optional[str] = None,
    total_time: Optional[int] = None,
    dur: Optional[float] = None,
    width: Optional[int] = None,
    height: Optional[int] = None,
    export_width: Optional[int] = None,
    export_height: Optional[int] = None,
    fps: Optional[float] = None,
    depth_order: Optional[bool] = None,
    depth_sort: Optional[str] = None,
    precompose: Optional[str] = None,
) -> Dict[str, Any]:
    """Update root `<scene>` attributes (bgcolor, totalTime/dur, width/height, exportWidth/exportHeight, fps, title, depthOrder, depthSort, precompose)."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    updated: Dict[str, Any] = {}

    if title is not None:
        root.attrib["title"] = str(title)
        updated["title"] = root.attrib["title"]
    if bgcolor is not None:
        root.attrib["bgcolor"] = _norm_argb(str(bgcolor))
        updated["bgcolor"] = root.attrib["bgcolor"]
    if total_time is not None:
        root.attrib["totalTime"] = str(max(1, int(total_time)))
        updated["totalTime"] = int(root.attrib["totalTime"])
    elif dur is not None:
        root.attrib["totalTime"] = str(max(1, int(round(float(dur) * 1000.0))))
        updated["totalTime"] = int(root.attrib["totalTime"])
    if width is not None:
        w_i = max(1, int(width))
        root.attrib["width"] = str(w_i)
        updated["width"] = w_i
        if export_width is None and "exportWidth" in root.attrib:
            root.attrib["exportWidth"] = str(w_i)
            updated["exportWidth"] = w_i
    if height is not None:
        h_i = max(1, int(height))
        root.attrib["height"] = str(h_i)
        updated["height"] = h_i
        if export_height is None and "exportHeight" in root.attrib:
            root.attrib["exportHeight"] = str(h_i)
            updated["exportHeight"] = h_i
    if export_width is not None:
        root.attrib["exportWidth"] = str(max(1, int(export_width)))
        updated["exportWidth"] = int(root.attrib["exportWidth"])
    if export_height is not None:
        root.attrib["exportHeight"] = str(max(1, int(export_height)))
        updated["exportHeight"] = int(root.attrib["exportHeight"])
    if fps is not None:
        fps_f = float(fps)
        root.attrib["fps"] = str(int(fps_f)) if abs(fps_f - round(fps_f)) < 1e-6 else f"{fps_f:.3f}".rstrip("0").rstrip(".")
        updated["fps"] = fps_f
    if depth_order is not None:
        on = depth_order if isinstance(depth_order, bool) else str(depth_order).strip().lower() not in ("false", "0", "no", "off")
        root.attrib["depthOrder"] = "true" if on else "false"
        updated["depthOrder"] = on
    if depth_sort is not None:
        ds = str(depth_sort).strip().lower()
        if ds == "piece":
            root.attrib["depthSort"] = "piece"
            updated["depthSort"] = "piece"
        else:
            root.attrib.pop("depthSort", None)
            updated["depthSort"] = "layer"
    if precompose is not None:
        root.attrib["precompose"] = str(precompose)
        updated["precompose"] = root.attrib["precompose"]

    _write_xml(tree, out_path)
    return {"action": "set-scene", "updated": updated, "output": str(out_path)}


def add_scene_bookmarks(
    scene_path: Path,
    out_path: Path,
    times_ms: List[int],
    clear: bool = False,
) -> Dict[str, Any]:
    """Add sorted `<bookmark t="..."/>` beat markers to root `<scene>`."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    if clear:
        for bm in list(root.findall("bookmark")):
            root.remove(bm)
    existing = {int(float(bm.attrib.get("t", "-1"))) for bm in root.findall("bookmark") if bm.attrib.get("t")}
    added: List[int] = []
    for t_ms in sorted(set(max(0, int(round(t))) for t in times_ms)):
        if t_ms not in existing:
            ET.SubElement(root, "bookmark", {"t": str(t_ms)})
            existing.add(t_ms)
            added.append(t_ms)
    _write_xml(tree, out_path)
    return {"action": "add-bookmarks", "added": len(added), "total": len(existing), "timesMs": added, "output": str(out_path)}


def link_layer_property(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    prop: str,
    source_id: int,
    source_prop: str,
    source_kind: str = "transform",
    source_effect: Any = None,
    component: int = 0,
    source_component: int = 0,
    multiply: float = 1.0,
    add: float = 0.0,
    delay: float = 0.0,
    fallback: float = 0.0,
    effect_id: Optional[str] = None,
    effect_index: int = 0,
    prop_type: Optional[str] = None,
) -> Dict[str, Any]:
    """Attach a native `<valueLink>` driving a layer property from another layer's transform or effect property (`scene.cpp:300-321`)."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Target layer id={layer_id} not found in {scene_path}")
    _, src_layer, _ = _find_layer(root, source_id)
    if src_layer is None:
        raise ValueError(f"Source layer id={source_id} not found in {scene_path}")

    el, target_desc = _resolve_or_create_prop_el(layer, prop, "0", effect_id=effect_id, prop_type=prop_type, effect_index=effect_index)

    skind = source_kind.strip().lower()
    src_eff_idx = -1
    if source_effect is not None:
        skind = "effect"
        if isinstance(source_effect, int):
            src_eff_idx = source_effect
        elif isinstance(source_effect, str) and source_effect.lstrip("-").isdigit():
            src_eff_idx = int(source_effect)
        else:
            src_ef = _find_effect_element(src_layer, str(source_effect))
            if src_ef is None:
                raise ValueError(f"Source effect '{source_effect}' not found on layer id={source_id}.")
            src_eff_idx = src_layer.findall("effect").index(src_ef)

    comp_i = max(0, min(2, int(component)))
    scomp_i = max(0, min(2, int(source_component)))
    for old_vl in list(el.findall("valueLink")):
        if int(float(old_vl.attrib.get("component", "0"))) == comp_i:
            el.remove(old_vl)
    if len(el.findall("valueLink")) >= 3:
        raise ValueError(f"Property '{target_desc}' already has 3 <valueLink> bindings (AbsentMotion engine max).")

    vl_attrs: Dict[str, str] = {
        "layer": str(int(source_id)),
        "kind": skind,
        "property": str(source_prop),
        "component": str(comp_i),
        "sourceComponent": str(scomp_i),
        "multiply": f"{float(multiply):.6g}",
        "add": f"{float(add):.6g}",
        "delay": f"{float(delay):.6g}",
        "fallback": f"{float(fallback):.6g}",
    }
    if skind == "effect":
        vl_attrs["effect"] = str(src_eff_idx)
    ET.SubElement(el, "valueLink", vl_attrs)

    _write_xml(tree, out_path)
    return {"action": "link", "layerId": layer_id, "target": target_desc, "sourceLayerId": source_id, "source": f"{skind}:{source_prop}", "valueLink": vl_attrs, "output": str(out_path)}


def unlink_layer_property(
    scene_path: Path,
    out_path: Path,
    layer_id: int,
    prop: str,
    component: Optional[int] = None,
    effect_id: Optional[str] = None,
    effect_index: int = 0,
) -> Dict[str, Any]:
    """Remove `<valueLink>` bindings from a layer property (all or a specific component)."""
    tree = _load_tree(scene_path)
    root = tree.getroot()
    _, layer, _ = _find_layer(root, layer_id)
    if layer is None:
        raise ValueError(f"Layer id={layer_id} not found in {scene_path}")
    el, target_desc = _resolve_or_create_prop_el(layer, prop, "0", effect_id=effect_id, effect_index=effect_index)
    removed = 0
    for vl in list(el.findall("valueLink")):
        if component is None or int(float(vl.attrib.get("component", "0"))) == int(component):
            el.remove(vl)
            removed += 1
    _write_xml(tree, out_path)
    return {"action": "unlink", "layerId": layer_id, "target": target_desc, "removed": removed, "output": str(out_path)}


def _add_svg_or_path_in_tree(tree: ET.ElementTree, op: Dict[str, Any]) -> Dict[str, Any]:
    """Insert a custom SVG vector path (`d` / `path_data` / multi-`contours` with `fill_rule`) or external `.svg` file directly into the scene tree or an `<embedScene>` group."""
    from .android_tools import import_svg_to_xml
    from .effects_db import get_effect_schema

    root = tree.getroot()
    used = _all_ids(root)
    w = int(float(root.attrib.get("width", "1080")))
    h = int(float(root.attrib.get("height", "1080")))
    total_ms = int(float(root.attrib.get("totalTime", "10000")))
    st = int(op.get("start_ms", 0))
    et = int(op["end_ms"]) if op.get("end_ms") is not None else total_ms
    parent_id = op.get("parent_id")
    group_id = int(op["group_id"]) if op.get("group_id") is not None else None
    target_container = _resolve_target_container(root, group_id)
    is_3d = bool(op.get("three_d", False))
    lz = float(op.get("z", 0.0))

    raw_d = op.get("d") or op.get("path_data") or op.get("pathData")
    contours = op.get("contours")
    svg_file = op.get("svg") or op.get("src")

    if raw_d or (isinstance(contours, list) and contours):
        nid = _next_id(used, int(op["id"]) if op.get("id") is not None else None)
        has_fill = op.get("fill_color") is not None or op.get("color") is not None or isinstance(op.get("gradient"), dict)
        fill_type = str(op.get("fill_type") or ("gradient" if isinstance(op.get("gradient"), dict) else ("color" if has_fill else "none")))
        attrs: Dict[str, str] = {
            "id": str(nid),
            "label": str(op.get("label") or f"Vector Path {nid}"),
            "startTime": str(st),
            "endTime": str(et),
            "fillType": fill_type,
            "s": ".path",
        }
        if parent_id is not None:
            attrs["parent"] = str(parent_id)
        if is_3d or abs(lz) > 1e-3:
            attrs["threeD"] = "true"
        if op.get("blending"):
            attrs["blending"] = str(op["blending"])
        el = ET.SubElement(target_container, "shape", attrs)
        tr = ET.SubElement(el, "transform")
        lx = float(op["x"]) if op.get("x") is not None else (0.0 if parent_id is not None else w / 2.0)
        ly = float(op["y"]) if op.get("y") is not None else (0.0 if parent_id is not None else h / 2.0)
        ET.SubElement(tr, "location", {"value": f"{lx:.2f},{ly:.2f},{lz:.2f}"})
        _apply_inline_transform(el, op, float(w), float(h), int(parent_id) if parent_id is not None else None)
        if fill_type == "color":
            ET.SubElement(el, "fillColor", {"value": _norm_argb(str(op.get("fill_color") or op.get("color") or "#ffffffff"))})
        p_attrs: Dict[str, str] = {}
        if raw_d:
            p_attrs["d"] = str(raw_d)
        if op.get("closed") is not None:
            p_attrs["closed"] = "true" if op["closed"] else "false"
        fill_rule = op.get("fill_rule", op.get("fillRule"))
        if fill_rule:
            p_attrs["fillRule"] = str(fill_rule)
        p_el = ET.SubElement(el, "path", p_attrs)
        if isinstance(contours, list):
            for c_spec in contours:
                if not isinstance(c_spec, dict) or not (c_spec.get("d") or c_spec.get("path_data")):
                    continue
                ca: Dict[str, str] = {"d": str(c_spec.get("d") or c_spec.get("path_data"))}
                if c_spec.get("closed") is not None:
                    ca["closed"] = "true" if c_spec["closed"] else "false"
                if c_spec.get("exclude") is not None:
                    ca["exclude"] = "true" if c_spec["exclude"] else "false"
                ET.SubElement(p_el, "contour", ca)
        _apply_layer_styles(el, op)
    elif svg_file:
        imp = import_svg_to_xml(Path(str(svg_file)), width=w, height=h, dur_sec=max(0.1, (et - st) / 1000.0), base_id=max(used, default=499) + 1)
        el = ET.fromstring(imp["xml"])
        nid = _reassign_ids_recursive(el, used)
        el.attrib["startTime"] = str(st)
        el.attrib["endTime"] = str(et)
        if op.get("label"):
            el.attrib["label"] = str(op["label"])
        if parent_id is not None:
            el.attrib["parent"] = str(parent_id)
        if is_3d or abs(lz) > 1e-3:
            el.attrib["threeD"] = "true"
        if op.get("blending"):
            el.attrib["blending"] = str(op["blending"])
        _apply_inline_transform(el, op, float(w), float(h), int(parent_id) if parent_id is not None else None)
        _apply_layer_styles(el, op)
        target_container.append(el)
    else:
        raise ValueError("add-svg / add-path requires 'd' (or 'path_data'), 'contours', or 'svg' file path.")

    # Optional validated effects (e.g. absent.drawingprogress for trim-path animation)
    for ef_spec in list(op.get("effects") or []):
        eid = ef_spec.get("effect") or ef_spec.get("id")
        if not eid:
            continue
        schema = get_effect_schema(str(eid))
        if not schema:
            raise ValueError(f"Unknown effect '{eid}' in add-svg. Search with `amx effects --search`.")
        overrides = ef_spec.get("params") or {}
        _validate_effect_params(schema, overrides)
        ef_el = ET.SubElement(el, "effect", {"id": schema["absentId"]})
        applied_p = set()
        for sp in schema["params"]:
            pid = sp["id"]
            val = str(overrides[pid]) if pid in overrides else str(sp.get("default", "0"))
            ET.SubElement(ef_el, "property", {"name": pid, "type": sp.get("type", "float"), "value": val})
            applied_p.add(pid)
        for k, v in overrides.items():
            if k not in applied_p:
                ET.SubElement(ef_el, "property", {"name": k, "type": "float", "value": str(v)})

    return {"action": "add-svg", "id": nid, "tag": el.tag, "label": el.attrib.get("label", "")}


BATCH_ACTION_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "clear": {
        "desc": "Remove all layers from the scene (optionally keeping bookmarks, media, or audio).",
        "required": [],
        "optional": ["keep_bookmarks", "keep_media", "keep_audio"],
        "example": {"action": "clear", "keep_bookmarks": True},
    },
    "set-scene": {
        "desc": "Update root <scene> attributes (auto-initializes scene if file does not exist).",
        "required": [],
        "optional": ["title", "bgcolor", "bg", "totalTime", "total_time", "dur", "width", "height", "exportWidth", "exportHeight", "fps", "depthOrder", "depthSort", "precompose"],
        "example": {"action": "set-scene", "title": "My Edit", "width": 1080, "height": 1920, "fps": 30, "dur": 10.0, "bgcolor": "#0b0d18", "depthOrder": True},
    },
    "add-bookmarks": {
        "desc": "Add <bookmark t='...'/> beat markers to root <scene>.",
        "required": ["times_ms | times_sec"],
        "optional": ["clear"],
        "example": {"action": "add-bookmarks", "times_sec": [0.5, 1.0, 1.5], "clear": True},
    },
    "add": {
        "desc": "Add a layer (shape, text, image, video, null, camera, audio, model, light) with inline transform, style, typography, camera fog/focus-blur, model materials, and effects.",
        "required": ["kind"],
        "optional": [
            "id", "label", "start_ms", "end_ms", "parent_id", "group_id", "insert_index", "blending", "three_d", "save_as",
            "src", "text", "shape", "color", "size", "align", "wrapWidth", "font", "font_path", "font_family", "font_size",
            "font_weight", "font_italic", "font_axes", "font_variation", "letter_spacing", "line_spacing", "path_layer", "text_metrics",
            "mix_pieces", "noise_id", "blend_source", "pose", "materials",
            "x", "y", "z", "scale", "rotation", "opacity", "pivot", "tilt", "pitch", "yaw", "skew",
            "corner_radius", "fill_type", "fill_color", "gradient", "stroke_color", "stroke_width", "border_color", "border_width", "borders", "shadow",
            "fov", "camera_type", "fog", "focus_blur", "gain", "fade_in_ms", "fade_out_ms", "keep_pitch", "speed", "inTime", "outTime", "effects",
        ],
        "example": {"action": "add", "kind": "text", "text": "HELLO", "font_size": 28, "color": "#ffffff", "x": 540, "y": 540, "scale": 1.1, "opacity": 0.95, "save_as": "title"},
    },
    "add-path": {
        "desc": "Insert a custom SVG vector path (single 'd' or multi-'contours' with 'fill_rule') or external '.svg' file (alias: add-svg).",
        "required": ["d | path_data | contours | svg"],
        "optional": [
            "id", "label", "start_ms", "end_ms", "parent_id", "group_id", "blending", "three_d", "closed", "fill_rule", "save_as",
            "x", "y", "z", "scale", "rotation", "opacity", "pivot", "tilt", "skew",
            "color", "fill_color", "fill_type", "gradient", "stroke_color", "stroke_width", "border_color", "border_width", "borders", "shadow", "effects",
        ],
        "example": {"action": "add-path", "label": "Ring", "d": "M -100 0 A 100 100 0 1 0 100 0 Z", "closed": True, "stroke_color": "#38bdf8", "stroke_width": 6, "save_as": "ring"},
    },
    "add-svg": {
        "desc": "Alias of 'add-path' for importing an external .svg file or inline SVG path.",
        "required": ["svg | d"],
        "optional": ["label", "start_ms", "end_ms", "parent_id", "group_id", "x", "y", "z", "scale", "rotation", "opacity", "pivot", "tilt", "effects", "save_as"],
        "example": {"action": "add-svg", "svg": "assets/icon.svg", "group_id": "$card", "scale": 0.6, "save_as": "ico"},
    },
    "add-morph": {
        "desc": "Insert a native <knot> keyframed vector Shape Morph layer between 2 built-in shapes or .svg files.",
        "required": ["shape_a", "shape_b"],
        "optional": ["id", "label", "start_ms", "end_ms", "dur", "radius", "knots", "keyflow", "color", "pingpong", "parent_id", "group_id", "x", "y", "z", "scale", "rotation", "opacity", "effects", "save_as"],
        "example": {"action": "add-morph", "shape_a": "circle", "shape_b": "star", "knots": 16, "radius": 220, "color": "#facc15", "pingpong": True, "save_as": "morph"},
    },
    "add-captions": {
        "desc": "Bulk-create kinetic typography/lyric layers with optional 2-layer crisp outline, motion presets, and validated effects.",
        "required": ["items | lyrics_file"],
        "optional": ["parent_id", "group_id", "font", "font_size", "color", "align", "wrap_width", "x", "y", "z", "three_d", "motion", "keyflow", "dur_frac", "outline_color", "outline_width", "bg_color", "effects", "save_as"],
        "example": {"action": "add-captions", "font": "assets/Bold.ttf", "font_size": 24, "motion": "pop-in", "items": [{"start_ms": 0, "end_ms": 1000, "text": "LINE ONE"}]},
    },
    "add-rig": {
        "desc": "Insert a Multi-Null 3D Camera Rig ('camera3d') or 2-Level Velocity Null Rig ('velocity'); supports choreography archetypes (orbit_thirds, whip_relay, editorial_drift, dutch_pendulum) and exposes dotted sub-IDs ($rig.cam, $rig.root, $rig.last, $vel.beat0).",
        "required": [],
        "optional": ["rig_type", "choreography", "move", "sequence", "waypoints", "dur", "fov", "camera_z", "preset", "shake_mode", "with_focus_blur", "rack_focus", "focus_blur", "fog", "focus_strength", "focus_dof", "focus_distance", "fog_color", "fog_near", "fog_far", "beats_ms", "base_id", "save_as"],
        "example": {"action": "add-rig", "rig_type": "camera3d", "choreography": "orbit_thirds", "beats_ms": [0, 1800, 3400, 5200], "fog": {"color": "#0b0d18", "near_z": 1200, "far_z": 4200}, "save_as": "rig"},
    },
    "style": {
        "desc": "Apply visual styles (corner_radius, gradient, path-stroke, border/borders, shadow) or camera blocks (fog, focus_blur, fov) to an existing layer.",
        "required": ["id"],
        "optional": ["corner_radius", "fill_type", "fill_color", "gradient", "stroke_color", "stroke_width", "stroke_direction", "stroke_cap", "stroke_join", "border_color", "border_width", "border_append", "borders", "shadow", "fog", "focus_blur", "fov"],
        "example": {"action": "style", "id": "$card", "corner_radius": 24, "shadow": {"color": "#000000", "size": 28, "opacity": 0.6}},
    },
    "set": {
        "desc": "Set any static property on a layer: transform, text/typography attr, fillColor, camera fog/focus-blur, style sub-prop (path-stroke/border/shadow), or effect param (with optional effect_index).",
        "required": ["id", "prop", "value"],
        "optional": ["effect", "effect_index", "prop_type"],
        "example": {"action": "set", "id": "$rig.cam", "prop": "fog.far-z", "value": "4500.0"},
    },
    "set-kf": {
        "desc": "Add or update one normalized keyframe <kf t='0..1' v='...' e='...'/> on any transform, camera, style, or effect property.",
        "required": ["id", "prop", "t", "value"],
        "optional": ["easing", "e", "effect", "effect_index", "prop_type", "clear"],
        "example": {"action": "set-kf", "id": "$title", "prop": "scale", "t": 0.4, "value": "1.15,1.15", "easing": "silk:arrive"},
    },
    "set-kfs": {
        "desc": "Set multiple sorted keyframes in one op (auto-fixes kf[0] easing onto kf[1]).",
        "required": ["id", "prop", "keys"],
        "optional": ["effect", "effect_index", "prop_type", "clear"],
        "example": {"action": "set-kfs", "id": "$title", "prop": "opacity", "keys": [{"t": 0.0, "v": "0"}, {"t": 0.3, "v": "1", "easing": "silk:arrive"}]},
    },
    "dual-phase": {
        "desc": "Generate a 3-keyframe mirrored Keyflow Dual-Phase curve (in_peak -> mid -> out_peak) with exact arrive/depart bezier mirror.",
        "required": ["id", "prop", "in_peak", "mid", "out_peak"],
        "optional": ["preset", "bezier", "mid_t", "effect", "effect_index", "prop_type"],
        "example": {"action": "dual-phase", "id": "$clip", "prop": "scale", "in_peak": "1.35,1.35", "mid": "1.0,1.0", "out_peak": "1.35,1.35", "preset": "whip"},
    },
    "add-fx": {
        "desc": "Attach any of the 251 validated AbsentMotion effects (or AM alias) to a layer.",
        "required": ["id", "effect"],
        "optional": ["params", "hidden", "locally_applied", "apply_to_children"],
        "example": {"action": "add-fx", "id": "$clip", "effect": "absent.radialblur", "params": {"zoom": "0.18", "style": "1"}},
    },
    "remove-fx": {
        "desc": "Remove one (by effect_index) or all matching <effect> elements from a layer.",
        "required": ["id", "effect"],
        "optional": ["effect_index", "all"],
        "example": {"action": "remove-fx", "id": "$clip", "effect": "absent.oscillate", "effect_index": 1},
    },
    "fx-flags": {
        "desc": "Toggle hidden, locallyApplied, or applyToChildren attributes on an existing effect (alias: toggle-fx).",
        "required": ["id", "effect"],
        "optional": ["effect_index", "hidden", "locally_applied", "apply_to_children"],
        "example": {"action": "fx-flags", "id": "$clip", "effect": "absent.oscillate", "effect_index": 0, "apply_to_children": True},
    },
    "add-audio-fx": {
        "desc": "Attach one of 13 native <audioEffects> DSP processors (eq, lowpass, highpass, reverb, echo, compressor, gate, bassboost, etc.) to an <audio> layer.",
        "required": ["id", "effect"],
        "optional": ["params"],
        "example": {"action": "add-audio-fx", "id": "$bgm", "effect": "bassboost", "params": {"amount": "6", "freq": "110"}},
    },
    "remove-audio-fx": {
        "desc": "Remove one (by fx_index) or all matching DSP <fx> nodes from an <audio> layer.",
        "required": ["id", "effect"],
        "optional": ["fx_index", "all"],
        "example": {"action": "remove-audio-fx", "id": "$bgm", "effect": "reverb"},
    },
    "auto-sfx": {
        "desc": "Auto-place restrained transition <audio> SFX layers (whoosh, sub_hit, shutter_tick, or custom sfx_file) on the top 1-4 focal cuts/drops without drowning primary music.",
        "required": [],
        "optional": ["style", "sfx_file", "audio", "gain", "max_hits", "min_gap_ms", "timestamps_ms", "media_dir"],
        "example": {"action": "auto-sfx", "style": "auto", "max_hits": 3, "gain": 0.22},
    },
    "set-material": {
        "desc": "Set or remove <material index='N' picture='...' tint='#AARRGGBB'/> overrides on a 3D <model> layer.",
        "required": ["id"],
        "optional": ["index", "picture", "texture", "tint", "remove", "materials"],
        "example": {"action": "set-material", "id": "$mesh", "index": 0, "picture": "assets/albedo.png", "tint": "#ffffff"},
    },
    "link": {
        "desc": "Attach a native <valueLink> driving a layer property from another layer's transform or effect property.",
        "required": ["id", "prop", "source_id"],
        "optional": ["source_prop", "source_kind", "source_effect", "component", "source_component", "multiply", "add", "delay", "fallback", "effect", "effect_index", "prop_type"],
        "example": {"action": "link", "id": "$glow", "prop": "scale", "source_id": "$driver", "source_prop": "scale", "multiply": 1.2},
    },
    "unlink": {
        "desc": "Remove <valueLink> bindings from a layer property (all or a specific component).",
        "required": ["id", "prop"],
        "optional": ["component", "effect", "effect_index"],
        "example": {"action": "unlink", "id": "$glow", "prop": "scale"},
    },
    "speedramp": {
        "desc": "Attach integrated smooth speed-ramp <frame> keyframes (and optional retime mode) to an <embedScene> group.",
        "required": ["id", "keys"],
        "optional": ["dur", "fps", "samples", "start_frame", "retime", "inTime", "retimeLength"],
        "example": {"action": "speedramp", "id": "$grp", "keys": "0:3.5,0.25:0.25,0.75:0.3,1.0:3.5", "retime": "frame"},
    },
    "group": {
        "desc": "Wrap multiple layer IDs into an <embedScene> group (mode: group | mask | exclude).",
        "required": ["ids"],
        "optional": ["layer_ids", "mode", "label", "save_as"],
        "example": {"action": "group", "ids": ["$bg", "$title"], "label": "Card Group", "save_as": "card"},
    },
    "ungroup": {
        "desc": "Flatten an <embedScene> group back into the parent scene.",
        "required": ["id | ungroup_id"],
        "optional": [],
        "example": {"action": "ungroup", "id": "$card"},
    },
    "split": {
        "desc": "Split a layer into two layers at at_ms.",
        "required": ["id", "at_ms"],
        "optional": ["save_as"],
        "example": {"action": "split", "id": "$clip", "at_ms": 2500, "save_as": "clip_right"},
    },
    "duplicate": {
        "desc": "Duplicate a layer (with optional time offset_ms).",
        "required": ["id"],
        "optional": ["offset_ms", "save_as"],
        "example": {"action": "duplicate", "id": "$card", "offset_ms": 500, "save_as": "card2"},
    },
    "copy-fx": {
        "desc": "Copy all effects from from_id to a list of to_ids.",
        "required": ["from_id", "to_ids"],
        "optional": ["replace"],
        "example": {"action": "copy-fx", "from_id": "$cc", "to_ids": ["$c1", "$c2"]},
    },
    "copy-style": {
        "desc": "Copy fill/border/shadow/stroke styles from from_id to to_ids.",
        "required": ["from_id", "to_ids"],
        "optional": [],
        "example": {"action": "copy-style", "from_id": "$card1", "to_ids": ["$card2"]},
    },
    "parent": {
        "desc": "Set or clear parent_id (and optional clipping_mask) on a layer.",
        "required": ["id"],
        "optional": ["parent_id", "clipping_mask"],
        "example": {"action": "parent", "id": "$title", "parent_id": "$rig.last"},
    },
    "parent-weight": {
        "desc": "Attach a weighted/delayed absent.parenthelper link to a parent layer.",
        "required": ["id", "parent_id"],
        "optional": ["pos_weight", "rot_weight", "scale_weight", "delay_sec"],
        "example": {"action": "parent-weight", "id": "$badge", "parent_id": "$card", "pos_weight": 0.6, "delay_sec": 0.08},
    },
    "auto-orient": {
        "desc": "Bake rotation keyframes so a layer faces its <location> motion path tangent.",
        "required": ["id"],
        "optional": ["angle_offset", "samples"],
        "example": {"action": "auto-orient", "id": "$arrow", "angle_offset": 90},
    },
    "loop": {
        "desc": "Set keyframe loop mode (repeat | pingpong | none) and optional pause on a property.",
        "required": ["id"],
        "optional": ["prop", "mode", "pause"],
        "example": {"action": "loop", "id": "$pulse", "prop": "scale", "mode": "pingpong"},
    },
    "motion": {
        "desc": "Apply a built-in Keyflow motion preset (pop-in, zoom-in, zoom-out, slide-up/down/left/right, fade-in, whip-left/right).",
        "required": ["id", "preset"],
        "optional": ["dur_frac", "keyflow"],
        "example": {"action": "motion", "id": "$title", "preset": "slide-up", "keyflow": "silk"},
    },
    "flip": {
        "desc": "Mirror a layer horizontally ('h') or vertically ('v').",
        "required": ["id"],
        "optional": ["axis"],
        "example": {"action": "flip", "id": "$clip", "axis": "h"},
    },
    "fit": {
        "desc": "Resize a layer to fill, fit, stretch, or center on the canvas.",
        "required": ["id"],
        "optional": ["mode"],
        "example": {"action": "fit", "id": "$bg", "mode": "fill"},
    },
    "crop": {
        "desc": "Set normalized mediaCrop [left, top, right, bottom] on a media layer.",
        "required": ["id", "crop"],
        "optional": [],
        "example": {"action": "crop", "id": "$photo", "crop": [0.1, 0.0, 0.9, 1.0]},
    },
    "trim": {
        "desc": "Adjust start_ms, end_ms, or shift_ms on a layer.",
        "required": ["id"],
        "optional": ["start_ms", "end_ms", "shift_ms"],
        "example": {"action": "trim", "id": "$clip", "start_ms": 1000, "end_ms": 4000},
    },
    "reorder": {
        "desc": "Move a layer in z-draw order (top | bottom | up | down | integer index).",
        "required": ["id"],
        "optional": ["position"],
        "example": {"action": "reorder", "id": "$cc", "position": "top"},
    },
    "flags": {
        "desc": "Update layer flags (label, blending, hidden, locked, three_d, clipping_mask).",
        "required": ["id"],
        "optional": ["label", "blending", "hidden", "locked", "three_d", "clipping_mask"],
        "example": {"action": "flags", "id": "$card", "blending": "screen", "three_d": True},
    },
    "delete": {
        "desc": "Delete a layer by ID.",
        "required": ["id"],
        "optional": [],
        "example": {"action": "delete", "id": "$temp"},
    },
    "add-3d-text": {
        "desc": "Create Keyflow-style 3D per-character staggered glossy typography (parent <nullobj> + 3D character <text> layers, 100% compatible with AbsentMotion, Official Alight Motion, and Keyflow .kf).",
        "required": ["text"],
        "optional": [
            "start_ms", "end_ms", "parent_id", "font_path", "font_size", "color", "gradient",
            "delay_ms", "anim_dur_ms", "from_rot_x", "from_rot_y", "from_rot_z",
            "from_x", "from_y", "from_z", "from_scale", "from_opacity", "ease",
            "glossy_bevel", "deep_glow", "motion_blur", "x", "y", "z", "rot_x", "rot_y", "rotation", "scale", "save_as",
        ],
        "example": {
            "action": "add-3d-text",
            "text": "JEALOUSY",
            "start_ms": 0,
            "end_ms": 2500,
            "font_size": 96,
            "delay_ms": 45,
            "from_rot_x": 60,
            "from_rot_y": 55,
            "from_y": 50,
            "from_scale": 0.6,
            "from_opacity": 0.0,
            "ease": "kf-overshoot",
            "glossy_bevel": True,
            "deep_glow": True,
            "motion_blur": True,
            "save_as": "hero_word",
        },
    },
    "set-frame-remap": {
        "desc": "Apply a Keyflow-style curved non-linear time-remap speed-ramp (<embedScene><frame>) to an existing video <shape> (auto-wrapped into an <embedScene>) or an existing <embedScene>.",
        "required": ["id", "keyframes"],
        "optional": ["fps", "save_as"],
        "example": {
            "action": "set-frame-remap",
            "id": "$clip1",
            "keyframes": [
                {"t": 0.0, "ms": 0},
                {"t": 0.45, "ms": 2200, "ease": "kf-whip"},
                {"t": 1.0, "ms": 3000, "ease": "kf-overshoot"},
            ],
            "save_as": "clip1_ramp",
        },
    },
}


def get_batch_schema(action: Optional[str] = None) -> Dict[str, Any]:
    """Return structured schema documentation for one or all `amx batch` actions."""
    if action:
        k = action.strip().lower()
        if k == "toggle-fx":
            k = "fx-flags"
        if k not in BATCH_ACTION_SCHEMAS:
            raise ValueError(f"Unknown batch action '{action}'. Available ({len(BATCH_ACTION_SCHEMAS)}): {', '.join(sorted(BATCH_ACTION_SCHEMAS.keys()))}")
        return {"action": k, **BATCH_ACTION_SCHEMAS[k]}
    return {"count": len(BATCH_ACTION_SCHEMAS), "actions": BATCH_ACTION_SCHEMAS}


def apply_batch_ops(
    scene_path: Path,
    out_path: Path,
    ops: List[Dict[str, Any]],
    dry_run: bool = False,
    init: bool = False,
    validate: bool = False,
    media_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Execute an ordered list of declarative scene/layer/group/svg/rig/caption operations in memory with 1 atomic XML write at the end.

    Supports `"save_as": "name"` on any op (including dotted rig sub-IDs like `$rig.cam`, `$rig.root`, `$rig.last`, `$vel.master`, `$vel.beat0`),
    `"$prev"` references, `init=True` (or auto-init when scene does not exist and op #0 is `set-scene`), `dry_run=True`, and `validate=True`.
    """
    global _BATCH_TREE_CTX
    import tempfile
    from .motion_gen import (
        CAMERA_CHOREOGRAPHIES,
        CAMERA_MOVE_PRESETS,
        build_camera3d_rig,
        build_camera_choreography_waypoints,
        build_camera_sequence_waypoints,
        build_dual_phase_xml,
        build_shape_morph_xml,
        build_speedramp_xml,
        build_velocity_rig,
    )

    if not isinstance(ops, list) or not ops:
        raise ValueError("Batch requires a non-empty 'ops' list.")

    results: List[Any] = []
    last_id: Any = None
    saved_vars: Dict[str, int] = {}

    def _resolve_ref(val: Any) -> Any:
        if isinstance(val, str) and val.startswith("$"):
            if val in ("$prev", "$last_id"):
                if last_id is None:
                    raise ValueError(f"Cannot resolve '{val}': no previous layer/group ID created in batch.")
                return last_id
            vname = val[1:]
            if vname not in saved_vars:
                raise ValueError(f"Unknown batch variable '{val}'. Defined: {sorted(saved_vars.keys())}")
            return saved_vars[vname]
        if isinstance(val, list):
            return [_resolve_ref(x) for x in val]
        return val

    first_act = str(ops[0].get("action", "")).strip().lower() if isinstance(ops[0], dict) else ""
    auto_init = init or (not scene_path.exists() and first_act == "set-scene")
    if auto_init:
        root_new = ET.Element("scene", {
            "title": "Project",
            "width": "1080",
            "height": "1080",
            "exportWidth": "1080",
            "exportHeight": "1080",
            "fps": "30",
            "totalTime": "10000",
            "bgcolor": "#ff000000",
        })
        tree_mem = ET.ElementTree(root_new)
    else:
        tree_mem = ET.parse(scene_path)
    prev_ctx = _BATCH_TREE_CTX
    _BATCH_TREE_CTX = tree_mem
    try:
        for idx_op, raw_op in enumerate(ops):
            op = dict(raw_op)
            save_as = op.pop("save_as", None)
            for rk in ("id", "parent_id", "group_id", "source_id", "path_layer", "pathLayer", "ungroup_id", "to_ids", "layer_ids", "ids", "from_id"):
                if rk in op and op[rk] is not None:
                    op[rk] = _resolve_ref(op[rk])

            act = str(op.get("action", "")).strip().lower()
            r: Dict[str, Any]

            if act == "clear":
                root_c = tree_mem.getroot()
                keep_bm = bool(op.get("keep_bookmarks", True))
                keep_med = bool(op.get("keep_media", True))
                keep_aud = bool(op.get("keep_audio", False))
                removed_n = 0
                for child in list(root_c):
                    if child.tag == "bookmark" and keep_bm:
                        continue
                    if child.tag == "media" and keep_med:
                        continue
                    if child.tag == "audio" and keep_aud:
                        continue
                    root_c.remove(child)
                    removed_n += 1
                r = {"action": "clear", "removed": removed_n, "output": str(out_path)}
            elif act == "set-scene":
                r = set_scene_attributes(
                    scene_path,
                    out_path,
                    title=op.get("title"),
                    bgcolor=op.get("bgcolor", op.get("bg")),
                    total_time=int(op["totalTime"]) if op.get("totalTime") is not None else (int(op["total_time"]) if op.get("total_time") is not None else None),
                    dur=float(op["dur"]) if op.get("dur") is not None else None,
                    width=int(op["width"]) if op.get("width") is not None else None,
                    height=int(op["height"]) if op.get("height") is not None else None,
                    export_width=int(op["exportWidth"]) if op.get("exportWidth") is not None else (int(op["export_width"]) if op.get("export_width") is not None else None),
                    export_height=int(op["exportHeight"]) if op.get("exportHeight") is not None else (int(op["export_height"]) if op.get("export_height") is not None else None),
                    fps=float(op["fps"]) if op.get("fps") is not None else None,
                    depth_order=op.get("depthOrder") if op.get("depthOrder") is not None else op.get("depth_order"),
                    depth_sort=op.get("depthSort") if op.get("depthSort") is not None else op.get("depth_sort"),
                    precompose=op.get("precompose"),
                )
            elif act == "add":
                font_val = op.get("font")
                is_font_uri = isinstance(font_val, str) and ("?" in font_val)
                f_path = op.get("font_path") or (font_val if font_val and not is_font_uri and (str(font_val).endswith((".ttf", ".otf")) or "/" in str(font_val) or "\\" in str(font_val)) else None)
                f_fam = op.get("font_family") or (font_val if font_val and not is_font_uri and not f_path else None)
                pid_add = int(op["parent_id"]) if op.get("parent_id") is not None else None
                r = add_layer(
                    scene_path, out_path,
                    kind=str(op.get("kind", "shape")),
                    label=op.get("label"),
                    start_ms=int(op.get("start_ms", 0)),
                    end_ms=int(op["end_ms"]) if op.get("end_ms") is not None else None,
                    src=op.get("src"),
                    text=op.get("text"),
                    shape=str(op.get("shape", ".rect")),
                    color=_norm_argb(str(op.get("color", "#ffffffff"))),
                    font_path=f_path,
                    font_family=f_fam,
                    font_size=float(op.get("font_size", 72.0)),
                    blending=op.get("blending"),
                    parent_id=pid_add,
                    three_d=bool(op.get("three_d", False)),
                    layer_id=int(op["id"]) if op.get("id") is not None else None,
                    insert_index=int(op["insert_index"]) if op.get("insert_index") is not None else None,
                    gain=float(op.get("gain", 1.0)),
                    fade_in_ms=int(op.get("fade_in_ms", 0)),
                    fade_out_ms=int(op.get("fade_out_ms", 0)),
                    keep_pitch=bool(op.get("keep_pitch", True)),
                    group_id=int(op["group_id"]) if op.get("group_id") is not None else None,
                )
                nid_add = int(r["id"])
                if is_font_uri:
                    set_layer_property(scene_path, out_path, nid_add, "font", str(font_val))
                for extra_k in (
                    "size", "align", "speed", "inTime", "outTime", "wrapWidth", "pose",
                    "pathLayer", "textMetrics", "mixPieces", "noiseId", "blendSource",
                    "_fontWeight", "_fontItalic", "_fontAxes", "_fontVariation", "_letterSpacing", "_lineSpacing",
                ):
                    if op.get(extra_k) is not None:
                        set_layer_property(scene_path, out_path, nid_add, extra_k, str(op[extra_k]))
                for snake_k, xml_k in (
                    ("path_layer", "pathLayer"), ("text_metrics", "textMetrics"), ("mix_pieces", "mixPieces"),
                    ("noise_id", "noiseId"), ("blend_source", "blendSource"),
                    ("font_weight", "_fontWeight"), ("font_italic", "_fontItalic"),
                    ("font_axes", "_fontAxes"), ("font_variation", "_fontVariation"),
                    ("letter_spacing", "_letterSpacing"), ("line_spacing", "_lineSpacing"),
                ):
                    if op.get(snake_k) is not None and op.get(xml_k) is None:
                        v_s = "true" if op[snake_k] is True else ("false" if op[snake_k] is False else str(op[snake_k]))
                        set_layer_property(scene_path, out_path, nid_add, xml_k, v_s)
                if (op.get("font_variation") is not None or op.get("_fontVariation") is not None) and op.get("font_axes") is None and op.get("_fontAxes") is None:
                    set_layer_property(scene_path, out_path, nid_add, "_fontAxes", "true")
                root_mem = tree_mem.getroot()
                _, added_el, _ = _find_layer(root_mem, nid_add)
                if added_el is not None:
                    tr_applied = _apply_inline_transform(
                        added_el, op,
                        float(root_mem.attrib.get("width", 1080)),
                        float(root_mem.attrib.get("height", 1080)),
                        pid_add,
                    )
                    if tr_applied:
                        r["transform"] = tr_applied
                    styles_applied = _apply_layer_styles(added_el, op)
                    if styles_applied:
                        r["styles"] = styles_applied
                    if added_el.tag == "camera":
                        cam_applied = _apply_camera_blocks(added_el, op)
                        if cam_applied:
                            r["camera"] = cam_applied
                    if added_el.tag == "model" and isinstance(op.get("materials"), list):
                        r["materials"] = _apply_model_materials(added_el, op["materials"])
                    for ef_spec in list(op.get("effects") or []):
                        eid = ef_spec.get("effect") or ef_spec.get("id")
                        if eid:
                            ef_params = {str(k): str(v) for k, v in (ef_spec.get("params") or {}).items()}
                            add_effect_to_layer(
                                scene_path, out_path, nid_add, str(eid), ef_params,
                                hidden=ef_spec.get("hidden"),
                                locally_applied=ef_spec.get("locally_applied", ef_spec.get("locallyApplied")),
                                apply_to_children=ef_spec.get("apply_to_children", ef_spec.get("applyToChildren")),
                            )
            elif act in ("add-svg", "add-path"):
                r = _add_svg_or_path_in_tree(tree_mem, op)
            elif act == "add-morph":
                root_mem = tree_mem.getroot()
                used = _all_ids(root_mem)
                w_m = int(float(root_mem.attrib.get("width", "1080")))
                h_m = int(float(root_mem.attrib.get("height", "1080")))
                total_m = int(float(root_mem.attrib.get("totalTime", "10000")))
                st_m = int(op.get("start_ms", 0))
                et_m = int(op["end_ms"]) if op.get("end_ms") is not None else total_m
                dur_m = max(0.05, float(op.get("dur", (et_m - st_m) / 1000.0)))
                nid_m = _next_id(used, int(op["id"]) if op.get("id") is not None else None)
                m_res = build_shape_morph_xml(
                    str(op.get("shape_a", "circle")),
                    str(op.get("shape_b", "star")),
                    dur_sec=dur_m, width=w_m, height=h_m,
                    radius=float(op.get("radius", 240.0)),
                    knots=int(op.get("knots", 16)),
                    keyflow=str(op.get("keyflow", "silk")),
                    fill_color=_norm_argb(str(op.get("color", op.get("fill_color", "#ffe8c58a")))),
                    layer_id=nid_m,
                    pingpong=bool(op.get("pingpong", False)),
                )
                m_el = ET.fromstring(m_res["xml"])
                m_el.attrib["startTime"] = str(st_m)
                m_el.attrib["endTime"] = str(et_m)
                if op.get("label"):
                    m_el.attrib["label"] = str(op["label"])
                pid_m = int(op["parent_id"]) if op.get("parent_id") is not None else None
                if pid_m is not None:
                    m_el.attrib["parent"] = str(pid_m)
                if op.get("blending"):
                    m_el.attrib["blending"] = str(op["blending"])
                if op.get("three_d"):
                    m_el.attrib["threeD"] = "true"
                _apply_inline_transform(m_el, op, float(w_m), float(h_m), pid_m)
                _apply_layer_styles(m_el, op)
                gid_m = int(op["group_id"]) if op.get("group_id") is not None else None
                _resolve_target_container(root_mem, gid_m).append(m_el)
                for ef_spec in list(op.get("effects") or []):
                    eid = ef_spec.get("effect") or ef_spec.get("id")
                    if eid:
                        add_effect_to_layer(scene_path, out_path, nid_m, str(eid), {str(k): str(v) for k, v in (ef_spec.get("params") or {}).items()})
                r = {"action": "add-morph", "id": nid_m, "shapeA": op.get("shape_a", "circle"), "shapeB": op.get("shape_b", "star"), "knots": int(op.get("knots", 16)), "output": str(out_path)}
            elif act == "add-bookmarks":
                raw_ms = list(op.get("times_ms") or op.get("beats_ms") or [])
                if not raw_ms and op.get("times_sec"):
                    raw_ms = [int(round(float(s) * 1000.0)) for s in op["times_sec"]]
                r = add_scene_bookmarks(scene_path, out_path, [int(round(float(x))) for x in raw_ms], clear=bool(op.get("clear", False)))
            elif act == "speedramp":
                tid_sr = int(op["id"])
                root_mem = tree_mem.getroot()
                _, sr_el, _ = _find_layer(root_mem, tid_sr)
                if sr_el is None:
                    raise ValueError(f"Layer id={tid_sr} not found for 'speedramp'.")
                if sr_el.tag != "embedScene":
                    raise ValueError(f"Layer id={tid_sr} is <{sr_el.tag}>, expected <embedScene> for 'speedramp'.")
                raw_keys = op.get("keys")
                parsed_keys: List[Tuple[float, float]] = []
                if isinstance(raw_keys, str):
                    for part in raw_keys.split(","):
                        if ":" in part:
                            t_s, s_s = part.split(":", 1)
                            parsed_keys.append((float(t_s.strip()), float(s_s.strip())))
                elif isinstance(raw_keys, list):
                    for item in raw_keys:
                        if isinstance(item, dict):
                            parsed_keys.append((float(item["t"]), float(item["speed"])))
                        else:
                            parsed_keys.append((float(item[0]), float(item[1])))
                st_sr = int(float(sr_el.attrib.get("startTime", "0")))
                et_sr = int(float(sr_el.attrib.get("endTime", root_mem.attrib.get("totalTime", "5000"))))
                dur_sr = float(op.get("dur", max(0.1, (et_sr - st_sr) / 1000.0)))
                fps_sr = float(op.get("fps", float(root_mem.attrib.get("fps", "30"))))
                sr = build_speedramp_xml(
                    dur_sec=dur_sr, speed_keys=parsed_keys, fps=fps_sr,
                    samples=int(op.get("samples", 24)),
                    start_frame=float(op.get("start_frame", 0.0)),
                )
                old_fr = sr_el.find("frame")
                if old_fr is not None:
                    sr_el.remove(old_fr)
                sr_el.append(ET.fromstring(sr["xml"]))
                inner_sc = sr_el.find("scene")
                if inner_sc is not None and op.get("retime") is not None:
                    inner_sc.attrib["retime"] = str(op["retime"])
                if op.get("inTime") is not None:
                    sr_el.attrib["inTime"] = str(int(op["inTime"]))
                if op.get("retimeLength") is not None:
                    sr_el.attrib["retimeLength"] = str(int(op["retimeLength"]))
                r = {"action": "speedramp", "layerId": tid_sr, "keyframes": len(sr["keyframes"]), "totalSourceFrames": sr["totalSourceFramesConsumed"], "output": str(out_path)}
            elif act == "style":
                tid_s = int(op["id"])
                _, sty_el, _ = _find_layer(tree_mem.getroot(), tid_s)
                if sty_el is None:
                    raise ValueError(f"Layer id={tid_s} not found for 'style'.")
                applied_s = _apply_layer_styles(sty_el, op)
                if sty_el.tag == "camera":
                    applied_s.extend(_apply_camera_blocks(sty_el, op))
                r = {"action": "style", "layerId": tid_s, "styles": applied_s}
            elif act == "add-fx":
                params = {str(k): str(v) for k, v in (op.get("params") or {}).items()}
                r = add_effect_to_layer(
                    scene_path, out_path, int(op["id"]), str(op["effect"]), params,
                    hidden=op.get("hidden"),
                    locally_applied=op.get("locally_applied", op.get("locallyApplied")),
                    apply_to_children=op.get("apply_to_children", op.get("applyToChildren")),
                )
            elif act == "remove-fx":
                r = remove_effect_from_layer(
                    scene_path, out_path, int(op["id"]), str(op["effect"]),
                    effect_index=int(op.get("effect_index", 0)),
                    remove_all=bool(op.get("all", False)),
                )
            elif act in ("fx-flags", "toggle-fx"):
                r = update_effect_flags(
                    scene_path, out_path, int(op["id"]), str(op["effect"]),
                    effect_index=int(op.get("effect_index", 0)),
                    hidden=op.get("hidden"),
                    locally_applied=op.get("locally_applied", op.get("locallyApplied")),
                    apply_to_children=op.get("apply_to_children", op.get("applyToChildren")),
                )
            elif act == "link":
                r = link_layer_property(
                    scene_path, out_path, int(op["id"]), str(op["prop"]),
                    source_id=int(op.get("source_id", op.get("from_id"))),
                    source_prop=str(op.get("source_prop", op.get("from_prop", op["prop"]))),
                    source_kind=str(op.get("source_kind", "transform")),
                    source_effect=op.get("source_effect"),
                    component=int(op.get("component", 0)),
                    source_component=int(op.get("source_component", 0)),
                    multiply=float(op.get("multiply", 1.0)),
                    add=float(op.get("add", 0.0)),
                    delay=float(op.get("delay", 0.0)),
                    fallback=float(op.get("fallback", 0.0)),
                    effect_id=op.get("effect"),
                    effect_index=int(op.get("effect_index", 0)),
                    prop_type=op.get("prop_type"),
                )
            elif act == "unlink":
                r = unlink_layer_property(
                    scene_path, out_path, int(op["id"]), str(op["prop"]),
                    component=int(op["component"]) if op.get("component") is not None else None,
                    effect_id=op.get("effect"),
                    effect_index=int(op.get("effect_index", 0)),
                )
            elif act == "add-audio-fx":
                params = {str(k): str(v) for k, v in (op.get("params") or {}).items()}
                r = add_audio_effect_to_layer(scene_path, out_path, int(op["id"]), str(op["effect"]), params)
            elif act == "remove-audio-fx":
                r = remove_audio_effect_from_layer(
                    scene_path, out_path, int(op["id"]), str(op["effect"]),
                    fx_index=int(op.get("fx_index", op.get("effect_index", 0))),
                    remove_all=bool(op.get("all", False)),
                )
            elif act == "set-material":
                tid_m = int(op["id"])
                _, mod_el, _ = _find_layer(tree_mem.getroot(), tid_m)
                if mod_el is None:
                    raise ValueError(f"Layer id={tid_m} not found for 'set-material'.")
                mats = op.get("materials") if isinstance(op.get("materials"), list) else [op]
                r = {"action": "set-material", "layerId": tid_m, "indices": _apply_model_materials(mod_el, mats), "output": str(out_path)}
            elif act == "set":
                prop_n = str(op.get("prop", ""))
                style_keys = {"corner_radius", "fill_type", "fill_color", "gradient", "stroke_color", "stroke_width", "border_color", "border_width", "borders", "shadow"}
                cam_block_keys = {"fog", "focus_blur", "camera_type", "projection"}
                if prop_n in style_keys or any(k in op for k in style_keys) or prop_n in cam_block_keys or any(k in op for k in cam_block_keys):
                    tid_s = int(op["id"])
                    _, sty_el, _ = _find_layer(tree_mem.getroot(), tid_s)
                    if sty_el is None:
                        raise ValueError(f"Layer id={tid_s} not found for 'set'.")
                    sty_op = dict(op)
                    if (prop_n in style_keys or prop_n in cam_block_keys) and "value" in op:
                        sty_op[prop_n] = op["value"]
                    applied_all = _apply_layer_styles(sty_el, sty_op)
                    if sty_el.tag == "camera":
                        applied_all.extend(_apply_camera_blocks(sty_el, sty_op))
                    r = {"action": "set", "layerId": tid_s, "applied": applied_all}
                else:
                    r = set_layer_property(
                        scene_path, out_path, int(op["id"]), prop_n, str(op["value"]),
                        effect_id=op.get("effect"), prop_type=op.get("prop_type"),
                        effect_index=int(op.get("effect_index", 0)),
                    )
            elif act == "set-kf":
                r = set_layer_keyframe(
                    scene_path, out_path, int(op["id"]), str(op["prop"]), float(op["t"]), str(op["value"]),
                    easing=op.get("easing") or op.get("e"), effect_id=op.get("effect"),
                    prop_type=op.get("prop_type"), clear=bool(op.get("clear", False)),
                    effect_index=int(op.get("effect_index", 0)),
                )
            elif act == "set-kfs":
                keys = list(op.get("keys") or [])
                if not keys:
                    raise ValueError(f"Batch op #{idx_op} 'set-kfs' requires non-empty 'keys' list.")
                if len(keys) >= 2 and (keys[0].get("easing") or keys[0].get("e")) and all(not (k.get("easing") or k.get("e")) for k in keys[1:]):
                    keys = [dict(k) for k in keys]
                    keys[1]["easing"] = keys[0].pop("easing", None) or keys[0].pop("e", None)
                for k_i, k in enumerate(keys):
                    set_layer_keyframe(
                        scene_path, out_path, int(op["id"]), str(op["prop"]),
                        float(k["t"]), str(k["v"]), easing=k.get("easing") or k.get("e"),
                        effect_id=op.get("effect"), prop_type=op.get("prop_type"),
                        clear=bool(op.get("clear", False)) and k_i == 0,
                        effect_index=int(op.get("effect_index", 0)),
                    )
                r = {"action": "set-kfs", "layerId": int(op["id"]), "prop": op["prop"], "count": len(keys), "output": str(out_path)}
            elif act == "dual-phase":
                dp = build_dual_phase_xml(
                    str(op["prop"]), str(op["in_peak"]), str(op["mid"]), str(op["out_peak"]),
                    preset=str(op.get("preset", "silk")),
                    custom_bezier=tuple(op["bezier"]) if op.get("bezier") else None,
                    mid_t=float(op.get("mid_t", 0.45)),
                    prop_type=op.get("prop_type"),
                )
                kf = dp["keyflow"]
                mt = max(0.05, min(0.95, float(op.get("mid_t", 0.45))))
                pts = [
                    (0.0, str(op["in_peak"]), None),
                    (mt, str(op["mid"]), _bezier_expr(kf["arrive"])),
                    (1.0, str(op["out_peak"]), _bezier_expr(kf["depart"])),
                ]
                for k_i, (kt, kv, ke) in enumerate(pts):
                    set_layer_keyframe(
                        scene_path, out_path, int(op["id"]), str(op["prop"]),
                        kt, kv, easing=ke, effect_id=op.get("effect"),
                        prop_type=op.get("prop_type"), clear=(k_i == 0),
                        effect_index=int(op.get("effect_index", 0)),
                    )
                r = {"action": "dual-phase", "layerId": int(op["id"]), "prop": op["prop"], "preset": dp["preset"], "output": str(out_path)}
            elif act == "add-captions":
                r = _add_captions_bulk(scene_path, out_path, op)
            elif act == "add-rig":
                root = tree_mem.getroot()
                used = _all_ids(root)
                base_id = int(op.get("base_id") or (max(used, default=199) + 1))
                w = int(float(root.attrib.get("width", "1080")))
                h = int(float(root.attrib.get("height", "1080")))
                dur_s = float(op.get("dur") or (float(root.attrib.get("totalTime", "10000")) / 1000.0))
                rtype = str(op.get("rig_type", op.get("type", "camera3d"))).lower()
                if rtype == "camera3d":
                    root.attrib["depthOrder"] = "true"
                    cam_z = float(op.get("camera_z", -1250.0))
                    rack = [float(x) for x in op["rack_focus"]] if op.get("rack_focus") else None
                    if op.get("choreography"):
                        ch_key = str(op["choreography"]).strip().lower().replace("-", "_")
                        b_ms = [float(b) for b in op["beats_ms"]] if op.get("beats_ms") else None
                        wps = build_camera_choreography_waypoints(ch_key, beats_ms=b_ms, dur_sec=dur_s)
                        if ch_key == "editorial_drift" and not rack:
                            rack = [abs(cam_z) - 260.0, abs(cam_z), abs(cam_z) + 280.0]
                    elif op.get("sequence"):
                        seq = op["sequence"] if isinstance(op["sequence"], list) else [m.strip() for m in str(op["sequence"]).split(",")]
                        wps = build_camera_sequence_waypoints(seq)
                    elif op.get("move"):
                        wps = list(CAMERA_MOVE_PRESETS[str(op["move"]).lower()])
                        if str(op["move"]).lower() == "rack-focus" and not rack:
                            rack = [abs(cam_z) - 320.0, abs(cam_z), abs(cam_z) + 340.0]
                    else:
                        raw_wps = op.get("waypoints") or [[0, 0, 0, 0, 0], [1, 0, 0, -400, 0]]
                        wps = [tuple(float(v) for v in wp) for wp in raw_wps]
                    fb_opt = op.get("focus_blur")
                    if fb_opt is None and any(op.get(k) is not None for k in ("focus_strength", "focus_dof", "focus_distance")):
                        fb_opt = {}
                    if isinstance(fb_opt, dict):
                        fb_opt = dict(fb_opt)
                        if op.get("focus_strength") is not None:
                            fb_opt.setdefault("strength", op["focus_strength"])
                        if op.get("focus_dof") is not None:
                            fb_opt.setdefault("depth_of_field", op["focus_dof"])
                        if op.get("focus_distance") is not None:
                            fb_opt.setdefault("distance", op["focus_distance"])
                    fog_opt = op.get("fog")
                    if fog_opt is None and any(op.get(k) is not None for k in ("fog_color", "fog_near", "fog_near_z", "fog_far", "fog_far_z")):
                        fog_opt = {}
                    if isinstance(fog_opt, dict):
                        fog_opt = dict(fog_opt)
                        if op.get("fog_color") is not None:
                            fog_opt.setdefault("color", op["fog_color"])
                        if op.get("fog_near") is not None or op.get("fog_near_z") is not None:
                            fog_opt.setdefault("near_z", op.get("fog_near", op.get("fog_near_z")))
                        if op.get("fog_far") is not None or op.get("fog_far_z") is not None:
                            fog_opt.setdefault("far_z", op.get("fog_far", op.get("fog_far_z")))
                    rig = build_camera3d_rig(
                        wps, dur_sec=dur_s, width=w, height=h, fov=float(op.get("fov", 45.0)),
                        camera_z=cam_z, preset=str(op.get("preset", "smooth")),
                        with_shake_null=str(op.get("shake_mode", "subtle")) != "none",
                        with_focus_blur=bool(op.get("with_focus_blur", True)),
                        base_id=base_id, shake_mode=str(op.get("shake_mode", "subtle")), rack_focus=rack,
                        focus_blur=fb_opt, fog=fog_opt,
                    )
                else:
                    beats = [float(b) for b in (op.get("beats_ms") or [0, 500, 1000, 1500])]
                    rig = build_velocity_rig(beats, dur_sec=dur_s, width=w, height=h, preset=str(op.get("preset", "smooth")), base_id=base_id)
                frag = ET.fromstring(f"<_wrap>{rig['xml']}</_wrap>")
                for ch in list(frag):
                    root.append(ch)
                r = {"action": "add-rig", "rigType": rtype, "id": rig.get("cameraId") or rig.get("masterNullId"), "rig": {k: v for k, v in rig.items() if k != "xml"}, "output": str(out_path)}
                # Expose dotted sub-IDs when save_as is provided
                if save_as:
                    pfx = str(save_as)
                    if rtype == "camera3d":
                        saved_vars[f"{pfx}.cam"] = int(rig["cameraId"])
                        saved_vars[f"{pfx}.root"] = int(rig["rootNullId"])
                        saved_vars[f"{pfx}.last"] = int(rig["lastNullId"])
                        saved_vars[f"{pfx}.null"] = int(rig["lastNullId"])
                        for m_i, mid in enumerate(rig.get("moveNullIds") or []):
                            saved_vars[f"{pfx}.move{m_i}"] = int(mid)
                    else:
                        saved_vars[f"{pfx}.master"] = int(rig["masterNullId"])
                        saved_vars[f"{pfx}.root"] = int(rig["masterNullId"])
                        saved_vars[f"{pfx}.null"] = int(rig["masterNullId"])
                        for b_i, bid in enumerate(rig.get("beatNullIds") or []):
                            saved_vars[f"{pfx}.beat{b_i}"] = int(bid)
            elif act == "group":
                ids = [int(x) for x in (op.get("layer_ids") or op.get("ids") or [])]
                r = group_layers(scene_path, out_path, ids, mode=str(op.get("mode", "group")), label=str(op.get("label", "Group")))
            elif act == "ungroup":
                r = ungroup_layer(scene_path, out_path, int(op.get("ungroup_id", op.get("id"))))
            elif act == "split":
                r = split_layer(scene_path, out_path, int(op["id"]), int(op["at_ms"]))
            elif act == "duplicate":
                r = duplicate_layer(scene_path, out_path, int(op["id"]), offset_ms=int(op.get("offset_ms", 0)), label=op.get("label"))
            elif act == "copy-fx":
                r = copy_effects(scene_path, out_path, int(op.get("from_id", op.get("id"))), [int(x) for x in op["to_ids"]], replace=bool(op.get("replace", False)))
            elif act == "copy-style":
                r = copy_layer_style(scene_path, out_path, int(op.get("from_id", op.get("id"))), [int(x) for x in op["to_ids"]])
            elif act == "parent":
                pid = op.get("parent_id")
                t_ids = [int(x) for x in op["ids"]] if op.get("ids") else [int(op["id"])]
                r = set_layer_parent(scene_path, out_path, t_ids, int(pid) if pid is not None else None, clipping_mask=op.get("clipping_mask"))
            elif act == "parent-weight":
                r = parent_helper_weights(
                    scene_path, out_path, int(op["id"]), int(op["parent_id"]),
                    pos_weight=float(op.get("pos_weight", 1.0)), rot_weight=float(op.get("rot_weight", 1.0)),
                    scale_weight=float(op.get("scale_weight", 1.0)), delay_sec=float(op.get("delay_sec", 0.0)),
                )
            elif act == "auto-orient":
                r = auto_orient_to_path(scene_path, out_path, int(op["id"]), angle_offset=float(op.get("angle_offset", 0.0)), samples=int(op.get("samples", 24)))
            elif act == "loop":
                p_ms = float(op["pause_ms"]) if op.get("pause_ms") is not None else float(op.get("pause", 0.0))
                r = set_keyframe_loop(scene_path, out_path, int(op["id"]), str(op.get("prop", "scale")), mode=str(op.get("mode", "repeat")), pause_ms=p_ms)
            elif act == "motion":
                r = apply_motion_preset(scene_path, out_path, int(op["id"]), str(op["preset"]), dur_frac=float(op.get("dur_frac", 0.35)), keyflow=str(op.get("keyflow", "silk")))
            elif act == "flip":
                r = flip_layer(scene_path, out_path, int(op["id"]), axis=str(op.get("axis", "h")))
            elif act == "fit":
                r = fit_layer_to_canvas(scene_path, out_path, int(op["id"]), mode=str(op.get("mode", "fill")))
            elif act == "crop":
                c = op["crop"]
                if isinstance(c, str):
                    c = [float(x) for x in c.split(",")]
                r = crop_layer(scene_path, out_path, int(op["id"]), (float(c[0]), float(c[1]), float(c[2]), float(c[3])))
            elif act == "trim":
                r = trim_layer_time(
                    scene_path, out_path, int(op["id"]),
                    start_ms=int(op["start_ms"]) if op.get("start_ms") is not None else None,
                    end_ms=int(op["end_ms"]) if op.get("end_ms") is not None else None,
                    shift_ms=int(op.get("shift_ms", 0)),
                )
            elif act == "reorder":
                r = reorder_layer(scene_path, out_path, int(op["id"]), position=str(op.get("position", "top")))
            elif act == "flags":
                r = update_layer_flags(
                    scene_path, out_path, int(op["id"]),
                    label=op.get("label"), blending=op.get("blending"),
                    hidden=op.get("hidden"), locked=op.get("locked"),
                    three_d=op.get("three_d"), clipping_mask=op.get("clipping_mask"),
                )
            elif act == "delete":
                r = delete_layer(scene_path, out_path, int(op["id"]))
            elif act == "add-3d-text":
                from .keyflow_compat import _build_effect_element, _measure_glyph_offsets

                root_el = tree_mem.getroot()
                root_el.attrib["depthOrder"] = "true"
                w_sc = float(root_el.attrib.get("width", 1920))
                h_sc = float(root_el.attrib.get("height", 1080))
                tot_sc = int(float(root_el.attrib.get("totalTime", 5000)))
                st_ms = max(0, int(op.get("start_ms", 0)))
                et_ms = max(st_ms + 1, int(op.get("end_ms", tot_sc)))
                dur_ms = max(1.0, float(et_ms - st_ms))
                txt_s = str(op.get("text", "TITLE"))
                pid_val = int(op["parent_id"]) if op.get("parent_id") is not None else None
                used = _all_ids(root_el)
                word_id = _next_id(used)
                used.add(word_id)

                wn_attr: Dict[str, str] = {
                    "id": str(word_id),
                    "label": str(op.get("label") or f"3D Word: {txt_s[:24]}"),
                    "startTime": str(st_ms),
                    "endTime": str(et_ms),
                }
                if pid_val is not None:
                    wn_attr["parent"] = str(pid_val)
                wn_el = ET.SubElement(root_el, "nullobj", wn_attr)
                wn_tr = ET.SubElement(wn_el, "transform")
                def_cx = 0.0 if pid_val is not None else w_sc * 0.5
                def_cy = 0.0 if pid_val is not None else h_sc * 0.5
                ET.SubElement(wn_tr, "location", {"value": f"{float(op.get('x', def_cx)):.2f},{float(op.get('y', def_cy)):.2f},{float(op.get('z', 0.0)):.2f}"})
                _apply_inline_transform(
                    wn_el,
                    {
                        k: op[k]
                        for k in ("x", "y", "z", "scale", "rotation", "opacity", "pivot", "tilt", "rotX", "rotY")
                        if k in op
                    },
                    w_sc,
                    h_sc,
                    pid_val,
                )
                if op.get("rot_x") is not None or op.get("rot_y") is not None:
                    _apply_inline_transform(
                        wn_el,
                        {"rotX": float(op.get("rot_x", 0.0)), "rotY": float(op.get("rot_y", 0.0))},
                        w_sc,
                        h_sc,
                        pid_val,
                    )

                am_fsize = float(op.get("font_size", 72.0))
                px_fsize = am_fsize * 3.0
                fpath_raw = str(op["font_path"]) if op.get("font_path") else None
                fpath_obj = Path(fpath_raw) if fpath_raw else None
                if fpath_obj and not fpath_obj.is_file() and media_dir and (media_dir / fpath_obj.name).is_file():
                    fpath_obj = media_dir / fpath_obj.name

                delay_ms = float(op.get("delay_ms", 45.0))
                anim_dur = float(op.get("anim_dur_ms", 650.0))
                f_rx = float(op.get("from_rot_x", 60.0))
                f_ry = float(op.get("from_rot_y", 55.0))
                f_rz = float(op.get("from_rot_z", 0.0))
                f_px = float(op.get("from_x", 0.0))
                f_py = float(op.get("from_y", 48.0))
                f_pz = float(op.get("from_z", 0.0))
                f_sc = float(op.get("from_scale", 0.65))
                f_op = max(0.0, min(1.0, float(op.get("from_opacity", 0.0))))
                from .catalog import resolve_keyflow_preset
                ease_raw_s = str(op.get("ease", "kf-overshoot")).strip()
                pkey = resolve_keyflow_preset(ease_raw_s)
                if pkey and pkey in KEYFLOW_PRESETS:
                    ease_str = _bezier_expr(KEYFLOW_PRESETS[pkey])
                else:
                    ease_str = _resolve_easing_value(ease_raw_s, 0.25) or "cubicBezier 0.0000 0.0000 0.0000 1.4000"
                glossy = bool(op.get("glossy_bevel", True))
                mblur = bool(op.get("motion_blur", True))
                fill_col = _norm_argb(str(op.get("color", "#ffffffff")))

                glyphs = _measure_glyph_offsets(txt_s, fpath_obj, px_fsize, tracking_px=float(op.get("letter_spacing", 0.0)))
                char_ids: List[int] = []
                vis_i = 0
                for ch, cx_off, ch_w in glyphs:
                    if ch == " ":
                        continue
                    cid = _next_id(used)
                    used.add(cid)
                    char_ids.append(cid)
                    t0_n = max(0.0, min(0.96, (vis_i * delay_ms) / dur_ms))
                    t1_n = max(t0_n + 0.02, min(1.0, (vis_i * delay_ms + anim_dur) / dur_ms))
                    vis_i += 1

                    c_attr: Dict[str, str] = {
                        "id": str(cid),
                        "parent": str(word_id),
                        "label": f"ch:{ch}",
                        "startTime": str(st_ms),
                        "endTime": str(et_ms),
                        "threeD": "true",
                        "fillType": "color",
                        "size": f"{am_fsize:.2f}",
                        "align": "center",
                        "wrapWidth": str(max(256, int(ch_w * 4))),
                    }
                    if fpath_raw:
                        c_attr["font"] = f"imported?name={Path(fpath_raw).name}"
                        c_attr["_fontPath"] = str(fpath_obj) if fpath_obj else fpath_raw
                    ch_el = ET.SubElement(root_el, "text", c_attr)
                    ctr = ET.SubElement(ch_el, "transform")

                    loc_el = ET.SubElement(ctr, "location")
                    s_loc = f"{cx_off + f_px:.2f},{f_py:.2f},{f_pz:.2f}"
                    e_loc = f"{cx_off:.2f},0.00,0.00"
                    if t0_n > 0.001:
                        ET.SubElement(loc_el, "kf", {"t": "0.000000", "v": s_loc})
                    ET.SubElement(loc_el, "kf", {"t": f"{t0_n:.6f}", "v": s_loc})
                    ET.SubElement(loc_el, "kf", {"t": f"{t1_n:.6f}", "v": e_loc, "e": ease_str})

                    if abs(f_sc - 1.0) > 1e-3:
                        sc_el = ET.SubElement(ctr, "scale")
                        s_v = f"{f_sc:.4f},{f_sc:.4f}"
                        if t0_n > 0.001:
                            ET.SubElement(sc_el, "kf", {"t": "0.000000", "v": s_v})
                        ET.SubElement(sc_el, "kf", {"t": f"{t0_n:.6f}", "v": s_v})
                        ET.SubElement(sc_el, "kf", {"t": f"{t1_n:.6f}", "v": "1.0000,1.0000", "e": ease_str})

                    if abs(f_rz) > 1e-3:
                        rz_el = ET.SubElement(ctr, "rotation")
                        if t0_n > 0.001:
                            ET.SubElement(rz_el, "kf", {"t": "0.000000", "v": f"{f_rz:.2f}"})
                        ET.SubElement(rz_el, "kf", {"t": f"{t0_n:.6f}", "v": f"{f_rz:.2f}"})
                        ET.SubElement(rz_el, "kf", {"t": f"{t1_n:.6f}", "v": "0.00", "e": ease_str})

                    if abs(f_rx) > 1e-3 or abs(f_ry) > 1e-3:
                        tl_el = ET.SubElement(ctr, "tilt")
                        tl_v = f"{f_rx:.2f},{f_ry:.2f}"
                        if t0_n > 0.001:
                            ET.SubElement(tl_el, "kf", {"t": "0.000000", "v": tl_v})
                        ET.SubElement(tl_el, "kf", {"t": f"{t0_n:.6f}", "v": tl_v})
                        ET.SubElement(tl_el, "kf", {"t": f"{t1_n:.6f}", "v": "0.00,0.00", "e": ease_str})

                    if abs(f_op - 1.0) > 1e-3:
                        op_el = ET.SubElement(ctr, "opacity")
                        if t0_n > 0.001:
                            ET.SubElement(op_el, "kf", {"t": "0.000000", "v": f"{f_op:.4f}"})
                        ET.SubElement(op_el, "kf", {"t": f"{t0_n:.6f}", "v": f"{f_op:.4f}"})
                        ET.SubElement(op_el, "kf", {"t": f"{t1_n:.6f}", "v": "1.0000", "e": ease_str})

                    ET.SubElement(ch_el, "fillColor", {"value": fill_col})
                    if isinstance(op.get("gradient"), dict):
                        _apply_layer_styles(ch_el, {"gradient": op["gradient"]})
                    ET.SubElement(ch_el, "content").text = ch

                    if glossy:
                        bv = _build_effect_element("smoothbevel", {
                            "style": "0.000000",
                            "blur": "18.000000",
                            "depth": "1.050000",
                            "intensity": "0.720000",
                            "angle": "135.000000",
                            "highlight": "#ffffffff",
                            "shadow": "#55000000",
                        })
                        if bv is not None:
                            ch_el.append(bv)
                    if bool(op.get("deep_glow", False)):
                        dg = _build_effect_element("deepglow", {
                            "style": "1.000000",
                            "blur": "76.000000",
                            "exposure": "-0.550000",
                            "falloff": "0.600000",
                            "threshold": "0.180000",
                            "knee": "0.350000",
                            "opacity": "0.820000",
                        })
                        if dg is not None:
                            ch_el.append(dg)
                    if mblur:
                        mb = _build_effect_element("motionblur", {"tune": "1.800000", "position": "true", "scale": "true", "rotation": "true"})
                        if mb is not None:
                            ch_el.append(mb)

                if save_as:
                    saved_vars[f"{save_as}.null"] = word_id
                    for ci, ch_id in enumerate(char_ids):
                        saved_vars[f"{save_as}.c{ci}"] = ch_id
                r = {"action": "add-3d-text", "id": word_id, "charIds": char_ids, "charCount": len(char_ids), "output": str(out_path)}
            elif act == "set-frame-remap":
                root_el = tree_mem.getroot()
                target_id = int(op["id"])
                kfs_in = op.get("keyframes") or []
                if not isinstance(kfs_in, list) or len(kfs_in) < 2:
                    raise ValueError("set-frame-remap requires 'keyframes' list with >= 2 entries (each with t and ms or frame)")
                sc_fps = float(op.get("fps") or root_el.attrib.get("fps", 60))
                target_el = None
                parent_container = root_el
                for cand_parent in [root_el] + list(root_el.iter("scene")):
                    for ch in cand_parent:
                        if ch.attrib.get("id") == str(target_id):
                            target_el = ch
                            parent_container = cand_parent
                            break
                    if target_el is not None:
                        break
                if target_el is None:
                    raise ValueError(f"Layer id={target_id} not found for set-frame-remap")

                parsed_frames: List[Tuple[float, float, Optional[str]]] = []
                max_src_ms = 1000.0
                for ki, kf_item in enumerate(kfs_in):
                    tn = max(0.0, min(1.0, float(kf_item.get("t", ki / max(1, len(kfs_in) - 1)))))
                    if "frame" in kf_item and kf_item["frame"] is not None:
                        f_val = max(0.0, float(kf_item["frame"]))
                        max_src_ms = max(max_src_ms, f_val * 1000.0 / max(1.0, sc_fps))
                    else:
                        ms_val = max(0.0, float(kf_item.get("ms", 0.0)))
                        f_val = ms_val * sc_fps / 1000.0
                        max_src_ms = max(max_src_ms, ms_val)
                    ease_raw = kf_item.get("ease") or kf_item.get("e")
                    ease_str = _resolve_easing_value(str(ease_raw), tn) if (ki > 0 and ease_raw) else None
                    parsed_frames.append((tn, f_val, ease_str))
                parsed_frames.sort(key=lambda x: x[0])

                if target_el.tag == "embedScene":
                    emb_el = target_el
                    out_id = target_id
                else:
                    # Auto-wrap <shape fillVideo="..."> into <embedScene><frame>...<scene><shape .../></scene></embedScene>
                    used_ids = _all_ids(root_el)
                    inner_id = _next_id(used_ids)
                    used_ids.add(inner_id)
                    inner_total = max(1000, int(math.ceil(max_src_ms)) + 1000)
                    sz_p = next((p for p in target_el.findall("property") if p.attrib.get("name") == "size"), None)
                    sw_h = float(root_el.attrib.get("width", 1920)) * 0.5
                    sh_h = float(root_el.attrib.get("height", 1080)) * 0.5
                    if sz_p is not None and "value" in sz_p.attrib:
                        sparts = [p.strip() for p in sz_p.attrib["value"].split(",")]
                        if len(sparts) >= 2:
                            sw_h, sh_h = float(sparts[0]), float(sparts[1])
                    vw_i = max(16, int(round(sw_h * 2.0)))
                    vh_i = max(16, int(round(sh_h * 2.0)))

                    emb_attr = {
                        "id": str(target_id),
                        "label": target_el.attrib.get("label", f"Retimed {target_id}"),
                        "startTime": target_el.attrib.get("startTime", "0"),
                        "endTime": target_el.attrib.get("endTime", root_el.attrib.get("totalTime", "5000")),
                        "fillType": "intrinsic",
                    }
                    for copy_k in ("parent", "blending", "hidden", "threeD"):
                        if copy_k in target_el.attrib:
                            emb_attr[copy_k] = target_el.attrib[copy_k]

                    emb_el = ET.Element("embedScene", emb_attr)
                    tr_orig = target_el.find("transform")
                    if tr_orig is not None:
                        emb_el.append(tr_orig)
                        target_el.remove(tr_orig)
                    for fx_orig in list(target_el.findall("effect")):
                        emb_el.append(fx_orig)
                        target_el.remove(fx_orig)

                    sub_sc = ET.SubElement(emb_el, "scene", {
                        "title": emb_attr["label"],
                        "width": str(vw_i),
                        "height": str(vh_i),
                        "totalTime": str(inner_total),
                        "fps": str(int(round(sc_fps))),
                        "precompose": "dynamicResolution",
                    })
                    target_el.attrib["id"] = str(inner_id)
                    target_el.attrib["startTime"] = "0"
                    target_el.attrib["endTime"] = str(inner_total)
                    for drop_k in ("parent", "blending", "hidden", "threeD", "inTime", "outTime", "speed"):
                        target_el.attrib.pop(drop_k, None)
                    in_tr = ET.Element("transform")
                    ET.SubElement(in_tr, "location", {"value": f"{vw_i * 0.5:.2f},{vh_i * 0.5:.2f},0.00"})
                    target_el.insert(0, in_tr)
                    sub_sc.append(target_el)

                    idx_pos = list(parent_container).index(target_el)
                    parent_container.remove(target_el)
                    parent_container.insert(idx_pos, emb_el)
                    out_id = target_id

                old_fr = emb_el.find("frame")
                if old_fr is not None:
                    emb_el.remove(old_fr)
                fr_el = ET.SubElement(emb_el, "frame")
                for ki, (tn, fv, es) in enumerate(parsed_frames):
                    kfa = {"t": f"{tn:.6f}", "v": f"{fv:.4f}"}
                    if ki > 0 and es:
                        kfa["e"] = es
                    ET.SubElement(fr_el, "kf", kfa)
                r = {"action": "set-frame-remap", "id": out_id, "keyframes": len(parsed_frames), "output": str(out_path)}
            elif act == "auto-sfx":
                from .creative_tools import sync_sfx_on_root

                sfx_mdir = Path(op["media_dir"]) if op.get("media_dir") else media_dir
                if dry_run:
                    with tempfile.TemporaryDirectory(prefix="amx_sfx_dry_") as sfx_td:
                        sfx_res = sync_sfx_on_root(
                            tree_mem.getroot(),
                            scene_path=out_path,
                            media_dir=Path(sfx_td),
                            sfx_file=Path(op["sfx_file"]) if op.get("sfx_file") else None,
                            audio_path=Path(op["audio"]) if op.get("audio") else None,
                            style=str(op.get("style", "auto")),
                            gain=float(op.get("gain", 0.22)),
                            max_hits=int(op.get("max_hits", 4)),
                            min_gap_ms=int(op.get("min_gap_ms", 1200)),
                            timestamps_ms=[int(x) for x in op["timestamps_ms"]] if op.get("timestamps_ms") else None,
                        )
                else:
                    sfx_res = sync_sfx_on_root(
                        tree_mem.getroot(),
                        scene_path=out_path,
                        media_dir=sfx_mdir,
                        sfx_file=Path(op["sfx_file"]) if op.get("sfx_file") else None,
                        audio_path=Path(op["audio"]) if op.get("audio") else None,
                        style=str(op.get("style", "auto")),
                        gain=float(op.get("gain", 0.22)),
                        max_hits=int(op.get("max_hits", 4)),
                        min_gap_ms=int(op.get("min_gap_ms", 1200)),
                        timestamps_ms=[int(x) for x in op["timestamps_ms"]] if op.get("timestamps_ms") else None,
                    )
                r = {"action": "auto-sfx", **sfx_res, "output": str(out_path)}
            else:
                raise ValueError(f"Unknown batch action '{act}' at op #{idx_op}.")

            cur_id: Optional[int] = None
            for id_key in ("id", "newId", "groupId", "rightId"):
                if id_key in r and isinstance(r[id_key], int):
                    cur_id = r[id_key]
                    last_id = cur_id
                    break
            if save_as and cur_id is not None:
                saved_vars[str(save_as)] = cur_id
            results.append(r)

        # Single atomic write to disk after ALL ops succeed (skipped on dry_run)
        if not dry_run:
            _write_xml(tree_mem, out_path, force=True)
    finally:
        _BATCH_TREE_CTX = prev_ctx

    val_report: Optional[Dict[str, Any]] = None
    overall_ok = True
    if validate:
        from .decompiler import validate_xml
        from .effects_db import load_all_effects
        known_effs = set(load_all_effects().keys())
        if dry_run:
            with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tf:
                tmp_p = Path(tf.name)
            try:
                _write_xml(tree_mem, tmp_p, force=True)
                v_ok, v_errs, v_warns = validate_xml(tmp_p, media_dir=media_dir, known_effects=known_effs)
            finally:
                tmp_p.unlink(missing_ok=True)
        else:
            v_ok, v_errs, v_warns = validate_xml(out_path, media_dir=media_dir, known_effects=known_effs)
        val_report = {"ok": v_ok, "errors": v_errs, "warnings": v_warns}
        overall_ok = v_ok

    out_dict: Dict[str, Any] = {
        "ok": overall_ok,
        "dryRun": bool(dry_run),
        "initialized": bool(auto_init),
        "scene": str(out_path),
        "opsExecuted": len(results),
        "lastId": last_id,
        "savedVars": saved_vars,
        "results": results,
    }
    if val_report is not None:
        out_dict["validation"] = val_report
    return out_dict


def _timeline_bar(st: int, et: int, total_ms: int, width: int = 24) -> str:
    if total_ms <= 0:
        return "." * width
    a = max(0, min(width - 1, int(round(st / total_ms * width))))
    b = max(a + 1, min(width, int(round(et / total_ms * width))))
    return "".join("#" if a <= i < b else "." for i in range(width))


def view_scene_xml(
    scene_path: Path,
    at_sec: Optional[float] = None,
    from_sec: Optional[float] = None,
    to_sec: Optional[float] = None,
    find: Optional[str] = None,
    tag: Optional[str] = None,
    effect: Optional[str] = None,
    ids: Optional[List[int]] = None,
    tree_mode: bool = False,
    include_xml: bool = False,
    limit: int = 80,
) -> Dict[str, Any]:
    """Fast, token-efficient filtered reader for large AbsentMotion/AM XML scenes."""
    root = ET.parse(scene_path).getroot()
    W = int(float(root.attrib.get("width", "1080")))
    H = int(float(root.attrib.get("height", "1080")))
    fps = float(root.attrib.get("fps", "30"))
    total_ms = int(float(root.attrib.get("totalTime", "0")))
    bgcolor = root.attrib.get("bgcolor", "#ff000000")
    depth_order = root.attrib.get("depthOrder", "false").lower() == "true"

    all_items: List[Dict[str, Any]] = []
    tag_counts: Dict[str, int] = {}
    media_files: List[str] = []
    audio_files: List[str] = []
    fonts_used: List[str] = []
    seen_media, seen_audio, seen_fonts = set(), set(), set()

    def _summarize_transform(el: ET.Element) -> Dict[str, str]:
        tr = el.find("transform")
        if tr is None:
            return {}
        out: Dict[str, str] = {}
        for ch in list(tr):
            kfs = ch.findall("kf")
            if kfs:
                v0 = kfs[0].attrib.get("v", "")
                v1 = kfs[-1].attrib.get("v", "")
                out[ch.tag] = f"{v0}->{v1} ({len(kfs)}kf)"
            elif "value" in ch.attrib:
                out[ch.tag] = ch.attrib["value"]
        return out

    def walk(container: ET.Element, depth: int, group_id: Optional[int]) -> None:
        for ch in list(container):
            if ch.tag not in LAYER_TAGS:
                continue
            tag_counts[ch.tag] = tag_counts.get(ch.tag, 0) + 1
            lid = int(ch.attrib["id"]) if ch.attrib.get("id", "").lstrip("-").isdigit() else 0
            st = int(float(ch.attrib.get("startTime", "0")))
            et = int(float(ch.attrib.get("endTime", str(total_ms))))
            pid_raw = ch.attrib.get("parent", "").strip()
            pid = int(pid_raw) if pid_raw.lstrip("-").isdigit() else None
            lbl = ch.attrib.get("label", "")
            text_val = (ch.findtext("content") or "").strip() if ch.tag == "text" else ""
            font_val = ch.attrib.get("_fontPath") or ch.attrib.get("font") or ""
            if font_val and font_val not in seen_fonts:
                seen_fonts.add(font_val)
                fonts_used.append(font_val)
            media = ch.attrib.get("fillImage") or ch.attrib.get("fillVideo") or (ch.attrib.get("src") if ch.tag != "audio" else "") or ""
            if media and media not in seen_media:
                seen_media.add(media)
                media_files.append(media)
            if ch.tag == "audio":
                asrc = ch.attrib.get("src", "")
                if asrc and asrc not in seen_audio:
                    seen_audio.add(asrc)
                    audio_files.append(asrc)
            fc_el = ch.find("fillColor")
            fill_color = fc_el.attrib.get("value") if fc_el is not None else None
            effs: List[str] = []
            for ef in ch.findall("effect"):
                eid = ef.attrib.get("id", "")
                if not eid:
                    continue
                n_kf = len(ef.findall(".//kf"))
                effs.append(f"{eid}({n_kf}kf)" if n_kf else eid)
            aeffs = [ae.attrib.get("type", "") for ae in ch.findall(".//audioEffects/*")]

            entry: Dict[str, Any] = {
                "id": lid,
                "tag": ch.tag,
                "label": lbl,
                "startMs": st,
                "endMs": et,
                "parent": pid,
                "groupId": group_id,
                "depth": depth,
                "blending": ch.attrib.get("blending", "normal"),
                "threeD": ch.attrib.get("threeD", "").lower() == "true",
                "hidden": ch.attrib.get("hidden", "").lower() == "true",
                "bar": _timeline_bar(st, et, total_ms),
                "transform": _summarize_transform(ch),
                "effects": effs,
                "_el": ch,
            }
            if text_val:
                entry["text"] = text_val
            if ch.tag == "text":
                entry["font"] = font_val or None
                entry["fontSize"] = ch.attrib.get("size")
            if fill_color:
                entry["color"] = fill_color
            if media:
                entry["media"] = media
            if ch.tag == "audio":
                entry["media"] = ch.attrib.get("src") or None
                if aeffs:
                    entry["audioEffects"] = aeffs
            all_items.append(entry)
            if ch.tag == "embedScene":
                inner = ch.find("scene")
                if inner is not None:
                    walk(inner, depth + 1, lid)

    walk(root, 0, None)

    id_set = set(ids) if ids else None
    at_ms = int(round(at_sec * 1000.0)) if at_sec is not None else None
    from_ms = int(round(from_sec * 1000.0)) if from_sec is not None else None
    to_ms = int(round(to_sec * 1000.0)) if to_sec is not None else None
    find_q = (find or "").strip().lower()
    tag_q = (tag or "").strip().lower()
    eff_q = (effect or "").strip().lower()

    matched: List[Dict[str, Any]] = []
    for it in all_items:
        if id_set is not None and it["id"] not in id_set:
            continue
        if at_ms is not None and not (it["startMs"] <= at_ms < it["endMs"] or (at_ms == total_ms and it["endMs"] == total_ms)):
            continue
        if from_ms is not None and it["endMs"] <= from_ms:
            continue
        if to_ms is not None and it["startMs"] >= to_ms:
            continue
        if tag_q and it["tag"].lower() != tag_q:
            continue
        if eff_q and not any(eff_q in e.lower() for e in it["effects"]):
            continue
        if find_q:
            hay = " ".join([
                str(it["id"]), it["label"], it.get("text", ""), it.get("font") or "",
                it.get("media") or "", " ".join(it["effects"]),
            ]).lower()
            if find_q not in hay:
                continue
        matched.append(it)

    # Optional parent-child tree ordering
    tree_lines: Optional[List[str]] = None
    if tree_mode:
        matched_by_id = {it["id"]: it for it in matched}
        children: Dict[Optional[int], List[Dict[str, Any]]] = {}
        for it in matched:
            p_key = it["parent"] if it["parent"] in matched_by_id else (it["groupId"] if it["groupId"] in matched_by_id else None)
            children.setdefault(p_key, []).append(it)
        ordered: List[Dict[str, Any]] = []
        tree_lines = []
        visited = set()

        def emit(node: Dict[str, Any], indent: int) -> None:
            if node["id"] in visited:
                return
            visited.add(node["id"])
            ordered.append(node)
            pfx = "  " * indent + ("|- " if indent > 0 else "")
            extra = f' "{node["text"][:28]}"' if node.get("text") else (f" [{node['media']}]" if node.get("media") else "")
            fx_tag = f" fx={len(node['effects'])}" if node["effects"] else ""
            tree_lines.append(
                f"{pfx}#{node['id']} <{node['tag']}> '{node['label']}' [{node['bar']}] "
                f"{node['startMs']}..{node['endMs']}ms{extra}{fx_tag}"
            )
            for ch in children.get(node["id"], []):
                emit(ch, indent + 1)

        for root_node in children.get(None, []):
            emit(root_node, 0)
        for it in matched:
            if it["id"] not in visited:
                emit(it, 0)
        matched = ordered

    truncated = len(matched) > limit
    shown = matched[:max(1, int(limit))]
    want_xml = include_xml or (id_set is not None)
    clean_layers: List[Dict[str, Any]] = []
    for it in shown:
        el = it.pop("_el")
        if want_xml:
            el_copy = copy.deepcopy(el)
            if hasattr(ET, "indent"):
                ET.indent(el_copy, space="  ")
            it["xml"] = ET.tostring(el_copy, encoding="unicode")
        clean_layers.append(it)
    for it in matched[len(shown):]:
        it.pop("_el", None)

    return {
        "scene": str(scene_path),
        "canvas": [W, H],
        "fps": fps,
        "totalTimeMs": total_ms,
        "bgcolor": bgcolor,
        "depthOrder": depth_order,
        "totalLayers": len(all_items),
        "matchedLayers": len(matched),
        "shownLayers": len(clean_layers),
        "truncated": truncated,
        "tagCounts": tag_counts,
        "mediaFiles": media_files,
        "audioFiles": audio_files,
        "fontsUsed": fonts_used,
        "tree": tree_lines[:max(1, int(limit))] if tree_lines is not None else None,
        "layers": clean_layers,
    }
