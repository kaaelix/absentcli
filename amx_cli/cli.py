from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Optional, Tuple

from . import __version__
from .catalog import (
    KEYFLOW_PRESETS,
    KEYFLOW_SPECIAL_CURVES,
    SCHEMAS,
    compute_keyflow_mirror,
    export_ae_flow_graphs,
    keyflow_group_of,
    list_builtin_fonts,
    load_effect_packs,
    load_shapes,
    resolve_keyflow_preset,
)
from .android_tools import (
    AUDIO_EXPORT_CODECS,
    compress_video,
    convert_image,
    download_editor_asset,
    download_free_sfx,
    download_free_svg,
    enhance_media,
    extract_audio,
    generate_beat_link_xml,
    image_to_svg,
    import_svg_to_xml,
    merge_videos,
    pack_amproj,
    reverse_media,
    search_editor_assets,
    search_free_sfx,
    search_free_svgs,
    split_image_layers,
    trim_media,
    unpack_amproj,
)
from .audio_mixer import extract_xml_audio_tracks, mix_xml_audio
from .auditor import apply_guides_to_file, audit_scene
from .creative_tools import SFX_STYLES, VECTOR_GEN_KINDS, generate_vector_svg, sync_scene_sfx
from .decompiler import decompile_xml, resolve_xml_sources, validate_xml
from .keyflow_compat import export_kf_project, import_kf_project
from .deps import AI_PROFILES, check_environment, run_setup
from .editing_tools import (
    apply_audio_fx,
    cutout_image,
    generate_scene_xml,
    inpaint_media,
    prep_video_frames,
    smooth_slowmo,
    transcribe_audio,
)
from .effects_db import (
    REPO_ROOT,
    bundle_abmfx_pack,
    find_upstream_dir,
    get_effect_schema,
    load_alight_compat,
    load_all_effects,
    search_effects,
    write_effects_bundle,
)
from .migrate import export_to_alight_motion, migrate_xml_file, needs_migration
from .motion_gen import (
    CAMERA_CHOREOGRAPHIES,
    CAMERA_MOVE_PRESETS,
    MORPH_SHAPES,
    build_camera3d_rig,
    build_camera_choreography_waypoints,
    build_camera_sequence_waypoints,
    build_dual_phase_xml,
    build_path_follow_xml,
    build_shape_morph_xml,
    build_speedramp_xml,
    build_velocity_rig,
)
from .render_cache import cache_clear, cache_status, render_frames_cached
from .scene_ops import (
    ADD_LAYER_KINDS,
    AUDIO_FX_DEFAULTS,
    CREATE_RES_PRESETS,
    MOTION_PRESETS,
    apply_batch_ops,
    add_audio_effect_to_layer,
    add_effect_to_layer,
    add_layer,
    apply_motion_preset,
    auto_orient_to_path,
    copy_effects,
    copy_layer_style,
    create_project,
    crop_layer,
    delete_element,
    duplicate_layer,
    fit_layer_to_canvas,
    flip_layer,
    group_layers,
    insert_element,
    inspect_layer,
    list_elements,
    list_layers,
    parent_helper_weights,
    reorder_layer,
    save_element,
    set_keyframe_loop,
    set_layer_keyframe,
    set_layer_parent,
    set_layer_property,
    split_layer,
    trim_layer_time,
    ungroup_layer,
    update_layer_flags,
    view_scene_xml,
)
from .tracking import track_suite
from .media_tools import (
    build_compare_sheet,
    build_contact_sheet,
    check_color_contrast,
    convert_font_to_ttf,
    detect_beats,
    extract_palette,
    fetch_google_font,
    list_installed_fonts,
    parse_lyrics_file,
    probe_media,
    require_tool,
    search_google_fonts,
)


def find_render_bin() -> Path:
    env = os.environ.get("AMX_RENDER_BIN")
    if env and Path(env).is_file():
        return Path(env)
    exe_names = ("amx_render.exe", "amx_render") if os.name == "nt" else ("amx_render", "amx_render.exe")
    for name in exe_names:
        cand = REPO_ROOT / "build" / name
        if cand.is_file():
            return cand
    for name in exe_names:
        found = shutil.which(name)
        if found:
            return Path(found)
    hint = (
        r".\scripts\build_skia_windows.ps1; .\scripts\build_cli_windows.ps1"
        if os.name == "nt"
        else "./scripts/build_skia_linux.sh && ./scripts/build_cli.sh"
    )
    raise FileNotFoundError(
        f"Binary `{exe_names[0]}` not found in {REPO_ROOT / 'build'}. Build it first with:\n"
        f"  {hint}"
    )


def ensure_effects_file() -> Path:
    eff = REPO_ROOT / "build" / "effects.txt"
    if not eff.is_file():
        write_effects_bundle(eff)
    return eff


def read_scene_meta(scene_path: Path) -> Tuple[int, int, float, int]:
    root = ET.parse(scene_path).getroot()
    w = int(float(root.attrib.get("width", 1080)))
    h = int(float(root.attrib.get("height", 1080)))
    fps = float(root.attrib.get("fps", 30))
    total_ms = int(float(root.attrib.get("totalTime", 5000)))
    return w, h, fps, total_ms


def cmd_effects(args: argparse.Namespace) -> int:
    if args.bundle:
        out = Path(args.bundle)
        n = write_effects_bundle(out)
        print(f"Wrote {n} AbsentMotion effects -> {out}")
        return 0
    if args.info:
        schema = get_effect_schema(args.info)
        if not schema:
            print(f"Effect not found: {args.info}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(schema, indent=2, ensure_ascii=False))
        else:
            print(f"=== {schema['name']} ({schema['absentId']}) ===")
            print(f"Category : {schema['category']} | Native: {schema['native']} | SkSL: {schema['hasSksl']}")
            if schema.get("aliases"):
                print(f"Aliases  : {', '.join(str(a) for a in schema['aliases'])}")
            if schema.get("migratedFromAlightMotion"):
                print(f"AM ID    : {schema['migratedFromAlightMotion']}")
            print("Parameters:")
            for p in schema["params"]:
                rng = ""
                if "min" in p or "max" in p:
                    rng = f" [{p.get('min', '')}..{p.get('max', '')}]"
                print(f"  - {p['id']:18s} ({p['type']:8s}) default={p['default']}{rng}")
            print("\nXML Snippet:")
            print(schema["xmlSnippet"])
        return 0

    hits = search_effects(query=args.search or "", category=args.category or "")
    if args.json:
        print(json.dumps(hits, indent=2, ensure_ascii=False))
        return 0
    print(f"Found {len(hits)} AbsentMotion effects (upstream: {find_upstream_dir()}):")
    for h in hits[: args.limit]:
        tag = "native" if h["native"] else "sksl"
        print(f"  {h['absentId']:34s} [{tag:6s}] {h['category']:16s} params={h['paramCount']:2d}  {h['name']}")
    if len(hits) > args.limit:
        print(f"  ... ({len(hits) - args.limit} more; use --limit or --search)")
    return 0


def _known_effect_ids() -> set[str]:
    ids: set[str] = set()
    try:
        ids.update(k.lower() for k in load_all_effects().keys())
        ids.update(load_alight_compat().keys())
    except Exception:
        pass
    return ids


def cmd_validate(args: argparse.Namespace) -> int:
    ok, errs, warns = validate_xml(
        Path(args.scene),
        media_dir=Path(args.media_dir) if args.media_dir else None,
        aspect=args.aspect,
        known_effects=_known_effect_ids(),
    )
    if ok:
        print(f"PASS [amx validate] {args.scene}")
    else:
        print(f"FAIL [amx validate] {len(errs)} error(s) in {args.scene}:", file=sys.stderr)
        for e in errs:
            print(f"  [X] {e}", file=sys.stderr)
    for w in warns:
        print(f"  [!] {w}", file=sys.stderr)
    return 0 if ok else 1


def cmd_audit(args: argparse.Namespace) -> int:
    res = audit_scene(
        Path(args.scene),
        platform=args.platform,
        sample_step_ms=args.step_ms,
        visual=bool(args.visual),
        media_dir=Path(args.media_dir) if args.media_dir else None,
        out_sheet=Path(args.out) if args.out else None,
        guides=args.guides or "",
        max_frames=args.max_frames,
        workers=args.workers,
        extra_effects=Path(args.extra_effects) if args.extra_effects else None,
        motion=not args.no_motion,
        audio=Path(args.audio) if args.audio else None,
        beats_json=Path(args.beats_json) if args.beats_json else None,
        use_audio=not args.no_audio,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        status = "PASS" if res["pass"] else ("FAIL" if res["errors"] else "WARN")
        print(
            f"{status} [amx audit] {res['scene']} "
            f"({res['canvas'][0]}x{res['canvas'][1]}, {res['totalTimeMs']}ms, "
            f"simulated {res['timestampsSimulated']} timestamps, platform={res['platform']})"
        )
        print(f"  Summary: {res['errors']} error(s), {res['warnings']} warning(s)")
        for it in res["issues"]:
            t_tag = f" @{it['timeMs']}ms" if it.get("timeMs") is not None else ""
            l_tag = f" [layer {it['layerId']}]" if it.get("layerId") else ""
            print(f"  [{it['severity'].upper():5s}] {it['code']}{l_tag}{t_tag}: {it['message']}")
            print(f"          Fix: {it['fix']}")
        mo = res.get("motion")
        if mo:
            print(f"  Motion Telemetry ({mo['units']}, canvas diagonal {mo['canvasDiagPx']}px, sampled @{mo['sampleFps']:.0f}fps):")
            print(f"    Screen peak: {mo['screenPeakDiagPerSec']} diag/s")
            for fl in mo["fastestLayers"][:5]:
                print(f"    Layer {fl['layerId']} ('{fl['label']}'): peak {fl['peakDiagPerSec']} diag/s ({fl['peakPxPerSec']} px/s) @{fl['peakTimeMs']}ms")
            tl = mo["timeline"]
            print(f"    Motion energy : {tl['motion']}")
            if tl.get("audio"):
                print(f"    Audio energy  : {tl['audio']}")
            sy = mo.get("sync", {})
            if sy.get("bpm"):
                line = f"    Beat sync     : {sy['bpm']} BPM"
                if "cutsTotal" in sy:
                    line += f", {sy['cutsOnBeat']}/{sy['cutsTotal']} cuts on beat"
                if "motionAudioCorrelation" in sy:
                    line += f", motion/audio correlation {sy['motionAudioCorrelation']}"
                print(line)
            elif sy.get("source") in ("none", "error"):
                print(f"    Beat sync     : skipped ({sy.get('error', 'no audio found; pass --audio or --beats-json')})")
            for c in mo["cuts"]:
                beat = f", beat offset {c['beatOffsetMs']:+.0f}ms" if "beatOffsetMs" in c else ""
                print(
                    f"    Cut @{c['timeMs']}ms [{c['outLayer']} > {c['inLayer']}] {c['graph']} "
                    f"exit {c['exitDiagPerSec']} > entry {c['entryDiagPerSec']} diag/s ({c['continuity']}{beat})"
                )
        if res.get("visualAudit"):
            va = res["visualAudit"]
            print(
                f"  Visual Audit: {va['framesSampled']} frame(s) sampled "
                f"(cache hits={va['cacheHits']}, rendered={va['cacheMisses']})"
                + (f" -> {va['sheetPath']}" if va.get("sheetPath") else "")
            )
    return 1 if (res["errors"] > 0 or (args.strict and res["warnings"] > 0)) else 0


def cmd_decompile(args: argparse.Namespace) -> int:
    save_dir = Path(args.save_xml) if args.save_xml else None
    with tempfile.TemporaryDirectory(prefix="amx_decomp_") as td:
        xmls = resolve_xml_sources(args.source, Path(td), save_dir)
        results = [decompile_xml(xf, target_fps=args.target_fps) for xf in xmls]
    payload = results[0] if len(results) == 1 else results
    if args.out:
        Path(args.out).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Saved DNA JSON -> {args.out}")
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    for d in results:
        print(f"\n=== DNA: {d['title']} ({d['width']}x{d['height']} @{d['sourceFps']}fps, {d['totalTimeSec']}s) ===")
        print(f"Layers   : {d['layerCounts']} (total={d['totalExtractedLayers']}, embedDepth={d['maxEmbedDepth']})")
        if d["beatRhythmFrames"]:
            print(f"Beats@30 : {d['beatRhythmFrames'][:16]}")
        if d["mirroredKeyflows"]:
            print("Keyflows (180° mirrored):")
            for kf in d["mirroredKeyflows"][:5]:
                print(f"  depart={kf['depart']} ({kf['departCount']}x) <-> arrive={kf['arrive']} ({kf['arriveCount']}x)")
        print("Top Effects:")
        for ef in d["topEffects"][:10]:
            print(f"  {ef['count']:3d}x  {ef['effect']}")
    return 0


def _prepare_scene_for_render(scene_path: Path, tmp_dir: Path, no_migrate: bool = False) -> Path:
    """Auto-migrate Alight Motion XML (com.alightcreative.*) -> AbsentMotion XML using foreign.json."""
    if not no_migrate and needs_migration(scene_path):
        migrated = tmp_dir / f"{scene_path.stem}_absent.xml"
        res = migrate_xml_file(scene_path, migrated)
        print(
            f"[amx] Auto-migrated {res['effectsConverted']} Alight Motion effect(s) -> {migrated.name}",
            file=sys.stderr,
        )
        return migrated
    return scene_path


def cmd_still(args: argparse.Namespace) -> int:
    bin_path = find_render_bin()
    eff_path = ensure_effects_file()
    sw, sh, _, _ = read_scene_meta(Path(args.scene))
    w = args.width or sw
    h = args.height or sh
    use_cache = not getattr(args, "no_cache", False)
    cache_dir = Path(args.cache_dir) if getattr(args, "cache_dir", None) else None
    with tempfile.TemporaryDirectory(prefix="amx_still_") as td:
        scene_use = _prepare_scene_for_render(Path(args.scene), Path(td), getattr(args, "no_migrate", False))
        if use_cache:
            paths, _ = render_frames_cached(
                bin_path=bin_path,
                effects_path=eff_path,
                scene_path=scene_use,
                timestamps_ms=[round(args.time * 1000.0, 2)],
                width=w,
                height=h,
                bg_hex="FF000000",
                fast_blur=bool(args.fast_blur),
                media_dir=Path(args.media_dir) if args.media_dir else None,
                extra_effects=[Path(p) for p in (getattr(args, "extra_effects", None) or [])],
                cache_dir=cache_dir,
            )
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(paths[0], out_p)
            if getattr(args, "guides", ""):
                apply_guides_to_file(out_p, out_p, mode=args.guides)
            return 0
        cmd = [
            str(bin_path),
            "--mode", "still",
            "--effects", str(eff_path),
            "--scene", str(scene_use),
            "--time-ms", str(round(args.time * 1000.0, 2)),
            "--out", str(args.out),
        ]
        for ex in getattr(args, "extra_effects", None) or []:
            cmd.extend(["--extra-effects", str(ex)])
        if args.media_dir:
            cmd.extend(["--media-dir", str(args.media_dir)])
        if args.width:
            cmd.extend(["--width", str(args.width)])
        if args.height:
            cmd.extend(["--height", str(args.height)])
        if args.fast_blur:
            cmd.append("--fast-blur")
        subprocess.run(cmd, check=True)
        if getattr(args, "guides", ""):
            apply_guides_to_file(Path(args.out), Path(args.out), mode=args.guides)
    return 0


def cmd_sheet(args: argparse.Namespace) -> int:
    bin_path = find_render_bin()
    eff_path = ensure_effects_file()
    sw, sh, _, sc_total_ms = read_scene_meta(Path(args.scene))
    w = args.width or sw
    h = args.height or sh
    step_ms = 1000.0 / max(0.5, float(args.fps))
    from_ms = max(0.0, float(args.start) * 1000.0)
    end_sec = float(args.end) if getattr(args, "end", None) is not None else min(2.0, sc_total_ms / 1000.0)
    to_ms = max(from_ms, min(float(sc_total_ms), end_sec * 1000.0))
    use_cache = not getattr(args, "no_cache", False)
    cache_dir = Path(args.cache_dir) if getattr(args, "cache_dir", None) else None
    max_tiles = int(getattr(args, "max_tiles", 12) if getattr(args, "max_tiles", None) is not None else 12)
    split_pages = bool(getattr(args, "split_pages", False))
    max_canvas_px = max(1024, int(getattr(args, "max_canvas_px", 2048) or 2048))

    raw_ts: List[float] = []
    t_cur = from_ms
    while t_cur <= to_ms + 0.01:
        raw_ts.append(round(t_cur, 3))
        t_cur += step_ms
    if not raw_ts:
        raw_ts = [round(from_ms, 3)]

    requested_count = len(raw_ts)
    capped_from: Optional[int] = None
    if max_tiles > 0 and requested_count > max_tiles and not split_pages:
        capped_from = requested_count
        if max_tiles == 1:
            ts_all = [raw_ts[0]]
        else:
            ts_all = [raw_ts[int(round(i * (requested_count - 1) / (max_tiles - 1)))] for i in range(max_tiles)]
    else:
        ts_all = raw_ts

    with tempfile.TemporaryDirectory(prefix="amx_sheet_") as td:
        tdir = Path(td)
        scene_use = _prepare_scene_for_render(Path(args.scene), tdir, getattr(args, "no_migrate", False))
        paths, _ = render_frames_cached(
            bin_path=bin_path,
            effects_path=eff_path,
            scene_path=scene_use,
            timestamps_ms=ts_all,
            width=w,
            height=h,
            bg_hex="FF000000",
            fast_blur=bool(getattr(args, "fast_blur", False)),
            media_dir=Path(args.media_dir) if getattr(args, "media_dir", None) else None,
            extra_effects=[Path(p) for p in (getattr(args, "extra_effects", None) or [])],
            cache_dir=cache_dir if use_cache else (tdir / "nocache_sheet"),
            workers=int(getattr(args, "workers", 0) or 0),
        )
        labeled = [(fp, f"{tm / 1000.0:.2f}s") for fp, tm in zip(paths, ts_all)]
        if getattr(args, "guides", ""):
            guided_dir = tdir / "guided"
            guided_dir.mkdir(exist_ok=True)
            new_labeled = []
            for idx_g, (fp, lbl) in enumerate(labeled):
                gp = guided_dir / f"g_{idx_g:04d}.png"
                apply_guides_to_file(fp, gp, mode=args.guides)
                new_labeled.append((gp, lbl))
            labeled = new_labeled

        out_base = Path(args.out)
        page_size = max_tiles if (split_pages and max_tiles > 0) else len(labeled)
        chunks = [labeled[i : i + page_size] for i in range(0, len(labeled), max(1, page_size))]
        pages_meta: List[Dict[str, Any]] = []
        for p_idx, chunk in enumerate(chunks):
            p_out = out_base if p_idx == 0 else out_base.with_name(f"{out_base.stem}_p{p_idx + 1:02d}{out_base.suffix}")
            meta = build_contact_sheet(
                chunk,
                p_out,
                cols=int(getattr(args, "cols", 0) or 0),
                tile_w=int(getattr(args, "tile_width", 0) or 0),
                max_canvas_px=max_canvas_px,
            )
            pages_meta.append(meta)

    first_m = pages_meta[0]
    span_s = max(0.001, (ts_all[-1] - ts_all[0]) / 1000.0) if len(ts_all) > 1 else 0.0
    eff_fps = round((len(ts_all) - 1) / span_s, 2) if span_s > 0 else float(args.fps)
    rep: Dict[str, Any] = {
        "ok": True,
        "out": str(out_base),
        "pages": [m["out"] for m in pages_meta],
        "requestedFrames": requested_count,
        "renderedFrames": len(ts_all),
        "effectiveFps": eff_fps,
        "cols": first_m["cols"],
        "rows": first_m["rows"],
        "tileSize": [first_m["tileWidth"], first_m["tileHeight"]],
        "sheetSize": [first_m["sheetWidth"], first_m["sheetHeight"]],
    }
    if capped_from is not None:
        rep["cappedFrom"] = capped_from
        rep["visionHint"] = (
            f"Auto-capped {capped_from} requested frames to {len(ts_all)} tiles ({first_m['tileWidth']}x{first_m['tileHeight']}px each inside "
            f"{first_m['sheetWidth']}x{first_m['sheetHeight']}px) so AI Vision never crushes tile detail. "
            "To inspect fast transitions at 18-24 FPS, query a 0.5-0.7s cut window (e.g. --from 2.1 --to 2.65 --fps 20) or pass --split-pages."
        )
        if not getattr(args, "json", False):
            print(f"[amx sheet] {rep['visionHint']}", file=sys.stderr)
    setattr(args, "_sheet_meta", rep)
    if getattr(args, "json", False):
        print(json.dumps(rep, indent=2))
    else:
        pg_note = f" across {len(pages_meta)} pages" if len(pages_meta) > 1 else ""
        print(
            f"Wrote {len(ts_all)}-frame Vision-optimal sheet{pg_note} "
            f"({first_m['cols']}x{first_m['rows']}, tile={first_m['tileWidth']}x{first_m['tileHeight']}px, "
            f"sheet={first_m['sheetWidth']}x{first_m['sheetHeight']}px) -> {args.out}"
        )
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    bin_path = find_render_bin()
    eff_path = ensure_effects_file()
    ffmpeg = require_tool("ffmpeg")

    ref_in = Path(args.reference)
    sc_in = Path(args.scene)
    out_dst = Path(args.out)
    sw, sh, sc_fps, sc_total_ms = read_scene_meta(sc_in)
    dur_sec = max(0.5, sc_total_ms / 1000.0)

    raw_times = (getattr(args, "times", None) or "").strip()
    if raw_times:
        times = [float(x.strip()) for x in raw_times.split(",") if x.strip()]
    else:
        times = [round(dur_sec * f, 2) for f in (0.08, 0.28, 0.50, 0.72, 0.90)]
    if not times:
        raise ValueError("Provide at least one timestamp in --times, e.g. --times 1,4,8")

    is_scene_ref = ref_in.suffix.lower() in (".xml", ".amproj", ".absproj")
    top_lbl = "BEFORE" if is_scene_ref else "REF"
    bot_lbl = "AFTER" if is_scene_ref else "OUT"

    use_cache = not getattr(args, "no_cache", False)
    cache_dir = Path(args.cache_dir) if getattr(args, "cache_dir", None) else None
    workers = int(getattr(args, "workers", 0) or 0)
    extra_fx = [Path(p) for p in (getattr(args, "extra_effects", None) or [])]
    sc_mdir = Path(args.media_dir) if getattr(args, "media_dir", None) else (sc_in.parent / "assets" if (sc_in.parent / "assets").is_dir() else None)

    with tempfile.TemporaryDirectory(prefix="amx_cmp_") as td:
        tdir = Path(td)
        ref_scene_xml: Optional[Path] = None
        ref_mdir: Optional[Path] = Path(args.ref_media_dir) if getattr(args, "ref_media_dir", None) else None
        if is_scene_ref:
            if ref_in.suffix.lower() in (".amproj", ".absproj"):
                from .advanced_tools import unpack_amproj

                unp = tdir / "ref_unpacked"
                unpack_amproj(ref_in, unp)
                ref_scene_xml = unp / "scene.xml"
                if ref_mdir is None and (unp / "assets").is_dir():
                    ref_mdir = unp / "assets"
            else:
                ref_scene_xml = ref_in
                if ref_mdir is None:
                    ref_mdir = sc_mdir if (sc_mdir and not (ref_in.parent / "assets").is_dir()) else (ref_in.parent / "assets" if (ref_in.parent / "assets").is_dir() else sc_mdir)

        # Side-by-side MP4 preview mode when -o ends with .mp4
        if out_dst.suffix.lower() == ".mp4":
            import contextlib

            start_s = float(getattr(args, "start", None) or 0.0)
            end_s = float(getattr(args, "end", None) or min(dur_sec, start_s + 4.0))
            prev_h = 540
            prev_w = max(128, int(round(prev_h * sw / max(1, sh)) // 2 * 2))
            right_mp4 = tdir / "after.mp4"
            redir_out = sys.stderr if getattr(args, "json", False) else sys.stdout
            with contextlib.redirect_stdout(redir_out):
                cmd_render(
                    argparse.Namespace(
                        scene=str(sc_in),
                        out=str(right_mp4),
                        format="mp4",
                        profile=None,
                        res=None,
                        width=prev_w,
                        height=prev_h,
                        fps=24.0,
                        bitrate=None,
                        maxrate=None,
                        bufsize=None,
                        crf=24,
                        preset="ultrafast",
                        alpha=False,
                        start=start_s,
                        end=end_s,
                        fast_blur=True,
                        shutter_samples=1,
                        audio=None,
                        no_xml_audio=False,
                        loudnorm=False,
                        audio_bitrate="128k",
                        audio_rate=48000,
                        audio_channels=2,
                        media_dir=str(sc_mdir) if sc_mdir else None,
                        extra_effects=[str(p) for p in extra_fx],
                        no_migrate=getattr(args, "no_migrate", False),
                        no_cache=not use_cache,
                        cache_dir=str(cache_dir) if cache_dir else None,
                        workers=workers,
                    )
                )
            left_mp4 = tdir / "before.mp4"
            if is_scene_ref and ref_scene_xml is not None:
                with contextlib.redirect_stdout(redir_out):
                    cmd_render(
                        argparse.Namespace(
                            scene=str(ref_scene_xml),
                            out=str(left_mp4),
                            format="mp4",
                            profile=None,
                            res=None,
                            width=prev_w,
                            height=prev_h,
                            fps=24.0,
                            bitrate=None,
                            maxrate=None,
                            bufsize=None,
                            crf=24,
                            preset="ultrafast",
                            alpha=False,
                            start=start_s,
                            end=end_s,
                            fast_blur=True,
                            shutter_samples=1,
                            audio=None,
                            no_xml_audio=True,
                            loudnorm=False,
                            audio_bitrate="128k",
                            audio_rate=48000,
                            audio_channels=2,
                            media_dir=str(ref_mdir) if ref_mdir else None,
                            extra_effects=[str(p) for p in extra_fx],
                            no_migrate=getattr(args, "no_migrate", False),
                            no_cache=not use_cache,
                            cache_dir=str(cache_dir) if cache_dir else None,
                            workers=workers,
                        )
                    )
            else:
                subprocess.run(
                    [
                        ffmpeg, "-y", "-ss", f"{start_s:.3f}", "-to", f"{end_s:.3f}", "-i", str(ref_in),
                        "-vf", f"scale={prev_w}:{prev_h}:force_original_aspect_ratio=decrease,pad={prev_w}:{prev_h}:(ow-iw)/2:(oh-ih)/2",
                        "-r", "24", "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", str(left_mp4),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            out_dst.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [
                    ffmpeg, "-y", "-i", str(left_mp4), "-i", str(right_mp4),
                    "-filter_complex", "[0:v][1:v]hstack=inputs=2[v]",
                    "-map", "[v]", "-map", "1:a?", "-c:v", "libx264", "-preset", "fast", "-crf", "22",
                    "-pix_fmt", "yuv420p", "-shortest", str(out_dst),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            rep_mp4 = {"ok": True, "mode": "side_by_side_mp4", "topLabel": top_lbl, "bottomLabel": bot_lbl, "startSec": start_s, "endSec": end_s, "out": str(out_dst)}
            if getattr(args, "json", False):
                print(json.dumps(rep_mp4, indent=2))
            else:
                print(f"Wrote {top_lbl} | {bot_lbl} side-by-side MP4 ({start_s:.2f}s..{end_s:.2f}s) -> {out_dst}")
            return 0

        scene_use = _prepare_scene_for_render(sc_in, tdir / "out_prep", getattr(args, "no_migrate", False))
        ts_ms = [round(t * 1000.0, 2) for t in times]
        out_pngs, _ = render_frames_cached(
            bin_path=bin_path,
            effects_path=eff_path,
            scene_path=scene_use,
            timestamps_ms=ts_ms,
            width=sw,
            height=sh,
            bg_hex="FF000000",
            fast_blur=False,
            media_dir=sc_mdir,
            extra_effects=extra_fx,
            cache_dir=cache_dir if use_cache else (tdir / "nocache_out"),
            workers=workers,
        )

        if is_scene_ref and ref_scene_xml is not None:
            ref_use = _prepare_scene_for_render(ref_scene_xml, tdir / "ref_prep", getattr(args, "no_migrate", False))
            rw, rh, _, _ = read_scene_meta(ref_use)
            ref_pngs, _ = render_frames_cached(
                bin_path=bin_path,
                effects_path=eff_path,
                scene_path=ref_use,
                timestamps_ms=ts_ms,
                width=rw,
                height=rh,
                bg_hex="FF000000",
                fast_blur=False,
                media_dir=ref_mdir,
                extra_effects=extra_fx,
                cache_dir=cache_dir if use_cache else (tdir / "nocache_ref"),
                workers=workers,
            )
        else:
            ref_pngs = []
            for idx, t in enumerate(times):
                rp = tdir / f"ref_{idx:02d}.png"
                subprocess.run(
                    [ffmpeg, "-y", "-ss", f"{t:.3f}", "-i", str(ref_in), "-frames:v", "1", str(rp)],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                ref_pngs.append(rp)

        pairs = [(ref_pngs[i], out_pngs[i], f"{times[i]:.2f}s") for i in range(len(times))]
        metrics: List[Dict[str, Any]] = []
        build_compare_sheet(
            pairs,
            out_dst,
            tile_w=args.tile_width,
            top_label=top_lbl,
            bottom_label=bot_lbl,
            metrics_out=metrics,
        )
    avg_d = round(sum(m["meanPixelDeltaPct"] for m in metrics) / max(1, len(metrics)), 2)
    rep = {
        "ok": True,
        "mode": "scene_vs_scene_sheet" if is_scene_ref else "ref_vs_scene_sheet",
        "topLabel": top_lbl,
        "bottomLabel": bot_lbl,
        "avgPixelDeltaPct": avg_d,
        "frames": metrics,
        "out": str(out_dst),
    }
    if getattr(args, "json", False):
        print(json.dumps(rep, indent=2))
    else:
        print(f"Wrote {top_lbl} vs {bot_lbl} compare sheet ({len(pairs)} timestamps, avg delta {avg_d:.2f}%) -> {out_dst}")
    return 0


RES_PRESETS = {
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
    "vertical-4k": (2160, 3840),
    "4:3": (1440, 1080),
    "4:5": (1080, 1350),
}

EXPORT_PROFILES = {
    "tiktok": {"width": 1080, "height": 1920, "fps": 60.0, "format": "mp4", "bitrate": "16M", "audio_bitrate": "256k", "loudnorm": True},
    "reels": {"width": 1080, "height": 1920, "fps": 30.0, "format": "mp4", "bitrate": "12M", "audio_bitrate": "192k", "loudnorm": True},
    "square": {"width": 1080, "height": 1080, "fps": 60.0, "format": "mp4", "bitrate": "14M", "audio_bitrate": "256k", "loudnorm": True},
    "youtube-1080": {"width": 1920, "height": 1080, "fps": 60.0, "format": "mp4", "bitrate": "20M", "audio_bitrate": "320k", "loudnorm": True},
    "youtube-4k": {"width": 3840, "height": 2160, "fps": 60.0, "format": "hevc", "bitrate": "45M", "audio_bitrate": "320k", "loudnorm": True},
    "ae-alpha": {"format": "prores", "alpha": True, "fps": 30.0},
    "web-alpha": {"format": "webm", "alpha": True, "fps": 30.0, "bitrate": "8M"},
}


def build_ffmpeg_render_cmd(
    ffmpeg: str,
    w: int,
    h: int,
    target_fps: float,
    out_path: Path,
    fmt: str = "mp4",
    crf: int = 17,
    preset: str = "medium",
    bitrate: Optional[str] = None,
    maxrate: Optional[str] = None,
    bufsize: Optional[str] = None,
    audio: Optional[str] = None,
    audio_bitrate: str = "192k",
    loudnorm: bool = False,
    alpha: bool = False,
    shutter_samples: int = 1,
) -> List[str]:
    in_fps = target_fps * max(1, shutter_samples)
    ff_cmd = [
        ffmpeg, "-y",
        "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-r", f"{in_fps:g}", "-i", "pipe:0",
    ]
    if audio and fmt not in ("gif",):
        ff_cmd.extend(["-i", str(audio)])

    vfilters: List[str] = []
    if shutter_samples > 1:
        weights = " ".join(["1"] * shutter_samples)
        vfilters.append(f"tmix=frames={shutter_samples}:weights='{weights}',fps={target_fps:g}")

    fmt_l = fmt.lower()
    if fmt_l in ("mp4", "h264"):
        if vfilters:
            ff_cmd.extend(["-vf", ",".join(vfilters)])
        ff_cmd.extend(["-c:v", "libx264", "-preset", preset, "-pix_fmt", "yuv420p"])
        if bitrate:
            ff_cmd.extend(["-b:v", bitrate])
            if maxrate:
                ff_cmd.extend(["-maxrate", maxrate, "-bufsize", bufsize or maxrate])
        else:
            ff_cmd.extend(["-crf", str(crf)])
        if audio:
            if loudnorm:
                ff_cmd.extend(["-af", "loudnorm=I=-14:TP=-1.5:LRA=11"])
            ff_cmd.extend(["-c:a", "aac", "-b:a", audio_bitrate, "-shortest"])
        ff_cmd.extend(["-movflags", "+faststart", str(out_path)])

    elif fmt_l in ("hevc", "h265"):
        if vfilters:
            ff_cmd.extend(["-vf", ",".join(vfilters)])
        ff_cmd.extend(["-c:v", "libx265", "-preset", preset, "-tag:v", "hvc1", "-pix_fmt", "yuv420p"])
        if bitrate:
            ff_cmd.extend(["-b:v", bitrate])
            if maxrate:
                ff_cmd.extend(["-maxrate", maxrate, "-bufsize", bufsize or maxrate])
        else:
            ff_cmd.extend(["-crf", str(crf)])
        if audio:
            if loudnorm:
                ff_cmd.extend(["-af", "loudnorm=I=-14:TP=-1.5:LRA=11"])
            ff_cmd.extend(["-c:a", "aac", "-b:a", audio_bitrate, "-shortest"])
        ff_cmd.extend(["-movflags", "+faststart", str(out_path)])

    elif fmt_l in ("webm", "vp9"):
        if vfilters:
            ff_cmd.extend(["-vf", ",".join(vfilters)])
        pix = "yuva420p" if alpha else "yuv420p"
        ff_cmd.extend(["-c:v", "libvpx-vp9", "-pix_fmt", pix])
        if bitrate:
            ff_cmd.extend(["-b:v", bitrate])
        else:
            ff_cmd.extend(["-b:v", "0", "-crf", str(crf)])
        if audio:
            if loudnorm:
                ff_cmd.extend(["-af", "loudnorm=I=-14:TP=-1.5:LRA=11"])
            ff_cmd.extend(["-c:a", "libopus", "-b:a", audio_bitrate, "-shortest"])
        ff_cmd.append(str(out_path))

    elif fmt_l == "prores":
        if vfilters:
            ff_cmd.extend(["-vf", ",".join(vfilters)])
        profile = "4" if alpha else "3"  # 4 = ProRes 4444 (alpha), 3 = ProRes 422 HQ
        pix = "yuva444p10le" if alpha else "yuv422p10le"
        ff_cmd.extend(["-c:v", "prores_ks", "-profile:v", profile, "-vendor", "apl0", "-pix_fmt", pix])
        if audio:
            if loudnorm:
                ff_cmd.extend(["-af", "loudnorm=I=-14:TP=-1.5:LRA=11"])
            ff_cmd.extend(["-c:a", "pcm_s16le", "-shortest"])
        ff_cmd.append(str(out_path))

    elif fmt_l in ("av1", "mkv"):
        if vfilters:
            ff_cmd.extend(["-vf", ",".join(vfilters)])
        if fmt_l == "av1":
            ff_cmd.extend(["-c:v", "libsvtav1", "-pix_fmt", "yuv420p"])
            if bitrate:
                ff_cmd.extend(["-b:v", bitrate])
            else:
                ff_cmd.extend(["-crf", str(crf)])
        else:  # mkv
            ff_cmd.extend(["-c:v", "libx264", "-preset", preset, "-pix_fmt", "yuv420p"])
            if bitrate:
                ff_cmd.extend(["-b:v", bitrate])
            else:
                ff_cmd.extend(["-crf", str(crf)])
        if audio:
            if loudnorm:
                ff_cmd.extend(["-af", "loudnorm=I=-14:TP=-1.5:LRA=11"])
            ff_cmd.extend(["-c:a", "libopus", "-b:a", audio_bitrate, "-shortest"])
        ff_cmd.append(str(out_path))

    elif fmt_l == "gif":
        pre = (",".join(vfilters) + ",") if vfilters else ""
        ff_cmd.extend([
            "-filter_complex",
            f"[0:v]{pre}split[s0][s1];[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=3",
            str(out_path),
        ])
    else:
        raise ValueError(f"Unsupported render format '{fmt}'. Choose: mp4, hevc, av1, mkv, webm, prores, gif, png-seq, wav16, wav24, flac, mp3, m4a, ogg")

    return ff_cmd


def cmd_render(args: argparse.Namespace) -> int:
    bin_path = find_render_bin()
    eff_path = ensure_effects_file()

    sw, sh, sfps, total_ms = read_scene_meta(Path(args.scene))
    prof = EXPORT_PROFILES.get((args.profile or "").lower(), {})

    fmt = args.format or prof.get("format") or "mp4"
    alpha = bool(args.alpha or prof.get("alpha", False))
    shutter_samples = max(1, int(args.shutter_samples or 1))
    bitrate = args.bitrate or prof.get("bitrate")
    audio_bitrate = args.audio_bitrate or prof.get("audio_bitrate") or "192k"
    loudnorm = bool(args.loudnorm or prof.get("loudnorm", False))

    if args.res:
        rk = args.res.lower()
        if rk not in RES_PRESETS:
            raise ValueError(f"Unknown --res '{args.res}'. Available: {', '.join(RES_PRESETS.keys())}")
        w, h = RES_PRESETS[rk]
    else:
        w = args.width or prof.get("width") or sw
        h = args.height or prof.get("height") or sh

    target_fps = float(args.fps or prof.get("fps") or sfps)
    in_fps = target_fps * shutter_samples
    from_ms = args.start * 1000.0 if args.start is not None else 0.0
    to_ms = args.end * 1000.0 if args.end is not None else float(total_ms)

    with tempfile.TemporaryDirectory(prefix="amx_ren_") as td:
        scene_use = _prepare_scene_for_render(Path(args.scene), Path(td), getattr(args, "no_migrate", False))

        # Direct audio-only project export (wav16, wav24, flac, mp3, m4a, ogg; no Skia frames needed)
        if fmt.lower() in AUDIO_EXPORT_CODECS:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            m_dir = Path(args.media_dir) if args.media_dir else None
            mixed_wav = Path(td) / "audio_only.wav"
            mix_res = mix_xml_audio(
                scene_use,
                mixed_wav,
                media_dir=m_dir,
                from_ms=from_ms,
                to_ms=to_ms,
                loudnorm=loudnorm,
                extra_audio=Path(args.audio) if args.audio else None,
            )
            if not mix_res["mixed"]:
                raise RuntimeError("No audio tracks found in XML or --audio for audio-only export.")
            extract_audio(
                mixed_wav,
                out_path,
                fmt=fmt.lower(),
                bitrate=audio_bitrate,
                sample_rate=int(getattr(args, "audio_rate", 48000) or 48000),
                channels=int(getattr(args, "audio_channels", 2) or 2),
            )
            print(f"Exported audio-only [{fmt.lower()}] ({mix_res['trackCount']} track(s)) -> {out_path}")
            return 0

        use_cache = not getattr(args, "no_cache", False)
        cache_dir = Path(args.cache_dir) if getattr(args, "cache_dir", None) else None
        bg_hex = "00000000" if alpha else "FF000000"
        extra_fx_paths = [Path(p) for p in (getattr(args, "extra_effects", None) or [])]
        media_dir_p = Path(args.media_dir) if args.media_dir else None

        # Direct lossless PNG sequence export (no ffmpeg needed!)
        if fmt.lower() == "png-seq":
            out_dir = Path(args.out)
            out_dir.mkdir(parents=True, exist_ok=True)
            step_ms = 1000.0 / target_fps
            total_frames = max(1, int(math.ceil((to_ms - from_ms) / step_ms)))
            if use_cache:
                ts = [from_ms + f * step_ms for f in range(total_frames)]
                cached_paths, stats = render_frames_cached(
                    bin_path=bin_path, effects_path=eff_path, scene_path=scene_use,
                    timestamps_ms=ts, width=w, height=h, bg_hex=bg_hex,
                    fast_blur=bool(args.fast_blur), media_dir=media_dir_p,
                    extra_effects=extra_fx_paths, cache_dir=cache_dir,
                    workers=int(getattr(args, "workers", 0) or 0),
                )
                for idx, cp in enumerate(cached_paths):
                    shutil.copy2(cp, out_dir / f"frame_{idx:06d}.png")
                print(
                    f"Rendered PNG sequence ({w}x{h} @{target_fps:g}fps, alpha={alpha}, "
                    f"cache={stats['cacheHits']}/{stats['totalFrames']}) -> {out_dir}"
                )
                return 0
            cmd = [
                str(bin_path),
                "--mode", "frames",
                "--effects", str(eff_path),
                "--scene", str(scene_use),
                "--width", str(w),
                "--height", str(h),
                "--from-ms", f"{from_ms:.2f}",
                "--to-ms", f"{to_ms:.2f}",
                "--step-ms", f"{step_ms:.4f}",
                "--out-dir", str(out_dir),
            ]
            if alpha:
                cmd.extend(["--bg", "00000000"])
            for ex in extra_fx_paths:
                cmd.extend(["--extra-effects", str(ex)])
            if args.media_dir:
                cmd.extend(["--media-dir", str(args.media_dir)])
            if args.fast_blur:
                cmd.append("--fast-blur")
            subprocess.run(cmd, check=True)
            print(f"Rendered PNG sequence ({w}x{h} @{target_fps:g}fps, alpha={alpha}) -> {out_dir}")
            return 0

        ffmpeg = require_tool("ffmpeg")
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        audio_input = args.audio
        apply_ff_loudnorm = loudnorm
        if fmt.lower() != "gif" and not getattr(args, "no_xml_audio", False):
            xml_tracks = [t for t in extract_xml_audio_tracks(scene_use, media_dir=media_dir_p) if t.get("resolvedPath")]
            if xml_tracks:
                mixed_wav = Path(td) / "xml_audio_mix.wav"
                mix_res = mix_xml_audio(
                    scene_use,
                    mixed_wav,
                    media_dir=media_dir_p,
                    from_ms=from_ms,
                    to_ms=to_ms,
                    loudnorm=loudnorm,
                    extra_audio=Path(args.audio) if args.audio else None,
                )
                if mix_res["mixed"]:
                    audio_input = str(mixed_wav)
                    apply_ff_loudnorm = False
                    print(f"[amx] Mixed {mix_res['trackCount']} XML audio track(s) -> {mixed_wav.name}", file=sys.stderr)

        ff_cmd = build_ffmpeg_render_cmd(
            ffmpeg=ffmpeg,
            w=w,
            h=h,
            target_fps=target_fps,
            out_path=out_path,
            fmt=fmt,
            crf=args.crf,
            preset=args.preset,
            bitrate=bitrate,
            maxrate=args.maxrate,
            bufsize=args.bufsize,
            audio=audio_input,
            audio_bitrate=audio_bitrate,
            loudnorm=apply_ff_loudnorm,
            alpha=alpha,
            shutter_samples=shutter_samples,
        )

        cache_note = ""
        if use_cache:
            from PIL import Image
            step_ms = 1000.0 / in_fps
            total_frames = max(1, int(math.ceil((to_ms - from_ms) / step_ms)))
            ts = [from_ms + f * step_ms for f in range(total_frames)]
            cached_paths, stats = render_frames_cached(
                bin_path=bin_path, effects_path=eff_path, scene_path=scene_use,
                timestamps_ms=ts, width=w, height=h, bg_hex=bg_hex,
                fast_blur=bool(args.fast_blur), media_dir=media_dir_p,
                extra_effects=extra_fx_paths, cache_dir=cache_dir,
                workers=int(getattr(args, "workers", 0) or 0),
            )
            cache_note = f", cache={stats['cacheHits']}/{stats['totalFrames']}"
            p_ff = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
            assert p_ff.stdin is not None
            try:
                for cp in cached_paths:
                    with Image.open(cp) as im:
                        p_ff.stdin.write(im.convert("RGBA").tobytes())
            finally:
                p_ff.stdin.close()
            rc_ff = p_ff.wait()
            if rc_ff != 0:
                raise RuntimeError(f"FFmpeg encode failed (exit={rc_ff})")
        else:
            render_cmd = [
                str(bin_path),
                "--mode", "raw-stream",
                "--effects", str(eff_path),
                "--scene", str(scene_use),
                "--width", str(w),
                "--height", str(h),
                "--fps", f"{in_fps:g}",
                "--from-ms", f"{from_ms:.2f}",
                "--to-ms", f"{to_ms:.2f}",
            ]
            if alpha:
                render_cmd.extend(["--bg", "00000000"])
            for ex in extra_fx_paths:
                render_cmd.extend(["--extra-effects", str(ex)])
            if args.media_dir:
                render_cmd.extend(["--media-dir", str(args.media_dir)])
            if args.fast_blur:
                render_cmd.append("--fast-blur")

            p_ren = subprocess.Popen(render_cmd, stdout=subprocess.PIPE)
            assert p_ren.stdout is not None
            p_ff = subprocess.Popen(ff_cmd, stdin=p_ren.stdout)
            p_ren.stdout.close()
            rc_ff = p_ff.wait()
            rc_ren = p_ren.wait()
            if rc_ren != 0 or rc_ff != 0:
                raise RuntimeError(f"Render pipeline failed (amx_render={rc_ren}, ffmpeg={rc_ff})")
    print(
        f"Rendered [{fmt}] {w}x{h} @{target_fps:g}fps "
        f"({'bitrate=' + bitrate if bitrate else 'crf=' + str(args.crf)}, alpha={alpha}, shutter={shutter_samples}x{cache_note}) -> {out_path}"
    )
    return 0


def cmd_migrate(args: argparse.Namespace) -> int:
    res = migrate_xml_file(Path(args.scene), Path(args.out))
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(
            f"Migrated {res['effectsConverted']} effect(s), {res['textsNormalized']} text font(s) -> {res['output']}"
        )
        if res["unmappedEffects"]:
            print(f"  Unmapped effects ({len(res['unmappedEffects'])}): {', '.join(res['unmappedEffects'])}")
    return 0


def cmd_pack_load(args: argparse.Namespace) -> int:
    n = bundle_abmfx_pack(Path(args.pack), Path(args.out))
    print(f"Bundled {n} pack effect(s) from {args.pack} -> {args.out}")
    return 0


def cmd_create(args: argparse.Namespace) -> int:
    beats_ms = None
    if args.beats_json:
        bdata = json.loads(Path(args.beats_json).read_text(encoding="utf-8"))
        beats_ms = bdata.get("beatsMs", bdata if isinstance(bdata, list) else [])
    res = create_project(
        Path(args.target),
        title=args.title,
        res=args.res,
        width=args.width,
        height=args.height,
        fps=args.fps,
        dur_sec=args.dur,
        bg_color=args.bg,
        camera3d=args.camera3d,
        null_rig=not args.no_null_rig,
        audio=args.audio,
        media=args.media or None,
        media_dir=Path(args.media_dir) if args.media_dir else None,
        text=args.text,
        beats_ms=beats_ms,
    )
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(
            f"Created project '{res['title']}' ({res['width']}x{res['height']} @{res['fps']}fps, "
            f"{res['durSec']:g}s, layers={len(res['layersAdded'])}) -> {res['sceneXml']}"
        )
    return 0


def cmd_scene_init(args: argparse.Namespace) -> int:
    beats_ms = None
    if args.beats_json:
        bdata = json.loads(Path(args.beats_json).read_text(encoding="utf-8"))
        beats_ms = bdata.get("beatsMs", bdata if isinstance(bdata, list) else [])
    out = generate_scene_xml(
        Path(args.out),
        title=args.title,
        width=args.width,
        height=args.height,
        fps=args.fps,
        dur_sec=args.dur,
        bg_color=args.bg,
        camera3d=args.camera3d,
        null_rig=not args.no_null_rig,
        beats_ms=beats_ms,
        empty=bool(getattr(args, "empty", False)),
    )
    print(f"Generated scene XML ({args.width}x{args.height} @{args.fps}fps, {args.dur:g}s) -> {out}")
    return 0


def cmd_prep_video(args: argparse.Namespace) -> int:
    res = prep_video_frames(Path(args.video), Path(args.media_dir), fps=args.fps, start_sec=args.start, end_sec=args.end)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Extracted {res['frameCount']} frames @{res['fps']:g}fps -> {res['frameDir']}")
    return 0


def cmd_smooth(args: argparse.Namespace) -> int:
    res = smooth_slowmo(Path(args.video), Path(args.out), speed=args.speed, fps=args.fps, crf=args.crf)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Interpolated smooth slow-mo ({args.speed:g}x @{args.fps:g}fps) -> {res['output']}")
    return 0


def cmd_audio_fx(args: argparse.Namespace) -> int:
    res = apply_audio_fx(
        Path(args.audio),
        Path(args.out),
        bass_db=args.bass,
        treble_db=args.treble,
        lowpass_hz=args.lowpass,
        highpass_hz=args.highpass,
        speed=args.speed,
        pitch_semitones=args.pitch,
        reverb=args.reverb,
        echo_ms=args.echo_ms,
        vibrato_hz=args.vibrato,
        compressor=args.compressor,
        gate=args.gate,
        denoise=args.denoise,
        loudnorm=args.loudnorm,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Processed audio DSP ({len(res['filters'])} filter(s)) -> {res['output']}")
    return 0


def cmd_cutout(args: argparse.Namespace) -> int:
    res = cutout_image(
        Path(args.image),
        Path(args.out),
        mode=args.mode,
        color=args.color,
        tolerance=args.tolerance,
        feather=args.feather,
        invert_key=args.invert,
        ai_model=getattr(args, "ai_model", "u2net"),
        fps=float(getattr(args, "fps", 30.0)),
        max_frames=int(getattr(args, "max_frames", 300)),
        auto_install=bool(getattr(args, "auto_install", False)),
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        if res.get("videoRotoscope"):
            print(f"Video rotoscope cutout ({res['mode']}, {res['frameCount']} frames, {res['size'][0]}x{res['size'][1]}) -> {res['output']}")
        else:
            print(f"Cutout ({res['mode']}, {res['size'][0]}x{res['size'][1]}) -> {res['output']}")
    return 0


def cmd_audio_mix(args: argparse.Namespace) -> int:
    res = mix_xml_audio(
        Path(args.scene),
        Path(args.out),
        media_dir=Path(args.media_dir) if args.media_dir else None,
        from_ms=args.start * 1000.0 if args.start is not None else 0.0,
        to_ms=args.end * 1000.0 if args.end is not None else None,
        loudnorm=args.loudnorm,
        extra_audio=Path(args.extra_audio) if args.extra_audio else None,
        auto_install=bool(getattr(args, "auto_install", False)),
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        if res["mixed"]:
            print(f"Mixed {res['trackCount']} XML audio track(s) -> {res['output']}")
        else:
            print("No playable <audio> tracks resolved in scene XML.")
    return 0


def cmd_inpaint(args: argparse.Namespace) -> int:
    rects: List[Tuple[int, int, int, int]] = []
    if args.rect:
        for seg in args.rect.split(";"):
            seg = seg.strip()
            if not seg:
                continue
            parts = [int(x.strip()) for x in seg.split(",")]
            if len(parts) != 4:
                raise ValueError(f"Expected x,y,w,h in --rect, got: {seg}")
            rects.append((parts[0], parts[1], parts[2], parts[3]))
    res = inpaint_media(
        Path(args.media),
        Path(args.out),
        mask_path=Path(args.mask) if args.mask else None,
        rects=rects or None,
        method=args.method,
        radius=args.radius,
        auto_install=bool(getattr(args, "auto_install", False)),
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Inpainted ({res['method']}, {res['frameCount']} frame(s), {res['size'][0]}x{res['size'][1]}) -> {res['output']}")
    return 0


def cmd_enhance(args: argparse.Namespace) -> int:
    res = enhance_media(
        Path(args.media), Path(args.out),
        scale=args.scale, sharpen=args.sharpen, denoise=args.denoise, contrast=args.contrast,
        crf=args.crf, auto_install=bool(getattr(args, "auto_install", False)),
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Enhanced ({res['scale']:g}x) -> {res['output']}")
    return 0


def cmd_split_layers(args: argparse.Namespace) -> int:
    res = split_image_layers(
        Path(args.image), Path(args.out_dir),
        mode=args.mode, color=args.color, tolerance=args.tolerance,
        inpaint_radius=args.radius, ai_model=args.ai_model,
        auto_install=bool(getattr(args, "auto_install", False)),
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Split layers ({res['cutoutMode']} + {res['bgMethod']}) -> {res['foreground']} & {res['background']}")
        print(res["xmlParallaxSnippet"])
    return 0


def cmd_reverse(args: argparse.Namespace) -> int:
    res = reverse_media(
        Path(args.video), Path(args.out),
        keep_audio=not args.no_audio, crf=args.crf,
        auto_install=bool(getattr(args, "auto_install", False)),
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Reversed clip -> {res['output']}")
    return 0


def cmd_compress(args: argparse.Namespace) -> int:
    res = compress_video(
        Path(args.video), Path(args.out),
        target_mb=args.target_mb, bitrate=args.bitrate, crf=args.crf,
        max_height=args.max_height, fps=args.fps, codec=args.codec,
        audio_bitrate=args.audio_bitrate, auto_install=bool(getattr(args, "auto_install", False)),
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Compressed ({res['codec']}, {res['sizeMb']} MB) -> {res['output']}")
    return 0


def cmd_trim(args: argparse.Namespace) -> int:
    res = trim_media(
        Path(args.media), Path(args.out),
        start_sec=args.start, end_sec=args.end, duration_sec=args.duration,
        accurate=args.accurate, auto_install=bool(getattr(args, "auto_install", False)),
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Trimmed -> {res['output']}")
    return 0


def cmd_extract_audio(args: argparse.Namespace) -> int:
    res = extract_audio(
        Path(args.media), Path(args.out),
        fmt=args.format, bitrate=args.bitrate, sample_rate=args.rate, channels=args.channels,
        auto_install=bool(getattr(args, "auto_install", False)),
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Extracted audio [{res['format']}] @{res['sampleRate']}Hz -> {res['output']}")
    return 0


def cmd_merge(args: argparse.Namespace) -> int:
    res = merge_videos(
        [Path(p) for p in args.inputs], Path(args.out),
        reencode=args.reencode, crf=args.crf,
        auto_install=bool(getattr(args, "auto_install", False)),
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Merged {res['count']} clips -> {res['output']}")
    return 0


def cmd_convert_img(args: argparse.Namespace) -> int:
    res = convert_image(
        Path(args.image), Path(args.out),
        width=args.width, height=args.height, quality=args.quality,
        keep_aspect=not args.stretch,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Converted image ({res['size'][0]}x{res['size'][1]}, {res['format']}) -> {res['output']}")
    return 0


def cmd_beat_link(args: argparse.Namespace) -> int:
    if args.beats_json:
        bd = json.loads(Path(args.beats_json).read_text(encoding="utf-8"))
        beats_ms = bd.get("beatsMs", bd if isinstance(bd, list) else [])
    elif args.beats_ms:
        beats_ms = [float(x.strip()) for x in args.beats_ms.split(",") if x.strip()]
    else:
        raise ValueError("Provide either --beats-json <file> or --beats-ms '500,1000,1500'")
    res = generate_beat_link_xml(
        beats_ms, prop=args.prop, dur_sec=args.dur, base=args.base, peak=args.peak,
        attack_ms=args.attack_ms, decay_ms=args.decay_ms, preset=args.preset, prop_type=args.prop_type,
    )
    if args.out:
        Path(args.out).write_text(res["xml"] + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(res["xml"])
    return 0


def cmd_import_svg(args: argparse.Namespace) -> int:
    res = import_svg_to_xml(
        Path(args.svg), out_xml=Path(args.out) if args.out else None,
        width=args.width, height=args.height, dur_sec=args.dur, base_id=args.base_id,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Imported SVG ({res['shapeCount']} shape(s)) -> {args.out or 'stdout'}")
        if not args.out:
            print(res["xml"])
    return 0


def cmd_img_to_svg(args: argparse.Namespace) -> int:
    res = image_to_svg(
        Path(args.image),
        Path(args.out),
        preset=args.preset,
        max_colors=args.max_colors,
        upscale=args.upscale,
        hierarchical=args.hierarchical,
        adaptive=args.adaptive,
        to_xml=Path(args.to_xml) if args.to_xml else None,
        width=args.width,
        height=args.height,
        dur_sec=args.dur,
        base_id=args.base_id,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        extra = f" + XML ({res['xmlShapeCount']} shapes) -> {res['xml']}" if res.get("xml") else ""
        print(f"Traced SVG ({res['preset']}, {res['pathCount']} paths, {res['bytes']//1024} KB) -> {res['svg']}{extra}")
    return 0


def cmd_svg_search(args: argparse.Namespace) -> int:
    if args.download:
        if not args.out:
            raise ValueError("--download requires -o <out.svg>")
        res = download_free_svg(
            args.download,
            Path(args.out),
            color=args.color or None,
            height=args.svg_height,
            to_xml=Path(args.to_xml) if args.to_xml else None,
            width=args.width,
            canvas_height=args.height,
            dur_sec=args.dur,
            base_id=args.base_id,
        )
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            extra = f" + XML ({res['xmlShapeCount']} shapes) -> {res['xml']}" if res.get("xml") else ""
            print(f"Downloaded SVG '{res['id']}' ({res['pathCount']} paths) -> {res['svg']}{extra}")
        return 0

    if not args.query:
        raise ValueError("Provide a search query (e.g. `amx svg-search spotify`) or `--download <id> -o out.svg`.")
    res = search_free_svgs(args.query, source=args.source, prefix=args.prefix, limit=args.limit)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Free SVG search '{res['query']}' ({res['count']} result(s), source={res['source']}):")
        for item in res["results"]:
            label = item.get("title") or item.get("name") or ""
            print(f"  - {item['id']:36s}  [{item['source']}] {label}")
        if res["errors"]:
            for err in res["errors"]:
                print(f"  [!] {err}", file=sys.stderr)
    return 0


def cmd_sfx_search(args: argparse.Namespace) -> int:
    if args.download:
        if not args.out:
            raise ValueError("--download requires -o <out.wav|out.mp3>")
        res = download_free_sfx(args.download, Path(args.out))
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"Downloaded SFX '{res['id']}' ({res['format']}, {res['bytes']//1024} KB) -> {res['output']}")
        return 0
    if not args.query:
        raise ValueError("Provide a search query (e.g. `amx sfx-search whoosh`) or `--download <id> -o out.wav`.")
    res = search_free_sfx(args.query, source=args.source, limit=args.limit)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Free SFX search '{res['query']}' ({res['count']} result(s), source={res['source']}):")
        for item in res["results"]:
            dur = f" ({item['durationSec']}s)" if item.get("durationSec") is not None else ""
            print(f"  - {item['id']:16s}  [{item['source']:6s}] {item['title']}{dur}")
        if res["errors"]:
            for err in res["errors"]:
                print(f"  [!] {err}", file=sys.stderr)
    return 0


def cmd_asset_search(args: argparse.Namespace) -> int:
    if args.download:
        if not args.out:
            raise ValueError("--download requires -o <out.jpg|out.png>")
        res = download_editor_asset(args.download, Path(args.out), resolution=args.res)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"Downloaded asset '{res['id']}' ({res['resolution']}, {res['bytes']//1024} KB) -> {res['output']}")
        return 0
    if not args.query:
        raise ValueError("Provide a search query (e.g. `amx asset-search paper`) or `--download <id> -o out.jpg`.")
    res = search_editor_assets(args.query, kind=args.kind, source=args.source, limit=args.limit)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Editor asset search '{res['query']}' ({res['count']} result(s), kind={res['kind']}, source={res['source']}):")
        for item in res["results"]:
            lic = item.get("license", "")
            print(f"  - {item['id']:38s}  [{item['source']:9s} {lic:11s}] {item['title']}")
        if res["errors"]:
            for err in res["errors"]:
                print(f"  [!] {err}", file=sys.stderr)
    return 0


def cmd_path_follow(args: argparse.Namespace) -> int:
    res = build_path_follow_xml(
        args.svg,
        width=args.width,
        height=args.height,
        samples=args.samples,
        z_value=args.z,
        auto_orient=not args.no_orient,
        angle_offset=args.angle_offset,
        margin_frac=args.margin,
        out_xml=Path(args.out) if args.out else None,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        if args.out:
            print(f"Generated SVG motion path ({res['samples']} samples, {res['arcLengthPx']}px) -> {args.out}")
        else:
            print(res["xml"])
    return 0


def cmd_pack_project(args: argparse.Namespace) -> int:
    res = pack_amproj(
        Path(args.scene), Path(args.out),
        media_dir=Path(args.media_dir) if args.media_dir else None,
        otf_to_ttf=not getattr(args, "keep_otf", False),
        target=getattr(args, "target", "absentmotion"),
        drop_unsupported=bool(getattr(args, "drop_unsupported", False)),
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Packed {res['format']} ({res['assetCount']} media, {res['fontCount']} font(s)) -> {res['package']}")
        if res.get("convertedFonts"):
            print(f"  Converted OTF -> TTF: {', '.join(res['convertedFonts'])}")
        if res.get("alightMotionConversion"):
            amc = res["alightMotionConversion"]
            print(f"  Translated {amc['effectsConverted']} effect(s) -> com.alightcreative.*")
            if amc.get("absentOnlyEffects"):
                print(f"  [!] AbsentMotion-only effects (not in AM Official): {', '.join(amc['absentOnlyEffects'])}", file=sys.stderr)
        if res["missingAssets"]:
            print(f"  [!] Missing media not bundled: {', '.join(res['missingAssets'])}", file=sys.stderr)
        if res.get("missingFonts"):
            print(f"  [!] Missing fonts not bundled: {', '.join(res['missingFonts'])}", file=sys.stderr)
    return 0


def cmd_export_am(args: argparse.Namespace) -> int:
    if args.amproj:
        res = pack_amproj(
            Path(args.scene),
            Path(args.amproj),
            media_dir=Path(args.media_dir) if args.media_dir else None,
            otf_to_ttf=not getattr(args, "keep_otf", False),
            target="alightmotion",
            drop_unsupported=bool(args.drop_unsupported),
        )
        if args.out:
            export_to_alight_motion(Path(args.scene), Path(args.out), drop_unsupported=bool(args.drop_unsupported))
            res["xmlOutput"] = str(args.out)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            amc = res.get("alightMotionConversion", {})
            print(f"Exported Alight Motion Official .amproj ({amc.get('effectsConverted', 0)} effects translated, {res['assetCount']} media, {res['fontCount']} font(s)) -> {res['package']}")
            if amc.get("absentOnlyEffects"):
                print(f"  [!] AbsentMotion-only effects: {', '.join(amc['absentOnlyEffects'])}", file=sys.stderr)
        return 0
    if not args.out:
        raise ValueError("Provide -o <out_am.xml> and/or --amproj <out.amproj>")
    res = export_to_alight_motion(Path(args.scene), Path(args.out), drop_unsupported=bool(args.drop_unsupported))
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Exported Alight Motion Official XML ({res['effectsConverted']} effects -> com.alightcreative.*, {res['propertiesNormalized']} prop types normalized) -> {res['output']}")
        if res["absentOnlyEffects"]:
            print(f"  [!] AbsentMotion-only effects (not in AM Official): {', '.join(res['absentOnlyEffects'])}", file=sys.stderr)
    return 0


def cmd_font_convert(args: argparse.Namespace) -> int:
    res = convert_font_to_ttf(
        Path(args.font),
        out_ttf=Path(args.out) if args.out else None,
        max_err=args.max_err,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Converted {res['sourceFormat']} ({res['glyphCount']} glyphs, {res['bytes']//1024} KB) -> {res['output']}")
    return 0


def cmd_unpack_project(args: argparse.Namespace) -> int:
    res = unpack_amproj(Path(args.amproj), Path(args.out_dir))
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Unpacked .amproj ({res['assetCount']} asset(s), {res.get('fontsLinked', 0)} font(s) linked) -> {res['sceneXml']} (assets: {res['assetsDir']})")
    return 0


def cmd_group(args: argparse.Namespace) -> int:
    out_p = Path(args.out or args.scene)
    if args.ungroup is not None:
        res = ungroup_layer(Path(args.scene), out_p, args.ungroup, clear_mask_blend=not args.keep_mask)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"Ungrouped <embedScene id={res['groupId']}> -> restored {res['count']} layer(s) into {res['output']}")
        return 0
    if not args.ids:
        raise ValueError("Provide --ids 10,11,12 (or --ungroup <group_id>)")
    ids = [int(x.strip()) for x in args.ids.split(",") if x.strip()]
    mode = "mask" if args.mask else ("exclude" if args.exclude else "group")
    res = group_layers(Path(args.scene), out_p, ids, mode=mode, label=args.label, new_id=args.group_id)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Grouped {res['groupedIds']} into <embedScene id={res['groupId']}> (mode={res['mode']}, {res['startTime']}..{res['endTime']}ms) -> {res['output']}")
    return 0


def cmd_layer(args: argparse.Namespace) -> int:
    out_p = Path(args.out or args.scene)
    act = args.action
    if act == "list":
        res = list_layers(Path(args.scene))
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
        print(f"Scene {res['width']}x{res['height']} @{res['fps']:g}fps ({res['totalTimeMs']}ms), {res['layerCount']} layer(s):")
        for ly in res["layers"]:
            ind = "  " * ly["depth"]
            par = f" parent={ly['parent']}" if ly["parent"] else ""
            bld = f" blend={ly['blending']}" if ly["blending"] != "normal" else ""
            fx_s = f" fx=[{','.join(ly['effects'])}]" if ly["effects"] else ""
            med = f" media={ly['media']}" if ly["media"] else ""
            print(f"{ind}L{ly['layerNum']:02d} id={ly['id']:<4d} <{ly['tag']:10s}> {ly['startMs']:5d}..{ly['endMs']:5d}ms  \"{ly['label']}\"{par}{bld}{med}{fx_s}")
        return 0
    if act == "inspect":
        if args.id is None:
            raise ValueError("inspect requires --id <layer_id>")
        res = inspect_layer(Path(args.scene), args.id)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(res["xml"])
        return 0
    if act == "add":
        if not args.kind:
            raise ValueError(f"add requires --kind ({', '.join(ADD_LAYER_KINDS)})")
        res = add_layer(
            Path(args.scene), out_p, kind=args.kind, label=args.label,
            start_ms=int(round(args.start_ms or 0)),
            end_ms=int(round(args.end_ms)) if args.end_ms is not None else None,
            src=args.src, text=args.text, shape=args.shape, color=args.color,
            font_path=args.font_path, font_family=args.font_family, font_size=args.font_size,
            blending=args.blending, parent_id=args.parent_id, three_d=args.three_d,
            layer_id=args.id, insert_index=args.index,
            gain=args.gain, fade_in_ms=int(round(args.fade_in_ms or 0)),
            fade_out_ms=int(round(args.fade_out_ms or 0)), keep_pitch=not args.no_keep_pitch,
        )
    elif act == "add-fx":
        if args.id is None or not args.effect:
            raise ValueError("add-fx requires --id <layer_id> and --effect <effect_id>")
        params: dict[str, str] = {}
        if args.params:
            for item in args.params.split(","):
                if "=" in item:
                    pk, pv = item.split("=", 1)
                    params[pk.strip()] = pv.strip()
        res = add_effect_to_layer(Path(args.scene), out_p, args.id, args.effect, params=params or None)
    elif act == "add-audio-fx":
        if args.id is None or not args.effect:
            raise ValueError(f"add-audio-fx requires --id <audio_layer_id> and --effect ({', '.join(AUDIO_FX_DEFAULTS.keys())})")
        params = {}
        if args.params:
            for item in args.params.split(","):
                if "=" in item:
                    pk, pv = item.split("=", 1)
                    params[pk.strip()] = pv.strip()
        res = add_audio_effect_to_layer(Path(args.scene), out_p, args.id, args.effect, params=params or None)
    elif act == "set":
        if args.id is None or not args.prop or args.value is None:
            raise ValueError("set requires --id <layer_id> --prop <name> --value <val> [--effect <effect_id>]")
        res = set_layer_property(
            Path(args.scene), out_p, args.id, args.prop, args.value,
            effect_id=args.effect, prop_type=args.prop_type,
        )
    elif act == "set-kf":
        if args.id is None or not args.prop or args.t is None or args.value is None:
            raise ValueError("set-kf requires --id <layer_id> --prop <name> --t <0..1> --value <val> [--easing <preset|expr>]")
        res = set_layer_keyframe(
            Path(args.scene), out_p, args.id, args.prop, args.t, args.value,
            easing=args.easing, effect_id=args.effect, prop_type=args.prop_type, clear=args.clear_kf,
        )
    elif act == "split":
        if args.id is None or args.at_ms is None:
            raise ValueError("split requires --id <layer_id> and --at-ms <ms>")
        res = split_layer(Path(args.scene), out_p, args.id, int(round(args.at_ms)))
    elif act == "duplicate":
        if args.id is None:
            raise ValueError("duplicate requires --id <layer_id>")
        res = duplicate_layer(Path(args.scene), out_p, args.id, offset_ms=int(round(args.offset_ms or 0)), label=args.label)
    elif act == "copy-fx":
        if args.id is None or not args.to_ids:
            raise ValueError("copy-fx requires --id <source_id> and --to-ids 11,12")
        tids = [int(x.strip()) for x in args.to_ids.split(",") if x.strip()]
        res = copy_effects(Path(args.scene), out_p, args.id, tids, replace=args.replace)
    elif act == "parent":
        ids = [int(x.strip()) for x in (args.to_ids or (str(args.id) if args.id is not None else "")).split(",") if x.strip()]
        if not ids:
            raise ValueError("parent requires --id <id> or --to-ids 10,11")
        cm = True if args.clipping_mask else (False if args.no_clipping_mask else None)
        res = set_layer_parent(Path(args.scene), out_p, ids, parent_id=args.parent_id, clipping_mask=cm)
    elif act == "loop":
        if args.id is None or not args.prop:
            raise ValueError("loop requires --id <layer_id> and --prop <scale|rotation|location|...>")
        res = set_keyframe_loop(Path(args.scene), out_p, args.id, args.prop, mode=args.loop_mode, pause_ms=args.pause_ms)
    elif act == "motion":
        if args.id is None or not args.preset:
            raise ValueError(f"motion requires --id <layer_id> and --preset ({', '.join(MOTION_PRESETS)})")
        res = apply_motion_preset(Path(args.scene), out_p, args.id, args.preset, dur_frac=args.dur_frac, keyflow=args.keyflow)
    elif act == "flip":
        if args.id is None:
            raise ValueError("flip requires --id <layer_id>")
        res = flip_layer(Path(args.scene), out_p, args.id, axis=args.axis)
    elif act == "fit":
        if args.id is None:
            raise ValueError("fit requires --id <layer_id>")
        res = fit_layer_to_canvas(Path(args.scene), out_p, args.id, mode=args.fit_mode)
    elif act == "crop":
        if args.id is None or not args.crop:
            raise ValueError("crop requires --id <layer_id> and --crop l,t,r,b")
        c = [float(x.strip()) for x in args.crop.split(",")]
        if len(c) != 4:
            raise ValueError("--crop expects 4 normalized floats: left,top,right,bottom")
        res = crop_layer(Path(args.scene), out_p, args.id, (c[0], c[1], c[2], c[3]))
    elif act == "trim":
        if args.id is None:
            raise ValueError("trim requires --id <layer_id> and --start-ms / --end-ms")
        res = trim_layer_time(
            Path(args.scene), out_p, args.id,
            start_ms=int(round(args.start_ms)) if args.start_ms is not None else None,
            end_ms=int(round(args.end_ms)) if args.end_ms is not None else None,
        )
    elif act == "copy-style":
        if args.id is None or not args.to_ids:
            raise ValueError("copy-style requires --id <source_id> and --to-ids 11,12")
        res = copy_layer_style(Path(args.scene), out_p, args.id, [int(x.strip()) for x in args.to_ids.split(",") if x.strip()])
    elif act == "reorder":
        if args.id is None or not args.pos:
            raise ValueError("reorder requires --id <layer_id> and --pos up|down|top|bottom|<index>")
        res = reorder_layer(Path(args.scene), out_p, args.id, args.pos)
    elif act in ("flags", "delete"):
        if args.id is None:
            raise ValueError(f"{act} requires --id <layer_id>")
        td = True if args.three_d else (False if args.no_three_d else None)
        hd = True if args.hide else (False if args.show else None)
        res = update_layer_flags(
            Path(args.scene), out_p, args.id,
            three_d=td, hidden=hd, delete=(act == "delete"), reset_transform=args.reset_transform,
        )
    elif act == "auto-orient":
        if args.id is None:
            raise ValueError("auto-orient requires --id <layer_id>")
        res = auto_orient_to_path(Path(args.scene), out_p, args.id, angle_offset=args.angle_offset, samples=args.samples)
    elif act == "parent-weight":
        if args.id is None or args.parent_id is None:
            raise ValueError("parent-weight requires --id <layer_id> and --parent-id <parent_id>")
        res = parent_helper_weights(
            Path(args.scene), out_p, args.id, args.parent_id,
            pos_weight=args.pos_weight, rot_weight=args.rot_weight,
            scale_weight=args.scale_weight, delay_sec=args.delay_sec,
        )
    else:
        raise ValueError(f"Unknown layer action: {act}")
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Layer {act} OK -> {res['output']} ({json.dumps({k: v for k, v in res.items() if k != 'output'})})")
    return 0


def cmd_morph(args: argparse.Namespace) -> int:
    res = build_shape_morph_xml(
        args.shape_a, args.shape_b,
        dur_sec=args.dur, width=args.width, height=args.height,
        radius=args.radius, knots=args.knots, keyflow=args.keyflow,
        fill_color=args.color, layer_id=args.layer_id, pingpong=args.pingpong,
        out_xml=Path(args.out) if args.out else None,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(res["xml"])
    return 0


def cmd_element(args: argparse.Namespace) -> int:
    act = args.action
    if act == "list":
        items = list_elements()
        if args.json:
            print(json.dumps(items, indent=2))
        else:
            print(f"Saved reusable elements ({len(items)}):")
            for it in items:
                print(f"  - {it['name']:24s} <{it['tag']}>  ({it['label']})")
        return 0
    if act == "save":
        if not args.scene or args.id is None or not args.name:
            raise ValueError("element save requires --scene <xml> --id <layer_id> --name <name>")
        res = save_element(Path(args.scene), args.id, args.name)
    elif act == "insert":
        if not args.scene or not args.name:
            raise ValueError("element insert requires --scene <xml> --name <name> [-o out.xml --start-ms 0]")
        res = insert_element(Path(args.scene), Path(args.out or args.scene), args.name, start_ms=int(round(args.start_ms or 0)))
    elif act == "delete":
        if not args.name:
            raise ValueError("element delete requires --name <name>")
        res = delete_element(args.name)
    else:
        raise ValueError(f"Unknown element action: {act}")
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(json.dumps(res, indent=2))
    return 0


def cmd_cache(args: argparse.Namespace) -> int:
    cdir = Path(args.cache_dir) if args.cache_dir else None
    if args.action == "clear":
        res = cache_clear(cdir)
    else:
        res = cache_status(cdir)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        if args.action == "clear":
            print(f"Cleared {res['removedFrames']} cached frame(s) ({res['freedMb']} MB freed) from {res['cacheDir']}")
        else:
            print(f"Render Cache: {res['cachedFrames']} frame(s) | {res['totalMb']} / {res['maxMb']} MB | {res['cacheDir']}")
    return 0


def cmd_transcribe(args: argparse.Namespace) -> int:
    res = transcribe_audio(
        Path(args.media),
        out_json=Path(args.out) if args.out else None,
        model=args.model,
        language=args.lang,
        fps=args.fps,
        auto_install=bool(getattr(args, "auto_install", False)),
    )
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    print(
        f"Transcribed {res['segmentCount']} segment(s) "
        f"(model={res['model']}, lang={res['language']}, dur={res['durationSec']}s):"
    )
    for seg in res["segments"][:25]:
        print(f"  [{seg['startMs']:6d}..{seg['endMs']:6d}ms | f{seg['startFrame']:4d}..{seg['endFrame']:4d}] {seg['text']}")
    if args.out:
        print(f"Saved Whisper JSON -> {args.out} (ready for `amx lyrics {args.out}`)")
    return 0


def cmd_setup(args: argparse.Namespace) -> int:
    if args.core or args.build_tools or args.ai:
        status = run_setup(core=args.core, build_tools=args.build_tools, ai_target=args.ai)
    else:
        status = check_environment()

    if args.json:
        print(json.dumps(status, indent=2, ensure_ascii=False))
        return 0

    print("=== absentcli Environment & Dependency Status ===")
    print(f"Platform   : {status.get('platform', 'unknown')}")
    print(f"Repo root  : {status['repoRoot']}")
    print(f"Disk free  : {status['diskFreeGb']} GB | RAM: {status['ramTotalGb']} GB")
    print(f"Upstream   : {'OK' if status['upstream']['ready'] else 'MISSING'} ({status['upstream']['path']})")
    nr = status["nativeRenderer"]
    print(f"Renderer   : {'READY' if nr['binaryReady'] else 'NOT BUILT'} ({nr['binaryPath']}) | effects.txt: {'OK' if nr['effectsBundleReady'] else 'auto-gen'}")
    print("\nSystem tools:")
    for k, ok in status["systemTools"].items():
        print(f"  [{'OK' if ok else '--'}] {k}")
    print("\nPython core:")
    for k, ok in status["pythonCore"].items():
        print(f"  [{'OK' if ok else '--'}] {k}")
    print(f"\nOptional AI modules (isolated venv: {status['aiVenv']}):")
    for k, info in status["aiModules"].items():
        tag = "OK" if info["installed"] else "--"
        hint = "" if info["installed"] else f"  (install: {info['installCmd']})"
        print(f"  [{tag}] {k:11s} -> {info['desc']}{hint}")
    if status.get("actionsPerformed"):
        print("\nActions performed:")
        for a in status["actionsPerformed"]:
            print(f"  [+] {a}")
    if status["warnings"]:
        print("\nWarnings:")
        for w in status["warnings"]:
            print(f"  [!] {w}")
    return 0


def _parse_bbox(raw: Optional[str]) -> Optional[Tuple[int, int, int, int]]:
    if not raw:
        return None
    parts = [int(x.strip()) for x in raw.split(",")]
    if len(parts) != 4:
        raise ValueError(f"Expected 4 integers x,y,w,h, got: {raw}")
    return (parts[0], parts[1], parts[2], parts[3])


def _parse_corners(raw: Optional[str]) -> Optional[List[Tuple[int, int]]]:
    if not raw:
        return None
    nums = [int(x.strip()) for x in raw.split(",")]
    if len(nums) != 8:
        raise ValueError(f"Expected 8 integers x1,y1,x2,y2,x3,y3,x4,y4, got: {raw}")
    return [(nums[i], nums[i + 1]) for i in range(0, 8, 2)]


def cmd_track(args: argparse.Namespace) -> int:
    res = track_suite(
        Path(args.source),
        mode=args.mode,
        bbox=_parse_bbox(args.bbox),
        bbox2=_parse_bbox(args.bbox2),
        corners=_parse_corners(args.corners),
        patch_size=args.patch,
        fps=args.fps,
        search_pad=args.search_pad,
        stride=args.stride,
        smooth_radius=args.smooth,
        lock_on=args.lock_on,
        max_frames=args.max_frames,
        auto_install=bool(getattr(args, "auto_install", False)),
    )
    if args.out:
        Path(args.out).write_text(json.dumps(res, indent=2), encoding="utf-8")
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Tracked {res['frameCount']} frames (mode={res['mode']}, lockOn={res.get('lockOn', False)}, smooth={res['smoothRadius']}) on {res['canvas'][0]}x{res['canvas'][1]}:")
        for k in ("xmlLocationSnippet", "xmlTransformSnippet", "xmlStabPathSnippet"):
            if k in res:
                print(res[k][:600])
        if args.out:
            print(f"Saved full tracking JSON -> {args.out}")
    return 0


def cmd_probe(args: argparse.Namespace) -> int:
    res = probe_media(Path(args.media), auto_install=bool(getattr(args, "auto_install", False)))
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    kind = res.get("kind", "media").upper()
    dims = f"{res['width']}x{res['height']} ({res.get('aspectRatio', '?')})" if "width" in res else "no-video"
    extras = []
    if res.get("fps"):
        extras.append(f"@{res['fps']:g}fps")
    if res.get("durationSec") is not None:
        extras.append(f"{res['durationSec']}s")
    if res.get("videoCodec"):
        extras.append(f"v={res['videoCodec']}")
    if res.get("audioCodec"):
        extras.append(f"a={res['audioCodec']}({res.get('sampleRate', '?')}Hz/{res.get('channels', '?')}ch)")
    if res.get("mode"):
        extras.append(f"mode={res['mode']}")
    print(f"[{kind}] {res['path']} | {dims} {' '.join(extras)} ({res['fileSizeMb']} MB)")
    return 0


def cmd_beats(args: argparse.Namespace) -> int:
    res = detect_beats(Path(args.media), min_gap_ms=args.min_gap_ms, sensitivity=args.sensitivity)
    if args.out:
        Path(args.out).write_text(json.dumps(res, indent=2), encoding="utf-8")
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    print(f"Beats detected: {res['beatCount']} | Duration: {res['durationSec']}s | Est. BPM: {res['estimatedBpm']}")
    if res.get("dropsMs"):
        print("Detected drops (ms):", res["dropsMs"])
    if res.get("sections"):
        print(f"Musical sections ({len(res['sections'])}):")
        for sec in res["sections"]:
            print(
                f"  - {sec['label']:6s} [{sec['startMs']:6d}..{sec['endMs']:6d}ms] "
                f"energy={sec['avgEnergy']:.2f} (peak {sec['peakEnergy']:.2f}) "
                f"beats={sec['beatCount']:2d} -> {sec['recommendedStyle']}"
            )
    print("First 20 beats (ms):", res["beatsMs"][:20])
    print("First 20 beats (@30fps):", res["beatsFrame30"][:20])
    return 0


def cmd_palette(args: argparse.Namespace) -> int:
    if args.check_contrast:
        parts = [x.strip() for x in args.check_contrast.split(",") if x.strip()]
        if len(parts) != 2:
            raise ValueError("--check-contrast requires two comma-separated hex colors: '#fg,#bg'")
        res = check_color_contrast(parts[0], parts[1])
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"Contrast {res['foreground']} on {res['background']}: {res['contrastRatio']}:1 ({res['wcagGrade']})")
        return 0
    if not args.media:
        raise ValueError("Provide an image/video path or --check-contrast '#fg,#bg'")
    res = extract_palette(Path(args.media), count=args.count, time_sec=args.time)
    if args.out:
        Path(args.out).write_text(json.dumps(res, indent=2), encoding="utf-8")
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    print(f"Palette ({res['count']} dominant colors) from {res['source']}:")
    for sw in res["swatches"]:
        print(f"  - {sw['argb']} ({sw['hex']})  share={sw['share']*100:5.1f}%  hsl={sw['hsl']}  luma={sw['luminance']:.2f}")
    r = res["roles"]
    print("AbsentMotion CC & Typography Roles:")
    print(f"  background       : {r['background']}")
    print(f"  surface          : {r['surface']}")
    print(f"  primaryAccent    : {r['primaryAccent']}")
    print(f"  secondaryAccent  : {r['secondaryAccent']}")
    print(f"  shadowColor      : {r['shadowColor']}")
    print(f"  textOnBackground : {r['textOnBackground']['argb']} (contrast {r['textOnBackground']['contrastRatio']}:1, {r['textOnBackground']['wcagGrade']})")
    print(f"  textOnAccent     : {r['textOnAccent']['argb']} (contrast {r['textOnAccent']['contrastRatio']}:1, {r['textOnAccent']['wcagGrade']})")
    print(f"  splitTone        : shadows={r['splitTone']['shadows']} highlights={r['splitTone']['highlights']}")
    print(f"  fourColor        : {', '.join(r['fourColor'])}")
    return 0


def cmd_lyrics(args: argparse.Namespace) -> int:
    clip_st = args.clip_start or 0.0
    clip_et = args.clip_end
    lines = parse_lyrics_file(Path(args.source), fps=args.fps, clip_start_sec=clip_st, clip_end_sec=clip_et)
    if args.out:
        Path(args.out).write_text(json.dumps(lines, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.json:
        print(json.dumps(lines, indent=2, ensure_ascii=False))
        return 0
    print(f"Parsed {len(lines)} lyric line(s) @{args.fps:g}fps:")
    for ln in lines[:25]:
        print(f"  [{ln['startMs']:6d}..{ln['endMs']:6d}ms | f{ln['startFrame']:4d}..{ln['endFrame']:4d}] {ln['text']}")
    return 0


def cmd_shapes(args: argparse.Namespace) -> int:
    items = load_shapes(args.search or "")
    if args.json:
        print(json.dumps(items, indent=2, ensure_ascii=False))
        return 0
    if args.info:
        q = args.info.strip().lower()
        match = next((x for x in items if q in (x["name"].lower(), x["s"].lower(), x["s"].lstrip(".").lower())), None)
        if not match:
            match = next((x for x in items if q in x["name"].lower() or q in x["s"].lower()), None)
        if not match:
            print(f"Shape not found: {args.info}", file=sys.stderr)
            return 1
        print(f"=== Shape: {match['name']} ({match['s']}) ===")
        print(f"Properties: {', '.join(match['properties'])}")
        print("\nXML Snippet:")
        print(match["xml"])
        return 0
    print(f"Found {len(items)} built-in AbsentMotion shapes:")
    for it in items:
        print(f"  {it['s']:18s}  {it['name']:24s}  props={','.join(it['properties'][:5])}")
    return 0


def cmd_packs(args: argparse.Namespace) -> int:
    packs = load_effect_packs(args.search or "")
    if args.json:
        print(json.dumps(packs, indent=2, ensure_ascii=False))
        return 0
    print(f"Found {len(packs)} AbsentMotion effect pack(s):")
    for pk in packs:
        print(f"\n=== {pk['title']} ({pk['name']}) | {pk['effectCount']} effects | by {pk['creator']} ===")
        print(f"Tags: {', '.join(pk['tags'])}")
        print(f"Desc: {pk['description']}")
        for fx in pk["matchingEffects"][: args.limit]:
            print(f"  - {fx['id']:36s} {fx['name']}")
    return 0


def cmd_schema(args: argparse.Namespace) -> int:
    if args.json:
        if args.topic and args.topic != "all":
            if args.topic not in SCHEMAS:
                print(f"Unknown schema topic: {args.topic}. Available: {', '.join(SCHEMAS.keys())}", file=sys.stderr)
                return 1
            print(json.dumps(SCHEMAS[args.topic], indent=2, ensure_ascii=False))
        else:
            print(json.dumps(SCHEMAS, indent=2, ensure_ascii=False))
        return 0
    if not args.topic:
        print("Available AbsentMotion XML schema topics (use `amx schema <topic>` or `amx schema all`):")
        for k, v in SCHEMAS.items():
            print(f"  - {k:12s} : {v['title']}")
        return 0
    topics = list(SCHEMAS.keys()) if args.topic == "all" else [args.topic]
    for t in topics:
        if t not in SCHEMAS:
            print(f"Unknown schema topic: {t}. Available: {', '.join(SCHEMAS.keys())}", file=sys.stderr)
            return 1
        sc = SCHEMAS[t]
        print(f"\n=== [{t}] {sc['title']} ===")
        print(sc["summary"])
        for extra_k in ("tags", "easingTypes", "modes"):
            if extra_k in sc:
                for item in sc[extra_k]:
                    if isinstance(item, dict):
                        print(f"  - {item['tag']:14s}: {item['use']}")
                    else:
                        print(f"  - {item}")
        if "xml" in sc:
            print("\nXML Example:")
            print(sc["xml"])
    return 0


def cmd_keyflow(args: argparse.Namespace) -> int:
    if args.ae_json:
        graphs = export_ae_flow_graphs(group=args.group or "")
        if args.mirror:
            x1, y1, x2, y2 = args.mirror
            graphs = [{
                "label": "custom",
                "value": "custom",
                "tooltip": f"Custom curve ({x1}, {y1}, {x2}, {y2})",
                "bezier": f"{x1},{y1},{x2},{y2}",
                "group": "Custom",
            }]
        txt = json.dumps(graphs, indent=2)
        if args.out:
            Path(args.out).write_text(txt + "\n", encoding="utf-8")
            print(f"Exported {len(graphs)} After Effects Flow / Bezier graphs -> {args.out}")
        else:
            print(txt)
        return 0
    if args.dual_phase:
        if not args.prop or args.in_peak is None or args.mid is None or args.out_peak is None:
            raise ValueError("--dual-phase requires --prop, --in-peak, --mid, and --out-peak")
        preset_key = resolve_keyflow_preset(args.preset or "silk") or (args.preset or "silk")
        res = build_dual_phase_xml(
            prop_name=args.prop,
            in_peak=args.in_peak,
            mid_val=args.mid,
            out_peak=args.out_peak,
            preset=preset_key,
            custom_bezier=tuple(args.mirror) if args.mirror else None,
            mid_t=args.mid_t,
            prop_type=args.prop_type,
        )
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(res["xml"])
        return 0
    if args.mirror:
        x1, y1, x2, y2 = args.mirror
        res = compute_keyflow_mirror(x1, y1, x2, y2)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"Depart (clip A out) : {res['departAttr']}")
            print(f"Arrive (clip B in)  : {res['arriveAttr']}")
            print(f"AE Flow / CSS       : {res['css']}  (AE Influence out={res['aeInfluence']['outInfluencePct']}% / in={res['aeInfluence']['inInfluencePct']}%)")
        return 0
    if args.preset:
        raw_k = args.preset.strip().lower().replace("_", "-")
        if raw_k in KEYFLOW_SPECIAL_CURVES:
            sp = dict(KEYFLOW_SPECIAL_CURVES[raw_k])
            sp["preset"] = raw_k
            if args.json:
                print(json.dumps(sp, indent=2))
            else:
                print(f"Special 3D curve '{raw_k}':")
                print(f"  Arrive : {sp['arriveAttr']}")
                print(f"  Depart : {sp['departAttr']}")
                print(f"  Note   : {sp['note']}")
            return 0
        k = resolve_keyflow_preset(args.preset)
        if not k:
            print(f"Unknown preset '{args.preset}'. Run `amx keyflow` to list all {len(KEYFLOW_PRESETS)} presets or pass `--mirror x1 y1 x2 y2`.", file=sys.stderr)
            return 1
        res = compute_keyflow_mirror(*KEYFLOW_PRESETS[k])
        res["preset"] = k
        res["group"] = keyflow_group_of(k)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"Preset '{k}' [{res['group']}]:")
            print(f"  Depart : {res['departAttr']}")
            print(f"  Arrive : {res['arriveAttr']}")
            print(f"  AE Flow: {res['css']}  (AE Influence out={res['aeInfluence']['outInfluencePct']}% / in={res['aeInfluence']['inInfluencePct']}%)")
        return 0
    grp_filter = (args.group or "").strip().lower()
    all_p = {
        k: {**compute_keyflow_mirror(*v), "group": keyflow_group_of(k)}
        for k, v in KEYFLOW_PRESETS.items()
        if not grp_filter or grp_filter == "all" or keyflow_group_of(k) == grp_filter
    }
    if args.json:
        out_obj: Dict[str, Any] = {"presets": all_p}
        if not grp_filter or grp_filter in ("all", "3d"):
            out_obj["special3d"] = KEYFLOW_SPECIAL_CURVES
        print(json.dumps(out_obj, indent=2))
        return 0
    print(f"Built-in Keyflow curves ({len(all_p)} presets; filter with --group velocity|3d|easings, or invent custom via --mirror x1 y1 x2 y2):")
    for k, res in all_p.items():
        print(f"  [{res['group']:8s}] {k:19s}  depart={str(res['depart']):28s}  <->  arrive={res['arrive']}")
    if not grp_filter or grp_filter in ("all", "3d"):
        print("Special native 3D spring/bounce curves:")
        for k, sp in KEYFLOW_SPECIAL_CURVES.items():
            print(f"  [3d-nat  ] {k:19s}  {sp['arriveAttr']}  <->  {sp['departAttr']}")
    return 0


def cmd_speedramp(args: argparse.Namespace) -> int:
    keys: List[Tuple[float, float]] = []
    for item in args.keys.split(","):
        item = item.strip()
        if not item:
            continue
        t_s, sp_s = item.split(":", 1)
        keys.append((float(t_s), float(sp_s)))
    res = build_speedramp_xml(
        dur_sec=args.dur,
        speed_keys=keys,
        fps=args.fps,
        samples=args.samples,
        start_frame=args.start_frame,
    )
    if args.out:
        Path(args.out).write_text(res["xml"] + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(
            f"Speed ramp ({res['durSec']}s @{res['fps']:g}fps -> {res['totalOutputFrames']}f out, "
            f"consumes {res['totalSourceFramesConsumed']}f source):"
        )
        print(res["xml"])
    return 0


def cmd_rig(args: argparse.Namespace) -> int:
    if args.type == "camera3d":
        rack_vals: Optional[List[float]] = None
        if getattr(args, "rack_focus", None):
            rack_vals = [float(x.strip()) for x in args.rack_focus.split(",") if x.strip()]
        if getattr(args, "choreography", None):
            ch_beats: Optional[List[float]] = None
            if getattr(args, "beats_json", None):
                bd = json.loads(Path(args.beats_json).read_text(encoding="utf-8"))
                ch_beats = [float(x) for x in bd.get("beatsMs", bd if isinstance(bd, list) else [])]
            elif getattr(args, "beats_ms", None):
                ch_beats = [float(x.strip()) for x in args.beats_ms.split(",") if x.strip()]
            wps = build_camera_choreography_waypoints(args.choreography, beats_ms=ch_beats, dur_sec=args.dur)
            if args.choreography.strip().lower().replace("-", "_") == "editorial_drift" and not rack_vals:
                rack_vals = [abs(args.camera_z) - 260.0, abs(args.camera_z), abs(args.camera_z) + 280.0]
        elif getattr(args, "sequence", None):
            seq_moves = [m.strip() for m in args.sequence.split(",") if m.strip()]
            wps = build_camera_sequence_waypoints(seq_moves)
            if "rack-focus" in [m.lower() for m in seq_moves] and not rack_vals:
                rack_vals = [abs(args.camera_z) - 320.0, abs(args.camera_z), abs(args.camera_z) + 340.0]
        elif getattr(args, "move", None):
            mk = args.move.lower()
            if mk not in CAMERA_MOVE_PRESETS:
                raise ValueError(f"Unknown camera move '{args.move}'. Available: {', '.join(sorted(CAMERA_MOVE_PRESETS.keys()))}")
            wps = list(CAMERA_MOVE_PRESETS[mk])
            if mk == "rack-focus" and not rack_vals:
                rack_vals = [abs(args.camera_z) - 320.0, abs(args.camera_z), abs(args.camera_z) + 340.0]
        else:
            wps = []
            raw_wp = args.waypoints or "0:0,0,0,0,0,0;0.35:220,-120,-650,-10,5,-10;0.7:-180,90,420,8,-4,10;1.0:0,0,0,0,0,0"
            for seg in raw_wp.split(";"):
                seg = seg.strip()
                if not seg:
                    continue
                t_s, vals_s = seg.split(":", 1)
                nums = [float(x.strip()) for x in vals_s.split(",")]
                while len(nums) < 4:
                    nums.append(0.0)
                wps.append((float(t_s), *nums))
        shake_mode = "none" if args.no_shake else (getattr(args, "shake", None) or "subtle")
        fb_cfg: Optional[Dict[str, Any]] = None
        if any(getattr(args, k, None) is not None for k in ("focus_strength", "focus_dof", "focus_distance")):
            fb_cfg = {"enabled": not args.no_focus_blur}
            if getattr(args, "focus_strength", None) is not None:
                fb_cfg["strength"] = args.focus_strength
            if getattr(args, "focus_dof", None) is not None:
                fb_cfg["depth_of_field"] = args.focus_dof
            if getattr(args, "focus_distance", None) is not None:
                fb_cfg["distance"] = args.focus_distance
        fog_cfg: Optional[Dict[str, Any]] = None
        if getattr(args, "fog", False) or any(getattr(args, k, None) is not None for k in ("fog_color", "fog_near", "fog_far")):
            fog_cfg = {"enabled": True}
            if getattr(args, "fog_color", None) is not None:
                fog_cfg["color"] = args.fog_color
            if getattr(args, "fog_near", None) is not None:
                fog_cfg["near_z"] = args.fog_near
            if getattr(args, "fog_far", None) is not None:
                fog_cfg["far_z"] = args.fog_far
        res = build_camera3d_rig(
            wps,
            dur_sec=args.dur,
            width=args.width,
            height=args.height,
            fov=args.fov,
            camera_z=args.camera_z,
            preset=args.preset,
            with_shake_null=not args.no_shake and shake_mode != "none",
            with_focus_blur=not args.no_focus_blur,
            base_id=args.base_id,
            shake_mode=shake_mode,
            rack_focus=rack_vals,
            focus_blur=fb_cfg,
            fog=fog_cfg,
        )
    else:
        beats_ms: List[float] = []
        if args.beats_json:
            bd = json.loads(Path(args.beats_json).read_text(encoding="utf-8"))
            beats_ms = bd.get("beatsMs", bd if isinstance(bd, list) else [])
        elif args.beats_ms:
            beats_ms = [float(x.strip()) for x in args.beats_ms.split(",") if x.strip()]
        else:
            step = 500.0
            t = 0.0
            while t < args.dur * 1000.0:
                beats_ms.append(t)
                t += step
        res = build_velocity_rig(
            beats_ms,
            dur_sec=args.dur,
            width=args.width,
            height=args.height,
            preset=args.preset,
            base_id=args.base_id,
        )
    if args.out:
        Path(args.out).write_text(res["xml"] + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(res["xml"])
    return 0


def cmd_fonts(args: argparse.Namespace) -> int:
    if args.fetch:
        saved = fetch_google_font(args.fetch, Path(args.dir) if args.dir else None)
        print(f"Downloaded {len(saved)} font file(s) for '{args.fetch}':")
        for p in saved:
            print(f"  - {p}")
        return 0
    if args.online:
        items = search_google_fonts(
            query=args.search or "",
            category=args.category or "",
            limit=args.limit,
        )
        if args.json:
            print(json.dumps(items, indent=2, ensure_ascii=False))
            return 0
        cat_lbl = f", category='{args.category}'" if args.category else ""
        print(f"Google Fonts free catalog ({len(items)} shown{cat_lbl}; use `amx fonts --fetch \"<family>\"` to download):")
        for f in items:
            cls = f" [{', '.join(f['classifications'])}]" if f["classifications"] else ""
            print(f"  - {f['family']:30s}  ({f['category']}){cls}")
        return 0
    if args.builtin:
        items = list_builtin_fonts(args.search or "")
        if args.json:
            print(json.dumps(items, indent=2, ensure_ascii=False))
            return 0
        print(f"AbsentMotion built-in fonts ({len(items)}):")
        for f in items[:80]:
            print(f"  - {f['name']:30s}  _fontPath=\"{f['path']}\"")
        return 0
    fams = list_installed_fonts(args.search or "")
    print(f"Installed system fonts ({len(fams)}):")
    for f in fams[:60]:
        print(f"  - {f}")
    if len(fams) > 60:
        print(f"  ... ({len(fams) - 60} more; use --search)")
    return 0


def cmd_update(args: argparse.Namespace) -> int:
    up = find_upstream_dir()
    if not (up / ".git").exists():
        raise RuntimeError(f"Upstream git repo not found at {up}")
    print(f"[amx update] Pulling latest upstream in {up} ...")
    subprocess.run(["git", "-C", str(up), "pull", "--ff-only"], check=True)
    eff = REPO_ROOT / "build" / "effects.txt"
    n = write_effects_bundle(eff, up)
    print(f"[amx update] Regenerated {n} effects -> {eff}")
    if not args.no_build:
        if os.name == "nt":
            build_ps1 = REPO_ROOT / "scripts" / "build_cli_windows.ps1"
            ps_exe = shutil.which("pwsh") or shutil.which("powershell") or "powershell"
            subprocess.run([ps_exe, "-ExecutionPolicy", "Bypass", "-File", str(build_ps1)], check=True)
        else:
            build_sh = REPO_ROOT / "scripts" / "build_cli.sh"
            subprocess.run([str(build_sh)], check=True)
    return 0


def cmd_view(args: argparse.Namespace) -> int:
    ids_list = [int(x.strip()) for x in args.ids.split(",") if x.strip()] if args.ids else None
    res = view_scene_xml(
        Path(args.scene),
        at_sec=args.at,
        from_sec=args.start,
        to_sec=args.end,
        find=args.find,
        tag=args.tag,
        effect=args.effect,
        ids=ids_list,
        tree_mode=bool(args.tree),
        include_xml=bool(args.xml),
        limit=args.limit,
    )
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    print(
        f"Scene: {res['scene']} | {res['canvas'][0]}x{res['canvas'][1]} @{res['fps']:g}fps | "
        f"{res['totalTimeMs']}ms | depthOrder={res['depthOrder']} | bg={res['bgcolor']}"
    )
    print(
        f"Layers: {res['matchedLayers']}/{res['totalLayers']} matched (showing {res['shownLayers']})"
        + (" [truncated; pass --limit]" if res["truncated"] else "")
        + f" | tags={res['tagCounts']}"
    )
    if res["fontsUsed"]:
        print(f"Fonts : {', '.join(res['fontsUsed'][:10])}")
    if res["audioFiles"]:
        print(f"Audio : {', '.join(res['audioFiles'][:6])}")
    if res["mediaFiles"]:
        print(f"Media : {', '.join(res['mediaFiles'][:10])}" + (f" (+{len(res['mediaFiles']) - 10})" if len(res["mediaFiles"]) > 10 else ""))
    if res.get("tree"):
        print("Hierarchy:")
        for line in res["tree"]:
            print("  " + line)
    else:
        for l in res["layers"]:
            p_tag = f" p={l['parent']}" if l.get("parent") is not None else ""
            g_tag = f" grp={l['groupId']}" if l.get("groupId") is not None else ""
            d3 = " 3D" if l.get("threeD") else ""
            hid = " HIDDEN" if l.get("hidden") else ""
            txt = f' text="{l["text"][:36]}"' if l.get("text") else ""
            med = f" media={l['media']}" if l.get("media") else ""
            col = f" col={l['color']}" if l.get("color") else ""
            fnt = f" sz={l['fontSize']}" if l.get("fontSize") else ""
            tr_parts = [f"{k}={v}" for k, v in (l.get("transform") or {}).items()]
            tr_s = f" tr[{', '.join(tr_parts)}]" if tr_parts else ""
            fx_s = f" fx=[{', '.join(l['effects'])}]" if l.get("effects") else ""
            print(
                f"  #{l['id']:4d} <{l['tag']:10s}> [{l['bar']}] {l['startMs']:5d}..{l['endMs']:5d}ms"
                f"{p_tag}{g_tag}{d3}{hid} '{l['label']}'{txt}{fnt}{col}{med}{tr_s}{fx_s}"
            )
            if l.get("xml"):
                for xline in l["xml"].splitlines():
                    print("      " + xline)
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    from .scene_ops import get_batch_schema

    if getattr(args, "list_actions", False):
        info = get_batch_schema()
        if args.json:
            print(json.dumps(info, indent=2))
        else:
            print(f"amx batch actions ({info['count']} total):")
            for name, meta in info["actions"].items():
                req = ", ".join(meta["required"]) if meta["required"] else "-"
                print(f"  {name:16s} req=[{req}]  {meta['desc']}")
        return 0

    schema_q = getattr(args, "schema", None)
    if schema_q is not None:
        info = get_batch_schema(None if schema_q == "__ALL__" else schema_q)
        if args.json:
            print(json.dumps(info, indent=2))
        elif "action" in info:
            print(f"Action: {info['action']}")
            print(f"  Desc:     {info['desc']}")
            print(f"  Required: {', '.join(info['required']) or '(none)'}")
            print(f"  Optional: {', '.join(info['optional']) or '(none)'}")
            print(f"  Example:  {json.dumps(info['example'])}")
        else:
            for name, meta in info["actions"].items():
                print(f"\n[{name}] {meta['desc']}")
                print(f"  required: {', '.join(meta['required']) or '(none)'}")
                print(f"  optional: {', '.join(meta['optional']) or '(none)'}")
                print(f"  example:  {json.dumps(meta['example'])}")
        return 0

    if not args.scene or not args.ops:
        raise ValueError("Usage: amx batch <scene.xml> <ops.json|-> [-o out.xml] [--init] [--dry-run] [--validate] (or --list-actions / --schema [action])")

    if args.ops == "-":
        raw = sys.stdin.read()
    else:
        raw = Path(args.ops).read_text(encoding="utf-8")
    payload = json.loads(raw)
    ops = payload.get("ops", payload) if isinstance(payload, dict) else payload
    if not isinstance(ops, list) or not ops:
        raise ValueError("Batch JSON must be a non-empty list of op objects or {\"ops\": [...]}.")
    scene_p = Path(args.scene)
    out_p = Path(args.out) if args.out else scene_p
    res = apply_batch_ops(
        scene_p,
        out_p,
        ops,
        dry_run=bool(getattr(args, "dry_run", False)),
        init=bool(getattr(args, "init", False)),
        validate=bool(getattr(args, "validate", False)),
        media_dir=Path(args.media_dir) if getattr(args, "media_dir", None) else None,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        vars_tag = f", vars={res['savedVars']}" if res.get("savedVars") else ""
        mode_tag = " [DRY-RUN]" if res.get("dryRun") else ""
        init_tag = " [INIT]" if res.get("initialized") else ""
        header = "Batch complete" if res.get("ok", True) else "Batch validation FAILED"
        print(f"{header}{mode_tag}{init_tag}: {res['opsExecuted']} op(s) -> {res['scene']} (lastId={res['lastId']}{vars_tag})")
        if res.get("validation"):
            v = res["validation"]
            status = "PASS" if v["ok"] else f"FAIL ({len(v['errors'])} errors)"
            print(f"  Validation: {status} ({len(v['warnings'])} warnings)")
            for e in v["errors"]:
                print(f"    [X] {e}", file=sys.stderr)
            for w in v["warnings"]:
                print(f"    [!] {w}")
    if not res.get("ok", True) or (res.get("validation") and not res["validation"].get("ok", True)):
        return 1
    return 0


def cmd_mcp(_args: argparse.Namespace) -> int:
    from .mcp_server import run_stdio_server
    return run_stdio_server()


def cmd_install_plugin(args: argparse.Namespace) -> int:
    from .plugin_installer import install_targets
    if args.all:
        tgts: Optional[List[str]] = ["all"]
    elif args.target:
        tgts = [t.strip() for t in args.target.split(",") if t.strip()]
    elif args.workspace:
        tgts = None
    else:
        tgts = ["auto"]
    res = install_targets(
        targets=tgts,
        workspace=Path(args.workspace) if args.workspace else None,
        uninstall=bool(args.uninstall),
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        verb = "Uninstalled" if args.uninstall else "Installed"
        print(f"[amx plugin] {verb} integrations (amx={res['amxCommand']}):")
        for tgt, files in res.get("targets", {}).items():
            print(f"  - {tgt:12s}: {len(files)} item(s) ({', '.join(files[:3])}{'...' if len(files) > 3 else ''})")
        if res.get("workspace"):
            ws = res["workspace"]
            print(f"  - workspace   : {ws['path']} ({len(ws['files'])} item(s))")
    return 0


def cmd_sfx_sync(args: argparse.Namespace) -> int:
    ts_list = [int(x.strip()) for x in (args.times_ms or "").split(",") if x.strip()] if getattr(args, "times_ms", "") else None
    res = sync_scene_sfx(
        Path(args.scene),
        out_path=Path(args.out) if args.out else None,
        media_dir=Path(args.media_dir) if args.media_dir else None,
        sfx_file=Path(args.sfx_file) if args.sfx_file else None,
        audio_path=Path(args.audio) if args.audio else None,
        style=args.style,
        gain=float(args.gain),
        max_hits=int(args.max_hits),
        min_gap_ms=int(args.min_gap_ms),
        timestamps_ms=ts_list,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"Synced {res['addedCount']} transition SFX layer(s) (gain={res['gain']}) -> {res['output']}")
        for h in res["hits"]:
            print(f"  - #{h['layerId']} @{h['hitMs']}ms [{h['style']}] ({h['reason']}) -> {h['src']}")
    return 0


def cmd_vector_gen(args: argparse.Namespace) -> int:
    res = generate_vector_svg(
        kind=args.kind,
        out_svg=Path(args.out),
        width=int(args.width),
        height=int(args.height),
        color=str(args.color),
        stroke_width=float(args.stroke_width),
        audio_path=Path(args.audio) if args.audio else None,
        bars=int(args.bars),
        waveform_style=str(args.waveform_style),
        margin_pct=float(args.margin_pct),
    )
    if args.json:
        print(json.dumps({k: v for k, v in res.items() if k != "svg"}, indent=2))
    else:
        print(f"Generated {res['kind']} SVG ({res['width']}x{res['height']}, {res['elementCount']} element(s)) -> {res['svgPath']}")
    return 0


def cmd_import_kf(args: argparse.Namespace) -> int:
    in_kf = Path(args.input)
    out_xml = Path(args.out) if args.out else in_kf.with_suffix(".xml")
    res = import_kf_project(
        kf_path=in_kf,
        out_xml=out_xml,
        media_dir=Path(args.media_dir) if args.media_dir else None,
        amproj_out=Path(args.amproj) if args.amproj else None,
        target=str(args.target),
        drop_unsupported=bool(args.drop_unsupported),
        bloom=bool(args.bloom),
        bloom_intensity=float(args.bloom_intensity),
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(
            f"Imported Keyflow .kf '{res['title']}' ({res['width']}x{res['height']} @{res['fps']}fps, "
            f"{res['layersImported']} layers, {res['effectsMapped']} fx, {res['split3dTextLayers']} 3D char glyphs) -> {res['outputXml']}"
        )
        print(f"  Assets dir: {res['assetsDir']} ({res['extractedMediaCount']} media, {res['extractedFontsCount']} fonts)")
        if res.get("package"):
            print(f"  Packaged ({res['target']}): {res['package'].get('amproj') or res['package'].get('output')}")
        if res.get("unmappedEffects"):
            print(f"  Unmapped specIds: {', '.join(res['unmappedEffects'])}")
    return 0


def cmd_export_kf(args: argparse.Namespace) -> int:
    in_src = Path(args.scene)
    out_kf = Path(args.out) if args.out else in_kf_default(in_src)
    res = export_kf_project(
        scene_or_pkg=in_src,
        out_kf=out_kf,
        media_dir=Path(args.media_dir) if args.media_dir else None,
    )
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(
            f"Exported Keyflow .kf '{res['title']}' ({res['width']}x{res['height']} @{res['fps']}fps, "
            f"{res['layersExported']} layers, {len(res['bundledMedia'])} media, {len(res['bundledFonts'])} fonts) -> {res['outputKf']}"
        )
    return 0


def in_kf_default(src: Path) -> Path:
    return src.with_suffix(".kf")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="amx", description="Headless CLI and MCP Server for AbsentMotion XML Rendering.")
    ap.add_argument("--version", action="version", version=f"amx {__version__}")
    ap.add_argument(
        "--auto-install",
        action="store_true",
        help="Automatically install missing system tools (ffmpeg/etc.) or optional AI libs into ~/.cache/amx/venv on demand",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("still", help="Render 1 frame PNG fast (<1s) for visual inspection")
    p.add_argument("scene", help="Path to scene .xml (auto-migrates Alight Motion XML)")
    p.add_argument("--time", type=float, default=0.0, help="Timestamp in seconds")
    p.add_argument("-o", "--out", required=True, help="Output PNG path")
    p.add_argument("--media-dir", default=None)
    p.add_argument("--extra-effects", action="append", default=[])
    p.add_argument("--no-migrate", action="store_true")
    p.add_argument("--width", type=int, default=0)
    p.add_argument("--height", type=int, default=0)
    p.add_argument("--fast-blur", action="store_true")
    p.add_argument("--no-cache", action="store_true", help="Bypass per-frame Smart Render Cache")
    p.add_argument("--cache-dir", default=None, help="Custom render cache directory")
    p.add_argument("--guides", choices=["center", "thirds", "tiktok", "reels"], default="", help="Overlay QA Safe-Zone / Rule-of-Thirds / Center guides on preview PNG")
    p.set_defaults(func=cmd_still)

    p = sub.add_parser("sheet", help="Render Vision-optimal contact sheet PNG (auto-bounded <=2048px, max 12 sharp tiles/sheet by default)")
    p.add_argument("scene", help="Path to scene .xml")
    p.add_argument("--from", dest="start", type=float, default=0.0, help="Start seconds")
    p.add_argument("--to", dest="end", type=float, default=2.0, help="End seconds (default 2.0s; use 0.5-0.8s window at --fps 18..24 for fast transitions)")
    p.add_argument("--fps", type=float, default=6.0, help="Sample FPS (default 6; use 18-24 on short cut windows)")
    p.add_argument("--cols", type=int, default=0, help="Grid columns (0 = auto aspect-aware Vision-optimal layout)")
    p.add_argument("--tile-width", type=int, default=0, help="Tile width px (0 = auto maximize within 2048px Vision canvas, enforces readable floor)")
    p.add_argument("--max-tiles", type=int, default=12, help="Max tiles per sheet so AI Vision never downscales details (default 12; 0 = unlimited)")
    p.add_argument("--split-pages", action="store_true", help="Split >max-tiles requests across numbered multi-page PNGs instead of subsampling")
    p.add_argument("--max-canvas-px", type=int, default=2048, help="Max outer sheet dimension in px for Vision encoders (default 2048)")
    p.add_argument("--guides", choices=["center", "thirds", "tiktok", "reels"], default="", help="Overlay QA Safe-Zone / Rule-of-Thirds / Center guides on each tile")
    p.add_argument("-o", "--out", required=True, help="Output sheet PNG path")
    p.add_argument("--media-dir", default=None)
    p.add_argument("--extra-effects", action="append", default=[])
    p.add_argument("--no-migrate", action="store_true")
    p.add_argument("--width", type=int, default=0)
    p.add_argument("--height", type=int, default=0)
    p.add_argument("--fast-blur", action="store_true")
    p.add_argument("--no-cache", action="store_true", help="Bypass per-frame Smart Render Cache")
    p.add_argument("--cache-dir", default=None, help="Custom render cache directory")
    p.add_argument("--workers", type=int, default=0, help="Parallel render workers (0=auto multi-core)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_sheet)

    p = sub.add_parser("compare", help="Build top=REF/BEFORE vs bottom=OUT/AFTER PNG sheet or side-by-side MP4 (supports .mp4, .xml, or .amproj reference)")
    p.add_argument("reference", help="Reference video (.mp4) OR previous revision scene (.xml / .amproj)")
    p.add_argument("scene", help="Target rendered scene .xml")
    p.add_argument("--times", default="", help="Comma-separated seconds (optional; auto-samples 5 timestamps when omitted)")
    p.add_argument("--from", dest="start", type=float, default=None, help="Start time (seconds) when -o ends with .mp4")
    p.add_argument("--to", dest="end", type=float, default=None, help="End time (seconds) when -o ends with .mp4")
    p.add_argument("--tile-width", type=int, default=320)
    p.add_argument("-o", "--out", required=True, help="Output compare .png sheet or side-by-side .mp4 path")
    p.add_argument("--media-dir", default=None)
    p.add_argument("--ref-media-dir", default=None, help="Optional separate media directory for reference .xml")
    p.add_argument("--extra-effects", action="append", default=[])
    p.add_argument("--no-migrate", action="store_true")
    p.add_argument("--no-cache", action="store_true", help="Bypass per-frame Smart Render Cache")
    p.add_argument("--cache-dir", default=None, help="Custom render cache directory")
    p.add_argument("--workers", type=int, default=0, help="Parallel render workers (0=auto)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("render", help="Render video/audio/sequence (mp4/h264, hevc/h265, av1, mkv, webm/vp9, prores 422/4444 alpha, gif, png-seq, wav16/wav24/flac/mp3/m4a/ogg)")
    p.add_argument("scene", help="Path to scene .xml")
    p.add_argument("-o", "--out", required=True, help="Output file path (or output directory for --format png-seq)")
    p.add_argument("--format", choices=["mp4", "h264", "hevc", "h265", "av1", "mkv", "webm", "vp9", "prores", "gif", "png-seq", "wav16", "wav24", "flac", "mp3", "m4a", "ogg"], default=None, help="Output codec/container format (default: mp4)")
    p.add_argument("--profile", choices=sorted(EXPORT_PROFILES.keys()), default=None, help="Quick export profile (tiktok, reels, square, youtube-1080, youtube-4k, ae-alpha, web-alpha)")
    p.add_argument("--res", choices=sorted(RES_PRESETS.keys()), default=None, help="Quick resolution preset (720p, 1080p, 1440p, 4k, square, vertical, tiktok, 4:3, 4:5, ...)")
    p.add_argument("--width", type=int, default=0, help="Custom output width px")
    p.add_argument("--height", type=int, default=0, help="Custom output height px")
    p.add_argument("--fps", type=float, default=0.0, help="Target FPS (e.g. 24, 30, 60, 120; default: XML fps)")
    p.add_argument("--bitrate", default=None, help="Target video bitrate (e.g. 8M, 15M, 45M; overrides --crf)")
    p.add_argument("--maxrate", default=None, help="VBV maxrate (e.g. 20M)")
    p.add_argument("--bufsize", default=None, help="VBV bufsize (e.g. 40M)")
    p.add_argument("--crf", type=int, default=17, help="Constant quality CRF when --bitrate is unset (default: 17)")
    p.add_argument("--preset", default="medium", help="Encoder speed preset (ultrafast..veryslow)")
    p.add_argument("--alpha", action="store_true", help="Transparent background export (for prores 4444, webm/vp9, png-seq)")
    p.add_argument("--shutter-samples", type=int, default=1, help="Sub-frame temporal motion blur blending multiplier (e.g. 2 or 3 via ffmpeg tmix)")
    p.add_argument("--from", dest="start", type=float, default=None, help="Start seconds")
    p.add_argument("--to", dest="end", type=float, default=None, help="End seconds")
    p.add_argument("--audio", default=None, help="Audio track (.mp3/.wav/.mp4) to mux (also auto-mixes XML <audio> layers)")
    p.add_argument("--no-xml-audio", action="store_true", help="Ignore <audio> tracks embedded in scene XML")
    p.add_argument("--audio-bitrate", default=None, help="Audio bitrate (e.g. 192k, 256k, 320k)")
    p.add_argument("--audio-rate", type=int, default=48000, choices=[44100, 48000], help="Audio sample rate for audio-only export")
    p.add_argument("--audio-channels", type=int, default=2, choices=[1, 2], help="Audio channels (1=mono, 2=stereo)")
    p.add_argument("--loudnorm", action="store_true", help="Apply EBU R128 loudness normalization (-14 LUFS)")
    p.add_argument("--media-dir", default=None)
    p.add_argument("--extra-effects", action="append", default=[])
    p.add_argument("--no-migrate", action="store_true")
    p.add_argument("--fast-blur", action="store_true")
    p.add_argument("--no-cache", action="store_true", help="Bypass per-frame Smart Render Cache (stream directly)")
    p.add_argument("--cache-dir", default=None, help="Custom render cache directory")
    p.add_argument("--workers", type=int, default=0, help="Parallel render workers (0=auto multi-core, 1=single-core)")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("migrate", help="Convert Alight Motion XML (com.alightcreative.*) -> AbsentMotion XML (330 official foreign.json rules)")
    p.add_argument("scene", help="Input Alight Motion .xml")
    p.add_argument("-o", "--out", required=True, help="Output AbsentMotion .xml")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_migrate)

    p = sub.add_parser("pack-load", help="Bundle an .abmfx effect pack (Toji Motion, Ultra Motion, AE Studio, etc.) into runtime effects.txt")
    p.add_argument("pack", help="Path to .abmfx pack archive")
    p.add_argument("-o", "--out", required=True, help="Output runtime effects.txt path")
    p.set_defaults(func=cmd_pack_load)

    p = sub.add_parser("create", help="Create a new project folder (<dir>/scene.xml + assets/) or .xml with optional starter media, audio & title")
    p.add_argument("target", help="Project directory name (e.g. my_edit) or .xml file path")
    p.add_argument("--title", default=None)
    p.add_argument("--res", choices=sorted(CREATE_RES_PRESETS.keys()), default=None, help="Quick resolution preset (tiktok, reels, square, 1080p, 4k, 4:3, 4:5)")
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--dur", type=float, default=10.0)
    p.add_argument("--bg", default="#ff141210")
    p.add_argument("--camera3d", action="store_true")
    p.add_argument("--no-null-rig", action="store_true")
    p.add_argument("--audio", default=None, help="Optional audio file to add as <audio> track")
    p.add_argument("--media", action="append", default=[], help="Optional image/video file to add as layer (repeatable)")
    p.add_argument("--media-dir", default=None, help="Auto-import ALL image/video/audio files from a folder in natural sorted order")
    p.add_argument("--text", default=None, help="Optional starter title text layer")
    p.add_argument("--beats-json", default=None, help="Optional JSON from `amx beats --out` to embed <bookmark> markers")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_create)

    p = sub.add_parser("scene-init", help="Generate a valid AbsentMotion XML scaffold (with optional 3D camera, null rig & beat bookmarks)")
    p.add_argument("out", help="Output .xml path")
    p.add_argument("--title", default="AMX Project")
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--dur", type=float, default=10.0)
    p.add_argument("--bg", default="#ff141210")
    p.add_argument("--camera3d", action="store_true")
    p.add_argument("--no-null-rig", action="store_true")
    p.add_argument("--empty", action="store_true", help="Emit an empty <scene> with zero default layers")
    p.add_argument("--beats-json", default=None, help="Optional JSON from `amx beats --out` to embed <bookmark> markers")
    p.set_defaults(func=cmd_scene_init)

    p = sub.add_parser("prep-video", help="Extract video clip into <media-dir>/<stem>_frames/ PNG sequence for fillVideo layers")
    p.add_argument("video", help="Input video file (.mp4/.mov)")
    p.add_argument("--media-dir", required=True, help="Target media directory")
    p.add_argument("--fps", type=float, default=30.0)
    p.add_argument("--from", dest="start", type=float, default=None)
    p.add_argument("--to", dest="end", type=float, default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_prep_video)

    p = sub.add_parser("smooth", help="Optical-flow motion-interpolated slow-mo via ffmpeg minterpolate")
    p.add_argument("video", help="Input video clip")
    p.add_argument("-o", "--out", required=True, help="Output slow-mo MP4")
    p.add_argument("--speed", type=float, default=0.5, help="Playback speed (e.g. 0.5 = 2x slower)")
    p.add_argument("--fps", type=float, default=60.0)
    p.add_argument("--crf", type=int, default=17)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_smooth)

    p = sub.add_parser("audio-fx", help="Audio DSP FX (EQ, lowpass, highpass, pitch, speed, reverb, echo, vibrato, compressor, gate, denoise, loudnorm)")
    p.add_argument("audio", help="Input audio/video file")
    p.add_argument("-o", "--out", required=True, help="Output audio file (.wav/.mp3)")
    p.add_argument("--bass", type=float, default=0.0, help="Bass gain dB")
    p.add_argument("--treble", type=float, default=0.0, help="Treble gain dB")
    p.add_argument("--lowpass", type=float, default=0.0, help="Low-pass cutoff Hz")
    p.add_argument("--highpass", type=float, default=0.0, help="High-pass cutoff Hz")
    p.add_argument("--speed", type=float, default=1.0, help="Tempo multiplier")
    p.add_argument("--pitch", type=float, default=0.0, help="Pitch shift in semitones")
    p.add_argument("--reverb", type=float, default=0.0, help="Reverb wetness 0..0.9")
    p.add_argument("--echo-ms", type=float, default=0.0, help="Echo delay in ms")
    p.add_argument("--vibrato", type=float, default=0.0, help="Vibrato rate Hz (0.5..12)")
    p.add_argument("--compressor", action="store_true")
    p.add_argument("--gate", action="store_true")
    p.add_argument("--denoise", action="store_true")
    p.add_argument("--loudnorm", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_audio_fx)

    p = sub.add_parser("audio-mix", help="Extract & mix multi-track XML <audio> layers (inTime/outTime/speed/loop/gain) into synced WAV")
    p.add_argument("scene", help="Path to scene .xml containing <audio> layers")
    p.add_argument("-o", "--out", required=True, help="Output mixed .wav path")
    p.add_argument("--media-dir", default=None)
    p.add_argument("--from", dest="start", type=float, default=None)
    p.add_argument("--to", dest="end", type=float, default=None)
    p.add_argument("--extra-audio", default=None, help="Optional extra master audio track to mix in")
    p.add_argument("--loudnorm", action="store_true")
    p.add_argument("--auto-install", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_audio_mix)

    p = sub.add_parser("cutout", help="Background removal / alpha cutout for image OR batch video rotoscope (chroma, luma, flood, or AI rembg)")
    p.add_argument("image", help="Input image (.png/.jpg), video (.mp4/.mov), or directory of frames")
    p.add_argument("-o", "--out", required=True, help="Output transparent .png (for image) or output directory (for video/dir rotoscope)")
    p.add_argument("--mode", choices=["chroma", "luma", "flood", "ai"], default="chroma")
    p.add_argument("--color", default="#00ff00", help="Key color hex for chroma mode")
    p.add_argument("--tolerance", type=float, default=42.0)
    p.add_argument("--feather", type=float, default=16.0)
    p.add_argument("--invert", action="store_true")
    p.add_argument("--ai-model", default="u2net", help="rembg model for --mode ai (u2net, isnet-general-use, isnet-anime, u2net_human_seg)")
    p.add_argument("--fps", type=float, default=30.0, help="Frame extraction FPS when input is a video")
    p.add_argument("--max-frames", type=int, default=300, help="Max frames for video rotoscope cutout")
    p.add_argument("--auto-install", action="store_true", help="Auto-install rembg into ~/.cache/amx/venv if missing")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_cutout)

    p = sub.add_parser("inpaint", help="Object/watermark removal & inpainting for images and videos (OpenCV Telea/NS)")
    p.add_argument("media", help="Input image (.png/.jpg) or video (.mp4/.mov)")
    p.add_argument("-o", "--out", required=True, help="Output cleaned image/video path")
    p.add_argument("--mask", default=None, help="Binary mask PNG (white = region to remove)")
    p.add_argument("--rect", default=None, help="Quick box(es) to remove: 'x,y,w,h' or 'x1,y1,w1,h1;x2,y2,w2,h2'")
    p.add_argument("--method", choices=["telea", "ns"], default="telea")
    p.add_argument("--radius", type=int, default=5)
    p.add_argument("--auto-install", action="store_true", help="Auto-install opencv-python-headless into ~/.cache/amx/venv if missing")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_inpaint)

    p = sub.add_parser("enhance", help="Upscale, sharpen, contrast-enhance, and denoise images or videos")
    p.add_argument("media", help="Input image or video")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--scale", type=float, default=2.0, help="Upscale factor (0.25..4.0)")
    p.add_argument("--sharpen", type=float, default=1.2)
    p.add_argument("--denoise", action="store_true")
    p.add_argument("--contrast", type=float, default=1.0)
    p.add_argument("--crf", type=int, default=17)
    p.add_argument("--auto-install", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_enhance)

    p = sub.add_parser("split-layers", help="Split 1 photo into foreground.png + inpainted background.png (+ 3D parallax XML)")
    p.add_argument("image", help="Input image (.png/.jpg)")
    p.add_argument("-o", "--out-dir", required=True, help="Output folder for foreground.png & background.png")
    p.add_argument("--mode", choices=["ai", "chroma", "luma", "flood"], default="ai")
    p.add_argument("--color", default="#00ff00")
    p.add_argument("--tolerance", type=float, default=42.0)
    p.add_argument("--radius", type=int, default=9)
    p.add_argument("--ai-model", default="u2net")
    p.add_argument("--auto-install", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_split_layers)

    p = sub.add_parser("reverse", help="Reverse video (and audio) playback via FFmpeg")
    p.add_argument("video", help="Input video clip")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--no-audio", action="store_true")
    p.add_argument("--crf", type=int, default=17)
    p.add_argument("--auto-install", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_reverse)

    p = sub.add_parser("compress", help="Compress video to target MB size, bitrate, or CRF")
    p.add_argument("video", help="Input video")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--target-mb", type=float, default=None, help="Target file size in MB")
    p.add_argument("--bitrate", default=None)
    p.add_argument("--crf", type=int, default=24)
    p.add_argument("--max-height", type=int, default=0)
    p.add_argument("--fps", type=float, default=0.0)
    p.add_argument("--codec", choices=["h264", "hevc", "av1"], default="h264")
    p.add_argument("--audio-bitrate", default="128k")
    p.add_argument("--auto-install", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_compress)

    p = sub.add_parser("trim", help="Fast lossless (or --accurate frame-exact) video/audio clip trim")
    p.add_argument("media", help="Input video/audio")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--from", dest="start", type=float, default=0.0)
    p.add_argument("--to", dest="end", type=float, default=None)
    p.add_argument("--dur", dest="duration", type=float, default=None)
    p.add_argument("--accurate", action="store_true", help="Re-encode for frame-accurate cut")
    p.add_argument("--auto-install", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_trim)

    p = sub.add_parser("extract-audio", help="Extract audio track as wav16, wav24, flac, mp3, m4a, or ogg/opus")
    p.add_argument("media", help="Input video/audio")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--format", choices=["wav16", "wav24", "flac", "mp3", "m4a", "ogg"], default=None)
    p.add_argument("--bitrate", default="192k")
    p.add_argument("--rate", type=int, default=48000, choices=[44100, 48000])
    p.add_argument("--channels", type=int, default=2, choices=[1, 2])
    p.add_argument("--auto-install", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_extract_audio)

    p = sub.add_parser("merge", help="Concatenate multiple video clips sequentially")
    p.add_argument("inputs", nargs="+", help="Input video clips (2 or more)")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--reencode", action="store_true")
    p.add_argument("--crf", type=int, default=17)
    p.add_argument("--auto-install", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_merge)

    p = sub.add_parser("convert-img", help="Convert & resize images (PNG, JPG, WebP, BMP, TIFF, ICO)")
    p.add_argument("image", help="Input image")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--width", type=int, default=0)
    p.add_argument("--height", type=int, default=0)
    p.add_argument("--quality", type=int, default=92)
    p.add_argument("--stretch", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_convert_img)

    p = sub.add_parser("beat-link", help="Generate beat-reactive XML <kf> animation synced to detected beats (mirrors BeatLink)")
    p.add_argument("--beats-json", default=None, help="JSON from `amx beats --out`")
    p.add_argument("--beats-ms", default=None, help="Comma-separated beat timestamps in ms")
    p.add_argument("--prop", default="scale", help="Target channel/property (scale, rotation, opacity, location, or effect prop)")
    p.add_argument("--prop-type", default=None)
    p.add_argument("--dur", type=float, default=10.0)
    p.add_argument("--base", default="1.0,1.0")
    p.add_argument("--peak", default="1.14,1.14")
    p.add_argument("--attack-ms", type=float, default=35.0)
    p.add_argument("--decay-ms", type=float, default=190.0)
    p.add_argument("--preset", default="punch")
    p.add_argument("-o", "--out", default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_beat_link)

    p = sub.add_parser("import-svg", help="Convert an .svg vector file into native AbsentMotion <shape s=\".path\"> XML")
    p.add_argument("svg", help="Input .svg file")
    p.add_argument("-o", "--out", default=None, help="Optional output XML path")
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--dur", type=float, default=5.0)
    p.add_argument("--base-id", type=int, default=500)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_import_svg)

    p = sub.add_parser("pack-project", help="Bundle scene.xml + media + fonts into .amproj (--target absentmotion or alightmotion, auto-converts OTF -> TTF)")
    p.add_argument("scene", help="Input scene .xml")
    p.add_argument("-o", "--out", required=True, help="Output .amproj file")
    p.add_argument("--media-dir", default=None)
    p.add_argument("--target", choices=["absentmotion", "alightmotion"], default="absentmotion", help="Target app format: absentmotion (default) or alightmotion (Official AM)")
    p.add_argument("--drop-unsupported", action="store_true", help="When --target alightmotion, drop AbsentMotion-only effects not present in AM Official")
    p.add_argument("--keep-otf", action="store_true", help="Keep original .otf fonts instead of auto-converting to .ttf")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_pack_project)

    p = sub.add_parser("export-am", help="Convert AbsentMotion XML (absent.*) -> Alight Motion Official XML (com.alightcreative.*) and/or Official AM .amproj")
    p.add_argument("scene", help="Input AbsentMotion scene .xml")
    p.add_argument("-o", "--out", default=None, help="Output Alight Motion Official .xml")
    p.add_argument("--amproj", default=None, help="Optional output Alight Motion Official .amproj ZIP (manifest.txt + SHA-1 media + TTF fonts)")
    p.add_argument("--media-dir", default=None, help="Media directory when writing --amproj")
    p.add_argument("--drop-unsupported", action="store_true", help="Remove AbsentMotion-only effects that do not exist in Alight Motion Official")
    p.add_argument("--keep-otf", action="store_true", help="Keep original .otf fonts instead of auto-converting to .ttf")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_export_am)

    p = sub.add_parser("unpack-project", help="Import/unpack a portable .amproj archive into <out-dir>/scene.xml + assets/")
    p.add_argument("amproj", help="Input .amproj file")
    p.add_argument("-o", "--out-dir", required=True, help="Destination project directory")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_unpack_project)

    p = sub.add_parser("group", help="Group layers into <embedScene> (Group, Group & Mask, Group & Exclude Mask) or --ungroup")
    p.add_argument("scene", help="Input scene .xml")
    p.add_argument("-o", "--out", default=None, help="Output .xml (defaults to in-place overwrite)")
    p.add_argument("--ids", default=None, help="Comma-separated layer IDs to group (e.g. '10,11')")
    p.add_argument("--mask", action="store_true", help="Group & Mask (top-most visual layer gets blending=\"mask\")")
    p.add_argument("--exclude", action="store_true", help="Group & Exclude Mask (top-most visual layer gets blending=\"exclude\")")
    p.add_argument("--label", default="Group", help="Label for new <embedScene> group")
    p.add_argument("--group-id", type=int, default=None, help="Optional explicit ID for new group")
    p.add_argument("--ungroup", type=int, default=None, help="Ungroup existing <embedScene id=N> back into parent")
    p.add_argument("--keep-mask", action="store_true", help="Keep mask/exclude blending when ungrouping")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_group)

    p = sub.add_parser("layer", help="Full multi-layer XML studio: list, inspect, add, add-fx, add-audio-fx, set, set-kf, split, duplicate, copy-fx, copy-style, parent, parent-weight, auto-orient, loop, motion, flip, fit, crop, trim, reorder, flags, delete")
    p.add_argument("action", choices=["list", "inspect", "add", "add-fx", "add-audio-fx", "set", "set-kf", "split", "duplicate", "copy-fx", "copy-style", "parent", "parent-weight", "auto-orient", "loop", "motion", "flip", "fit", "crop", "trim", "reorder", "flags", "delete"])
    p.add_argument("scene", help="Input scene .xml")
    p.add_argument("-o", "--out", default=None, help="Output .xml (defaults to in-place overwrite)")
    p.add_argument("--id", type=int, default=None, help="Target/source/explicit layer ID")
    p.add_argument("--kind", choices=list(ADD_LAYER_KINDS), default=None, help="Layer type for `add` (image, video, text, shape, null, camera, audio, model, light)")
    p.add_argument("--src", default=None, help="Media/audio/model path for `add`")
    p.add_argument("--text", default=None, help="Text content for `add --kind text`")
    p.add_argument("--shape", default=".rect", help="Shape preset for `add --kind shape|image|video`")
    p.add_argument("--color", default="#ffffffff", help="Fill color hex for `add --kind shape|text`")
    p.add_argument("--font-path", default=None, help="Font TTF/OTF path for `add --kind text`")
    p.add_argument("--font-family", default=None, help="Font family name for `add --kind text`")
    p.add_argument("--font-size", type=float, default=72.0, help="Font size for `add --kind text`")
    p.add_argument("--blending", default=None, help="Blend mode for `add`")
    p.add_argument("--index", type=int, default=None, help="Optional Z-order insert index for `add`")
    p.add_argument("--gain", type=float, default=1.0, help="Initial audio gain (volume multiplier) for `add --kind audio`")
    p.add_argument("--fade-in-ms", type=float, default=0.0, help="Audio fade-in duration in ms for `add --kind audio`")
    p.add_argument("--fade-out-ms", type=float, default=0.0, help="Audio fade-out duration in ms for `add --kind audio`")
    p.add_argument("--no-keep-pitch", action="store_true", help="Disable pitch preservation when speed changes on `add --kind audio`")
    p.add_argument("--effect", default=None, help="Effect ID/alias for `add-fx` or audio FX type (reverb, bassboost, eq, ...) for `add-audio-fx`")
    p.add_argument("--params", default=None, help="Comma-separated key=val overrides for `add-fx` (e.g. 'mirror=true,crop=0.1')")
    p.add_argument("--to-ids", default=None, help="Comma-separated target layer IDs")
    p.add_argument("--at-ms", type=float, default=None, help="Timestamp in ms for split")
    p.add_argument("--offset-ms", type=float, default=0.0, help="Time shift in ms for duplicate")
    p.add_argument("--start-ms", type=float, default=None, help="New startTime ms for trim")
    p.add_argument("--end-ms", type=float, default=None, help="New endTime ms for trim")
    p.add_argument("--label", default=None, help="Optional new label for duplicate")
    p.add_argument("--replace", action="store_true", help="Replace existing effects on copy-fx")
    p.add_argument("--parent-id", type=int, default=None, help="Parent Null/layer ID (0 = unparent)")
    p.add_argument("--clipping-mask", action="store_true", help="Enable clippingMask=\"true\"")
    p.add_argument("--no-clipping-mask", action="store_true", help="Disable clippingMask")
    p.add_argument("--prop", default=None, help="Property/transform channel for set, set-kf, or loop")
    p.add_argument("--value", default=None, help="Value string for set / set-kf (e.g. '1.2,1.2', '#ffff0000', 'HELLO')")
    p.add_argument("--t", type=float, default=None, help="Normalized keyframe time 0.0..1.0 for set-kf")
    p.add_argument("--easing", default=None, help="Easing for set-kf (Keyflow preset like 'silk'/'whip'/'silk:depart' or raw 'cubicBezier ...')")
    p.add_argument("--clear-kf", action="store_true", help="Clear existing keyframes before inserting in set-kf")
    p.add_argument("--prop-type", default=None, help="Optional XML property type override (float, vec2, color, bool)")
    p.add_argument("--loop-mode", choices=["repeat", "pingpong", "off"], default="repeat")
    p.add_argument("--pause-ms", type=float, default=0.0)
    p.add_argument("--preset", choices=list(MOTION_PRESETS), default=None, help="Built-in motion preset")
    p.add_argument("--dur-frac", type=float, default=0.35)
    p.add_argument("--keyflow", default="silk")
    p.add_argument("--axis", choices=["h", "v"], default="h", help="Flip axis")
    p.add_argument("--fit-mode", choices=["fit", "fill", "stretch"], default="fill")
    p.add_argument("--crop", default=None, help="Normalized mediaCrop: left,top,right,bottom")
    p.add_argument("--pos", default=None, help="Z-order target: up | down | top | bottom | <index>")
    p.add_argument("--three-d", action="store_true")
    p.add_argument("--no-three-d", action="store_true")
    p.add_argument("--hide", action="store_true")
    p.add_argument("--show", action="store_true")
    p.add_argument("--reset-transform", action="store_true")
    p.add_argument("--angle-offset", type=float, default=0.0, help="Angle offset degrees for auto-orient")
    p.add_argument("--samples", type=int, default=24, help="Keyframe sample count for auto-orient")
    p.add_argument("--pos-weight", type=float, default=1.0, help="Position weight for parent-weight")
    p.add_argument("--rot-weight", type=float, default=1.0, help="Rotation weight for parent-weight")
    p.add_argument("--scale-weight", type=float, default=1.0, help="Scale weight for parent-weight")
    p.add_argument("--delay-sec", type=float, default=0.0, help="Follow delay seconds for parent-weight")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_layer)

    p = sub.add_parser("morph", help="Generate native <knot> vector Shape Morphing XML between 2 shapes or .svg files")
    p.add_argument("shape_a", help=f"Start shape ({', '.join(MORPH_SHAPES)}) or .svg path")
    p.add_argument("shape_b", help=f"End shape ({', '.join(MORPH_SHAPES)}) or .svg path")
    p.add_argument("--dur", type=float, default=2.0)
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--radius", type=float, default=240.0)
    p.add_argument("--knots", type=int, default=16)
    p.add_argument("--keyflow", default="silk")
    p.add_argument("--color", default="#ffe8c58a")
    p.add_argument("--layer-id", type=int, default=620)
    p.add_argument("--pingpong", action="store_true")
    p.add_argument("-o", "--out", default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_morph)

    p = sub.add_parser("element", help="Reusable Elements library: save a layer/group and insert it into any scene")
    p.add_argument("action", choices=["list", "save", "insert", "delete"])
    p.add_argument("--scene", default=None, help="Scene .xml (for save/insert)")
    p.add_argument("-o", "--out", default=None, help="Output .xml (for insert)")
    p.add_argument("--id", type=int, default=None, help="Layer/group ID to save")
    p.add_argument("--name", default=None, help="Element name")
    p.add_argument("--start-ms", type=float, default=0.0, help="Insert timestamp in ms")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_element)

    p = sub.add_parser("cache", help="Inspect or clear the per-frame Smart Incremental Render Cache")
    p.add_argument("action", choices=["status", "clear"], nargs="?", default="status")
    p.add_argument("--cache-dir", default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_cache)

    p = sub.add_parser("transcribe", help="AI Speech-to-Text auto-caption via faster-whisper -> Whisper JSON for `amx lyrics`")
    p.add_argument("media", help="Input audio or video file (.mp3/.wav/.mp4)")
    p.add_argument("-o", "--out", default=None, help="Output Whisper JSON path")
    p.add_argument("--model", default="base", help="Whisper model size (tiny, base, small, medium, large-v3)")
    p.add_argument("--lang", default=None, help="Optional language code (e.g. id, en, ja, ko)")
    p.add_argument("--fps", type=float, default=30.0)
    p.add_argument("--auto-install", action="store_true", help="Auto-install faster-whisper into ~/.cache/amx/venv if missing")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_transcribe)

    p = sub.add_parser("track", help="Full Tracking Suite: 1P, 2P (Pos+Scale+Rot), 4P Planar Homography, AI Face Track, Lock-On + <stabpath>")
    p.add_argument("source", help="Input video .mp4 or directory of PNG/JPG frames")
    p.add_argument("--mode", choices=["1p", "2p", "4p", "face"], default="1p")
    p.add_argument("--bbox", default=None, help="Primary patch x,y,w,h (1p & 2p)")
    p.add_argument("--bbox2", default=None, help="Second patch x2,y2,w2,h2 (2p)")
    p.add_argument("--corners", default=None, help="4 planar corners x1,y1,x2,y2,x3,y3,x4,y4 (4p)")
    p.add_argument("--patch", type=int, default=24, help="Corner patch size for 4p mode")
    p.add_argument("--smooth", type=int, default=2, help="Zero-phase Gaussian smoothing radius (0 = raw)")
    p.add_argument("--lock-on", action="store_true", help="Invert track to lock subject/face at center + emit <stabpath>")
    p.add_argument("--fps", type=float, default=30.0)
    p.add_argument("--search-pad", type=int, default=28)
    p.add_argument("--stride", type=int, default=2)
    p.add_argument("--max-frames", type=int, default=300)
    p.add_argument("--auto-install", action="store_true", help="Auto-install opencv-python-headless into ~/.cache/amx/venv for --mode face")
    p.add_argument("--out", default=None, help="Optional JSON output path")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_track)

    p = sub.add_parser("setup", help="Audit environment or install dependencies on demand (core tools, build toolchain, or optional AI modules)")
    p.add_argument("--check", action="store_true", help="Check installed tools, AI modules, renderer binary & free disk")
    p.add_argument("--core", action="store_true", help="Install core runtime system packages (ffmpeg, fontconfig, pillow, venv)")
    p.add_argument("--build-tools", action="store_true", help="Install C++20/Skia build toolchain (clang, g++, cmake, ninja, dev libs)")
    p.add_argument("--ai", choices=list(AI_PROFILES.keys()) + ["all"], default=None, help="Install optional AI module(s) into ~/.cache/amx/venv")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("effects", help="Search 251 AbsentMotion effects, inspect exact XML params, or bundle effects.txt")
    p.add_argument("--search", default="", help="Filter effects by keyword")
    p.add_argument("--category", default="", help="Filter by category")
    p.add_argument("--info", default="", help="Show exact parameter schema + XML snippet for an effect")
    p.add_argument("--bundle", default="", help="Write runtime effects.txt to path")
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_effects)

    p = sub.add_parser("validate", help="Validate XML syntax, canvas dimensions, media paths & effect IDs")
    p.add_argument("scene", help="Path to scene .xml")
    p.add_argument("--media-dir", default=None)
    p.add_argument("--aspect", choices=["1:1", "4:3", "9:16", "16:9", "4:5"], default=None)
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("decompile", help="Decompile .xml, .amproj, or public Alight Motion share URL to motion DNA")
    p.add_argument("source", help="Local .xml/.amproj or public https://alightcreative.com/am/share/...")
    p.add_argument("--save-xml", default=None, help="Save extracted .xml files to directory")
    p.add_argument("--out", default=None, help="Save DNA JSON to file")
    p.add_argument("--target-fps", type=float, default=30.0)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_decompile)

    p = sub.add_parser("probe", help="Inspect image, video, or audio metadata (resolution, aspect ratio, FPS, duration, codec, audio)")
    p.add_argument("media", help="Image, video, or audio file path")
    p.add_argument("--auto-install", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("beats", help="Detect beat timestamps, BPM, energy curve, drops, and intro/build/drop/outro sections")
    p.add_argument("media", help="Audio or video file")
    p.add_argument("--min-gap-ms", type=float, default=240.0)
    p.add_argument("--sensitivity", type=float, default=1.35)
    p.add_argument("--out", default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_beats)

    p = sub.add_parser("palette", help="Extract harmonious #AARRGGBB color palette, AbsentMotion CC roles, and WCAG contrast from image/video")
    p.add_argument("media", nargs="?", default="", help="Input image (PNG/JPG/WebP) or video file")
    p.add_argument("--count", type=int, default=6, help="Number of dominant colors to extract (2-12, default 6)")
    p.add_argument("--time", type=float, default=None, help="Timestamp in seconds if input is a video (default 1.0)")
    p.add_argument("--check-contrast", default="", help="Check WCAG contrast ratio for '#fg,#bg' hex pair")
    p.add_argument("-o", "--out", default=None, help="Optional JSON output path")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_palette)

    p = sub.add_parser("lyrics", help="Convert .lrc / .srt / Whisper JSON to frame-synced lyric timeline")
    p.add_argument("source", help="Path to .lrc, .srt, or Whisper .json")
    p.add_argument("--fps", type=float, default=30.0)
    p.add_argument("--clip-start", type=float, default=0.0)
    p.add_argument("--clip-end", type=float, default=None)
    p.add_argument("--out", default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_lyrics)

    p = sub.add_parser("shapes", help="List built-in AbsentMotion vector shapes & XML snippets from shapes.xml")
    p.add_argument("--search", default="")
    p.add_argument("--info", default="", help="Show XML snippet for a shape (e.g. 'arc', 'roundrect', 'circle')")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_shapes)

    p = sub.add_parser("packs", help="Search AbsentMotion community/official effect packs (effect-packs.json)")
    p.add_argument("--search", default="")
    p.add_argument("--limit", type=int, default=15)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_packs)

    p = sub.add_parser("schema", help="Show exact AbsentMotion C++ XML schema (camera, null, keyflow, objects, text, blend, valuelink, precomp, model3d, style)")
    p.add_argument("topic", nargs="?", default="", help="Topic name or 'all'")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_schema)

    p = sub.add_parser("keyflow", help="48 built-in 2D/3D/Easings.net curves + custom 180° mirror + Dual-Phase XML + AE Flow JSON export")
    p.add_argument("preset", nargs="?", default="", help="Preset name (silk, 3d-dolly-in, 3d-overshoot-drop, 3d-flip-elastic, ease-out-back, easeInOutExpo, ...)")
    p.add_argument("--group", choices=["all", "velocity", "3d", "easings"], default="all", help="Filter listed presets by category")
    p.add_argument("--mirror", nargs=4, type=float, metavar=("X1", "Y1", "X2", "Y2"), help="Compute exact 180° mirror for custom bezier")
    p.add_argument("--ae-json", action="store_true", help="Export curves in After Effects Flow / Bezier_Curve_Editor graphs.json format")
    p.add_argument("-o", "--out", default=None, help="Optional output file path for --ae-json")
    p.add_argument("--dual-phase", action="store_true", help="Emit 3-keyframe Dual-Phase XML (inPeak -> mid -> outPeak)")
    p.add_argument("--prop", default="", help="Property or transform channel name (e.g. 'exposure', 'scale', 'mag')")
    p.add_argument("--prop-type", default=None, help="Optional XML property type (float, vec2)")
    p.add_argument("--in-peak", default=None, help="Start value at t=0.0")
    p.add_argument("--mid", default=None, help="Rest value at mid-t")
    p.add_argument("--out-peak", default=None, help="End value at t=1.0")
    p.add_argument("--mid-t", type=float, default=0.45, help="Normalized midpoint time (default: 0.45)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_keyflow)

    p = sub.add_parser("speedramp", help="Generate smooth speed-ramped <frame> time-remapping XML for <embedScene>")
    p.add_argument("--dur", type=float, required=True, help="Output duration in seconds")
    p.add_argument("--keys", required=True, help="Normalized speed keys 't:speed,...' e.g. '0:3.6,0.22:0.22,0.72:0.28,1.0:3.8'")
    p.add_argument("--fps", type=float, default=30.0)
    p.add_argument("--samples", type=int, default=24, help="Number of <kf> sample points")
    p.add_argument("--start-frame", type=float, default=0.0)
    p.add_argument("-o", "--out", default=None, help="Optional XML output path")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_speedramp)

    p = sub.add_parser("rig", help="Generate Multi-Null 3D Camera Dolly Rig or 2-Level Velocity Null Rig XML")
    p.add_argument("--type", choices=["camera3d", "velocity"], default="camera3d")
    p.add_argument("--dur", type=float, default=10.0)
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--preset", default="smooth", help="Keyflow preset name")
    p.add_argument("--choreography", choices=list(CAMERA_CHOREOGRAPHIES), default=None, help="Multi-shot 3D camera choreography archetype (orbit_thirds, whip_relay, editorial_drift, dutch_pendulum)")
    p.add_argument("--move", choices=sorted(CAMERA_MOVE_PRESETS.keys()), default=None, help="Single 3D camera move preset")
    p.add_argument("--sequence", default=None, help="Comma-separated multi-shot camera sequence across the timeline (e.g. 'crane-up,whip-right,vertigo,orbit')")
    p.add_argument("--waypoints", default=None, help="For camera3d: 't:x,y,z,rot[,pitch,yaw,fov];...'")
    p.add_argument("--fov", type=float, default=45.0)
    p.add_argument("--camera-z", type=float, default=-1250.0)
    p.add_argument("--shake", choices=["none", "subtle", "impact", "handheld"], default="subtle", help="Camera shake profile (default: subtle)")
    p.add_argument("--rack-focus", default=None, help="Comma-separated focus distances for animated rack-focus blur (e.g. '900,1250,1650')")
    p.add_argument("--focus-strength", type=float, default=None, help="Manual <focus-blur><strength> value (e.g. 0.35)")
    p.add_argument("--focus-dof", type=float, default=None, help="Manual <focus-blur><depth-of-field> range (e.g. 320.0)")
    p.add_argument("--focus-distance", type=float, default=None, help="Manual <focus-blur><distance> focal plane (e.g. 1400.0)")
    p.add_argument("--fog", action="store_true", help="Enable 3D depth <fog> on the camera")
    p.add_argument("--fog-color", default=None, help="3D <fog> ARGB hex color (e.g. '#ff0a0a12'; auto-enables fog)")
    p.add_argument("--fog-near", type=float, default=None, help="3D <fog><near-z> distance where fog begins (auto-enables fog)")
    p.add_argument("--fog-far", type=float, default=None, help="3D <fog><far-z> distance where fog reaches full opacity (auto-enables fog)")
    p.add_argument("--no-shake", action="store_true")
    p.add_argument("--no-focus-blur", action="store_true")
    p.add_argument("--beats-json", default=None, help="For velocity: JSON from `amx beats`")
    p.add_argument("--beats-ms", default=None, help="For velocity: comma-separated ms e.g. '0,500,1000,1500'")
    p.add_argument("--base-id", type=int, default=200)
    p.add_argument("-o", "--out", default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_rig)

    p = sub.add_parser("fonts", help="Search/list system, 75 built-in, or ~1,960 free online Google Fonts, or fetch TTF")
    p.add_argument("--builtin", action="store_true", help="List 75 built-in AbsentMotion TTF/OTF fonts with exact _fontPath")
    p.add_argument("--online", action="store_true", help="Search Google Fonts free online catalog (~1,960 families, no API key)")
    p.add_argument("--category", default="", help="Filter --online by category: serif, sans-serif, display, handwriting, monospace")
    p.add_argument("--limit", type=int, default=40, help="Max results for --online (default 40)")
    p.add_argument("--search", default="", help="Filter fonts by name, style, or subset")
    p.add_argument("--fetch", default="", help="Download Google Font family (e.g. 'UnifrakturMaguntia')")
    p.add_argument("--dir", default="", help="Custom destination directory for downloaded fonts")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_fonts)

    p = sub.add_parser("img-to-svg", help="Trace PNG/JPG/WebP into high-precision local SVG (Rust vtracer) with optional XML export")
    p.add_argument("image", help="Input raster image (PNG/JPG/WebP)")
    p.add_argument("-o", "--out", required=True, help="Output .svg path")
    p.add_argument("--preset", choices=["ultra", "clean", "poster", "photo", "binary", "pixel"], default="ultra")
    p.add_argument("--max-colors", type=int, default=None, help="Optional max palette color count")
    p.add_argument("--upscale", type=float, default=None, help="Pre-trace Lanczos upscale factor (default 2.0 on ultra/binary)")
    p.add_argument("--hierarchical", choices=["stacked", "cutout"], default=None)
    p.add_argument("--adaptive", action="store_true", help="Use adaptive threshold in binary mode")
    p.add_argument("--to-xml", default=None, help="Also convert traced SVG into AbsentMotion <shape s='.path'> XML")
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--dur", type=float, default=5.0)
    p.add_argument("--base-id", type=int, default=500)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_img_to_svg)

    p = sub.add_parser("svg-search", help="Search & download 250k+ free brand/UI SVGs (svgl.app + Iconify, no API key) with optional XML export")
    p.add_argument("query", nargs="?", default="", help="Search keyword (e.g. 'spotify', 'play', 'shuffle', 'window')")
    p.add_argument("--source", choices=["all", "svgl", "iconify"], default="all")
    p.add_argument("--prefix", default="", help="Filter Iconify icon set (e.g. fluent, lucide, tabler, mdi, logos, simple-icons)")
    p.add_argument("--limit", type=int, default=12)
    p.add_argument("--download", default="", help="Download SVG by ID (e.g. 'svgl:spotify', 'fluent:play-24-filled') or URL")
    p.add_argument("-o", "--out", default="", help="Output .svg file path for --download")
    p.add_argument("--color", default="", help="Optional hex color to tint Iconify currentColor (e.g. '#1DB954')")
    p.add_argument("--svg-height", type=int, default=256, help="SVG pixel height for Iconify download (default 256)")
    p.add_argument("--to-xml", default=None, help="Also convert downloaded SVG straight to AbsentMotion XML")
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--dur", type=float, default=5.0)
    p.add_argument("--base-id", type=int, default=500)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_svg_search)

    p = sub.add_parser("sfx-search", help="Search & download free online Sound Effects (Mixkit + 33k BBC SFX, no API key; auto-converts to 48kHz WAV)")
    p.add_argument("query", nargs="?", default="", help="Search keyword (e.g. 'whoosh', 'cinematic impact', 'click', 'riser', 'camera shutter')")
    p.add_argument("--source", choices=["all", "mixkit", "bbc"], default="all")
    p.add_argument("--limit", type=int, default=12)
    p.add_argument("--download", default="", help="Download SFX by ID ('mixkit:1489', 'bbc:07076038') or direct URL")
    p.add_argument("-o", "--out", default="", help="Output audio path (.wav auto-converts to 48kHz stereo PCM WAV, or .mp3)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_sfx_search)

    p = sub.add_parser("font-convert", help="Convert CFF .otf or .woff font into universal TrueType .ttf (fontTools cu2qu)")
    p.add_argument("font", help="Input .otf / .woff / .ttf font path")
    p.add_argument("-o", "--out", default=None, help="Output .ttf path (defaults to <stem>.ttf)")
    p.add_argument("--max-err", type=float, default=1.0, help="Cubic-to-quadratic curve tolerance in font units (default 1.0)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_font_convert)

    p = sub.add_parser("asset-search", help="Search & download free editor textures, HDRIs, and backgrounds (Poly Haven CC0, ambientCG CC0, Wallhaven SFW)")
    p.add_argument("query", nargs="?", default="", help="Search keyword (e.g. 'paper', 'concrete', 'grunge', 'metal', 'cyberpunk')")
    p.add_argument("--kind", choices=["texture", "hdri", "wallpaper", "all"], default="texture", help="Asset category (default: texture)")
    p.add_argument("--source", choices=["all", "ambientcg", "polyhaven", "wallhaven"], default="all")
    p.add_argument("--limit", type=int, default=12)
    p.add_argument("--download", default="", help="Asset ID ('ambientcg:Paper006', 'polyhaven:texture:cracked_concrete_wall', 'wallhaven:6oqzgq') or URL")
    p.add_argument("-o", "--out", default="", help="Output image path (.jpg/.png) for --download")
    p.add_argument("--res", choices=["1k", "2k", "4k"], default="1k", help="Texture resolution for ambientCG/Poly Haven (default: 1k)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_asset_search)

    p = sub.add_parser("path-follow", help="Sample an SVG <path d='...'> into AbsentMotion <location> + auto-orient <rotation> motion keyframes")
    p.add_argument("svg", help="Input .svg file path or raw SVG path d string")
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--samples", type=int, default=24, help="Uniform arc-length keyframe count (default: 24)")
    p.add_argument("--z", type=float, default=0.0, help="Z coordinate for 3D motion paths (default: 0.0)")
    p.add_argument("--no-orient", action="store_true", help="Omit auto-oriented <rotation> keyframes")
    p.add_argument("--angle-offset", type=float, default=0.0, help="Rotation offset in degrees (default: 0)")
    p.add_argument("--margin", type=float, default=0.12, help="Canvas margin fraction (default: 0.12)")
    p.add_argument("-o", "--out", default=None, help="Optional XML output file")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_path_follow)

    p = sub.add_parser("audit", help="Full-timeline X/Y/Z coordinate, style/quality, and optional visual pixel QA auditor")
    p.add_argument("scene", help="Path to scene .xml")
    p.add_argument("--platform", choices=["auto", "general", "tiktok", "reels"], default="auto", help="Safe-zone profile (auto detects vertical 9:16 as tiktok)")
    p.add_argument("--step-ms", type=int, default=250, help="Coordinate simulation interval in ms across full timeline (default 250)")
    p.add_argument("--visual", action="store_true", help="Also render all critical & flagged timestamps (via Render Cache) for blank/blown-out/border-leak pixel checks")
    p.add_argument("--media-dir", default=None, help="Assets directory when --visual is set")
    p.add_argument("-o", "--out", default=None, help="Optional annotated QA contact sheet PNG path when --visual is set")
    p.add_argument("--guides", choices=["center", "thirds", "tiktok", "reels"], default="", help="Guide overlay style for annotated QA sheet")
    p.add_argument("--max-frames", type=int, default=16, help="Max sampled frames for --visual audit (default 16)")
    p.add_argument("--workers", type=int, default=2, help="Parallel render workers for --visual")
    p.add_argument("--extra-effects", default=None, help="Optional extra_effects.txt bundle")
    p.add_argument("--strict", action="store_true", help="Exit non-zero on warnings as well as errors")
    p.add_argument("--no-motion", action="store_true", help="Skip motion kinematics telemetry (velocity, cuts, beat sync)")
    p.add_argument("--audio", default=None, help="Audio/video file for beat sync and energy matching (default: first <audio> layer in scene)")
    p.add_argument("--beats-json", default=None, help="Precomputed `amx beats --json` output instead of analyzing audio")
    p.add_argument("--no-audio", action="store_true", help="Skip beat sync and audio energy checks")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("view", help="Fast filtered XML inspector (by timestamp, range, text/label, tag, effect, IDs, or parent-child tree)")
    p.add_argument("scene", help="Path to scene .xml")
    p.add_argument("--at", type=float, default=None, help="Show only layers active at timestamp (seconds)")
    p.add_argument("--from", dest="start", type=float, default=None, help="Show layers overlapping from this time (seconds)")
    p.add_argument("--to", dest="end", type=float, default=None, help="Show layers overlapping up to this time (seconds)")
    p.add_argument("--find", default=None, help="Search substring across label, <content> text, media, font, and effects")
    p.add_argument("--tag", default=None, help="Filter by tag (text, shape, nullobj, camera, light, model, audio, embedScene)")
    p.add_argument("--effect", default=None, help="Filter by effect ID substring (e.g. radialblur, tiles)")
    p.add_argument("--ids", default=None, help="Comma-separated layer IDs to inspect in full (e.g. '101,105,112')")
    p.add_argument("--tree", action="store_true", help="Display parent-child and <embedScene> hierarchy with timeline bars")
    p.add_argument("--xml", action="store_true", help="Include raw XML snippet for each matched layer")
    p.add_argument("--limit", type=int, default=80, help="Max layers to display (default 80)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_view)

    p = sub.add_parser("batch", help="Apply many declarative scene/layer/group/caption/rig/keyflow ops from JSON (or '-' stdin) in one atomic pass")
    p.add_argument("scene", nargs="?", default=None, help="Input scene .xml (auto-initialized if missing with --init or first op set-scene)")
    p.add_argument("ops", nargs="?", default=None, help="JSON file containing [...] or {\"ops\": [...]}, or '-' to read from stdin")
    p.add_argument("-o", "--out", default=None, help="Output scene .xml (defaults to in-place update)")
    p.add_argument("--init", action="store_true", help="Create a fresh scene in memory without needing amx scene-init first")
    p.add_argument("--dry-run", action="store_true", help="Run and verify all ops in memory without writing XML to disk")
    p.add_argument("--validate", action="store_true", help="Automatically run amx validate after batch execution")
    p.add_argument("--media-dir", default=None, help="Optional media directory passed to --validate")
    p.add_argument("--list-actions", action="store_true", help="Print all supported batch actions and required keys")
    p.add_argument("--schema", nargs="?", const="__ALL__", default=None, metavar="ACTION", help="Print exact JSON schema and example for one action or all actions")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_batch)

    p = sub.add_parser("update", help="Pull latest side-by-side ../AbsentMotion & rebuild amx_render")
    p.add_argument("--no-build", action="store_true", help="Only pull upstream and refresh effects.txt")
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("mcp", help="Start stdio JSON-RPC 2.0 MCP Server exposing all amx tools to AI agents")
    p.set_defaults(func=cmd_mcp)

    p = sub.add_parser("install-plugin", help="Install absentcli plugin, mandatory routing rules, skills, and MCP across AI coding CLIs")
    p.add_argument("--target", default="", help="Comma-separated CLIs: auto (default), all, antigravity, claude, codex, gemini, cursor, opencode, windsurf")
    p.add_argument("--all", action="store_true", help="Install for all supported AI coding CLIs")
    p.add_argument("--workspace", default="", help="Also install project-scoped rules/plugin/MCP into a workspace directory")
    p.add_argument("--uninstall", action="store_true", help="Remove absentcli plugin/rules/MCP blocks cleanly")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_install_plugin)

    p = sub.add_parser("sfx-sync", help="Auto-place restrained studio transition <audio> SFX (whoosh, sub_hit, shutter_tick, or custom WAV) onto top focal cuts/drops")
    p.add_argument("scene", help="Input scene .xml")
    p.add_argument("-o", "--out", default=None, help="Output scene .xml (defaults to in-place update)")
    p.add_argument("--media-dir", default=None, help="Assets directory where synthesized/copied SFX WAVs live")
    p.add_argument("--style", choices=list(SFX_STYLES), default="auto", help="SFX style: auto, whoosh, sub_hit, or shutter_tick")
    p.add_argument("--sfx-file", default=None, help="Optional custom .wav/.mp3 SFX file instead of studio procedural synth")
    p.add_argument("--audio", default=None, help="Optional primary audio track for drop detection")
    p.add_argument("--gain", type=float, default=0.22, help="Mixed linear gain for SFX layers (default 0.22 ~ -13dB)")
    p.add_argument("--max-hits", type=int, default=4, help="Maximum focal cuts/drops to accent (default 4)")
    p.add_argument("--min-gap-ms", type=int, default=1200, help="Minimum spacing between SFX hits in ms (default 1200)")
    p.add_argument("--times-ms", default="", help="Optional explicit comma-separated hit timestamps in ms")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_sfx_sync)

    p = sub.add_parser("vector-gen", help="Generate audio-driven waveform SVGs or precision editorial vector frames (editorial_grid, film_frame, crop_marks)")
    p.add_argument("-o", "--out", required=True, help="Output .svg file path")
    p.add_argument("--kind", choices=list(VECTOR_GEN_KINDS), default="waveform", help="Vector kind: waveform, editorial_grid, film_frame, or crop_marks")
    p.add_argument("--audio", default=None, help="Audio/video file to extract real RMS waveform bars from")
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=240)
    p.add_argument("--color", default="#ffffffff", help="Hex color (#RRGGBB or #AARRGGBB)")
    p.add_argument("--stroke-width", type=float, default=2.0)
    p.add_argument("--bars", type=int, default=48, help="Number of bars for waveform SVG (8..240)")
    p.add_argument("--waveform-style", choices=["mirror", "bars", "line"], default="mirror")
    p.add_argument("--margin-pct", type=float, default=0.07)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_vector_gen)

    p = sub.add_parser("import-kf", help="Import a Keyflow Android (.kf) project into AbsentMotion .xml (and optional AbsentMotion or Official Alight Motion .amproj)")
    p.add_argument("input", help="Input Keyflow .kf ZIP file")
    p.add_argument("-o", "--out", default=None, help="Output .xml path (defaults to <input>.xml)")
    p.add_argument("--media-dir", default=None, help="Directory to extract bundled fonts/ and media/ into")
    p.add_argument("--amproj", default=None, help="Optional portable .amproj ZIP output path")
    p.add_argument("--target", choices=["absentmotion", "alightmotion"], default="absentmotion", help="Target dialect: absentmotion (default) or alightmotion (Official Alight Motion com.alightcreative.*)")
    p.add_argument("--drop-unsupported", action="store_true", help="Drop any residual non-mappable effects when target=alightmotion")
    p.add_argument("--bloom", action="store_true", help="Add top-level Optical Deep Glow adjustment layer (matches post-glow 3D typography renders & Official AM deepglow2)")
    p.add_argument("--bloom-intensity", type=float, default=1.0, help="Optical Deep Glow intensity multiplier when --bloom is set (default 1.0)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_import_kf)

    p = sub.add_parser("export-kf", help="Export an AbsentMotion or Official Alight Motion (.xml / .amproj) project into a Keyflow Android (.kf) archive")
    p.add_argument("scene", help="Input .xml or .amproj project")
    p.add_argument("-o", "--out", default=None, help="Output .kf path (defaults to <scene>.kf)")
    p.add_argument("--media-dir", default=None, help="Optional directory containing referenced media & fonts")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_export_kf)

    return ap


def main(argv: Optional[List[str]] = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if getattr(args, "auto_install", False):
        os.environ["AMX_AUTO_INSTALL"] = "1"
    try:
        return int(args.func(args))
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
