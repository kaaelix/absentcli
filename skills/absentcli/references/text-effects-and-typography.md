# Text Effects, Kinetic Typography, and Styling Reference

Every `<text>` layer in AbsentMotion accepts **two layers of effects**:
1. **All 9 dedicated native text animators** (`absent.texttransform`, `absent.textprogress`, `absent.textspacing`, `absent.textrandomizer`, `absent.textshake`, `absent.textblips`, `absent.textpath`, `absent.fontweight`, `absent.timecode`).
2. **Any of the other 242 visual, blur, glow, distort, color, opacity, and 3D effects** in [effects-catalog.md](./effects-catalog.md) (such as `absent.glow`, `absent.softglow`, `absent.deepglow`, `absent.dropshadow`, `absent.longshadow`, `absent.lightsweep`, `absent.wavewarp`, `absent.turbulentdisplace`, `absent.directionalblur`, `absent.radialblur`, `absent.rgbsplit`, `absent.glitch`, `absent.wipe`, `absent.vaporize`, `absent.blockdissolve`, `absent.edgeglow`, `absent.electricedges`, `absent.gradientoverlay`, and `absent.rasterextrude`), plus `<gradient>` fills, `<border>`, `<shadow>`, `<path-stroke>`, and `<embedScene>` masking.

Always set `fillType="color"` on `<text>` (or `fillType="gradient"` with `<gradient>`). Default `size` is in AM points (`pixel_size = size * 3`); set `textMetrics="pixel"` to size directly in pixels.

## 1. Per-Character / Per-Word Kinetic Reveal (`absent.texttransform`)

Animates each letter (`unit="0"`), word (`unit="1"`), or line (`unit="2"`) independently along a sliding range (`start`, `end`, `offset`):

```xml
<text id="301" label="Kinetic Title" startTime="0" endTime="3000" fillType="color" size="24.0" align="center" wrapWidth="900"
      _fontPath="/path/to/font.ttf">
  <transform><location value="540.0,540.0,0.0"/></transform>
  <fillColor value="#ffffffff"/>
  <effect id="absent.texttransform">
    <property name="version" type="choice" value="1"/>
    <property name="start" type="float">
      <kf t="0.00" v="0.0"/>
      <kf t="0.45" v="1.0" e="cubicBezier 0.0 0.58 0.31 1.0"/>
      <kf t="1.00" v="1.0"/>
    </property>
    <property name="end" type="float" value="1.0"/>
    <property name="offset" type="float" value="0.0"/>
    <property name="unit" type="choice" value="0"/>
    <property name="anchorTo" type="choice" value="1"/>
    <property name="position" type="point" value="0.0,45.0"/>
    <property name="rotation" type="angle" value="0.0"/>
    <property name="scaleBy" type="float" value="-0.15"/>
    <property name="alpha" type="float" value="-1.0"/>
    <property name="easeIn" type="float" value="0.0"/>
    <property name="easeOut" type="float" value="0.6"/>
    <property name="overlap" type="float" value="0.4"/>
    <property name="randomOrder" type="switch" value="false"/>
    <property name="style" type="choice" value="1"/>
  </effect>
  <content>KINETIC TITLE</content>
</text>
```

## 2. Typewriter and Directional Reveal (`absent.textprogress`)

Reveals characters or words progressively from `0.0` to `1.0`:

```xml
<effect id="absent.textprogress">
  <property name="start" type="float" value="0.0"/>
  <property name="progress" type="float">
    <kf t="0.00" v="0.0"/>
    <kf t="0.60" v="1.0"/>
    <kf t="1.00" v="1.0"/>
  </property>
  <property name="unit" type="choice" value="0"/>
  <property name="direction" type="choice" value="0"/>
  <property name="appearance" type="choice" value="1"/>
  <property name="softness" type="float" value="0.25"/>
  <property name="distance" type="float" value="32.0"/>
  <property name="style" type="choice" value="0"/>
</effect>
```

## 3. Glitch Scramble Decode (`absent.textrandomizer`)

Scrambles text glyphs into random characters before locking into the final string:

```xml
<effect id="absent.textrandomizer">
  <property name="amount" type="float">
    <kf t="0.00" v="1.0"/>
    <kf t="0.45" v="0.0"/>
    <kf t="1.00" v="0.0"/>
  </property>
  <property name="evolution" type="float">
    <kf t="0.00" v="0.0"/>
    <kf t="0.45" v="12.0"/>
    <kf t="1.00" v="12.0"/>
  </property>
  <property name="charset" type="choice" value="1"/>
  <property name="keepSpaces" type="switch" value="true"/>
  <property name="speed" type="float" value="24.0"/>
</effect>
```

## 4. Tracking Expand, Text Shake, Path Text, Weight, Blips, and Timecode

- **Animated letter and line spacing (`absent.textspacing`):** keyframe `letterspacing` (`float`, e.g., `0.0` to `0.35`) and `linespacing` (`float`, default `1.0`).
- **Per-letter jitter/bounce (`absent.textshake`):** set `amount` (`float`), `speed` (`float`), `spread` (`angle`), `rotation` (`angle`), `tilt` (`angle`), `unit` (`0`=letter, `1`=word).
- **Curved, circular, or custom-shape text (`absent.textpath`):** attach `absent.textpath` (`shape`, `position`, `align`, `rotate`, `start`/`control1`/`control2`/`end` bezier or `center`/`radius` circle). To follow an existing `<shape>` layer's vector path, also set `pathLayer="<shape_id>"` on `<text>`.
- **Variable font weight animation (`absent.fontweight`):** set `_fontAxes="true"` on `<text>` with a variable `.ttf` font and keyframe `<property name="weight" type="float"/>` (`100..900`).
- **Character voice blips (`absent.textblips`):** synced retro dialogue/typewriter reveal (`voice`, `speed`, `reveal`).
- **Live timecode / counter (`absent.timecode`):** formats running clock/frame counters (`format`, `source`, `offset`, `speed`).

## 5. General Visual and 3D Effects on `<text>`

Combine `<text>` freely with any verified effect from [effects-catalog.md](./effects-catalog.md):

| Look | Verified effects and setup |
| :--- | :--- |
| Crisp outlined text | Two stacked `<text>` layers: bottom layer with `<path-stroke direction="centered">` + optional `absent.dropshadow`, top layer with pure `<fillColor>` (prevents stroke painting over fill). |
| Neon glow text | `absent.glow` (`radius=22`, `alpha=0.85`, `color="#ffff2299"`, `blendMode=2`) or `absent.deepglow` / `absent.softglow`. |
| Metallic light sheen | `absent.lightsweep` (keyframe `position` from `-0.4` to `1.4`, `angle=25`, `width=110`, `softness=80`, `intensity=1.2`). |
| Long flat poster shadow | `absent.longshadow` (`angle=45`, `reach=220`, `alpha=0.6`, `fade=0.5`). |
| 3D extruded solid text | `absent.rasterextrude` (`rotX=-18`, `rotY=-25`, `depth=0.25`, `interior="#ff303848"`, `shading=0.65`) inside `<scene depthOrder="true">`, optionally paired with `<light>`. |
| Dissolve / dust / wipe | `absent.wipe` (keyframe `end` `0 -> 1` with `feather=0.15`), `absent.vaporize` (keyframe `progress` `0 -> 1`), or `absent.blockdissolve`. |
| Liquid / glitch / kinetic blur | `absent.wavewarp` or `absent.turbulentdisplace`, `absent.rgbsplit` + `absent.glitch`, or `absent.directionalblur` / `absent.motionblur` during fast slides. |
| Masked text reveal | Place `<text>` and a rectangle `<shape>` mask inside an `<embedScene>` (`amx group --mask`) and animate the text sliding into the visible box. |

## 6. Typography Restraint and Non-Latin Scripts (CJK, Arabic, Hebrew)

- Cap any project at **2 font families** and **3 clear size/weight roles**; avoid coloring one random word per line or stacking tracked ALL-CAPS eyebrow labels above every lyric card.
- For Japanese, Korean, Chinese, Arabic, Persian, or Hebrew lyrics/quotes, follow Section 7 of [creative-direction-and-anti-slop.md](./creative-direction-and-anti-slop.md): bundle a script-native `.ttf` (`amx fonts --fetch`), keep `font_italic=false`, keep `letter_spacing=0` on Arabic so cursive joins never split, and increase `line_spacing` (`1.25..1.7`) so diacritics, descenders, and full-em CJK glyphs never clip.
