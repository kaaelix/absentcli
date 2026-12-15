# Motion Transitions Playbook

Motion transitions in AbsentMotion combine mirrored Keyflow curves ([keyflow-and-motion.md](./keyflow-and-motion.md)), edge-safe tiling (`absent.tile`), velocity blurs, 3D transforms, and masking. Every effect ID below is verified in [effects-catalog.md](./effects-catalog.md).

## Critical Edge Rule: Seamless Mirror Edges (`absent.tiles` vs `absent.tile`)

When sliding, zooming out, rotating, or shaking a clip, black gaps appear at canvas edges unless you attach edge mirroring. Preferred standard for Alight Motion style velocity cuts is **`absent.tiles`** (`zoom="1.0"`, `mirror="true"`):

```xml
<effect id="absent.tiles">
  <property name="zoom" type="float" value="1.0"/>
  <property name="offset" type="float" value="0.0"/>
  <property name="mirror" type="switch" value="true"/>
  <property name="vertical" type="switch" value="false"/>
  <property name="angle" type="angle" value="0.0"/>
  <property name="sizing" type="choice" value="2"/>
  <property name="sampleInset" type="float" value="0.875"/>
</effect>
```

If using the simpler 3-param **`absent.tile`**, always override its default `scale="0.5"` to `scale="1.0"` with `mirror="true"` so the layer does not shrink into a 2x2 grid. Place `absent.tiles` / `absent.tile` **before** `absent.motionblur` or directional/radial blur effects.

## 1. Whip Pan / Slide Transition

Clip A accelerates off one side; Clip B enters from the opposite side with the 180-degree mirrored curve (`whip`: depart `0.90 0.0 1.0 0.0` <-> arrive `0.0 1.0 0.10 1.0`).

- **Clip A (last 180-240ms before cut):**
  - `<location>` moves from center `(540, 540, 0)` to `(1620, 540, 0)` using `e="cubicBezier 0.9 0.0 1.0 0.0"`.
  - `absent.tile` (`scale=1.0`, `mirror=true`).
  - `absent.directionalblur` (`angle=0`, `blurLength` ramps `0 -> 90` into the cut) or `absent.motionblur` (`tune=1.2`).
- **Clip B (first 180-240ms after cut):**
  - `<location>` moves from `(-540, 540, 0)` to `(540, 540, 0)` using `e="cubicBezier 0.0 1.0 0.1 1.0"`.
  - `absent.tile` (`scale=1.0`, `mirror=true`).
  - `absent.directionalblur` (`angle=0`, `blurLength` decays `90 -> 0`).

Change axis to `(540, -540)` / `(540, 1620)` and `angle=90` for vertical whip-up/whip-down cuts.

## 2. Zoom-In / Zoom-Out Velocity Warp Transition

Standard AMV/edit velocity cut:
- **Clip A exit (last 160-240ms):**
  - `<scale>` `1.0,1.0 -> 1.65,1.65` (zoom-in) or `1.0,1.0 -> 0.55,0.55` (zoom-out with `absent.tile` `scale=1.0, mirror=true`) using `silk` (`0.69 0.0 1.0 0.42`) or `whip` (`0.9 0.0 1.0 0.0`).
  - `absent.radialblur` (`center=0.5,0.5`, `zoom` ramps `0.0 -> 0.35`, `adaptive=true`, `style=1`).
  - Optional warp punch: `absent.bulge` (`amount` ramps `0.0 -> 0.35` on zoom-in or `0.0 -> -0.35` on zoom-out).
- **Clip B entry (first 160-240ms):**
  - Match the motion direction: if Clip A zoomed **in** (`1.0 -> 1.65`), Clip B enters zoomed **out** (`0.65 -> 1.0` with `absent.tile` `scale=1.0, mirror=true`) using mirrored arrive curve (`0.0 0.58 0.31 1.0`) so velocity flows forward continuously.
  - `absent.radialblur` decays `0.32 -> 0.0`.
- **Cross-dissolve variant:** overlap Clip A and Clip B by 4-6 frames (`160-200ms`) and crossfade `<opacity>` `1 -> 0` / `0 -> 1` at the radial blur peak (no tile needed if both stay `>= 1.0` scale).

## 3. Spin / Whip-Rotate Transition

- **Clip A exit:** `absent.tile` (`scale=1.0`, `mirror=true`) + `<rotation>` `0 -> 90` (or `0 -> 180`) with `e="cubicBezier 0.87 0.0 1.0 1.0"` (`sharp`) + `absent.spinblur` (`sweep` `0 -> 28`).
- **Clip B entry:** `absent.tile` (`scale=1.0`, `mirror=true`) + `<rotation>` `-90 -> 0` with mirrored arrive `e="cubicBezier 0.0 0.0 0.13 1.0"` + `absent.spinblur` (`sweep` `28 -> 0`).

## 4. 3D Flip, Card Turn, and Page Curl Transitions

- **Native 3D Tilt Flip (in `<scene depthOrder="true">` with `<camera>`):**
  - Set `threeD="true"` on both clips.
  - Clip A `<tilt>` yaw `0,0 -> 0,90` (`whip` depart); hard cut at 90 degrees; Clip B `<tilt>` yaw `0,-90 -> 0,0` (`whip` arrive).
- **Single-layer 3D Flip Effect (`absent.flip`):** keyframe `rotY` (`0 -> 90` on Clip A, `-90 -> 0` on Clip B) with `perspective=0.5`, `shading=0.5`.
- **3D Page Curl (`absent.pagecurl`):** place Clip A above Clip B and keyframe `progress` `0.0 -> 1.0` (`angle=38`, `radius=0.12`, `shadow=0.7`) to peel Clip A away revealing Clip B.

## 5. 3D Camera Z-Dolly / Fly-Through Transition

In `<scene depthOrder="true">` with a `<camera>` parented to a `<nullobj>` (`amx rig --type camera3d`):
1. Place Clip A at `location="540,540,0"` (`threeD="true"`) and Clip B behind it at `location="540,540,900"` (`threeD="true"`).
2. Keyframe the camera Null's Z position forward through Clip A (`z: -1250 -> 200 -> 900`) with mirrored Keyflow curves, fading Clip A opacity to `0` as the camera passes `z=0`.
3. Enable `<focus-blur enabled="true">` on `<camera>` for natural depth-of-field rack focus between planes.

## 6. Shape Portal, Mask Wipe, and Dissolve Transitions

- **Expanding PiP / Portal Cut:** place a preview `<shape fillType="media">` of Clip B (or solid `#ff000000` wipe shape) on top of Clip A during the last 320ms, animating `<scale>` from `0.20,0.20` to `1.02,1.02` with `e="cubicBezier 0.9 0.0 1.0 0.0"`, then hard cut to full Clip B on the next frame.
- **Custom Mask Reveal (`<embedScene>`):** group Clip B with any vector shape (`.circle`, `.star`, `.rect`, or an `amx morph` animated `<path>`) using `amx group scene.xml -o scene.xml --ids <clipB>,<maskShape> --mask` and scale/wipe the mask shape open.
- **Shader Wipes and Dissolves:** place Clip A above Clip B and animate:
  - `absent.wipe`: `end` `1.0 -> 0.0` (or `start` `0.0 -> 1.0`) with `angle` and `feather=0.08`.
  - `absent.blockdissolve`: `strength` `0.0 -> 1.0` (`blockSize=16`).
  - `absent.vaporize`: `progress` `0.0 -> 1.0` (`driftAngle=-90`, `driftDistance=50`).

## 7. Beat Flash, Elastic Squeeze/Stretch, and Glitch Cuts

Keep impact hits short (**3 to 6 frames**):
- **White Exposure Flash:** either a 4-10 frame `#ffffffff` full-frame `<shape>` decaying `<opacity>` `0.95 -> 0.0` with fast ease-out, or `absent.exposure` (`stops` `1.8 -> 0.0` on Clip B entry).
- **Elastic Stretch / Squeeze Snap:** animate `absent.stretch` (`span` `0 -> 35 -> 0`, `cutAngle=0|90`) or `absent.squeeze` (`amount` `0 -> 0.45 -> 0`) across the cut.
- **Glitch / Tile-Shift Cut:** animate `absent.tileshift` (`strength` `0 -> 0.25 -> 0`) + `absent.rgbsplit` (`strength` `0 -> 0.10 -> 0`) + `absent.glitch` (`intensity` `0 -> 0.5 -> 0`) for 3-5 frames spanning the cut.

## 8. Continuous Null-Chained Relay Motion and Motion Blur

To eliminate dead pauses between consecutive cuts:
1. Parent Clip A to `Null A` and Clip B to `Null B`, and parent both Nulls to a `Master Sway Null` (generated via `amx rig --type velocity`).
2. Put a dual-phase curve (`amx keyflow silk --dual-phase`) on each clip Null so the arrival settle flows seamlessly into the next departure acceleration without sitting static for 15 frames.
3. Add `absent.motionblur` (`tune=1.0`, `position=true`, `scale=true`, `rotation=true`) to layers driven by fast transforms, or `absent.shutterblur` (`shutter=180`, `samples=8`) / render-time `--shutter-samples 4` for true temporal motion blur.
