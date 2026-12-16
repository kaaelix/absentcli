---
trigger: always_on
description: Mandatory absentcli (amx) tool routing and safety rules for AbsentMotion and Alight Motion XML scenes.
---

# absentcli (`amx`) Mandatory Tool Routing Rules

Whenever creating, reading, editing, auditing, packaging, or rendering AbsentMotion or Alight Motion `.xml` / `.amproj` projects, route every operation through `amx` CLI or `amx_*` MCP tools.

| Task | Required Tool (Never use raw XML or Python `ElementTree`) |
| :--- | :--- |
| Create or edit scenes, layers, groups, 3D rigs, SVGs, morphs, keyframes, links | `amx batch <scene.xml> <ops.json\|-> --init --validate` (or MCP `amx_batch_layer_ops`) |
| Programmatic loops / math-driven 50-200+ layer generation | Python/jq generating **JSON ops only**, piped to `amx batch <scene.xml> - --init --validate` |
| Small 1-3 property tweaks | `amx layer <action> <scene.xml>` (or MCP `amx_layer_ops`) |
| Read, filter, or search large `.xml` scenes | `amx view <scene.xml> --tree` / `--at` / `--from` `--to` / `--find` (or MCP `amx_view_xml`) |
| Verify batch action JSON keys or effect parameter names | `amx batch --list-actions`, `amx batch --schema <action>`, `amx effects --info <effect_id>` |
| Analyze reference video or `.amproj` / `.xml` timing & curves | `amx decompile <source>`, `amx beats <audio>`, `amx palette <image>` |
| Full-timeline geometry, 3D, contrast, kinematics & pixel QA | `amx validate` -> `amx audit <scene.xml> --visual -o qa.png` -> `amx still` / `amx sheet` |
| Render video/audio or package `.amproj` / Alight Motion Official | `amx render`, `amx pack-project`, `amx export-am` |

## Hard Guardrails

1. **No raw XML string or Python `ElementTree` builders**: Never hand-write `<scene>` XML via `write_file`/`edit_file` or build/patch XML trees with custom Python scripts, and never hand-modify `.amproj` ZIPs. If you need loops, trigonometry, or stagger math for many layers, write a Python script that prints a JSON array of batch ops and pipe it into `amx batch scene.xml - --init --validate`.
2. **Pre-flight schema check**: Never guess effect parameter names or batch field names. Run `amx effects --info <id>` (or `amx_effect_info`) before `add-fx`, and `amx batch --schema <action>` (or `amx_batch_layer_ops` with `schema_action`) when unsure of JSON keys.
3. **Engine coordinate & keyframe invariants**:
   - `<kf t="0.0..1.0">` easing `e="cubicBezier ..."` belongs on the **destination** keyframe `kf[i+1]`, never on `kf[0]`.
   - Child layers parented to a centered `<nullobj>` use **relative** coordinates (`0.0,0.0,0.0` = parent center); never repeat `(width/2, height/2)` on the child.
   - Shape `size` on `.rect` / `.roundrect` is half-extents (`width/2, height/2` = full canvas).
   - Every `<text>` layer requires `fillType="color"` (enforced automatically by `amx batch`).
4. **Closed-loop visual verification**: Run `amx audit <scene.xml> --media-dir <assets> --visual -o qa.png` and inspect contact sheets (`amx sheet`) before delivering a final `amx render` or `.amproj`.
