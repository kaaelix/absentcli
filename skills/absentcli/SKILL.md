---
name: absentcli
description: >-
  Complete operational manual for absentcli, the headless AbsentMotion (C++20 + Skia)
  motion graphics CLI and 65-tool MCP server. Use whenever creating, editing,
  migrating, decompiling, validating, packaging (.amproj / .kf), or rendering
  AbsentMotion, Alight Motion, or Keyflow (.kf) scenes, writing Keyflow curves,
  building camera/null rigs, or applying AbsentMotion effects.
---

# `absentcli` Technical Manual

`absentcli` wraps AbsentMotion's C++20 + Skia rendering engine (`amx_render`) with 65 CLI commands and 65 MCP tools. Every render runs natively headless without a browser.

Read the specialized reference files before writing complex XML or choosing parameters:

- [Creative Direction, Anti-Slop Diagnostics, and Multilingual Typography](./references/creative-direction-and-anti-slop.md)
- [Verified Effects Catalog (all 251 `absent.*` effects)](./references/effects-catalog.md)
- [Keyflow, Easing, Rigs, and Motion](./references/keyflow-and-motion.md)
- [Motion Transitions Playbook](./references/motion-transitions.md)
- [Text Effects, Kinetic Typography, and Styling](./references/text-effects-and-typography.md)
- [Groups, Masks, Clipping Masks, Precomps, and Retiming](./references/groups-masks-and-precomps.md)
- [Color Correction (CC), Adjustment Layers, and Creative Direction](./references/cc-and-creative-craft.md)
- [Pro Editor Patterns and Study Recipes](./references/pro-edit-patterns.md)
- [3D Scenes, Cameras, Lights, Models, and 3D Effects](./references/3d-camera-and-models.md)
- [XML Schema, Layers, Styles, Shapes, and Audio](./references/xml-schema-and-layers.md)
- [Complete CLI (65 Commands) and MCP (65 Tools) Reference](./references/cli-and-mcp-reference.md)
- [Study Example XML 1: Velocity Edit + 3-Layer CC + Exclude Shutter](./examples/velocity_edit_study.xml)
- [Study Example XML 2: Chained 3D Camera + Multi-Null Z-Dolly + Kinetic Typography](./examples/camera3d_kinetic_study.xml)

## 1. Collaborative Discovery, Creative Direction Brief, and Step-by-Step User Audit (Mandatory)

Follow this human-in-the-loop workflow on every new edit or redesign unless the user explicitly tells you to skip directly to a finished render (full rules in [creative-direction-and-anti-slop.md](./references/creative-direction-and-anti-slop.md)):

0. **Revision Triage on Existing Scenes:**
   When given an existing `.xml` or `.amproj` to improve, inspect it first (`amx view --tree`, `amx audit`) and classify the scope before editing:
   - **Full Rebuild:** Broken pacing, broken coordinates, repetitive mechanical cuts, or clashing palette/fonts across the piece.
   - **Targeted Polish:** Working pacing, rig, and mood with isolated defects. Fix only the flawed layers and preserve working curves and layout.
   - **Already Solid:** Clean audit, strong beat sync, and clear hierarchy. Say so plainly and suggest at most 2-3 optional micro-tweaks instead of churning good work.

1. **Deep Brainstorming and the 5-Line Motion Direction Brief:**
   Do not jump straight into generating a full `scene.xml` from a broad or open prompt. Run focused discovery rounds (3-5 sharp questions per round, drilling down to root creative decisions) until you can lock the **5-Line Motion Direction Brief**:
   - **Piece:** Format, aspect ratio, FPS, duration, and audio anchor in one plain sentence.
   - **Tone:** 2-3 concrete, physical adjectives (ban empty filler words like `clean`, `modern`, `cinematic`, `aesthetic`, `smooth`, `sleek`, `minimal`, `premium`).
   - **Visual World:** Materials, lighting, and a 4-6 color `#AARRGGBB` ramp from `amx palette` (with 1 focal accent kept under 10% of screen area).
   - **Focal Moments (1-2 Max):** Exact `dropsMs` or chorus peaks where camera depth and optical energy climax, keeping surrounding intro/verse holds calm.
   - **Signature Motif (Pick 1):** One recurring editorial detail unique to this piece instead of five scattered gimmicks.
   Keep the dialogue going from initial concept through every review stage until final delivery is approved.

2. **Uncertainty Gate (Do Not Guess Into Generic Output):**
   If key creative or technical choices remain unclear (style, font, palette, transition feel, framing, or timing) and pushing forward would force assumptions that produce generic, templated output, **stop and state your doubt plainly**. Tell the user exactly which decisions are missing, why guessing risks weak output, and offer 2-3 concrete options to unblock the next step.

3. **User Override ("Just Proceed / Finish It"):**
   If the user explicitly instructs you to continue without more questions (for example, *"just finish it"*, *"your call"*, *"go straight to the end"*), stop asking immediately. Lock a concrete 5-Line Motion Direction Brief grounded in `amx beats` and `amx palette`, briefly state the locked direction, and execute cleanly to completion.

4. **Two-Pass Storyboard and Anti-Default Self-Critique (Before `amx batch`):**
   - **Pass 1:** Draft a beat-mapped section plan (`[start-end ms] | move | focal layer | energy 1-5`) and an ASCII composition wireframe of the hero frame showing safe zones, alignment axis, and negative space for typography.
   - **Pass 2:** Test Pass 1 against your own first-impulse AI reflexes (including second-gen cliches like gratuitous `REC` HUD overlays on non-tech edits, coloring one random word per lyric line, or repeating identical `fade + slide-up` and `zoom + flash` on every beat). Revise at least 1-2 predictable defaults before building JSON ops.

5. **One-by-One Review and Fast 3-5s Low-Res Draft Audits:**
   Never build an entire 20-30s timeline in the dark and hand over a single final MP4. Present outputs one milestone at a time so the user can audit and steer each part:
   - **Stage A (Styleframe / Lookdev at Native Sharpness):** Render 1-2 full-resolution key frames (`amx still` at `1080p` or `720p` with `--guides`) to inspect typography, borders, composition, palette, and CC at 1:1 Vision tiling resolution before animating the full timeline.
   - **Stage B (Tight 20-FPS Vision Contact Strips + Fast 3-5s Audio Proxy Drafts):**
     - **For your own AI Vision eyes:** LLM `.mp4` readers sample at **1 FPS** by default and miss 150-300ms transitions! Always inspect each key transition using a tight `0.5-0.6s` PNG strip at `18-24 FPS` (`amx sheet --from 2.0 --to 2.55 --fps 20 -o cut1_strip.png`), which renders `<= 12` crisp tiles inside a `<= 2048px` Vision-optimal PNG with zero downscale blur. When subagents are available, pass the rendered PNGs (without the XML) to a **code-blind visual critic subagent** so it judges real pixels without code confirmation bias.
     - **For the human user's review:** Also render a fast low-resolution proxy MP4 (`480p`/`540p`, `24-30fps`, `--fast-blur`, `--crf 28`, `--preset ultrafast`, keeping audio enabled) so the user can hear beat/SFX sync and feel motion in real time:
     ```bash
     # Fast 3-5s proxy draft with audio (match aspect: 540x540 1:1, 480x854 9:16, 854x480 16:9, 640x480 4:3)
     amx render scene.xml --from 0 --to 4.5 --width 540 --height 540 --fps 24 \
       --fast-blur --crf 28 --preset ultrafast --workers 2 --media-dir ./assets -o draft_cut1.mp4
     ```
     Because the Smart Render Cache hashes resolution and `--fast-blur`, low-res drafts never pollute final 1080p cache entries. Ask the user directly whether the transition effect, speed, and feel work before moving to the next segment.
   - **Stage C (Subtraction Pass, Swap Test, Revision Diff & Full-Timeline Audit):** Run the **Subtraction Pass** (remove at least 1 excess glow, HUD label, or redundant shake diluting the focal moment) and the **Track & Subject Swap Test** (*"If the song and subject were swapped, would this edit still feel interchangeable?"*). Compare revisions side-by-side (`amx compare v1.xml v2.xml -o diff.png`) and run `amx audit scene.xml --media-dir ./assets --visual -o qa_audit.png` until zero errors remain.
   - **Stage D (Final Full-Quality Render & Packaging):** Render at full target resolution and FPS (without `--fast-blur`) and package `.amproj` only after the user approves the reviewed drafts.

## 2. Hard Effect Allowlist Rule (Mandatory)

You must follow these constraints on every scene:

1. **Use only the 251 verified `absent.*` effects** documented in [effects-catalog.md](./references/effects-catalog.md) and the **13 verified `<audioEffects>` types** (`eq`, `lowpass`, `highpass`, `reverb`, `echo`, `compressor`, `gate`, `highpitch`, `lowpitch`, `voice`, `vibrato`, `ringmod`, `bassboost`) in [xml-schema-and-layers.md](./references/xml-schema-and-layers.md).
2. **Never invent effect IDs.** Do not guess names like `absent.drop_shadow`, `absent.gaussian_blur`, or `absent.chromatic_aberration`. The real IDs are `absent.dropshadow`, `absent.gaussianblur`, and `absent.chromaticzoomblur`.
3. **Never guess parameter IDs or types.** Check [effects-catalog.md](./references/effects-catalog.md) or run `amx effects --search <kw>` / `amx_effect_info`. Common traps:
   - `absent.exposure` uses `stops` (float), never `exposure`.
   - `absent.radialblur` uses `zoom` (float), `center` (point), `adaptive` (switch), `style` (choice).
   - `absent.directionalblur` uses `blurLength` (float), `angle` (angle), `spread` (choice).
   - `absent.vignette` uses `extent`, `rounding`, `feather`, `strength`, `tint`, `color`, `punch`, `style`.
   - `absent.lensblur` uses `center`, `sweep`, `radius`, `feather`, `blur` (`0`=spin, `1`=zoom blur outward toward edges), `style`.
4. **Do not paste raw `com.alightcreative.*` IDs into new XML.** If importing legacy Alight Motion XML, run `amx migrate <in.xml> -o <out.xml>` first so all 330 official mappings convert to `absent.*`.
5. **External `.abmfx` effect packs** require bundling via `amx pack-load <pack.abmfx> -o extra.txt` and passing `--extra-effects extra.txt` at render time. Without `--extra-effects`, only the 251 built-in effects exist.
6. **Always run `amx validate <scene.xml> --media-dir <assets_dir>`** after editing XML and before rendering.
7. **`amx`-First Rule (No Raw Python XML Builders):** Never write custom Python/Pillow/FFmpeg scripts to concatenate raw `<scene>` XML strings, manipulate XML via `xml.etree`, detect beats, trace SVGs, convert fonts, extract palettes, mix audio, or hand-patch `.amproj` ZIPs. If you need programmatic loops or math for 50-200+ patterned layers, write Python that outputs **JSON batch ops only** and pipe it directly into `amx batch scene.xml - --init --validate`.
   - For small edits (1-5 changes): use `amx layer` / `amx_layer_ops`.
   - For bulk scenes (10-200+ layers, kinetic lyrics, custom SVG/multi-contour paths, morphs, speedramps, property links, multi-beat cuts): write a declarative JSON ops file and run **`amx batch scene.xml ops.json -o scene.xml`** (or MCP `amx_batch_layer_ops`), using `set-scene`, `add-bookmarks`, inline transforms (`x`/`y`/`z`/`scale`/`rotation`/`opacity`/`pivot`/`tilt`/`skew`) on `add`/`add-path`/`add-morph`, nested `group_id` insertion, camera `<fog>` and manual `<focus-blur>`, `add-captions`, `add-svg`/`add-path` (`contours` + `fill_rule`), `add-morph`, `speedramp`, `link`/`unlink` (`<valueLink>`), `remove-fx`/`fx-flags`/`remove-audio-fx` + `effect_index`, `set-material` (3D `<model>` material overrides), `add-rig` (with explicit custom `waypoints`, `$rig.cam`, `$rig.root`, `$rig.last`), `dual-phase`, `set-kfs`, keyframeable styling (`path-stroke.*`, `border.*`, `shadow.*`, multi-`borders`, `corner_radius`, `gradient`), full text typography (`font_weight`, `font_italic`, `font_variation`, `letter_spacing`, `line_spacing`, `path_layer`, `text_metrics`, `mix_pieces`, `noise_id`), and `"save_as"` / `"$prev"` references. `amx batch` runs in memory with 1 atomic disk write and enforces valid effect IDs, `fillType="color"`, and destination-keyframe easing (`kf[i+1]`) automatically.
   - For reading/searching large XML files (100+ layers), use **`amx view scene.xml`** (`--at`, `--from`/`--to`, `--find`, `--tag`, `--effect`, `--ids`, `--tree`) or MCP **`amx_view_xml`** instead of dumping thousands of raw XML lines into context.
   - Never hand-patch `.amproj` archives or font URIs with Python; always use `amx pack-project` (and confirm `amx --help` is up-to-date if a machine has an older install).

## 3. Verified Engine Mechanics and Pitfalls

- **Millisecond timeline, normalized keyframes:** `<scene totalTime>`, layer `startTime`/`endTime`/`inTime`/`outTime`, and `<bookmark t>` use milliseconds. Every `<kf t="...">` uses normalized `0.0..1.0` time inside its own layer duration: `t = (ms - startTime) / (endTime - startTime)`.
- **Shape `size` is half-extents:** on `.rect` and `.roundrect`, `<property name="size" type="vec2" value="hw,hh"/>` is half-width and half-height. Full frame on `1080x1080` is `size="540.0,540.0"` at `location="540.0,540.0,0.0"`.
- **Parent `<nullobj>` child coordinates are RELATIVE:** if a parent `<nullobj>` sits at canvas center `(540,540,0)`, a centered child layer must use `location="0.0,0.0,0.0"`, never `(540,540,0)` again (which double-offsets it off-screen to `(1080,1080)`).
- **3D Z-axis & camera orientation:** default `<camera>` sits at `(width/2, height/2, -1250)` looking toward `+Z`. `z=0` is 1:1 scale, `z<0` is closer foreground, `z>0` is farther background (scale background planes `>1.0` to avoid edge gaps). Always set `depthOrder="true"` on `<scene>` and `threeD="true"` on 2D layers using Z or `<tilt>`.
- **`<text>` requires `fillType="color"`:** omitting `fillType="color"` causes Skia's `styles.cpp` to skip text fill. Set `fillType="color"` explicitly on every `<text>` element.
- **Text `size` is AM points (`px = size * 3`):** `size="12.0"` renders at 36px; `size="24.0"` renders at 72px. Add `textMetrics="pixel"` to use raw pixels instead.
- **3D depth sorting:** set `depthOrder="true"` on `<scene>` and `threeD="true"` on 2D layers whenever using `<camera>`, `<light>`, `<model>`, or 3D tilt/Z-position (details in [3d-camera-and-models.md](./references/3d-camera-and-models.md)).
- **Outlined text requires two layers:** `<path-stroke>` paints on top of `<text>` fill. Stack an outline `<text>` layer underneath an identical fill-only `<text>` layer for crisp readable borders.
- **Video layers (`fillVideo`):** `amx_render` decodes `.mp4`/`.mov`/`.mkv`/`.webm` frames natively on demand via FFmpeg (with `inTime`, `outTime`, `speed`, `loop`, and `<embedScene><frame>` curved speed-ramps). Pre-extracting `<stem>_frames/` via `amx prep-video` is optional and only needed for ultra-fast repeated renders of long clips.
- **Color format:** 8-digit ARGB hex `#AARRGGBB` (`#ffffffff` = opaque white, `#ff000000` = opaque black).
- **Draw order:** XML document order renders bottom-to-top; later elements draw on top of earlier ones.

## 4. Keyflow Discipline

Full specification lives in [keyflow-and-motion.md](./references/keyflow-and-motion.md). Follow three rules for smooth cuts:

1. **Mirror curves across every cut.** If Clip A exits with `cubicBezier x1 y1 x2 y2`, Clip B enters with `cubicBezier (1-x2) (1-y2) (1-x1) (1-y1)`. Use any of the 52 built-in 2D/3D/Keyflow/Easings.net presets (`amx keyflow --group velocity|3d|easings`, including human overshoot curves `kf-overshoot`, `kf-snap-pop`, `kf-whip`, `kf-card-flip`) or invent custom curves (including overshoot `y < 0` / `y > 1`) with `amx keyflow --mirror x1 y1 x2 y2`.
2. **Place `e="..."` on the destination keyframe (`kf[i+1]`).** AbsentMotion's `scene.cpp` evaluates `Ease(b.easing, ...)` for the segment from `kf[i]` to `kf[i+1]`. An `e="..."` attribute on `kf[0]` is ignored during `[t0, t1]`.
3. **Decouple motion with `<nullobj>` rigs.** Put global sway on a root Null, beat transitions on child Nulls, and framing on media layers (`amx rig --type camera3d --waypoints ...` or chained `<nullobj>` ops in `amx batch`).

## 5. Clean CC, Effect Restraint, and Creative Freedom

Full CC patterns and original direction workflow live in [cc-and-creative-craft.md](./references/cc-and-creative-craft.md).

- **Use `absent.backdrop` (Copy Background) for CC (Color Correction):** put global sharpness, contrast, color wheels, and soft bloom on top-level Adjustment Layers (`absent.backdrop` first in the effect list) instead of pasting heavy tint filters onto every individual clip.
- **Keep transition hits brief:** limit `absent.radialblur`, `absent.directionalblur`, `absent.rgbsplit`, and `absent.exposure` flashes to the 3-8 frame cut window, returning cleanly to `0.0` during holds.
- **Match edge optics accurately:** for sharp-center, blurred/chromatic-edge looks, use `absent.lensblur` and subtle `absent.chromaticzoomblur` instead of full-frame `absent.tint`, `absent.halftone`, or `absent.vhs`.
- **Avoid idle heavy SkSL:** do not attach `absent.chromaticzoomblur` to long static holds at `amount="0.0"`, because CPU SkSL still evaluates the shader per frame.
- **Exercise creative direction on open briefs:** when the user provides a mood, track, or photos without a strict reference, run `amx beats` (to read `dropsMs` and `intro`/`build`/`drop`/`outro` energy sections) and `amx palette <photo>` (to derive source-matched `#AARRGGBB` CC/text colors with verified WCAG contrast instead of guessing generic colors), search free Google Fonts (`amx fonts --online`), free SVGs (`amx svg-search`), editor-grade CC0 textures/HDRIs/wallpapers (`amx asset-search`), and free transition SFX (`amx sfx-search`), then inspect and refine using `amx still` / `amx sheet`.

## 6. Standard Workflows

### Create a Project From a Folder of Media
```bash
amx create ./my_project --res square --fps 30 --dur 15 --media-dir ./raw_photos --audio ./track.wav
amx validate ./my_project/scene.xml --media-dir ./my_project/assets
```

### Edit Layers or Build 100+ Layer Scenes Without Hand-Writing Raw XML
Use `amx layer` (22 actions) for single changes, or **`amx batch`** (CLI) / **`amx_batch_layer_ops`** (MCP) for bulk declarative scene construction (supports `"save_as": "rig"`, `"$rig"` / `"$prev"` refs, `add-captions`, `add-rig`, `dual-phase`, `set-kfs`, and `group`):

```bash
# Single edits
amx layer list ./my_project/scene.xml
amx layer add ./my_project/scene.xml -o ./my_project/scene.xml --kind text --text "HELLO" --font-size 24 --start-ms 0 --end-ms 3000
amx layer add-fx ./my_project/scene.xml -o ./my_project/scene.xml --id 101 --effect absent.radialblur --params center=0.5,0.5,zoom=0.25,adaptive=true,style=1
amx layer set-kf ./my_project/scene.xml -o ./my_project/scene.xml --id 101 --prop scale --t 0.5 --value 1.15,1.15 --easing "cubicBezier 0.0 0.58 0.31 1.0"
amx layer add-audio-fx ./my_project/scene.xml -o ./my_project/scene.xml --id 900 --effect bassboost --params amount=6,freq=110

# Bulk declarative build from scratch (50-200+ layers, validated, 1 atomic write, zero raw XML)
amx batch ./my_project/scene.xml ops.json --init --validate --media-dir ./my_project/assets
# Test ops safely without writing disk, or inspect exact JSON keys for any of the 44 batch actions
amx batch ./my_project/scene.xml ops.json --dry-run --validate
amx batch --list-actions
amx batch --schema add-3d-text
amx batch --schema set-frame-remap

# Import or export Keyflow Android (.kf) projects while maintaining AbsentMotion & Official Alight Motion compatibility
amx import-kf ./edit.kf -o ./my_project/scene.xml --media-dir ./my_project/assets --bloom --amproj ./official_am.amproj --target alightmotion
amx export-kf ./my_project/scene.xml -o ./my_project/edit.kf --media-dir ./my_project/assets

# Generate audio-driven waveform or editorial vector SVGs and sync restrained transition SFX
amx vector-gen -o ./my_project/assets/wave.svg --kind waveform --audio ./track.wav --bars 48
amx sfx-sync ./my_project/scene.xml --media-dir ./my_project/assets --style auto --max-hits 3
```

### Closed-Loop Full-Timeline Audit, Motion Kinematics, and Visual QA Before Final Render
Never inspect only 1 random frame. Run `amx audit` first so every layer's X/Y/Z coordinates, parent chains, safe zones, text overlaps, WCAG contrast, Keyflow easing, **motion kinematics** (exact `cubicBezier` per-frame screen velocity, cut velocity continuity sparklines, hard stops, beat offset, transition speed vs BPM, and motion-vs-audio energy correlation), and pixel defects are scanned across `[0..totalTime]`, then fix flagged items and re-audit until clean:

```bash
# Full-timeline X/Y/Z coordinate + motion kinematics + beat/energy sync + pixel audit
# (MCP: amx_audit_scene with visual=true, out="qa_audit.png", return_image=true)
amx audit scene.xml --media-dir ./assets --visual -o qa_audit.png --guides tiktok --workers 2

# Pass explicit audio or precomputed beats JSON when audio is external to XML
amx audit scene.xml --media-dir ./assets --audio track.wav --json

# Single frame check with optional guides (MCP: amx_render_still with return_image=true)
amx still scene.xml --time 4.80 -o check.png --guides thirds --media-dir ./assets

# High-FPS Vision-optimal transition strip (<=12 crisp tiles inside <=2048px PNG so AI Vision never downscales detail;
# note that LLM .mp4 readers sample at 1 FPS by default and miss sub-second cuts, so audit fast cuts on a 0.55s window @ 20 FPS!)
amx sheet scene.xml --from 4.50 --to 5.05 --fps 20 --guides thirds -o cut_strip.png --media-dir ./assets --workers 2

# Side-by-side REF vs OUT or BEFORE (v1.xml) vs AFTER (v2.xml) PNG sheet or MP4 preview
amx compare ref.mp4 scene.xml --times "0.2,4.8,10.0,15.5" -o compare.png --media-dir ./assets --workers 2
amx compare draft_v1.xml draft_v2.xml -o before_after.png --media-dir ./assets
amx compare draft_v1.xml draft_v2.xml --from 0 --to 4 -o before_after.mp4 --media-dir ./assets
```

### Fast Cached & Partial Rendering
```bash
# Render with parallel workers and automatic XML <audio> mixing
amx render scene.xml -o out.mp4 --media-dir ./assets --workers 2 --crf 18 --preset fast

# On 2-vCPU machines with heavy shaders, warm the cache in two halves, then assemble at ~100% cache hit
amx render scene.xml -o /tmp/p1.mp4 --media-dir ./assets --from 0 --to 10 --workers 2
amx render scene.xml -o out.mp4 --media-dir ./assets --workers 2

# Inspect or clear render cache
amx cache status
amx cache clear
```

### Portable `.amproj` Packaging and Import (Android / PC App Compatibility)
Always deliver projects meant for the AbsentMotion Android/PC app as `.amproj` via `amx pack-project` (never a bare `.xml` referencing local files, which the app blocks as `blocked-<filename>`). Always prefer `.ttf` fonts; if only `.otf` or `.woff` is available, convert it with `amx font-convert <in.otf> -o <out.ttf>`. `amx pack-project` writes the official `absentmotion-package` format (`project.xml` + `media/` + `fonts/` + `manifest.json`), auto-converts bundled `.otf` fonts to `.ttf`, rewrites `<text>` fonts to `font="imported?name=..."`, and strips Skia-only `_fontPath`/`_fontFamily` and 1.0x `keepPitch` attributes so the app reports zero unknown-attribute warnings.

```bash
# Bundle project.xml + media/ + fonts/ + manifest.json for AbsentMotion Android/PC
amx pack-project scene.xml -o project.amproj --media-dir ./assets

# Export directly for Alight Motion Official (com.alightcreative.* + manifest.txt + SHA-1 media + TTF fonts)
amx export-am scene.xml -o scene_am_official.xml --amproj project_am_official.amproj --media-dir ./assets --drop-unsupported

# Unpack any .amproj/.absproj into <dir>/scene.xml + <dir>/assets/ (auto-links bundled fonts)
amx unpack-project project.amproj -o ./unpacked_project
```

## 7. Verification Checklist

Before delivering any edited scene or final video:

1. `amx validate <scene.xml> --media-dir <assets_dir>` exits `0` with zero missing assets and zero unknown effects.
2. `amx audit <scene.xml> --media-dir <assets_dir> --visual -o qa_audit.png` reports zero errors (no off-screen parent offsets, no `kf[0]` easing bugs, no hard stops or unintended cut velocity mismatches, cuts aligned to beats, motion energy aligned with audio drops, no text overlap, no low WCAG contrast, no blank/blown-out/leaked frames).
3. Every `<effect id="...">` in the XML matches an exact ID in [effects-catalog.md](./references/effects-catalog.md).
4. Keyframes on every transition use normalized `t` in `[0.0, 1.0]` with mirrored Keyflow curves across cuts.
5. `amx probe <out.mp4>` confirms exact target resolution, FPS, duration, video codec, and synced audio stream.
6. The piece passes both exit gates in [creative-direction-and-anti-slop.md](./references/creative-direction-and-anti-slop.md): at least one redundant accessory effect/layer was stripped during the **Subtraction Pass**, and the edit passes the **Track & Subject Swap Test** (non-interchangeable pacing, source-matched palette, and 1 consistent Signature Motif).
