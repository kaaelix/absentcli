# Keyflow, Easing, Rigs, and Motion Reference

AbsentMotion evaluates animation curves from normalized keyframe timestamps inside each layer's `[startTime, endTime]` window. This file documents every easing curve, Keyflow preset, dual-phase transition, speedramp, beat-link generator, camera/null rig, motion preset, and tracking workflow in `absentcli`.

## 1. Normalized Keyframe Time (`t`)

Every `<kf>` element uses normalized time `t` in `[0.0, 1.0]` relative to its own layer duration, never absolute milliseconds:

```text
t = (target_ms - layer_start_ms) / (layer_end_ms - layer_start_ms)
```

Example: on a layer with `startTime="2000" endTime="4000"`, a keyframe at `2500ms` has `t="0.25000"`.
AbsentMotion's `scene.cpp` evaluates `Ease(b.easing, ...)` between `a = keys[i]` and `b = keys[i + 1]`. Place the easing attribute `e="..."` on the **destination keyframe `b`** (`kf[i + 1]`), not on `kf[0]`.

## 2. All 7 Easing Types (`easing.cpp`)

The `e` attribute supports 7 native curve types, an optional `reverse ` prefix, and optional channel-level looping attributes.

| Curve syntax | Purpose |
| :--- | :--- |
| `cubicBezier x1 y1 x2 y2` | Standard velocity curve. `x1, x2` stay in `[0, 1]`; `y1, y2` may exceed `[0, 1]` for overshoot. |
| `elastic amplitude period ...` | Spring oscillation with overshoot around the target value. |
| `bounce bounciness ...` | Decaying floor bounce. |
| `cyclic cycles ...` | Repeating wave over the segment. |
| `random seed ...` | Deterministic stepped random jitter. |
| `step count ...` | Quantized stair-step hold. |
| `elasticStep count magnitude ...` | Stair-step transitions with elastic overshoot per step. |

Prefixing `reverse ` inverts any curve (for example `e="reverse bounce 0.6"`).

### Runtime Channel Looping

Attach `loop` and optional `loopPause` (normalized pause fraction) to any `<transform>` channel or `<property>` block:

```xml
<scale loop="pingpong" loopPause="0.05">
  <kf t="0.0" v="1.0,1.0"/>
  <kf t="1.0" v="1.15,1.15" e="cubicBezier 0.68 0.0 1.0 0.49"/>
</scale>
```

CLI helper: `amx layer loop <scene.xml> --id <id> --prop scale --loop-mode repeat|pingpong|off --pause-ms 100`.

## 3. 180-Degree Mirrored Keyflow

A cut between two shots keeps continuous velocity when Clip B's arrive curve is the 180-degree rotation of Clip A's depart curve:

```text
depart = (x1, y1, x2, y2)
arrive = (1 - x2, 1 - y2, 1 - x1, 1 - y1)
```

If Clip A departs with `cubicBezier 0.69 0.0 1.0 0.42` (slow start, sharp acceleration into the cut), Clip B arrives with `cubicBezier 0.0 0.58 0.31 1.0` (fast entry at the cut, smooth deceleration into the hold).

### Built-in Curve Bank (48 Cubic-Bezier Presets + 3 Native 3D Spring/Bounce Curves)

Query any preset or list by category offline using `amx keyflow [--group velocity|3d|easings]` or MCP `amx_keyflow_mirror`. CamelCase names (such as `easeOutBack` or `easeInOutExpo`) resolve automatically.

#### Group 1: Core Velocity & AM Graph Curves (11)

| Preset | Depart `(x1, y1, x2, y2)` | Mirrored Arrive `(1-x2, 1-y2, 1-x1, 1-y1)` | Motion character |
| :--- | :--- | :--- | :--- |
| `silk` | `0.69 0.0 1.0 0.42` | `0.0 0.58 0.31 1.0` | Smooth acceleration into cut, clean settle |
| `whip` | `0.90 0.0 1.0 0.0` | `0.0 1.0 0.10 1.0` | Extreme late snap for whip pans and hard zooms |
| `ballad` | `0.68 0.0 1.0 0.30` | `0.0 0.70 0.32 1.0` | Slow lyrical drift with firm handoff |
| `smooth` | `0.68 0.0 1.0 0.49` | `0.0 0.51 0.32 1.0` | General-purpose balanced AM graph |
| `ripple` | `0.51 0.0 1.0 0.69` | `0.0 0.31 0.49 1.0` | Broad mid-range velocity sweep |
| `punch` | `0.71 0.0 1.0 0.51` | `0.0 0.49 0.29 1.0` | Heavy beat-hit ramp |
| `snap` | `0.82 0.0 1.0 1.0` | `0.0 0.0 0.18 1.0` | High-acceleration sudden snap |
| `sharp` | `0.87 0.0 1.0 1.0` | `0.0 0.0 0.13 1.0` | Tighter version of `snap` |
| `streak` | `0.42 0.0 1.0 0.0` | `0.0 1.0 0.58 1.0` | Long build into sharp exit |
| `elastic` | `0.60 -0.18 1.0 0.35` | `0.0 0.65 0.40 1.18` | Slight anticipation pull-back and arrival overshoot |
| `velocity` | `0.49 0.0 0.99 0.48` | `0.01 0.52 0.51 1.0` | Steady ramp for velocity edits |

#### Group 2: 3D Camera, Z-Dolly, Orbit, Overshoot, and 3D Flip Curves (13 + 3 Native)

| Preset | Curve coordinates / syntax | Best 3D use case |
| :--- | :--- | :--- |
| `3d-dolly-in` | `0.85 0.0 0.15 1.0` | Steep S-curve Z-axis dolly push |
| `3d-dolly-out` | `0.76 0.0 0.24 1.0` | Smooth wide Z-axis pullback |
| `3d-crash-zoom` | `0.92 0.0 0.12 1.0` | High-velocity aggressive Z crash zoom |
| `3d-whip-pan` | `0.88 0.0 0.10 1.0` | Snappy 3D X/Y camera relay pan |
| `3d-orbit-smooth` | `0.37 0.0 0.63 1.0` | Continuous orbital yaw/pitch drift |
| `3d-overshoot-drop` | `0.0 1.33 0.58 1.0` | Camera drop with overshoot settle |
| `3d-overshoot-punch` | `1.0 -0.31 0.0 1.37` | Pull-back anticipation into springy overshoot hit |
| `3d-overshoot-soft` | `0.34 1.56 0.64 1.0` | Clean 3D card/UI pop overshoot |
| `3d-tilt-snap` | `0.83 0.0 0.17 1.0` | Crisp 3D pitch/yaw tilt turn |
| `3d-swoop` | `0.65 0.0 0.35 1.0` | Wide dramatic 3D camera arc |
| `3d-pullback` | `0.22 1.0 0.36 1.0` | Explosive pullback decelerating into hold |
| `3d-flip-snap` | `0.77 0.0 0.18 1.0` | Clean 3D card turn (`absent.flip`) without spring |
| `3d-heavy-settle` | `0.16 1.0 0.30 1.0` | Weighted cinematic camera landing |
| `3d-flip-elastic` | `elastic 0.48 1.0 0.0 1.0` / `reverse elastic 0.48 1.0 0.0 0.50` | Springy 3D `absent.flip` card turn |
| `3d-card-bounce` | `bounce 0.55` / `reverse bounce 0.55` | Decaying 3D drop-in bounce |
| `3d-step-elastic` | `elasticStep 4 0.35` | 4-step rhythmic elastic stair motion |

#### Group 3: Full Easings.net Standard Library (24)

All `In`, `Out`, and `InOut` variants of `Sine`, `Quad`, `Cubic`, `Quart`, `Quint`, `Expo`, `Circ`, and `Back`:
`ease-in-sine`, `ease-out-sine`, `ease-in-out-sine`, `ease-in-quad`, `ease-out-quad`, `ease-in-out-quad`, `ease-in-cubic`, `ease-out-cubic`, `ease-in-out-cubic`, `ease-in-quart`, `ease-out-quart`, `ease-in-out-quart`, `ease-in-quint`, `ease-out-quint`, `ease-in-out-quint`, `ease-in-expo`, `ease-out-expo`, `ease-in-out-expo`, `ease-in-circ`, `ease-out-circ`, `ease-in-out-circ`, `ease-in-back`, `ease-out-back`, `ease-in-out-back`.

#### Custom Curves and After Effects Flow Export

These 48 presets are optional starting points, not restrictions. Invent custom `cubicBezier x1 y1 x2 y2` handles (including custom anticipation `y1 < 0` or overshoot `y2 > 1`) and custom `elastic` / `bounce` / `step` / `cyclic` parameters whenever the music calls for a distinct feel:

```bash
# Compute exact 180-degree mirror + AE Flow CSS & Influence% for any custom curve
amx keyflow --mirror 0.72 0.0 1.0 0.35

# Export curves in After Effects Flow / Bezier_Curve_Editor graphs.json format
amx keyflow --ae-json --group 3d -o ae_3d_graphs.json
```

### Dual-Phase Keyframe Blocks

Generate a 3-keyframe `in_peak -> mid -> out_peak` block (arrive curve on segment 1, depart curve on segment 2) directly:

```bash
amx keyflow silk --dual-phase --prop scale --in-peak 1.35,1.35 --mid 1.0,1.0 --out-peak 1.40,1.40 --mid-t 0.5
```

MCP equivalent: `amx_dual_phase_xml`.

## 4. Built-in Layer Motion Presets (13 Presets)

Apply ready-made entrance/exit animation to any existing layer using `amx layer motion` or MCP `amx_layer_ops(action="motion")`:

`zoom-in`, `zoom-out`, `pop-in`, `fade-in`, `fade-out`, `slide-left`, `slide-right`, `slide-up`, `slide-down`, `spin-in`, `spin-out`, `whip-left`, `whip-right`.

```bash
amx layer motion scene.xml -o scene.xml --id 101 --preset whip-left --dur-frac 0.30 --keyflow whip
```

## 5. Speedramp Time-Remapping (`<embedScene>` / `<frame>`)

`amx speedramp` (MCP `amx_speedramp_xml`) integrates a speed curve into smooth `<frame>` keyframes for `<embedScene>` or video layers:

```bash
amx speedramp --dur 4.0 --fps 30 --keys "0.0:3.0,0.25:0.35,0.75:0.35,1.0:3.0" --samples 48 -o speed.xml
```

Each `t:speed` pair defines normalized time `t` (`0.0..1.0`) and playback multiplier (`1.0` = real time, `<1.0` = slow-mo, `>1.0` = speed-up). For true optical-flow frames before remapping, pre-process the source clip with `amx smooth <video> -o slow.mp4 --speed 0.5 --fps 60`.

## 6. Beat-Reactive Keyframes (`amx beat-link`)

Mirror AbsentMotion's BeatLink system by generating beat-triggered attack/decay keyframes from `amx beats` output or explicit millisecond lists:

```bash
amx beats audio.wav -o beats.json
amx beat-link --beats-json beats.json --prop scale --dur 15.0 --base 1.0,1.0 --peak 1.14,1.14 --attack-ms 40 --decay-ms 180 --preset punch -o beat_scale.xml
```

MCP equivalent: `amx_detect_beats` followed by `amx_beat_link_xml`. Keep `attack-ms` short (`25-50ms`) and `decay-ms` under `220ms` so beats hit crisply and settle back to clean framing.

## 7. Camera 3D & Velocity Null Rigs (`amx rig`)

Separating global sway, transition motion, and clip framing across parented `<nullobj>` layers prevents conflicting keyframes.

### Velocity Null Rig (`--type velocity`)
Creates a 2-level hierarchy: a master sway/drift Null parenting per-beat or per-clip motion Nulls, which parent the visual layers.

### 3D Camera Rig (`--type camera3d`)
Creates a chained `<nullobj>` rig driving 3D `location (x, y, z)`, `rotation` (roll), and `<tilt>` (pitch/yaw) with destination-keyframe Keyflow easing, attached to a `<camera type="perspective">` with optional animated `<fov>`, `<focus-blur>` rack focus, and `--shake` mode (`none|subtle|impact|handheld`).

All 14 camera move presets (`--move` or chained via `--sequence`):
`dolly-in`, `dolly-out`, `crash-zoom`, `pan-left`, `pan-right`, `orbit`, `swoop`, `handheld`, `vertigo`, `whip-left`, `whip-right`, `crane-up`, `dutch-push`, `rack-focus`.

```bash
amx rig --type camera3d --dur 8.0 --width 1080 --height 1080 --sequence "crane-up,whip-right,vertigo,orbit" --shake impact -o cam_rig.xml
```

Custom 3D waypoints: `--waypoints "t:x,y,z,roll[,pitch,yaw,fov];..."`.
MCP equivalent: `amx_build_rig`.

### Parenting, Weights, and Auto-Orient
- Attach parent: `amx layer parent scene.xml -o scene.xml --id 102 --parent-id 200`
- Weighted follow / follow-delay (`<valueLink>`): `amx layer parent-weight scene.xml -o scene.xml --id 102 --parent-id 200 --pos-weight 0.6 --rot-weight 0.4 --scale-weight 0.5 --delay-sec 0.04`
- Auto-orient rotation along motion path: `amx layer auto-orient scene.xml -o scene.xml --id 102 --angle-offset 0 --samples 24`

## 8. Vector Shape Morphing (`amx morph`)

Generate `<knot>` keyframed morphing between any two of the 10 morph primitives (`circle`, `square`, `triangle`, `diamond`, `pentagon`, `hexagon`, `star`, `heart`, `pill`, `cross`):

```bash
amx morph circle star --dur 2.0 --width 1080 --height 1080 --radius 220 --knots 16 --keyflow silk --pingpong -o morph.xml
```

MCP equivalent: `amx_morph_shapes`.

## 9. Motion Tracking (`amx track`)

Track footage directly into XML transform keyframes (`amx_track_motion` in MCP):

| Mode | Output | Required input |
| :--- | :--- | :--- |
| `1p` | 2D `<location>` keyframes | `--bbox x,y,w,h` |
| `2p` | `<location>`, `<scale>`, `<rotation>` | `--bbox x,y,w,h --bbox2 x,y,w,h` |
| `4p` | 4-corner planar homography pin data | `--corners x1,y1,x2,y2,x3,y3,x4,y4` |
| `face` | AI face center tracking (auto-detects face) | none |

Add `--lock-on` to emit inverted stabilization offsets that pin the tracked subject to frame center.

## 10. SVG Motion Path Follower (`amx path-follow`)

Sample any `.svg` file or raw SVG `<path d="...">` curve along uniform arc-length into AbsentMotion `<location>` and optional tangent-aligned `<rotation>` keyframes (`amx_path_follow` in MCP):

```bash
amx path-follow "M 0 500 C 300 100 700 900 1000 500" --samples 24 --width 1080 --height 1080 -o path.xml
amx path-follow curve.svg --samples 32 --width 1080 --height 1920 --z -200 --no-orient -o path_3d.xml
```

Flags:
- `--samples N`: uniform arc-length keyframe count (default `24`)
- `--z Z`: optional Z depth for 3D motion paths (default `0.0`)
- `--no-orient`: emit `<location>` only without `<rotation>`
- `--angle-offset DEG`: rotate tangent heading for icons or arrows pointing up/left instead of right (default `0`)
- `--margin FRAC`: canvas inset fraction when fitting SVG bounds into `--width x --height` (default `0.12`)
