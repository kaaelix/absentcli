# absentcli

Headless CLI and MCP server for editing, auditing, packaging, and rendering AbsentMotion / Alight Motion `.xml` scenes on Linux and Windows.

Uses the C++20 + Skia renderer from [Comett1225/AbsentMotion](https://github.com/Comett1225/AbsentMotion) (251 effects, 32 blend modes, 3D cameras/lights/models, 13 audio effects).

![Kinetic typography demo rendered with absentcli](examples/demo.webp)

*Kinetic typography rendered with `absentcli` using Gemini 4 Neon (4 revisions).*

![Reference-guided edit rendered with absentcli](examples/reference_demo.webp)

*Reference-guided edit rendered with `absentcli` using Gemini 4 Neon ([full video with audio](examples/reference_demo.mp4) · [project `.amproj`](examples/reference_demo.amproj)).*

## Layout

Clone `AbsentMotion` beside `absentcli`:

```text
workspace/
├── AbsentMotion/
└── absentcli/
```

Update upstream and rebuild incrementally with `amx update`.

## Linux Setup

```bash
sudo apt-get update && sudo apt-get install -y --no-install-recommends \
  clang g++ ccache cmake ninja-build git pkg-config curl ca-certificates xz-utils \
  file patchelf binutils libfontconfig-dev libfreetype-dev fontconfig \
  ffmpeg python3 python3-pil fonts-dejavu-core

git clone --depth 1 https://github.com/Comett1225/AbsentMotion.git
git clone https://github.com/kaaelix/absentcli.git

cd absentcli
JOBS=2 ./scripts/build_skia_linux.sh
JOBS=2 ./scripts/build_cli.sh
./scripts/install.sh
```

## Windows Setup

Install Python 3.9+, Pillow (`pip install pillow`), FFmpeg, Visual Studio 2022 C++ Build Tools, LLVM, Ninja, and Git:

```powershell
git clone --depth 1 https://github.com/Comett1225/AbsentMotion.git
git clone https://github.com/kaaelix/absentcli.git

cd absentcli
.\scripts\build_skia_windows.ps1
.\scripts\build_cli_windows.ps1
.\scripts\install_windows.ps1
```

## Usage

Run `amx --help` for all 65 commands, or `amx <command> --help` for flags.

```bash
amx create ./proj --res tiktok --fps 60 --dur 12 --media-dir ./clips --audio track.wav
amx batch ./proj/scene.xml ops.json -o ./proj/scene.xml
amx view ./proj/scene.xml --tree
amx validate ./proj/scene.xml --media-dir ./proj/assets
amx audit ./proj/scene.xml --media-dir ./proj/assets --visual -o qa.png --guides tiktok
amx still ./proj/scene.xml --time 3.0 -o preview.png --media-dir ./proj/assets
amx sheet ./proj/scene.xml --from 0 --to 4 --fps 6 -o strip.png --media-dir ./proj/assets
amx render ./proj/scene.xml -o out.mp4 --media-dir ./proj/assets --workers 2
amx pack-project ./proj/scene.xml -o proj.amproj --media-dir ./proj/assets
amx export-am ./proj/scene.xml -o official.xml --amproj official.amproj --media-dir ./proj/assets
amx import-kf ./project.kf -o ./kf_scene.xml --amproj ./kf_official_am.amproj --target alightmotion
amx export-kf ./proj/scene.xml -o ./proj_keyflow.kf --media-dir ./proj/assets
```

Optional dependencies (`cutout`, `transcribe`, `face`, `inpaint`) are installed on demand with `amx setup --ai <name>` or `amx --auto-install <cmd>`.

Render cache is stored in `~/.cache/amx/render_cache/` (`amx cache status | clear`, or `--no-cache`).

## MCP Server

`amx mcp` exposes 65 tools over stdio:

```json
{
  "mcpServers": {
    "amx": {
      "command": "/path/to/absentcli/amx",
      "args": ["mcp"]
    }
  }
}
```

On Windows, point `command` to `amx.cmd` (or `amx` after `install_windows.ps1`).

## Plugin & AI Coding CLI Integration

`absentcli` ships as a full plugin bundle (`plugin.json`, `mcp_config.json` with eager core tools, `hooks.json` blocking raw `<scene>` XML edits, `rules/AGENTS.md` always-on routing rules, and `skills/absentcli/`) plus native manifests for Claude Code (`.claude-plugin/plugin.json`, `.mcp.json`) and Gemini CLI (`gemini-extension.json`).

Install globally across all detected AI coding CLIs (`antigravity`, `claude`, `codex`, `gemini`, `cursor`, `opencode`, `windsurf`) or into a project workspace:

```bash
# Auto-detect and install plugin + rules + skill + MCP for installed AI CLIs (Linux / macOS)
./scripts/install.sh --plugin

# Install for ALL supported AI coding CLIs at once
./scripts/install.sh --all
# or anytime after amx is on PATH:
amx install-plugin --all

# Target specific CLIs or drop workspace-level rules/MCP into a project folder (works in Android/cloud tasks)
amx install-plugin --target antigravity,claude,codex,gemini,cursor,opencode
amx install-plugin --workspace /path/to/your/project

# Windows PowerShell
.\scripts\install_windows.ps1 -Plugin
.\scripts\install_windows.ps1 -All

# Native CLI extension managers (optional alternatives)
agy plugin enable absentcli
gemini extensions link /path/to/absentcli
claude --plugin-dir /path/to/absentcli
```

| AI Coding CLI / IDE | What `amx install-plugin` configures |
| :--- | :--- |
| **Antigravity (`agy` / Desktop / IDE)** | `~/.gemini/config/plugins/absentcli/` (`plugin.json`, eager `mcp_config.json`, `hooks.json` XML guard, `rules/AGENTS.md`, `skills/absentcli/`) + enables plugin |
| **Claude Code (`claude`)** | `~/.claude/skills/absentcli`, managed routing block in `~/.claude/CLAUDE.md`, `amx` stdio server in `~/.claude.json` |
| **OpenAI Codex (`codex`)** | `~/.codex/skills/absentcli`, managed routing block in `~/.codex/AGENTS.md`, `[mcp_servers.amx]` in `~/.codex/config.toml` |
| **Gemini CLI (`gemini`)** | `~/.gemini/skills/absentcli`, managed routing block in `~/.gemini/GEMINI.md`, `amx` stdio server in `~/.gemini/settings.json` |
| **Cursor (`cursor`)** | `~/.cursor/rules/absentcli.mdc` (`alwaysApply: true`) + `amx` stdio server in `~/.cursor/mcp.json` |
| **OpenCode (`opencode`)** | `~/.config/opencode/skills/absentcli`, `~/.config/opencode/AGENTS.md`, `mcp.amx` in `~/.config/opencode/opencode.json` |
| **Windsurf** | `~/.codeium/windsurf/memories/global_rules.md` + `~/.codeium/windsurf/mcp_config.json` |
| **Workspace / Gemini Task (`--workspace`)** | `.agents/plugins/absentcli/`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.mcp.json`, `.cursor/rules/absentcli.mdc`, `.github/copilot-instructions.md` |

Remove any integration cleanly without touching your other settings using `amx install-plugin --all --uninstall` (or `--workspace <dir> --uninstall`).

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
