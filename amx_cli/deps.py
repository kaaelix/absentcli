from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .effects_db import REPO_ROOT, find_upstream_dir

CACHE_DIR = Path.home() / ".cache" / "amx"
AI_VENV_DIR = CACHE_DIR / "venv"

SYSTEM_TOOL_MAP: Dict[str, str] = {
    "ffmpeg": "ffmpeg",
    "ffprobe": "ffmpeg",
    "clang++": "clang",
    "clang-cl": "clang",
    "g++": "g++",
    "cmake": "cmake",
    "ninja": "ninja-build",
    "fc-list": "fontconfig",
    "fc-cache": "fontconfig",
    "pkg-config": "pkg-config",
    "patchelf": "patchelf",
    "git": "git",
}

WIN_WINGET_MAP: Dict[str, str] = {
    "ffmpeg": "Gyan.FFmpeg",
    "clang": "LLVM.LLVM",
    "cmake": "Kitware.CMake",
    "ninja-build": "Ninja-build.Ninja",
    "git": "Git.Git",
    "ccache": "ccache.ccache",
}

WIN_CHOCO_MAP: Dict[str, str] = {
    "ffmpeg": "ffmpeg",
    "clang": "llvm",
    "cmake": "cmake",
    "ninja-build": "ninja",
    "git": "git",
    "ccache": "ccache",
}

WIN_SCOOP_MAP: Dict[str, str] = {
    "ffmpeg": "ffmpeg",
    "clang": "llvm",
    "cmake": "cmake",
    "ninja-build": "ninja",
    "git": "git",
    "ccache": "ccache",
}

CORE_WIN_PACKAGES: List[str] = ["ffmpeg"]
BUILD_WIN_PACKAGES: List[str] = ["clang", "cmake", "ninja-build", "git", "ccache"]

CORE_APT_PACKAGES: List[str] = [
    "ffmpeg",
    "fontconfig",
    "fonts-dejavu-core",
    "python3-pil",
    "python3-venv",
]

BUILD_APT_PACKAGES: List[str] = [
    "clang",
    "g++",
    "ccache",
    "cmake",
    "ninja-build",
    "git",
    "pkg-config",
    "curl",
    "ca-certificates",
    "xz-utils",
    "file",
    "patchelf",
    "binutils",
    "libfontconfig-dev",
    "libfreetype-dev",
    "fontconfig",
    "fonts-dejavu-core",
    "python3-pil",
    "python3-venv",
]

AI_PROFILES: Dict[str, Dict[str, Any]] = {
    "cutout": {
        "import": "rembg",
        "packages": ["rembg[cpu]", "onnxruntime", "pillow"],
        "desc": "AI neural subject cutout (rembg)",
    },
    "transcribe": {
        "import": "faster_whisper",
        "packages": ["faster-whisper"],
        "desc": "AI speech-to-text auto-caption (faster-whisper)",
    },
    "face": {
        "import": "cv2",
        "packages": ["opencv-python-headless", "numpy"],
        "desc": "AI auto face detection, lock-on tracking & object inpainting (OpenCV)",
    },
    "inpaint": {
        "import": "cv2",
        "packages": ["opencv-python-headless", "numpy"],
        "desc": "Object/watermark removal & inpainting (OpenCV Telea/NS)",
    },
}


def auto_install_enabled(flag: bool = False) -> bool:
    if flag:
        return True
    return os.environ.get("AMX_AUTO_INSTALL", "").strip().lower() in ("1", "true", "yes", "on")


def _sudo_prefix() -> List[str]:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return []
    if shutil.which("sudo"):
        return ["sudo"]
    return []


def install_system_packages(apt_packages: List[str]) -> List[str]:
    """Install system packages on demand via apt-get (Linux), winget/choco/scoop (Windows), or brew (macOS)."""
    pkgs = list(dict.fromkeys(p for p in apt_packages if p))
    if not pkgs:
        return []

    if os.name == "nt":
        installed: List[str] = []
        if shutil.which("winget"):
            for p in pkgs:
                wid = WIN_WINGET_MAP.get(p)
                if not wid:
                    continue
                print(f"[amx setup] Installing {wid} via winget ...", file=sys.stderr)
                subprocess.run(
                    ["winget", "install", "--id", wid, "-e", "--accept-package-agreements", "--accept-source-agreements"],
                    check=True,
                )
                installed.append(wid)
            return installed
        if shutil.which("choco"):
            mapped = [WIN_CHOCO_MAP[p] for p in pkgs if p in WIN_CHOCO_MAP]
            if mapped:
                print(f"[amx setup] Installing via choco: {' '.join(mapped)}", file=sys.stderr)
                subprocess.run(["choco", "install", "-y"] + mapped, check=True)
            return mapped
        if shutil.which("scoop"):
            mapped = [WIN_SCOOP_MAP[p] for p in pkgs if p in WIN_SCOOP_MAP]
            if mapped:
                print(f"[amx setup] Installing via scoop: {' '.join(mapped)}", file=sys.stderr)
                subprocess.run(["scoop", "install"] + mapped, check=True)
            return mapped
        raise RuntimeError(
            f"No Windows package manager (winget, choco, or scoop) found for {pkgs}. "
            "Install manually (e.g. `winget install Gyan.FFmpeg`) and restart your terminal."
        )

    env = dict(os.environ)
    env["DEBIAN_FRONTEND"] = "noninteractive"

    if shutil.which("apt-get"):
        prefix = _sudo_prefix()
        print(f"[amx setup] Installing system packages via apt-get: {' '.join(pkgs)}", file=sys.stderr)
        subprocess.run(prefix + ["apt-get", "update", "-qq"], check=True, env=env)
        subprocess.run(
            prefix + ["apt-get", "install", "-y", "--no-install-recommends"] + pkgs,
            check=True,
            env=env,
        )
        return pkgs

    if shutil.which("brew"):
        print(f"[amx setup] Installing packages via brew: {' '.join(pkgs)}", file=sys.stderr)
        subprocess.run(["brew", "install"] + pkgs, check=True)
        return pkgs

    raise RuntimeError(
        f"Unsupported package manager for automatic install of {pkgs}. Please install them manually."
    )


def ensure_system_tool(name: str, auto_install: bool = False) -> str:
    """Return path to system binary, auto-installing it on demand if enabled."""
    found = shutil.which(name)
    if found:
        return found

    apt_pkg = SYSTEM_TOOL_MAP.get(name, name)
    if auto_install_enabled(auto_install):
        install_system_packages([apt_pkg])
        found = shutil.which(name)
        if found:
            return found

    if os.name == "nt":
        wid = WIN_WINGET_MAP.get(apt_pkg, apt_pkg)
        manual = f"amx setup --core   (or: winget install {wid})"
    else:
        manual = f"./amx setup --core   (or: apt-get install -y {apt_pkg})"
    raise RuntimeError(
        f"Required system tool '{name}' is not installed.\n"
        f"  Auto-install on demand : re-run with --auto-install (or set AMX_AUTO_INSTALL=1)\n"
        f"  Or install now         : {manual}"
    )


def _venv_python() -> Path:
    if os.name == "nt":
        return AI_VENV_DIR / "Scripts" / "python.exe"
    return AI_VENV_DIR / "bin" / "python"


def _render_bin_path() -> Path:
    return REPO_ROOT / "build" / ("amx_render.exe" if os.name == "nt" else "amx_render")


def _can_import(python_exe: str, mod_name: str) -> bool:
    try:
        res = subprocess.run(
            [python_exe, "-c", f"import {mod_name}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )
        return res.returncode == 0
    except Exception:
        return False


def find_python_with_module(mod_name: str) -> Optional[str]:
    """Return interpreter path that can import `mod_name` (checks current python first, then ~/.cache/amx/venv)."""
    if _can_import(sys.executable, mod_name):
        return sys.executable
    vpy = _venv_python()
    if vpy.is_file() and _can_import(str(vpy), mod_name):
        return str(vpy)
    return None


def _ensure_ai_venv() -> Path:
    vpy = _venv_python()
    if vpy.is_file():
        return vpy

    AI_VENV_DIR.parent.mkdir(parents=True, exist_ok=True)
    print(f"[amx setup] Creating isolated AI venv at {AI_VENV_DIR} ...", file=sys.stderr)
    res = subprocess.run([sys.executable, "-m", "venv", str(AI_VENV_DIR)], stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        # On minimal Debian/Ubuntu, python3-venv may be missing -> auto-install it and retry
        if shutil.which("apt-get"):
            shutil.rmtree(AI_VENV_DIR, ignore_errors=True)
            ver = f"{sys.version_info.major}.{sys.version_info.minor}"
            install_system_packages([f"python{ver}-venv", "python3-venv"])
            subprocess.run([sys.executable, "-m", "venv", str(AI_VENV_DIR)], check=True)
        else:
            raise RuntimeError(f"Failed to create venv at {AI_VENV_DIR}: {res.stderr.strip()}")
    return vpy


def ensure_ai_module(profile: str, auto_install: bool = False) -> str:
    """Ensure an optional AI feature module is importable; auto-install into ~/.cache/amx/venv if enabled."""
    key = profile.strip().lower()
    if key not in AI_PROFILES:
        raise ValueError(f"Unknown AI profile '{profile}'. Available: {', '.join(AI_PROFILES.keys())}")
    spec = AI_PROFILES[key]
    mod_name = spec["import"]

    py = find_python_with_module(mod_name)
    if py:
        return py

    if not auto_install_enabled(auto_install):
        raise RuntimeError(
            f"Optional AI dependency '{mod_name}' ({spec['desc']}) is not installed.\n"
            f"  Auto-install on demand : re-run with --auto-install (or set AMX_AUTO_INSTALL=1)\n"
            f"  Or install now         : ./amx setup --ai {key}"
        )

    vpy = _ensure_ai_venv()
    pkgs = spec["packages"]
    print(f"[amx setup] Installing AI profile '{key}' ({', '.join(pkgs)}) into {AI_VENV_DIR} ...", file=sys.stderr)
    subprocess.run([str(vpy), "-m", "pip", "install", "--quiet", "--upgrade", "pip"], check=True)
    subprocess.run([str(vpy), "-m", "pip", "install", "--no-cache-dir"] + pkgs, check=True)

    if not _can_import(str(vpy), mod_name):
        raise RuntimeError(f"Installed {pkgs} but importing '{mod_name}' still failed.")
    return str(vpy)


def _disk_free_gb(path: Path) -> float:
    usage = shutil.disk_usage(str(path))
    return round(usage.free / (1024 ** 3), 2)


def _ram_total_gb() -> Optional[float]:
    if os.name == "nt":
        try:
            class _MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            st = _MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):  # type: ignore[attr-defined]
                return round(st.ullTotalPhys / (1024 ** 3), 2)
        except Exception:
            return None
    meminfo = Path("/proc/meminfo")
    if not meminfo.is_file():
        return None
    for ln in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
        if ln.startswith("MemTotal:"):
            kb = int(ln.split()[1])
            return round(kb / (1024 ** 2), 2)
    return None


def check_environment() -> Dict[str, Any]:
    """Audit system tools, AI modules, upstream repo, native renderer binary, and disk space."""
    if os.name == "nt":
        tool_list = ("ffmpeg", "ffprobe", "clang-cl", "cl", "cmake", "ninja", "git", "winget")
        cmd_prefix = "amx"
    else:
        tool_list = ("ffmpeg", "ffprobe", "clang++", "g++", "cmake", "ninja", "fc-list", "pkg-config", "git")
        cmd_prefix = "./amx"
    sys_tools = {t: bool(shutil.which(t)) for t in tool_list}
    py_core = {
        "PIL": find_python_with_module("PIL") is not None,
        "numpy": find_python_with_module("numpy") is not None,
    }
    ai_mods = {
        name: {
            "installed": find_python_with_module(spec["import"]) is not None,
            "module": spec["import"],
            "desc": spec["desc"],
            "installCmd": f"{cmd_prefix} setup --ai {name}",
        }
        for name, spec in AI_PROFILES.items()
    }

    upstream_ok = False
    upstream_path = None
    try:
        up = find_upstream_dir()
        upstream_ok = (up / "shared" / "assets" / "effects").is_dir()
        upstream_path = str(up)
    except Exception:
        pass

    render_bin = _render_bin_path()
    effects_txt = REPO_ROOT / "build" / "effects.txt"
    disk_gb = _disk_free_gb(REPO_ROOT)

    warnings: List[str] = []
    if not sys_tools["ffmpeg"]:
        warnings.append(f"ffmpeg is missing (needed for video render/beats/prep-video/smooth/audio-fx). Run: {cmd_prefix} setup --core")
    if not render_bin.is_file():
        warnings.append(f"Native binary {render_bin.name} is not built yet.")
        if disk_gb < 15.0:
            warnings.append(
                f"Only {disk_gb} GB free disk. Building Skia from source needs ~12-15 GB free "
                "(build on a larger machine/Colab/Codespace or free space first)."
            )

    return {
        "platform": f"{platform.system()} ({platform.machine()})",
        "repoRoot": str(REPO_ROOT),
        "aiVenv": str(AI_VENV_DIR),
        "aiVenvExists": _venv_python().is_file(),
        "diskFreeGb": disk_gb,
        "ramTotalGb": _ram_total_gb(),
        "upstream": {"ready": upstream_ok, "path": upstream_path},
        "nativeRenderer": {
            "binaryReady": render_bin.is_file(),
            "binaryPath": str(render_bin),
            "effectsBundleReady": effects_txt.is_file(),
        },
        "systemTools": sys_tools,
        "pythonCore": py_core,
        "aiModules": ai_mods,
        "warnings": warnings,
    }


def run_setup(
    core: bool = False,
    build_tools: bool = False,
    ai_target: Optional[str] = None,
) -> Dict[str, Any]:
    """Run requested setup actions and return updated environment status."""
    actions: List[str] = []
    if core:
        if os.name == "nt":
            install_system_packages(CORE_WIN_PACKAGES)
            if find_python_with_module("PIL") is None:
                subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "pillow"], check=True)
            actions.append("installed core Windows tools (ffmpeg + pillow)")
        else:
            install_system_packages(CORE_APT_PACKAGES)
            actions.append("installed core system packages (ffmpeg, fontconfig, pillow, venv)")
    if build_tools:
        if os.name == "nt":
            install_system_packages(BUILD_WIN_PACKAGES)
            actions.append("installed Windows C++20/Skia build tools (LLVM clang-cl, cmake, ninja, git, ccache)")
        else:
            install_system_packages(BUILD_APT_PACKAGES)
            actions.append("installed C++20/Skia build toolchain")
    if ai_target:
        targets = list(AI_PROFILES.keys()) if ai_target == "all" else [ai_target]
        for t in targets:
            ensure_ai_module(t, auto_install=True)
            actions.append(f"installed AI profile '{t}'")

    status = check_environment()
    status["actionsPerformed"] = actions
    return status
