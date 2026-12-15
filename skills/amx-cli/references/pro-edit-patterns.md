# Pro Editor Patterns and Study Recipes (AbsentMotion Native XML)

This reference distills verified production patterns from real 60fps AbsentMotion velocity edits into clean, reusable native XML architectures. All layer, group, and CC labels use functional technical names, and every effect ID matches [effects-catalog.md](./effects-catalog.md).

Two cleaned, study-ready XML scenes demonstrating these blocks together are stored at [examples/velocity_edit_study.xml](../examples/velocity_edit_study.xml) (2D velocity chain, 3-layer CC, exclude shutter) and [examples/camera3d_kinetic_study.xml](../examples/camera3d_kinetic_study.xml) (chained 3D camera, multi-null Z-dolly, kinetic typography, elastic 3D flip, directional streaks, posterize cadence).

## 1. Keyframe Easing Attachment Rule (`scene.cpp:196`)

AbsentMotion evaluates `Ease(b.easing, ...)` where `a = keys[i]` and `b = keys[i + 1]`. Place the `e="..."` curve on the **destination keyframe `b`** (`kf[i + 1]`), never only on `kf[0]`:

```xml
<scale>
  <kf t="0.00000" v="1.0,1.0"/>
  <!-- Arrive curve controls 0.0 -> 0.5 -->
  <kf t="0.50000" v="1.39,1.39" e="cubicBezier 0.01 0.52 0.51 1.0"/>
  <!-- Depart curve controls 0.5 -> 1.0 -->
  <kf t="1.00000" v="1.0,1.0" e="cubicBezier 0.49 0.0 0.99 0.48"/>
</scale>
```

## 2. Three-Layer Pro Color Correction Stack (Adjustment Layers)

Instead of tinting individual clips, stack three top-level `<shape s=".rect">` Adjustment Layers using `absent.backdrop` (`mix=0`, `mask=true`, `spill=true`):

### Layer A: `CC_Base_Color_Replace_Sharpen` (`blending="normal"`)
Balances color accents, pulls back excessive saturation (`0.50`, where `1.0` is neutral), and adds subtle edge crispness (`absent.sharpen` uses `sharpness`, not `strength`):

```xml
<shape id="901" label="CC_Base_Color_Replace_Sharpen" startTime="0" endTime="15000" fillType="color" s=".rect">
  <transform><location value="540.0,540.0,0.0"/></transform>
  <fillColor value="#ffffffff"/>
  <property name="size" type="vec2" value="540.0,540.0"/>
  <effect id="absent.backdrop">
    <property name="mix" type="float" value="0.0"/>
    <property name="mask" type="switch" value="true"/>
    <property name="spill" type="switch" value="true"/>
  </effect>
  <effect id="absent.replacecolor">
    <property name="source" type="color" value="#ff1214ff"/>
    <property name="target" type="color" value="#ff294562"/>
    <property name="tolerance" type="float" value="1.4"/>
    <property name="softness" type="float" value="0.7"/>
    <property name="alpha" type="float" value="1.0"/>
    <property name="lockLuminance" type="switch" value="true"/>
    <property name="choke" type="float" value="2.0"/>
    <property name="match" type="choice" value="1"/>
  </effect>
  <effect id="absent.saturationvibrance">
    <property name="saturation" type="float" value="0.50"/>
    <property name="vibrance" type="float" value="1.0"/>
  </effect>
  <effect id="absent.sharpen">
    <property name="sharpness" type="float" value="0.11"/>
    <property name="radius" type="float" value="1.0"/>
    <property name="style" type="choice" value="1"/>
  </effect>
</shape>
```

### Layer B: `CC_Darken_Shadow_Channel_Remap` (`blending="darken"`)
Deepens shadow blacks (`offset=-0.03`, `gamma=0.96`, `soft=true`) and applies a restrained RGB channel tint (`absent.channelremap`):

```xml
<shape id="902" label="CC_Darken_Shadow_Channel_Remap" startTime="0" endTime="15000" fillType="color" blending="darken" s=".rect">
  <transform><location value="540.0,540.0,0.0"/></transform>
  <fillColor value="#ffffffff"/>
  <property name="size" type="vec2" value="540.0,540.0"/>
  <effect id="absent.backdrop">
    <property name="mix" type="float" value="0.0"/>
    <property name="mask" type="switch" value="true"/>
    <property name="spill" type="switch" value="true"/>
  </effect>
  <effect id="absent.exposure">
    <property name="stops" type="float" value="0.0"/>
    <property name="offset" type="float" value="-0.03"/>
    <property name="gamma" type="float" value="0.96"/>
    <property name="soft" type="switch" value="true"/>
  </effect>
  <effect id="absent.saturationvibrance">
    <property name="saturation" type="float" value="1.0"/>
    <property name="vibrance" type="float" value="1.0"/>
  </effect>
  <effect id="absent.channelremap">
    <property name="r" type="choice" value="0"/>
    <property name="g" type="choice" value="4"/>
    <property name="b" type="choice" value="3"/>
    <property name="a" type="choice" value="4"/>
  </effect>
</shape>
```

### Layer C: `CC_Screen_Horizontal_Bloom_Vignette` (`blending="screen"`, `opacity="0.795"`)
Produces anamorphic horizontal highlight haze without muddying the center: directional streak (`absent.directionalblur`) -> soft edge mask (`absent.vignette`) -> horizontal phase wrap (`absent.offset`) -> soft diffusion (`absent.gaussianblur`):

```xml
<shape id="903" label="CC_Screen_Horizontal_Bloom_Vignette" startTime="0" endTime="15000" fillType="color" blending="screen" s=".rect">
  <transform><location value="540.0,540.0,0.0"/><opacity value="0.795"/></transform>
  <fillColor value="#ffffffff"/>
  <property name="size" type="vec2" value="540.0,540.0"/>
  <effect id="absent.backdrop">
    <property name="mix" type="float" value="0.0"/>
    <property name="mask" type="switch" value="true"/>
    <property name="spill" type="switch" value="true"/>
  </effect>
  <effect id="absent.directionalblur">
    <property name="blurLength" type="float" value="1080.0"/>
    <property name="angle" type="angle" value="0.0"/>
    <property name="spread" type="choice" value="1"/>
  </effect>
  <effect id="absent.vignette">
    <property name="extent" type="float" value="1.0"/>
    <property name="rounding" type="float" value="0.0"/>
    <property name="feather" type="float" value="0.73"/>
    <property name="strength" type="float" value="1.0"/>
    <property name="tint" type="float" value="1.0"/>
    <property name="color" type="color" value="#ff000000"/>
    <property name="punch" type="switch" value="false"/>
    <property name="style" type="choice" value="1"/>
  </effect>
  <effect id="absent.offset">
    <property name="offset" type="vec2" value="540.0,0.0"/>
    <property name="seamFeather" type="float" value="0.0"/>
    <property name="mask" type="switch" value="false"/>
    <property name="style" type="choice" value="1"/>
  </effect>
  <effect id="absent.gaussianblur">
    <property name="strength" type="float" value="0.655"/>
  </effect>
</shape>
```

## 3. Alternating Velocity Clip Chain (`absent.tiles` + `absent.motionblur` + `absent.exposure`)

Every clip in a high-energy velocity chain pairs three lightweight native effects:
1. **`absent.tiles`** (`zoom=1.0`, `mirror=true`, `sizing=2`, `sampleInset=0.875`) to prevent black edge gaps during zooms, slides, and bounces.
2. **`absent.motionblur`** (`tune=1.5`, `position=true`, `scale=true`, `rotation=true`) so blur scales automatically with transform velocity.
3. **Subtle rhythmic `absent.exposure`** (`stops`: `+0.25` on cut entry -> `0.0` at midpoint `e="cubicBezier 0.0 0.0 0.0 1.0"` -> `-0.50` into the next cut, `soft=true`). That gentle `+0.25 -> 0.0 -> -0.50` dip gives clean beat punctuation without blinding pure-white flashes on every cut.
4. **Alternating `scale` phase across consecutive clips:**
   - Odd clips: `1.0 -> 1.39` (`t=0.5`, arrive `0.01 0.52 0.51 1.0`) `-> 1.0` (`t=1.0`, depart `0.49 0.0 0.99 0.48`).
   - Even clips: `1.39 -> 1.0` (`t=0.5`, arrive `0.01 0.52 0.51 1.0`) `-> 1.39` (`t=1.0`, depart `0.49 0.0 0.99 0.48`).
5. **Drop-entry vertical impact bounce (`absent.oscillate`):** on the first clip after a drop, add `absent.oscillate` (`angle=90`, `frequency=3.86`, `magnitude` `630.0 -> 0.0` with `e="cubicBezier 0.0 1.0 0.0 1.0"`).

## 4. Short Adjustment-Layer Beat Impact Hits (66ms to 100ms)

Rather than animating distortion directly inside every clip, drop short full-frame `absent.backdrop` shapes right across beat boundaries:

| Technical layer name | Duration | Effects and key settings | Visual role |
| :--- | :--- | :--- | :--- |
| `Hit_Adjustment_Circular_Ripple` | 500ms | `absent.backdrop` + `absent.circularripple` (`frequency` `5.72 -> 1.0`, `strength` `0.04 -> 0.0`, `radius=0.8`) | Shockwave ripple on drop impact |
| `Hit_Adjustment_Turbulent_Glitch` | 82ms | `absent.backdrop` + `absent.turbulentdisplace` (`strength=0.25`, `evolution=0.16`, `scale=0.88`, `stretch=0.07,1.0`, `singleAxis=true`) | 5-frame horizontal liquid glitch slice |
| `Hit_Adjustment_Bulge_Punch` | 99ms | `absent.backdrop` + `absent.bulge` (`amount=0.5`, `radius=2.5`) | Optical lens punch before climax |
| `Hit_Adjustment_Stretch_Invert_Strobe` | 3x 84ms (50ms stagger) | `absent.backdrop` + `absent.stretchaxis` (`angle=0` then `90`, `scale=2.02 / 4.14 / 2.87`) + `absent.invert` (`1,1,1`) on hits 1 and 3 | Rapid alternating stretch-and-invert beat stutter |
| `Accent_Dual_Half_Wipe_Left/Right` | 2x 66ms (50ms stagger) | Solid `.rect` with `absent.wipe` (`start=0.5`, `end=1.0`), flipped X (`scale="-5.4,5.4"` vs `"5.4,5.4"`) | Crisp opposing half-screen flash bars across cut |
| `Overlay_Strobe_Outro_Blink_Flicker` | 780ms | Solid `.rect` fading `opacity 1.0 -> 0.0` (`e="cubicBezier 0.42 0.0 1.0 1.0"`) + `absent.blink` (`frequency=2.0`) + `absent.flicker` (`speed=10.0`, `intensity=0.75`) | High-energy strobe fade-out |

## 5. Rotating Exclude-Mask Shutter Group (`Group_Exclude_Mask_Rotating_Shutter`)

Uses `<embedScene>` with an inner `blending="exclude"` shape to create a rotating graphic shutter that opens and closes over live footage:

```xml
<embedScene id="450" label="Group_Exclude_Mask_Rotating_Shutter" startTime="8950" endTime="9862" speed="1.15">
  <transform>
    <location value="540.0,540.0,0.0"/>
    <scale value="1.36,1.36"/>
    <rotation>
      <kf t="0.00000" v="-90.0"/>
      <kf t="0.51668" v="0.0" e="cubicBezier 0.42 0.0 1.0 0.0"/>
      <kf t="1.00000" v="90.0" e="cubicBezier 0.0 1.0 0.58 1.0"/>
    </rotation>
  </transform>
  <scene width="1080" height="1080" fps="60" totalTime="1049" precompose="dynamicResolution" bgcolor="#00000000">
    <shape id="451" label="Shutter_Outer_Plate" startTime="0" endTime="1049" fillType="color" s=".rect">
      <transform><location value="540.0,540.0,0.0"/></transform>
      <fillColor>
        <kf t="0.00000" v="#ff000000"/>
        <kf t="0.51668" v="#ffffffff" e="cubicBezier 0.42 0.0 1.0 1.0"/>
        <kf t="1.00000" v="#ff000000" e="cubicBezier 0.0 0.0 0.58 1.0"/>
      </fillColor>
      <property name="size" type="vec2" value="540.0,540.0"/>
    </shape>
    <shape id="452" label="Shutter_Center_Exclude_Window" startTime="0" endTime="1049" fillType="color" blending="exclude" s=".rect">
      <transform><location value="540.0,540.0,0.0"/></transform>
      <fillColor value="#ffffffff"/>
      <property name="size" type="vec2">
        <kf t="0.00000" v="540.0,540.0"/>
        <kf t="0.51668" v="108.0,540.0" e="cubicBezier 0.42 0.0 1.0 1.0"/>
        <kf t="1.00000" v="540.0,540.0" e="cubicBezier 0.0 0.0 0.58 1.0"/>
      </property>
    </shape>
  </scene>
</embedScene>
```

The outer plate flashes black -> white -> black while the inner `blending="exclude"` cutout narrows from full frame (`540`) to a vertical slit (`108`) and back open as the whole `<embedScene>` spins `-90 -> 0 -> +90` degrees.

## 6. Chained 3D Camera Rig, Multi-Null Z-Dolly, and Kinetic Typography (`1440x1080`, `60fps`)

For 3D typography and spatial motion graphics, separate global sway, X/Y pans, and Z-dolly pushes across chained `<nullobj>` parents instead of stacking dense keyframes on a single `<camera>`. Full self-contained XML lives at [examples/camera3d_kinetic_study.xml](../examples/camera3d_kinetic_study.xml).

### A. Multi-Null 3D Camera Relay Chain (`depthOrder="true"`)

Enable `depthOrder="true"` on `<scene>` and `threeD="true"` on every 2D layer positioned in Z-space (`z` spanning `-500` to `+900`):

```xml
<!-- Root ambient sway null (carries continuous micro-float) -->
<nullobj id="200" label="Camera_Rig_Root_Sway" startTime="0" endTime="4000">
  <transform><location value="0.0,0.0,0.0"/></transform>
  <effect id="absent.swing">
    <property name="freq" type="float" value="0.75"/>
    <property name="angle1" type="angle" value="-3.0"/>
    <property name="angle2" type="angle" value="3.0"/>
    <property name="phase" type="float" value="0.0"/>
    <property name="wave" type="choice" value="0"/>
    <property name="style" type="choice" value="0"/>
  </effect>
  <effect id="absent.oscillate">
    <property name="direction" type="choice" value="0"/>
    <property name="angle" type="angle" value="90.0"/>
    <property name="frequency" type="float" value="1.1"/>
    <property name="magnitude" type="float" value="16.0"/>
    <property name="wave" type="choice" value="0"/>
    <property name="phase" type="float" value="0.0"/>
  </effect>
</nullobj>

<!-- Beat 1 relay: crisp X pan into the first headline plane -->
<nullobj id="201" parent="200" label="Camera_Relay_X_Pan" startTime="0" endTime="1600">
  <transform>
    <location>
      <kf t="0.00000" v="-680.0,0.0,0.0"/>
      <kf t="1.00000" v="0.0,0.0,0.0" e="cubicBezier 0.0 0.0 0.0 1.0"/>
    </location>
  </transform>
</nullobj>

<!-- Beat 2 relay: vertical drop + Z dolly toward deep background plane -->
<nullobj id="202" parent="201" label="Camera_Relay_Y_Z_Dolly" startTime="1200" endTime="2800">
  <transform>
    <location>
      <kf t="0.00000" v="0.0,0.0,0.0"/>
      <kf t="1.00000" v="0.0,260.0,480.0" e="cubicBezier 0.0 1.33 0.58 1.0"/>
    </location>
  </transform>
</nullobj>

<!-- Active perspective camera attached to the tail of the null chain -->
<camera id="203" parent="202" label="Camera_3D_Main" startTime="0" endTime="4000" type="perspective">
  <fov value="45.0"/>
  <transform>
    <location value="720.0,540.0,-1250.0"/>
    <rotation value="0.0"/>
    <tilt value="0.0,0.0"/>
  </transform>
</camera>
```

Switch to a fresh `<camera>` (`Camera_3D_Section_2`) with a new null chain on major music section cuts instead of rewinding the first camera across 2000px of Z-space.

### B. Kinetic Typography (`absent.texttransform` + `absent.longshadow` + `absent.motionblur`)

Place headlines on staggered Z-planes (`threeD="true"`, `fillType="color"`) so camera Z-dollies create real 3D parallax between foreground words, midground frames, and background stripes:

- **`absent.texttransform`**: animate `end` from `0.06` to `1.0` (`e="cubicBezier 0.0 0.0 0.0 1.0"`) with `unit="0"` (per character), `position="0.0,36.0"`, `scaleBy="-0.2"`, `alpha="-1.0"`.
- **`absent.longshadow`**: `angle="45.0"`, `reach="96.0"`, `color="#ff0c1020"`, `alpha="0.55"`, `fade="0.6"`, `samples="20"` (keep `samples` around `16-24` for fast CPU renders).
- **`absent.motionblur`**: `tune="1.2"`, `position="true"`, `scale="true"`, `rotation="true"`.

### C. Elastic 3D Flip, Trim Paths, Directional Streaks, and Posterize Cadence

| Technique | Verified `absent.*` ID and exact parameters | Timing and easing recipe |
| :--- | :--- | :--- |
| Elastic 3D card turn | `absent.flip` (`rotY`, `axis`, `perspective="0.55"`, `shading="0.55"`) | `rotY`: `0.0 -> 22.3` (`e="elastic 0.48 1.0 0.0 1.0"`), return `22.3 -> 0.0` (`e="reverse elastic 0.48 1.0 0.0 0.50"`) |
| Animated line connector | `absent.drawingprogress` (`start="0.0"`, `end`, `style="1"`) on stroked `.rect` or `<path>` | `end`: `0.0 -> 1.0` (`e="cubicBezier 0.25 0.0 0.15 1.0"`) |
| Mirrored streak cuts | `absent.linearstreaks` (`angle="0.0"`, `reach`, `alpha="0.9"`, `mode="0"`) on `absent.backdrop` or clip | Entry `reach`: `64.0 -> 0.0` (`e="cubicBezier 0.0 1.0 0.58 1.0"`); exit `0.0 -> 64.0` (`e="cubicBezier 0.42 0.0 1.0 0.0"`) |
| Stop-motion cadence hold | `absent.backdrop` + `absent.timequant` (`fps="12.0"`, `style="1"`) | Drop over a 1-2 beat phrase for stepped anime motion while audio stays continuous |
| Impact shake settle | `absent.autoshake` (`magnitude`, `frequency="4.0"`, `angle="45.0"`) | `magnitude`: `40.0 -> 0.0` (`e="cubicBezier 0.0 0.0 0.0 1.0"`) over the first 250ms after impact |
| Diagonal stripe wipe | `absent.stripes` (`count="12.0"`, `width`, `angle="45.0"`, `color="#ffffffff"`) | `width`: `1.0 -> 0.0` (`e="cubicBezier 1.0 0.0 0.0 1.0"`) as a sharp graphic reveal |
