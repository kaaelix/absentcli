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

Run `amx --help` for all 60 commands, or `amx <command> --help` for flags.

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
```

Optional dependencies (`cutout`, `transcribe`, `face`, `inpaint`) are installed on demand with `amx setup --ai <name>` or `amx --auto-install <cmd>`.

Render cache is stored in `~/.cache/amx/render_cache/` (`amx cache status | clear`, or `--no-cache`).

## MCP Server

`amx mcp` exposes 61 tools over stdio:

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

## AI Skill

The `skills/absentcli/` folder contains `SKILL.md`, 10 reference docs (all 251 effects, Keyflow curves, 3D cameras, XML schema), and 2 example XMLs.

```bash
# Antigravity (Linux / macOS)
./scripts/install.sh --skill

# Antigravity (Windows PowerShell)
.\scripts\install_windows.ps1 -Skill

# Claude Code / Codex / custom skill directory
cp -r skills/absentcli ~/.claude/skills/absentcli
cp -r skills/absentcli ~/.codex/skills/absentcli
```

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
