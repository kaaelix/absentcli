# 3D Scenes, Cameras, Lights, Models, and 3D Effects Reference

AbsentMotion renders true 3D layers, perspective and orthographic cameras, depth-sorted planes, scene lighting, `.glb`/`.obj` rigged 3D meshes, and 21 built-in 3D effects inside the native C++20 + Skia engine (`camera.cpp`, `model.cpp`, `pieces3d.cpp`, `depth.cpp`).

## 1. Enabling 3D Depth Sorting

Set `depthOrder="true"` on the root `<scene>` whenever layers move in Z-space or tilt in 3D:

```xml
<scene title="3D Comp" width="1080" height="1080" fps="30" totalTime="6000" bgcolor="#ff000000" depthOrder="true">
```

Without `depthOrder="true"`, layers render strictly in XML document order and ignore 3D camera tilt matrices.

On any 2D layer (`<shape>`, `<text>`, `<embedScene>`, `<drawing>`):
- Add `threeD="true"` to project the layer in 3D space using `<location value="x,y,z"/>` and `<tilt value="pitchX,yawY"/>`.
- Add `mixPieces="false"` if you want 3D fracture/scatter pieces isolated from the shared scene depth buffer (default is `mixPieces="true"`).
- CLI toggle: `amx layer flags scene.xml -o scene.xml --id 101 --three-d` (disable with `--no-three-d`).

## 2. 3D `<camera>` Specification (`camera.cpp`)

Only one active `<camera>` drives the viewport at any given timestamp.

```xml
<camera id="201" parent="200" label="Main Camera" startTime="0" endTime="6000" type="perspective">
  <fov value="45.0"/>
  <focus-blur enabled="true">
    <strength value="0.25"/>
    <depth-of-field value="300.0"/>
    <distance value="1200.0"/>
  </focus-blur>
  <fog enabled="true">
    <color value="#ff101018"/>
    <near-z value="500.0"/>
    <far-z value="3500.0"/>
  </fog>
  <transform>
    <location value="0.0,0.0,-1250.0"/>
    <rotation value="0.0"/>
    <tilt value="0.0,0.0"/>
  </transform>
</camera>
```

| Element / attribute | Values and behavior |
| :--- | :--- |
| `type` | `perspective` (default) or `orthographic` (flat parallel projection) |
| `<fov>` | Field of view in degrees (animatable with `<kf>`) |
| `<focus-blur enabled="true\|false">` | Depth-of-field blur driven by `<strength>`, `<depth-of-field>`, and `<distance>` (all keyframeable) |
| `<fog enabled="true\|false">` | Distance depth fog blending into `<color>` between `<near-z>` and `<far-z>` (all keyframeable) |
| `parent="<null_id>"` | Attach to one or more `<nullobj>` controllers to separate dolly, orbit, and shake |

CLI generator:

```bash
# Single move with 3D <tilt>, <fov>, and shake control
amx rig --type camera3d --dur 6.0 --width 1080 --height 1080 --move vertigo --preset smooth --shake none -o cam_rig.xml

# Multi-shot camera sequence with 3D depth fog and manual focus-blur parameters
amx rig --type camera3d --dur 10.0 --width 1080 --height 1080 \
  --sequence "crane-up,whip-right,vertigo,orbit" --shake impact \
  --focus-strength 0.30 --focus-dof 240 --rack-focus "900,1250,1650" \
  --fog-color "#ff0a0a12" --fog-near 1400 --fog-far 4500 -o cam_seq.xml
```

- **4 multi-shot `--choreography` archetypes (recommended to prevent dead-center repetition):** `orbit_thirds` (off-center rule-of-thirds X+Z arc with counter-yaw), `whip_relay` (cycles X-whip -> Z-punch -> Y-drop -> dutch-snap across beats without repeating an axis back-to-back), `editorial_drift` (slow asymmetric float + automatic rack focus for calm vocal holds), and `dutch_pendulum` (alternating banking roll + Z push/pull).
- **All 17 built-in `--move` presets:** `dolly-in`, `dolly-out`, `crash-zoom`, `pan-left`, `pan-right`, `orbit` (with counter-yaw `<tilt>`), `orbit-thirds`, `editorial-drift`, `dutch-pendulum`, `swoop`, `handheld`, `vertigo` (dolly-zoom combining Z push with `<fov>` widening), `whip-left`, `whip-right`, `crane-up` (vertical rise + downward pitch `<tilt>`), `dutch-push` (roll + yaw + FOV tighten), `rack-focus` (animated `<focus-blur><distance>`).
- **Shake profiles (`--shake`):** `none` (clean studio moves), `subtle` (default micro-drift), `impact` (brief 120ms decaying drop hit only), `handheld` (organic camera float).
- **Manual `<focus-blur>` & `<fog>` control:** pass `fog: {color, near_z, far_z}` and `focus_blur: {strength, depth_of_field, distance}` in `amx batch` (`add-rig`, `add`, `set`, `style`), or animate individual channels via `set` / `set-kf` / `set-kfs` using `focus-blur.strength`, `focus-blur.depth-of-field`, `focus-blur.distance`, `fog.color`, `fog.near-z`, `fog.far-z`, `focus-blur.enabled`, `fog.enabled`.
- **Custom 3D waypoints:** `--waypoints "t:x,y,z,roll[,pitch,yaw,fov];..."`.

### Camera Shot Grammar (Preventing Repetitive Camera Motion)

Do not repeat the same camera move (such as `dolly-in -> dolly-out -> dolly-in`) across consecutive beats. Pair distinct camera language to each musical/story section and stage layers at genuine Z depths (`z=-250` foreground, `z=0` hero, `z=+400` backdrop):

| Edit section | Recommended camera language | Why it works |
| :--- | :--- | :--- |
| Intro / Establish | `crane-up` or `rack-focus` (`--shake none`) | Reveals layered Z parallax calmly without wasting drop energy |
| Build / Tension | `dutch-push` or `whip-left` / `whip-right` | Adds directional momentum via `<tilt>` yaw/pitch and roll before the hit |
| Musical Drop | `vertigo` or `crash-zoom` (`--shake impact`) | `<fov>` shift + brief decaying impact shake hits hard without constant wobble |
| Hero / Showcase | `orbit` or `swoop` (`--shake subtle`) | Counter-yaw orbit separates foreground text from background planes |
| Outro / Settle | `dolly-out` or slow `rack-focus` (`--shake none`) | Releases tension cleanly into stillness |

`amx audit` flags `REPETITIVE_MOTION` automatically whenever 3+ consecutive camera or clip segments repeat the exact same motion axis and direction.

## 3. 3D `<light>` Specification (`camera.cpp`)

Active `<light>` layers illuminate `<model>` meshes and native 3D piece effects (`absent.fracture3d`, `absent.scatter3d`). When at least one `<light>` is active at `timeMs`, scene lighting replaces the fallback single-light properties on `<model>`.

```xml
<light id="500" label="Key Directional" type="directional" startTime="0" endTime="6000">
  <transform>
    <location value="800.0,200.0,-900.0"/>
    <rotation value="25.0"/>
    <tilt value="-30.0,15.0"/>
  </transform>
  <property name="color" type="color" value="#ffffe6cc"/>
  <property name="intensity" type="float" value="1.4"/>
</light>

<light id="501" label="Rim Point" type="point" startTime="0" endTime="6000">
  <transform><location value="200.0,300.0,-400.0"/></transform>
  <property name="color" type="color" value="#ff66aaff"/>
  <property name="intensity" type="float" value="2.0"/>
  <property name="falloff" type="float" value="12.0"/>
</light>

<light id="502" label="Fill Ambient" type="ambient" startTime="0" endTime="6000">
  <property name="color" type="color" value="#ff302040"/>
  <property name="intensity" type="float" value="0.45"/>
</light>
```

- `type`: `ambient` (uniform fill), `directional` (infinite parallel light steered by `<rotation>` and `<tilt>`), or `point` (omnidirectional light at `<location>` attenuated by `falloff`).
- Property ranges clamped by `camera.cpp`: `intensity` in `[0.0, 4.0]`, `falloff` in `[0.0, 100.0]`, `color` `#AARRGGBB`. All three accept `<kf>` animation.
- CLI: `amx layer add scene.xml -o scene.xml --kind light --label "Key Light"`.

## 4. 3D `<model>` Meshes, Materials, Bones, and Dynamics (`model.cpp`)

`<model>` loads `.glb` (glTF binary, including skinned rigs) and `.obj` 3D meshes natively from `--media-dir`.

```xml
<model id="510" label="Character 3D" src="character.glb" pose="skin" startTime="0" endTime="6000">
  <material index="0" picture="albedo.png" tint="#ffffffff"/>
  <material index="1" tint="#ffff3388"/>
  <transform>
    <location value="540.0,540.0,0.0"/>
    <pivot value="0.0,0.0,0.0"/>
    <scale value="1.0,1.0"/>
    <rotation value="0.0"/>
    <tilt value="0.0,20.0"/>
  </transform>
  <property name="size" type="float" value="240.0"/>
  <property name="spin" type="float" value="45.0"/>
  <property name="lightAngle" type="float" value="135.0"/>
  <property name="ambient" type="float" value="0.35"/>
  <property name="intensity" type="float" value="1.0"/>

  <!-- Optional skeletal bone rotation (degrees, animatable) -->
  <property name="bone.3.x" type="float">
    <kf t="0.0" v="0.0"/>
    <kf t="0.5" v="-25.0" e="cubicBezier 0.68 0.0 1.0 0.49"/>
    <kf t="1.0" v="0.0" e="cubicBezier 0.0 0.51 0.32 1.0"/>
  </property>

  <!-- Optional secondary spring dynamics on rigged bones -->
  <property name="model.dynamics" type="float" value="1.0"/>
  <property name="model.dynamics.stiffness" type="float" value="80.0"/>
  <property name="model.dynamics.damping" type="float" value="8.0"/>
  <property name="model.dynamics.delay" type="float" value="80.0"/>
</model>
```

### `<model>` Attributes and Properties
- `src`: relative filename inside `--media-dir` (`.glb` or `.obj`).
- `pose="skin"`: enables skeletal bone skinning for rigged `.glb` meshes.
- `<material index="<slot>" picture="<img_uri>" tint="#AARRGGBB"/>`: overrides texture image and/or multiplies color tint per material slot index.
- `size` (`float`, default `200`): mesh scale in canvas units.
- `spin` (`float`, default `0`): continuous Y-axis spin in degrees per second.
- `lightAngle` (`float`, default `135`), `ambient` (`float`, default `0.35`), `intensity` (`float`, default `1.0`): built-in single-light shading used when no `<light>` layer is active.
- `bone.<id>.x`, `bone.<id>.y`, `bone.<id>.z` (`float`, degrees): Euler rotation offset for bone ID `<id>` in a skinned mesh (`pose="skin"`).
- `model.dynamics` (`>0.5` enables live spring follow-through on child bones), `model.dynamics.stiffness` (`5..300`, default `80`), `model.dynamics.damping` (`1..40`, default `8`), `model.dynamics.delay` (`0..500`, default `80`).
- CLI: `amx layer add scene.xml -o scene.xml --kind model --src character.glb --label "3D Mesh"`.

## 5. All 21 Built-in 3D Effects (`category: 3d`)

Apply these directly inside `<effect id="...">` on any `<shape>` or `<text>` layer. Exact parameter lists for all 21 live in [effects-catalog.md](./effects-catalog.md#category-3d-21).

### SkSL 3D Extruded Primitives and Surfaces (17 Effects)
- `absent.box` (Box, 32 params)
- `absent.cube` (Cube, 35 params)
- `absent.hollowbox` (Hollow Box, 33 params)
- `absent.cylinder` (Cylinder, 29 params)
- `absent.ellipsoid` (Ellipsoid, 29 params)
- `absent.spherize` (Spherize, 29 params)
- `absent.pyramid` (Pyramid, 28 params)
- `absent.octahedron` (Octahedron, 28 params)
- `absent.hexprism` (Hexagonal Prism, 29 params)
- `absent.starprism` (Star Prism, 33 params)
- `absent.starpolyhedron` (Star Polyhedron, 47 params)
- `absent.torus` (Torus, 28 params)
- `absent.ring` (Ring, 25 params)
- `absent.heart` (Heart, 30 params)
- `absent.cross` (Three-axis Cross, 31 params)
- `absent.rasterextrude` (Raster Extrude, 20 params): extrudes layer alpha into 3D depth
- `absent.tunnel` (Tunnel, 14 params)

### 3D Layer Fold and Curl (2 Effects)
- `absent.flip` (Flip Layer, 30 params): 3D card/plane flip with front/back shading
- `absent.pagecurl` (Page Curl, 13 params): curled 3D sheet transition

### Native CPU 3D Mesh Piece Engines (`pieces3d.cpp`, 2 Effects)
- `absent.fracture3d` (3D Fracture, 14 params): shatters a layer into 3D shards sorted in depth and shaded by active `<light>` layers
- `absent.scatter3d` (3D Scatter, 18 params): breaks a layer into a 3D grid of cubes/planes with `shape`, `depth`, `spacing`, `size`, `scatter`, `spin`, `depthSpacing`, `twist`, `axis`, `rotX/Y/Z`, illuminated by active `<light>` layers
