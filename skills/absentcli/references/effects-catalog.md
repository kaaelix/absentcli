# AbsentMotion Verified Effects Catalog (251 Effects)

Generated directly from `/root/mograph-vps/AbsentMotion/shared/assets/effects/*.json`.

## Hard Allowlist Rule

Only the 251 `absent.*` effect IDs listed below (plus the 13 `<audioEffects>` types in `xml-schema-and-layers.md`) are valid in `absentcli` scenes.
Do not invent effect IDs. Do not guess parameter names or types. Do not paste raw `com.alightcreative.*` IDs into new XML without running `amx migrate` and `amx validate`.
Any effect ID outside this file either fails `amx validate` or is silently ignored by `amx_render`.

Total verified effects: 251 across 12 categories.

## Category Index

- `3d` (21)
- `blur` (24)
- `color` (47)
- `distort` (40)
- `drawing` (23)
- `key` (13)
- `move` (18)
- `opacity` (8)
- `other` (10)
- `procedural` (28)
- `repeat` (9)
- `text` (10)

## Category: `3d` (21)

### `absent.box` (Box)
Engine: `sksl`
Wraps the layer onto a box whose width, height and depth you choose.
Params: `rotX` (`angle`, default `-20`), `rotY` (`angle`, default `-35`), `rotZ` (`angle`, default `0`), `width` (`float`, default `0.75`), `height` (`float`, default `0.75`), `depth` (`float`, default `0.4`), `smoothing` (`float`, default `0.15`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `texMode` (`choice`, default `0`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texCrop` (`float`, default `1`), `texAnchor` (`choice`, default `0`), `alight` (`choice`, default `0`), `alZ` (`float`, default `600`), `alLight` (`point`, default `[75, -75]`), `alElev` (`float`, default `100`), `faceStyle` (`choice`, default `0`), `lightStyle` (`choice`, default `0`)

### `absent.cross` (Three-axis Cross)
Engine: `sksl`
Puts the layer on three bars that cross at the middle.
Params: `rotX` (`angle`, default `-25`), `rotY` (`angle`, default `-35`), `rotZ` (`angle`, default `0`), `reach` (`float`, default `0.9`), `thickness` (`float`, default `0.22`), `smoothing` (`float`, default `0.15`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `texMode` (`choice`, default `0`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texCrop` (`float`, default `1`), `texAnchor` (`choice`, default `0`), `keep` (`switch`, default `False`), `style` (`choice`, default `0`), `alight` (`choice`, default `0`), `alZ` (`float`, default `600`), `alLight` (`point`, default `[75, -75]`), `alElev` (`float`, default `100`)

### `absent.cube` (Cube)
Engine: `sksl`
Wraps the layer onto every face of a box you can turn in 3D, with light and depth.
Params: `orientA` (`angle`, default `0`), `orientB` (`angle`, default `0`), `orientG` (`angle`, default `0`), `rotX` (`angle`, default `0`), `rotY` (`angle`, default `0`), `rotZ` (`angle`, default `0`), `edge` (`float`, default `1`), `alHeight` (`float`, default `1`), `alDepth` (`float`, default `1`), `texCrop` (`float`, default `1`), `smoothing` (`float`, default `0`), `position` (`point`, default `[0, 100]`), `alZ` (`float`, default `600`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `alShading` (`choice`, default `1`), `shading` (`float`, default `1`), `shine` (`float`, default `0.8`), `glossiness` (`float`, default `30`), `ambient` (`float`, default `0.1`), `lightColor` (`color`, default `#ffffffff`), `alLight` (`point`, default `[75, -75]`), `alElev` (`float`, default `100`), `light` (`angle`, default `135`), `lighting` (`choice`, default `1`), `lightHeight` (`float`, default `3`), `texMode` (`choice`, default `1`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texAnchor` (`choice`, default `0`), `style` (`choice`, default `1`), `alight` (`choice`, default `1`)

### `absent.cylinder` (Cylinder)
Engine: `sksl`
Wraps the layer around a cylinder and onto its round ends.
Params: `rotX` (`angle`, default `-20`), `rotY` (`angle`, default `-35`), `rotZ` (`angle`, default `0`), `radius` (`float`, default `0.6`), `height` (`float`, default `0.85`), `smoothing` (`float`, default `0.15`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `texMode` (`choice`, default `0`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texCrop` (`float`, default `1`), `texAnchor` (`choice`, default `0`), `alight` (`choice`, default `0`), `alZ` (`float`, default `600`), `alLight` (`point`, default `[75, -75]`), `alElev` (`float`, default `100`)

### `absent.ellipsoid` (Ellipsoid)
Engine: `sksl`
Wraps the layer around a sphere that you can squeeze and flatten.
Params: `rotX` (`angle`, default `-15`), `rotY` (`angle`, default `0`), `rotZ` (`angle`, default `0`), `radius` (`float`, default `0.8`), `squeezeRatio` (`float`, default `1`), `flattenRatio` (`float`, default `1`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `texMode` (`choice`, default `0`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texCrop` (`float`, default `1`), `texAnchor` (`choice`, default `0`), `alight` (`choice`, default `0`), `alZ` (`float`, default `600`), `alLight` (`point`, default `[75, -75]`), `alElev` (`float`, default `100`)

### `absent.flip` (Flip Layer)
Engine: `sksl`
Turns the layer like a card in 3D, with its back see-through, a picture or a color.
Params: `rotX` (`angle`, default `0`), `rotY` (`angle`, default `35`), `rotZ` (`angle`, default `0`), `axis` (`angle`, default `0`), `back` (`choice`, default `0`), `backColor` (`color`, default `#ffffffff`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `texMode` (`choice`, default `0`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texCrop` (`float`, default `1`), `texAnchor` (`choice`, default `0`), `pivot` (`point`, default `[0, 0]`), `pivotDepth` (`float`, default `0`), `style` (`choice`, default `0`), `alZ` (`float`, default `0`), `depthTravel` (`float`, default `0`)

### `absent.fracture3d` (3D Fracture)
Engine: `native`
Breaks the layer into moving 3D shards.
Params: `progress` (`float`, default `0`), `pieces` (`float`, default `40`), `seed` (`float`, default `0`), `impact` (`point`, default `[0, 0]`), `force` (`float`, default `300`), `spread` (`float`, default `1`), `direction` (`angle`, default `0`), `gravity` (`float`, default `100`), `spin` (`float`, default `180`), `depthPush` (`float`, default `150`), `thickness` (`float`, default `4`), `light` (`angle`, default `135`), `intensity` (`float`, default `1`), `fade` (`float`, default `1`)

### `absent.heart` (Heart)
Engine: `sksl`
Cuts the layer into a puffy heart.
Params: `rotX` (`angle`, default `-20`), `rotY` (`angle`, default `-30`), `rotZ` (`angle`, default `0`), `heartSize` (`float`, default `1.3`), `depth` (`float`, default `0.3`), `smoothing` (`float`, default `0.7`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `texMode` (`choice`, default `0`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texCrop` (`float`, default `1`), `texAnchor` (`choice`, default `0`), `style` (`choice`, default `0`), `alight` (`choice`, default `0`), `alZ` (`float`, default `600`), `alLight` (`point`, default `[75, -75]`), `alElev` (`float`, default `100`)

### `absent.hexprism` (Hexagonal Prism)
Engine: `sksl`
Puts the layer on the front and back of a six-sided prism.
Params: `rotX` (`angle`, default `-20`), `rotY` (`angle`, default `-35`), `rotZ` (`angle`, default `0`), `radius` (`float`, default `0.75`), `depth` (`float`, default `0.35`), `smoothing` (`float`, default `0.15`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `texMode` (`choice`, default `0`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texCrop` (`float`, default `1`), `texAnchor` (`choice`, default `0`), `alight` (`choice`, default `0`), `alZ` (`float`, default `600`), `alLight` (`point`, default `[75, -75]`), `alElev` (`float`, default `100`)

### `absent.hollowbox` (Hollow Box)
Engine: `sksl`
A box with open top and bottom: the layer covers the outside and the inside takes the interior color.
Params: `rotX` (`angle`, default `-28`), `rotY` (`angle`, default `-35`), `rotZ` (`angle`, default `0`), `width` (`float`, default `0.7`), `height` (`float`, default `0.7`), `depth` (`float`, default `0.7`), `thickness` (`float`, default `0.06`), `smoothing` (`float`, default `0.15`), `interior` (`color`, default `#ff3d4152`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `texMode` (`choice`, default `0`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texCrop` (`float`, default `1`), `texAnchor` (`choice`, default `0`), `style` (`choice`, default `0`), `alight` (`choice`, default `0`), `alZ` (`float`, default `600`), `alLight` (`point`, default `[75, -75]`), `alElev` (`float`, default `100`)

### `absent.octahedron` (Octahedron)
Engine: `sksl`
Puts the layer on the eight faces of an octahedron.
Params: `rotX` (`angle`, default `-15`), `rotY` (`angle`, default `-35`), `rotZ` (`angle`, default `0`), `radius` (`float`, default `0.95`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `texMode` (`choice`, default `0`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texCrop` (`float`, default `1`), `texAnchor` (`choice`, default `0`), `alight` (`choice`, default `0`), `alZ` (`float`, default `600`), `alLight` (`point`, default `[75, -75]`), `alElev` (`float`, default `100`), `alHeight` (`float`, default `1`)

### `absent.pagecurl` (Page Curl)
Engine: `sksl`
Turns the layer like a page: a corner lifts and rolls over, showing the back of the page. Animate Progress to turn the page. With Follow Shape on, the page turns from the edges of what you can see, so a round picture or a 3D model curls from its own edge instead of an invisible box.
Params: `progress` (`float`, default `0.5`), `radius` (`float`, default `0.1`), `angle` (`angle`, default `38`), `backColor` (`color`, default `#888888`), `backAlpha` (`float`, default `1`), `shine` (`float`, default `1`), `shadow` (`float`, default `0.8`), `follow` (`switch`, default `True`), `style` (`choice`, default `0`), `roll` (`choice`, default `0`), `space` (`choice`, default `0`), `rollAlpha` (`float`, default `1`), `frontShadow` (`float`, default `1`)

### `absent.pyramid` (Pyramid)
Engine: `sksl`
Puts the layer on the faces of a square pyramid.
Params: `rotX` (`angle`, default `-15`), `rotY` (`angle`, default `-35`), `rotZ` (`angle`, default `0`), `base` (`float`, default `0.75`), `height` (`float`, default `1.3`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `texMode` (`choice`, default `0`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texCrop` (`float`, default `1`), `texAnchor` (`choice`, default `0`), `alight` (`choice`, default `0`), `alZ` (`float`, default `600`), `alLight` (`point`, default `[75, -75]`), `alElev` (`float`, default `100`)

### `absent.rasterextrude` (Raster Extrude)
Engine: `sksl`
Pushes the layer's picture out into a solid block; the sides take the interior color.
Params: `rotX` (`angle`, default `-20`), `rotY` (`angle`, default `-35`), `rotZ` (`angle`, default `0`), `depth` (`float`, default `0.25`), `interior` (`color`, default `#ff3d4152`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `style` (`choice`, default `0`), `alZ` (`float`, default `500`), `alLight` (`point`, default `[75, -75]`), `alElev` (`float`, default `100`)

### `absent.ring` (Ring)
Engine: `sksl`
Wraps the layer around a ring with flat faces, like a short pipe, with light and depth.
Params: `orientA` (`angle`, default `0`), `orientB` (`angle`, default `0`), `orientG` (`angle`, default `0`), `rotX` (`angle`, default `0`), `rotY` (`angle`, default `0`), `rotZ` (`angle`, default `0`), `radius` (`float`, default `100`), `thickness` (`float`, default `10`), `height` (`float`, default `50`), `smoothing` (`float`, default `0`), `position` (`point`, default `[0, 100]`), `alZ` (`float`, default `600`), `scale` (`float`, default `1`), `intensity` (`float`, default `1`), `shine` (`float`, default `0.8`), `spec` (`float`, default `30`), `ambient` (`float`, default `0.1`), `lightColor` (`color`, default `#ffffffff`), `lightDir` (`point`, default `[75, -75]`), `lightDepth` (`float`, default `100`), `texMirror` (`switch`, default `False`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texAngle` (`angle`, default `0`), `texCrop` (`float`, default `1`)

### `absent.scatter3d` (3D Scatter)
Engine: `native`
Turns the layer into a grid of scattered 3D pieces.
Params: `shape` (`choice`, default `0`), `spacing` (`float`, default `24`), `size` (`float`, default `0.8`), `depth` (`float`, default `1`), `depthSpacing` (`float`, default `24`), `scatter` (`float`, default `0`), `seed` (`float`, default `0`), `spin` (`float`, default `0`), `rotX` (`angle`, default `0`), `rotY` (`angle`, default `0`), `rotZ` (`angle`, default `0`), `axis` (`choice`, default `1`), `twist` (`angle`, default `0`), `perspective` (`float`, default `0.5`), `light` (`angle`, default `135`), `lightHeight` (`float`, default `1`), `intensity` (`float`, default `1`), `shading` (`float`, default `0.6`)

### `absent.spherize` (Spherize)
Engine: `sksl`
Wraps the layer onto a sphere using a front projection or an equirectangular texture.
Params: `rotX` (`angle`, default `0`), `rotY` (`angle`, default `0`), `rotZ` (`angle`, default `0`), `radius` (`float`, default `0.9`), `coverage` (`float`, default `0.5`), `projection` (`choice`, default `0`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `texMode` (`choice`, default `0`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texCrop` (`float`, default `1`), `texAnchor` (`choice`, default `0`), `alight` (`choice`, default `0`), `alZ` (`float`, default `600`), `alLight` (`point`, default `[75, -75]`), `alElev` (`float`, default `100`)

### `absent.starpolyhedron` (Star Polyhedron)
Engine: `sksl`
Puts the layer on a star whose points rise to a ridge in front and behind, with light and depth.
Params: `orientA` (`angle`, default `0`), `orientB` (`angle`, default `0`), `orientG` (`angle`, default `0`), `rotX` (`angle`, default `0`), `rotY` (`angle`, default `0`), `rotZ` (`angle`, default `0`), `starSize` (`float`, default `50`), `starDepth` (`float`, default `50`), `pointLength` (`float`, default `100`), `smoothing` (`float`, default `0`), `points` (`float`, default `5`), `alPos` (`point`, default `[0, 100]`), `alZ` (`float`, default `500`), `alScale` (`float`, default `3`), `radius` (`float`, default `0.95`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `intensity` (`float`, default `1`), `alShine` (`float`, default `0.8`), `spec` (`float`, default `30`), `alAmbient` (`float`, default `0.1`), `alColor` (`color`, default `#ffffffff`), `lightDir` (`point`, default `[75, -75]`), `lightDepth` (`float`, default `100`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `alMirror` (`switch`, default `False`), `alRepeatX` (`float`, default `1`), `alRepeatY` (`float`, default `1`), `alTexAngle` (`angle`, default `0`), `alCrop` (`float`, default `1`), `texMode` (`choice`, default `0`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texCrop` (`float`, default `1`), `texAnchor` (`choice`, default `0`), `style` (`choice`, default `1`)

### `absent.starprism` (Star Prism)
Engine: `sksl`
Cuts the layer into a star and gives it depth.
Params: `rotX` (`angle`, default `-20`), `rotY` (`angle`, default `-35`), `rotZ` (`angle`, default `0`), `points` (`float`, default `5`), `radius` (`float`, default `0.95`), `inner` (`float`, default `0.45`), `depth` (`float`, default `0.25`), `smoothing` (`float`, default `0.15`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `texMode` (`choice`, default `0`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texCrop` (`float`, default `1`), `texAnchor` (`choice`, default `0`), `starStyle` (`choice`, default `0`), `style` (`choice`, default `0`), `alight` (`choice`, default `0`), `alZ` (`float`, default `600`), `alLight` (`point`, default `[75, -75]`), `alElev` (`float`, default `100`)

### `absent.torus` (Torus)
Engine: `sksl`
Wraps the layer around a ring.
Params: `rotX` (`angle`, default `-35`), `rotY` (`angle`, default `-20`), `rotZ` (`angle`, default `0`), `radius` (`float`, default `0.62`), `thickness` (`float`, default `0.28`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `perspective` (`float`, default `0.5`), `shading` (`float`, default `0.6`), `light` (`angle`, default `135`), `shine` (`float`, default `0.3`), `lighting` (`choice`, default `0`), `ambient` (`float`, default `0.03`), `lightHeight` (`float`, default `3`), `lightColor` (`color`, default `#ffffffff`), `glossiness` (`float`, default `15`), `texMode` (`choice`, default `0`), `texRepeatX` (`float`, default `1`), `texRepeatY` (`float`, default `1`), `texMirror` (`switch`, default `False`), `texAngle` (`angle`, default `0`), `texOffset` (`point`, default `[0, 0]`), `texCrop` (`float`, default `1`), `texAnchor` (`choice`, default `0`), `alight` (`choice`, default `0`), `alZ` (`float`, default `600`), `alLight` (`point`, default `[75, -75]`), `alElev` (`float`, default `100`)

### `absent.tunnel` (Tunnel)
Engine: `sksl`
Lines an endless tunnel with the layer and flies through it. Phase shifts the texture along its length.
Params: `rotX` (`angle`, default `0`), `rotY` (`angle`, default `0`), `rotZ` (`angle`, default `0`), `phase` (`float`, default `0`), `speed` (`float`, default `1`), `twist` (`float`, default `0`), `repeat` (`float`, default `3`), `fog` (`float`, default `0.4`), `fogColor` (`color`, default `#ff000000`), `position` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `style` (`choice`, default `0`), `wrapStyle` (`choice`, default `0`), `depth` (`float`, default `0.3`)

## Category: `blur` (24)

### `absent.beatblur` (Beat Blur)
Engine: `sksl`
Hits every beat with a zoom blur that clears as the beat fades. Select your music clip, open its menu and tap Mark Beats first; without beat marks it follows the BPM setting.
Params: `strength` (`float`, default `0.12`), `decay` (`float`, default `0.4`), `beats` (`choice`, default `0`), `offset` (`float`, default `0`), `bpm` (`float`, default `120`)

### `absent.blur` (Blur)
Engine: `native`
A smooth, even blur. Shape Box averages an even square around each point instead.
Params: `strength` (`float`, default `10`), `shape` (`choice`, default `0`), `iterations` (`float`, default `3`), `style` (`choice`, default `0`)

### `absent.boxblur` (Box Blur)
Engine: `native`
Blurs the layer by averaging an even square of nearby pixels. Strength sets how far the blur reaches; Gaussian Blur is smoother.
Params: `strength` (`float`, default `0.15`), `scale` (`float`, default `329`), `shape` (`choice`, default `1`), `iterations` (`float`, default `3`), `style` (`choice`, default `0`)

### `absent.chromaticzoomblur` (Chromatic Zoom Blur)
Engine: `sksl`
A zoom blur from a center point that pulls blue inwards and red outwards, so edges spread into rainbow fringes.
Params: `center` (`point`, default `[0.5, 0.5]`), `amount` (`float`, default `0.15`), `sampling` (`choice`, default `0`), `style` (`choice`, default `1`)

### `absent.denoise` (Denoise)
Engine: `sksl`
Removes image noise with an edge-preserving bilateral filter that averages nearby pixels only when their colors are similar.
Params: `strength` (`float`, default `0.5`), `radius` (`float`, default `2.0`), `detail` (`float`, default `0.5`)

### `absent.directionalblur` (Directional Blur)
Engine: `sksl`
Motion blur by averaging samples along a directional angle. Spread Both Sides blurs evenly forward and back.
Params: `blurLength` (`float`, default `20`), `angle` (`angle`, default `0`), `spread` (`choice`, default `0`)

### `absent.gaussianblur` (Gaussian Blur)
Engine: `native`
A smooth, soft blur. Strength sets how far the blur reaches.
Params: `strength` (`float`, default `0.15`), `scale` (`float`, default `196`)

### `absent.innerblur` (Inner Blur)
Engine: `sksl`
Blurs the picture inside the layer while keeping its outline sharp.
Params: `blur` (`float`, default `20`), `iterations` (`float`, default `2`), `style` (`choice`, default `0`)

### `absent.lensblur` (Lens Blur)
Engine: `sksl`
A spinning blur that leaves a sharp area around the center and grows towards the edges. Blur Zoom smears outward from the center instead, past the layer's edges.
Params: `center` (`point`, default `[0.5, 0.5]`), `sweep` (`angle`, default `10`), `radius` (`float`, default `0.25`), `feather` (`float`, default `0.25`), `blur` (`choice`, default `0`), `style` (`choice`, default `1`)

### `absent.linearstreaks` (Linear Streaks)
Engine: `sksl`
Makes straight streaks by sliding copies of the layer along an angle and blending where they overlap. Blending Off leaves the layer as it is. Copies Every Pixel lays one copy on each pixel of Length instead of 48 spread along it.
Params: `angle` (`angle`, default `0`), `reach` (`float`, default `100`), `alpha` (`float`, default `1`), `bias` (`float`, default `0`), `mode` (`choice`, default `0`), `copies` (`choice`, default `0`)

### `absent.maskblur` (Mask Blur)
Engine: `sksl`
Blurs the layers behind this one inside its shape; brighter parts of the layer blur more, so a gradient makes a tilt-shift.
Params: `strength` (`float`, default `30`), `invert` (`switch`, default `False`)

### `absent.mosaic` (Mosaic)
Engine: `sksl`
Divides the layer into squares and fills each one with its average color.
Params: `count` (`float`, default `20`), `stretch` (`point`, default `[1, 1]`), `offset` (`point`, default `[0, 0]`), `average` (`choice`, default `0`), `cellSize` (`float`, default `-1`)

### `absent.motionblur` (Motion Blur)
Engine: `native`
Blurs the layer along the way it moves, turns and grows, from its keyframes and from motion effects such as Auto-Shake and Oscillate. Tune scales the blur. The preview shows a quicker blur unless Full Blur is on.
Params: `tune` (`float`, default `1`), `position` (`switch`, default `True`), `scale` (`switch`, default `True`), `rotation` (`switch`, default `True`)

### `absent.radialblur` (Zoom Blur)
Engine: `sksl`
Applies a radial zoom blur by averaging samples along rays from a center point with adjustable strength. Adaptive makes the streaks grow with the distance from the center; turned off, every streak has the same length.
Params: `center` (`point`, default `[0.5, 0.5]`), `zoom` (`float`, default `0.15`), `adaptive` (`switch`, default `True`), `style` (`choice`, default `1`)

### `absent.sharpen` (Sharpen)
Engine: `sksl`
Applies an unsharp mask using a 3x3 neighborhood to enhance fine details.
Params: `sharpness` (`float`, default `1`), `radius` (`float`, default `1.0`), `style` (`choice`, default `1`)

### `absent.shutterblur` (True Motion Blur)
Engine: `native`
Blurs the layer along the way it really moves, turns and grows, like a camera shutter. A wider shutter angle gives longer trails and more samples give smoother ones. The preview shows a quicker blur unless Full Blur is on.
Params: `shutter` (`angle`, default `180`), `samples` (`float`, default `8`)

### `absent.smear` (Smear)
Engine: `native`
Smears the layer in one direction by a fixed length, as if it moved fast.
Params: `angle` (`angle`, default `0`), `length` (`float`, default `40`)

### `absent.spinblur` (Spin Blur)
Engine: `sksl`
Blurs the layer in circles around a point, as if it were spinning.
Params: `center` (`point`, default `[0.5, 0.5]`), `sweep` (`angle`, default `5`), `style` (`choice`, default `1`)

### `absent.spinstreaks` (Spin Streaks)
Engine: `sksl`
Makes arc-shaped streaks by turning copies of the layer around a point and blending where they overlap. R, G, B and A choose per channel whether the copies keep the lowest, highest or average value, or leave that channel alone.
Params: `center` (`point`, default `[0.5, 0.5]`), `sweep` (`angle`, default `5`), `alpha` (`float`, default `1`), `bias` (`float`, default `0`), `r` (`choice`, default `1`), `g` (`choice`, default `1`), `b` (`choice`, default `1`), `a` (`choice`, default `1`)

### `absent.streakstrips` (Streak Strips)
Engine: `sksl`
Cuts the layer into parallel strips and stretches one line of the picture across each strip, like a glitchy scan.
Params: `count` (`float`, default `10`), `angle` (`angle`, default `45`), `phase` (`float`, default `0`), `maskToLayer` (`switch`, default `False`), `alpha` (`float`, default `1`)

### `absent.unsharpmask` (Unsharp Mask)
Engine: `sksl`
Sharpens by adding back the difference between the layer and a blurred copy of it. Strength sets how wide the blur is, Amount how much is added back, and Threshold above 50% leaves small differences alone. Mask Color Red shows the mask in red where the brightness differs from the blurred copy by more than Threshold above 50%.
Params: `blurRadius` (`float`, default `0.02`), `amount` (`float`, default `0.5`), `threshold` (`float`, default `0.5`), `showMask` (`switch`, default `False`), `maskColor` (`choice`, default `0`), `style` (`choice`, default `0`)

### `absent.vortexblur` (Vortex Blur)
Engine: `sksl`
Blurs the layer in a whirl around Center, strongest in the middle and fading out at Radius (a share of the screen). Color Aberration spreads the red, green and blue channels apart around Center Channel.
Params: `center` (`point`, default `[0.5, 0.5]`), `strength` (`float`, default `0.1`), `radius` (`float`, default `0.3`), `aberration` (`float`, default `0`), `centerChannel` (`choice`, default `1`)

### `absent.warpblur` (Warp Blur)
Engine: `sksl`
Smears the layer along smooth fractal noise, so each spot streaks a different length and way. Direction picks the way the streaks run, Single Axis keeps them to that way only, and Bias pushes every streak the same way.
Params: `parallax` (`point`, default `[0, 0]`), `offset` (`point`, default `[0, 0]`), `strength` (`float`, default `0.25`), `evolution` (`float`, default `0`), `direction` (`choice`, default `4`), `scale` (`float`, default `1`), `stretch` (`point`, default `[1, 1]`), `seed` (`float`, default `0`), `singleAxis` (`switch`, default `True`), `screenSpace` (`switch`, default `False`), `octaves` (`float`, default `6`), `bias` (`float`, default `0`)

### `absent.zoomstreaks` (Zoom Streaks)
Engine: `sksl`
Makes streaks that shoot out from a point by scaling copies of the layer around it and keeping the brightest pixels. Average gives a zoom blur. R, G, B and A choose per channel whether the copies keep the lowest, highest or average value, or leave that channel alone.
Params: `center` (`point`, default `[0.5, 0.5]`), `zoom` (`float`, default `0.15`), `alpha` (`float`, default `1`), `bias` (`float`, default `0`), `r` (`choice`, default `1`), `g` (`choice`, default `1`), `b` (`choice`, default `1`), `a` (`choice`, default `1`), `alight` (`choice`, default `0`)

## Category: `color` (47)

### `absent.beatflash` (Beat Flash)
Engine: `sksl`
Flashes the layer with a color on every beat. Select your music clip, open its menu and tap Mark Beats first; without beat marks it follows the BPM setting.
Params: `strength` (`float`, default `0.8`), `color` (`color`, default `#ffffff`), `decay` (`float`, default `0.4`), `beats` (`choice`, default `0`), `offset` (`float`, default `0`), `bpm` (`float`, default `120`)

### `absent.beatglow` (Beat Glow)
Engine: `sksl`
Makes the bright parts of the layer glow on every beat. Select your music clip, open its menu and tap Mark Beats first; without beat marks it follows the BPM setting.
Params: `strength` (`float`, default `1.5`), `threshold` (`float`, default `0.4`), `blur` (`float`, default `24`), `color` (`color`, default `#ffffff`), `decay` (`float`, default `0.4`), `beats` (`choice`, default `0`), `offset` (`float`, default `0`), `bpm` (`float`, default `120`)

### `absent.beatpulse` (Beat Pulse)
Engine: `sksl`
Brightens the layer on every beat like a flash of exposure; a negative strength darkens it. Select your music clip, open its menu and tap Mark Beats first; without beat marks it follows the BPM setting.
Params: `strength` (`float`, default `1`), `decay` (`float`, default `0.4`), `beats` (`choice`, default `0`), `offset` (`float`, default `0`), `bpm` (`float`, default `120`)

### `absent.beatrgbsplit` (Beat RGB Split)
Engine: `sksl`
Pulls the red and blue channels apart on every beat. Select your music clip, open its menu and tap Mark Beats first; without beat marks it follows the BPM setting.
Params: `strength` (`float`, default `0.03`), `angle` (`angle`, default `0`), `decay` (`float`, default `0.4`), `beats` (`choice`, default `0`), `offset` (`float`, default `0`), `bpm` (`float`, default `120`)

### `absent.brightnesscontrast` (Brightness / Contrast)
Engine: `sksl` | aliases: `Brightness & Contrast`
Adjusts the brightness and contrast of the image.
Params: `brightness` (`float`, default `0.1`), `contrast` (`float`, default `0.3`), `style` (`choice`, default `0`)

### `absent.bumpmap` (Bump Map)
Engine: `sksl`
Lights the layer as if its brightness were a raised surface, for an embossed, textured look that keeps the colors.
Params: `angle` (`angle`, default `135`), `height` (`float`, default `4`), `ambient` (`float`, default `0.4`), `shine` (`float`, default `0.3`), `light` (`color`, default `#ffffff`)

### `absent.bumpmap2` (Bump Map 2)
Engine: `sksl`
Lights the layer with a movable highlight and a choice of six surface textures.
Params: `texture` (`choice`, default `1`), `textureScale` (`float`, default `1`), `textureStretch` (`point`, default `[1, 1]`), `textureAngle` (`angle`, default `0`), `textureCrop` (`float`, default `1`), `mirror` (`switch`, default `False`), `coloring` (`choice`, default `1`), `textureColor` (`color`, default `#ff88ccee`), `shadingType` (`choice`, default `1`), `lightIntensity` (`float`, default `1`), `shine` (`float`, default `0.8`), `spec` (`float`, default `30`), `ambient` (`float`, default `0.6`), `lightColor` (`color`, default `#ffffffff`), `shineColor` (`color`, default `#ffffffff`), `lightDirection` (`point`, default `[75, -75]`), `lightDepth` (`float`, default `600`), `height` (`float`, default `0.1`), `smoothing` (`float`, default `1`), `legacy` (`switch`, default `False`)

### `absent.channelmixer` (Channel Mixer)
Engine: `sksl`
Rebuilds the picture from its red, green and blue channels: each channel adds its own Color, then Gamma bends each channel and Offset lifts or lowers all of them.
Params: `red` (`color`, default `#ff0000`), `green` (`color`, default `#00ff00`), `blue` (`color`, default `#0000ff`), `gammaRed` (`float`, default `1`), `gammaGreen` (`float`, default `1`), `gammaBlue` (`float`, default `1`), `offset` (`float`, default `0`)

### `absent.coloradjust` (Color Adjust)
Engine: `sksl`
Adjusts brightness, contrast, saturation and vibrance in one step; vibrance strengthens the duller colors most.
Params: `brightness` (`float`, default `0`), `contrast` (`float`, default `0`), `saturation` (`float`, default `1`), `vibrance` (`float`, default `0`)

### `absent.colorbalance` (Color Balance)
Engine: `sksl`
Pushes the shadows, midtones and highlights towards their own colors (gray leaves a range unchanged). Keep Brightness holds each pixel's brightness while the colors change.
Params: `shadows` (`color`, default `#3060a0`), `midtones` (`color`, default `#808080`), `highlights` (`color`, default `#ffb070`), `amount` (`float`, default `0.5`), `preserve` (`switch`, default `True`), `style` (`choice`, default `1`)

### `absent.colorize` (Colorize)
Engine: `sksl`
Tints the whole layer with one hue. Light and Shade maps the layer's brightness onto the hue; Keep Brightness keeps each pixel's brightness and swaps in the hue's colour.
Params: `hue` (`angle`, default `0`), `amount` (`float`, default `0.5`), `style` (`choice`, default `0`)

### `absent.colorwheels` (Color Tune)
Engine: `sksl` | aliases: `Lift Gamma Gain`
Color wheels for the shadows (lift), midtones (gamma) and highlights (gain): a hue, how far to push it, and a level. Offset shifts every tone. The By Brightness style weights each wheel by the pixel's brightness.
Params: `liftHue` (`angle`, default `210`), `liftAmount` (`float`, default `0.3`), `liftLevel` (`float`, default `0`), `gammaHue` (`angle`, default `0`), `gammaAmount` (`float`, default `0`), `gammaLevel` (`float`, default `0`), `gainHue` (`angle`, default `35`), `gainAmount` (`float`, default `0.3`), `gainLevel` (`float`, default `0`), `offsetHue` (`angle`, default `0`), `offsetAmount` (`float`, default `0`), `offsetLevel` (`float`, default `0`), `style` (`choice`, default `0`)

### `absent.darkglow` (Dark Glow)
Engine: `sksl`
Spreads the dark parts of the layer out over the bright ones, like a glow made of shadow.
Params: `blur` (`float`, default `40`), `threshold` (`float`, default `0.3`), `color` (`color`, default `#000000`), `blend` (`float`, default `0.25`), `alpha` (`float`, default `0.75`), `style` (`choice`, default `0`)

### `absent.deepglow` (Deep Glow)
Engine: `sksl`
A rich, bright glow that spreads far: a hot core near the layer that fades smoothly into a wide, soft haze.
Params: `blur` (`float`, default `60`), `exposure` (`float`, default `0`), `intensity` (`float`, default `1`), `falloff` (`float`, default `0.5`), `threshold` (`float`, default `0.4`), `knee` (`float`, default `0.3`), `opacity` (`float`, default `1`), `original` (`float`, default `1`), `outside` (`float`, default `1`), `saturation` (`float`, default `0`), `vibrance` (`float`, default `0`), `hue` (`angle`, default `0`), `tint` (`color`, default `#ffff8a3d`), `tintAmount` (`float`, default `0`), `limit` (`switch`, default `False`), `low` (`float`, default `0.5`), `high` (`float`, default `1`), `softness` (`float`, default `0.1`), `style` (`choice`, default `1`)

### `absent.difference` (Difference)
Engine: `sksl`
Shows how the layer differs from what is behind it, like the Difference blending mode but at this point in the effect list.
Params: `amount` (`float`, default `1`)

### `absent.dropshadow` (Drop Shadow)
Engine: `sksl`
Draws a soft shadow of the layer's shape behind it, moved by Offset X and Offset Y. Spread grows the shadow before it fades out.
Params: `color` (`color`, default `#000000`), `opacity` (`float`, default `0.6`), `blur` (`float`, default `12`), `x` (`float`, default `12`), `y` (`float`, default `12`), `spread` (`float`, default `0`)

### `absent.duotone` (Duotone)
Engine: `sksl`
Applies a two-color gradient map based on luminance with contrast and amount controls.
Params: `contrast` (`float`, default `1.0`), `amount` (`float`, default `1.0`), `color1` (`color`, default `#000000`), `color2` (`color`, default `#FFFFFF`)

### `absent.exposure` (Exposure / Gamma)
Engine: `sksl` | aliases: `Exposure`
Simulates photographic exposure with stops, offset, and gamma correction. Brighten See-Through Parts lets partly transparent pixels, such as a blurred edge, brighten past white.
Params: `stops` (`float`, default `0.7`), `offset` (`float`, default `0.0`), `gamma` (`float`, default `1.0`), `soft` (`switch`, default `False`)

### `absent.fourcolor` (Four-color Gradient)
Engine: `sksl` | aliases: `Four-Color Gradient`
Blends four colors placed at four points (in pixels from the layer's center) over the layer.
Params: `color1` (`color`, default `#ffff3c6e`), `point1` (`point`, default `[-400, -400]`), `color2` (`color`, default `#ffffc83c`), `point2` (`point`, default `[400, -400]`), `color3` (`color`, default `#ff3cc8ff`), `point3` (`point`, default `[400, 400]`), `color4` (`color`, default `#ff6e3cff`), `point4` (`point`, default `[-400, 400]`), `softness` (`float`, default `1`), `opacity` (`float`, default `0.7`), `blend` (`choice`, default `0`), `corner` (`switch`, default `False`), `falloff` (`choice`, default `0`), `style` (`choice`, default `0`), `wideBlend` (`switch`, default `False`)

### `absent.gradientmap` (Gradient Map)
Engine: `sksl`
Recolors the picture by brightness through three colors, with repeats and a phase. Scale Brightness multiplies the result by the picture's own brightness.
Params: `color1` (`color`, default `#ff1b1464`), `color2` (`color`, default `#ffd4145a`), `color3` (`color`, default `#fffbb03b`), `repeat` (`float`, default `1`), `phase` (`float`, default `0`), `reverse` (`switch`, default `False`), `scaleBrightness` (`switch`, default `False`), `saturation` (`float`, default `1.0`), `opacity` (`float`, default `1`), `squeeze` (`float`, default `0`), `style` (`choice`, default `0`), `useStopAlpha` (`switch`, default `True`)

### `absent.gradientoverlay` (Gradient Overlay)
Engine: `sksl`
Lays a two-color gradient over the layer with a choice of shapes and blend modes.
Params: `color1` (`color`, default `#ff3a1c71`), `color2` (`color`, default `#ffffaf7b`), `shape` (`choice`, default `0`), `angle` (`angle`, default `90`), `scale` (`float`, default `1`), `opacity` (`float`, default `0.6`), `blend` (`choice`, default `0`), `offset` (`point`, default `[0, 0]`), `style` (`choice`, default `0`), `look` (`choice`, default `0`)

### `absent.highlightshadow` (Highlights and Shadows)
Engine: `sksl` | aliases: `Highlights & Shadows`
Recovers or boosts bright highlights and lifts or deepens dark shadows, going by the brightness of each pixel.
Params: `highlights` (`float`, default `1.0`), `shadows` (`float`, default `1.0`), `style` (`choice`, default `0`)

### `absent.hsl` (HSL)
Engine: `sksl`
Changes the hue, saturation and lightness of one color range at a time (reds, oranges, greens and so on) and leaves the other colors alone.
Params: `range` (`choice`, default `0`), `redHue` (`float`, default `0`), `redSaturation` (`float`, default `0`), `redLightness` (`float`, default `0`), `orangeHue` (`float`, default `0`), `orangeSaturation` (`float`, default `0`), `orangeLightness` (`float`, default `0`), `yellowHue` (`float`, default `0`), `yellowSaturation` (`float`, default `0`), `yellowLightness` (`float`, default `0`), `greenHue` (`float`, default `0`), `greenSaturation` (`float`, default `0`), `greenLightness` (`float`, default `0`), `cyanHue` (`float`, default `0`), `cyanSaturation` (`float`, default `0`), `cyanLightness` (`float`, default `0`), `blueHue` (`float`, default `0`), `blueSaturation` (`float`, default `0`), `blueLightness` (`float`, default `0`), `purpleHue` (`float`, default `0`), `purpleSaturation` (`float`, default `0`), `purpleLightness` (`float`, default `0`), `magentaHue` (`float`, default `0`), `magentaSaturation` (`float`, default `0`), `magentaLightness` (`float`, default `0`), `brightness` (`float`, default `1`), `opacity` (`float`, default `1`), `blend` (`choice`, default `0`)

### `absent.huesaturation` (Hue & Saturation)
Engine: `sksl`
Turns colors around the color wheel and makes them stronger or weaker; vibrance strengthens the duller colors most.
Params: `hue` (`angle`, default `60`), `saturation` (`float`, default `1.4`), `vibrance` (`float`, default `0`), `lightness` (`float`, default `0`), `style` (`choice`, default `0`)

### `absent.hueshift` (Hue Shift)
Engine: `sksl`
Turns every color around the color wheel by the same angle and keeps the brightness.
Params: `hue` (`angle`, default `0`)

### `absent.invert` (Invert)
Engine: `sksl`
Inverts the color channels of the image with a blend amount and optional alpha inversion.
Params: `amount` (`float`, default `1.0`), `invert_alpha` (`switch`, default `0`), `red` (`float`, default `1.0`), `green` (`float`, default `1.0`), `blue` (`float`, default `1.0`)

### `absent.levels` (Levels)
Engine: `sksl`
Adjusts the levels of the image with input black/white points, gamma, and output black/white points.
Params: `inBlack` (`float`, default `0.1`), `inWhite` (`float`, default `0.85`), `gamma` (`float`, default `1.0`), `outBlack` (`float`, default `0.0`), `outWhite` (`float`, default `1.0`)

### `absent.lightglow` (Light Glow)
Engine: `sksl`
Adds a colored glow around the parts of the picture brighter than a threshold.
Params: `blur` (`float`, default `90`), `threshold` (`float`, default `0.6`), `intensity` (`float`, default `1.0`), `color` (`color`, default `#ffffe0a0`), `blend` (`float`, default `1.0`), `opacity` (`float`, default `1`), `soften` (`float`, default `0`), `mask` (`switch`, default `False`), `style` (`choice`, default `1`)

### `absent.longshadow` (Long Shadow)
Engine: `sksl`
Casts long, parallel shadows from the opaque parts of the layer.
Params: `angle` (`angle`, default `45`), `reach` (`float`, default `300`), `color` (`color`, default `#000000`), `alpha` (`float`, default `0.6`), `fade` (`float`, default `0.5`), `solidity` (`float`, default `1.0`), `fill` (`float`, default `1`), `samples` (`float`, default `64`)

### `absent.palettemap` (Palette Map)
Engine: `sksl`
Maps each pixel to the nearest color in a palette: up to eight colors you pick, or a palette of up to 512 colors from a preset or an imported file. Dither patterns mix neighbouring palette colors to show more shades. Alpha blends the mapped colors with the original layer.
Params: `source` (`choice`, default `0`), `colors` (`float`, default `5`), `color1` (`color`, default `#1d2b53`), `color2` (`color`, default `#7e2553`), `color3` (`color`, default `#ff004d`), `color4` (`color`, default `#ffa300`), `color5` (`color`, default `#fff1e8`), `color6` (`color`, default `#ff55ff`), `color7` (`color`, default `#ffff55`), `color8` (`color`, default `#ffffff`), `palette` (`text`, default `000000 1d2b53 7e2553 008751 ab5236 5f574f c2c3c7 fff1e8 ff004d ffa300 ffec27 00e436 29adff 83769c ff77a8 ffccaa`), `pattern` (`choice`, default `0`), `dither` (`float`, default `1`), `alpha` (`float`, default `1`)

### `absent.posterize` (Posterize)
Engine: `sksl`
Cuts each color channel into a number of flat Steps, so smooth gradients turn into bands. Offset moves where the band edges fall.
Params: `levels` (`float`, default `10`), `offset` (`float`, default `0`), `style` (`choice`, default `0`)

### `absent.radialshadow` (Radial Shadow)
Engine: `sksl`
Casts long shadows from the opaque parts of the layer, spreading out away from a light point.
Params: `light` (`point`, default `[0.3, 0.2]`), `reach` (`float`, default `0.25`), `color` (`color`, default `#000000`), `alpha` (`float`, default `0.1`), `fill` (`float`, default `1`), `fade` (`float`, default `0`), `style` (`choice`, default `0`)

### `absent.rays` (Rays)
Engine: `sksl`
Shines rays of light out from the bright parts of the layer, away from a center point.
Params: `center` (`point`, default `[0.5, 0.5]`), `reach` (`float`, default `0.15`), `intensity` (`float`, default `1`), `threshold` (`float`, default `0.6`), `thresholdAdd` (`color`, default `#000000`), `color` (`color`, default `#2d1ef6`), `blend` (`float`, default `0`), `style` (`choice`, default `1`), `look` (`choice`, default `0`)

### `absent.replacecolor` (Replace Color)
Engine: `sksl`
Replaces one color with another. Alpha controls the replacement strength; Lock Luminance keeps the light and shade of the original.
Params: `source` (`color`, default `#ff0000`), `target` (`color`, default `#0000ff`), `tolerance` (`float`, default `0.25`), `softness` (`float`, default `0.25`), `alpha` (`float`, default `1`), `lockLuminance` (`switch`, default `False`), `choke` (`float`, default `2`), `match` (`choice`, default `0`)

### `absent.retrodither` (Retro Dither)
Engine: `sksl`
Turns the layer into retro pixel graphics: every pixel block takes a color from a palette, such as an old console or computer palette or one you import, and a dither pattern mixes palette colors to fake more shades.
Params: `palette` (`text`, default `000000 1d2b53 7e2553 008751 ab5236 5f574f c2c3c7 fff1e8 ff004d ffa300 ffec27 00e436 29adff 83769c ff77a8 ffccaa`), `pattern` (`choice`, default `5`), `dither` (`float`, default `1`), `pixel` (`float`, default `2`), `alpha` (`float`, default `1`)

### `absent.rgbsplit` (RGB Split)
Engine: `sksl`
Splits the red, green and blue channels: the Center channel stays put and the other two shift in opposite directions along Angle. Light adds the shifted colors, Dark keeps them solid, Mask keeps only where all three overlap and Luma makes the fringes as opaque as they are bright. Average makes each spot as opaque as the share of channels that cover it.
Params: `strength` (`float`, default `0.15`), `angle` (`angle`, default `0`), `center` (`choice`, default `1`), `split` (`choice`, default `0`), `style` (`choice`, default `1`)

### `absent.saturationvibrance` (Saturation / Vibrance)
Engine: `sksl`
Makes colors stronger or weaker. Vibrance is a milder boost for the duller colors that leaves strong colors alone.
Params: `saturation` (`float`, default `0`), `vibrance` (`float`, default `1`)

### `absent.sepia` (Sepia)
Engine: `sksl`
Warm brown tones, like an old photograph.
Params: `amount` (`float`, default `1`)

### `absent.softglow` (Soft Glow)
Engine: `sksl`
Screens a soft, blurred copy of the picture over it for a dreamy glow, mostly from the highlights.
Params: `diffusion` (`float`, default `0.1`), `brightness` (`float`, default `1`), `contrast` (`float`, default `0.2`), `highlights` (`float`, default `0.5`), `color` (`color`, default `#ff5566`), `blend` (`float`, default `0.25`), `opacity` (`float`, default `1`), `outside` (`float`, default `0`), `falloff` (`choice`, default `0`), `style` (`choice`, default `0`), `highlightRolloff` (`switch`, default `False`)

### `absent.solid` (Solid Color)
Engine: `sksl`
Lays one color over the layer, keeping its shape, with a choice of blend modes.
Params: `color` (`color`, default `#2d1ef6`), `amount` (`float`, default `1`), `blend` (`choice`, default `0`)

### `absent.spectralmap` (Spectral Map)
Engine: `sksl`
Recolors the picture by brightness through a spectrum of three colors. Repeat runs through it more times, Phase shifts it and Squeeze widens each band.
Params: `phase` (`float`, default `0`), `repeat` (`float`, default `1`), `alpha` (`float`, default `1`), `squeeze` (`float`, default `0`), `saturation` (`float`, default `0`), `redColor` (`color`, default `#ffff0000`), `greenColor` (`color`, default `#ff00ff00`), `blueColor` (`color`, default `#ff0000ff`), `reverse` (`switch`, default `False`), `scaleBrightness` (`switch`, default `False`)

### `absent.splittone` (Hot Color)
Engine: `sksl` | aliases: `Split Tone`
Tints the shadows towards one hue and the highlights towards another, keeping black, white and brightness. Shadow Level bends the brightness curve and Highlight Level moves where the highlight colour starts. The Gradient Map style gives each pixel a colour from its brightness alone.
Params: `shadowHue` (`angle`, default `200`), `shadowAmount` (`float`, default `0.6`), `highlightHue` (`angle`, default `35`), `highlightAmount` (`float`, default `0.6`), `shadowLevel` (`float`, default `0`), `highlightLevel` (`float`, default `0`), `style` (`choice`, default `0`)

### `absent.spotcolor` (Spot Color)
Engine: `sksl`
Keeps one color and takes the saturation out of every other color in the layer.
Params: `color` (`color`, default `#ff0000`), `threshold` (`float`, default `0.35`), `feather` (`float`, default `0.25`), `sat` (`float`, default `0`), `choke` (`float`, default `5`), `grey` (`choice`, default `0`)

### `absent.temperature` (Color Temperature)
Engine: `sksl`
Warms or cools the picture like light of a color temperature in kelvin; 6500 K leaves it unchanged.
Params: `kelvin` (`float`, default `3200`), `strength` (`float`, default `1`)

### `absent.threshold` (Threshold)
Engine: `sksl`
Pure black and white, split at a brightness.
Params: `level` (`float`, default `0.4`), `feather` (`float`, default `0`), `invert` (`switch`, default `False`), `blend` (`choice`, default `0`)

### `absent.tint` (Tint)
Engine: `sksl`
Maps the picture's luminance between a shadow color and a highlight color with a blend amount.
Params: `amount` (`float`, default `1.0`), `shadowColor` (`color`, default `#000000`), `highlightColor` (`color`, default `#FFFFFF`)

### `absent.warmglow` (Warm Glow)
Engine: `sksl`
Blurs the layer and keeps the darker of the blur and the picture in each color, so shadows spread softly into the bright parts. Mask limits the effect to a rectangle, an ellipse or a polygon.
Params: `blur` (`float`, default `50`), `mask` (`choice`, default `0`), `maskCenter` (`point`, default `[0.5, 0.5]`), `maskWidth` (`float`, default `0.5`), `maskHeight` (`float`, default `0.5`), `sides` (`float`, default `6`), `feather` (`float`, default `0.1`)

## Category: `distort` (40)

### `absent.beatglitch` (Beat Glitch)
Engine: `sksl`
Breaks the layer into shifted slices with split colors on every beat. Select your music clip, open its menu and tap Mark Beats first; without beat marks it follows the BPM setting.
Params: `strength` (`float`, default `0.5`), `slices` (`float`, default `14`), `decay` (`float`, default `0.4`), `beats` (`choice`, default `0`), `offset` (`float`, default `0`), `bpm` (`float`, default `120`)

### `absent.bend` (Bend)
Engine: `sksl`
Bends the layer along a circular arc; the Origin side stays put and the far side turns to the angle you set, a positive angle to the left. Best on long, thin layers.
Params: `origin` (`choice`, default `3`), `amount` (`angle`, default `0`), `start` (`float`, default `0`), `before` (`choice`, default `0`), `tuneHead` (`float`, default `0.75`), `tuneTail` (`float`, default `0.25`)

### `absent.bitwisecorruption` (Bitwise Corruption)
Engine: `sksl`
Applies databending artifacts using bitwise byte operations, coordinate XOR pixel swaps, wrapped block row shifts, macroblock quantization and YCbCr chroma corruption.
Params: `operation` (`choice`, default `0`), `blockSize` (`float`, default `16`), `amount` (`float`, default `0.3`), `bits` (`float`, default `3`), `coordXor` (`float`, default `2`), `quantize` (`float`, default `32`), `chromaShift` (`float`, default `0.35`), `rate` (`float`, default `8`), `seed` (`float`, default `0`)

### `absent.brokenglass` (Broken Glass)
Engine: `sksl`
Shatters the picture like a pane of glass hit at the impact point: cracks run out from it, then the shards break loose and fly apart, turning in 3D and falling. Animate Progress from 0 to 100% to go from whole glass to flying pieces. Saved projects keep the Classic look.
Params: `debris` (`float`, default `15`), `progress` (`float`, default `0.2`), `impact` (`point`, default `[0.5, 0.5]`), `pieces` (`float`, default `14`), `force` (`float`, default `1`), `spin` (`float`, default `180`), `tilt` (`float`, default `0.6`), `gravity` (`float`, default `0.5`), `style` (`choice`, default `1`), `cracks` (`float`, default `1`), `crackWidth` (`float`, default `1.5`), `crackBright` (`float`, default `0.85`), `edges` (`float`, default `0.5`), `seed` (`float`, default `0`)

### `absent.bulge` (Pinch/Bulge)
Engine: `sksl`
Bulges the layer out like a lens (positive Strength) or pinches it in toward Center (negative) inside a circle of Radius, a share of the layer size. Measure On Screen takes Radius as a share of the screen. Falloff Smooth blends the lens more gently into the rest of the layer.
Params: `center` (`point`, default `[0.5, 0.5]`), `amount` (`float`, default `-0.9`), `radius` (`float`, default `0.3`), `reach` (`choice`, default `0`), `curve` (`choice`, default `0`)

### `absent.circularripple` (Circular Ripple)
Engine: `sksl`
Makes circular ripples spread out from a point, like a drop falling into water. Measure On Screen measures Frequency, Strength and Radius on the screen instead of the layer.
Params: `center` (`point`, default `[0.5, 0.5]`), `frequency` (`float`, default `20`), `strength` (`float`, default `0.03`), `phase` (`float`, default `0`), `radius` (`float`, default `0.3`), `feather` (`float`, default `0.1`), `reach` (`choice`, default `0`), `style` (`choice`, default `1`)

### `absent.codedisintegration` (Code Disintegration)
Engine: `sksl`
Sweeps a disintegration front across the layer, decoding pixels into falling digital code columns with glowing heads and fading trails.
Params: `progress` (`float`, default `0.5`), `direction` (`choice`, default `0`), `bandWidth` (`float`, default `0.3`), `cellSize` (`float`, default `16`), `fallSpeed` (`float`, default `1.2`), `trailLength` (`float`, default `12`), `changeRate` (`float`, default `8`), `codeColor` (`color`, default `#3cff6b`), `keepColor` (`float`, default `0.65`), `headGlow` (`float`, default `0.85`), `background` (`choice`, default `0`), `seed` (`float`, default `0`)

### `absent.curl` (Curl)
Engine: `sksl`
Rolls one end of the layer around a circle while the other end stays flat; animate Offset to roll or unroll it. Best on wide, thin layers.
Params: `offset` (`float`, default `0.5`), `radius` (`float`, default `1`), `curlFrom` (`choice`, default `1`), `direction` (`choice`, default `0`), `stretch` (`float`, default `1`), `edgeStyle` (`choice`, default `0`)

### `absent.datamosh` (Datamosh)
Engine: `sksl`
Between the start and end times, in seconds from the beginning of the layer, the picture stops refreshing and is dragged around by the motion that follows, as if a key frame were missing. Video layers are smeared by their real motion, other layers by moving blocks.
Params: `start` (`float`, default `0`), `end` (`float`, default `2`), `intensity` (`float`, default `1`), `block` (`float`, default `16`), `decay` (`float`, default `0.05`), `glitch` (`float`, default `0.1`), `bloom` (`float`, default `0.3`)

### `absent.displacementmap` (Displacement Map)
Engine: `sksl`
Uses the layer's colors to push the layers behind it around, then hides itself; or, with Map set to Layer Below, pushes this layer by the layer beneath.
Params: `offset` (`point`, default `[0, 0]`), `xchannel` (`choice`, default `0`), `ychannel` (`choice`, default `1`), `edges` (`choice`, default `1`), `fromCenter` (`switch`, default `False`), `invert` (`switch`, default `False`), `map` (`choice`, default `0`), `style` (`choice`, default `0`)

### `absent.fractalwarp` (Fractal Warp)
Engine: `sksl`
Warps the layer with folded fractal noise, for fire, water and heat shimmer.
Params: `strength` (`float`, default `0.15`), `intensity` (`float`, default `1.0`), `scale` (`float`, default `1`), `evolution` (`float`, default `0`), `complexity` (`float`, default `4`), `seed` (`float`, default `0`), `offset` (`point`, default `[0, 0]`), `parallax` (`point`, default `[0, 0]`), `screenSpace` (`switch`, default `False`), `screenSize` (`choice`, default `0`)

### `absent.glass` (Glass)
Engine: `sksl`
Turns the layer's shape into beveled glass that bends the layers behind it, with a highlight along the rim. Light Soft shows the layer at Fill and lights the glass with Color, brightest along the inner edge of the bevel that faces the light.
Params: `blur` (`float`, default `24`), `refraction` (`float`, default `30`), `angle` (`angle`, default `135`), `highlight` (`float`, default `0.6`), `color` (`color`, default `#bfe6ff`), `tint` (`float`, default `0.15`), `light` (`choice`, default `0`), `fill` (`float`, default `0`), `style` (`choice`, default `0`)

### `absent.glitch` (Glitch)
Engine: `sksl`
Random horizontal block displacement and color channel offsets, changing a few times per second.
Params: `intensity` (`float`, default `0.5`), `blockHeight` (`float`, default `20.0`), `seed` (`float`, default `0.0`)

### `absent.hexagontilerotate` (Hexagon Tile Rotate)
Engine: `sksl`
Divides the layer into hexagonal tiles and turns the picture inside every tile on its own.
Params: `rotation` (`angle`, default `60`), `offset` (`point`, default `[0, 0]`), `count` (`float`, default `10`), `angle` (`angle`, default `0`), `random` (`float`, default `0`), `seed` (`float`, default `0`), `edgeStyle` (`choice`, default `0`), `cellSize` (`float`, default `-1`), `warpAngle` (`angle`, default `0`), `twirl` (`float`, default `0`)

### `absent.hexagontileshift` (Hexagon Tile Shift)
Engine: `sksl`
Divides the layer into hexagonal tiles and slides the picture inside every tile in a random direction.
Params: `strength` (`float`, default `0.1`), `offset` (`point`, default `[0, 0]`), `count` (`float`, default `10`), `angle` (`angle`, default `0`), `seed` (`float`, default `0`)

### `absent.hexagontiling` (Hexagon Tiling)
Engine: `sksl`
Repeats the middle of the layer in hexagonal tiles that fill the screen.
Params: `scale` (`float`, default `1`), `angle` (`angle`, default `0`), `mirror` (`switch`, default `False`), `lineWidth` (`float`, default `0`), `feather` (`float`, default `0.05`), `fit` (`choice`, default `0`), `crop` (`float`, default `1`), `stretch` (`point`, default `[1, 1]`), `offset` (`point`, default `[0, 0]`), `screenSpace` (`switch`, default `False`), `mask` (`switch`, default `False`), `edgeStyle` (`choice`, default `0`)

### `absent.innerbulge` (Inner Pinch/Bulge)
Engine: `sksl`
Bulges the layer out or pinches it in inside a circle of Radius around Center, while the edges of the layer stay where they are. Feather is how far in from the edges the layer starts to move; Gaussian keeps the middle evenly magnified with a shorter falloff.
Params: `center` (`point`, default `[0.5, 0.5]`), `strength` (`float`, default `0.5`), `radius` (`float`, default `0.3`), `feather` (`float`, default `0.1`), `gaussian` (`switch`, default `False`), `style` (`choice`, default `1`)

### `absent.kaleidoscope` (Kaleidoscope)
Engine: `sksl`
Mirrored slices around a point.
Params: `center` (`point`, default `[0.5, 0.5]`), `segments` (`float`, default `6`), `angle` (`angle`, default `0`), `mirror` (`switch`, default `True`), `direction` (`choice`, default `0`), `edgeStyle` (`choice`, default `0`)

### `absent.liquidglass` (Liquid Glass)
Engine: `sksl`
Turns the layer's shape into clear, rounded glass like a phone button: the layers behind bend most near the rim, with a bright edge on the lit side and a softer one opposite. Frost blurs what is behind it and Rainbow Edge splits the colors at the rim.
Params: `blur` (`float`, default `40`), `refraction` (`float`, default `45`), `frost` (`float`, default `3`), `dispersion` (`float`, default `0.3`), `angle` (`angle`, default `135`), `highlight` (`float`, default `0.8`), `color` (`color`, default `#ffffff`), `tint` (`float`, default `0.08`)

### `absent.mirror` (Mirror)
Engine: `sksl`
Reflects one half of the image across a mirror line defined by an angle and a center point.
Params: `angle` (`angle`, default `90`), `center` (`point`, default `[0.5, 0.5]`), `style` (`choice`, default `0`), `alpha` (`float`, default `1`), `offset` (`float`, default `0`), `blend` (`choice`, default `0`)

### `absent.noisedisplace` (Noise Displace)
Engine: `sksl`
Displaces pixels using smooth value noise that animates over time.
Params: `amount` (`float`, default `30`), `scale` (`float`, default `100`), `speed` (`float`, default `1`)

### `absent.ominoglass` (Omino Glass)
Engine: `sksl`
Glass made from the layer's brightness: refracts what is behind it with rainbow fringes and lights the surface like a lens.
Params: `bevel` (`float`, default `0.1`), `refraction` (`float`, default `5`), `aberration` (`float`, default `5`), `feature` (`float`, default `100`), `samples` (`float`, default `2`), `color` (`color`, default `#ff5566`), `blend` (`float`, default `0`), `shading` (`choice`, default `1`), `intensity` (`float`, default `1`), `shine` (`float`, default `0.8`), `specularity` (`float`, default `30`), `ambient` (`float`, default `0.1`), `light` (`color`, default `#ffffff`), `direction` (`point`, default `[75, -75]`), `elevation` (`float`, default `100`), `useLuma` (`switch`, default `True`), `amount` (`float`, default `0`), `scale` (`float`, default `1`), `evolution` (`float`, default `0`), `seed` (`float`, default `0`), `style` (`choice`, default `0`)

### `absent.pixelate` (Pixelate)
Engine: `sksl`
Turns the layer into blocks of one color each, taken from the middle of the block, on a grid centered on the layer (or on the frame with Screen Space). Stretch, Offset and Angle shape the grid and Vignette darkens each block toward its edges.
Params: `blockSize` (`float`, default `20`), `stretch` (`point`, default `[1, 1]`), `offset` (`point`, default `[0, 0]`), `angle` (`angle`, default `0`), `vignette` (`float`, default `0`), `screenSpace` (`switch`, default `False`), `centerCell` (`switch`, default `False`), `threshold` (`float`, default `0`), `saturation` (`float`, default `0`), `edges` (`choice`, default `0`), `style` (`choice`, default `0`), `edgeStyle` (`choice`, default `0`)

### `absent.pixelsort` (Pixel Sort)
Engine: `native`
Finds runs of pixels matching a threshold mask along rows, columns or an angle and sorts each span in place by brightness, hue, saturation or RGB channel.
Params: `direction` (`choice`, default `0`), `angle` (`angle`, default `0`), `sortBy` (`choice`, default `0`), `order` (`choice`, default `0`), `lower` (`float`, default `0.25`), `upper` (`float`, default `0.8`), `maskMode` (`choice`, default `0`), `maxSpan` (`float`, default `256`), `jitter` (`float`, default `0`), `amount` (`float`, default `1`), `showMask` (`switch`, default `False`), `seed` (`float`, default `0`)

### `absent.polar` (Polar Coordinates)
Engine: `sksl`
Bends the layer around its center, turning straight lines into circles, or unrolls circles into straight lines. Layout picks which edge of the layer meets in the middle.
Params: `amount` (`float`, default `1`), `direction` (`choice`, default `0`), `middle` (`choice`, default `0`), `radius` (`float`, default `0`), `angle` (`angle`, default `0`), `scale` (`float`, default `1`), `repeat` (`float`, default `1`), `mirror` (`switch`, default `False`), `style` (`choice`, default `0`)

### `absent.polardisplacement` (Polar Displacement Map)
Engine: `sksl`
Turns and pulls the layers behind this one around a center point by the layer's colors, then hides the layer.
Params: `angle` (`angle`, default `0`), `reach` (`float`, default `0`), `phi` (`choice`, default `0`), `rho` (`choice`, default `0`), `edges` (`choice`, default `1`), `center` (`point`, default `[0, 0]`), `fromCenter` (`switch`, default `False`), `invert` (`switch`, default `False`)

### `absent.puppet` (Puppet Pin)
Engine: `native`
Bends the layer like a puppet: put pins on it, then drag or animate the pins and the picture follows them smoothly.
Params: `falloff` (`float`, default `1`), `density` (`float`, default `24`), `expansion` (`float`, default `0`), `sway` (`switch`, default `False`), `swayAmount` (`float`, default `15`), `swaySpeed` (`float`, default `1`), `swayDirection` (`choice`, default `0`), `swayAngle` (`angle`, default `0`), `swaySeed` (`float`, default `0`), `swayPins` (`choice`, default `0`)

### `absent.reorient360` (360º Reorient Sphere)
Engine: `sksl` | aliases: `360° Reorient Sphere`
Turns a 360° panorama layer around inside its sphere, to level the horizon or change where the front is.
Params: `yaw` (`angle`, default `0`), `pitch` (`angle`, default `0`), `roll` (`angle`, default `0`), `style` (`choice`, default `0`)

### `absent.ripple` (Ripple)
Engine: `sksl`
Concentric ripples radiating from a center point with configurable amplitude, wavelength, and speed.
Params: `center` (`point`, default `[0.5, 0.5]`), `amplitude` (`float`, default `20.0`), `wavelength` (`float`, default `30.0`), `speed` (`float`, default `2.0`)

### `absent.spritecorruption` (Sprite Corruption)
Engine: `sksl`
Tears a character or layer into flickering horizontal slices with RGB channel splitting, swapped or inverted blocks, mirrored bands and static noise in abrupt bursts.
Params: `slices` (`float`, default `12`), `offsetMin` (`float`, default `-16`), `offsetMax` (`float`, default `32`), `density` (`float`, default `0.5`), `channelSplit` (`float`, default `6`), `blockSize` (`float`, default `16`), `blocks` (`float`, default `0.35`), `staticAmount` (`float`, default `0.3`), `rate` (`float`, default `12`), `burst` (`float`, default `0.6`), `pixelSnap` (`switch`, default `False`), `seed` (`float`, default `0`)

### `absent.squeeze` (Squeeze)
Engine: `sksl`
Pinches the middle of the layer inward with positive Strength and bulges it outward with negative Strength. Legacy preserves the shape of older projects. Hourglass also pushes the top and bottom edges out in the middle.
Params: `amount` (`float`, default `0`), `shape` (`choice`, default `2`)

### `absent.stretch` (Stretch Segment)
Engine: `sksl`
Cuts the layer along a line and pulls the two halves apart, stretching the pixels on the line into the gap.
Params: `cutAngle` (`angle`, default `0`), `span` (`float`, default `10`), `shift` (`float`, default `0`), `spread` (`float`, default `0`), `relative` (`switch`, default `False`), `style` (`choice`, default `0`)

### `absent.tilerotate` (Tile Rotate)
Engine: `sksl`
Divides the layer into a grid of tiles and turns the picture inside every tile on its own.
Params: `rotation` (`angle`, default `45`), `offset` (`point`, default `[0, 0]`), `count` (`float`, default `10`), `stretch` (`point`, default `[1, 1]`), `angle` (`angle`, default `0`), `random` (`float`, default `0`), `seed` (`float`, default `0`), `screenSpace` (`switch`, default `False`), `edges` (`choice`, default `0`), `style` (`choice`, default `1`), `edgeStyle` (`choice`, default `0`)

### `absent.tiles` (Tiles)
Engine: `sksl`
Repeats the layer to fill the screen. Raise Crop to make smaller tiles, with optional mirroring, row offset and rotation. Legacy Scale preserves older projects. Inside Tiles keeps every tile the size of the layer and zooms and turns the picture inside it.
Params: `zoom` (`float`, default `1`), `offset` (`float`, default `0`), `mirror` (`switch`, default `False`), `vertical` (`switch`, default `False`), `angle` (`angle`, default `0`), `sizing` (`choice`, default `0`), `sampleInset` (`float`, default `0`)

### `absent.tileshift` (Tile Shift)
Engine: `sksl`
Divides the layer into a grid of tiles and slides the picture inside every tile in a random direction.
Params: `strength` (`float`, default `0.1`), `offset` (`point`, default `[0, 0]`), `count` (`float`, default `10`), `stretch` (`point`, default `[1, 1]`), `angle` (`angle`, default `0`), `seed` (`float`, default `0`), `screenSpace` (`switch`, default `False`), `edges` (`choice`, default `0`), `style` (`choice`, default `1`), `edgeStyle` (`choice`, default `0`)

### `absent.turbulentdisplace` (Turbulent Displace)
Engine: `sksl`
Pushes the layer around with smooth fractal noise, for fire, water, heat haze or rough natural edges.
Params: `parallax` (`point`, default `[0, 0]`), `offset` (`point`, default `[0, 0]`), `strength` (`float`, default `0.25`), `evolution` (`float`, default `0`), `direction` (`choice`, default `0`), `scale` (`float`, default `1`), `stretch` (`point`, default `[1, 1]`), `seed` (`float`, default `0`), `screenSpace` (`switch`, default `False`), `octaves` (`float`, default `6`), `bias` (`float`, default `0`), `singleAxis` (`switch`, default `True`), `style` (`choice`, default `1`), `legacy` (`float`, default `0`)

### `absent.twirl` (Swirl)
Engine: `sksl`
Twists the layer around Center like a whirlpool, strongest in the middle and fading out at Radius (a share of the layer size). Negative Strength twists the other way. Measure On Screen takes Radius as a share of the screen and eases the twist out smoothly.
Params: `center` (`point`, default `[0.5, 0.5]`), `strength` (`float`, default `0.1`), `radius` (`float`, default `0.3`), `reach` (`choice`, default `0`), `edgeStyle` (`choice`, default `0`)

### `absent.vhs` (VHS)
Engine: `sksl`
Looks like an old video tape: color bleed, smeared lines, scanlines, tape noise and rolling tracking bands.
Params: `chroma` (`float`, default `4`), `smear` (`float`, default `2`), `scanlines` (`float`, default `0.3`), `noise` (`float`, default `0.3`), `tracking` (`float`, default `0.5`), `wobble` (`float`, default `1.5`), `saturation` (`float`, default `0.7`), `headSwitch` (`switch`, default `True`), `seed` (`float`, default `1`)

### `absent.viewer360` (360º Viewer)
Engine: `sksl` | aliases: `360° Viewer`
Shows a 360° panorama layer through a virtual camera that you can turn and zoom.
Params: `yaw` (`angle`, default `0`), `pitch` (`angle`, default `0`), `roll` (`angle`, default `0`), `fov` (`float`, default `90`), `projection` (`choice`, default `0`), `eyeDistance` (`float`, default `0`), `frame` (`float`, default `0`), `scale` (`float`, default `1`), `mirror` (`switch`, default `False`), `alight` (`choice`, default `0`)

### `absent.wavewarp` (Wave Warp)
Engine: `sksl`
Bends the layer with a sine wave: Spacing sets how many waves cross it, Magnitude how far they push, Angle the direction the waves run and Warp Angle the direction they push. Screen Space sizes the waves to the screen instead of the layer. Cross Magnitude adds a second wave, sized by Cross Spacing, that runs along Warp Angle and pushes along Angle. Origin Screen Bottom Left measures the waves from that corner of the screen on its short side, and Phase then slides them along. Damping fades the waves out toward Damping Anchor, a spot across the layer from 0 to 1 along Angle; Damping Spacing stretches the waves near the anchor above 0 and away from it below 0.
Params: `phase` (`float`, default `0`), `angle` (`angle`, default `0`), `spacing` (`float`, default `20`), `magnitude` (`float`, default `4`), `warp` (`angle`, default `90`), `damping` (`float`, default `0`), `dampingSpace` (`float`, default `0`), `dampingOrigin` (`float`, default `0.5`), `speed` (`float`, default `0`), `screenSpace` (`switch`, default `False`), `crossSpacing` (`float`, default `20`), `crossMagnitude` (`float`, default `0`), `origin` (`choice`, default `0`), `style` (`choice`, default `0`), `axes` (`choice`, default `0`)

## Category: `drawing` (23)

### `absent.ascii` (ASCII)
Engine: `sksl`
Turns the layer into text art made of letters and symbols: brighter parts get fuller characters. Size sets how wide each character is on the layer, so the characters move, turn and scale with it. Color keeps the picture's own colors or uses one color, and Edge Lines draws outlines with | - / and \ characters.
Params: `cell` (`float`, default `12`), `charset` (`choice`, default `0`), `characters` (`text`, default ` .:-=+*#%@`), `colorMode` (`choice`, default `0`), `textColor` (`color`, default `#ffffff`), `backgroundMode` (`choice`, default `1`), `background` (`color`, default `#000000`), `contrast` (`float`, default `1.2`), `brightness` (`float`, default `0`), `invert` (`switch`, default `False`), `edges` (`float`, default `0`)

### `absent.cartoon` (Cartoon)
Engine: `sksl`
Flattens the colors into a few bands and draws outlines where the picture changes sharply. Strength sets how many edges get an outline.
Params: `strength` (`float`, default `20`), `color` (`color`, default `#000000`)

### `absent.cmykhalftone` (CMYK Halftone Dots)
Engine: `sksl`
Redraws the layer like a magazine print: cyan, magenta, yellow and black dots on four rotated screens.
Params: `amount` (`float`, default `100`), `strength` (`float`, default `0.5`), `black` (`float`, default `0`), `angle` (`angle`, default `45`), `phase` (`float`, default `0.5`), `style` (`choice`, default `0`), `alight` (`choice`, default `0`)

### `absent.contourgradient` (Contour Gradient)
Engine: `sksl`
Paints a two-color gradient outwards from the edges of the opaque parts of the layer, like a soft colored halo.
Params: `color1` (`color`, default `#ff3c6e`), `color2` (`color`, default `#3cc8ff`), `blur` (`float`, default `25`), `alpha` (`float`, default `1`), `fill` (`float`, default `1`), `fade` (`switch`, default `False`), `spread` (`choice`, default `0`), `offset` (`float`, default `0`)

### `absent.contourlines` (Contour Lines)
Engine: `sksl`
Draws outline rings around the opaque parts of the layer, for stacked sticker or neon outlines.
Params: `color` (`color`, default `#ffffff`), `blur` (`float`, default `20`), `width` (`float`, default `3`), `alpha` (`float`, default `1`), `fill` (`float`, default `1`), `count` (`float`, default `1`), `phase` (`float`, default `0`), `spread` (`choice`, default `0`), `offset` (`float`, default `0`)

### `absent.drawingprogress` (Drawing Progress)
Engine: `native`
Draws a freehand drawing stroke by stroke, or the outline of a shape, from Start to End. Keyframe End from 0% to 100% to watch it being drawn. Works best on shapes with Fill off and a Stroke.
Params: `start` (`float`, default `0`), `end` (`float`, default `1`), `style` (`choice`, default `1`)

### `absent.edgedetect` (Find Edges)
Engine: `sksl` | aliases: `Edge Detect`
Bright lines where the picture changes, dark elsewhere. Ink draws dark lines on white; Color keeps the picture's own colors on the edges.
Params: `strength` (`float`, default `2`), `style` (`choice`, default `0`), `spacing` (`float`, default `1`), `threshold` (`float`, default `0`), `invert` (`switch`, default `False`)

### `absent.edgeglow` (Edge Glow)
Engine: `sksl`
Finds the edges in the layer and makes them glow like neon over a darkened picture.
Params: `threshold` (`float`, default `0.1`), `blur` (`float`, default `12`), `smoothing` (`float`, default `5`), `spread` (`float`, default `1.5`), `edges` (`float`, default `1.0`), `strength` (`float`, default `0.1`), `color` (`color`, default `#ff3cf0`), `own` (`float`, default `0.0`), `blend` (`float`, default `0`), `invert` (`switch`, default `False`), `tint` (`float`, default `0.0`), `tintColor` (`color`, default `#ffffff`), `gamma` (`float`, default `1.0`), `brightness` (`float`, default `0.0`), `mask` (`switch`, default `False`), `style` (`choice`, default `1`), `hardEdges` (`float`, default `0`)

### `absent.electricedges` (Electric Edges)
Engine: `sksl`
Draws a crackling, glowing outline around the layer. Thickness widens it into a glowing band, each Seed value gives a different pattern so an animated Seed crackles on every frame, and Evolution makes it flow. Optional contour lines inside.
Params: `blur` (`float`, default `30`), `thickness` (`float`, default `0.8`), `detail` (`float`, default `2`), `distortion` (`float`, default `0.5`), `color` (`color`, default `#ffffff`), `glowColor` (`color`, default `#3c8cff`), `alpha` (`float`, default `1`), `glow` (`float`, default `0.5`), `strength` (`float`, default `0.42`), `seed` (`float`, default `0`), `evolution` (`float`, default `0`), `fill` (`float`, default `1`), `maskStrength` (`float`, default `0`), `maskEvolution` (`float`, default `0`), `maskScale` (`float`, default `1`), `maskSeed` (`float`, default `0`), `maskColor` (`color`, default `#ff3cdc`), `contours` (`switch`, default `False`), `count` (`float`, default `20`), `phase` (`float`, default `0`), `contourAngle` (`angle`, default `0`), `contourStyle` (`choice`, default `0`)

### `absent.emboss` (Emboss)
Engine: `sksl`
Applies an emboss effect using luminance gradients along a specified light angle.
Params: `angle` (`float`, default `45.0`), `strength` (`float`, default `1.0`)

### `absent.glow` (Glow)
Engine: `native`
A halo in one color around the outside of the layer's shape. Hardness turns it from a soft fade into a solid outline.
Params: `radius` (`float`, default `100`), `alpha` (`float`, default `0.75`), `hardness` (`float`, default `0.5`), `color` (`color`, default `#ffffaa`), `blendMode` (`choice`, default `2`), `spread` (`choice`, default `0`)

### `absent.glowscan` (Glow Scan)
Engine: `sksl`
Draws a glowing outline where the picture's brightness crosses the Threshold, like a contour scan.
Params: `threshold` (`float`, default `0.5`), `radius` (`float`, default `0.1`), `feather` (`float`, default `2`), `smoothing` (`float`, default `0.05`), `tint` (`color`, default `#ff0088ff`), `blend` (`float`, default `0`), `fill` (`float`, default `1`), `alpha` (`float`, default `1`), `blur` (`float`, default `20`), `position` (`float`, default `0.5`), `width` (`float`, default `0.2`), `softness` (`float`, default `0.1`), `intensity` (`float`, default `1`), `color` (`color`, default `#7fd4ff`), `show` (`switch`, default `False`), `style` (`choice`, default `1`)

### `absent.halftone` (Halftone Dots)
Engine: `sksl` | aliases: `Halftone`
Printed dots that grow where the picture is dark.
Params: `cell` (`float`, default `10`), `angle` (`angle`, default `45`), `style` (`choice`, default `0`), `colored` (`switch`, default `True`), `ink` (`color`, default `#103152`), `paper` (`color`, default `#fcecda`), `strength` (`float`, default `0.5`), `phase` (`float`, default `0.5`), `edgeStyle` (`choice`, default `0`)

### `absent.halftonelines` (Halftone Lines)
Engine: `sksl`
Redraws the layer as printed lines that get thicker in dark areas and thinner in light ones.
Params: `amount` (`float`, default `100`), `strength` (`float`, default `0.5`), `angle` (`angle`, default `45`), `phase` (`float`, default `0`), `color1` (`color`, default `#113355`), `color2` (`color`, default `#ffeedd`), `style` (`choice`, default `0`), `edgeStyle` (`choice`, default `0`)

### `absent.innerglow` (Inner Glow)
Engine: `sksl`
Adds a glow along the inside edges of the opaque parts of the layer.
Params: `blur` (`float`, default `30`), `intensity` (`float`, default `1`), `color` (`color`, default `#ffffff`), `blend` (`choice`, default `0`), `opacity` (`float`, default `1`), `corners` (`choice`, default `0`), `style` (`choice`, default `0`)

### `absent.lightsweep` (Light Sweep)
Engine: `sksl`
Sweeps a soft band of light across the layer.
Params: `angle` (`angle`, default `25`), `width` (`float`, default `120`), `softness` (`float`, default `90`), `intensity` (`float`, default `1`), `speed` (`float`, default `1`), `position` (`float`, default `0`)

### `absent.outline` (Outline)
Engine: `native`
Draws a solid outline of Color around the outside of the layer's shape, Width pixels wide.
Params: `radius` (`float`, default `5`), `color` (`color`, default `#000000`), `style` (`choice`, default `0`), `rawRadius` (`float`, default `-1`)

### `absent.pixeltiles` (Pixel Tiles)
Engine: `sksl`
Rebuilds the layer from a grid of small pixel-pattern tiles. Each tile picks how much of its pattern to draw from the brightness under it, like a mix of ASCII art and mosaic. Chaos breaks the grid up with random tiles.
Params: `pattern` (`choice`, default `3`), `tone` (`choice`, default `0`), `tile` (`float`, default `16`), `detail` (`float`, default `8`), `levels` (`float`, default `8`), `brightness` (`float`, default `0`), `contrast` (`float`, default `1`), `foreground` (`color`, default `#ffffff`), `background` (`color`, default `#000000`), `original` (`switch`, default `False`), `transparent` (`switch`, default `False`), `offset` (`point`, default `[0, 0]`), `chaos` (`switch`, default `False`), `chaosAmount` (`float`, default `0.25`), `seed` (`float`, default `1`), `chaosSpeed` (`float`, default `0`), `randomPattern` (`switch`, default `True`), `flip` (`switch`, default `True`), `scramble` (`switch`, default `False`), `alpha` (`float`, default `1`)

### `absent.roughenedges` (Roughen Edges)
Engine: `sksl`
Eats into the edges of the opaque parts with noise, for a torn, worn or burnt outline.
Params: `strength` (`float`, default `0.2`), `evolution` (`float`, default `0`), `detail` (`float`, default `1`), `seed` (`float`, default `0`), `octaves` (`float`, default `6`), `blur` (`float`, default `12`), `inside` (`float`, default `1`)

### `absent.smoothbevel` (Smooth Bevel)
Engine: `sksl`
Gives the opaque parts of the layer a smooth, rounded bevel lit from one side.
Params: `blur` (`float`, default `44`), `angle` (`angle`, default `135`), `depth` (`float`, default `1`), `intensity` (`float`, default `0.6`), `highlight` (`color`, default `#ffffff`), `shadow` (`color`, default `#000000`), `angle_d` (`angle`, default `45`), `angle_s` (`angle`, default `45`), `color_d` (`color`, default `#ffffff`), `color_s` (`color`, default `#ffffff`), `intensity_d` (`float`, default `0.5`), `intensity_s` (`float`, default `1`), `elevation_d` (`float`, default `0`), `elevation_s` (`float`, default `2.2`), `spec` (`float`, default `35`), `style` (`choice`, default `1`)

### `absent.smoothedges` (Smooth Edges)
Engine: `sksl`
Rounds and smooths the edges of the opaque parts of the layer without changing the colors inside. Mask To Layer only lets the edges move inward.
Params: `blur` (`float`, default `12`), `mask` (`switch`, default `False`)

### `absent.strokecolor` (Stroke Color)
Engine: `native`
Paints the layer's strokes in one color: the outline of a shape or text, and every pen and brush stroke of a drawing.
Params: `color` (`color`, default `#ff2d1ef6`)

### `absent.stroketaper` (Stroke Taper)
Engine: `native`
Thins strokes to a point: the pen and brush strokes of a freehand drawing, and the Stroke of lines and shapes (Frame & Shadow > Stroke). From nothing up to Start, and from End down to nothing. Squeeze makes the taper sharper.
Params: `start` (`float`, default `0`), `end` (`float`, default `1`), `squeeze` (`float`, default `0`), `style` (`choice`, default `0`)

## Category: `key` (13)

### `absent.advancedchromakey` (Advanced Chroma Key)
Engine: `sksl`
Removes up to four colors at once. Each color can be removed (Exclude) or protected from the other keys (Include), with its own Threshold, Feather and Luma Sensitivity. Show Mask shows what is kept in red.
Params: `c1active` (`switch`, default `True`), `c1mode` (`choice`, default `0`), `c1color` (`color`, default `#ff00ff00`), `c1threshold` (`float`, default `0.1`), `c1feather` (`float`, default `0.05`), `c1luma` (`float`, default `0.25`), `c2active` (`switch`, default `True`), `c2mode` (`choice`, default `0`), `c2color` (`color`, default `#ff00ff00`), `c2threshold` (`float`, default `0.1`), `c2feather` (`float`, default `0.05`), `c2luma` (`float`, default `0.25`), `c3active` (`switch`, default `False`), `c3mode` (`choice`, default `0`), `c3color` (`color`, default `#ff00ff00`), `c3threshold` (`float`, default `0.1`), `c3feather` (`float`, default `0.05`), `c3luma` (`float`, default `0.25`), `c4active` (`switch`, default `False`), `c4mode` (`choice`, default `0`), `c4color` (`color`, default `#ff00ff00`), `c4threshold` (`float`, default `0.1`), `c4feather` (`float`, default `0.05`), `c4luma` (`float`, default `0.25`), `showMask` (`switch`, default `False`)

### `absent.chromakey` (Chroma Key)
Engine: `sksl`
Removes one color, such as a green screen.
Params: `key` (`color`, default `#ff00ff00`), `tolerance` (`float`, default `0.25`), `softness` (`float`, default `0.1`), `defringe` (`switch`, default `False`), `invert` (`switch`, default `False`), `luma` (`float`, default `0.25`), `style` (`choice`, default `0`), `neutralLuma` (`float`, default `1`)

### `absent.crop` (Crop)
Engine: `sksl`
Cuts the edges off the layer: Left, Top, Right and Bottom say how much of the layer's own width or height goes on each side, Roundness rounds the corners and Feather softens the edges. The layer stays where it is.
Params: `left` (`float`, default `0`), `top` (`float`, default `0`), `right` (`float`, default `0`), `bottom` (`float`, default `0`), `radius` (`float`, default `0`), `feather` (`float`, default `0`)

### `absent.differencematte` (Difference Matte)
Engine: `sksl`
Hides the parts of the layer that look like the layers behind it, so only what differs stays. Threshold sets how different a spot must be to stay and Feather softens the edge.
Params: `threshold` (`float`, default `0.1`), `feather` (`float`, default `0.05`)

### `absent.fringeclean` (Matte Fringe)
Engine: `sksl`
Drains the color from the pixels along the edge of the layer's matte, so colored halos left by a key fade to grey, while up to three protected colors stay as they are.
Params: `blur` (`float`, default `20`), `feather` (`float`, default `0.5`), `color1` (`color`, default `#ff3366cc`), `threshold1` (`float`, default `0`), `color2` (`color`, default `#ff3366cc`), `threshold2` (`float`, default `0`), `color3` (`color`, default `#ff3366cc`), `threshold3` (`float`, default `0`), `style` (`choice`, default `0`)

### `absent.lumakey` (Luma Key)
Engine: `sksl`
Removes the dark parts of the layer (or the light ones).
Params: `threshold` (`float`, default `0.3`), `softness` (`float`, default `0.1`), `invert` (`switch`, default `False`), `high` (`float`, default `1`), `style` (`choice`, default `0`), `weighting` (`choice`, default `0`)

### `absent.lumastamp` (Luma Stamper)
Engine: `sksl`
Turns the layer into a flat color whose opacity follows how bright each pixel is, like a stamp or stencil.
Params: `color` (`color`, default `#ffff5566`), `low` (`float`, default `0.1`), `high` (`float`, default `0.6`), `gamma` (`float`, default `1`), `invert` (`switch`, default `False`), `compositing` (`choice`, default `0`)

### `absent.mattechoker` (Matte Choker)
Engine: `sksl`
Shrinks the opaque parts of the layer by eating into their edges.
Params: `blur` (`float`, default `10`), `amount` (`float`, default `0.75`), `softness` (`float`, default `0.1`), `invert` (`switch`, default `False`), `method` (`choice`, default `0`)

### `absent.radialwipe` (Radial Wipe)
Engine: `sksl`
Hides a wedge of the layer swept round Center from Start Angle, like a clock hand. Progress is the angle swept, Count repeats the wedge round the circle and Both sweeps both ways. Animate Progress for a transition. Wedges Exact keeps a fractional Count, so the last wedge is narrower, and Feather softens both sides of each wedge.
Params: `progress` (`angle`, default `45`), `start` (`angle`, default `0`), `center` (`point`, default `[0.5, 0.5]`), `feather` (`float`, default `0`), `direction` (`choice`, default `0`), `count` (`float`, default `1`), `wedges` (`choice`, default `0`), `symmetricFeather` (`switch`, default `False`)

### `absent.solidmatte` (Solid Matte)
Engine: `sksl`
Puts a solid color behind the layer, filling its transparent parts. Punch Out shows only the color with the layer's shape cut out of it, and Screen Space fills the whole screen instead of the layer's box.
Params: `color` (`color`, default `#2d1ef6`), `alpha` (`float`, default `1`), `punch` (`switch`, default `False`), `screenSpace` (`switch`, default `False`)

### `absent.spillclean` (Key Spill Cleaner)
Engine: `sksl`
Removes the green or blue glow a keyed background leaves near the edges of the layer, keeping the brightness of the pixels.
Params: `strength` (`float`, default `0.5`), `blur` (`float`, default `50`), `channel` (`choice`, default `0`)

### `absent.vignette` (Vignette)
Engine: `sksl`
Darkens the layer toward its edges outside a rounded shape: Size sets the shape, Roundness how round it is, Feather how soft its edge is, Strength how dark it gets and Tint how much it takes on Color. Punch Out makes the edges transparent instead.
Params: `extent` (`float`, default `0.95`), `rounding` (`float`, default `1.5`), `feather` (`float`, default `0.5`), `strength` (`float`, default `0.8`), `tint` (`float`, default `0.2`), `color` (`color`, default `#000000`), `punch` (`switch`, default `False`), `style` (`choice`, default `0`)

### `absent.wipe` (Wipe)
Engine: `sksl`
Hides the layer from two opposite sides. Animate Start or End for a wipe transition.
Params: `start` (`float`, default `0`), `end` (`float`, default `1`), `angle` (`angle`, default `0`), `softness` (`float`, default `0`), `feather` (`float`, default `0`), `style` (`choice`, default `1`)

## Category: `move` (18)

### `absent.autoshake` (Auto-Shake)
Engine: `native`
Moves the layer randomly over time within the set limits.
Params: `magnitude` (`float`, default `50`), `frequency` (`float`, default `2`), `evolution` (`float`, default `0`), `seed` (`float`, default `0`), `angle` (`angle`, default `45`), `slack` (`float`, default `0.25`), `zshake` (`float`, default `0`), `pattern` (`choice`, default `1`), `style` (`choice`, default `0`)

### `absent.beatrotate` (Beat Rotate)
Engine: `sksl`
Tilts the layer on every beat, left and right in turn, and swings back. Select your music clip, open its menu and tap Mark Beats first; without beat marks it follows the BPM setting.
Params: `strength` (`angle`, default `6`), `alternate` (`switch`, default `True`), `cover` (`switch`, default `True`), `decay` (`float`, default `0.4`), `beats` (`choice`, default `0`), `offset` (`float`, default `0`), `bpm` (`float`, default `120`)

### `absent.beatshake` (Beat Shake)
Engine: `sksl`
Shakes the layer on every beat, in a new direction each time, and settles before the next one. Select your music clip, open its menu and tap Mark Beats first; without beat marks it follows the BPM setting.
Params: `strength` (`float`, default `0.04`), `frequency` (`float`, default `14`), `decay` (`float`, default `0.4`), `beats` (`choice`, default `0`), `offset` (`float`, default `0`), `bpm` (`float`, default `120`)

### `absent.beatzoom` (Beat Zoom)
Engine: `sksl`
Zooms in on every beat and eases back out. Select your music clip, open its menu and tap Mark Beats first; without beat marks it follows the BPM setting.
Params: `strength` (`float`, default `0.15`), `decay` (`float`, default `0.4`), `beats` (`choice`, default `0`), `offset` (`float`, default `0`), `bpm` (`float`, default `120`)

### `absent.facetrack` (Face Tracking)
Engine: `native` | aliases: `Face Motion`
Face motion for video layers: the video moves and zooms so the face you pick stays in the same spot of the frame. Tap Pick Face, then tap a face on the preview. The face is followed through the clip once and the result is kept, so the preview and the export use it right away. Zoom sets how big the face is kept (100% is its size when you picked it), Position is where in the frame it stays, and Smoothing makes the movement steadier.
Params: `zoom` (`float`, default `1`), `position` (`point`, default `[0.5, 0.5]`), `smoothing` (`float`, default `0.3`)

### `absent.movealongpath` (Move Along Path)
Engine: `native`
Places the layer partway along the outline of the layer just beneath it.
Params: `progress` (`float`, default `0`), `orientation` (`angle`, default `0`), `rotate` (`switch`, default `True`), `inset` (`float`, default `0`), `offset` (`point`, default `[0, 0]`), `legacyCoordinates` (`switch`, default `False`), `style` (`choice`, default `1`)

### `absent.objecttrack` (Object Tracking)
Engine: `native` | aliases: `Object Motion`
Object motion for video layers: the video moves and zooms so the object you pick stays in the same spot of the frame. It works on people, animals, cars, logos and cartoon or anime characters. Tap Pick Object, then drag a box around the object on the preview. The object is followed through the clip once and the result is kept, so the preview and the export use it right away. Zoom sets how big the object is kept (100% is its size when you picked it), Position is where in the frame it stays, and Smoothing makes the movement steadier.
Params: `zoom` (`float`, default `1`), `position` (`point`, default `[0.5, 0.5]`), `smoothing` (`float`, default `0.3`)

### `absent.offset` (Offset)
Engine: `sksl`
Shifts the layer's picture, wrapping it round at the edges of the layer's box.
Params: `offset` (`point`, default `[0, 0]`), `seamFeather` (`float`, default `0`), `mask` (`switch`, default `False`), `style` (`choice`, default `1`)

### `absent.oscillate` (Oscillate)
Engine: `native`
Moves the layer back and forth along an angle, in depth or round in an orbit.
Params: `direction` (`choice`, default `0`), `angle` (`angle`, default `45`), `frequency` (`float`, default `2`), `magnitude` (`float`, default `25`), `wave` (`choice`, default `0`), `phase` (`float`, default `0`)

### `absent.pulsesize` (Pulse Size)
Engine: `native`
Grows and shrinks the layer over and over, on a sine or triangle wave.
Params: `frequency` (`float`, default `2`), `shrink` (`float`, default `0.9`), `grow` (`float`, default `1.1`), `phase` (`float`, default `0`), `wave` (`choice`, default `0`), `style` (`choice`, default `0`)

### `absent.randomdisplace` (Random Displacement)
Engine: `native`
Automatically moves the layer smoothly but randomly over time. Seed picks a different movement, Speed sets how fast it wanders and Evolution shifts the pattern.
Params: `magnitude` (`float`, default `50`), `evolution` (`float`, default `0`), `seed` (`float`, default `0`), `scatter` (`float`, default `0.5`), `speed` (`float`, default `1`), `style` (`choice`, default `1`)

### `absent.randomjitter` (Random Jitter)
Engine: `native`
Makes the layer jump back and forth at random along an angle.
Params: `angle` (`angle`, default `45`), `frequency` (`float`, default `30`), `magnitude` (`float`, default `25`), `seed` (`float`, default `0`), `slack` (`float`, default `0`), `zjitter` (`float`, default `0`)

### `absent.rastertransform` (Raster Transform)
Engine: `sksl`
Scales, turns and moves the finished picture of the layer, after the effects above it, so their result can be transformed too. Fill keeps some of the original underneath and Mask To Layer keeps the result inside the original shape.
Params: `scale` (`float`, default `1`), `angle` (`angle`, default `0`), `offset` (`point`, default `[0, 0]`), `mask` (`switch`, default `False`), `alpha` (`float`, default `1`), `fill` (`float`, default `0`), `sampling` (`choice`, default `1`), `style` (`choice`, default `0`)

### `absent.scaleassist` (Scale Assist)
Engine: `native`
Adds extra scale on top of the layer's own size along X, Y, both, or X with Y the other way. Layers parented to it follow the new size.
Params: `axis` (`choice`, default `3`), `scale` (`float`, default `1`), `damp` (`float`, default `1`)

### `absent.spin` (Spin)
Engine: `native`
Turns the layer round and round at a steady speed; below zero it turns the other way.
Params: `rpm` (`float`, default `60`), `style` (`choice`, default `0`)

### `absent.stabilizer` (Stabilizer)
Engine: `native`
Steadies a shaky video layer. Pick Low, Medium or High and the clip's camera movement is measured once and kept with the project; the picture is then moved and turned against the shake, with just enough zoom to hide the edges. Higher levels keep the picture steadier.
Params: `stabilization` (`choice`, default `0`)

### `absent.stretchaxis` (Stretch Axis)
Engine: `sksl`
Stretches the layer in any direction.
Params: `scale` (`float`, default `1`), `angle` (`angle`, default `0`), `mask` (`switch`, default `False`), `style` (`choice`, default `0`)

### `absent.swing` (Swing)
Engine: `native`
Turns the layer back and forth between two angles.
Params: `freq` (`float`, default `2`), `angle1` (`angle`, default `-30`), `angle2` (`angle`, default `30`), `phase` (`float`, default `0`), `wave` (`choice`, default `0`), `style` (`choice`, default `0`)

## Category: `opacity` (8)

### `absent.blink` (Blink)
Engine: `sksl`
Switches the layer on and off a number of times per second.
Params: `frequency` (`float`, default `2`), `style` (`choice`, default `0`)

### `absent.blockdissolve` (Block Dissolve)
Engine: `sksl`
Removes random grid-aligned blocks from the layer. Animate Strength to take away more and more blocks.
Params: `strength` (`float`, default `0.75`), `blockSize` (`float`, default `10`), `stretch` (`point`, default `[1, 1]`), `seed` (`float`, default `0`), `fade` (`float`, default `0`), `offset` (`point`, default `[0, 0]`)

### `absent.dissolve` (Dissolve)
Engine: `sksl`
Removes random pixels or blocks from the layer. Animate Strength for a dissolve transition; Seed chooses the pattern and Size sets the size of each speck.
Params: `progress` (`float`, default `0.75`), `seed` (`float`, default `0`), `grain` (`float`, default `1`)

### `absent.fade` (Fade In/Out)
Engine: `sksl`
Fades the layer in at its start and out again at its end, over the times you set.
Params: `fadeIn` (`float`, default `0.5`), `fadeOut` (`float`, default `0.5`), `style` (`choice`, default `1`)

### `absent.feather` (Feather)
Engine: `sksl`
Softens the alpha edges of the layer, fading them in from the outline. More Iterations make a smoother, deeper fade. Classic style: Inward fades into the existing outline; Blur Alpha also spreads the softened edge outside it.
Params: `strength` (`float`, default `0.15`), `iter` (`float`, default `3`), `mode` (`choice`, default `1`), `style` (`choice`, default `1`)

### `absent.flicker` (Flicker)
Engine: `sksl`
Flickers the opacity of the layer at random.
Params: `speed` (`float`, default `7`), `intensity` (`float`, default `0.75`), `seed` (`float`, default `0`), `style` (`choice`, default `0`), `wave` (`choice`, default `0`)

### `absent.pulseopacity` (Pulse Opacity)
Engine: `native`
Fades the layer out and in over and over, on a sine or triangle wave.
Params: `frequency` (`float`, default `2`), `strength` (`float`, default `1`), `phase` (`float`, default `0`), `wave` (`choice`, default `0`)

### `absent.vaporize` (Vaporize)
Engine: `sksl`
Erases the layer from top to bottom in discrete rows and turns the erased silhouette into drifting pixel specks or scattering horizontal streaks that float beyond the layer bounds and fade out.
Params: `style` (`choice`, default `0`), `progress` (`float`, default `0.4`), `pixelSize` (`float`, default `2`), `speckSize` (`float`, default `2`), `linesPerStep` (`float`, default `4`), `driftAngle` (`angle`, default `-90`), `driftDistance` (`float`, default `40`), `speckLife` (`float`, default `0.4`), `density` (`float`, default `0.6`), `colorMode` (`choice`, default `0`), `dustColor` (`color`, default `#ffffff`), `edgeSoftness` (`float`, default `0.25`), `seed` (`float`, default `0`)

## Category: `other` (10)

### `absent.backdrop` (Copy Background)
Engine: `native`
Used to be called Adjustment Layer. Copies what is drawn beneath the layer so the effects after it change that copy. Mask To Layer limits the copy to the opaque parts of the layer. Mix brings the layer fill back. Effects Reach Outside lets later effects, such as Stretch, carry the copy past the layer's edges.
Params: `mix` (`float`, default `0`), `mask` (`switch`, default `True`), `spill` (`switch`, default `False`)

### `absent.channelremap` (Channel Remap (RGB))
Engine: `sksl`
Rebuilds each color channel from another channel of the layer, for false color or for moving luminance into alpha.
Params: `r` (`choice`, default `0`), `g` (`choice`, default `1`), `b` (`choice`, default `2`), `a` (`choice`, default `3`)

### `absent.channelremaphsv` (Channel Remap (HSV))
Engine: `sksl`
Rebuilds hue, saturation, value and alpha from other channels of the layer.
Params: `h` (`choice`, default `0`), `s` (`choice`, default `1`), `v` (`choice`, default `2`), `a` (`choice`, default `3`)

### `absent.collider2d` (2D Collider)
Engine: `native` | aliases: `Collider, Wall, Hitbox`
An invisible wall for a 2D Sprite Controller character. Add it to any layer, a null layer works well, and pick a square, triangle or circle with its own width and height; it also moves, turns and scales with the layer. While you steer a character with the joystick it cannot walk into the collider and slides along its edge. The outline shows only while the layer is selected or the controller is open, and the collider never changes how the layer looks or exports.
Params: `shape` (`choice`, default `0`), `width` (`float`, default `200`), `height` (`float`, default `200`)

### `absent.echo` (Echo Keyframes)
Engine: `native`
Draws copies of the layer as it was a moment ago, following its animation.
Params: `seconds` (`float`, default `0.5`), `count` (`float`, default `1`), `alpha` (`float`, default `1`), `mode` (`choice`, default `1`), `style` (`choice`, default `1`)

### `absent.fillbehind` (Fill Behind)
Engine: `sksl`
Fills the frame behind the layer with a blurred, zoomed copy of itself, the usual fix for a portrait video in a landscape project.
Params: `blur` (`float`, default `60`), `feather` (`float`, default `0.05`), `saturation` (`float`, default `0`), `brightness` (`float`, default `0`), `gamma` (`float`, default `1`), `fgAlpha` (`float`, default `1`), `bgAlpha` (`float`, default `1`), `tintColor` (`color`, default `#3d7eff`), `tint` (`float`, default `0`), `edgeColor` (`color`, default `#000000`), `edgeStrength` (`float`, default `0`), `scanStrength` (`float`, default `0`), `scanCount` (`float`, default `720`), `fgOffset` (`point`, default `[0, 0]`), `fgScale` (`float`, default `1`), `bgOffset` (`point`, default `[0, 0]`), `bgScale` (`float`, default `1`), `style` (`choice`, default `0`), `edgeStyle` (`choice`, default `0`)

### `absent.magnifybackground` (Magnify Background)
Engine: `sksl`
Makes the layer a magnifying glass: its shape shows the layers behind it enlarged around its center.
Params: `scale` (`float`, default `1`), `magnify` (`switch`, default `False`), `sampling` (`choice`, default `1`)

### `absent.parenthelper` (Parenting Helper)
Engine: `native`
Changes how a child layer follows its parent: scale and rotation can follow fully, stay locked or follow by a set amount. Auto Rotate turns the layer as it moves, like a rolling wheel.
Params: `scaleMode` (`choice`, default `0`), `rotateMode` (`choice`, default `0`), `scaleWeight` (`float`, default `1`), `rotateWeight` (`float`, default `1`), `autoRotate` (`choice`, default `0`), `radiusAdjust` (`float`, default `0`)

### `absent.spritecontroller` (2D Sprite Controller)
Engine: `native` | aliases: `Sprite Controller, Joystick, Game Character`
Turns a picture layer into a 2D game character. Tap Open Controller to give it sprites for standing still and for walking up, down, left and right, then press Record and steer it with the joystick (arrow keys or WASD on a computer, Shift to run). The character walks at its own speed in pixels per second and the path is kept as position keyframes, so it plays back and exports like any other movement. The right sprite plays on its own as it moves. Run and Sprint add faster speeds, and 2D Collider walls stop it.
Params: `walkSpeed` (`float`, default `300`), `run` (`switch`, default `False`), `runSpeed` (`float`, default `500`), `sprint` (`switch`, default `False`), `sprintSpeed` (`float`, default `750`), `directions` (`choice`, default `0`), `stopped` (`choice`, default `0`), `hitSize` (`float`, default `0.8`), `moveFrom` (`float`, default `20`), `pixelArt` (`switch`, default `True`)

### `absent.timequant` (Time Quantization)
Engine: `native` | aliases: `Frame Rate`
Makes this layer move at a lower frame rate, like choppy or stop-motion footage.
Params: `fps` (`float`, default `5`), `style` (`choice`, default `1`)

## Category: `procedural` (28)

### `absent.blocknoise` (Block Noise)
Engine: `sksl`
Flickers random blocks of noise over the layer. Multiply modulates the existing colors; Add adds noise to them. Freeze holds the pattern still.
Params: `blockSize` (`float`, default `20`), `stretch` (`point`, default `[1, 1]`), `strength` (`float`, default `0.25`), `mono` (`switch`, default `False`), `freeze` (`switch`, default `False`), `extremes` (`switch`, default `False`), `offset` (`point`, default `[0, 0]`), `overshoot` (`float`, default `2`), `seed` (`float`, default `0`), `blending` (`choice`, default `1`)

### `absent.checker` (Checker)
Engine: `sksl`
Draws a checkerboard over the opaque parts of the layer, or punches the checkers out of it.
Params: `offset` (`point`, default `[0, 0]`), `cells` (`float`, default `10`), `stretch` (`point`, default `[1, 1]`), `color` (`color`, default `#2d1ef6`), `punch` (`switch`, default `False`), `angle` (`angle`, default `0`), `screenSpace` (`switch`, default `False`)

### `absent.clouds` (Clouds)
Engine: `sksl`
Covers the opaque parts of the layer with a soft cloud pattern, also handy as a noise source.
Params: `parallax` (`point`, default `[0, 0]`), `offset` (`point`, default `[0, 0]`), `scale` (`float`, default `1`), `stretch` (`point`, default `[1, 1]`), `intensity` (`float`, default `0.5`), `seed` (`float`, default `0`), `color1` (`color`, default `#000000`), `color2` (`color`, default `#ffffff`), `octaves` (`float`, default `6`), `contrast` (`float`, default `2.6`), `gain` (`float`, default `0.5`), `legacy` (`switch`, default `False`)

### `absent.contourstrips` (Contour Strips)
Engine: `sksl`
Draws stacked paper strips whose height follows the layer's brightness or opacity, like a ridge-line landscape.
Params: `count` (`float`, default `10`), `height` (`float`, default `1`), `angle` (`angle`, default `0`), `thickness` (`float`, default `0.005`), `phase` (`float`, default `0`), `invert` (`switch`, default `False`), `edgeColor` (`color`, default `#223355`), `color1` (`color`, default `#ff9933`), `color2` (`color`, default `#aa3399`), `light` (`color`, default `#ffffff`), `lightAngle` (`angle`, default `0`), `map` (`choice`, default `1`), `mask` (`switch`, default `True`), `style` (`choice`, default `0`), `alight` (`choice`, default `0`)

### `absent.dots` (Dots)
Engine: `sksl`
Draws a random but even pattern of soft dots over the layer, or uses the layer only as a mask for the dots.
Params: `zoom` (`float`, default `1`), `phase` (`float`, default `0`), `dotRadius` (`float`, default `0.2`), `feather` (`float`, default `0.1`), `color1` (`color`, default `#ffffff`), `color2` (`color`, default `#000000`), `density` (`float`, default `12`), `offset` (`point`, default `[0, 0]`), `fill` (`float`, default `1`), `alpha` (`float`, default `1`), `blend` (`choice`, default `0`), `seed` (`float`, default `0`), `slack` (`float`, default `1`)

### `absent.energybeam` (Energy Beam)
Engine: `sksl`
Draws a glowing beam of light with a bright core and a soft halo between two points, and can wiggle and grow along its length.
Params: `from` (`point`, default `[-150, 100]`), `to` (`point`, default `[150, -100]`), `color` (`color`, default `#ff4da6ff`), `haloColor` (`color`, default `#ff2b5cff`), `width` (`float`, default `6`), `glow` (`float`, default `1.2`), `halo` (`float`, default `0.5`), `haloWidth` (`float`, default `40`), `progress` (`float`, default `1`), `span` (`float`, default `1`), `wiggle` (`float`, default `0.3`), `frequency` (`float`, default `6`), `evolution` (`float`, default `0`), `opacity` (`float`, default `1`), `dim` (`float`, default `0.4`), `blend` (`choice`, default `0`), `style` (`choice`, default `0`)

### `absent.filmgrain` (Film Grain)
Engine: `sksl`
Animated monochrome film grain with adjustable amount, grain size, and animation speed.
Params: `amount` (`float`, default `0.5`), `grainSize` (`float`, default `4.0`), `speed` (`float`, default `1.0`)

### `absent.fractalridges` (Fractal Ridges)
Engine: `sksl`
Fills the opaque parts of the layer with sharp, turbulent ridges of fractal noise.
Params: `offset` (`point`, default `[0, 0]`), `parallax` (`point`, default `[0, 0]`), `evolution` (`float`, default `0`), `scale` (`float`, default `1`), `stretch` (`point`, default `[1, 1]`), `intensity` (`float`, default `1`), `seed` (`float`, default `0`), `color1` (`color`, default `#000000`), `color2` (`color`, default `#ffffff`), `alpha` (`float`, default `1`), `octaves` (`float`, default `6`), `style` (`choice`, default `0`)

### `absent.grid` (Grid)
Engine: `sksl`
Draws grid lines over the opaque parts of the layer, or cuts them out of it.
Params: `offset` (`point`, default `[0, 0]`), `count` (`float`, default `10`), `spacing` (`float`, default `0.1`), `stretch` (`point`, default `[1, 1]`), `width` (`float`, default `0.1`), `color` (`color`, default `#ffffff`), `punch` (`switch`, default `False`), `angle` (`angle`, default `0`), `origin` (`choice`, default `0`), `smoothing` (`float`, default `0.05`), `style` (`choice`, default `0`)

### `absent.grunge` (Grunge)
Engine: `sksl`
Distresses the layer with grain, dirt blotches, burnt edges and a dusty color tint.
Params: `strength` (`float`, default `1`), `grain` (`float`, default `0.6`), `blotches` (`float`, default `0.6`), `scale` (`float`, default `60`), `burn` (`float`, default `0.6`), `color` (`color`, default `#ffa8683a`), `tint` (`float`, default `0.15`), `seed` (`float`, default `0`), `legacy` (`switch`, default `False`), `t1active` (`switch`, default `False`), `t1region` (`float`, default `3`), `t1grain` (`float`, default `1`), `t1scale` (`float`, default `1`), `t1angle` (`angle`, default `0`), `t1alpha` (`float`, default `1`), `t1color` (`color`, default `#ff000000`), `t1burn` (`float`, default `0`), `t1blendMode` (`float`, default `0`), `t2active` (`switch`, default `False`), `t2region` (`float`, default `3`), `t2grain` (`float`, default `1`), `t2scale` (`float`, default `1`), `t2angle` (`angle`, default `0`), `t2alpha` (`float`, default `1`), `t2color` (`color`, default `#ff000000`), `t2burn` (`float`, default `0`), `t2blendMode` (`float`, default `0`)

### `absent.hexgrid` (Hexagon Array)
Engine: `sksl`
Covers the layer with a lattice of hexagons filled with one to three colors, with soft edges and gaps between them.
Params: `offset` (`point`, default `[0, 0]`), `cell` (`float`, default `80`), `stretch` (`float`, default `1`), `angle` (`angle`, default `0`), `colors` (`choice`, default `2`), `color1` (`color`, default `#ffff3a6e`), `color2` (`color`, default `#ff35d0ff`), `color3` (`color`, default `#ffffd23f`), `opacity` (`float`, default `0.5`), `blend` (`choice`, default `0`), `gap` (`float`, default `0.1`), `feather` (`float`, default `0.1`), `alight` (`choice`, default `0`)

### `absent.iridescence` (Iridescence)
Engine: `sksl`
Covers the opaque parts of the layer with a flowing rainbow sheen, like oil on water or a soap bubble.
Params: `scale` (`float`, default `1`), `evolution` (`float`, default `0`), `shift` (`float`, default `0`), `saturation` (`float`, default `0.6`), `alpha` (`float`, default `0.8`), `blend` (`choice`, default `0`), `seed` (`float`, default `0`)

### `absent.lensflare` (Lens Flare)
Engine: `sksl` | aliases: `Light Flare`
A bright light with a star, a halo and rings of reflections, laid over the picture.
Params: `center` (`point`, default `[0.75, 0.25]`), `radius` (`float`, default `1`), `brightness` (`float`, default `3`), `shine` (`float`, default `-0.8`), `color` (`color`, default `#ff2d1ef6`), `points` (`float`, default `6`), `alpha` (`float`, default `1`), `blendMode` (`choice`, default `2`), `style` (`choice`, default `1`), `importProfile` (`switch`, default `False`)

### `absent.lightning` (Lightning)
Engine: `sksl`
Draws a forked bolt of lightning between two points on the layer.
Params: `from` (`point`, default `[0.5, 0.05]`), `to` (`point`, default `[0.5, 0.95]`), `width` (`float`, default `4`), `jag` (`float`, default `0.15`), `evolution` (`float`, default `0`), `glow` (`float`, default `1`), `color` (`color`, default `#80a0ff`), `seed` (`float`, default `0`)

### `absent.noise` (Noise)
Engine: `sksl`
Covers the layer with fine grain, one grain per pixel, that changes every frame. Monochrome makes the grain grey, Extremes makes every grain fully light or dark, and Freeze holds the pattern still.
Params: `amount` (`float`, default `0.25`), `mono` (`switch`, default `False`), `freeze` (`switch`, default `False`), `extremes` (`switch`, default `False`), `offset` (`point`, default `[0, 0]`), `overshoot` (`float`, default `2`)

### `absent.ominodiffusion` (Omino Diffusion+)
Engine: `sksl`
Redraws the layer in a small palette and drags the rounding error along a direction, for a glitchy dithered look that comes alive in motion.
Params: `angle` (`angle`, default `0`), `strength` (`float`, default `1`), `steps` (`float`, default `35`), `weight` (`float`, default `0.75`), `falloff` (`float`, default `0`), `palette` (`choice`, default `2`), `alpha` (`float`, default `1`), `blend` (`choice`, default `0`), `color1` (`color`, default `#000000`), `color2` (`color`, default `#5555ff`), `color3` (`color`, default `#55ff55`), `color4` (`color`, default `#55ffff`), `color5` (`color`, default `#ff5555`), `color6` (`color`, default `#ff55ff`)

### `absent.particles` (Particles)
Engine: `native`
Sends particles flying out of the layer: snow, sparks, confetti, bubbles, dust, hearts, stars, petals or small copies of the layer itself, moved by gravity, wind and swirl. Start from a preset, then change the emitter, the amount and the forces. On Beats sends a burst on every beat: select your music, open its menu and tap Mark Beats first.
Params: `kind` (`choice`, default `0`), `emitter` (`choice`, default `1`), `emission` (`choice`, default `0`), `rate` (`float`, default `40`), `count` (`float`, default `100`), `start` (`float`, default `0`), `every` (`float`, default `0`), `beats` (`choice`, default `0`), `bpm` (`float`, default `120`), `lifetime` (`float`, default `10`), `speed` (`float`, default `30`), `direction` (`angle`, default `90`), `spread` (`angle`, default `40`), `gravity` (`float`, default `300`), `wind` (`float`, default `0`), `swirl` (`float`, default `18`), `size` (`float`, default `1`), `color` (`color`, default `#ffffff`), `color2` (`color`, default `#8fd3ff`), `tint` (`float`, default `0`), `layer` (`choice`, default `0`), `depth` (`switch`, default `False`), `zSpeed` (`float`, default `0`), `zSpread` (`float`, default `0`), `perspective` (`float`, default `1`), `more` (`switch`, default `False`), `emitterSize` (`float`, default `1`), `position` (`point`, default `[0, 0]`), `prewarm` (`switch`, default `True`), `lifeVariation` (`float`, default `0.2`), `speedVariation` (`float`, default `0.5`), `drag` (`float`, default `1.2`), `swirlSpeed` (`float`, default `0.25`), `sizeVariation` (`float`, default `0.6`), `endSize` (`float`, default `1`), `orientation` (`choice`, default `0`), `randomRotation` (`float`, default `1`), `spin` (`float`, default `0`), `spinVariation` (`float`, default `0.5`), `fadeIn` (`float`, default `0.05`), `fadeOut` (`float`, default `0.15`), `twinkle` (`float`, default `0`), `colorMode` (`choice`, default `0`), `colorVariation` (`float`, default `0`), `blend` (`choice`, default `0`), `seed` (`float`, default `0`)

### `absent.radialrays` (Radial Rays)
Engine: `sksl`
Paints solid sunburst rays from a point over the opaque parts of the layer.
Params: `center` (`point`, default `[0.5, 0.5]`), `count` (`float`, default `5`), `width` (`float`, default `0.5`), `angle` (`angle`, default `0`), `color` (`color`, default `#2d1ef6`), `alpha` (`float`, default `1`), `alight` (`choice`, default `0`)

### `absent.ribbon` (Ribbon)
Engine: `sksl`
Draws a twisting ribbon of changing width across the opaque parts of the layer; animate Phase to make it flow, or punch it out of the layer.
Params: `amplitude` (`float`, default `0.2`), `waves` (`float`, default `3`), `width` (`float`, default `0.2`), `phase` (`float`, default `0`), `shift` (`float`, default `0`), `color` (`color`, default `#2d1ef6`), `punch` (`switch`, default `False`), `soften` (`float`, default `0.01`), `tint` (`color`, default `#88ccff`), `tintAmount` (`float`, default `0`), `tilt` (`angle`, default `0`), `legacy` (`switch`, default `False`)

### `absent.scanlines` (Scanlines)
Engine: `sksl`
Adds horizontal scanlines for a CRT monitor effect with optional vertical rolling.
Params: `spacing` (`float`, default `6.0`), `darkness` (`float`, default `0.4`), `roll_speed` (`float`, default `0.3`)

### `absent.simplestarfield` (Simple Starfield)
Engine: `sksl`
Scatters small stars in layers of depth over the opaque parts of the layer. Position moves the field with parallax, Depth flies through it, Scale zooms it, Size and Feather shape each star and Amount sets how many there are.
Params: `position` (`point`, default `[0, 0]`), `depth` (`float`, default `0`), `scale` (`float`, default `1`), `starSize` (`float`, default `0.5`), `feather` (`float`, default `0`), `color` (`color`, default `#ffffff`), `alpha` (`float`, default `1`), `amount` (`float`, default `25`), `brightness` (`float`, default `1`), `blend` (`choice`, default `2`), `style` (`choice`, default `0`)

### `absent.star` (Star)
Engine: `sksl`
Draws one glowing star on the layer.
Params: `position` (`point`, default `[0.5, 0.5]`), `radius` (`float`, default `0.3`), `brightness` (`float`, default `3`), `shine` (`float`, default `-0.1`), `color` (`color`, default `#2d1ef6`), `points` (`float`, default `5`), `alpha` (`float`, default `1`), `blend` (`choice`, default `2`), `edgeStyle` (`choice`, default `0`)

### `absent.starfield` (Starfield)
Engine: `sksl`
Fills the opaque parts of the layer with a deep field of stars. Offset moves through the field, with nearby stars moving farther than distant stars.
Params: `offset` (`point`, default `[0, 0]`), `scale` (`float`, default `0.3`), `brightness` (`float`, default `0.015`), `darkMatter` (`float`, default `0.3`)

### `absent.static` (Static)
Engine: `sksl`
Flickering gray noise, like a television with no signal.
Params: `amount` (`float`, default `0.4`), `grain` (`float`, default `2`)

### `absent.stripes` (Stripes)
Engine: `sksl`
Draws a pattern of stripes over the opaque parts of the layer, or punches the stripes out of it.
Params: `count` (`float`, default `10`), `width` (`float`, default `0.5`), `angle` (`angle`, default `45`), `phase` (`float`, default `0`), `color` (`color`, default `#2d1ef6`), `punch` (`switch`, default `False`), `smoothing` (`float`, default `0.01`), `screenSpace` (`switch`, default `False`), `style` (`choice`, default `1`)

### `absent.turbulence` (Turbulence)
Engine: `sksl`
Fills the opaque parts of the layer with smooth fractal noise, for clouds, smoke or a brightness map.
Params: `parallax` (`point`, default `[0, 0]`), `offset` (`point`, default `[0, 0]`), `evolution` (`float`, default `0`), `scale` (`float`, default `1`), `stretch` (`point`, default `[1, 1]`), `intensity` (`float`, default `1`), `seed` (`float`, default `0`), `color1` (`color`, default `#000000`), `color2` (`color`, default `#ffffff`), `alpha` (`float`, default `1`), `blend` (`choice`, default `0`), `bias` (`float`, default `0`), `octaves` (`float`, default `6`), `style` (`choice`, default `1`), `alight` (`choice`, default `0`)

### `absent.volumetricclouds` (Volumetric Clouds)
Engine: `native`
Renders 3D raymarched volumetric clouds with directional sunlight, sky scattering, wind motion and adjustable quality and resolution for smooth real-time playback.
Params: `coverage` (`float`, default `0.55`), `density` (`float`, default `1.2`), `height` (`float`, default `1.2`), `thickness` (`float`, default `1.6`), `scale` (`float`, default `1`), `wind` (`point`, default `[0.25, 0.08]`), `evolution` (`float`, default `0`), `camera` (`point`, default `[0, 0]`), `cameraZ` (`float`, default `0`), `cameraTilt` (`angle`, default `30`), `cameraYaw` (`angle`, default `0`), `sunAngle` (`angle`, default `30`), `sunElevation` (`angle`, default `28`), `sunColor` (`color`, default `#fff3d6`), `lightColor` (`color`, default `#ffffff`), `shadowColor` (`color`, default `#556b8c`), `skyTop` (`color`, default `#2457a6`), `skyHorizon` (`color`, default `#a8cdf0`), `sky` (`switch`, default `True`), `seed` (`float`, default `0`), `quality` (`choice`, default `1`), `resolution` (`choice`, default `1`)

### `absent.voronoicells` (Voronoi Cells)
Engine: `sksl`
Fills the opaque parts of the layer with a pattern of cells around randomly placed points.
Params: `cellScale` (`float`, default `1`), `phase` (`float`, default `0`), `lineWidth` (`float`, default `0`), `color1` (`color`, default `#ffffff`), `color2` (`color`, default `#000000`), `lineColor` (`color`, default `#0000ff`), `seed` (`float`, default `0`)

## Category: `repeat` (9)

### `absent.gridrepeat` (Grid Repeat)
Engine: `native`
Dynamically generates multiple copies of the layer, arranged in a grid.
Params: `count` (`float`, default `5`), `position` (`point`, default `[500, 500]`), `stagger` (`float`, default `0`), `rangePosition` (`point`, default `[0, 0]`), `rangeScale` (`float`, default `1`), `rangeRotation` (`angle`, default `0`), `rangeOpacity` (`float`, default `1`), `fillColor` (`color`, default `#2d1ef6`), `fillAmount` (`float`, default `0`), `rangeStart` (`float`, default `0`), `rangeEnd` (`float`, default `1`), `rangeOffset` (`float`, default `0`), `easing` (`choice`, default `0`), `randomOrder` (`switch`, default `False`), `seed` (`float`, default `0`), `copyDelay` (`float`, default `0`), `randomPosition` (`point`, default `[0, 0]`), `randomRotation` (`angle`, default `0`), `randomScale` (`float`, default `0`), `randomOpacity` (`float`, default `0`), `style` (`choice`, default `1`), `alight` (`choice`, default `0`)

### `absent.linearrepeat` (Linear Repeat)
Engine: `native`
Dynamically generates multiple copies of the layer, arranged along a line.
Params: `count` (`float`, default `5`), `position` (`point`, default `[500, 0]`), `rangePosition` (`point`, default `[0, 0]`), `rangeScale` (`float`, default `1`), `rangeRotation` (`angle`, default `0`), `rangeOpacity` (`float`, default `1`), `fillColor` (`color`, default `#2d1ef6`), `fillAmount` (`float`, default `0`), `rangeStart` (`float`, default `0`), `rangeEnd` (`float`, default `1`), `rangeOffset` (`float`, default `0`), `easing` (`choice`, default `0`), `randomOrder` (`switch`, default `False`), `seed` (`float`, default `0`), `copyDelay` (`float`, default `0`), `randomPosition` (`point`, default `[0, 0]`), `randomRotation` (`angle`, default `0`), `randomScale` (`float`, default `0`), `randomOpacity` (`float`, default `0`), `style` (`choice`, default `1`), `alight` (`choice`, default `0`)

### `absent.radialrepeat` (Radial Repeat)
Engine: `native`
Dynamically generates multiple copies of the layer, arranged in a circular pattern.
Params: `count` (`float`, default `8`), `radius` (`float`, default `300`), `orientation` (`angle`, default `0`), `angle` (`angle`, default `0`), `sweep` (`angle`, default `360`), `scale` (`float`, default `1`), `rangePosition` (`point`, default `[0, 0]`), `rangeScale` (`float`, default `1`), `rangeRotation` (`angle`, default `0`), `rangeOpacity` (`float`, default `1`), `fillColor` (`color`, default `#2d1ef6`), `fillAmount` (`float`, default `0`), `rangeStart` (`float`, default `0`), `rangeEnd` (`float`, default `1`), `rangeOffset` (`float`, default `0`), `easing` (`choice`, default `0`), `randomOrder` (`switch`, default `False`), `seed` (`float`, default `0`), `copyDelay` (`float`, default `0`), `randomPosition` (`point`, default `[0, 0]`), `randomRotation` (`angle`, default `0`), `randomScale` (`float`, default `0`), `randomOpacity` (`float`, default `0`), `style` (`choice`, default `1`), `alight` (`choice`, default `0`)

### `absent.repeat` (Repeat)
Engine: `native`
Dynamically generates multiple copies of the layer.
Params: `count` (`float`, default `10`), `time` (`float`, default `0`), `offset` (`point`, default `[0, 0]`), `angle` (`angle`, default `0`), `scale` (`float`, default `1`), `alpha` (`float`, default `1`), `style` (`choice`, default `1`)

### `absent.repeatalongpath` (Repeat Along Path)
Engine: `native`
Dynamically generates multiple copies of the layer along the outline path of the layer immediately beneath.
Params: `count` (`float`, default `25`), `start` (`float`, default `0`), `end` (`float`, default `1`), `phase` (`float`, default `0`), `tangent` (`switch`, default `False`), `rangePosition` (`point`, default `[0, 0]`), `rangeScale` (`float`, default `1`), `rangeRotation` (`angle`, default `0`), `rangeOpacity` (`float`, default `1`), `fillColor` (`color`, default `#2d1ef6`), `fillAmount` (`float`, default `0`), `rangeStart` (`float`, default `0`), `rangeEnd` (`float`, default `1`), `rangeOffset` (`float`, default `0`), `easing` (`choice`, default `0`), `randomOrder` (`switch`, default `False`), `seed` (`float`, default `0`), `copyDelay` (`float`, default `0`), `randomPosition` (`point`, default `[0, 0]`), `randomRotation` (`angle`, default `0`), `randomScale` (`float`, default `0`), `randomOpacity` (`float`, default `0`), `style` (`choice`, default `1`)

### `absent.scatterfield` (Scatter Field)
Engine: `native`
Scatters copies of the layer within an infinite 3D field while hiding the original layer, and allows simulated motion within the field in three dimensions through keyframe animation.
Params: `position` (`point`, default `[0, 0]`), `z` (`float`, default `0`), `density` (`float`, default `0.3`), `evolution` (`float`, default `0`), `seed` (`float`, default `0`), `scale` (`float`, default `1`), `size` (`float`, default `0.5`), `angle` (`angle`, default `0`), `sizeVariance` (`float`, default `0.5`), `angleVariance` (`float`, default `0`), `amount` (`float`, default `15`), `fade` (`float`, default `1`), `alpha` (`float`, default `1`), `slack` (`float`, default `1`), `blending` (`choice`, default `0`), `coloring` (`choice`, default `0`), `color1` (`color`, default `#ff55aa`), `color2` (`color`, default `#55aaff`), `color3` (`color`, default `#ffaa55`), `lockLuminance` (`switch`, default `True`), `lockSaturation` (`switch`, default `False`), `interpolateHue` (`switch`, default `False`)

### `absent.scatterrepeat` (Scatter Repeat)
Engine: `native`
Makes copies of the layer and scatters them at random inside a circle around it. Evolution moves the copies around; Scatter Seed picks a different pattern.
Params: `count` (`float`, default `20`), `radius` (`float`, default `300`), `evolution` (`float`, default `0`), `scatterSeed` (`float`, default `0`), `rangePosition` (`point`, default `[0, 0]`), `rangeScale` (`float`, default `1`), `rangeRotation` (`angle`, default `0`), `rangeOpacity` (`float`, default `1`), `fillColor` (`color`, default `#2d1ef6`), `fillAmount` (`float`, default `0`), `rangeStart` (`float`, default `0`), `rangeEnd` (`float`, default `1`), `rangeOffset` (`float`, default `0`), `easing` (`choice`, default `0`), `randomOrder` (`switch`, default `False`), `seed` (`float`, default `0`), `copyDelay` (`float`, default `0`), `randomPosition` (`point`, default `[0, 0]`), `randomRotation` (`angle`, default `0`), `randomScale` (`float`, default `0`), `randomOpacity` (`float`, default `0`)

### `absent.tile` (Tile)
Engine: `sksl`
Repeats the picture in a grid.
Params: `scale` (`float`, default `0.5`), `offset` (`point`, default `[0, 0]`), `mirror` (`switch`, default `False`)

### `absent.videofeedback` (Video Feedback)
Engine: `native`
Draws the layer inside itself again and again, like a camera pointed at its own screen. With Frame by Frame on, each copy shows the layer from one frame earlier, so movement leaves trails that swirl into the tunnel.
Params: `copies` (`float`, default `24`), `zoom` (`float`, default `0.85`), `rotation` (`angle`, default `0`), `offset` (`point`, default `[0, 0]`), `center` (`point`, default `[0, 0]`), `useLayerTransform` (`switch`, default `True`), `fade` (`float`, default `0.9`), `hueShift` (`angle`, default `0`), `trails` (`switch`, default `True`), `delay` (`float`, default `0`), `blend` (`choice`, default `0`)

## Category: `text` (10)

### `absent.countupdown` (Count Up/Down)
Engine: `native`
Changes every number in a text layer: multiplies it and adds to it, so keyframing Multiply from 0% to 100% counts up to the number you typed. Words around the numbers stay as they are.
Params: `add` (`float`, default `0`), `multiply` (`float`, default `1`), `decimals` (`choice`, default `0`), `separator` (`choice`, default `0`)

### `absent.fontweight` (Font Weight)
Engine: `native`
Sets how thick the letters are, from thin to heavy, and can be animated with keyframes. Works with variable fonts, which hold every weight in one file: Roboto, Raleway, Quicksand, Comfortaa, Lora, Bitter, Orbitron, Playfair Display and Dancing Script in the font list, or a variable font you import. Fonts with fixed weights keep their own look.
Params: `weight` (`float`, default `400`)

### `absent.textblips` (Text Blips)
Engine: `native`
Types the text out letter by letter with a short blip for each letter, like a character talking in a game. Pick a Voice, then set its Pitch, how fast the letters type and how long to pause after punctuation. Spaces and punctuation stay silent.
Params: `voice` (`choice`, default `0`), `volume` (`float`, default `0.6`), `pitch` (`float`, default `0`), `variation` (`float`, default `1`), `speed` (`float`, default `30`), `every` (`float`, default `1`), `pause` (`float`, default `0.25`), `delay` (`float`, default `0`), `reveal` (`switch`, default `True`), `seed` (`float`, default `1`)

### `absent.textpath` (Text Along Path)
Engine: `native`
Sets the text along an arc, a circle or the outline of the layer just beneath it, letter by letter, with the shaping, fonts and emoji of the text kept.
Params: `shape` (`choice`, default `0`), `position` (`float`, default `0.5`), `align` (`choice`, default `1`), `baseline` (`float`, default `0`), `rotate` (`switch`, default `True`), `reverse` (`switch`, default `False`), `start` (`point`, default `[-300, 80]`), `control1` (`point`, default `[-200, -120]`), `control2` (`point`, default `[200, -120]`), `end` (`point`, default `[300, 80]`), `center` (`point`, default `[0, 0]`), `radius` (`float`, default `220`)

### `absent.textprogress` (Text Progress)
Engine: `native`
Shows the text between Start and End, by character, word or line, with optional fades, slides, scaling or blur.
Params: `start` (`float`, default `0`), `progress` (`float`, default `1`), `unit` (`choice`, default `0`), `direction` (`choice`, default `0`), `appearance` (`choice`, default `1`), `softness` (`float`, default `0`), `distance` (`float`, default `40`), `seed` (`float`, default `1`), `style` (`choice`, default `0`)

### `absent.textrandomizer` (Text Randomizer)
Engine: `native`
Randomly replaces Amount of the characters between Start and End. Animate Evolution or raise Speed to change the replacements; Reveal settles them back into the original text.
Params: `amount` (`float`, default `0`), `evolution` (`float`, default `0`), `seed` (`float`, default `0`), `start` (`float`, default `0`), `end` (`float`, default `1`), `charset` (`choice`, default `1`), `keepSpaces` (`switch`, default `True`), `characters` (`text`, default `01`), `progress` (`float`, default `0`), `direction` (`choice`, default `0`), `speed` (`float`, default `0`)

### `absent.textshake` (Text Shake)
Engine: `native`
Shakes each letter on its own, like nervous dialogue in a game. Shake drifts between spots, Jitter jumps to a new spot at each step, Wave bobs the letters up and down, Circle moves them in small loops and Wobble tilts them back and forth. Lower Letters Shaking to shake only some letters, picked at random again every few moments.
Params: `style` (`choice`, default `1`), `amount` (`float`, default `4`), `speed` (`float`, default `24`), `cycles` (`float`, default `1`), `spread` (`angle`, default `30`), `rotation` (`angle`, default `0`), `tilt` (`angle`, default `15`), `letters` (`float`, default `1`), `every` (`float`, default `0.6`), `unit` (`choice`, default `0`), `start` (`float`, default `0`), `end` (`float`, default `1`), `seed` (`float`, default `1`)

### `absent.textspacing` (Text Spacing)
Engine: `native`
Changes the space between the letters and between the lines of a text layer. Letter Spacing spreads the letters apart, or pulls them closer together below 0%. Line Spacing sets how far apart the lines are: 100% is normal and 200% doubles it. Keyframe either one to animate the spacing.
Params: `letterspacing` (`float`, default `0`), `linespacing` (`float`, default `1`)

### `absent.texttransform` (Text Transform)
Engine: `native`
Moves, scales, turns, fades and tints letters, words or lines inside a range. Anchor sets whether scaling and rotation use each component or the center of the layer. Move the range with Phase to make the change travel through the text.
Params: `version` (`choice`, default `1`), `start` (`float`, default `0`), `end` (`float`, default `1`), `offset` (`float`, default `0`), `unit` (`choice`, default `0`), `anchorTo` (`choice`, default `1`), `position` (`point`, default `[0, 0]`), `rotation` (`angle`, default `0`), `scaleBy` (`float`, default `0`), `stretch` (`float`, default `0`), `alpha` (`float`, default `0`), `tint` (`color`, default `#00ffffff`), `easeIn` (`float`, default `0`), `easeOut` (`float`, default `0`), `overlap` (`float`, default `0`), `curve` (`choice`, default `0`), `smoothness` (`float`, default `0`), `randomOrder` (`switch`, default `False`), `seed` (`float`, default `1`), `style` (`choice`, default `1`)

### `absent.timecode` (Timecode)
Engine: `native`
Replaces the text of a layer with a running clock of the layer or project time. Start At and a negative Speed make a countdown.
Params: `format` (`choice`, default `0`), `source` (`choice`, default `0`), `offset` (`float`, default `0`), `speed` (`float`, default `1`)

## Legacy Alight Motion Foreign Mappings (`amx migrate`)

Run `amx migrate <scene.xml> -o <out.xml>` to translate these legacy IDs into native `absent.*` effects:

- `absent.autoshake` -> `autoshake`
- `absent.bend` -> `bend`
- `absent.bulge` -> `bulge`
- `absent.checker` -> `checker`
- `absent.datamosh` -> `datamosh`
- `absent.dots` -> `dots`
- `absent.echo` -> `echo`
- `absent.ellipsoid` -> `ellipsoid`
- `absent.feather` -> `feather`
- `absent.glow` -> `glow`
- `absent.motionblur` -> `smear`
- `absent.offset` -> `offset`
- `absent.ominoglass` -> `ominoglass`
- `absent.polardisplacement` -> `polardisplacement`
- `absent.pulseopacity` -> `pulseopacity`
- `absent.pulsesize` -> `pulsesize`
- `absent.radialblur` -> `radialblur`
- `absent.radialwipe` -> `radialwipe`
- `absent.randomdisplace` -> `randomdisplace`
- `absent.randomjitter` -> `randomjitter`
- `absent.replacecolor` -> `replacecolor`
- `absent.rgbsplit` -> `rgbsplit`
- `absent.ribbon` -> `ribbon`
- `absent.roughenedges` -> `roughenedges`
- `absent.sharpen` -> `sharpen`
- `absent.softglow` -> `softglow`
- `absent.spin` -> `spin`
- `absent.spinstreaks` -> `spinstreaks`
- `absent.spotcolor` -> `spotcolor`
- `absent.squeeze` -> `squeeze`
- `absent.stretch` -> `stretch`
- `absent.stretchaxis` -> `stretchaxis`
- `absent.swing` -> `swing`
- `absent.texttransform` -> `texttransform`
- `absent.threshold` -> `threshold`
- `absent.tiles` -> `tiles`
- `absent.twirl` -> `twirl`
- `absent.unsharpmask` -> `unsharpmask`
- `absent.vignette` -> `vignette`
- `absent.voronoicells` -> `voronoicells`
- `absent.wavewarp` -> `wavewarp`
- `absent.zoomstreaks` -> `zoomstreaks`
- `com.alightcreative.contour` -> `contourlines`
- `com.alightcreative.contourgrad` -> `contourgradient`
- `com.alightcreative.effect.glass` -> `glass`
- `com.alightcreative.effect.glass2` -> `glass`
- `com.alightcreative.effect.movealongpath` -> `movealongpath`
- `com.alightcreative.effect.movealongpath2` -> `movealongpath`
- `com.alightcreative.effect.movealongpath3` -> `movealongpath`
- `com.alightcreative.effects.360-reorient-sphere` -> `reorient360`
- `com.alightcreative.effects.bendwarp` -> `bend`
- `com.alightcreative.effects.blink` -> `blink`
- `com.alightcreative.effects.blink2` -> `blink`
- `com.alightcreative.effects.blocknoise` -> `blocknoise`
- `com.alightcreative.effects.blocknoise2` -> `blocknoise`
- `com.alightcreative.effects.box` -> `box`
- `com.alightcreative.effects.boxblur` -> `boxblur`
- `com.alightcreative.effects.boxblur2` -> `boxblur`
- `com.alightcreative.effects.boxblur3` -> `boxblur`
- `com.alightcreative.effects.brightcont` -> `brightnesscontrast`
- `com.alightcreative.effects.brightcont2` -> `brightnesscontrast`
- `com.alightcreative.effects.bumpmap` -> `bumpmap2`
- `com.alightcreative.effects.bumpmap2` -> `bumpmap2`
- `com.alightcreative.effects.cartoon` -> `cartoon`
- `com.alightcreative.effects.channelmap` -> `channelremap`
- `com.alightcreative.effects.channelmaphsv` -> `channelremaphsv`
- `com.alightcreative.effects.checker` -> `checker`
- `com.alightcreative.effects.checker2` -> `checker`
- `com.alightcreative.effects.checkerdissolve` -> `blockdissolve`
- `com.alightcreative.effects.checkerdissolve2` -> `blockdissolve`
- `com.alightcreative.effects.chromakey` -> `chromakey`
- `com.alightcreative.effects.chromakey-adv` -> `advancedchromakey`
- `com.alightcreative.effects.chromaticvortexblur` -> `vortexblur`
- `com.alightcreative.effects.chromaticzoomblur` -> `chromaticzoomblur`
- `com.alightcreative.effects.circularripple` -> `circularripple`
- `com.alightcreative.effects.circularripple2` -> `circularripple`
- `com.alightcreative.effects.clouds` -> `clouds`
- `com.alightcreative.effects.clouds2` -> `clouds`
- `com.alightcreative.effects.clouds3` -> `clouds`
- `com.alightcreative.effects.coloradj` -> `coloradjust`
- `com.alightcreative.effects.colorbalance` -> `colorbalance`
- `com.alightcreative.effects.colorhot` -> `splittone`
- `com.alightcreative.effects.colorhot2` -> `splittone`
- `com.alightcreative.effects.colorize` -> `colorize`
- `com.alightcreative.effects.colortemperature` -> `temperature`
- `com.alightcreative.effects.colortint` -> `colorize`
- `com.alightcreative.effects.colortune` -> `colorwheels`
- `com.alightcreative.effects.colortune2` -> `colorwheels`
- `com.alightcreative.effects.contourstrips` -> `contourstrips`
- `com.alightcreative.effects.counter` -> `countupdown`
- `com.alightcreative.effects.cube` -> `box`
- `com.alightcreative.effects.cube2` -> `cube`
- `com.alightcreative.effects.curl` -> `curl`
- `com.alightcreative.effects.cylinder` -> `cylinder`
- `com.alightcreative.effects.darkglow` -> `darkglow`
- `com.alightcreative.effects.dblur` -> `directionalblur`
- `com.alightcreative.effects.deepglow` -> `deepglow`
- `com.alightcreative.effects.deepglow2` -> `deepglow`
- `com.alightcreative.effects.denoise` -> `denoise`
- `com.alightcreative.effects.diff` -> `difference`
- `com.alightcreative.effects.differencematte` -> `differencematte`
- `com.alightcreative.effects.displacemap` -> `displacementmap`
- `com.alightcreative.effects.displacemap2` -> `displacementmap`
- `com.alightcreative.effects.displacemap3` -> `displacementmap`
- `com.alightcreative.effects.displacemaprad` -> `polardisplacement`
- `com.alightcreative.effects.dissolve` -> `dissolve`
- `com.alightcreative.effects.dots` -> `dots`
- `com.alightcreative.effects.dots2` -> `dots`
- `com.alightcreative.effects.drawing.progress` -> `drawingprogress`
- `com.alightcreative.effects.drawing.strokecolor` -> `strokecolor`
- `com.alightcreative.effects.drawing.stroketaper` -> `stroketaper`
- `com.alightcreative.effects.dropshadow` -> `dropshadow`
- `com.alightcreative.effects.dropshadow.custom` -> `dropshadow`
- `com.alightcreative.effects.edgeglow` -> `edgeglow`
- `com.alightcreative.effects.electricedges` -> `electricedges`
- `com.alightcreative.effects.ellipsoid` -> `ellipsoid`
- `com.alightcreative.effects.energybeam` -> `energybeam`
- `com.alightcreative.effects.exposure` -> `exposure`
- `com.alightcreative.effects.extrude` -> `rasterextrude`
- `com.alightcreative.effects.extrudepoint` -> `rasterextrude`
- `com.alightcreative.effects.fade` -> `fade`
- `com.alightcreative.effects.fastboxblur` -> `boxblur`
- `com.alightcreative.effects.feather` -> `feather`
- `com.alightcreative.effects.fillbehind` -> `fillbehind`
- `com.alightcreative.effects.findedges` -> `edgedetect`
- `com.alightcreative.effects.findedges-edgeglow` -> `edgedetect`
- `com.alightcreative.effects.flicker` -> `flicker`
- `com.alightcreative.effects.flicker2` -> `flicker`
- `com.alightcreative.effects.flip` -> `flip`
- `com.alightcreative.effects.flip2` -> `flip`
- `com.alightcreative.effects.flip3` -> `flip`
- `com.alightcreative.effects.fractalwarp` -> `fractalwarp`
- `com.alightcreative.effects.fractalwarp2` -> `fractalwarp`
- `com.alightcreative.effects.fractalwarp3` -> `fractalwarp`
- `com.alightcreative.effects.fractalwarp4` -> `fractalwarp`
- `com.alightcreative.effects.gaussianblur` -> `gaussianblur`
- `com.alightcreative.effects.glowscan` -> `glowscan`
- `com.alightcreative.effects.gradientdisplace` -> `solidmatte`
- `com.alightcreative.effects.grid` -> `grid`
- `com.alightcreative.effects.grid2` -> `grid`
- `com.alightcreative.effects.grunge` -> `grunge`
- `com.alightcreative.effects.halftonedots` -> `halftone`
- `com.alightcreative.effects.halftonedotscmyk` -> `cmykhalftone`
- `com.alightcreative.effects.halftonelines` -> `halftonelines`
- `com.alightcreative.effects.heart` -> `heart`
- `com.alightcreative.effects.heart2` -> `heart`
- `com.alightcreative.effects.hexarray` -> `hexgrid`
- `com.alightcreative.effects.hexprism` -> `hexprism`
- `com.alightcreative.effects.hexrotate` -> `hexagontilerotate`
- `com.alightcreative.effects.hexshift` -> `hexagontileshift`
- `com.alightcreative.effects.hextile` -> `hexagontiling`
- `com.alightcreative.effects.highlightshadow` -> `highlightshadow`
- `com.alightcreative.effects.hollowbox` -> `hollowbox`
- `com.alightcreative.effects.hsl` -> `hsl`
- `com.alightcreative.effects.hueshift` -> `hueshift`
- `com.alightcreative.effects.innerblur` -> `innerblur`
- `com.alightcreative.effects.invert` -> `invert`
- `com.alightcreative.effects.irridescence` -> `iridescence`
- `com.alightcreative.effects.irridescence2` -> `iridescence`
- `com.alightcreative.effects.jitter` -> `randomjitter`
- `com.alightcreative.effects.kaleidoscope` -> `kaleidoscope`
- `com.alightcreative.effects.lensblur` -> `lensblur`
- `com.alightcreative.effects.lensblur2` -> `lensblur`
- `com.alightcreative.effects.lensblurobs` -> `gaussianblur`
- `com.alightcreative.effects.lensflare` -> `lensflare`
- `com.alightcreative.effects.lift` -> `backdrop`
- `com.alightcreative.effects.lightglow` -> `lightglow`
- `com.alightcreative.effects.lightning` -> `lightning`
- `com.alightcreative.effects.longshadow` -> `longshadow`
- `com.alightcreative.effects.longshadow2` -> `longshadow`
- `com.alightcreative.effects.lumakey` -> `lumakey`
- `com.alightcreative.effects.lumakey2` -> `lumakey`
- `com.alightcreative.effects.lumakey3` -> `lumakey`
- `com.alightcreative.effects.lumastamper` -> `lumastamp`
- `com.alightcreative.effects.magnifybg` -> `magnifybackground`
- `com.alightcreative.effects.maskblur` -> `maskblur`
- `com.alightcreative.effects.mattechoke` -> `mattechoker`
- `com.alightcreative.effects.mattefringe` -> `fringeclean`
- `com.alightcreative.effects.mirror` -> `mirror`
- `com.alightcreative.effects.mosaic` -> `mosaic`
- `com.alightcreative.effects.motionblur` -> `motionblur`
- `com.alightcreative.effects.motionblur2` -> `motionblur`
- `com.alightcreative.effects.motionblur3` -> `motionblur`
- `com.alightcreative.effects.motionblur4` -> `motionblur`
- `com.alightcreative.effects.noise` -> `noise`
- `com.alightcreative.effects.noise2` -> `noise`
- `com.alightcreative.effects.noise3` -> `noise`
- `com.alightcreative.effects.noisefade` -> `blockdissolve`
- `com.alightcreative.effects.octahedron` -> `octahedron`
- `com.alightcreative.effects.offset` -> `offset`
- `com.alightcreative.effects.ominodiff` -> `ominodiffusion`
- `com.alightcreative.effects.ominoglass` -> `ominoglass`
- `com.alightcreative.effects.oscillate` -> `oscillate`
- `com.alightcreative.effects.oscillate2` -> `oscillate`
- `com.alightcreative.effects.oscillate3` -> `oscillate`
- `com.alightcreative.effects.outline` -> `outline`
- `com.alightcreative.effects.outlinebad` -> `outline`
- `com.alightcreative.effects.outlinebasic` -> `outline`
- `com.alightcreative.effects.pagecurl` -> `pagecurl`
- `com.alightcreative.effects.palettemap` -> `palettemap`
- `com.alightcreative.effects.parenthelper` -> `parenthelper`
- `com.alightcreative.effects.perlindisplace` -> `autoshake`
- `com.alightcreative.effects.pinchbulge` -> `bulge`
- `com.alightcreative.effects.pinchbulge2` -> `bulge`
- `com.alightcreative.effects.pinchbulgeinside` -> `innerbulge`
- `com.alightcreative.effects.pixelate` -> `pixelate`
- `com.alightcreative.effects.pixelate2` -> `pixelate`
- `com.alightcreative.effects.plus` -> `cross`
- `com.alightcreative.effects.polar` -> `polar`
- `com.alightcreative.effects.posterize` -> `posterize`
- `com.alightcreative.effects.pulsate` -> `pulsesize`
- `com.alightcreative.effects.pulsate2` -> `pulsesize`
- `com.alightcreative.effects.pulseopacity` -> `pulseopacity`
- `com.alightcreative.effects.pulseopacity2` -> `pulseopacity`
- `com.alightcreative.effects.pyramid` -> `pyramid`
- `com.alightcreative.effects.radialrays` -> `radialrays`
- `com.alightcreative.effects.radialshadow` -> `radialshadow`
- `com.alightcreative.effects.radialshadow2` -> `radialshadow`
- `com.alightcreative.effects.radialwipe` -> `radialwipe`
- `com.alightcreative.effects.randomdisplace` -> `randomdisplace`
- `com.alightcreative.effects.rays` -> `rays`
- `com.alightcreative.effects.repeat` -> `repeat`
- `com.alightcreative.effects.repeat.echokf` -> `echo`
- `com.alightcreative.effects.repeat.grid` -> `gridrepeat`
- `com.alightcreative.effects.repeat.line` -> `linearrepeat`
- `com.alightcreative.effects.repeat.path` -> `repeatalongpath`
- `com.alightcreative.effects.repeat.radial` -> `radialrepeat`
- `com.alightcreative.effects.repeat.scatter` -> `scatterrepeat`
- `com.alightcreative.effects.rgb-gamma` -> `channelmixer`
- `com.alightcreative.effects.rgb-mixer` -> `channelmixer`
- `com.alightcreative.effects.rgbsep` -> `rgbsplit`
- `com.alightcreative.effects.ribbon` -> `ribbon`
- `com.alightcreative.effects.ridges` -> `fractalridges`
- `com.alightcreative.effects.ridges2` -> `fractalridges`
- `com.alightcreative.effects.ring` -> `ring`
- `com.alightcreative.effects.roughenedges` -> `roughenedges`
- `com.alightcreative.effects.satvib` -> `saturationvibrance`
- `com.alightcreative.effects.scaleassist` -> `scaleassist`
- `com.alightcreative.effects.shadow` -> `dropshadow`
- `com.alightcreative.effects.shake` -> `autoshake`
- `com.alightcreative.effects.shake2` -> `autoshake`
- `com.alightcreative.effects.shapefield` -> `scatterfield`
- `com.alightcreative.effects.sharpen` -> `sharpen`
- `com.alightcreative.effects.simplestars` -> `simplestarfield`
- `com.alightcreative.effects.simplestars2` -> `simplestarfield`
- `com.alightcreative.effects.smoothedges` -> `smoothedges`
- `com.alightcreative.effects.softglow` -> `softglow`
- `com.alightcreative.effects.spherize` -> `spherize`
- `com.alightcreative.effects.spherize2` -> `spherize`
- `com.alightcreative.effects.spill-cleanup` -> `spillclean`
- `com.alightcreative.effects.spin` -> `spin`
- `com.alightcreative.effects.spinblur` -> `spinblur`
- `com.alightcreative.effects.spinblur2` -> `spinblur`
- `com.alightcreative.effects.squeeze` -> `squeeze`
- `com.alightcreative.effects.star` -> `star`
- `com.alightcreative.effects.starfield` -> `starfield`
- `com.alightcreative.effects.starfield2` -> `starfield`
- `com.alightcreative.effects.starfield3` -> `starfield`
- `com.alightcreative.effects.starpoly` -> `starpolyhedron`
- `com.alightcreative.effects.starprism` -> `starprism`
- `com.alightcreative.effects.streaks` -> `linearstreaks`
- `com.alightcreative.effects.streaks-spin` -> `spinstreaks`
- `com.alightcreative.effects.streaks-zoom` -> `zoomstreaks`
- `com.alightcreative.effects.streakstrips` -> `streakstrips`
- `com.alightcreative.effects.stretch` -> `stretchaxis`
- `com.alightcreative.effects.stretch2` -> `stretchaxis`
- `com.alightcreative.effects.stretchsegment` -> `stretch`
- `com.alightcreative.effects.stripes` -> `stripes`
- `com.alightcreative.effects.swing` -> `swing`
- `com.alightcreative.effects.swing2` -> `swing`
- `com.alightcreative.effects.swirl` -> `twirl`
- `com.alightcreative.effects.swirl2` -> `twirl`
- `com.alightcreative.effects.swirl3` -> `twirl`
- `com.alightcreative.effects.swirl4` -> `twirl`
- `com.alightcreative.effects.textprogress` -> `textprogress`
- `com.alightcreative.effects.textrand` -> `textrandomizer`
- `com.alightcreative.effects.textspacing` -> `textspacing`
- `com.alightcreative.effects.texttransform` -> `texttransform`
- `com.alightcreative.effects.threshold` -> `threshold`
- `com.alightcreative.effects.tile` -> `tiles`
- `com.alightcreative.effects.tilerotate` -> `tilerotate`
- `com.alightcreative.effects.tilerotate2` -> `tilerotate`
- `com.alightcreative.effects.tileshift` -> `tileshift`
- `com.alightcreative.effects.tileshift2` -> `tileshift`
- `com.alightcreative.effects.timecode` -> `timecode`
- `com.alightcreative.effects.timequant` -> `timequant`
- `com.alightcreative.effects.torus` -> `torus`
- `com.alightcreative.effects.transform` -> `rastertransform`
- `com.alightcreative.effects.transform2` -> `rastertransform`
- `com.alightcreative.effects.triprism` -> `starprism`
- `com.alightcreative.effects.triprism2` -> `starprism`
- `com.alightcreative.effects.tunnel` -> `tunnel`
- `com.alightcreative.effects.turbulence` -> `turbulence`
- `com.alightcreative.effects.turbulence2` -> `turbulence`
- `com.alightcreative.effects.turbulentdisplace` -> `turbulentdisplace`
- `com.alightcreative.effects.turbulentdisplace2` -> `turbulentdisplace`
- `com.alightcreative.effects.turbulentdisplace3` -> `turbulentdisplace`
- `com.alightcreative.effects.unsharpmask` -> `unsharpmask`
- `com.alightcreative.effects.vhsdistort` -> `vhs`
- `com.alightcreative.effects.vignette` -> `vignette`
- `com.alightcreative.effects.volumetricclouds` -> `volumetricclouds`
- `com.alightcreative.effects.voronoi` -> `voronoicells`
- `com.alightcreative.effects.voronoi2` -> `voronoicells`
- `com.alightcreative.effects.vortexblur` -> `vortexblur`
- `com.alightcreative.effects.vrcombined` -> `viewer360`
- `com.alightcreative.effects.vrplayer` -> `viewer360`
- `com.alightcreative.effects.warpblur` -> `warpblur`
- `com.alightcreative.effects.wavewarp` -> `wavewarp`
- `com.alightcreative.effects.wavewarp2` -> `wavewarp`
- `com.alightcreative.effects.wipe` -> `wipe`
- `com.alightcreative.effects.wipe2` -> `wipe`
- `com.alightcreative.effects.zoomblur` -> `radialblur`
- `com.alightcreative.effects.zoomblur2` -> `radialblur`
- `com.alightcreative.effects.zoomblur3` -> `radialblur`
- `com.alightcreative.fourcolorgradient` -> `fourcolor`
- `com.alightcreative.fourcolorgradientnew` -> `fourcolor`
- `com.alightcreative.glow` -> `glow`
- `com.alightcreative.gradientmap` -> `gradientmap`
- `com.alightcreative.gradientoverlay` -> `gradientoverlay`
- `com.alightcreative.gradientoverlay2` -> `gradientoverlay`
- `com.alightcreative.inner-glow` -> `innerglow`
- `com.alightcreative.internal.smoothbevel` -> `smoothbevel`
- `com.alightcreative.internal.smoothbevelnew` -> `smoothbevel`
- `com.alightcreative.mattechoke` -> `mattechoker`
- `com.alightcreative.replacecolor` -> `replacecolor`
- `com.alightcreative.solidcolor` -> `solid`
- `com.alightcreative.solidmatte` -> `solidmatte`
- `com.alightcreative.spectralmap` -> `spectralmap`
- `com.alightcreative.spotcolor` -> `spotcolor`
- `com.alightcreative.spotcolor2` -> `spotcolor`
