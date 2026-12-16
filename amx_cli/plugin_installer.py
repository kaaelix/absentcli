"""Install, update, or uninstall absentcli plugin, rules, skills, and MCP configs across all major AI coding CLIs."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

SUPPORTED_TARGETS = (
    "antigravity",
    "claude",
    "codex",
    "gemini",
    "cursor",
    "opencode",
    "windsurf",
)

MD_START = "<!-- absentcli:start -->"
MD_END = "<!-- absentcli:end -->"
TOML_START = "# absentcli:start"
TOML_END = "# absentcli:end"


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def resolve_amx_command(root: Optional[Path] = None) -> str:
    r = root or repo_root()
    if os.name == "nt":
        cand = r / "amx.cmd"
        if cand.is_file():
            return str(cand)
    else:
        for global_bin in (Path("/usr/local/bin/amx"), Path.home() / ".local/bin/amx"):
            if global_bin.exists():
                return str(global_bin)
        cand = r / "amx"
        if cand.is_file():
            return str(cand)
    which = shutil.which("amx")
    return which or str(r / ("amx.cmd" if os.name == "nt" else "amx"))


def _strip_frontmatter(md_text: str) -> str:
    if md_text.startswith("---\n"):
        end = md_text.find("\n---\n", 4)
        if end != -1:
            return md_text[end + 5 :].lstrip()
    return md_text.lstrip()


def load_rules_body(root: Optional[Path] = None) -> str:
    r = root or repo_root()
    rules_p = r / "rules" / "AGENTS.md"
    return _strip_frontmatter(rules_p.read_text(encoding="utf-8")).rstrip()


def _upsert_marked_block(file_path: Path, block_body: str, start_tag: str = MD_START, end_tag: str = MD_END) -> None:
    file_path.parent.mkdir(parents=True, exist_ok=True)
    wrapped = f"{start_tag}\n{block_body.rstrip()}\n{end_tag}\n"
    if not file_path.is_file():
        file_path.write_text(wrapped, encoding="utf-8")
        return
    existing = file_path.read_text(encoding="utf-8")
    pattern = re.compile(re.escape(start_tag) + r".*?" + re.escape(end_tag) + r"\n?", re.S)
    if pattern.search(existing):
        updated = pattern.sub(wrapped, existing, count=1)
    else:
        sep = "" if (not existing or existing.endswith("\n\n")) else ("\n" if existing.endswith("\n") else "\n\n")
        updated = existing + sep + wrapped
    file_path.write_text(updated, encoding="utf-8")


def _remove_marked_block(file_path: Path, start_tag: str = MD_START, end_tag: str = MD_END) -> bool:
    if not file_path.is_file():
        return False
    existing = file_path.read_text(encoding="utf-8")
    pattern = re.compile(r"\n?" + re.escape(start_tag) + r".*?" + re.escape(end_tag) + r"\n?", re.S)
    if not pattern.search(existing):
        return False
    updated = pattern.sub("\n", existing).strip()
    if updated:
        file_path.write_text(updated + "\n", encoding="utf-8")
    else:
        file_path.unlink(missing_ok=True)
    return True


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _copy_skill(root: Path, dst: Path) -> None:
    src = root / "skills" / "absentcli"
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


def detect_available_targets(home: Optional[Path] = None) -> List[str]:
    h = home or Path.home()
    found: List[str] = []
    checks = {
        "antigravity": lambda: bool(shutil.which("agy")) or (h / ".gemini" / "config").is_dir(),
        "claude": lambda: bool(shutil.which("claude")) or (h / ".claude").is_dir() or (h / ".claude.json").is_file(),
        "codex": lambda: bool(shutil.which("codex")) or (h / ".codex").is_dir(),
        "gemini": lambda: bool(shutil.which("gemini")) or (h / ".gemini" / "settings.json").is_file(),
        "cursor": lambda: bool(shutil.which("cursor")) or (h / ".cursor").is_dir(),
        "opencode": lambda: bool(shutil.which("opencode")) or (h / ".config" / "opencode").is_dir(),
        "windsurf": lambda: bool(shutil.which("windsurf")) or (h / ".codeium" / "windsurf").is_dir(),
    }
    for name in SUPPORTED_TARGETS:
        if checks[name]():
            found.append(name)
    if not found:
        found.append("antigravity")
    return found


def _install_antigravity_plugin(root: Path, plugin_dst: Path, amx_cmd: str, home: Path, enable_global: bool = True) -> List[str]:
    touched: List[str] = []
    if plugin_dst.exists():
        shutil.rmtree(plugin_dst)
    plugin_dst.mkdir(parents=True, exist_ok=True)

    shutil.copy2(root / "plugin.json", plugin_dst / "plugin.json")
    touched.append(str(plugin_dst / "plugin.json"))

    # Write mcp_config.json with resolved amx executable
    mcp_tpl = _load_json(root / "mcp_config.json")
    mcp_tpl.setdefault("mcpServers", {}).setdefault("amx", {})["command"] = amx_cmd
    mcp_tpl["mcpServers"]["amx"]["args"] = ["mcp"]
    _save_json(plugin_dst / "mcp_config.json", mcp_tpl)
    touched.append(str(plugin_dst / "mcp_config.json"))

    # Write hooks.json + scripts/hook_guard.py using portable python executable
    py_exe = "python" if os.name == "nt" else "python3"
    hooks_data = {
        "absentcli-xml-guard": {
            "PreToolUse": [
                {
                    "matcher": "write_file|edit_file",
                    "hooks": [
                        {
                            "type": "command",
                            "command": f"{py_exe} ./scripts/hook_guard.py",
                            "timeout": 5,
                        }
                    ],
                }
            ]
        }
    }
    _save_json(plugin_dst / "hooks.json", hooks_data)
    (plugin_dst / "scripts").mkdir(parents=True, exist_ok=True)
    shutil.copy2(root / "scripts" / "hook_guard.py", plugin_dst / "scripts" / "hook_guard.py")
    if os.name != "nt":
        os.chmod(plugin_dst / "scripts" / "hook_guard.py", 0o755)
    touched.append(str(plugin_dst / "hooks.json"))

    (plugin_dst / "rules").mkdir(parents=True, exist_ok=True)
    shutil.copy2(root / "rules" / "AGENTS.md", plugin_dst / "rules" / "AGENTS.md")
    touched.append(str(plugin_dst / "rules" / "AGENTS.md"))

    _copy_skill(root, plugin_dst / "skills" / "absentcli")
    touched.append(str(plugin_dst / "skills" / "absentcli"))

    if enable_global:
        # Keep existing standalone skill synced if present, or rely on plugin bundle
        standalone_skill = home / ".gemini" / "config" / "skills" / "absentcli"
        if standalone_skill.is_dir():
            _copy_skill(root, standalone_skill)
        # Refresh any cached MCP tool schema JSONs so updated tool definitions take effect cleanly
        for cache_dir in (
            home / ".gemini" / "antigravity-cli" / "mcp" / "absentcli_amx",
            home / ".gemini" / "antigravity" / "mcp" / "absentcli_amx",
        ):
            if cache_dir.is_dir():
                for jf in cache_dir.glob("*.json"):
                    try:
                        jf.unlink()
                    except OSError:
                        pass
        cfg_p = home / ".gemini" / "config" / "config.json"
        if cfg_p.parent.is_dir():
            cfg = _load_json(cfg_p)
            cfg.setdefault("plugins", {})["absentcli"] = {"enabled": True}
            _save_json(cfg_p, cfg)
            touched.append(str(cfg_p))
        agy_bin = shutil.which("agy")
        if agy_bin and home == Path.home():
            subprocess.run([agy_bin, "plugin", "enable", "absentcli"], capture_output=True, text=True)
    return touched


def install_targets(
    targets: Optional[List[str]] = None,
    home: Optional[Path] = None,
    workspace: Optional[Path] = None,
    uninstall: bool = False,
    amx_command: Optional[str] = None,
) -> Dict[str, Any]:
    root = repo_root()
    h = home or Path.home()
    amx_cmd = amx_command or resolve_amx_command(root)
    rules_body = load_rules_body(root)

    if targets is None or targets == ["auto"]:
        chosen = [] if workspace and targets is None else detect_available_targets(h)
    elif "all" in targets:
        chosen = list(SUPPORTED_TARGETS)
    else:
        chosen = []
        for t in targets:
            tl = t.strip().lower()
            if not tl:
                continue
            if tl == "agy":
                tl = "antigravity"
            if tl not in SUPPORTED_TARGETS:
                raise ValueError(f"Unknown CLI target '{t}'. Supported: auto, all, {', '.join(SUPPORTED_TARGETS)}")
            if tl not in chosen:
                chosen.append(tl)

    report: Dict[str, Any] = {
        "action": "uninstall" if uninstall else "install",
        "amxCommand": amx_cmd,
        "targets": {},
    }

    for tgt in chosen:
        files: List[str] = []
        if tgt == "antigravity":
            p_dir = h / ".gemini" / "config" / "plugins" / "absentcli"
            if uninstall:
                if p_dir.exists():
                    shutil.rmtree(p_dir)
                    files.append(str(p_dir))
                cfg_p = h / ".gemini" / "config" / "config.json"
                if cfg_p.is_file():
                    cfg = _load_json(cfg_p)
                    if isinstance(cfg.get("plugins"), dict) and "absentcli" in cfg["plugins"]:
                        cfg["plugins"].pop("absentcli", None)
                        _save_json(cfg_p, cfg)
                        files.append(str(cfg_p))
            else:
                files.extend(_install_antigravity_plugin(root, p_dir, amx_cmd, h, enable_global=True))

        elif tgt == "claude":
            sk = h / ".claude" / "skills" / "absentcli"
            md = h / ".claude" / "CLAUDE.md"
            cj = h / ".claude.json"
            if uninstall:
                if sk.exists():
                    shutil.rmtree(sk)
                    files.append(str(sk))
                if _remove_marked_block(md):
                    files.append(str(md))
                if cj.is_file():
                    d = _load_json(cj)
                    if isinstance(d.get("mcpServers"), dict) and "amx" in d["mcpServers"]:
                        d["mcpServers"].pop("amx", None)
                        _save_json(cj, d)
                        files.append(str(cj))
            else:
                _copy_skill(root, sk)
                _upsert_marked_block(md, rules_body)
                d = _load_json(cj)
                d.setdefault("mcpServers", {})["amx"] = {"type": "stdio", "command": amx_cmd, "args": ["mcp"]}
                _save_json(cj, d)
                files.extend([str(sk), str(md), str(cj)])

        elif tgt == "codex":
            sk = h / ".codex" / "skills" / "absentcli"
            md = h / ".codex" / "AGENTS.md"
            tm = h / ".codex" / "config.toml"
            if uninstall:
                if sk.exists():
                    shutil.rmtree(sk)
                    files.append(str(sk))
                if _remove_marked_block(md):
                    files.append(str(md))
                if _remove_marked_block(tm, TOML_START, TOML_END):
                    files.append(str(tm))
            else:
                _copy_skill(root, sk)
                _upsert_marked_block(md, rules_body)
                cmd_escaped = amx_cmd.replace("\\", "\\\\").replace('"', '\\"')
                toml_block = f'[mcp_servers.amx]\ncommand = "{cmd_escaped}"\nargs = ["mcp"]'
                _upsert_marked_block(tm, toml_block, TOML_START, TOML_END)
                files.extend([str(sk), str(md), str(tm)])

        elif tgt == "gemini":
            sk = h / ".gemini" / "skills" / "absentcli"
            md = h / ".gemini" / "GEMINI.md"
            sj = h / ".gemini" / "settings.json"
            if uninstall:
                if sk.exists():
                    shutil.rmtree(sk)
                    files.append(str(sk))
                if _remove_marked_block(md):
                    files.append(str(md))
                if sj.is_file():
                    d = _load_json(sj)
                    if isinstance(d.get("mcpServers"), dict) and "amx" in d["mcpServers"]:
                        d["mcpServers"].pop("amx", None)
                        _save_json(sj, d)
                        files.append(str(sj))
            else:
                _copy_skill(root, sk)
                _upsert_marked_block(md, rules_body)
                d = _load_json(sj)
                d.setdefault("mcpServers", {})["amx"] = {"command": amx_cmd, "args": ["mcp"]}
                _save_json(sj, d)
                files.extend([str(sk), str(md), str(sj)])

        elif tgt == "cursor":
            mdc = h / ".cursor" / "rules" / "absentcli.mdc"
            mj = h / ".cursor" / "mcp.json"
            if uninstall:
                if mdc.is_file():
                    mdc.unlink()
                    files.append(str(mdc))
                if mj.is_file():
                    d = _load_json(mj)
                    if isinstance(d.get("mcpServers"), dict) and "amx" in d["mcpServers"]:
                        d["mcpServers"].pop("amx", None)
                        _save_json(mj, d)
                        files.append(str(mj))
            else:
                mdc.parent.mkdir(parents=True, exist_ok=True)
                mdc_content = (
                    "---\n"
                    "description: Mandatory absentcli (amx) tool routing rules for AbsentMotion and Alight Motion XML.\n"
                    "alwaysApply: true\n"
                    "---\n\n"
                    + rules_body
                    + "\n"
                )
                mdc.write_text(mdc_content, encoding="utf-8")
                d = _load_json(mj)
                d.setdefault("mcpServers", {})["amx"] = {"command": amx_cmd, "args": ["mcp"]}
                _save_json(mj, d)
                files.extend([str(mdc), str(mj)])

        elif tgt == "opencode":
            base = h / ".config" / "opencode"
            sk = base / "skills" / "absentcli"
            md = base / "AGENTS.md"
            oj = base / "opencode.json"
            if uninstall:
                if sk.exists():
                    shutil.rmtree(sk)
                    files.append(str(sk))
                if _remove_marked_block(md):
                    files.append(str(md))
                if oj.is_file():
                    d = _load_json(oj)
                    if isinstance(d.get("mcp"), dict) and "amx" in d["mcp"]:
                        d["mcp"].pop("amx", None)
                        _save_json(oj, d)
                        files.append(str(oj))
            else:
                _copy_skill(root, sk)
                _upsert_marked_block(md, rules_body)
                d = _load_json(oj)
                d.setdefault("$schema", "https://opencode.ai/config.json")
                d.setdefault("mcp", {})["amx"] = {"type": "local", "command": [amx_cmd, "mcp"], "enabled": True}
                _save_json(oj, d)
                files.extend([str(sk), str(md), str(oj)])

        elif tgt == "windsurf":
            base = h / ".codeium" / "windsurf"
            md = base / "memories" / "global_rules.md"
            mj = base / "mcp_config.json"
            if uninstall:
                if _remove_marked_block(md):
                    files.append(str(md))
                if mj.is_file():
                    d = _load_json(mj)
                    if isinstance(d.get("mcpServers"), dict) and "amx" in d["mcpServers"]:
                        d["mcpServers"].pop("amx", None)
                        _save_json(mj, d)
                        files.append(str(mj))
            else:
                _upsert_marked_block(md, rules_body)
                d = _load_json(mj)
                d.setdefault("mcpServers", {})["amx"] = {"command": amx_cmd, "args": ["mcp"]}
                _save_json(mj, d)
                files.extend([str(md), str(mj)])

        report["targets"][tgt] = files

    if workspace is not None:
        ws = Path(workspace).resolve()
        ws_files: List[str] = []
        ws_plugin = ws / ".agents" / "plugins" / "absentcli"
        ws_agents = ws / "AGENTS.md"
        ws_claude = ws / "CLAUDE.md"
        ws_gemini = ws / "GEMINI.md"
        ws_mcp = ws / ".mcp.json"
        ws_cursor = ws / ".cursor" / "rules" / "absentcli.mdc"
        ws_copilot = ws / ".github" / "copilot-instructions.md"
        if uninstall:
            if ws_plugin.exists():
                shutil.rmtree(ws_plugin)
                ws_files.append(str(ws_plugin))
            for mf in (ws_agents, ws_claude, ws_gemini, ws_copilot):
                if _remove_marked_block(mf):
                    ws_files.append(str(mf))
            if ws_cursor.is_file():
                ws_cursor.unlink()
                ws_files.append(str(ws_cursor))
            if ws_mcp.is_file():
                d = _load_json(ws_mcp)
                if isinstance(d.get("mcpServers"), dict) and "amx" in d["mcpServers"]:
                    d["mcpServers"].pop("amx", None)
                    _save_json(ws_mcp, d)
                    ws_files.append(str(ws_mcp))
        else:
            ws.mkdir(parents=True, exist_ok=True)
            ws_files.extend(_install_antigravity_plugin(root, ws_plugin, amx_cmd, h, enable_global=False))
            for mf in (ws_agents, ws_claude, ws_gemini, ws_copilot):
                _upsert_marked_block(mf, rules_body)
                ws_files.append(str(mf))
            ws_cursor.parent.mkdir(parents=True, exist_ok=True)
            ws_cursor.write_text(
                "---\ndescription: Mandatory absentcli (amx) tool routing rules.\nalwaysApply: true\n---\n\n"
                + rules_body + "\n",
                encoding="utf-8",
            )
            ws_files.append(str(ws_cursor))
            d = _load_json(ws_mcp)
            d.setdefault("mcpServers", {})["amx"] = {"command": amx_cmd, "args": ["mcp"]}
            _save_json(ws_mcp, d)
            ws_files.append(str(ws_mcp))
        report["workspace"] = {"path": str(ws), "files": ws_files}

    return report
