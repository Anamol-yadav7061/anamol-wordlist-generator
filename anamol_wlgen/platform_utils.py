"""Cross-platform OS detection, safe paths, filename sanitization, and compiler lookup."""

from __future__ import annotations

import os
import platform
import re
import shutil
import sys
from pathlib import Path
from typing import Optional

FOLDER_NAME = "ANAMOL Wordlist"

_INVALID_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def is_termux() -> bool:
    prefix = os.environ.get("PREFIX", "")
    return "com.termux" in prefix or os.path.isdir("/data/data/com.termux/files/usr")


def is_windows() -> bool:
    return os.name == "nt"


def is_macos() -> bool:
    return sys.platform == "darwin"


def is_wsl() -> bool:
    if is_windows():
        return False
    try:
        return "microsoft" in platform.release().lower()
    except OSError:
        return False


def os_label() -> str:
    if is_termux():
        return f"Android (Termux) {platform.machine()}"
    if is_windows():
        return f"Windows {platform.release()} ({platform.machine()})"
    if is_macos():
        return f"macOS {platform.mac_ver()[0]} ({platform.machine()})"
    if is_wsl():
        return f"Linux/WSL {platform.release()} ({platform.machine()})"
    return f"{platform.system()} {platform.release()} ({platform.machine()})"


def get_downloads_dir() -> Path:
    """Return the best writable Downloads directory across all platforms."""
    home = Path.home()
    candidates: list[Path] = []

    if is_termux():
        candidates.extend([
            home / "storage" / "downloads",
            home / "storage" / "shared" / "Download",
            Path("/sdcard/Download"),
            home,
        ])
    elif is_windows():
        user_profile = os.environ.get("USERPROFILE")
        if user_profile:
            candidates.append(Path(user_profile) / "Downloads")
        candidates.append(home / "Downloads")
        candidates.append(home)
    else:
        xdg = os.environ.get("XDG_DOWNLOAD_DIR")
        if xdg:
            candidates.append(Path(os.path.expandvars(xdg)))
        candidates.extend([
            home / "Downloads",
            home,
        ])

    for cand in candidates:
        try:
            if cand.exists() and cand.is_dir() and os.access(cand, os.W_OK):
                return cand
        except OSError:
            continue
    return Path.cwd()


def get_default_output_dir() -> Path:
    """Return default output directory (created lazily when writing)."""
    return get_downloads_dir() / FOLDER_NAME


def get_cache_dir() -> Path:
    """Return a user-writable cache directory for compiled native binary."""
    if is_windows():
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
        return Path(base) / "anamol-wlgen" / "cache"
    xdg = os.environ.get("XDG_CACHE_HOME")
    if xdg:
        return Path(xdg) / "anamol-wlgen"
    return Path.home() / ".cache" / "anamol-wlgen"


def get_temp_dir() -> Path:
    """Return a safe temp directory (respects Termux $TMPDIR)."""
    import tempfile
    env_tmp = os.environ.get("TMPDIR") or os.environ.get("TEMP") or os.environ.get("TMP")
    if env_tmp and os.path.isdir(env_tmp) and os.access(env_tmp, os.W_OK):
        return Path(env_tmp)
    return Path(tempfile.gettempdir())


def sanitize_filename(name: str, fallback: str = "wordlist") -> str:
    """Make a target name safe for Windows, macOS, Linux, and Android filesystems."""
    clean = _INVALID_FILENAME_RE.sub("_", name.strip())
    clean = re.sub(r"\s+", "_", clean)
    clean = clean.strip("._ ")
    if not clean:
        clean = fallback
    if clean.upper().split(".")[0] in _WINDOWS_RESERVED:
        clean = f"wl_{clean}"
    return clean[:64]


def find_cpp_compiler() -> Optional[str]:
    """Locate an available C++ compiler without installing anything."""
    candidates = ["g++", "clang++", "c++"]
    if is_windows():
        candidates.extend(["x86_64-w64-mingw32-g++", "cl"])
    for name in candidates:
        path = shutil.which(name)
        if path:
            return path
    return None


def find_cpp_source() -> Optional[Path]:
    """Locate native/generator.cpp across editable, installed, and bundled layouts."""
    pkg_dir = Path(__file__).resolve().parent
    candidates = [
        pkg_dir / "native" / "generator.cpp",
        pkg_dir.parent / "native" / "generator.cpp",
        Path.home() / ".local" / "share" / "anamol-wlgen" / "native" / "generator.cpp",
    ]
    if is_windows():
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            candidates.append(Path(local_app) / "anamol-wlgen" / "native" / "generator.cpp")
    for p in candidates:
        if p.is_file():
            return p
    return None


def get_free_space_bytes(path: Path) -> Optional[int]:
    """Return free disk bytes at path (or nearest existing parent)."""
    cur = path.resolve()
    while not cur.exists() and cur != cur.parent:
        cur = cur.parent
    try:
        return shutil.disk_usage(cur).free
    except OSError:
        return None


def format_bytes(num_bytes: float) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    val = float(max(0.0, num_bytes))
    for unit in units:
        if val < 1024.0 or unit == units[-1]:
            if unit == "B":
                return f"{int(val)} B"
            return f"{val:.2f} {unit}"
        val /= 1024.0
    return f"{val:.2f} TB"


def parse_size(size_str: str) -> int:
    """Parse human-readable size strings like '500MB', '2GB', '100K' into bytes."""
    s = size_str.strip().upper().replace(" ", "")
    if not s or s == "0":
        return 0
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(B|K|KB|M|MB|G|GB|T|TB)?", s)
    if not m:
        raise ValueError(f"Invalid size specification: {size_str!r} (examples: 50MB, 2GB, 0)")
    val = float(m.group(1))
    unit = m.group(2) or "B"
    mult = {
        "B": 1,
        "K": 1024,
        "KB": 1024,
        "M": 1024 ** 2,
        "MB": 1024 ** 2,
        "G": 1024 ** 3,
        "GB": 1024 ** 3,
        "T": 1024 ** 4,
        "TB": 1024 ** 4,
    }[unit]
    return int(val * mult)


def enable_windows_vt() -> bool:
    """Enable ANSI Virtual Terminal colors on Windows 10+ consoles safely."""
    if not is_windows():
        return True
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


def ensure_utf8_stdio() -> None:
    """Avoid UnicodeEncodeError on Windows cp1252 terminals."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
