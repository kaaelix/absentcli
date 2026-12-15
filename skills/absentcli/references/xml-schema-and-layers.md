# AbsentMotion XML Schema, Layers, Styles, Shapes, and Audio Reference

This reference matches AbsentMotion's C++ parser (`scene.cpp`, `styles.cpp`, `text.cpp`, `drawing.cpp`, `easing.cpp`) and `amx_cli` XML operations. Query any topic at runtime with `amx schema <topic>` or MCP `amx_schema(topic=...)`.

Available schema topics (14):
`scene`, `objects`, `camera`, `null`, `keyflow`, `transform`, `blend`, `text`, `valuelink`, `precomp`, `model3d`, `style`, `sprite`, `puppet`.

## 1. Root `<scene>` and Units

```xml
<?xml version="1.0" encoding="UTF-8"?>
<scene title="Project" width="1080" height="1080" exportWidth="1080" exportHeight="1080"
       precompose="dynamicResolution" bgcolor="#ff000000" totalTime="10000" fps="30"
       modifiedTime="0" amver="273" ffver="106" depthOrder="true">
  <bookmark t="500"/>
  <media uri="foto1.png" orientation="0"/>
  <!-- layers render bottom-to-top in document order (later tags draw on top) -->
</scene>
```

- `startTime`, `endTime`, `totalTime`, `inTime`, `outTime`, and `<bookmark t="..."/>` use **milliseconds**.
- Color strings use 8-digit ARGB hex `#AARRGGBB` (`#ffffffff` = opaque white, `#80000000` = 50% black).
- Canvas origin `(0, 0)` is top-left; canvas center is `(width/2, height/2)`.
- On `.rect` and `.roundrect` shapes, `<property name="size" type="vec2" value="hw,hh"/>` specifies **half-width and half-height**. Full-frame on `1080x1080` is `value="540.0,540.0"` at `location="540.0,540.0,0.0"`.
- Optional per-layer attributes: `hidden="true"`, `threeD="true"`, `mixPieces="false"`, `clippingMask="true"`, `blendSource="premul"`, `parent="<id>"`, `pathLayer="<shape_id>"`, `noiseId="<int>"`, `mediaCrop="left,top,right,bottom"` (normalized `0..1`).

## 2. Supported Layer Kinds (9 Kinds + `<embedScene>` & `<drawing>`)

`amx layer add` and MCP `amx_layer_ops(action="add")` support 9 layer kinds:

| Kind | XML tag | Primary attributes |
| :--- | :--- | :--- |
| `image` | `<shape>` | `fillType="media" fillImage="file.png" mediaFillMode="fill\|fit\|stretch" s=".rect"` |
| `video` | `<shape>` | `fillType="media" fillVideo="clip.mp4" mediaFillMode="fill" s=".rect"` (or prepped `_frames/` folder via `amx prep-video`) |
| `text` | `<text>` | `fillType="color" size="24.0" align="left\|center\|right\|justify" wrapWidth="900" _fontPath="..."` + `<content>` |
| `shape` | `<shape>` | `fillType="color\|gradient\|none" s=".rect\|.circle\|.roundrect\|.path\|..."` + `<fillColor>` or `<gradient>` |
| `null` | `<nullobj>` | Invisible parent controller (`parent` target for child layers; supports `applyToChildren="true"` on effects) |
| `camera` | `<camera>` | `type="perspective\|orthographic"`, `<fov>`, `<focus-blur>`, `<fog>` (see [3d-camera-and-models.md](./3d-camera-and-models.md)) |
| `audio` | `<audio>` | `src="track.wav" inTime="0" outTime="..." speed="1.0" keepPitch="true" fadeIn="0" fadeOut="0" loop="false"`, `<gain>`, `<audioEffects>` |
| `model` | `<model>` | `src="mesh.glb" pose="skin"`, `<material>`, `bone.<id>.x/y/z`, `model.dynamics` (see [3d-camera-and-models.md](./3d-camera-and-models.md)) |
| `light` | `<light>` | `type="ambient\|directional\|point"`, `color`, `intensity`, `falloff` (see [3d-camera-and-models.md](./3d-camera-and-models.md)) |

Additional native tags parsed by `scene.cpp`:
- `<embedScene>`: nested precomp/group with inner `<scene>`, masking, and retiming (`speed`, `inTime`, `retimeLength`, `<speedMap>`, `<frame>`, plus inner `<scene precompose="fixedResolution|dynamicResolution" retime="..." retimeIn="..." retimeOut="...">`).
- `<drawing>`: freehand vector brush layer (`strokeLook="alight"` optional).

## 3. Layer Styles: `<gradient>`, `<border>`, `<shadow>`, `<path-stroke>` (`styles.cpp`)

### Gradient Fill (`fillType="gradient"`)
```xml
<shape id="601" startTime="0" endTime="3000" fillType="gradient" s=".rect">
  <transform><location value="540.0,540.0,0.0"/></transform>
  <property name="size" type="vec2" value="540.0,540.0"/>
  <gradient type="linear" startColor="#ffff2e88" endColor="#ff140424" start="0.0,0.0" end="1.0,1.0"/>
</shape>
```
`type` accepts `linear`, `radial`, or `sweep`. `start` and `end` are normalized coordinates.

### Borders and Drop Shadows (`<border>` and `<shadow>`)
Multiple `<border>` tags can stack on one layer; `<shadow>` supports `direction="outside"`:
```xml
<border enabled="true" direction="outside">
  <color value="#ffffffff"/>
  <size value="8.0"/>
  <opacity value="1.0"/>
  <hardness value="1.0"/>
  <offset value="0.0,0.0"/>
</border>
<shadow enabled="true" direction="outside">
  <color value="#ff000000"/>
  <size value="20.0"/>
  <opacity value="0.65"/>
  <hardness value="0.4"/>
  <offset value="0.0,8.0"/>
</shadow>
```
`<border direction>` accepts `inside` (default), `centered`, or `outside`. Every child (`color`, `size`, `opacity`, `hardness`, `offset`) accepts `<kf>` keyframes.

### Vector `<path-stroke>`
```xml
<path-stroke enabled="true" direction="centered" cap="round" join="round" start="none" end="arrow-filled" end-size="1.5">
  <color value="#ffffffff"/>
  <size value="8.0"/>
</path-stroke>
```
- `cap`: `butt`, `round`, or `square`; `join`: `miter`, `round`, or `bevel`; `direction`: `inside`, `centered`, or `outside`.
- `start` and `end` set stroke end-marker styles (`none`, `arrow`, `arrow-hollow`, `arrow-filled`, `t-line`, `square`, `square-filled`, `diamond`, `diamond-filled`, `circle-hollow`, `circle-filled`, `teardrop-hollow`, `teardrop-filled`) scaled by `end-size` (multiplier of stroke width, default `1.0`).
- To animate stroke trim progress (`0.0..1.0`), attach `<effect id="absent.drawingprogress">`.

## 4. `<text>` Rules, Variable Fonts, and Text Effects (`text.cpp`)

1. **Always set `fillType="color"` on `<text>`.** `styles.cpp` skips drawing text fill if `fillType` is omitted.
2. **Sizing units:** by default, `size` is in AM points (`pixel_size = size * 3`). Set `textMetrics="pixel"` to interpret `size` directly as pixels.
3. **Clean outlines:** `<path-stroke>` renders on top of `<text>` fill. Stack an outlined `<text>` layer below an identical fill-only `<text>` layer for crisp readable borders.
4. **Font and layout attributes:** always prefer `.ttf` fonts; convert `.otf`/`.woff` to `.ttf` with `amx font-convert`. For headless CLI rendering, set `_fontPath="/abs/path/font.ttf"` (or `_fontFamily="..."`) and `font="imported?name=<filename>"`. When packaging for the AbsentMotion Android/PC app via `amx pack-project`, `_fontPath`/`_fontFamily` are stripped automatically while `.otf` fonts are auto-converted to `.ttf`, bundled in `fonts/`, and registered in `manifest.json` so the app installs the font with zero warnings. Also supported: `_fontItalic="true"`, `_fontAxes="true"`, `_fontVariation="wght=700,wdth=100"`, `_locale="en"`, `_letterSpacing`, `_lineSpacing`, `align="left|center|right|justify"`, `wrapWidth="<px>"`, plus optional precomputed `<_layout>` child lines.
5. **Text-along-path:** add `pathLayer="<shape_id>"` on `<text>` and attach `<effect id="absent.textpath">`.
6. **All 9 native text effects** (verify params in [effects-catalog.md](./effects-catalog.md)):
   `absent.texttransform`, `absent.textspacing`, `absent.textprogress`, `absent.textrandomizer`, `absent.textshake`, `absent.textblips`, `absent.textpath`, `absent.fontweight`, `absent.timecode`.

## 5. Freehand `<drawing>`, `<paint>`, and `<brushMask>` (`drawing.cpp`)

Freehand strokes work inside a standalone `<drawing>` layer, or attached to any visual layer as `<paint>` (overlay strokes) or `<brushMask on="true" invert="false">` (painted alpha mask):

```xml
<drawing id="650" label="Ink Stroke" startTime="0" endTime="3000" strokeLook="alight">
  <transform><location value="540.0,540.0,0.0"/></transform>
  <stroke type="brush" color="#ffff3399" width="18.0" hardness="0.85"
          points="-200,-50,0.8;0,40,1.0;200,-60,0.6"/>
</drawing>
```

- `type`: `pen` (default), `brush`, `fill`, or `eraser` (optional `fill="true"` closes an eraser polygon).
- `points`: semicolon-separated `x,y,pressure` triplets.
- Optional textured brushes: declare `<brushImage key="k1" png="<base64_png>"/>` and set `brush="true"` with `tip`, `texture`, `minSize`, `curve`, `spacing`, `flow`, `fade`, `grain`, `grainSize`.

## 6. Multi-Contour Vector `<path>` and `<knot>` Morphing (`scene.cpp`)

Custom paths (`s=".path"`) support SVG `d="..."` strings, `fillRule="evenodd"`, multiple `<contour>` boolean shapes (`exclude="true"` applies XOR cutout; default unions), and animated `<knot>` cubic control points (`<p>`, `<in>`, `<out>`):

```xml
<shape id="660" startTime="0" endTime="3000" fillType="color" s=".path">
  <transform><location value="540.0,540.0,0.0"/></transform>
  <fillColor value="#ffe8c58a"/>
  <path fillRule="evenodd" d="M -200 -200 H 200 V 200 H -200 Z">
    <contour exclude="true" d="M -80 -80 H 80 V 80 H -80 Z"/>
  </path>
</shape>
```

Import external `.svg` files with `amx import-svg <file.svg> -o vectors.xml`, search/download 250,000+ free brand and UI SVGs (Spotify, Discord, Fluent UI player controls, Lucide, Logos) via `amx svg-search <query> --download <id> -o icon.svg --to-xml icon.xml`, trace local PNG/JPG logos into high-precision SVG via `amx img-to-svg <img.png> -o out.svg --preset ultra --to-xml out.xml`, and generate `<knot>` morphs with `amx morph`.

## 7. All 7 `<transform>` Channels and Blending / Masking (32 Modes)

Transform channels (static `value="..."` or `<kf t="0..1" v="..." e="..."/>`):
`location` (`x,y,z`), `pivot` (`x,y,z`), `scale` (`sx,sy`), `rotation` (`deg`), `tilt` (`pitchX,yawY`), `skew` (`sx,sy`), `opacity` (`0..1`).

Layer `blending="..."` values (`styles.cpp`):
- Normal & Darken (6): `normal`, `darken`, `multiply`, `color-burn`, `linear-burn`, `darker-color`.
- Lighten (6): `lighten`, `screen`, `color-dodge`, `linear-dodge` (alias `add`), `lighter-color`.
- Contrast (7): `overlay`, `soft-light`, `soft-overlay`, `hard-light`, `vivid-light`, `linear-light`, `pin-light`.
- Inversion & Math (4): `difference` (alias `diff`), `exclusion`, `subtract`, `divide`.
- Component / HSL (4): `hue`, `saturation`, `color`, `luminance` (alias `luminosity`).
- Masking (3): `mask` (`kDstIn`), `exclude` (`kDstOut`), `clipping-mask` (`kSrcATop`).

Group masking CLI (`amx group` / MCP `amx_group_layers`):
- Plain group: `amx group scene.xml -o scene.xml --ids 101,102 --label "Group 1"`
- Group & Mask: add `--mask` (top layer masks layers beneath it inside `<embedScene>`).
- Group & Exclude Mask: add `--exclude`.
- Ungroup: `--ungroup <group_id>`.

## 8. All 67 Built-in Vector Shapes (`shapes.xml`)

Query XML templates with `amx shapes --search <kw>` or `amx shapes --info "<Name>"`.

### Parametric Primitives (`s="..."`, 31 entries)
`.rect` (`size`), `.roundrect` (`size`, `cornerRadius`), `.circle` / `.ellipse` (`size`), `.plus` (`size`, `stemSize`), `.arc` (`startAngle`, `endAngle`, `radius`, `closed`), `.pie` (`startAngle`, `endAngle`, `radius`), `.triangle` (`p1`, `p2`, `p3`, `closed`), `.quad` (`p1..p4`, `closed`), `.penta` (`p1,p2,p4,p5`, `closed`), `.poly` (`sideCount`, `radius`, `offsetAngle`; presets: Polygon, Triangle, Pentagon, Octagon, Decagon), `.star` (`pointCount`, `outerRadius`, `innerRadius`, `offsetAngle`; presets: Star, 4, 6, 8, 12), `.multifoil` (`pointCount`, `outerRadius`, `innerRadius`, `offsetAngle`; presets: Multifoil, 3, 6, 12), `.moon` (`radius`, `offset`), `.teardrop` (`radius`, `tail`, `squeeze`, `tailWidth`), `.stamp` (`size`, `cornerRadius`, `perforationSize`, `perforationSpacing`), `.line` (`p1`, `p2`), `.wideline` (`end`, `lineWidth`), `.arrow` (`end`, `lineWidth`, `headWidth`, `headLength`), `.callout.roundrect` (`size`, `tail`, `cornerRadius`, `tailWidth`), `.path` (`<path>`).

### Procedural Vector Icon Presets (39 entries from `shapes.xml`)
Stamp, Teardrop, Heart, Cloud, Lightning Bolt, Check Mark, X Mark, Ring, Speech Bubble, Shield, House, Bookmark, Flag, Crescent and Star, Sun, Leaf, Seal Burst, Hexagon Outline, Star Outline, Chevron, Double Arrow, Curved Arrow, Parallelogram, Trapezoid, Ticket, Tag, Crown, Eye, Umbrella, Music Note, Droplet Pair, Key, Location Pin, Rounded Play, Pause, Record, Gear, Phone, Panel.

## 9. Effect Flags, Special Sub-Elements, Sprites, Puppet, and `<valueLink>`

- **Effect attributes:** `<effect id="absent...." hidden="false" locallyApplied="false" applyToChildren="false">`. Setting `applyToChildren="true"` on a `<nullobj>` or `<embedScene>` propagates the effect to its children.
- **Tracker paths:** `absent.facetrack` reads `<facepath path="t,x,y,size,..." size="..." w="..." h="..."/>`; `absent.stabilizer` reads `<stabpath path="t,x,y,rot,..." zoom="..."/>`.
- **`<valueLink>`:** drive up to 3 components on any transform or effect property from another layer (`layer`, `component`, `sourceComponent`, `effect`, `kind`, `property`, `multiply`, `add`, `delay`, `fallback`).
- **`absent.spritecontroller`:** configure `directions` (`0=auto4`, `1=auto2`, `2=manual`), `stopped` (`0=lastDir`, `1=idle`), `moveFrom`, and `pixelArt`; define `<spriteState id="..." trigger="idle|left|right|up|down" fps="8" loop="true" flipX="false">` containing `<spriteFrame uri="sheet.png" crop="l,t,r,b"/>` and optional `spriteState` keyframe property.
- **`absent.puppet`:** deform layers with up to 32 pins (`rest1..32`, `pin1..32`, `pinMode1..32` where `0=free`, `1=rotate-scale`, `2=starch`, `falloff`, `sway`).
- **Reusable Elements (`amx element` / MCP `amx_element`):** `list`, `save`, `insert --start-ms <ms>`, and `delete` reusable layer or group templates.

## 10. Multi-Track `<audio>` and All 13 `<audioEffects>` Types

`amx render` mixes every `<audio>` layer automatically (disable with `--no-xml-audio`, or export standalone WAV with `amx audio-mix`). Dynamic `<gain><kf/></gain>` curves, `fadeIn`/`fadeOut` (ms), `speed`, `keepPitch`, `inTime`/`outTime`, and `loop` are supported natively. Search and download free transition/UI sound effects directly with `amx sfx-search "whoosh" --download mixkit:1489 -o assets/whoosh.wav` (Mixkit + 33k BBC SFX, auto-converted to 48kHz stereo WAV).

Add audio FX via `amx layer add-audio-fx <scene.xml> --id <audio_id> --effect <type> --params k=v,...`. Only these 13 `<fx type="...">` values are allowed:

| Type | Parameters and defaults |
| :--- | :--- |
| `eq` | `lowFreq=120`, `lowGain=0`, `mid1Freq=400`, `mid1Gain=0`, `mid1Q=1.0`, `mid2Freq=1500`, `mid2Gain=0`, `mid2Q=1.0`, `mid3Freq=5000`, `mid3Gain=0`, `mid3Q=1.0`, `highFreq=10000`, `highGain=0` |
| `lowpass` | `freq=3500`, `slope=12` |
| `highpass` | `freq=200`, `slope=12` |
| `reverb` | `wet=0.35`, `room=0.6` |
| `echo` | `time=250`, `feedback=0.35`, `level=0.35` |
| `compressor` | `threshold=-18`, `ratio=4`, `attack=10`, `release=100`, `makeup=2` |
| `gate` | `threshold=-45`, `attack=5`, `release=100` |
| `highpitch` | `amount=4` |
| `lowpitch` | `amount=4` |
| `voice` | `pitch=0`, `bass=2`, `treble=2`, `muffle=0`, `reverb=0.15` |
| `vibrato` | `rate=5`, `depth=0.35` |
| `ringmod` | `freq=100` |
| `bassboost` | `amount=8`, `freq=110` |
