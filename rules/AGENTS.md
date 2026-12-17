---
trigger: always_on
description: Mandatory absentcli (amx) tool routing and safety rules for AbsentMotion and Alight Motion XML scenes.
---

# absentcli (`amx`) Mandatory Tool Routing Rules

Whenever creating, reading, editing, auditing, packaging, or rendering AbsentMotion, Alight Motion, or Keyflow (`.xml` / `.amproj` / `.kf`) projects, route every operation through `amx` CLI or `amx_*` MCP tools.

| Task | Required Tool (Never use raw XML or Python `ElementTree`) |
| :--- | :--- |
| Create or edit scenes, layers, groups, 3D rigs, SVGs, morphs, keyframes, links | `amx batch <scene.xml> <ops.json\|-> --init --validate` (or MCP `amx_batch_layer_ops`) |
| Programmatic loops / math-driven 50-200+ layer generation | Python/jq generating **JSON ops only**, piped to `amx batch <scene.xml> - --init --validate` |
| Small 1-3 property tweaks | `amx layer <action> <scene.xml>` (or MCP `amx_layer_ops`) |
| Read, filter, or search large `.xml` scenes | `amx view <scene.xml> --tree` / `--at` / `--from` `--to` / `--find` (or MCP `amx_view_xml`) |
| Verify batch action JSON keys or effect parameter names | `amx batch --list-actions`, `amx batch --schema <action>`, `amx effects --info <effect_id>` |
| Analyze reference video or `.amproj` / `.xml` / `.kf` timing & curves | `amx decompile <source>`, `amx beats <audio>`, `amx palette <image>` |
| Generate waveform / editorial SVGs or sync transition SFX | `amx vector-gen -o out.svg`, `amx sfx-sync <scene.xml>` (or batch `auto-sfx`) |
| Full-timeline geometry, anti-slop, TTF glyph, kinematics & pixel QA | `amx validate` -> `amx audit <scene.xml> --visual -o qa.png` -> `amx still` / `amx sheet` / `amx compare` |
| Render video/audio or package `.amproj` / Alight Motion Official / Keyflow `.kf` | `amx render`, `amx pack-project`, `amx export-am`, `amx import-kf`, `amx export-kf` |

## Hard Guardrails

1. **No raw XML string or Python `ElementTree` builders**: Never hand-write `<scene>` XML via `write_file`/`edit_file` or build/patch XML trees with custom Python scripts, and never hand-modify `.amproj` ZIPs. If you need loops, trigonometry, or stagger math for many layers, write a Python script that prints a JSON array of batch ops and pipe it into `amx batch scene.xml - --init --validate`.
2. **Pre-flight schema check**: Never guess effect parameter names or batch field names. Run `amx effects --info <id>` (or `amx_effect_info`) before `add-fx`, and `amx batch --schema <action>` (or `amx_batch_layer_ops` with `schema_action`) when unsure of JSON keys.
3. **Engine coordinate & keyframe invariants**:
   - `<kf t="0.0..1.0">` easing `e="cubicBezier ..."` belongs on the **destination** keyframe `kf[i+1]`, never on `kf[0]`.
   - Child layers parented to a centered `<nullobj>` use **relative** coordinates (`0.0,0.0,0.0` = parent center); never repeat `(width/2, height/2)` on the child.
   - Shape `size` on `.rect` / `.roundrect` is half-extents (`width/2, height/2` = full canvas).
   - Every `<text>` layer requires `fillType="color"` (enforced automatically by `amx batch`).
4. **Sharp AI Vision & anti-slop verification**:
   - Lock a concrete **5-Line Motion Direction Brief** (*Piece, Tone, Visual World from `amx palette`, 1-2 Focal Moments, 1 Signature Motif*) and author explicit 3D camera waypoints (`amx rig --type camera3d --waypoints ...` or `amx batch` `add-rig`) that vary axes cleanly instead of repeating dead-center zooms.
   - Because LLM `.mp4` readers sample at **1 FPS** and miss 150-300ms transitions, always inspect fast cuts via a tight `0.5-0.6s` Vision-optimal PNG strip (`amx sheet --from <cut-0.25> --to <cut+0.30> --fps 20`, auto-bounded `<= 12 tiles` / `<= 2048px`), inspect typography/CC sharpness via full-res `amx still` (`720p`/`1080p` PNG), and verify revisions via `amx compare v1.xml v2.xml -o diff.png`.
   - Fix all `amx audit --visual` design, script, and glyph issues (`MISSING_FONT_GLYPHS`, `ARABIC_TRACKING_BROKEN`, `METRONOME_PACING`, `CLONE_TRANSITIONS`, `CLONE_TEXT_REVEALS`, `SHADER_SOUP`, `NON_CONCENTRIC_RADIUS`) before final `amx render` or `.amproj` delivery.
