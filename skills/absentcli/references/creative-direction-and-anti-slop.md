# Creative Direction, Anti-Slop Diagnostics, and Multilingual Typography

Clean XML validation alone does not make a good edit. A technically valid timeline that uses generic colors, uniform 1-second cuts, and identical slide-up text on every beat still reads as disposable template output. Use this guide to give every edit a distinct identity grounded in its audio track and source imagery.

## 1. Revision Triage (Before Editing an Existing Scene)

When asked to improve, fix, or restyle an existing `.xml` or `.amproj`, inspect it first (`amx view --tree`, `amx audit`) and pick the right scope instead of blindly redoing everything:

- **Full Rebuild:** Cuts ignore musical phrasing, hierarchy/coordinates are broken, every clip repeats one mechanical move, or fonts and colors clash throughout. Run all 7 passes below from the ground up.
- **Targeted Polish:** Pacing, camera rig, and visual identity already work, with only specific flaws (text contrast, harsh flash, dead ending hold, minor off-center offset). Fix only the weak spots and preserve the working Keyflow curves, palette, and layout.
- **Already Solid:** Beat sync, spatial hierarchy, typography, and `amx audit` are clean. State plainly that the piece holds up and suggest at most 2-3 optional micro-tweaks. Never churn working craft just to look busy.

## 2. The 5-Line Motion Direction Brief

Lock these five lines before generating `amx batch` JSON ops. Present them for user confirmation during interactive discovery, or state and lock them directly when the user asks you to proceed autonomously:

1. **Piece:** One plain sentence naming the format, aspect ratio, duration, FPS, and audio anchor (example: `14s 9:16 J-Pop chorus kinetic lyric edit at 30fps driven by vocal phrases and two snare drops`).
2. **Tone:** 2-3 physical, specific adjectives (`brittle, high-velocity, halide-lit` or `hushed, nocturnal, frosted-glass`). Never use vague filler words (`clean`, `modern`, `cinematic`, `aesthetic`, `smooth`, `sleek`, `minimal`, `premium`, `dynamic`).
3. **Visual World:** Concrete materials, lighting, and a 4-6 color `#AARRGGBB` ramp extracted or harmonized via `amx palette` (canvas base, elevated card/surface, primary ink, muted secondary ink, and **1 focal accent** restricted to under 10% of screen area).
4. **Focal Moments (1-2 Max):** Exact timestamps (`dropsMs` or vocal climax from `amx beats`) where 3D camera depth, masked portals, or heavy optical energy peaks. Keep surrounding intro, verse, and reading holds calm so the climax lands with contrast.
5. **Signature Motif (Pick 1):** One recurring craft detail specific to this edit (for example, an asymmetric shutter-bar crop on snare hits, a match-cut silhouette wipe, or a reactive bass-linked rim glow) rather than scattering five unrelated gimmicks across the timeline.

## 3. Two-Pass Storyboard and Anti-Default Self-Critique

Before running `amx batch`, run a fast two-pass planning check:

1. **Pass 1 (Beat Map + ASCII Hero Frame):**
   Draft a compact section plan (`[start-end ms] | audio section | camera/null move | focal element | energy 1-5`) and sketch an ASCII wireframe of the primary composition showing subject placement, alignment axis, safe margins, and intentional negative space reserved for typography.
2. **Pass 2 (Critique Against Your First-Impulse Default):**
   Test Pass 1 against generic AI habits: *"Which part of this plan is the predictable default I would generate for any similar prompt?"* Revise at least 1-2 default reflexes before building XML and note what changed. Examples:
   - Replace uniform centered zoom-ins on every cut with alternating lateral whip-pans, a Z-axis pass-through portal, and one dead-still hard cut on a vocal breath.
   - Replace centered white ALL-CAPS pop-up subtitles with left-anchored staggered masked lines (`amx group --mask`) paired with one oversized background display word behind a foreground subject cutout (`amx split-layers`).

## 4. Ordered 7-Pass Production Pipeline

Execute edits across the whole timeline one discipline at a time instead of tweaking random properties per layer:

1. **Pass 1 - Timing and Beat Skeleton:** Run `amx probe` and `amx beats`. Place `<bookmark>` markers (`add-bookmarks`). Vary clip durations by musical phrasing (`intro`/`calm` holds vs tight `build`/`drop` cuts) instead of cutting on a flat metronome grid.
2. **Pass 2 - Spatial Hierarchy and Camera Rig:** Build decoupled `<nullobj>` and `<camera>` rigs (`add-rig` or chained nulls). Keep child coordinates relative (`0,0,0` at parent center), separate Z-planes cleanly to prevent Z-fighting or near-plane popping, and apply slight overscan or `absent.tiles` (`mirror=true`) on shaken clips.
3. **Pass 3 - Palette and Surface Depth:** Apply the locked `#AARRGGBB` ramp. Build background depth intentionally (3-step tinted neutral ramp, soft gradient plate, or inpainted background plane behind a cutout subject) rather than leaving raw `#ff000000` dead space or random neon gradients. Verify `>= 4.5:1` text contrast via `amx palette --check-contrast`.
4. **Pass 4 - Typography and Script Accuracy:** Pick intentional fonts (`amx fonts --online` / `--fetch`). Limit the piece to **at most 2 font families** and **3 clear size/weight roles** (hero display, body/lyric, micro-meta). Apply non-Latin script rules from Section 7 whenever rendering CJK, Arabic, or Hebrew text.
5. **Pass 5 - Keyflow and Cut Velocity:** Place `e="cubicBezier ..."` strictly on destination keyframes (`kf[i+1]`). Mirror exit and entry curves across cut points (`amx keyflow --mirror`) so motion velocity flows across cuts without hard mid-cut stalls.
6. **Pass 6 - Optics, CC, and Focal Effects:** Build top-level `absent.backdrop` CC layers (base sharpness/grade + low-opacity highlight bloom + subtle optical edge falloff). Keep heavy impact shaders (`absent.radialblur`, `absent.directionalblur`, `absent.rgbsplit`, `absent.exposure`) inside 3-8 frame cut windows returning cleanly to `0.0`.
7. **Pass 7 - Subtraction and Closed-Loop Visual QA:** Run the Subtraction Pass (Section 8), verify with `amx audit --visual` and a fast 3-5s `--fast-blur` motion draft, fix every flagged defect, and only then run full-resolution `amx render` / `amx pack-project`.

## 5. Motion Slop Diagnostic Table and Second-Gen AI Tells

### Symptom -> Fix Table

| Motion Slop Symptom | Root Fix in `absentcli` |
| :--- | :--- |
| **Metronome pacing:** Every clip lasts the exact same duration (e.g., 1000ms) regardless of vocals or drops | Map cut points to `amx beats` `sections` and `dropsMs`; hold calm frames 1.8-3.0s and cluster fast 250-600ms cuts around beat drops |
| **Clone transitions:** Every cut repeats `scale 1.0 -> 1.2` + shake + white exposure flash | Vary spatial axes across cuts (lateral X whip, Y masked drop, Z camera push, rotation snap, stillness hard cut); save `absent.exposure` flashes for 1-2 peak `dropsMs` hits |
| **Clone text entries:** Every line uses identical `opacity 0 -> 1` + `y +40 -> 0` slide-up | Differentiate by role: masked container reveal (`embedScene`), `absent.texttransform` character cascade, hard snare cut-in, or Z-space fly-through |
| **Shader soup:** Glow, RGB split, VHS, halftone, and particles run continuously at full strength | Strip continuous distortion; move clean look grading to `absent.backdrop` CC and animate impact shaders back to `0.0` within 3-8 frames |
| **Stiff / broken easing:** Motion feels robotic or stalls mid-transition | Move `e="cubicBezier ..."` off `kf[0]` onto `kf[i+1]`; mirror outgoing/incoming bezier handles across the cut |
| **Sticker cutouts & mismatched boxes:** Photos sit as hard rectangles on clashing backgrounds; nested cards look crooked | Feather/mask harsh edges or match surface tones from `amx palette`; for nested `.roundrect` frames enforce concentric corner radius `r_inner = max(0, r_outer - padding)` |
| **Dead or cliche backdrop:** Flat `#ff000000` void or generic purple-blue (`#7c3aed` / `#06b6d4`) mesh behind everything | Use a tinted dark/light ramp pulled from the footage (`amx palette`), subtle optical vignette, and clean procedural `absent.filmgrain` (`0.08..0.15`) |

### Second-Generation AI Motion Tells (Avoid Unless Truly Native to the Brief)

Even when basic bugs are fixed, AI models often fall back on five "fake-pro" cliches. Reject them unless the subject genuinely demands them:

1. **Gratuitous HUD / Camcorder clutter:** Stamping `REC ●`, fake `00:00:12:04` timecodes, `+` corner crosshairs, barcode strips, and `01 / 02 / 03` counters onto romantic ballads, acoustic edits, luxury product reels, or historical topics where tactical/camcorder UI makes zero sense.
2. **Single-word accent highlighting on every line:** Coloring one random word per lyric sentence in neon orange, acid green, or cyan while the rest stays white. Use hierarchy through composition, scale contrast, or timing instead of mechanical color-swapping on every phrase.
3. **Reflex AI color palettes:** Defaulting to warm cream `#F4F1EA` + terracotta `#D97757` editorial cards, or pure black + acid lime `#CCFF00` / vermilion `#FF3B1D` brutalism, regardless of what the audio and source photos actually look and sound like.
4. **Tracked ALL-CAPS eyebrow spam:** Placing a tiny wide-spaced uppercase label (`CHAPTER ONE`, `FEATURED`, `AUDIO EDIT`) and middle-dot metadata (`A · B · C`) above every single card or title.
5. **Uniform SaaS card grids in video:** Dropping identical rounded cards with matching borders, centered icons, and equal shadows into motion edits that should breathe as full-bleed cinema or asymmetric editorial layouts.

## 6. Visual Assets, Cutouts, and Procedural Grain

- **One-sentence concrete visuals:** Every background plate or generated/searched asset (`amx asset-search`, `amx svg-search`) must depict a specific physical subject or material from the piece's Visual World, never abstract glossy blobs, glowing brains, neon circuit grids, or floating crystal cubes.
- **Procedural grain over baked grain:** Never request film grain or paper noise inside raster image prompts (video encoders turn baked noise into blocky checker artifacts). Keep source plates clean and add subtle `absent.filmgrain` (`0.08..0.15`) on the top CC `absent.backdrop` layer.
- **Consistent internal world:** If a product or UI reel shows data across multiple cards or device frames, keep names, numbers, timestamps, and palette consistent across every layer in the sequence.

## 7. Multilingual Lyrics and Non-Latin Script Rules (CJK, Arabic, Hebrew)

Many AMVs, K-Pop/J-Pop edits, and quote reels use non-Latin scripts. Applying Latin typography defaults breaks their glyph rendering in Skia and on mobile exports:

- **Bundle a script-native `.ttf` font:** Never assign a Latin-only font (such as `Inter`, `Montserrat`, or `Bebas Neue`) to Japanese, Korean, Chinese, Arabic, or Hebrew `<text>` layers. Fetch and bundle a dedicated script `.ttf` via `amx fonts --fetch` (and convert `.otf` via `amx font-convert` if needed):
  - **Japanese:** `Noto Sans JP`, `Zen Kaku Gothic New`, `Shippori Mincho`
  - **Korean:** `Noto Sans KR`, `IBM Plex Sans KR`, `Black Han Sans`
  - **Chinese (SC/TC):** `Noto Sans SC`, `Noto Sans TC`, `Noto Serif SC`
  - **Arabic / Persian:** `IBM Plex Sans Arabic`, `Readex Pro`, `Noto Kufi Arabic`, `Amiri`, `Vazirmatn`
  - **Hebrew:** `Noto Sans Hebrew`, `Rubik`, `Frank Ruhl Libre`
- **Never use fake italics (`font_italic=false`):** CJK, Arabic, and Hebrew scripts do not have true italic letterforms; synthetic slanting distorts strokes. Create emphasis with font weight (`400` vs `700`), scale, or color.
- **Arabic tracking must stay `0` (`letter_spacing=0`):** Never apply positive or negative `letter_spacing` or `absent.textspacing` to Arabic text, even on hero titles. Any non-zero tracking pulls connected cursive glyphs apart and breaks words.
- **Clearance for dense boxes, diacritics, and descenders:** Tight Latin display leading (`0.9..1.05`) clips Arabic vowel marks, clips Hebrew final descenders (`ק, ך, ן, ף, ץ`), and cramps CJK full-em glyphs. Use `line_spacing` around `1.25..1.45` for CJK/Hebrew titles and `1.4..1.7` for Arabic.
- **Script-accurate wrapping and punctuation:** Keep Korean word phrases intact across line breaks (`wrapWidth` sized so short particles do not orphan), keep full-width CJK punctuation (`、。「」`) unmixed with half-width ASCII on the same card, and copy sacred verses or classical poetry verbatim with zero glitch/neon distortion.

## 8. Two Final Exit Gates and Automated `amx audit` Enforcement

`amx audit` automatically enforces key rules from this guide (`METRONOME_PACING`, `CLONE_TRANSITIONS`, `CLONE_TEXT_REVEALS`, `FONT_SPRAWL`, `SHADER_SOUP`, `NON_CONCENTRIC_RADIUS`, `ARABIC_TRACKING_BROKEN`, `FAKE_NONLATIN_ITALIC`, and binary `.ttf`/`.otf` `cmap` `MISSING_FONT_GLYPHS`), and `amx compare v1.xml v2.xml -o before_after.png` (or `.mp4`) lets you visually verify every revision with exact pixel-delta metrics. Run both manual exit checks right after `amx audit --visual` and before Stage D final export:

1. **The Subtraction Pass (Remove One Excess Element):**
   Look at the busiest section of the edit and remove at least one unnecessary layer or shader (an extra glow pass, a decorative micro-label, a redundant shake, or a competing overlay) so the primary focal moment hits harder.
2. **The Track & Subject Swap Test:**
   Ask plainly: *"If someone muted this song and swapped the subject title for an unrelated topic, would this timeline still look equally interchangeable?"* If the answer is yes, tighten the beat phrasing, source-derived palette, or Signature Motif until the edit belongs unmistakably to this track and subject.

## 9. Sharp AI Vision Protocol (Eliminating AI Visual Blindness)

Vision LLMs go half-blind when fed huge multi-row sheets or 1-FPS `.mp4` streams, or when evaluating renders while biased by their own XML code. Follow four rules on every visual check:

1. **Respect Vision Sharpness Thresholds (`<= 2048px`, `<= 12` tiles/sheet):**
   - Gemini splits PNGs into crisp `768x768` tiles (`1080p` and `<= 2048px` sheets retain 1:1 detail), Claude downscales past `1568px` (`2576px` on Opus), and GPT/Codex shrinks the short side to `768px` inside `2048px`.
   - `amx sheet` enforces `--max-tiles 12` inside a `<= 2048px` bounding box (`>= 320..440px` tile width) automatically. Never bypass `--max-tiles 0` on a single sheet for AI vision; use `--split-pages` if you need 24+ frames.
2. **Defeat 1-FPS `.mp4` Sampling on Fast Cuts:**
   - Default `.mp4` ingestion samples only **1 frame per second**, missing 150-300ms whip pans, radial blurs, and flickers completely.
   - Always audit fast transitions with a tight `0.5-0.6s` PNG strip at `18-24 FPS` (`amx sheet --from 2.10 --to 2.65 --fps 20 -o cut_strip.png`), and audit typography/CC crispness with a full-resolution single PNG (`amx still`).
3. **Always Compare Side-by-Side Against an Anchor (`amx compare`):**
   - Never judge a revision in isolation. Run `amx compare before.xml after.xml -o diff.png` (or `ref.mp4` vs `scene.xml`) so `BEFORE` and `AFTER` frames sit directly together with per-frame pixel-delta `%` badges.
4. **Use a Code-Blind Visual Critic Subagent (When Available):**
   - An agent that just wrote 150 lines of XML suffers confirmation bias and hallucinates intended layout onto flawed pixels. When subagents are available, hand **only** the rendered PNGs (`amx still`, `amx sheet`, `qa_audit.png`) to a fresh read-only subagent with zero access to the XML and ask it to report every visual defect bluntly.
