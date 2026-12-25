#!/usr/bin/env bash
# =============================================================================
# ANAMOL WORDLIST GENERATOR — Universal POSIX Installer
# Termux (Android) | Kali / Ubuntu / Debian / Fedora / Arch / Alpine | macOS | WSL
#
#   bash install.sh
#   curl -fsSL https://raw.githubusercontent.com/Anamol-yadav7061/anamol-wordlist-generator/main/install.sh | bash
#
# Safe: no silent sudo/pkg installs, no rm -rf, no hardcoded /sdcard or $PREFIX.
# =============================================================================
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-.}")" && pwd)"
CLEANUP_DIR=""

cleanup() {
    if [ -n "$CLEANUP_DIR" ] && [ -d "$CLEANUP_DIR" ]; then
        rm -rf "$CLEANUP_DIR"
    fi
}
trap cleanup EXIT

if [ ! -f "$DIR/bootstrap.py" ]; then
    BASE="${ANAMOL_BASE_URL:-https://raw.githubusercontent.com/Anamol-yadav7061/anamol-wordlist-generator/main}"
    CLEANUP_DIR="$(mktemp -d)"
    DIR="$CLEANUP_DIR"
    FILES=(
        bootstrap.py pyproject.toml README.md LICENSE
        anamol_wlgen/native/generator.cpp
        anamol_wlgen/__init__.py
        anamol_wlgen/__main__.py
        anamol_wlgen/cli.py
        anamol_wlgen/engine.py
        anamol_wlgen/generator.py
        anamol_wlgen/interactive.py
        anamol_wlgen/platform_utils.py
        anamol_wlgen/theme.py
        anamol_wlgen/transforms.py
        anamol_wlgen/utils_ops.py
    )
    echo "📥 Downloading anamol-wordlist-generator..."
    for f in "${FILES[@]}"; do
        mkdir -p "$DIR/$(dirname "$f")"
        if command -v curl >/dev/null 2>&1; then
            curl -fsSL "$BASE/$f" -o "$DIR/$f"
        elif command -v wget >/dev/null 2>&1; then
            wget -qO "$DIR/$f" "$BASE/$f"
        else
            echo "❌ curl or wget is required (or clone the repo and run bash install.sh)."
            exit 1
        fi
    done
fi

echo "⚡ ANAMOL WORDLIST GENERATOR — Cross-Platform Installer"
echo "🖥️  OS: $(uname -s) $(uname -m)"

if command -v python3 >/dev/null 2>&1; then
    PYTHON="python3"
elif command -v python >/dev/null 2>&1; then
    PYTHON="python"
else
    echo "❌ Python 3.9+ not found."
    echo "   Install Python manually:"
    echo "     Termux        : pkg install python"
    echo "     Debian/Kali   : sudo apt install python3"
    echo "     macOS (brew)  : brew install python"
    exit 1
fi

"$PYTHON" "$DIR/bootstrap.py"

if ! command -v g++ >/dev/null 2>&1 && ! command -v clang++ >/dev/null 2>&1 && ! command -v c++ >/dev/null 2>&1; then
    echo ""
    echo "💡 Tip: Install a C++ compiler for ultra-fast native generation (optional):"
    echo "     Termux        : pkg install clang"
    echo "     Debian/Kali   : sudo apt install g++"
    echo "     Fedora        : sudo dnf install gcc-c++"
    echo "     Arch          : sudo pacman -S gcc"
    echo "     macOS         : xcode-select --install"
    echo "   After installing, run: wlgen doctor --compile"
fi
