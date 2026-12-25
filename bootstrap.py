#!/usr/bin/env python3
"""Cross-platform user-space bootstrap installer for ANAMOL Wordlist Generator.

Works on Termux (Android), Linux (Debian/Kali/Ubuntu/Fedora/Arch/Alpine), macOS, WSL, and Windows.
Never runs sudo or installs system packages.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PKG_SRC = ROOT / "anamol_wlgen"


def _install_dirs() -> tuple[Path, Path]:
    if os.name == "nt":
        local_app = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        base = local_app / "anamol-wlgen"
        return base, base / "bin"
    prefix = os.environ.get("PREFIX", "")
    if "com.termux" in prefix:
        p = Path(prefix)
        return p / "share" / "anamol-wlgen", p / "bin"
    home = Path.home()
    return home / ".local" / "share" / "anamol-wlgen", home / ".local" / "bin"


def _copy_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


def _write_launchers(install_dir: Path, bin_dir: Path) -> None:
    bin_dir.mkdir(parents=True, exist_ok=True)
    py = sys.executable

    for cmd in ("wlgen", "anamol-wlgen"):
        if os.name == "nt":
            bat = bin_dir / f"{cmd}.cmd"
            bat.write_text(
                f'@echo off\r\nset "PYTHONPATH={install_dir};%PYTHONPATH%"\r\n'
                f'"{py}" -m anamol_wlgen %*\r\n',
                encoding="utf-8",
            )
        else:
            launcher = bin_dir / cmd
            launcher.write_text(
                "#!/usr/bin/env sh\n"
                f'PYTHONPATH="{install_dir}${{PYTHONPATH:+:$PYTHONPATH}}" '
                f'exec "{py}" -m anamol_wlgen "$@"\n',
                encoding="utf-8",
            )
            os.chmod(launcher, 0o755)


def main() -> int:
    if sys.version_info < (3, 9):
        print(f"[-] Python 3.9+ required (found {sys.version.split()[0]}).")
        return 1

    if not PKG_SRC.is_dir():
        print(f"[-] Package directory missing: {PKG_SRC}")
        return 1

    install_dir, bin_dir = _install_dirs()
    install_dir.mkdir(parents=True, exist_ok=True)

    _copy_tree(PKG_SRC, install_dir / "anamol_wlgen")
    _write_launchers(install_dir, bin_dir)

    print(f"[+] Installed files to : {install_dir}")
    print(f"[+] Installed commands : {bin_dir / 'wlgen'}, {bin_dir / 'anamol-wlgen'}")

    # Optional compile step (does not install any packages)
    sys.path.insert(0, str(install_dir))
    try:
        from anamol_wlgen.engine import compile_cpp_engine
        bin_path, err = compile_cpp_engine(force=True, quiet=False)
        if bin_path:
            print(f"[+] C++17 native engine ready: {bin_path}")
        else:
            print(f"[!] C++ engine skipped ({err})")
            print("    Tool still works on all devices via pure-Python engine!")
    except Exception as exc:
        print(f"[!] Optional C++ compile skipped: {exc}")

    path_env = os.environ.get("PATH", "")
    if str(bin_dir) not in path_env.split(os.pathsep):
        print()
        if os.name == "nt":
            print(f"[!] Add this folder to your Windows PATH:\n    {bin_dir}")
        else:
            print(f'[!] Add this to your shell profile (~/.bashrc or ~/.zshrc):\n    export PATH="{bin_dir}:$PATH"')

    print("\n[+] Done! Run 'wlgen --help' or 'wlgen doctor' to verify.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
