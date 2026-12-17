# Complete `absentcli` CLI (65 Commands) and MCP (65 Tools) Reference

Global binary: `amx` (Linux/macOS `/usr/local/bin/amx`, Windows `amx.cmd` / `python -m amx_cli`).
Start the stdio MCP server with `amx mcp`.

## 1. Project Lifecycle, Packaging, and Validation

| CLI command | MCP tool | Function and key flags |
| :--- | :--- | :--- |
| `amx create <dir_or_xml>` | `amx_create_project` | Create `<dir>/scene.xml` + `assets/` or standalone `.xml`. Flags: `--title`, `--res`, `--width`, `--height`, `--fps`, `--dur`, `--bg`, `--camera3d`, `--no-null-rig`, `--audio`, `--media` (repeatable), `--media-dir` (natural-order auto-import of images/videos/audio), `--text`, `--beats-json`. |
| `amx scene-init <out.xml>` | `amx_scene_init` | Generate minimal XML scaffold with optional `--empty` (0 default layers), `--camera3d`, `--no-null-rig`, `--beats-json`. |
| `amx validate <scene.xml>` | `amx_validate_xml` | Check XML syntax, canvas dimensions, aspect ratio (`--aspect`), media file existence (`--media-dir`), effect IDs, and strict built-in effect parameter names against `effects_db`. |
| `amx audit <scene.xml>` | `amx_audit_scene` | Full-timeline X/Y/Z coordinate, parent-chain, safe-zone, text-overlap, WCAG contrast, easing/quality, **design & anti-slop linter** (`METRONOME_PACING`, `CLONE_TRANSITIONS`, `CLONE_TEXT_REVEALS`, `FONT_SPRAWL`, `SHADER_SOUP`, `NON_CONCENTRIC_RADIUS`, `ARABIC_TRACKING_BROKEN`, `FAKE_NONLATIN_ITALIC`, real `.ttf`/`.otf` `cmap` `MISSING_FONT_GLYPHS`), **motion kinematics** (exact `cubicBezier` velocity in `diag/s` & `px/s`, `HARD_STOP`, `VELOCITY_MISMATCH_AT_CUT`, `REPETITIVE_MOTION`, `CUT_OFF_BEAT`, `TRANSITION_SLOW_FOR_TEMPO`, `STATIC_DURING_HIGH_ENERGY`, `BUSY_DURING_CALM`, `DROP_WITHOUT_HIT`, ASCII motion/audio/cut sparklines), and optional `--visual` pixel QA auditor. Flags: `--platform auto\|general\|tiktok\|reels`, `--step-ms 250`, `--audio <file>`, `--beats-json <file>`, `--no-motion`, `--no-audio`, `--visual`, `--guides`, `--max-frames 16`, `--strict`. |
| `amx migrate <scene.xml> -o <out.xml>` | `amx_migrate_xml` | Translate legacy Alight Motion `com.alightcreative.*` XML to native `absent.*` XML (330 mappings). |
| `amx export-am <scene.xml>` | `amx_export_am` | Reverse-translate native `absent.*` XML to **Alight Motion Official** XML (`com.alightcreative.*`, 197 direct reverse-mapped effects + 45 automatic Official-AM fallback lowerings so `lightsweep`, `liquidglass`, `huesaturation`, `particles`, `crop`, etc. never break in Official AM) and/or Official AM `.amproj` (`manifest.txt` + SHA-1 media + TTF). Flags: `-o <out.xml>`, `--amproj <out.amproj>`, `--media-dir`, `--drop-unsupported`, `--keep-otf`. |
| `amx import-kf <input.kf>` | `amx_import_kf` | Import a **Keyflow Android (`.kf`)** archive into AbsentMotion `.xml` (extracting bundled `fonts/` & `media/`, 3D camera/null rigs, 3D per-character staggered `textAnimators` with word-space gradients, Alpha Track Mattes, Adjustment layers, 150+ mapped effects, and optional `--bloom` / `--bloom-intensity` Optical Deep Glow post-pass) plus optional `--amproj <out.amproj> --target absentmotion\|alightmotion`. |
| `amx export-kf <scene.xml\|in.amproj>` | `amx_export_kf` | Export an AbsentMotion or Official Alight Motion `.xml` / `.amproj` into a portable **Keyflow Android (`.kf`)** ZIP archive (`manifest.json` + `project.json` + `fonts/` + `media/` + `thumbnail.jpg`). |
| `amx decompile <source>` | `amx_decompile_xml` | Extract Motion DNA (beat grid, mirrored Keyflow curves, keyframed effect recipes, layer counts) from `.xml`, `.amproj`, or `.kf`. Flags: `--save-xml`, `--target-fps`, `--out`, `--json`. |
| `amx pack-project <scene.xml> -o <out.amproj>` | `amx_pack_amproj` | Bundle scene + media + fonts into `.amproj` (`--target absentmotion` default `absentmotion-package`, or `--target alightmotion` Official AM; auto-converts `.otf` to `.ttf` unless `--keep-otf`). Flags: `--media-dir`, `--target`, `--drop-unsupported`, `--keep-otf`. |
| `amx unpack-project <in.amproj> -o <dir>` | `amx_unpack_amproj` | Extract `.amproj` into `<dir>/scene.xml` + `<dir>/assets/` with normalized relative paths. |
| `amx pack-load <pack.abmfx> -o <out.txt>` | `amx_pack_load` | Compile a community `.abmfx` effect pack into an `--extra-effects` runtime bundle. |

## 2. Layer, Group, Morph, and Element Editing

| CLI command | MCP tool | Function and key flags |
| :--- | :--- | :--- |
| `amx view <scene.xml>` | `amx_view_xml` | Fast, token-efficient filtered XML reader for large scenes: inspect layers by active timestamp (`--at`), range (`--from`/`--to`), text/label/media search (`--find`), `--tag`, `--effect`, multiple `--ids`, or parent-child + `<embedScene>` hierarchy with ASCII timeline bars (`--tree`, `--xml`, `--limit`, `--json`). |
| `amx layer <action> <scene.xml>` | `amx_layer_ops` | 23 actions: `list`, `inspect`, `add`, `add-fx`, `add-audio-fx`, `set`, `set-kf`, `split`, `duplicate`, `copy-fx`, `copy-style`, `parent`, `parent-weight`, `auto-orient`, `loop`, `motion`, `flip`, `fit`, `crop`, `trim`, `reorder`, `flags`, `delete`. |
| `amx batch [scene.xml] [ops.json\|-]` | `amx_batch_layer_ops` | Execute many declarative scene/layer/group/svg/morph/caption/rig/link/speedramp/keyflow/sfx XML operations in memory with 1 atomic write. Flags: `--init`, `--dry-run`, `--validate` (+ `--media-dir`), `--list-actions`, `--schema [ACTION]`. Supports all 43 actions (`clear`, `set-scene`, `add-bookmarks`, all 23 layer ops + `add-3d-text` Keyflow-style 3D per-character staggered glossy typography + `add-svg`/`add-path` with multi-`contours` & `fill_rule` + `add-morph` + `speedramp` + `link`/`unlink` + `remove-fx`/`fx-flags`/`remove-audio-fx` + `auto-sfx` + `effect_index` + `set-material` + `group_id` nested insertion + `style` + `group`/`ungroup` + `set-kfs` + `dual-phase` + `add-captions` + `add-rig` with `choreography`; strict effect param validation; `save_as` + dotted rig/char sub-IDs + `$prev`). |
| `amx group <scene.xml>` | `amx_group_layers` | Wrap `--ids 1,2,3` into an `<embedScene>` (plain, `--mask`, or `--exclude`), or `--ungroup <id>`. |
| `amx morph <shape_a> <shape_b>` | `amx_morph_shapes` | Generate `<knot>` keyframed vector morph XML between 10 built-in shapes (`--dur`, `--knots`, `--keyflow`, `--pingpong`). |
| `amx element <action>` | `amx_element` | Actions: `list`, `save`, `insert`, `delete` reusable XML layer/group templates. |
| `amx import-svg <file.svg>` | `amx_import_svg` | Convert an `.svg` file into native `<shape s=".path">` XML layers. |
| `amx vector-gen -o <out.svg>` | `amx_vector_gen` | Generate real audio-RMS `waveform` SVGs (`--audio`, `--bars`, `--waveform-style mirror\|bars\|line`) or precision canvas-sized editorial SVGs (`--kind editorial_grid\|film_frame\|crop_marks`, `--width`, `--height`, `--color`, `--stroke-width`) ready for `add-svg`. |
| `amx img-to-svg <image> -o <out.svg>` | `amx_img_to_svg` | Local high-precision raster-to-SVG tracer powered by Rust `vtracer` (`--preset ultra\|clean\|poster\|photo\|binary\|pixel`, `--max-colors`, `--upscale`, `--adaptive`, plus `--to-xml` for direct AbsentMotion XML output). |
| `amx svg-search <query>` | `amx_svg_search` | Search and download 250,000+ free brand/app/UI vector SVGs (`svgl.app` + Iconify, zero API key). Flags: `--source all\|svgl\|iconify`, `--prefix fluent\|lucide\|tabler\|mdi\|logos\|simple-icons`, `--download <id> -o out.svg`, `--color "#1DB954"`, `--to-xml out.xml`. |
| `amx asset-search <query>` | `amx_asset_search` | Search and download editor-grade CC0 PBR textures & HDRIs (ambientCG, Poly Haven) and curated SFW wallpapers (Wallhaven), zero API key. Flags: `--kind texture\|hdri\|wallpaper\|all`, `--source all\|ambientcg\|polyhaven\|wallhaven`, `--limit 12`, `--download <id> -o out.jpg`, `--res 1k\|2k\|4k`. |

## 3. Rendering, Visual QA, and Render Cache

| CLI command | MCP tool | Function and key flags |
| :--- | :--- | :--- |
| `amx render <scene.xml> -o <out>` | `amx_render_video` | Full headless Skia render + FFmpeg encode + automatic XML `<audio>` mixing. |
| `amx still <scene.xml> --time <s> -o <out.png>` | `amx_render_still` | Render one PNG frame at timestamp `s` (optional `--guides center\|thirds\|tiktok\|reels`). MCP supports `return_image: true` for inline base64 vision inspection. |
| `amx sheet <scene.xml> -o <out.png>` | `amx_render_sheet` | Render a Vision-optimal timestamped contact sheet (auto-bounded `<= 2048px` outer dimension, `--max-tiles 12` default with readable tile floor `>= 320..440px` so LLM Vision never crushes detail; `--split-pages` for multi-page sheets; query `0.5-0.6s` windows at `--fps 18..24` to inspect fast transitions missed by 1-FPS `.mp4` samplers). MCP supports `return_image: true`. |
| `amx compare <ref_or_before> <scene.xml> -o <out>` | `amx_compare_ref` | Compare either a reference `.mp4` (`REF` vs `OUT`) or a previous `.xml`/`.amproj` revision (`BEFORE` vs `AFTER`). Outputs a PNG sheet with per-frame pixel delta `%` (optional `--times`, auto-samples 5 timestamps when omitted) or a side-by-side `.mp4` motion preview (`-o diff.mp4 --from 0 --to 4`). MCP supports `return_image: true`. |
| `amx cache <status\|clear>` | `amx_cache` | Inspect cache hits/disk usage or wipe cached frames (`--cache-dir`). |

### Render Formats, Profiles, and Resolution Presets (`amx render`)

- **Formats (`--format`, 17 total):**
  - Video: `mp4`, `h264`, `hevc`, `h265`, `av1`, `mkv`, `webm`, `vp9`, `prores` (422 or 4444 with `--alpha`), `gif`, `png-seq`
  - Audio-only: `wav16`, `wav24`, `flac`, `mp3`, `m4a`, `ogg`
- **Delivery Profiles (`--profile`, 7 total):**
  `tiktok`, `reels`, `square`, `youtube-1080`, `youtube-4k`, `web-alpha` (VP9 RGBA), `ae-alpha` (ProRes 4444 RGBA).
- **Resolution Presets (`--res`, 15 on `create` / 13 on `render`):**
  `720p` (1280x720), `1080p` (1920x1080), `1440p` (2560x1440), `4k` (3840x2160), `square-720` (720x720), `square` / `square-1080` (1080x1080), `square-1440` (1440x1440), `vertical` / `tiktok` / `reels` / `shorts` (1080x1920), `vertical-4k` (2160x3840), `4:3` (1440x1080), `4:5` (1080x1350).
- **Quality & Control Flags:**
  `--fps`, `--width`, `--height`, `--bitrate`, `--maxrate`, `--bufsize`, `--crf` (default 17), `--preset` (default `medium`), `--alpha`, `--shutter-samples` (true temporal motion blur supersampling), `--from`, `--to`, `--workers N`, `--audio`, `--no-xml-audio`, `--audio-bitrate`, `--audio-rate` (`44100|48000`), `--audio-channels` (`1|2`), `--loudnorm`, `--media-dir`, `--extra-effects`, `--fast-blur`, `--no-cache`, `--cache-dir`, `--no-migrate`.

### Smart Render Cache Mechanics

Every frame is hashed from its exact scene state, active layers, media mtimes/sizes, target resolution, and blur flags, then written atomically as a validated PNG (`_atomic_store_frame`).
- Preview frames rendered by `still`, `sheet`, and `compare` populate the same cache used by `amx render`.
- Partial renders (`--from`/`--to`) populate the cache for full renders. On low-vCPU machines, render long heavy timelines in two `--from`/`--to` halves, then run the full `amx render` at ~100% cache hit.
- Rendering a different resolution (such as 720p then 1080p) uses distinct cache keys and never corrupts prior cached frames.
- On clean interruption (`SIGINT`/`SIGTERM`), completed worker frames are salvaged into the cache automatically.

## 4. Motion, Keyflow, Audio, and Tracking Generators

| CLI command | MCP tool | Function |
| :--- | :--- | :--- |
| `amx keyflow <preset>` | `amx_keyflow_mirror`, `amx_dual_phase_xml` | 48 built-in 2D velocity, 3D camera/flip, and Easings.net curves (plus 3 native 3D spring/bounce curves), custom 180-degree mirror (`--mirror x1 y1 x2 y2`), 3-keyframe dual-phase XML (`--dual-phase`), and After Effects Flow JSON export (`--ae-json`). |
| `amx speedramp` | `amx_speedramp_xml` | Generate `<frame>` speed-ramp XML from normalized `t:speed` keys. |
| `amx rig` | `amx_build_rig` | Generate `camera3d` (4 multi-shot `--choreography` archetypes `orbit_thirds\|whip_relay\|editorial_drift\|dutch_pendulum`, 17 single `--move` presets, `--sequence`, `<tilt>` pitch/yaw, animated `<fov>`, `--rack-focus`, `<fog>`, `--shake none\|subtle\|impact\|handheld`) or `velocity` multi-null rig XML. |
| `amx beat-link` | `amx_beat_link_xml` | Generate beat-triggered attack/decay keyframes. |
| `amx path-follow <svg_or_d>` | `amx_path_follow` | Sample an `.svg` file or raw SVG path `d` string along uniform arc-length into AbsentMotion `<location>` + optional auto-oriented `<rotation>` keyframes XML (`--samples`, `--width`, `--height`, `--z`, `--no-orient`, `--angle-offset`, `--margin`, `-o`). |
| `amx beats <media>` | `amx_detect_beats` | Detect beat timestamps (ms + 30/60fps frames), BPM, RMS energy curve, drop hit timestamps (`dropsMs`), and musical sections (`intro`, `build`, `drop`, `calm`, `outro`). |
| `amx palette <media>` | `amx_palette` | Extract harmonious `#AARRGGBB` dominant colors, AbsentMotion CC/typography roles (`background`, `surface`, `primaryAccent`, `secondaryAccent`, `shadowColor`, `splitTone`, `fourColor`), and WCAG contrast checks (`--check-contrast "#fg,#bg"`). |
| `amx lyrics <src>` | `amx_sync_lyrics` | Parse `.lrc`, `.srt`, or Whisper JSON into ms/frame lyric cues. |
| `amx transcribe <media>` | `amx_transcribe_audio` | Speech-to-text captions via `faster-whisper` (`--model`, `--lang`, `--auto-install`). |
| `amx track <source>` | `amx_track_motion` | 1P, 2P, 4P planar, and AI face tracking + `--lock-on` stabilization. |
| `amx audio-fx <in> -o <out>` | `amx_audio_fx` | Standalone FFmpeg audio DSP (EQ, low/highpass, speed, pitch, reverb, echo, vibrato, compressor, gate, denoise, loudnorm). |
| `amx audio-mix <scene.xml> -o <out.wav>` | `amx_mix_xml_audio` | Render/mix all `<audio>` layers from XML into a single WAV (`--from`, `--to`, `--extra-audio`, `--loudnorm`). |
| `amx sfx-search <query>` | `amx_sfx_search` | Search and download free online Sound Effects from Mixkit (whoosh, riser, impact, click, pop, glitch, transitions) and BBC Sound Effects (33,000+ studio foley), zero API key. Flags: `--source all\|mixkit\|bbc`, `--limit 12`, `--download <id> -o out.wav\|out.mp3` (auto-converts `.wav` to 48kHz stereo PCM). |
| `amx sfx-sync <scene.xml>` | `amx_sfx_sync` | Auto-place restrained transition `<audio>` SFX layers (`--style auto\|whoosh\|sub_hit\|shutter_tick` offline studio synth or `--sfx-file`) onto the top 1-4 focal cuts/drops (`--gain 0.22`, `--max-hits 4`, `--min-gap-ms 1200`). Also available inside `amx batch` as `{"action": "auto-sfx"}`. |

## 5. Media & AI Pre-Processing Tools

| CLI command | MCP tool | Function |
| :--- | :--- | :--- |
| `amx probe <media>` | `amx_probe_media` | Inspect width, height, aspect, FPS, duration, codec, alpha, audio sample rate, channels, size. |
| `amx prep-video <mp4> --media-dir <dir>` | `amx_prep_video` | Decode video into `<dir>/<stem>_frames/` PNG sequence for exact `fillVideo` rendering. |
| `amx smooth <mp4> -o <out.mp4>` | `amx_smooth_slowmo` | Optical-flow slow-motion interpolation (`minterpolate`). |
| `amx cutout <img_or_vid> -o <out>` | `amx_cutout` | Background removal to transparent PNG or RGBA sequence (`--mode ai|chroma|luma`, `--ai-model`, `--auto-install`). |
| `amx inpaint <media> -o <out>` | `amx_inpaint` | Object/watermark removal via OpenCV Telea/NS inpainting (`--mask` or `--rect`). |
| `amx split-layers <image> -o <dir>` | `amx_split_layers` | Split one photo into `foreground.png` (transparent cutout) + `background.png` (inpainted clean plate) + parallax XML. |
| `amx enhance <media> -o <out>` | `amx_enhance` | Upscale, sharpen, contrast-adjust, and denoise images or videos. |
| `amx reverse <video> -o <out>` | `amx_reverse` | Reverse video (and optional audio) playback. |
| `amx compress <video> -o <out>` | `amx_compress` | Target file size (`--target-mb`), bitrate, CRF, max height, or codec compression. |
| `amx trim <media> -o <out>` | `amx_trim` | Stream-copy or frame-accurate (`--accurate`) trim. |
| `amx extract-audio <media> -o <out>` | `amx_extract_audio` | Extract audio as `wav16`, `wav24`, `flac`, `mp3`, `m4a`, or `ogg`. |
| `amx merge <v1> <v2> ... -o <out>` | `amx_merge` | Concatenate clips sequentially (`--reencode` if codecs differ). |
| `amx convert-img <in> -o <out>` | `amx_convert_image` | Convert/resize images (PNG, JPG, WebP, BMP, TIFF, ICO). |

## 6. Catalog Inspection, Fonts, and Maintenance

| CLI command | MCP tool | Function |
| :--- | :--- | :--- |
| `amx effects` | `amx_effects_search`, `amx_effect_info` | Search all 251 effects (`--search`, `--category`, `--limit`, `--json`) or inspect parameter details. |
| `amx shapes` | `amx_shapes_search` | Search all 67 built-in shapes (`--search`, `--info`, `--json`). |
| `amx packs` | `amx_packs_search` | Search community/official effect packs (`effect-packs.json`). |
| `amx schema <topic>` | `amx_schema` | Print exact XML reference for any of the 14 engine topics. |
| `amx fonts` | `amx_fonts_list`, `amx_fetch_font` | List 75 built-in fonts (`--builtin`), search system fonts (`--search`), search ~1,960 free online Google Fonts (`--online --search <kw> --category serif\|sans-serif\|display\|handwriting\|monospace --limit N`), or download `.ttf` (`--fetch`, auto-converting `.otf` to `.ttf`). |
| `amx font-convert <in.otf>` | `amx_font_convert` | Convert CFF `.otf` or `.woff` fonts into universal TrueType `.ttf` (`fontTools` `cu2qu`). Flags: `-o <out.ttf>`, `--max-err 1.0`. |
| `amx setup` | `amx_setup_check` | Audit toolchain, native `amx_render` binary, Python AI packages, disk space, or install missing deps (`--core`, `--build-tools`, `--ai`). |
| `amx update` | *(CLI only)* | Pull latest upstream AbsentMotion changes and incrementally rebuild `amx_render` (`--no-build` skips compile). |
| `amx install-plugin` | *(CLI only)* | Install or `--uninstall` the `absentcli` plugin, always-on `AGENTS.md` routing rules, skills, XML guard hook, and `amx mcp` server across AI coding CLIs (`--target auto\|all\|antigravity,claude,codex,gemini,cursor,opencode,windsurf`, `--all`, `--workspace <dir>`). |
| `amx mcp` | *(server entrypoint)* | Run the 65-tool stdio MCP server. |
