from __future__ import annotations

import base64
import json
import os
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import quoteattr

REPO_ROOT = Path(__file__).resolve().parent.parent
META_JSON_FILES = {"index.json", "releases.json", "foreign.json"}


def find_upstream_dir() -> Path:
    env = os.environ.get("AMX_UPSTREAM_DIR")
    if env:
        return Path(env).expanduser().resolve()
    candidates = [
        REPO_ROOT.parent / "AbsentMotion",
        Path.cwd().parent / "AbsentMotion",
        Path.cwd() / "AbsentMotion",
    ]
    for c in candidates:
        if (c / "shared" / "assets" / "effects").is_dir():
            return c.resolve()
    return (REPO_ROOT.parent / "AbsentMotion").resolve()


def _format_default(p: Dict[str, Any]) -> str:
    v = p.get("legacyDefault", p.get("default"))
    ptype = p.get("type", "float")
    if ptype == "switch":
        return "true" if v in (True, 1, "true") else "false"
    if ptype == "point" and isinstance(v, (list, tuple)):
        return ",".join(f"{float(x):.6f}" for x in v)
    if ptype == "color" and isinstance(v, str):
        return v.lower() if len(v) == 9 else "#ff" + v.lstrip("#").lower()
    if ptype == "text":
        return str("" if v is None else v)
    try:
        return f"{float(v):.6f}"
    except (TypeError, ValueError):
        return str("" if v is None else v)


def effect_json_to_runtime_xml(
    key: str,
    data: Dict[str, Any],
    assets_dir: Optional[Path] = None,
    effect_id_override: Optional[str] = None,
    inline_images: Optional[Dict[str, bytes]] = None,
) -> str:
    """Convert AbsentMotion effect JSON into 1-line runtime XML matching EffectDefinition.kt::runtimeXml()."""
    eid = effect_id_override or f"absent.{key}"
    attrs = [f"id={quoteattr(eid)}"]
    if data.get("sksl") and not data.get("native"):
        attrs.append(f"sksl={quoteattr(str(data['sksl']))}")
    if data.get("repeat"):
        attrs.append(f"repeat={quoteattr(str(data['repeat']))}")
    cond = data.get("when") or data.get("condition")
    if isinstance(cond, str) and cond:
        attrs.append(f"when={quoteattr(cond)}")
        if "above" in data:
            attrs.append(f"above={quoteattr(str(data['above']))}")
    elif isinstance(cond, dict) and cond.get("param"):
        attrs.append(f"when={quoteattr(str(cond['param']))}")
        attrs.append(f"above={quoteattr(str(cond.get('above', 0)))}")

    children: List[str] = []
    for p in data.get("params", []):
        val = _format_default(p)
        children.append(f"<param name={quoteattr(str(p['id']))} value={quoteattr(val)}/>")

    for ps in data.get("passes", []) or []:
        if not isinstance(ps, dict):
            continue
        pa = [f"target={quoteattr(str(ps.get('target', 'main')))}"]
        if ps.get("sksl"):
            pa.append(f"sksl={quoteattr(str(ps['sksl']))}")
        if ps.get("blur"):
            pa.append(f"blur={quoteattr(str(ps['blur']))}")
        pa.append(f"downsample={quoteattr(str(ps.get('downsample', 1)))}")
        if ps.get("when"):
            pa.append(f"when={quoteattr(str(ps['when']))}")
            if "above" in ps:
                pa.append(f"above={quoteattr(str(ps['above']))}")
        children.append(f"<pass {' '.join(pa)}/>")

    imgs = data.get("images")
    if isinstance(imgs, dict):
        for name, fname in imgs.items():
            raw: Optional[bytes] = None
            if inline_images and str(fname) in inline_images:
                raw = inline_images[str(fname)]
            elif assets_dir:
                fp = assets_dir / str(fname)
                if fp.is_file():
                    raw = fp.read_bytes()
            if raw:
                b64 = base64.b64encode(raw).decode("ascii")
                children.append(f"<image name={quoteattr(str(name))} png={quoteattr(b64)}/>")

    return (f"<effect {' '.join(attrs)}>" + "".join(children) + "</effect>").replace("\n", "&#10;")


_EFFECTS_CACHE: Dict[str, Dict[str, Dict[str, Any]]] = {}


def load_all_effects(upstream: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    up = upstream or find_upstream_dir()
    cache_key = str(up.resolve())
    if cache_key in _EFFECTS_CACHE:
        return _EFFECTS_CACHE[cache_key]
    eff_dir = up / "shared" / "assets" / "effects"
    if not eff_dir.is_dir():
        raise FileNotFoundError(
            f"AbsentMotion effects directory not found at {eff_dir}. "
            "Clone https://github.com/Comett1225/AbsentMotion.git side-by-side or set AMX_UPSTREAM_DIR."
        )
    out: Dict[str, Dict[str, Any]] = {}
    for jf in sorted(eff_dir.glob("*.json")):
        if jf.name in META_JSON_FILES:
            continue
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict) or "params" not in data:
            continue
        out[jf.stem] = data
    _EFFECTS_CACHE[cache_key] = out
    return out


def load_foreign_rules(upstream: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    up = upstream or find_upstream_dir()
    fp = up / "shared" / "assets" / "effects" / "foreign.json"
    if not fp.is_file():
        return {}
    data = json.loads(fp.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def load_alight_compat(upstream: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    up = upstream or find_upstream_dir()
    cf = up / "tools" / "alight_compat.json"
    if not cf.is_file():
        return {}
    raw = json.loads(cf.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return {str(it.get("id", "")).lower(): it for it in raw if isinstance(it, dict) and it.get("id")}
    return {}


def write_effects_bundle(out_path: Path, upstream: Optional[Path] = None) -> int:
    up = upstream or find_upstream_dir()
    eff_dir = up / "shared" / "assets" / "effects"
    effects = load_all_effects(up)
    lines = [effect_json_to_runtime_xml(k, v, assets_dir=eff_dir) for k, v in effects.items()]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def bundle_abmfx_pack(pack_path: Path, out_path: Path) -> int:
    """Convert an AbsentMotion community/official `.abmfx` pack archive into runtime effects.txt lines."""
    lines: List[str] = []
    with zipfile.ZipFile(pack_path) as zf:
        inline_imgs = {Path(n).name: zf.read(n) for n in zf.namelist() if n.lower().endswith(".png")}
        for name in sorted(zf.namelist()):
            if not name.lower().endswith(".json"):
                continue
            try:
                data = json.loads(zf.read(name).decode("utf-8"))
            except Exception:
                continue
            if not isinstance(data, dict) or "params" not in data:
                continue
            eid = str(data.get("id") or Path(name).stem)
            full_id = eid if "." in eid else f"absent.{eid}"
            lines.append(effect_json_to_runtime_xml(Path(name).stem, data, effect_id_override=full_id, inline_images=inline_imgs))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def search_effects(query: str = "", category: str = "", upstream: Optional[Path] = None) -> List[Dict[str, Any]]:
    effects = load_all_effects(upstream)
    q = query.strip().lower()
    cat = category.strip().lower()
    hits: List[Dict[str, Any]] = []
    for key, data in effects.items():
        name = str(data.get("name", key))
        c = str(data.get("category", ""))
        aliases = [str(x) for x in data.get("aliases", [])]
        hay = f"{key} {name} {c} {' '.join(aliases)} {data.get('description', '')}".lower()
        if q and q not in hay:
            continue
        if cat and cat not in c.lower():
            continue
        hits.append(
            {
                "key": key,
                "absentId": f"absent.{key}",
                "name": name,
                "category": c,
                "native": bool(data.get("native", False)),
                "paramCount": len(data.get("params", [])),
                "aliases": aliases,
            }
        )
    return hits


def get_effect_schema(query: str, upstream: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    up = upstream or find_upstream_dir()
    effects = load_all_effects(up)
    foreign = load_foreign_rules(up)
    q_raw = query.strip()
    q = q_raw.lower().replace("com.alightcreative.effects.", "").replace("com.alightcreative.", "").replace("absent.", "").replace("am:", "")
    q_base = re.sub(r"\d+$", "", q)

    # Native exact match ALWAYS wins unless caller explicitly asked for a foreign Alight Motion ID
    is_explicit_foreign = q_raw.lower().startswith(("com.alightcreative.", "am:"))
    foreign_hit = None
    found_key = None
    if not is_explicit_foreign and q in effects:
        found_key = q
    else:
        for fk, rule in foreign.items():
            fk_short = fk.lower().replace("com.alightcreative.effects.", "").replace("com.alightcreative.", "")
            if q_raw.lower() == fk.lower() or (is_explicit_foreign and q == fk_short) or (not is_explicit_foreign and q == fk_short):
                foreign_hit = (fk, rule)
                break
        if foreign_hit and foreign_hit[1].get("to") in effects:
            found_key = foreign_hit[1]["to"]
        elif q in effects:
            found_key = q
        elif q_base in effects:
            found_key = q_base
        else:
            for k, d in effects.items():
                aliases = [str(x).lower() for x in d.get("aliases", [])]
                if q == k.lower() or q_base == k.lower() or q in aliases or q == str(d.get("name", "")).lower():
                    found_key = k
                    break
            if not found_key:
                for k, d in effects.items():
                    if q in k.lower() or (q_base and q_base in k.lower()) or q in str(d.get("name", "")).lower():
                        found_key = k
                        break

    if not found_key:
        return None

    d = effects[found_key]
    params_info = []
    sample_props = []
    for p in d.get("params", []):
        pid = str(p.get("id", ""))
        ptype = str(p.get("type", "float"))
        default_val = _format_default(p)
        pinfo = {"id": pid, "name": p.get("name", pid), "type": ptype, "default": p.get("default")}
        for bound in ("min", "max", "unit", "options"):
            if bound in p:
                pinfo[bound] = p[bound]
        params_info.append(pinfo)
        sample_props.append(f'  <property name="{pid}" type="{ptype}" value="{default_val}"/>')

    snippet = f'<effect id="absent.{found_key}">\n' + "\n".join(sample_props) + "\n</effect>"
    res: Dict[str, Any] = {
        "key": found_key,
        "absentId": f"absent.{found_key}",
        "name": d.get("name", found_key),
        "category": d.get("category", ""),
        "description": d.get("description", ""),
        "native": bool(d.get("native", False)),
        "hasSksl": bool(d.get("sksl")),
        "hasImages": bool(d.get("images")),
        "aliases": d.get("aliases", []),
        "params": params_info,
        "xmlSnippet": snippet,
    }
    if foreign_hit:
        res["migratedFromAlightMotion"] = foreign_hit[0]
    return res
