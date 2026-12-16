# Color Correction (CC), Adjustment Layers, and Creative Direction

In Alight Motion and AbsentMotion workflows, **CC (Color Correction)** is a look grade built on one or more top-level Adjustment Layers so every clip underneath shares cohesive contrast, sharpness, highlight roll-off, and color tone.

## 1. How Adjustment Layers Work (`absent.backdrop`)

AbsentMotion implements Adjustment Layers through `<effect id="absent.backdrop">` (Copy Background). Place a full-canvas `<shape s=".rect">` near the top of the `<scene>` (above the footage layers, usually below final crisp subtitles/lyrics) and put `absent.backdrop` as the **first** `<effect>` on that layer.

```xml
<!-- CC Layer 1: Base Sharpness, Contrast, and Color Balance -->
<shape id="800" label="CC Base Grade" startTime="0" endTime="15000" fillType="color" s=".rect">
  <transform><location value="540.0,540.0,0.0"/></transform>
  <fillColor value="#ffffffff"/>
  <property name="size" type="vec2" value="540.0,540.0"/>
  <effect id="absent.backdrop">
    <property name="mix" type="float" value="0.0"/>
    <property name="mask" type="switch" value="true"/>
    <property name="spill" type="switch" value="false"/>
  </effect>
  <effect id="absent.sharpen">
    <property name="sharpness" type="float" value="0.15"/>
    <property name="radius" type="float" value="1.0"/>
    <property name="style" type="choice" value="1"/>
  </effect>
  <effect id="absent.brightnesscontrast">
    <property name="brightness" type="float" value="0.02"/>
    <property name="contrast" type="float" value="0.16"/>
    <property name="style" type="choice" value="0"/>
  </effect>
  <effect id="absent.saturationvibrance">
    <property name="saturation" type="float" value="1.08"/>
    <property name="vibrance" type="float" value="1.15"/>
  </effect>
</shape>
```

### `absent.backdrop` Parameter Rules
- `mix` (`float`, default `0.0`): `0.0` uses 100% of the copied background below; higher values blend the shape's own `<fillColor>` back in. Keep at `0.0` for standard CC.
- `mask` (`switch`, default `true`): clips the copied pixels to the shape's alpha bounds. Use custom shapes (`.circle`, `.roundrect`, `.path`) with `mask="true"` for localized spotlight or vignette CC zones.
- `spill` (`switch`, default `false`): allows downstream warp/stretch effects to reach past the layer bounds.
- **Stack order matters:** every `<effect>` placed *after* `absent.backdrop` processes the copied frame beneath the layer. Putting `absent.backdrop` second overwrites effects above it.

## 2. Multi-Layer CC Architecture

Pro Alight Motion CC setups separate sharpness/tone, highlight bloom, and optical edge finishing across 2 or 3 stacked `absent.backdrop` layers with different blend modes and opacities instead of cramming heavy shaders onto one layer:

1. **Layer 1 (Base Tone & HD Sharpness, `blending="normal"`, `opacity="1.0"`):**
   - `absent.backdrop`
   - Edge crispness: `absent.sharpen` or `absent.unsharpmask` (moderate values so lineart stays crisp without white halos).
   - Exposure & contrast: `absent.levels`, `absent.brightnesscontrast`, `absent.highlightshadow`, or `absent.exposure` (`stops`).
   - Color balance: `absent.colorwheels`, `absent.colorbalance`, `absent.hsl`, `absent.saturationvibrance`, or `absent.temperature`.
2. **Layer 2 (Highlight Bloom / Soft Contrast Pass, `blending="screen"` or `"soft-overlay"`, `opacity="0.15..0.35"`):**
   - `absent.backdrop`
   - `absent.softglow`, `absent.warmglow`, `absent.deepglow`, or `absent.gaussianblur` + `absent.brightnesscontrast`.
   - Keeping bloom on a low-opacity `screen` or `soft-overlay` layer adds glow to highlights while preserving dark blacks and crisp midtone detail.
3. **Layer 3 (Optional Optical Edge Finishing, `blending="normal"`):**
   - `absent.backdrop`
   - Subtle edge falloff: `absent.vignette` (low `strength` `0.25..0.55`, wide `feather` `0.55..0.75`), optical edge blur via `absent.lensblur` (keep `radius` high enough to protect center focus), light `absent.chromaticzoomblur` (`0.02..0.06`), or subtle `absent.filmgrain` (`0.08..0.18`).

### CC Parameter Discipline
- Keep `absent.tint` and `absent.duotone` out of global CC unless the user explicitly asks for monochrome or duotone styling; high `tint` values crush contrast and wash out faces.
- Check both dark shots and bright white-background shots with `amx still` after adding CC. A `brightnesscontrast` or `softglow` setting that looks good on a dark frame can blow out a bright frame.
- Place crisp lyric pills and subtitles *above* global blur/vignette CC layers so text stays sharp and readable.

## 3. Creative Autonomy and Original Direction

When the user asks for an original edit (providing music, photos, clips, or a mood rather than a frame-by-frame reference), design the piece from editorial intent instead of reusing one rigid template. Pair the CC rules below with the **5-Line Motion Direction Brief**, **Ordered 7-Pass Pipeline**, and **Second-Gen AI Motion Tells** in [creative-direction-and-anti-slop.md](./creative-direction-and-anti-slop.md).

### Audio Structure, Drops, and Source-Matched Color Palettes First
1. Run `amx probe`, `amx beats` (which automatically outputs `dropsMs` and `sections` labeled `intro`, `build`, `drop`, `calm`, `outro` with RMS energy levels), and `amx lyrics` or `amx transcribe` before placing a single cut.
2. Vary shot hold durations and motion intensity by section: keep `intro`/`calm` sections clean (`slow-hold` / `clean-settle` with `ballad` or `silk` curves), ramp tension through `build`, and trigger velocity punches, camera whips, and beat flashes on `drop` hits (`dropsMs`).
3. Run `amx palette <cover_or_photo> --count 6` (MCP `amx_palette`) to anchor background, card surface, primary/secondary accents, `absent.splittone`, `absent.fourcolor`, chromatic shadow, and WCAG-verified text colors directly to the source media instead of guessing generic neon colors. Verify any custom text pair with `amx palette --check-contrast "#fg,#bg"`.

### Intentional Typography and Free Font Discovery
Do not default to generic sans-serif when another typeface fits the mood better. Search free fonts before building text layers:

```bash
# Search 75 built-in offline fonts
amx fonts --builtin --search serif

# Search ~1,960 free online Google Fonts by mood, name, or category
amx fonts --online --category display --search gothic --limit 15
amx fonts --online --category serif --limit 20
amx fonts --online --category handwriting --limit 15

# Download the chosen family directly to local TTF/OTF
amx fonts --fetch "Cinzel"
```

MCP equivalents: `amx_fonts_list(online=True, category="display", query="gothic")` and `amx_fetch_font(family="Cinzel")`.

### Original Composition and Motion Craft
Combine native engine capabilities freely based on the concept:
- **Custom Keyflow curves:** invent custom mirrored bezier handles with `amx keyflow --mirror x1,y1,x2,y2` instead of sticking to one preset.
- **Depth and subject separation:** split still photos into foreground cutout + clean inpainted background with `amx split-layers`, then place typography, shapes, or light rays *behind* the subject while driving parallax with a 3D `<camera>` and `<nullobj>` rig.
- **Masked transitions and portals:** build expanding shapes, split-screens, or window reveals using `<embedScene>` with `amx group --mask` / `--exclude`, or `clippingMask="true"`.
- **Reactive elements:** link secondary overlays, glow intensity, or HUD accents to audio beats (`amx beat-link`) or parent motion (`<valueLink>` with time `delay`).
- **3D staging:** combine `<scene depthOrder="true">`, `threeD="true"` planes, `<camera>` with `<focus-blur>`/`<fog>`, `<light>`, `<model>`, or `absent.fracture3d` / `absent.scatter3d` when spatial depth strengthens the edit.

### Visual Self-Critique Loop
Never ship blind after writing XML:
1. Render key moments with `amx still` and fast transitions with 6 FPS `amx sheet` (MCP `return_image=true`).
2. Inspect the rendered pixels critically: check text legibility, highlight clipping, color muddiness, frame borders during shakes/rotations (add `absent.tiles` with `mirror=true` or slight overscan if black edges appear), and transition timing.
3. Refine keyframes, CC intensities, and framing until every sampled frame looks intentional, then run the full `amx render`.
