from __future__ import annotations

import base64
import json
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any, Dict, List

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
from .audio_mixer import mix_xml_audio
from .auditor import audit_scene
from .cli import cmd_compare, cmd_render, cmd_sheet, cmd_still
from .creative_tools import SFX_STYLES, VECTOR_GEN_KINDS, generate_vector_svg, sync_scene_sfx
from .decompiler import decompile_xml, resolve_xml_sources, validate_xml
from .keyflow_compat import export_kf_project, import_kf_project
from .deps import check_environment, run_setup
from .editing_tools import (
    apply_audio_fx,
    cutout_image,
    generate_scene_xml,
    inpaint_media,
    prep_video_frames,
    smooth_slowmo,
    transcribe_audio,
)
from .effects_db import bundle_abmfx_pack, get_effect_schema, search_effects
from .media_tools import (
    check_color_contrast,
    convert_font_to_ttf,
    detect_beats,
    extract_palette,
    fetch_google_font,
    list_installed_fonts,
    parse_lyrics_file,
    probe_media,
    search_google_fonts,
)
from .migrate import export_to_alight_motion, migrate_xml_file
from .motion_gen import (
    CAMERA_CHOREOGRAPHIES,
    CAMERA_MOVE_PRESETS,
    build_camera3d_rig,
    build_camera_choreography_waypoints,
    build_camera_sequence_waypoints,
    build_dual_phase_xml,
    build_path_follow_xml,
    build_shape_morph_xml,
    build_speedramp_xml,
    build_velocity_rig,
)
from .render_cache import cache_clear, cache_status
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

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "amx_effects_search",
        "description": "Search AbsentMotion's 251 SkSL/native effects by keyword or category.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keyword (e.g. 'ripple', 'blur', 'tile', 'glow')"},
                "category": {"type": "string", "description": "Optional category filter"},
                "limit": {"type": "integer", "default": 25},
            },
        },
    },
    {
        "name": "amx_effect_info",
        "description": "Get exact parameter names, types, bounds, defaults, and ready-to-paste XML snippet for an AbsentMotion or Alight Motion effect.",
        "inputSchema": {
            "type": "object",
            "properties": {"effect": {"type": "string", "description": "Effect key or AM ID (e.g. 'circularripple2', 'oscillate3', 'exposure')"}},
            "required": ["effect"],
        },
    },
    {
        "name": "amx_shapes_search",
        "description": "List built-in AbsentMotion vector shapes (.circle, .roundrect, .arc, .triangle, .plus, etc.) with ready-to-paste XML snippets from shapes.xml.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string", "default": ""}},
        },
    },
    {
        "name": "amx_packs_search",
        "description": "Search AbsentMotion official/community effect packs (effect-packs.json).",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string", "default": ""}},
        },
    },
    {
        "name": "amx_pack_load",
        "description": "Bundle an .abmfx effect pack (Toji Motion, Ultra Motion, AE Studio, etc.) into a runtime extra_effects.txt usable by render tools.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pack": {"type": "string", "description": "Path to .abmfx pack archive"},
                "out": {"type": "string", "description": "Output runtime effects.txt path"},
            },
            "required": ["pack", "out"],
        },
    },
    {
        "name": "amx_schema",
        "description": "Get exact AbsentMotion C++ XML syntax & examples for any engine feature: scene, objects, camera, null, keyflow, transform, blend, text, valuelink, precomp, model3d, style, or all.",
        "inputSchema": {
            "type": "object",
            "properties": {"topic": {"type": "string", "default": "all"}},
        },
    },
    {
        "name": "amx_keyflow_mirror",
        "description": "Access 48 built-in 2D velocity, 3D camera/flip, and Easings.net curves (plus 3 native 3D spring/bounce curves), calculate exact 180° mirrored pairs for any custom (x1,y1,x2,y2) curve, or export After Effects Flow graphs.json.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "description": "Optional preset name (e.g. silk, 3d-dolly-in, 3d-overshoot-drop, 3d-flip-elastic, ease-out-back, easeInOutExpo)"},
                "group": {"type": "string", "enum": ["all", "velocity", "3d", "easings"], "default": "all"},
                "ae_json": {"type": "boolean", "default": False, "description": "Return After Effects Flow / Bezier_Curve_Editor graphs.json array"},
                "x1": {"type": "number"},
                "y1": {"type": "number"},
                "x2": {"type": "number"},
                "y2": {"type": "number"},
            },
        },
    },
    {
        "name": "amx_fonts_list",
        "description": "List 75 built-in AbsentMotion TTF/OTF fonts, installed system fonts, or search ~1,960 free online Google Fonts (online=true, optional category).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "builtin": {"type": "boolean", "default": True},
                "online": {"type": "boolean", "default": False, "description": "Search Google Fonts free online catalog (~1,960 families)"},
                "category": {"type": "string", "default": "", "description": "For online=true: serif, sans-serif, display, handwriting, monospace"},
                "limit": {"type": "integer", "default": 40},
                "query": {"type": "string", "default": ""},
            },
        },
    },
    {
        "name": "amx_fetch_font",
        "description": "Download TTF/OTF font files from Google Fonts API and refresh system font cache.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "family": {"type": "string", "description": "Google Font family name (e.g. 'UnifrakturMaguntia', 'Montserrat')"},
                "dir": {"type": "string", "description": "Optional destination directory"},
            },
            "required": ["family"],
        },
    },
    {
        "name": "amx_audit_scene",
        "description": "Full-timeline X/Y/Z coordinate, parent-chain, safe-zone, text-overlap, WCAG contrast, easing/quality, and optional visual pixel QA auditor. Scans 0ms..totalTime automatically so no defect is missed; set visual=true + out + return_image=true to inspect an annotated QA contact sheet with guides.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scene": {"type": "string"},
                "platform": {"type": "string", "enum": ["auto", "general", "tiktok", "reels"], "default": "auto"},
                "step_ms": {"type": "integer", "default": 250},
                "visual": {"type": "boolean", "default": False},
                "media_dir": {"type": "string"},
                "out": {"type": "string", "description": "Optional annotated QA sheet PNG path when visual=true"},
                "guides": {"type": "string", "enum": ["center", "thirds", "tiktok", "reels"]},
                "max_frames": {"type": "integer", "default": 16},
                "workers": {"type": "integer", "default": 2},
                "motion": {"type": "boolean", "default": True, "description": "Motion kinematics telemetry: per-frame screen velocity, cut velocity continuity, hard stops, beat sync, motion vs audio energy (text sparklines)"},
                "audio": {"type": "string", "description": "Audio/video for beat sync (default: first <audio> layer in scene)"},
                "beats_json": {"type": "string", "description": "Precomputed amx beats JSON"},
                "use_audio": {"type": "boolean", "default": True},
                "return_image": {"type": "boolean", "default": False},
            },
            "required": ["scene"],
        },
    },
    {
        "name": "amx_validate_xml",
        "description": "Validate an AbsentMotion/AM XML scene (syntax, canvas dimensions, aspect ratio, media paths, and known effect IDs).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scene": {"type": "string"},
                "media_dir": {"type": "string"},
                "aspect": {"type": "string", "enum": ["1:1", "4:3", "9:16", "16:9", "4:5"]},
            },
            "required": ["scene"],
        },
    },
    {
        "name": "amx_decompile_xml",
        "description": "Extract Motion DNA (beat rhythm, mirrored Keyflow curves, keyframed effect recipes, layer counts) from local .xml/.amproj or public Alight Motion share URL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "target_fps": {"type": "number", "default": 30},
                "save_xml": {"type": "string", "description": "Optional directory to save extracted .xml file(s)"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "amx_render_still",
        "description": "Render a single PNG frame at a given timestamp (seconds) using headless Skia amx_render for vision review. Pass return_image=true to receive inline base64 PNG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scene": {"type": "string"},
                "time": {"type": "number"},
                "out": {"type": "string"},
                "media_dir": {"type": "string"},
                "extra_effects": {"type": "array", "items": {"type": "string"}},
                "width": {"type": "integer", "default": 0},
                "height": {"type": "integer", "default": 0},
                "fast_blur": {"type": "boolean", "default": False},
                "no_cache": {"type": "boolean", "default": False},
                "no_migrate": {"type": "boolean", "default": False},
                "cache_dir": {"type": "string"},
                "return_image": {"type": "boolean", "default": False, "description": "Include inline base64 PNG in MCP response for vision models"},
            },
            "required": ["scene", "time", "out"],
        },
    },
    {
        "name": "amx_render_sheet",
        "description": "Render a Vision-optimal multi-FPS contact sheet PNG (auto-bounded <=2048px, max 12 crisp tiles/sheet by default so AI Vision never crushes detail). For 18-24 FPS transition inspection, query a tight 0.5-0.7s cut window. Pass return_image=true to receive inline base64 PNG.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scene": {"type": "string"},
                "start": {"type": "number", "default": 0.0},
                "end": {"type": "number", "default": 2.0},
                "fps": {"type": "number", "default": 6.0},
                "cols": {"type": "integer", "default": 0, "description": "0 = auto aspect-aware Vision-optimal grid"},
                "tile_width": {"type": "integer", "default": 0, "description": "0 = auto maximize tile resolution within <=2048px Vision budget"},
                "max_tiles": {"type": "integer", "default": 12, "description": "Max tiles per sheet (default 12 prevents tiny unreadable thumbnails; 0 = uncapped)"},
                "split_pages": {"type": "boolean", "default": False, "description": "Split >max_tiles windows across numbered multi-page PNGs"},
                "guides": {"type": "string", "enum": ["center", "thirds", "tiktok", "reels"]},
                "out": {"type": "string"},
                "media_dir": {"type": "string"},
                "extra_effects": {"type": "array", "items": {"type": "string"}},
                "width": {"type": "integer", "default": 0},
                "height": {"type": "integer", "default": 0},
                "fast_blur": {"type": "boolean", "default": False},
                "no_cache": {"type": "boolean", "default": False},
                "no_migrate": {"type": "boolean", "default": False},
                "cache_dir": {"type": "string"},
                "workers": {"type": "integer", "default": 0},
                "return_image": {"type": "boolean", "default": False},
            },
            "required": ["scene", "out"],
        },
    },
    {
        "name": "amx_compare_ref",
        "description": "Build a top=REF/BEFORE vs bottom=OUT/AFTER comparison PNG sheet (with pixel delta %) or side-by-side .mp4 preview between a reference (.mp4, .xml, or .amproj) and a target .xml scene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reference": {"type": "string", "description": "Reference video (.mp4) OR previous revision scene (.xml / .amproj)"},
                "scene": {"type": "string", "description": "Target rendered scene .xml"},
                "times": {"type": "string", "description": "Optional comma-separated seconds (auto-samples 5 timestamps when omitted)"},
                "start": {"type": "number", "description": "Optional start time (seconds) when out ends with .mp4"},
                "end": {"type": "number", "description": "Optional end time (seconds) when out ends with .mp4"},
                "out": {"type": "string", "description": "Output .png sheet or side-by-side .mp4 path"},
                "media_dir": {"type": "string"},
                "ref_media_dir": {"type": "string"},
                "extra_effects": {"type": "array", "items": {"type": "string"}},
                "tile_width": {"type": "integer", "default": 320},
                "no_cache": {"type": "boolean", "default": False},
                "no_migrate": {"type": "boolean", "default": False},
                "cache_dir": {"type": "string"},
                "workers": {"type": "integer", "default": 0},
                "return_image": {"type": "boolean", "default": False},
            },
            "required": ["reference", "scene", "out"],
        },
    },
    {
        "name": "amx_probe_media",
        "description": "Inspect image, video, or audio metadata (resolution, aspect ratio, FPS, duration, alpha, codec, sample rate, channels, file size).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "media": {"type": "string"},
                "auto_install": {"type": "boolean", "default": False},
            },
            "required": ["media"],
        },
    },
    {
        "name": "amx_detect_beats",
        "description": "Extract audio and detect beat timestamps (ms & 30/60fps frames), estimated BPM, RMS energy curve, drop hit timestamps (dropsMs), and musical sections (intro/build/drop/calm/outro).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "media": {"type": "string"},
                "min_gap_ms": {"type": "number", "default": 240.0},
                "sensitivity": {"type": "number", "default": 1.35},
            },
            "required": ["media"],
        },
    },
    {
        "name": "amx_palette",
        "description": "Extract harmonious dominant #AARRGGBB colors from an image or video frame with ready-to-use AbsentMotion CC/typography roles (background, surface, accents, shadow, splitTone, fourColor, WCAG-verified text contrast), or verify contrast between any two hex colors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "media": {"type": "string", "description": "Path to image or video"},
                "count": {"type": "integer", "default": 6},
                "time": {"type": "number", "description": "Sample timestamp in seconds for video inputs"},
                "check_contrast": {"type": "string", "description": "Optional '#fg,#bg' pair to verify WCAG 2.1 contrast ratio"},
            },
        },
    },
    {
        "name": "amx_sync_lyrics",
        "description": "Convert .lrc, .srt, or Whisper JSON into exact millisecond/frame lyric cues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "fps": {"type": "number", "default": 30.0},
                "clip_start": {"type": "number", "default": 0.0},
                "clip_end": {"type": "number"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "amx_migrate_xml",
        "description": "Convert Alight Motion XML (com.alightcreative.*) into AbsentMotion native XML using all 330 official foreign.json rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scene": {"type": "string"},
                "out": {"type": "string"},
            },
            "required": ["scene", "out"],
        },
    },
    {
        "name": "amx_create_project",
        "description": "Create a new AbsentMotion project folder (<dir>/scene.xml + assets/) or .xml file with resolution preset (tiktok/square/1080p/4k), 3D camera, and optional starter media/audio/title layers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Project folder path or .xml path"},
                "title": {"type": "string"},
                "res": {"type": "string", "enum": sorted(CREATE_RES_PRESETS.keys())},
                "width": {"type": "integer", "default": 1080},
                "height": {"type": "integer", "default": 1080},
                "fps": {"type": "integer", "default": 30},
                "dur": {"type": "number", "default": 10.0},
                "bg": {"type": "string", "default": "#ff141210"},
                "camera3d": {"type": "boolean", "default": False},
                "null_rig": {"type": "boolean", "default": True},
                "audio": {"type": "string"},
                "media": {"type": "array", "items": {"type": "string"}},
                "media_dir": {"type": "string", "description": "Auto-import ALL image/video/audio files from this folder in natural sorted order"},
                "text": {"type": "string"},
                "beats_ms": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["target"],
        },
    },
    {
        "name": "amx_scene_init",
        "description": "Generate a clean AbsentMotion XML project scaffold with optional 3D camera, null rig, and beat bookmarks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "out": {"type": "string"},
                "title": {"type": "string", "default": "AMX Project"},
                "width": {"type": "integer", "default": 1080},
                "height": {"type": "integer", "default": 1080},
                "fps": {"type": "integer", "default": 30},
                "dur": {"type": "number", "default": 10.0},
                "bg": {"type": "string", "default": "#ff141210"},
                "camera3d": {"type": "boolean", "default": False},
                "null_rig": {"type": "boolean", "default": True},
                "empty": {"type": "boolean", "default": False, "description": "Emit an empty <scene> with zero default layers"},
                "beats_ms": {"type": "array", "items": {"type": "number"}},
            },
            "required": ["out"],
        },
    },
    {
        "name": "amx_prep_video",
        "description": "Extract an MP4 clip into <media_dir>/<stem>_frames/ PNG sequence for per-layer fillVideo rendering.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "video": {"type": "string"},
                "media_dir": {"type": "string"},
                "fps": {"type": "number", "default": 30.0},
                "start": {"type": "number"},
                "end": {"type": "number"},
            },
            "required": ["video", "media_dir"],
        },
    },
    {
        "name": "amx_smooth_slowmo",
        "description": "Optical-flow motion-interpolated slow-mo via ffmpeg minterpolate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "video": {"type": "string"},
                "out": {"type": "string"},
                "speed": {"type": "number", "default": 0.5},
                "fps": {"type": "number", "default": 60.0},
                "crf": {"type": "integer", "default": 17},
            },
            "required": ["video", "out"],
        },
    },
    {
        "name": "amx_audio_fx",
        "description": "Apply audio DSP effects (bass/treble EQ, lowpass, highpass, speed, pitch semitones, reverb, echo, vibrato, compressor, gate, denoise, loudnorm).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "audio": {"type": "string"},
                "out": {"type": "string"},
                "bass": {"type": "number", "default": 0.0},
                "treble": {"type": "number", "default": 0.0},
                "lowpass": {"type": "number", "default": 0.0},
                "highpass": {"type": "number", "default": 0.0},
                "speed": {"type": "number", "default": 1.0},
                "pitch": {"type": "number", "default": 0.0},
                "reverb": {"type": "number", "default": 0.0},
                "echo_ms": {"type": "number", "default": 0.0},
                "vibrato": {"type": "number", "default": 0.0},
                "compressor": {"type": "boolean", "default": False},
                "gate": {"type": "boolean", "default": False},
                "denoise": {"type": "boolean", "default": False},
                "loudnorm": {"type": "boolean", "default": False},
            },
            "required": ["audio", "out"],
        },
    },
    {
        "name": "amx_mix_xml_audio",
        "description": "Extract & mix multi-track XML <audio> layers (startTime/endTime/inTime/outTime/speed/keepPitch/loop/gain) into a synced 48kHz stereo WAV.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scene": {"type": "string"},
                "out": {"type": "string"},
                "media_dir": {"type": "string"},
                "start": {"type": "number"},
                "end": {"type": "number"},
                "extra_audio": {"type": "string"},
                "loudnorm": {"type": "boolean", "default": False},
                "auto_install": {"type": "boolean", "default": False},
            },
            "required": ["scene", "out"],
        },
    },
    {
        "name": "amx_cutout",
        "description": "Remove background to transparent PNG (single image) or RGBA PNG sequence (video / frame directory rotoscope) via chroma, luma, flood, or AI rembg.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "image": {"type": "string", "description": "Image path, video path (.mp4), or frame directory"},
                "out": {"type": "string", "description": "Output PNG path (image) or output directory (video rotoscope)"},
                "mode": {"type": "string", "enum": ["chroma", "luma", "flood", "ai"], "default": "chroma"},
                "color": {"type": "string", "default": "#00ff00"},
                "tolerance": {"type": "number", "default": 42.0},
                "feather": {"type": "number", "default": 16.0},
                "invert": {"type": "boolean", "default": False},
                "ai_model": {"type": "string", "default": "u2net"},
                "fps": {"type": "number", "default": 30.0},
                "max_frames": {"type": "integer", "default": 300},
                "auto_install": {"type": "boolean", "default": False},
            },
            "required": ["image", "out"],
        },
    },
    {
        "name": "amx_inpaint",
        "description": "Remove objects or watermarks from images or videos using OpenCV Telea/NS inpainting (mask PNG or box rects).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "media": {"type": "string"},
                "out": {"type": "string"},
                "mask": {"type": "string"},
                "rects": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4}},
                "method": {"type": "string", "enum": ["telea", "ns"], "default": "telea"},
                "radius": {"type": "integer", "default": 5},
                "auto_install": {"type": "boolean", "default": False},
            },
            "required": ["media", "out"],
        },
    },
    {
        "name": "amx_transcribe_audio",
        "description": "AI Speech-to-Text auto-caption via faster-whisper (auto-installable on demand). Outputs Whisper JSON directly compatible with amx_sync_lyrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "media": {"type": "string"},
                "out": {"type": "string"},
                "model": {"type": "string", "default": "base"},
                "language": {"type": "string"},
                "fps": {"type": "number", "default": 30.0},
                "auto_install": {"type": "boolean", "default": False},
            },
            "required": ["media"],
        },
    },
    {
        "name": "amx_track_motion",
        "description": "Full Tracking Suite (1P, 2P Pos+Scale+Rot, 4P Planar Homography, AI Face Detection + Lock-On Stabilization + <stabpath>, Zero-Phase Gaussian Smoothing).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "mode": {"type": "string", "enum": ["1p", "2p", "4p", "face"], "default": "1p"},
                "bbox": {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4},
                "bbox2": {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4},
                "corners": {"type": "array", "items": {"type": "integer"}, "minItems": 8, "maxItems": 8},
                "patch": {"type": "integer", "default": 24},
                "smooth": {"type": "integer", "default": 2},
                "lock_on": {"type": "boolean", "default": False},
                "fps": {"type": "number", "default": 30.0},
                "search_pad": {"type": "integer", "default": 28},
                "stride": {"type": "integer", "default": 2},
                "max_frames": {"type": "integer", "default": 300},
                "auto_install": {"type": "boolean", "default": False},
            },
            "required": ["source"],
        },
    },
    {
        "name": "amx_setup_check",
        "description": "Audit installed system tools, optional AI modules, native renderer binary & free disk, or install missing dependencies on demand.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "install_core": {"type": "boolean", "default": False},
                "install_build_tools": {"type": "boolean", "default": False},
                "install_ai": {"type": "string", "enum": ["cutout", "transcribe", "face", "inpaint", "all"]},
            },
        },
    },
    {
        "name": "amx_dual_phase_xml",
        "description": "Generate 3-keyframe Dual-Phase Keyflow XML (inPeak -> mid -> outPeak) with mirrored cubicBezier curves for any effect or transform property.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prop": {"type": "string"},
                "in_peak": {"type": "string"},
                "mid": {"type": "string"},
                "out_peak": {"type": "string"},
                "preset": {"type": "string", "default": "silk"},
                "mid_t": {"type": "number", "default": 0.45},
            },
            "required": ["prop", "in_peak", "mid", "out_peak"],
        },
    },
    {
        "name": "amx_speedramp_xml",
        "description": "Generate smooth speed-ramped <frame> time-remapping XML for <embedScene> from normalized speed keys (e.g. [[0,3.6],[0.22,0.22],[0.72,0.28],[1,3.8]]).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dur": {"type": "number"},
                "keys": {"type": "array", "items": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}},
                "fps": {"type": "number", "default": 30.0},
                "samples": {"type": "integer", "default": 24},
                "start_frame": {"type": "number", "default": 0.0},
            },
            "required": ["dur", "keys"],
        },
    },
    {
        "name": "amx_build_rig",
        "description": "Generate a Multi-Null 3D Camera Dolly Rig (`camera3d`) or 2-Level Velocity Null Rig (`velocity`) XML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "enum": ["camera3d", "velocity"], "default": "camera3d"},
                "dur": {"type": "number", "default": 10.0},
                "width": {"type": "integer", "default": 1080},
                "height": {"type": "integer", "default": 1080},
                "preset": {"type": "string", "default": "smooth"},
                "choreography": {"type": "string", "enum": list(CAMERA_CHOREOGRAPHIES), "description": "Non-repeating multi-shot 3D camera choreography archetype (orbit_thirds, whip_relay, editorial_drift, dutch_pendulum)"},
                "move": {"type": "string", "enum": sorted(CAMERA_MOVE_PRESETS.keys()), "description": "Single 3D camera move preset"},
                "sequence": {"type": "array", "items": {"type": "string", "enum": sorted(CAMERA_MOVE_PRESETS.keys())}, "description": "Multi-shot camera move sequence chained across the timeline (e.g. ['crane-up', 'whip-right', 'vertigo', 'orbit'])"},
                "waypoints": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}, "description": "Custom waypoints [t, x, y, z, roll, pitch?, yaw?, fov?]"},
                "fov": {"type": "number", "default": 45.0},
                "camera_z": {"type": "number", "default": -1250.0},
                "shake_mode": {"type": "string", "enum": ["none", "subtle", "impact", "handheld"], "default": "subtle"},
                "rack_focus": {"type": "array", "items": {"type": "number"}, "description": "Optional focus-blur distance keyframes (e.g. [900, 1250, 1650])"},
                "focus_blur": {"type": "object", "description": "Optional manual <focus-blur> config: {enabled?, strength?, depth_of_field?/dof?, distance?}"},
                "fog": {"type": "object", "description": "Optional 3D depth <fog> config: {enabled?, color?, near_z?/near?, far_z?/far?}"},
                "with_shake": {"type": "boolean", "default": True},
                "with_focus_blur": {"type": "boolean", "default": True},
                "base_id": {"type": "integer", "default": 200},
                "beats_ms": {"type": "array", "items": {"type": "number"}},
            },
        },
    },
    {
        "name": "amx_render_video",
        "description": "Render video/audio/sequence (mp4/h264, hevc/h265, av1, mkv, webm/vp9, prores 422/4444 alpha, gif, png-seq, wav16/wav24/flac/mp3/m4a/ogg) with bitrate, resolution, FPS, shutter blur & XML audio mix.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scene": {"type": "string"},
                "out": {"type": "string"},
                "format": {"type": "string", "enum": ["mp4", "h264", "hevc", "h265", "av1", "mkv", "webm", "vp9", "prores", "gif", "png-seq", "wav16", "wav24", "flac", "mp3", "m4a", "ogg"]},
                "profile": {"type": "string", "enum": ["tiktok", "reels", "square", "youtube-1080", "youtube-4k", "ae-alpha", "web-alpha"]},
                "res": {"type": "string", "description": "720p, 1080p, 1440p, 4k, square, vertical, tiktok, 4:3, 4:5"},
                "fps": {"type": "number", "default": 0.0},
                "width": {"type": "integer", "default": 0},
                "height": {"type": "integer", "default": 0},
                "bitrate": {"type": "string", "description": "e.g. '15M', '45M'"},
                "maxrate": {"type": "string"},
                "bufsize": {"type": "string"},
                "crf": {"type": "integer", "default": 17},
                "preset": {"type": "string", "default": "medium"},
                "alpha": {"type": "boolean", "default": False},
                "shutter_samples": {"type": "integer", "default": 1},
                "audio": {"type": "string"},
                "audio_bitrate": {"type": "string", "default": "192k"},
                "audio_rate": {"type": "integer", "default": 48000, "description": "Output audio sample rate in Hz (44100 or 48000)"},
                "audio_channels": {"type": "integer", "default": 2, "description": "Output audio channel count (1=mono, 2=stereo)"},
                "loudnorm": {"type": "boolean", "default": False},
                "start": {"type": "number", "description": "Optional start time in seconds for partial render"},
                "end": {"type": "number", "description": "Optional end time in seconds for partial render"},
                "workers": {"type": "integer", "default": 0, "description": "Parallel render workers (0=auto multi-core)"},
                "extra_effects": {"type": "array", "items": {"type": "string"}},
                "fast_blur": {"type": "boolean", "default": False},
                "no_cache": {"type": "boolean", "default": False},
                "no_migrate": {"type": "boolean", "default": False},
                "no_xml_audio": {"type": "boolean", "default": False},
                "cache_dir": {"type": "string"},
                "media_dir": {"type": "string"},
            },
            "required": ["scene", "out"],
        },
    },
    {
        "name": "amx_enhance",
        "description": "Upscale, sharpen, contrast-enhance, and optionally denoise images or videos.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "media": {"type": "string"},
                "out": {"type": "string"},
                "scale": {"type": "number", "default": 2.0},
                "sharpen": {"type": "number", "default": 1.2},
                "denoise": {"type": "boolean", "default": False},
                "contrast": {"type": "number", "default": 1.0},
                "crf": {"type": "integer", "default": 17},
                "auto_install": {"type": "boolean", "default": False},
            },
            "required": ["media", "out"],
        },
    },
    {
        "name": "amx_split_layers",
        "description": "Split a photo into foreground.png (transparent subject) + background.png (clean inpainted plate) + 3D parallax XML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "image": {"type": "string"},
                "out_dir": {"type": "string"},
                "mode": {"type": "string", "enum": ["ai", "chroma", "luma", "flood"], "default": "ai"},
                "color": {"type": "string", "default": "#00ff00"},
                "tolerance": {"type": "number", "default": 42.0},
                "radius": {"type": "integer", "default": 9},
                "ai_model": {"type": "string", "default": "u2net"},
                "auto_install": {"type": "boolean", "default": False},
            },
            "required": ["image", "out_dir"],
        },
    },
    {
        "name": "amx_reverse",
        "description": "Reverse video (and audio) playback via FFmpeg.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "video": {"type": "string"},
                "out": {"type": "string"},
                "keep_audio": {"type": "boolean", "default": True},
                "crf": {"type": "integer", "default": 17},
                "auto_install": {"type": "boolean", "default": False},
            },
            "required": ["video", "out"],
        },
    },
    {
        "name": "amx_compress",
        "description": "Compress a video to a target file size (MB), explicit bitrate, or CRF.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "video": {"type": "string"},
                "out": {"type": "string"},
                "target_mb": {"type": "number"},
                "bitrate": {"type": "string"},
                "crf": {"type": "integer", "default": 24},
                "max_height": {"type": "integer", "default": 0},
                "fps": {"type": "number", "default": 0.0},
                "codec": {"type": "string", "enum": ["h264", "hevc", "av1"], "default": "h264"},
                "audio_bitrate": {"type": "string", "default": "128k"},
                "auto_install": {"type": "boolean", "default": False},
            },
            "required": ["video", "out"],
        },
    },
    {
        "name": "amx_trim",
        "description": "Trim a video or audio clip (fast lossless stream-copy or frame-accurate re-encode).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "media": {"type": "string"},
                "out": {"type": "string"},
                "start": {"type": "number", "default": 0.0},
                "end": {"type": "number"},
                "duration": {"type": "number"},
                "accurate": {"type": "boolean", "default": False},
                "auto_install": {"type": "boolean", "default": False},
            },
            "required": ["media", "out"],
        },
    },
    {
        "name": "amx_extract_audio",
        "description": "Extract audio track from video/media as wav16, wav24, flac, mp3, m4a, or ogg/opus.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "media": {"type": "string"},
                "out": {"type": "string"},
                "format": {"type": "string", "enum": ["wav16", "wav24", "flac", "mp3", "m4a", "ogg"]},
                "bitrate": {"type": "string", "default": "192k"},
                "sample_rate": {"type": "integer", "default": 48000},
                "channels": {"type": "integer", "default": 2},
                "auto_install": {"type": "boolean", "default": False},
            },
            "required": ["media", "out"],
        },
    },
    {
        "name": "amx_merge",
        "description": "Concatenate multiple video clips sequentially.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inputs": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                "out": {"type": "string"},
                "reencode": {"type": "boolean", "default": False},
                "crf": {"type": "integer", "default": 17},
                "auto_install": {"type": "boolean", "default": False},
            },
            "required": ["inputs", "out"],
        },
    },
    {
        "name": "amx_convert_image",
        "description": "Convert and optionally resize images (PNG, JPG, WebP, BMP, TIFF, ICO).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "image": {"type": "string"},
                "out": {"type": "string"},
                "width": {"type": "integer", "default": 0},
                "height": {"type": "integer", "default": 0},
                "quality": {"type": "integer", "default": 92},
                "keep_aspect": {"type": "boolean", "default": True},
            },
            "required": ["image", "out"],
        },
    },
    {
        "name": "amx_beat_link_xml",
        "description": "Generate beat-reactive XML keyframes triggered on every beat timestamp (mirrors AbsentMotion BeatLink).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "beats_ms": {"type": "array", "items": {"type": "number"}},
                "prop": {"type": "string", "default": "scale"},
                "prop_type": {"type": "string"},
                "dur": {"type": "number", "default": 10.0},
                "base": {"type": "string", "default": "1.0,1.0"},
                "peak": {"type": "string", "default": "1.14,1.14"},
                "attack_ms": {"type": "number", "default": 35.0},
                "decay_ms": {"type": "number", "default": 190.0},
                "preset": {"type": "string", "default": "punch"},
                "out": {"type": "string"},
            },
            "required": ["beats_ms"],
        },
    },
    {
        "name": "amx_import_svg",
        "description": "Convert an .svg vector file into native AbsentMotion <shape s=\".path\"> XML layers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string"},
                "out": {"type": "string"},
                "width": {"type": "integer", "default": 1080},
                "height": {"type": "integer", "default": 1080},
                "dur": {"type": "number", "default": 5.0},
                "base_id": {"type": "integer", "default": 500},
            },
            "required": ["svg"],
        },
    },
    {
        "name": "amx_img_to_svg",
        "description": "Trace a raster PNG/JPG/WebP image into a high-precision local SVG using Rust vtracer (presets: ultra, clean, poster, photo, binary, pixel) with optional direct export to AbsentMotion <shape s=\".path\"> XML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "image": {"type": "string"},
                "out": {"type": "string"},
                "preset": {"type": "string", "enum": ["ultra", "clean", "poster", "photo", "binary", "pixel"], "default": "ultra"},
                "max_colors": {"type": "integer"},
                "upscale": {"type": "number"},
                "hierarchical": {"type": "string", "enum": ["stacked", "cutout"]},
                "adaptive": {"type": "boolean", "default": False},
                "to_xml": {"type": "string"},
                "width": {"type": "integer", "default": 1080},
                "height": {"type": "integer", "default": 1080},
                "dur": {"type": "number", "default": 5.0},
                "base_id": {"type": "integer", "default": 500},
            },
            "required": ["image", "out"],
        },
    },
    {
        "name": "amx_svg_search",
        "description": "Search & download 250,000+ free brand/app/UI vector SVGs from svgl.app + Iconify (no API key), optionally tinting currentColor and converting straight to AbsentMotion XML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "source": {"type": "string", "enum": ["all", "svgl", "iconify"], "default": "all"},
                "prefix": {"type": "string", "default": ""},
                "limit": {"type": "integer", "default": 12},
                "download": {"type": "string", "description": "SVG ID (e.g. 'svgl:spotify', 'fluent:play-24-filled') or URL to download"},
                "out": {"type": "string", "description": "Output .svg path when download is set"},
                "color": {"type": "string"},
                "svg_height": {"type": "integer", "default": 256},
                "to_xml": {"type": "string"},
                "width": {"type": "integer", "default": 1080},
                "height": {"type": "integer", "default": 1080},
                "dur": {"type": "number", "default": 5.0},
                "base_id": {"type": "integer", "default": 500},
            },
        },
    },
    {
        "name": "amx_asset_search",
        "description": "Search & download free editor-grade PBR textures, HDRIs, and curated SFW backgrounds from Poly Haven (CC0), ambientCG (CC0), and Wallhaven (SFW), zero API key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "kind": {"type": "string", "enum": ["texture", "hdri", "wallpaper", "all"], "default": "texture"},
                "source": {"type": "string", "enum": ["all", "ambientcg", "polyhaven", "wallhaven"], "default": "all"},
                "limit": {"type": "integer", "default": 12},
                "download": {"type": "string", "description": "Asset ID ('ambientcg:Paper006', 'polyhaven:texture:cracked_concrete_wall', 'wallhaven:6oqzgq') or direct URL"},
                "out": {"type": "string", "description": "Output image path when download is set"},
                "res": {"type": "string", "enum": ["1k", "2k", "4k"], "default": "1k"},
            },
        },
    },
    {
        "name": "amx_path_follow",
        "description": "Sample an SVG file or raw <path d='...'> curve along uniform arc-length into AbsentMotion <location> (+ optional auto-oriented <rotation>) keyframes XML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "svg": {"type": "string", "description": "Path to .svg file or raw SVG d string"},
                "width": {"type": "integer", "default": 1080},
                "height": {"type": "integer", "default": 1080},
                "samples": {"type": "integer", "default": 24},
                "z": {"type": "number", "default": 0.0},
                "auto_orient": {"type": "boolean", "default": True},
                "angle_offset": {"type": "number", "default": 0.0},
                "margin": {"type": "number", "default": 0.12},
                "out": {"type": "string"},
            },
            "required": ["svg"],
        },
    },
    {
        "name": "amx_sfx_search",
        "description": "Search & download free online Sound Effects from Mixkit (whoosh, riser, impact, click, pop, glitch, transitions) and BBC Sound Effects (33,000+ studio foley/ambience), zero API key. Saves MP3 or auto-converts to 48kHz stereo WAV when out ends with .wav.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "source": {"type": "string", "enum": ["all", "mixkit", "bbc"], "default": "all"},
                "limit": {"type": "integer", "default": 12},
                "download": {"type": "string", "description": "SFX ID ('mixkit:1489', 'bbc:07076038') or direct URL"},
                "out": {"type": "string", "description": "Output file path (.wav or .mp3) when download is set"},
            },
        },
    },
    {
        "name": "amx_pack_amproj",
        "description": "Bundle scene.xml + media + fonts into a portable .amproj ZIP. Supports target='absentmotion' (official absentmotion-package with manifest.json) or target='alightmotion' (Alight Motion Official com.alightcreative.* + manifest.txt + SHA-1 signatures), auto-converting .otf to .ttf by default.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scene": {"type": "string"},
                "out": {"type": "string"},
                "media_dir": {"type": "string"},
                "target": {"type": "string", "enum": ["absentmotion", "alightmotion"], "default": "absentmotion"},
                "drop_unsupported": {"type": "boolean", "default": False},
                "keep_otf": {"type": "boolean", "default": False},
            },
            "required": ["scene", "out"],
        },
    },
    {
        "name": "amx_export_am",
        "description": "Translate AbsentMotion XML (absent.*) into Alight Motion Official XML (com.alightcreative.*, 199 reverse-mapped effects, bool/int/vec2/float property types) and/or Official AM .amproj package.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scene": {"type": "string"},
                "out": {"type": "string", "description": "Output Alight Motion Official .xml path"},
                "amproj": {"type": "string", "description": "Optional output Alight Motion Official .amproj ZIP path"},
                "media_dir": {"type": "string"},
                "drop_unsupported": {"type": "boolean", "default": False},
                "keep_otf": {"type": "boolean", "default": False},
            },
            "required": ["scene"],
        },
    },
    {
        "name": "amx_font_convert",
        "description": "Convert CFF .otf or .woff font into universal TrueType .ttf using Google Fonts' fontTools cu2qu (prioritize .ttf for maximum AbsentMotion/Alight Motion compatibility).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "font": {"type": "string"},
                "out": {"type": "string"},
                "max_err": {"type": "number", "default": 1.0},
            },
            "required": ["font"],
        },
    },
    {
        "name": "amx_unpack_amproj",
        "description": "Import/unpack a portable .amproj archive into <out_dir>/scene.xml + <out_dir>/assets/ with normalized local asset URIs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "amproj": {"type": "string"},
                "out_dir": {"type": "string"},
            },
            "required": ["amproj", "out_dir"],
        },
    },
    {
        "name": "amx_group_layers",
        "description": "Group layers into an <embedScene> (plain group, Group & Mask, Group & Exclude Mask) or ungroup an existing group back to parent.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scene": {"type": "string"},
                "out": {"type": "string"},
                "layer_ids": {"type": "array", "items": {"type": "integer"}},
                "mode": {"type": "string", "enum": ["group", "mask", "exclude"], "default": "group"},
                "label": {"type": "string", "default": "Group"},
                "ungroup_id": {"type": "integer", "description": "If set, ungroup this <embedScene> ID instead of creating a group"},
            },
            "required": ["scene"],
        },
    },
    {
        "name": "amx_layer_ops",
        "description": "Full multi-layer XML ops: list (all layers 1,2,3..), inspect, add (image/video/text/shape/null/camera/audio/model/light), add-fx (attach any of 251 effects), add-audio-fx (attach any of 13 XML <audioEffects> DSP effects to an <audio> layer), set (edit property/text/color/effect param/fadeIn/fadeOut/keepPitch), set-kf (add/update sorted <kf> keyframe with easing incl. dynamic <gain> curves), split, duplicate, copy-fx, copy-style, parent/clippingMask, parent-weight, auto-orient, loop, motion presets, flip, fit/fill/stretch, crop, trim, reorder, flags, delete.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["list", "inspect", "add", "add-fx", "add-audio-fx", "set", "set-kf", "split", "duplicate", "copy-fx", "copy-style", "parent", "parent-weight", "auto-orient", "loop", "motion", "flip", "fit", "crop", "trim", "reorder", "flags", "delete"]},
                "scene": {"type": "string"},
                "out": {"type": "string"},
                "id": {"type": "integer"},
                "kind": {"type": "string", "enum": list(ADD_LAYER_KINDS)},
                "label": {"type": "string"},
                "src": {"type": "string"},
                "text": {"type": "string"},
                "shape": {"type": "string", "default": ".rect"},
                "color": {"type": "string", "default": "#ffffffff"},
                "font_path": {"type": "string"},
                "font_family": {"type": "string"},
                "font_size": {"type": "number", "default": 72.0},
                "blending": {"type": "string"},
                "index": {"type": "integer"},
                "gain": {"type": "number", "default": 1.0},
                "fade_in_ms": {"type": "integer", "default": 0},
                "fade_out_ms": {"type": "integer", "default": 0},
                "keep_pitch": {"type": "boolean", "default": True},
                "effect": {"type": "string"},
                "params": {"type": "object"},
                "to_ids": {"type": "array", "items": {"type": "integer"}},
                "at_ms": {"type": "integer"},
                "offset_ms": {"type": "integer", "default": 0},
                "start_ms": {"type": "integer"},
                "end_ms": {"type": "integer"},
                "replace": {"type": "boolean", "default": False},
                "parent_id": {"type": "integer"},
                "clipping_mask": {"type": "boolean"},
                "prop": {"type": "string"},
                "value": {"type": "string"},
                "t": {"type": "number"},
                "easing": {"type": "string"},
                "clear_kf": {"type": "boolean", "default": False},
                "prop_type": {"type": "string"},
                "loop_mode": {"type": "string", "enum": ["repeat", "pingpong", "off"], "default": "repeat"},
                "pause_ms": {"type": "number", "default": 0.0},
                "preset": {"type": "string", "enum": list(MOTION_PRESETS)},
                "dur_frac": {"type": "number", "default": 0.35},
                "keyflow": {"type": "string", "default": "silk"},
                "axis": {"type": "string", "enum": ["h", "v"], "default": "h"},
                "fit_mode": {"type": "string", "enum": ["fit", "fill", "stretch"], "default": "fill"},
                "crop": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4},
                "pos": {"type": "string"},
                "three_d": {"type": "boolean"},
                "hidden": {"type": "boolean"},
                "reset_transform": {"type": "boolean", "default": False},
                "angle_offset": {"type": "number", "default": 0.0},
                "samples": {"type": "integer", "default": 24},
                "pos_weight": {"type": "number", "default": 1.0},
                "rot_weight": {"type": "number", "default": 1.0},
                "scale_weight": {"type": "number", "default": 1.0},
                "delay_sec": {"type": "number", "default": 0.0},
            },
            "required": ["action", "scene"],
        },
    },
    {
        "name": "amx_view_xml",
        "description": "Fast, token-efficient filtered XML reader for large scenes. Filter by active timestamp (at_sec), time range (from_sec/to_sec), text/label/media search (find), tag, effect ID, multiple layer IDs, or parent-child hierarchy (tree=true) without reading thousands of raw XML lines.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scene": {"type": "string"},
                "at_sec": {"type": "number", "description": "Only layers active at this timestamp (seconds)"},
                "from_sec": {"type": "number"},
                "to_sec": {"type": "number"},
                "find": {"type": "string", "description": "Case-insensitive search across label, <content> text, media, font, effects"},
                "tag": {"type": "string", "description": "Filter by XML tag (text, shape, nullobj, camera, light, model, audio, embedScene)"},
                "effect": {"type": "string", "description": "Filter by effect ID substring"},
                "ids": {"type": "array", "items": {"type": "integer"}, "description": "Inspect multiple specific layer IDs (auto-includes XML)"},
                "tree": {"type": "boolean", "default": False, "description": "Return parent-child + embedScene hierarchy with ASCII timeline bars"},
                "include_xml": {"type": "boolean", "default": False},
                "limit": {"type": "integer", "default": 80},
            },
            "required": ["scene"],
        },
    },
    {
        "name": "amx_batch_layer_ops",
        "description": "Execute many declarative scene/layer/group/svg/morph/caption/rig/link/speedramp/keyflow XML operations in memory with 1 atomic write (supports 'set-scene', 'add-bookmarks', all 23 layer ops + 'add-svg'/'add-path' with multi-'contours' & 'fill_rule' + 'add-morph' + 'speedramp' + 'link'/'unlink' (<valueLink>) + 'remove-fx'/'fx-flags'/'remove-audio-fx' + 'effect_index' for duplicate effects + 'set-material' for 3D <model> slots + 'group_id' nested group insertion + 'style' + 'group'/'ungroup' + 'set-kfs' + 'dual-phase' + 'add-captions' + 'add-rig'; inline transforms x/y/z/scale/rotation/opacity/pivot/tilt/skew; text typography attrs _fontWeight/_fontItalic/_fontVariation/_letterSpacing/_lineSpacing; camera <fog> & manual <focus-blur>; keyframeable path-stroke/border/shadow & multi-border; 'save_as' + dotted rig sub-IDs '$rig.cam'/'$rig.root'/'$rig.last'/'$vel.beat0' + '$prev').",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scene": {"type": "string", "description": "Scene .xml path (auto-initialized if missing with init=true or first op set-scene)"},
                "out": {"type": "string"},
                "ops": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "Ordered list of ops, e.g. [{'action':'set-scene','width':1080,'height':1920},{'action':'add','kind':'null','save_as':'rig'},{'action':'add-captions','parent_id':'$rig','items':[...]}]",
                },
                "init": {"type": "boolean", "default": False, "description": "Create a fresh scene from scratch without needing scene-init first"},
                "dry_run": {"type": "boolean", "default": False, "description": "Validate and execute all ops in memory without writing to disk"},
                "validate": {"type": "boolean", "default": False, "description": "Automatically run amx validate after batch execution"},
                "media_dir": {"type": "string", "description": "Optional media directory when validate=true"},
                "list_actions": {"type": "boolean", "default": False, "description": "Return all supported batch actions and their JSON schemas without editing any file"},
                "schema_action": {"type": "string", "description": "Return exact JSON schema & example for one batch action (e.g. 'add-rig', 'link', 'set-material')"},
            },
        },
    },
    {
        "name": "amx_element",
        "description": "Manage reusable XML Elements library (list, save a layer/group, insert into any scene with fresh IDs, delete).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["list", "save", "insert", "delete"]},
                "scene": {"type": "string"},
                "out": {"type": "string"},
                "id": {"type": "integer"},
                "name": {"type": "string"},
                "start_ms": {"type": "integer", "default": 0},
            },
            "required": ["action"],
        },
    },
    {
        "name": "amx_cache",
        "description": "Inspect status or clear the Smart Per-Frame Incremental Render Cache.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["status", "clear"], "default": "status"},
                "cache_dir": {"type": "string"},
            },
        },
    },
    {
        "name": "amx_morph_shapes",
        "description": "Generate native <knot> keyframed vector Shape Morphing XML between any 2 built-in shapes (circle, star, heart, square, etc.) or .svg files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "shape_a": {"type": "string"},
                "shape_b": {"type": "string"},
                "dur": {"type": "number", "default": 2.0},
                "width": {"type": "integer", "default": 1080},
                "height": {"type": "integer", "default": 1080},
                "radius": {"type": "number", "default": 240.0},
                "knots": {"type": "integer", "default": 16},
                "keyflow": {"type": "string", "default": "silk"},
                "color": {"type": "string", "default": "#ffe8c58a"},
                "layer_id": {"type": "integer", "default": 620},
                "pingpong": {"type": "boolean", "default": False},
                "out": {"type": "string"},
            },
            "required": ["shape_a", "shape_b"],
        },
    },
    {
        "name": "amx_sfx_sync",
        "description": "Auto-place restrained studio transition <audio> SFX layers (whoosh, sub_hit, shutter_tick, or custom sfx_file) onto the top 1-4 focal cuts/drops of a scene.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scene": {"type": "string"},
                "out": {"type": "string"},
                "media_dir": {"type": "string"},
                "style": {"type": "string", "enum": list(SFX_STYLES), "default": "auto"},
                "sfx_file": {"type": "string"},
                "audio": {"type": "string"},
                "gain": {"type": "number", "default": 0.22},
                "max_hits": {"type": "integer", "default": 4},
                "min_gap_ms": {"type": "integer", "default": 1200},
                "timestamps_ms": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["scene"],
        },
    },
    {
        "name": "amx_vector_gen",
        "description": "Generate audio-driven RMS waveform SVGs or precision canvas-matched editorial vector SVGs (editorial_grid, film_frame, crop_marks) ready for add-svg.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "out": {"type": "string", "description": "Output .svg file path"},
                "kind": {"type": "string", "enum": list(VECTOR_GEN_KINDS), "default": "waveform"},
                "audio": {"type": "string", "description": "Optional audio/video file to extract real RMS waveform bars from"},
                "width": {"type": "integer", "default": 1080},
                "height": {"type": "integer", "default": 240},
                "color": {"type": "string", "default": "#ffffffff"},
                "stroke_width": {"type": "number", "default": 2.0},
                "bars": {"type": "integer", "default": 48},
                "waveform_style": {"type": "string", "enum": ["mirror", "bars", "line"], "default": "mirror"},
                "margin_pct": {"type": "number", "default": 0.07},
            },
            "required": ["out"],
        },
    },
    {
        "name": "amx_import_kf",
        "description": "Import a Keyflow Android (.kf) project archive into AbsentMotion .xml (with full 3D camera/null rigs, 3D per-character text animators, alpha track mattes, adjustment layers, and 150+ mapped effects), plus optional packaging into AbsentMotion or Official Alight Motion .amproj.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input": {"type": "string", "description": "Path to input Keyflow .kf file"},
                "out": {"type": "string", "description": "Output .xml scene path"},
                "media_dir": {"type": "string", "description": "Optional directory to extract bundled media and fonts"},
                "amproj": {"type": "string", "description": "Optional output .amproj ZIP path"},
                "target": {"type": "string", "enum": ["absentmotion", "alightmotion"], "default": "absentmotion"},
                "drop_unsupported": {"type": "boolean", "default": False},
                "bloom": {"type": "boolean", "default": False, "description": "Add top-level Optical Deep Glow adjustment layer (compatible with AbsentMotion & Official AM deepglow2)"},
                "bloom_intensity": {"type": "number", "default": 1.0},
            },
            "required": ["input"],
        },
    },
    {
        "name": "amx_export_kf",
        "description": "Export an AbsentMotion or Official Alight Motion (.xml or .amproj) project into a portable Keyflow Android (.kf) archive with bundled fonts, media, 3D transforms, and bezier curves.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "scene": {"type": "string", "description": "Input .xml or .amproj path"},
                "out": {"type": "string", "description": "Output .kf archive path"},
                "media_dir": {"type": "string", "description": "Optional directory containing referenced media and fonts"},
            },
            "required": ["scene"],
        },
    },
]


class _NS:
    def __init__(self, **kw: Any) -> None:
        self.__dict__.update(kw)


def _call_tool(name: str, args: Dict[str, Any]) -> Any:
    if name == "amx_effects_search":
        hits = search_effects(args.get("query", ""), args.get("category", ""))
        return {"count": len(hits), "effects": hits[: int(args.get("limit", 25))]}
    if name == "amx_effect_info":
        schema = get_effect_schema(args["effect"])
        if not schema:
            raise ValueError(f"Effect not found: {args['effect']}")
        return schema
    if name == "amx_shapes_search":
        return {"shapes": load_shapes(args.get("query", ""))}
    if name == "amx_packs_search":
        return {"packs": load_effect_packs(args.get("query", ""))}
    if name == "amx_pack_load":
        cnt = bundle_abmfx_pack(Path(args["pack"]), Path(args["out"]))
        return {"ok": True, "pack": args["pack"], "out": args["out"], "effectCount": cnt}
    if name == "amx_schema":
        topic = str(args.get("topic", "all")).strip().lower()
        if topic in ("", "all"):
            return SCHEMAS
        if topic not in SCHEMAS:
            raise ValueError(f"Unknown topic '{topic}'. Available: {', '.join(SCHEMAS.keys())}")
        return SCHEMAS[topic]
    if name == "amx_keyflow_mirror":
        if args.get("ae_json"):
            return {"graphs": export_ae_flow_graphs(str(args.get("group", "")))}
        if all(k in args for k in ("x1", "y1", "x2", "y2")):
            return compute_keyflow_mirror(float(args["x1"]), float(args["y1"]), float(args["x2"]), float(args["y2"]))
        preset_raw = str(args.get("preset", "")).strip()
        if preset_raw:
            sp_key = preset_raw.lower().replace("_", "-")
            if sp_key in KEYFLOW_SPECIAL_CURVES:
                return {"preset": sp_key, **KEYFLOW_SPECIAL_CURVES[sp_key]}
            k = resolve_keyflow_preset(preset_raw)
            if not k:
                raise ValueError(f"Unknown preset '{preset_raw}'. Available groups: velocity, 3d, easings.")
            out = compute_keyflow_mirror(*KEYFLOW_PRESETS[k])
            out["preset"] = k
            out["group"] = keyflow_group_of(k)
            return out
        grp = str(args.get("group", "all")).strip().lower()
        return {
            "presets": {
                k: {**compute_keyflow_mirror(*v), "group": keyflow_group_of(k)}
                for k, v in KEYFLOW_PRESETS.items()
                if grp in ("", "all") or keyflow_group_of(k) == grp
            },
            "special3d": KEYFLOW_SPECIAL_CURVES if grp in ("", "all", "3d") else {},
        }
    if name == "amx_fonts_list":
        q = args.get("query", "")
        if args.get("online", False):
            return {
                "googleFonts": search_google_fonts(
                    query=q,
                    category=args.get("category", ""),
                    limit=int(args.get("limit", 40)),
                )
            }
        if args.get("builtin", True):
            return {"builtinFonts": list_builtin_fonts(q)}
        return {"systemFonts": list_installed_fonts(q)}
    if name == "amx_fetch_font":
        saved = fetch_google_font(str(args["family"]), Path(args["dir"]) if args.get("dir") else None)
        return {"family": args["family"], "savedFiles": [str(p) for p in saved], "count": len(saved)}
    if name == "amx_audit_scene":
        res_aud = audit_scene(
            Path(args["scene"]),
            platform=str(args.get("platform", "auto")),
            sample_step_ms=int(args.get("step_ms", 250)),
            visual=bool(args.get("visual", False)),
            media_dir=Path(args["media_dir"]) if args.get("media_dir") else None,
            out_sheet=Path(args["out"]) if args.get("out") else None,
            guides=str(args.get("guides", "")),
            max_frames=int(args.get("max_frames", 16)),
            workers=int(args.get("workers", 2)),
            motion=bool(args.get("motion", True)),
            audio=Path(args["audio"]) if args.get("audio") else None,
            beats_json=Path(args["beats_json"]) if args.get("beats_json") else None,
            use_audio=bool(args.get("use_audio", True)),
        )
        if args.get("return_image") and res_aud.get("visualAudit") and res_aud["visualAudit"].get("sheetPath"):
            res_aud["_mcpImagePath"] = res_aud["visualAudit"]["sheetPath"]
        return res_aud
    if name == "amx_validate_xml":
        from .cli import _known_effect_ids
        ok, errs, warns = validate_xml(
            Path(args["scene"]),
            media_dir=Path(args["media_dir"]) if args.get("media_dir") else None,
            aspect=args.get("aspect"),
            known_effects=_known_effect_ids(),
        )
        return {"passed": ok, "errors": errs, "warnings": warns}
    if name == "amx_decompile_xml":
        save_dir = Path(args["save_xml"]) if args.get("save_xml") else None
        with tempfile.TemporaryDirectory(prefix="amx_mcp_dec_") as td:
            xmls = resolve_xml_sources(args["source"], Path(td), save_dir)
            res = [decompile_xml(xf, target_fps=float(args.get("target_fps", 30))) for xf in xmls]
        return res[0] if len(res) == 1 else res
    if name == "amx_render_still":
        cmd_still(
            _NS(
                scene=args["scene"],
                time=float(args["time"]),
                out=args["out"],
                media_dir=args.get("media_dir"),
                extra_effects=args.get("extra_effects") or [],
                width=int(args.get("width", 0)),
                height=int(args.get("height", 0)),
                fast_blur=bool(args.get("fast_blur", False)),
                no_cache=bool(args.get("no_cache", False)),
                no_migrate=bool(args.get("no_migrate", False)),
                cache_dir=args.get("cache_dir"),
            )
        )
        res_out: Dict[str, Any] = {"ok": True, "out": args["out"]}
        if args.get("return_image"):
            res_out["_mcpImagePath"] = args["out"]
        return res_out
    if name == "amx_render_sheet":
        ns_sh = _NS(
            scene=args["scene"],
            start=float(args.get("start", 0.0)),
            end=float(args.get("end", 2.0)),
            fps=float(args.get("fps", 6.0)),
            cols=int(args.get("cols", 0)),
            tile_width=int(args.get("tile_width", 0)),
            max_tiles=int(args.get("max_tiles", 12)),
            split_pages=bool(args.get("split_pages", False)),
            max_canvas_px=2048,
            guides=str(args.get("guides", "")),
            out=args["out"],
            media_dir=args.get("media_dir"),
            extra_effects=args.get("extra_effects") or [],
            width=int(args.get("width", 0)),
            height=int(args.get("height", 0)),
            fast_blur=bool(args.get("fast_blur", False)),
            no_cache=bool(args.get("no_cache", False)),
            no_migrate=bool(args.get("no_migrate", False)),
            cache_dir=args.get("cache_dir"),
            workers=int(args.get("workers", 0)),
            json=False,
        )
        cmd_sheet(ns_sh)
        res_out = getattr(ns_sh, "_sheet_meta", {"ok": True, "out": args["out"]})
        if args.get("return_image"):
            res_out["_mcpImagePath"] = args["out"]
        return res_out
    if name == "amx_compare_ref":
        cmd_compare(
            _NS(
                reference=args["reference"],
                scene=args["scene"],
                times=args.get("times", ""),
                start=args.get("start"),
                end=args.get("end"),
                tile_width=int(args.get("tile_width", 320)),
                out=args["out"],
                media_dir=args.get("media_dir"),
                ref_media_dir=args.get("ref_media_dir"),
                extra_effects=args.get("extra_effects") or [],
                no_cache=bool(args.get("no_cache", False)),
                no_migrate=bool(args.get("no_migrate", False)),
                cache_dir=args.get("cache_dir"),
                workers=int(args.get("workers", 0)),
                json=False,
            )
        )
        res_out = {"ok": True, "out": args["out"]}
        if args.get("return_image") and str(args["out"]).lower().endswith(".png"):
            res_out["_mcpImagePath"] = args["out"]
        return res_out
    if name == "amx_probe_media":
        return probe_media(Path(args["media"]), auto_install=bool(args.get("auto_install", False)))
    if name == "amx_detect_beats":
        return detect_beats(
            Path(args["media"]),
            min_gap_ms=float(args.get("min_gap_ms", 240.0)),
            sensitivity=float(args.get("sensitivity", 1.35)),
        )
    if name == "amx_palette":
        if args.get("check_contrast"):
            parts = [x.strip() for x in str(args["check_contrast"]).split(",") if x.strip()]
            if len(parts) != 2:
                raise ValueError("check_contrast requires '#fg,#bg'")
            return check_color_contrast(parts[0], parts[1])
        return extract_palette(
            Path(args["media"]),
            count=int(args.get("count", 6)),
            time_sec=float(args["time"]) if args.get("time") is not None else None,
        )
    if name == "amx_sync_lyrics":
        return {
            "lines": parse_lyrics_file(
                Path(args["source"]),
                fps=float(args.get("fps", 30.0)),
                clip_start_sec=float(args.get("clip_start", 0.0)),
                clip_end_sec=args.get("clip_end"),
            )
        }
    if name == "amx_migrate_xml":
        return migrate_xml_file(Path(args["scene"]), Path(args["out"]))
    if name == "amx_create_project":
        return create_project(
            Path(args["target"]),
            title=args.get("title"),
            res=args.get("res"),
            width=int(args.get("width", 1080)),
            height=int(args.get("height", 1080)),
            fps=int(args.get("fps", 30)),
            dur_sec=float(args.get("dur", 10.0)),
            bg_color=str(args.get("bg", "#ff141210")),
            camera3d=bool(args.get("camera3d", False)),
            null_rig=bool(args.get("null_rig", True)),
            audio=args.get("audio"),
            media=args.get("media"),
            media_dir=Path(args["media_dir"]) if args.get("media_dir") else None,
            text=args.get("text"),
            beats_ms=[float(b) for b in args["beats_ms"]] if args.get("beats_ms") else None,
        )
    if name == "amx_scene_init":
        out = generate_scene_xml(
            Path(args["out"]),
            title=str(args.get("title", "AMX Project")),
            width=int(args.get("width", 1080)),
            height=int(args.get("height", 1080)),
            fps=int(args.get("fps", 30)),
            dur_sec=float(args.get("dur", 10.0)),
            bg_color=str(args.get("bg", "#ff141210")),
            camera3d=bool(args.get("camera3d", False)),
            null_rig=bool(args.get("null_rig", True)),
            beats_ms=[float(b) for b in args["beats_ms"]] if args.get("beats_ms") else None,
            empty=bool(args.get("empty", False)),
        )
        return {"ok": True, "out": str(out)}
    if name == "amx_prep_video":
        return prep_video_frames(
            Path(args["video"]),
            Path(args["media_dir"]),
            fps=float(args.get("fps", 30.0)),
            start_sec=args.get("start"),
            end_sec=args.get("end"),
        )
    if name == "amx_smooth_slowmo":
        return smooth_slowmo(
            Path(args["video"]),
            Path(args["out"]),
            speed=float(args.get("speed", 0.5)),
            fps=float(args.get("fps", 60.0)),
            crf=int(args.get("crf", 17)),
        )
    if name == "amx_audio_fx":
        return apply_audio_fx(
            Path(args["audio"]),
            Path(args["out"]),
            bass_db=float(args.get("bass", 0.0)),
            treble_db=float(args.get("treble", 0.0)),
            lowpass_hz=float(args.get("lowpass", 0.0)),
            highpass_hz=float(args.get("highpass", 0.0)),
            speed=float(args.get("speed", 1.0)),
            pitch_semitones=float(args.get("pitch", 0.0)),
            reverb=float(args.get("reverb", 0.0)),
            echo_ms=float(args.get("echo_ms", 0.0)),
            vibrato_hz=float(args.get("vibrato", 0.0)),
            compressor=bool(args.get("compressor", False)),
            gate=bool(args.get("gate", False)),
            denoise=bool(args.get("denoise", False)),
            loudnorm=bool(args.get("loudnorm", False)),
        )
    if name == "amx_mix_xml_audio":
        return mix_xml_audio(
            Path(args["scene"]),
            Path(args["out"]),
            media_dir=Path(args["media_dir"]) if args.get("media_dir") else None,
            from_ms=float(args["start"]) * 1000.0 if args.get("start") is not None else 0.0,
            to_ms=float(args["end"]) * 1000.0 if args.get("end") is not None else None,
            loudnorm=bool(args.get("loudnorm", False)),
            extra_audio=Path(args["extra_audio"]) if args.get("extra_audio") else None,
            auto_install=bool(args.get("auto_install", False)),
        )
    if name == "amx_cutout":
        return cutout_image(
            Path(args["image"]),
            Path(args["out"]),
            mode=str(args.get("mode", "chroma")),
            color=str(args.get("color", "#00ff00")),
            tolerance=float(args.get("tolerance", 42.0)),
            feather=float(args.get("feather", 16.0)),
            invert_key=bool(args.get("invert", False)),
            ai_model=str(args.get("ai_model", "u2net")),
            fps=float(args.get("fps", 30.0)),
            max_frames=int(args.get("max_frames", 300)),
            auto_install=bool(args.get("auto_install", False)),
        )
    if name == "amx_inpaint":
        rects = [tuple(int(v) for v in r) for r in args.get("rects", [])] or None
        return inpaint_media(
            Path(args["media"]),
            Path(args["out"]),
            mask_path=Path(args["mask"]) if args.get("mask") else None,
            rects=rects,  # type: ignore[arg-type]
            method=str(args.get("method", "telea")),
            radius=int(args.get("radius", 5)),
            auto_install=bool(args.get("auto_install", False)),
        )
    if name == "amx_transcribe_audio":
        return transcribe_audio(
            Path(args["media"]),
            out_json=Path(args["out"]) if args.get("out") else None,
            model=str(args.get("model", "base")),
            language=args.get("language"),
            fps=float(args.get("fps", 30.0)),
            auto_install=bool(args.get("auto_install", False)),
        )
    if name == "amx_track_motion":
        bb = tuple(int(v) for v in args["bbox"]) if args.get("bbox") else None
        bb2 = tuple(int(v) for v in args["bbox2"]) if args.get("bbox2") else None
        cr = None
        if args.get("corners"):
            c = [int(v) for v in args["corners"]]
            cr = [(c[i], c[i + 1]) for i in range(0, 8, 2)]
        return track_suite(
            Path(args["source"]),
            mode=str(args.get("mode", "1p")),
            bbox=bb,  # type: ignore[arg-type]
            bbox2=bb2,  # type: ignore[arg-type]
            corners=cr,
            patch_size=int(args.get("patch", 24)),
            fps=float(args.get("fps", 30.0)),
            search_pad=int(args.get("search_pad", 28)),
            stride=int(args.get("stride", 2)),
            smooth_radius=int(args.get("smooth", 2)),
            lock_on=bool(args.get("lock_on", False)),
            max_frames=int(args.get("max_frames", 300)),
            auto_install=bool(args.get("auto_install", False)),
        )
    if name == "amx_setup_check":
        if args.get("install_core") or args.get("install_build_tools") or args.get("install_ai"):
            return run_setup(
                core=bool(args.get("install_core", False)),
                build_tools=bool(args.get("install_build_tools", False)),
                ai_target=args.get("install_ai"),
            )
        return check_environment()
    if name == "amx_dual_phase_xml":
        return build_dual_phase_xml(
            prop_name=args["prop"],
            in_peak=str(args["in_peak"]),
            mid_val=str(args["mid"]),
            out_peak=str(args["out_peak"]),
            preset=str(args.get("preset", "silk")),
            mid_t=float(args.get("mid_t", 0.45)),
        )
    if name == "amx_speedramp_xml":
        keys = [(float(k[0]), float(k[1])) for k in args["keys"]]
        return build_speedramp_xml(
            dur_sec=float(args["dur"]),
            speed_keys=keys,
            fps=float(args.get("fps", 30.0)),
            samples=int(args.get("samples", 24)),
            start_frame=float(args.get("start_frame", 0.0)),
        )
    if name == "amx_build_rig":
        rtype = str(args.get("type", "camera3d"))
        if rtype == "camera3d":
            rack_vals = [float(x) for x in args["rack_focus"]] if args.get("rack_focus") else None
            cam_z = float(args.get("camera_z", -1250.0))
            if args.get("choreography"):
                ch_key = str(args["choreography"]).strip().lower().replace("-", "_")
                ch_beats = [float(b) for b in args["beats_ms"]] if args.get("beats_ms") else None
                wps = build_camera_choreography_waypoints(ch_key, beats_ms=ch_beats, dur_sec=float(args.get("dur", 10.0)))
                if ch_key == "editorial_drift" and not rack_vals:
                    rack_vals = [abs(cam_z) - 260.0, abs(cam_z), abs(cam_z) + 280.0]
            elif args.get("sequence"):
                seq_moves = [str(m) for m in args["sequence"]]
                wps = build_camera_sequence_waypoints(seq_moves)
                if "rack-focus" in [m.lower() for m in seq_moves] and not rack_vals:
                    rack_vals = [abs(cam_z) - 320.0, abs(cam_z), abs(cam_z) + 340.0]
            elif args.get("move"):
                mk = str(args["move"]).lower()
                if mk not in CAMERA_MOVE_PRESETS:
                    raise ValueError(f"Unknown camera move '{mk}'. Available: {', '.join(sorted(CAMERA_MOVE_PRESETS.keys()))}")
                wps = list(CAMERA_MOVE_PRESETS[mk])
                if mk == "rack-focus" and not rack_vals:
                    rack_vals = [abs(cam_z) - 320.0, abs(cam_z), abs(cam_z) + 340.0]
            else:
                raw_wps = args.get("waypoints") or [[0, 0, 0, 0, 0, 0, 0], [0.35, 220, -120, -650, -10, 5, -10], [0.7, -180, 90, 420, 8, -4, 10], [1.0, 0, 0, 0, 0, 0, 0]]
                wps = [tuple(float(v) for v in w) for w in raw_wps]
            with_sh = bool(args.get("with_shake", True))
            smode = str(args.get("shake_mode", "subtle" if with_sh else "none"))
            return build_camera3d_rig(
                wps,
                dur_sec=float(args.get("dur", 10.0)),
                width=int(args.get("width", 1080)),
                height=int(args.get("height", 1080)),
                fov=float(args.get("fov", 45.0)),
                camera_z=cam_z,
                preset=str(args.get("preset", "smooth")),
                with_shake_null=with_sh and smode != "none",
                with_focus_blur=bool(args.get("with_focus_blur", True)),
                base_id=int(args.get("base_id", 200)),
                shake_mode=smode,
                rack_focus=rack_vals,
                focus_blur=args.get("focus_blur"),
                fog=args.get("fog"),
            )
        beats = [float(b) for b in (args.get("beats_ms") or [0, 500, 1000, 1500, 2000])]
        return build_velocity_rig(
            beats,
            dur_sec=float(args.get("dur", 10.0)),
            width=int(args.get("width", 1080)),
            height=int(args.get("height", 1080)),
            preset=str(args.get("preset", "smooth")),
            base_id=int(args.get("base_id", 200)),
        )
    if name == "amx_render_video":
        cmd_render(
            _NS(
                scene=args["scene"],
                out=args["out"],
                format=args.get("format"),
                profile=args.get("profile"),
                res=args.get("res"),
                fps=float(args.get("fps", 0.0)),
                width=int(args.get("width", 0)),
                height=int(args.get("height", 0)),
                bitrate=args.get("bitrate"),
                maxrate=args.get("maxrate"),
                bufsize=args.get("bufsize"),
                start=args.get("start"),
                end=args.get("end"),
                audio=args.get("audio"),
                audio_bitrate=args.get("audio_bitrate"),
                audio_rate=int(args.get("audio_rate", 48000)),
                audio_channels=int(args.get("audio_channels", 2)),
                loudnorm=bool(args.get("loudnorm", False)),
                crf=int(args.get("crf", 17)),
                preset=str(args.get("preset", "medium")),
                alpha=bool(args.get("alpha", False)),
                shutter_samples=int(args.get("shutter_samples", 1)),
                media_dir=args.get("media_dir"),
                extra_effects=args.get("extra_effects") or [],
                no_migrate=bool(args.get("no_migrate", False)),
                fast_blur=bool(args.get("fast_blur", False)),
                no_cache=bool(args.get("no_cache", False)),
                no_xml_audio=bool(args.get("no_xml_audio", False)),
                cache_dir=args.get("cache_dir"),
                workers=int(args.get("workers", 0)),
            )
        )
        return {"ok": True, "out": args["out"]}
    if name == "amx_enhance":
        return enhance_media(
            Path(args["media"]), Path(args["out"]),
            scale=float(args.get("scale", 2.0)),
            sharpen=float(args.get("sharpen", 1.2)),
            denoise=bool(args.get("denoise", False)),
            contrast=float(args.get("contrast", 1.0)),
            crf=int(args.get("crf", 17)),
            auto_install=bool(args.get("auto_install", False)),
        )
    if name == "amx_split_layers":
        return split_image_layers(
            Path(args["image"]), Path(args["out_dir"]),
            mode=str(args.get("mode", "ai")),
            color=str(args.get("color", "#00ff00")),
            tolerance=float(args.get("tolerance", 42.0)),
            inpaint_radius=int(args.get("radius", 9)),
            ai_model=str(args.get("ai_model", "u2net")),
            auto_install=bool(args.get("auto_install", False)),
        )
    if name == "amx_reverse":
        return reverse_media(
            Path(args["video"]), Path(args["out"]),
            keep_audio=bool(args.get("keep_audio", True)),
            crf=int(args.get("crf", 17)),
            auto_install=bool(args.get("auto_install", False)),
        )
    if name == "amx_compress":
        return compress_video(
            Path(args["video"]), Path(args["out"]),
            target_mb=args.get("target_mb"), bitrate=args.get("bitrate"),
            crf=int(args.get("crf", 24)), max_height=int(args.get("max_height", 0)),
            fps=float(args.get("fps", 0.0)),
            codec=str(args.get("codec", "h264")),
            audio_bitrate=str(args.get("audio_bitrate", "128k")),
            auto_install=bool(args.get("auto_install", False)),
        )
    if name == "amx_trim":
        return trim_media(
            Path(args["media"]), Path(args["out"]),
            start_sec=float(args.get("start", 0.0)), end_sec=args.get("end"),
            duration_sec=args.get("duration"), accurate=bool(args.get("accurate", False)),
            auto_install=bool(args.get("auto_install", False)),
        )
    if name == "amx_extract_audio":
        return extract_audio(
            Path(args["media"]), Path(args["out"]),
            fmt=args.get("format"), bitrate=str(args.get("bitrate", "192k")),
            sample_rate=int(args.get("sample_rate", 48000)), channels=int(args.get("channels", 2)),
            auto_install=bool(args.get("auto_install", False)),
        )
    if name == "amx_merge":
        return merge_videos(
            [Path(p) for p in args["inputs"]], Path(args["out"]),
            reencode=bool(args.get("reencode", False)),
            crf=int(args.get("crf", 17)),
            auto_install=bool(args.get("auto_install", False)),
        )
    if name == "amx_convert_image":
        return convert_image(
            Path(args["image"]), Path(args["out"]),
            width=int(args.get("width", 0)), height=int(args.get("height", 0)),
            quality=int(args.get("quality", 92)),
            keep_aspect=bool(args.get("keep_aspect", True)),
        )
    if name == "amx_beat_link_xml":
        res_bl = generate_beat_link_xml(
            [float(b) for b in args["beats_ms"]],
            prop=str(args.get("prop", "scale")), dur_sec=float(args.get("dur", 10.0)),
            base=str(args.get("base", "1.0,1.0")), peak=str(args.get("peak", "1.14,1.14")),
            attack_ms=float(args.get("attack_ms", 35.0)), decay_ms=float(args.get("decay_ms", 190.0)),
            preset=str(args.get("preset", "punch")),
            prop_type=args.get("prop_type"),
        )
        if args.get("out"):
            Path(args["out"]).write_text(res_bl["xml"] + "\n", encoding="utf-8")
        return res_bl
    if name == "amx_import_svg":
        return import_svg_to_xml(
            Path(args["svg"]), out_xml=Path(args["out"]) if args.get("out") else None,
            width=int(args.get("width", 1080)), height=int(args.get("height", 1080)),
            dur_sec=float(args.get("dur", 5.0)),
            base_id=int(args.get("base_id", 500)),
        )
    if name == "amx_img_to_svg":
        return image_to_svg(
            Path(args["image"]),
            Path(args["out"]),
            preset=str(args.get("preset", "ultra")),
            max_colors=int(args["max_colors"]) if args.get("max_colors") is not None else None,
            upscale=float(args["upscale"]) if args.get("upscale") is not None else None,
            hierarchical=str(args["hierarchical"]) if args.get("hierarchical") else None,
            adaptive=bool(args.get("adaptive", False)),
            to_xml=Path(args["to_xml"]) if args.get("to_xml") else None,
            width=int(args.get("width", 1080)),
            height=int(args.get("height", 1080)),
            dur_sec=float(args.get("dur", 5.0)),
            base_id=int(args.get("base_id", 500)),
        )
    if name == "amx_svg_search":
        if args.get("download"):
            if not args.get("out"):
                raise ValueError("'download' requires 'out' path for the downloaded .svg file")
            return download_free_svg(
                str(args["download"]),
                Path(args["out"]),
                color=str(args["color"]) if args.get("color") else None,
                height=int(args.get("svg_height", 256)),
                to_xml=Path(args["to_xml"]) if args.get("to_xml") else None,
                width=int(args.get("width", 1080)),
                canvas_height=int(args.get("height", 1080)),
                dur_sec=float(args.get("dur", 5.0)),
                base_id=int(args.get("base_id", 500)),
            )
        return search_free_svgs(
            str(args.get("query", "")),
            source=str(args.get("source", "all")),
            prefix=str(args.get("prefix", "")),
            limit=int(args.get("limit", 12)),
        )
    if name == "amx_asset_search":
        if args.get("download"):
            if not args.get("out"):
                raise ValueError("'download' requires 'out' image path")
            return download_editor_asset(
                str(args["download"]),
                Path(args["out"]),
                resolution=str(args.get("res", "1k")),
            )
        return search_editor_assets(
            str(args.get("query", "")),
            kind=str(args.get("kind", "texture")),
            source=str(args.get("source", "all")),
            limit=int(args.get("limit", 12)),
        )
    if name == "amx_path_follow":
        return build_path_follow_xml(
            str(args["svg"]),
            width=int(args.get("width", 1080)),
            height=int(args.get("height", 1080)),
            samples=int(args.get("samples", 24)),
            z_value=float(args.get("z", 0.0)),
            auto_orient=bool(args.get("auto_orient", True)),
            angle_offset=float(args.get("angle_offset", 0.0)),
            margin_frac=float(args.get("margin", 0.12)),
            out_xml=Path(args["out"]) if args.get("out") else None,
        )
    if name == "amx_sfx_search":
        if args.get("download"):
            if not args.get("out"):
                raise ValueError("'download' requires 'out' path (.wav or .mp3)")
            return download_free_sfx(str(args["download"]), Path(args["out"]))
        return search_free_sfx(
            str(args.get("query", "")),
            source=str(args.get("source", "all")),
            limit=int(args.get("limit", 12)),
        )
    if name == "amx_pack_amproj":
        return pack_amproj(
            Path(args["scene"]), Path(args["out"]),
            media_dir=Path(args["media_dir"]) if args.get("media_dir") else None,
            otf_to_ttf=not bool(args.get("keep_otf", False)),
            target=str(args.get("target", "absentmotion")),
            drop_unsupported=bool(args.get("drop_unsupported", False)),
        )
    if name == "amx_export_am":
        if args.get("amproj"):
            res_am = pack_amproj(
                Path(args["scene"]),
                Path(args["amproj"]),
                media_dir=Path(args["media_dir"]) if args.get("media_dir") else None,
                otf_to_ttf=not bool(args.get("keep_otf", False)),
                target="alightmotion",
                drop_unsupported=bool(args.get("drop_unsupported", False)),
            )
            if args.get("out"):
                export_to_alight_motion(Path(args["scene"]), Path(args["out"]), drop_unsupported=bool(args.get("drop_unsupported", False)))
                res_am["xmlOutput"] = str(args["out"])
            return res_am
        if not args.get("out"):
            raise ValueError("Provide 'out' (.xml) and/or 'amproj' (.amproj)")
        return export_to_alight_motion(
            Path(args["scene"]),
            Path(args["out"]),
            drop_unsupported=bool(args.get("drop_unsupported", False)),
        )
    if name == "amx_font_convert":
        return convert_font_to_ttf(
            Path(args["font"]),
            out_ttf=Path(args["out"]) if args.get("out") else None,
            max_err=float(args.get("max_err", 1.0)),
        )
    if name == "amx_unpack_amproj":
        return unpack_amproj(Path(args["amproj"]), Path(args["out_dir"]))
    if name == "amx_group_layers":
        out_p = Path(args.get("out") or args["scene"])
        if args.get("ungroup_id") is not None:
            return ungroup_layer(Path(args["scene"]), out_p, int(args["ungroup_id"]))
        return group_layers(
            Path(args["scene"]), out_p,
            [int(i) for i in args.get("layer_ids", [])],
            mode=str(args.get("mode", "group")),
            label=str(args.get("label", "Group")),
        )
    if name == "amx_layer_ops":
        act = str(args["action"])
        out_p = Path(args.get("out") or args["scene"])
        sc_p = Path(args["scene"])
        if act == "list":
            return list_layers(sc_p)
        if act == "inspect":
            return inspect_layer(sc_p, int(args["id"]))
        if act == "add":
            return add_layer(
                sc_p, out_p, kind=str(args["kind"]), label=args.get("label"),
                start_ms=int(args.get("start_ms", 0)), end_ms=args.get("end_ms"),
                src=args.get("src"), text=args.get("text"),
                shape=str(args.get("shape", ".rect")), color=str(args.get("color", "#ffffffff")),
                font_path=args.get("font_path"), font_family=args.get("font_family"),
                font_size=float(args.get("font_size", 72.0)), blending=args.get("blending"),
                parent_id=args.get("parent_id"), three_d=bool(args.get("three_d", False)),
                layer_id=args.get("id"), insert_index=args.get("index"),
                gain=float(args.get("gain", 1.0)),
                fade_in_ms=int(args.get("fade_in_ms", 0)),
                fade_out_ms=int(args.get("fade_out_ms", 0)),
                keep_pitch=bool(args.get("keep_pitch", True)),
            )
        if act == "add-fx":
            raw_p = args.get("params") or {}
            p_map = {str(k): str(v) for k, v in raw_p.items()} if isinstance(raw_p, dict) else None
            return add_effect_to_layer(sc_p, out_p, int(args["id"]), str(args["effect"]), params=p_map)
        if act == "add-audio-fx":
            raw_p = args.get("params") or {}
            p_map = {str(k): str(v) for k, v in raw_p.items()} if isinstance(raw_p, dict) else None
            return add_audio_effect_to_layer(sc_p, out_p, int(args["id"]), str(args["effect"]), params=p_map)
        if act == "set":
            return set_layer_property(
                sc_p, out_p, int(args["id"]), str(args["prop"]), str(args["value"]),
                effect_id=args.get("effect"), prop_type=args.get("prop_type"),
            )
        if act == "set-kf":
            return set_layer_keyframe(
                sc_p, out_p, int(args["id"]), str(args["prop"]), float(args["t"]), str(args["value"]),
                easing=args.get("easing"), effect_id=args.get("effect"),
                prop_type=args.get("prop_type"), clear=bool(args.get("clear_kf", False)),
            )
        if act == "split":
            return split_layer(sc_p, out_p, int(args["id"]), int(args["at_ms"]))
        if act == "duplicate":
            return duplicate_layer(sc_p, out_p, int(args["id"]), offset_ms=int(args.get("offset_ms", 0)))
        if act == "copy-fx":
            return copy_effects(sc_p, out_p, int(args["id"]), [int(i) for i in args["to_ids"]], replace=bool(args.get("replace", False)))
        if act == "parent":
            ids = [int(i) for i in args.get("to_ids", [args["id"]])]
            return set_layer_parent(sc_p, out_p, ids, parent_id=args.get("parent_id"), clipping_mask=args.get("clipping_mask"))
        if act == "loop":
            return set_keyframe_loop(sc_p, out_p, int(args["id"]), str(args["prop"]), mode=str(args.get("loop_mode", "repeat")), pause_ms=float(args.get("pause_ms", 0.0)))
        if act == "motion":
            return apply_motion_preset(sc_p, out_p, int(args["id"]), str(args["preset"]), dur_frac=float(args.get("dur_frac", 0.35)), keyflow=str(args.get("keyflow", "silk")))
        if act == "flip":
            return flip_layer(sc_p, out_p, int(args["id"]), axis=str(args.get("axis", "h")))
        if act == "fit":
            return fit_layer_to_canvas(sc_p, out_p, int(args["id"]), mode=str(args.get("fit_mode", "fill")))
        if act == "crop":
            c = [float(v) for v in args["crop"]]
            return crop_layer(sc_p, out_p, int(args["id"]), (c[0], c[1], c[2], c[3]))
        if act == "trim":
            return trim_layer_time(sc_p, out_p, int(args["id"]), start_ms=args.get("start_ms"), end_ms=args.get("end_ms"))
        if act == "copy-style":
            return copy_layer_style(sc_p, out_p, int(args["id"]), [int(i) for i in args["to_ids"]])
        if act == "reorder":
            return reorder_layer(sc_p, out_p, int(args["id"]), str(args["pos"]))
        if act in ("flags", "delete"):
            return update_layer_flags(
                sc_p, out_p, int(args["id"]),
                three_d=args.get("three_d"), hidden=args.get("hidden"),
                delete=(act == "delete"), reset_transform=bool(args.get("reset_transform", False)),
            )
        if act == "auto-orient":
            return auto_orient_to_path(sc_p, out_p, int(args["id"]), angle_offset=float(args.get("angle_offset", 0.0)), samples=int(args.get("samples", 24)))
        if act == "parent-weight":
            return parent_helper_weights(
                sc_p, out_p, int(args["id"]), int(args["parent_id"]),
                pos_weight=float(args.get("pos_weight", 1.0)), rot_weight=float(args.get("rot_weight", 1.0)),
                scale_weight=float(args.get("scale_weight", 1.0)), delay_sec=float(args.get("delay_sec", 0.0)),
            )
        raise ValueError(f"Unknown layer action: {act}")
    if name == "amx_view_xml":
        return view_scene_xml(
            Path(args["scene"]),
            at_sec=float(args["at_sec"]) if args.get("at_sec") is not None else None,
            from_sec=float(args["from_sec"]) if args.get("from_sec") is not None else None,
            to_sec=float(args["to_sec"]) if args.get("to_sec") is not None else None,
            find=args.get("find"),
            tag=args.get("tag"),
            effect=args.get("effect"),
            ids=[int(x) for x in args["ids"]] if args.get("ids") else None,
            tree_mode=bool(args.get("tree", False)),
            include_xml=bool(args.get("include_xml", False)),
            limit=int(args.get("limit", 80)),
        )
    if name == "amx_batch_layer_ops":
        from .scene_ops import get_batch_schema
        if args.get("list_actions"):
            return get_batch_schema()
        if args.get("schema_action"):
            return get_batch_schema(str(args["schema_action"]))
        sc_cur = Path(args["scene"])
        out_final = Path(args.get("out") or sc_cur)
        ops = args.get("ops") or []
        return apply_batch_ops(
            sc_cur,
            out_final,
            ops,
            dry_run=bool(args.get("dry_run", False)),
            init=bool(args.get("init", False)),
            validate=bool(args.get("validate", False)),
            media_dir=Path(args["media_dir"]) if args.get("media_dir") else None,
        )
    if name == "amx_element":
        act = str(args["action"])
        if act == "list":
            return {"elements": list_elements()}
        if act == "save":
            return save_element(Path(args["scene"]), int(args["id"]), str(args["name"]))
        if act == "insert":
            return insert_element(Path(args["scene"]), Path(args.get("out") or args["scene"]), str(args["name"]), start_ms=int(args.get("start_ms", 0)))
        if act == "delete":
            return delete_element(str(args["name"]))
        raise ValueError(f"Unknown element action: {act}")
    if name == "amx_cache":
        cdir = Path(args["cache_dir"]) if args.get("cache_dir") else None
        return cache_clear(cdir) if args.get("action") == "clear" else cache_status(cdir)
    if name == "amx_morph_shapes":
        return build_shape_morph_xml(
            args["shape_a"], args["shape_b"],
            dur_sec=float(args.get("dur", 2.0)), width=int(args.get("width", 1080)),
            height=int(args.get("height", 1080)), radius=float(args.get("radius", 240.0)),
            knots=int(args.get("knots", 16)), keyflow=str(args.get("keyflow", "silk")),
            fill_color=str(args.get("color", "#ffe8c58a")), layer_id=int(args.get("layer_id", 620)),
            pingpong=bool(args.get("pingpong", False)),
            out_xml=Path(args["out"]) if args.get("out") else None,
        )
    if name == "amx_sfx_sync":
        return sync_scene_sfx(
            Path(args["scene"]),
            out_path=Path(args["out"]) if args.get("out") else None,
            media_dir=Path(args["media_dir"]) if args.get("media_dir") else None,
            sfx_file=Path(args["sfx_file"]) if args.get("sfx_file") else None,
            audio_path=Path(args["audio"]) if args.get("audio") else None,
            style=str(args.get("style", "auto")),
            gain=float(args.get("gain", 0.22)),
            max_hits=int(args.get("max_hits", 4)),
            min_gap_ms=int(args.get("min_gap_ms", 1200)),
            timestamps_ms=[int(x) for x in args["timestamps_ms"]] if args.get("timestamps_ms") else None,
        )
    if name == "amx_vector_gen":
        res_v = generate_vector_svg(
            kind=str(args.get("kind", "waveform")),
            out_svg=Path(args["out"]),
            width=int(args.get("width", 1080)),
            height=int(args.get("height", 240)),
            color=str(args.get("color", "#ffffffff")),
            stroke_width=float(args.get("stroke_width", 2.0)),
            audio_path=Path(args["audio"]) if args.get("audio") else None,
            bars=int(args.get("bars", 48)),
            waveform_style=str(args.get("waveform_style", "mirror")),
            margin_pct=float(args.get("margin_pct", 0.07)),
        )
        return {k: v for k, v in res_v.items() if k != "svg"}
    if name == "amx_import_kf":
        in_p = Path(args["input"])
        out_p = Path(args["out"]) if args.get("out") else in_p.with_suffix(".xml")
        return import_kf_project(
            kf_path=in_p,
            out_xml=out_p,
            media_dir=Path(args["media_dir"]) if args.get("media_dir") else None,
            amproj_out=Path(args["amproj"]) if args.get("amproj") else None,
            target=str(args.get("target", "absentmotion")),
            drop_unsupported=bool(args.get("drop_unsupported", False)),
            bloom=bool(args.get("bloom", False)),
            bloom_intensity=float(args.get("bloom_intensity", 1.0)),
        )
    if name == "amx_export_kf":
        in_s = Path(args["scene"])
        out_k = Path(args["out"]) if args.get("out") else in_s.with_suffix(".kf")
        return export_kf_project(
            scene_or_pkg=in_s,
            out_kf=out_k,
            media_dir=Path(args["media_dir"]) if args.get("media_dir") else None,
        )
    raise ValueError(f"Unknown tool: {name}")


def _sanitize_schema_node(node: Any) -> Any:
    """Ensure every JSON schema node complies with strict LLM API rules (Gemini/OpenAI/Anthropic):
    no empty strings in enum, no enum on non-string types, no default outside enum.
    """
    if isinstance(node, list):
        return [_sanitize_schema_node(x) for x in node]
    if not isinstance(node, dict):
        return node
    out: Dict[str, Any] = {}
    for k, v in node.items():
        out[k] = _sanitize_schema_node(v)
    if "enum" in out:
        ev = out["enum"]
        t = out.get("type")
        if t != "string" or not isinstance(ev, list):
            out.pop("enum", None)
        else:
            cleaned = [x for x in ev if isinstance(x, str) and x != ""]
            if cleaned:
                out["enum"] = cleaned
                if "default" in out and out["default"] not in cleaned:
                    out.pop("default", None)
            else:
                out.pop("enum", None)
    return out


def get_sanitized_tools() -> List[Dict[str, Any]]:
    """Return all MCP tool declarations sanitized for Gemini/Vertex/OpenAI/Anthropic FunctionDeclaration APIs."""
    return [
        {
            "name": t["name"],
            "description": t.get("description", ""),
            "inputSchema": _sanitize_schema_node(t.get("inputSchema", {"type": "object", "properties": {}})),
        }
        for t in TOOLS
    ]


def _send(obj: Dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def run_stdio_server() -> int:
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if method == "notifications/initialized":
            continue
        if method == "initialize":
            _send(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "absentcli", "version": __version__},
                    },
                }
            )
        elif method == "tools/list":
            _send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": get_sanitized_tools()}})
        elif method == "tools/call":
            tname = params.get("name", "")
            targs = params.get("arguments") or {}
            try:
                out = _call_tool(tname, targs)
                img_path_str = None
                if isinstance(out, dict) and "_mcpImagePath" in out:
                    img_path_str = out.pop("_mcpImagePath")
                content: List[Dict[str, Any]] = [
                    {"type": "text", "text": json.dumps(out, indent=2, ensure_ascii=False)}
                ]
                if img_path_str:
                    ip = Path(img_path_str)
                    if ip.is_file():
                        b64 = base64.b64encode(ip.read_bytes()).decode("ascii")
                        content.append({"type": "image", "data": b64, "mimeType": "image/png"})
                _send({"jsonrpc": "2.0", "id": req_id, "result": {"content": content}})
            except Exception as exc:
                _send(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "isError": True,
                            "content": [{"type": "text", "text": f"{exc}\n{traceback.format_exc(limit=3)}"}],
                        },
                    }
                )
        elif req_id is not None:
            _send({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})
    return 0
