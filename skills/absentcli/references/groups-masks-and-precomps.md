# Groups, Masks, Clipping Masks, Precomps, and Retiming Reference

AbsentMotion supports 9 distinct grouping, masking, and precomposition workflows derived directly from `scene.cpp`, `styles.cpp`, `camera.cpp`, `drawing.cpp`, and `amx group` / `amx layer`.

## 1. Plain Group (`<embedScene>`, `dynamicResolution`)

Wraps multiple layers into one composite layer so you can move, scale, rotate, fade, or apply effects to all members together. Child `startTime`/`endTime` inside `<scene>` are relative to the group's own `startTime` (starting at `0`). Groups can nest up to 64 levels deep.

```bash
amx group scene.xml -o scene.xml --ids 101,102,103 --label "Card Group"
amx group scene.xml -o scene.xml --ungroup <group_id>
```

MCP equivalent: `amx_group_layers(scene=..., out=..., layer_ids=[101, 102, 103], mode="group", label="Card Group")`.

## 2. Group & Mask (`blending="mask"`, `kDstIn`)

Clips every layer below inside the `<embedScene>` to the alpha silhouette of the **top-most visual layer** inside that group.

```bash
amx group scene.xml -o scene.xml --ids 101,102 --mask --label "Circle Portrait"
```

```xml
<embedScene id="400" label="Circle Portrait" startTime="0" endTime="4000">
  <transform><location value="540.0,540.0,0.0"/></transform>
  <scene width="1080" height="1080" fps="30" totalTime="4000" precompose="dynamicResolution">
    <!-- Bottom: content layer being masked -->
    <shape id="101" startTime="0" endTime="4000" fillType="media" fillImage="foto1.png" mediaFillMode="fill" s=".rect">
      <transform><location value="540.0,540.0,0.0"/></transform>
      <property name="size" type="vec2" value="540.0,540.0"/>
    </shape>
    <!-- Top: mask shape with blending="mask" (only opaque pixels survive) -->
    <shape id="102" startTime="0" endTime="4000" fillType="color" blending="mask" s=".circle">
      <transform><location value="540.0,540.0,0.0"/></transform>
      <fillColor value="#ffffffff"/>
      <property name="size" type="vec2" value="320.0,320.0"/>
    </shape>
  </scene>
</embedScene>
```

Any visual layer (`<shape>`, `<text>`, animated `<path>`/`amx morph`, transparent PNG `<shape fillType="media">`, or another `<embedScene>`) works as the top mask layer.

## 3. Group & Exclude Mask (`blending="exclude"`, `kDstOut`)

Punches a transparent hole through all layers below it inside the `<embedScene>` wherever the top-most visual layer is opaque.

```bash
amx group scene.xml -o scene.xml --ids 101,102 --exclude --label "Cutout Window"
```

Use `--exclude` for cutout typography over solid cards, spotlight holes, or split-wipe reveals.

## 4. Clipping Mask Stack (`clippingMask="true"`, `kSrcATop` without Grouping)

You do not need `<embedScene>` to clip one or more layers onto a base layer. Set `clippingMask="true"` on consecutive layers placed directly **above** the base layer in XML order (`camera.cpp` groups every adjacent `clippingMask="true"` layer above the base layer automatically):

```xml
<!-- Base layer defines the alpha silhouette -->
<text id="201" startTime="0" endTime="3000" fillType="color" size="36.0" align="center" _fontPath="/path/to/font.ttf">
  <transform><location value="540.0,540.0,0.0"/></transform>
  <fillColor value="#ffffffff"/>
  <content>TEXTURED</content>
</text>
<!-- Clipped layer 1: fills only inside the text silhouette -->
<shape id="202" startTime="0" endTime="3000" clippingMask="true" fillType="media" fillImage="foto1.png" mediaFillMode="fill" s=".rect">
  <transform><location value="540.0,540.0,0.0"/></transform>
  <property name="size" type="vec2" value="540.0,540.0"/>
</shape>
<!-- Clipped layer 2: light sweep clipped to the same text -->
<shape id="203" startTime="0" endTime="3000" clippingMask="true" blending="screen" fillType="color" s=".rect">
  <transform><location value="540.0,540.0,0.0"/><opacity value="0.5"/></transform>
  <fillColor value="#ffff99cc"/>
  <property name="size" type="vec2" value="180.0,540.0"/>
</shape>
```

CLI helper: `amx layer parent scene.xml -o scene.xml --id 202 --clipping-mask` (clear with `--no-clipping-mask`).

## 5. Freehand Painted Mask (`<brushMask>`)

Attach `<brushMask on="true" invert="false">` directly inside any visual layer to erase or reveal pixels with freehand `<stroke>` paths (`drawing.cpp`):
- `invert="false"` (default): painted strokes erase (`kDstOut`).
- `invert="true"`: painted strokes keep only the painted area (`kDstIn`).

## 6. Styling and Filling an Entire `<embedScene>` Silhouette (`styles.cpp`)

An `<embedScene>` supports outer fills, borders, shadows, and strokes applied to the **combined silhouette** of all children inside the group:
- `fillType="color"` + `<fillColor value="#AARRGGBB"/>`: recolors the entire group silhouette (`kSrcATop`).
- `fillType="gradient"` + `<gradient .../>`: maps a gradient across the entire group silhouette.
- `fillType="media"` + `fillImage="texture.png"`: textures the entire group silhouette with an image.
- `<border>`, `<shadow>`, and `<path-stroke>`: draws a unified border, drop shadow, or outline around the merged shape of all child layers (useful for unified sticker outlines around grouped cutouts + text).

## 7. Precompose Canvas Mode (`dynamicResolution` vs `fixedResolution`)

Set `precompose="..."` on the inner `<scene>` inside `<embedScene>`:

| Mode | Behavior | When to use |
| :--- | :--- | :--- |
| `dynamicResolution` | Unclipped virtual bounds; child layers extending past `width x height` stay visible when the group moves or shrinks. | General grouping, character rigs, multi-layer stickers, masked cutouts. |
| `fixedResolution` | Clips strictly to `innerWidth x innerHeight` (up to 4096px) and renders inner `bgcolor` as a solid frame. | Split-screen panels, PiP windows, framed cards, cropped nested comps. |

```xml
<embedScene id="410" label="Split Left Panel" startTime="0" endTime="5000">
  <transform><location value="270.0,540.0,0.0"/></transform>
  <scene width="540" height="1080" fps="30" totalTime="5000" bgcolor="#ff101014" precompose="fixedResolution">
    <!-- layers clipped strictly inside 540x1080 -->
  </scene>
</embedScene>
```

## 8. Group Retiming Modes and Speedramps (`scene.cpp`)

Control how an `<embedScene>` plays when its outer duration differs from its inner `<scene totalTime>` using `retime="..."`, `retimeIn="<ms>"`, `retimeOut="<ms>"` on the inner `<scene>`, plus `speed`, `inTime`, `retimeLength`, `<speedMap>`, or `<frame>` on `<embedScene>`:

| Attribute / child | Behavior |
| :--- | :--- |
| `retime="off"` (default) | Plays linearly at `local * speed` (from `speed="..."` or `<speedMap>`). |
| `retime="blank"` | Plays once to `totalTime`, then disappears (blank) for remaining outer duration. |
| `retime="stretch"` | Keeps intro `[0..retimeIn]` and outro `[retimeOut..totalTime]` at 1x speed; stretches middle `[retimeIn..retimeOut]` to fill any outer length (9-slice temporal scaling for reusable Elements). |
| `retime="loop"` | Keeps intro and outro at 1x speed; loops the middle `[retimeIn..retimeOut]` continuously. |
| `retime="loop-stretch"` | Keeps intro and outro at 1x speed; repeats the middle an integer number of times and stretches each cycle slightly so the loop never cuts off mid-cycle. |
| `retime="freeze"` | Plays intro + middle, holds the last middle frame until the outro window, then plays outro. |
| `<frame><kf .../></frame>` | Explicit frame-index time remapping overriding `retime` (generate smooth speedramps with `amx speedramp`). |

## 9. When to Use `<nullobj>` Parenting vs `<embedScene>` Grouping

- **Use `<nullobj>` (`parent="<id>"`)** when grouping **motion only** (camera rigs, sway, shake, beat zoom) while keeping children in the main Z-stack and 3D depth pass (`depthOrder="true"`). Add `applyToChildren="true"` on a Null's `<effect>` to apply that effect to each child individually without flattening them.
- **Use `<embedScene>`** when grouping **pixels** (masking, exclude cutouts, unified group opacity/blend mode, group border/fill, fixed-resolution framing, time-remapping/speedramp, or saving as a reusable Element with `amx element save`).
