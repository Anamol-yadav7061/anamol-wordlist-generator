# ⚡ ANAMOL Wordlist Generator

A fast, cross-platform **smart wordlist & mask generator** powered by a **C++17 native engine** with an automatic **pure-Python fallback** (zero required dependencies).

Runs smoothly on **Android (Termux)**, **Linux / Kali / Ubuntu / Debian / Fedora / Arch / Alpine**, **macOS**, **WSL**, and **Windows**.

> **Authorized Use Only:** Built for password-strength auditing, security testing, and recovering your own forgotten passwords or encrypted archives (pairs nicely with [`filecrack`](https://github.com/Anamol-yadav7061/filecrack)). Only use against systems and files you own or have explicit permission to test.

---

## ✨ What's New in v2.0 (Fixes & Upgrades over the Original Script)

### Fixed Critical Bugs
- **True cross-platform support** — removed hardcoded Termux `$PREFIX`, `/sdcard`, and `python` paths; works cleanly on Windows, macOS, Linux, Kali, and Termux.
- **No blind package installs** — never runs `pkg install` or `sudo` automatically. Falls back to pure Python if no C++ compiler is installed.
- **Real deduplication** — bounded-memory hash set removes concatenation collisions (`ab`+`c` vs `a`+`bc`) and case-duplicate self-pairs (`Rahul`+`rahul`).
- **Heap-allocated I/O buffer** — replaced the crash-prone 1 MB stack buffer (`char buffer[1048576]`) with a safe heap buffer.
- **No `ARG_MAX` crash** — passes word/number pools via a UTF-8 config file instead of command-line arguments.
- **Full argument & range validation** — fixes `argc < 3` out-of-bounds crash, `min_len > max_len` edge case, silent range truncation, and lost leading zeros (`0000-9999`).
- **Safe filenames & disk guard** — sanitizes Windows-invalid filenames/reserved names (`CON`, `NUL`, etc.) and enforces `--max-size` (default `2GB`) instead of blindly filling storage.
- **Dynamic years** — automatically uses current year range instead of hardcoded `@2024/@2025/@2026`.
- **Clean `Ctrl+C` handling & gzip deadlock protection**.

### Added Features
- **Smart Input Parsers:**
  - **DOB / Dates**: `15/08/1995`, `1995-08-15`, `15081995`, `1995` → extracts `DDMMYYYY`, `DDMMYY`, `MMDDYYYY`, `YYYYMMDD`, `DDMM`, `YYYY`, `YY`, etc.
  - **Phone Numbers**: strips `+91` / spaces / dashes → full digits, 10-digit, `last4/5/6/8`, `first4/6`.
  - **Vehicle / ID / PIN**: cleans tokens & extracts digit slices.
  - **Custom Ranges**: supports zero-padding (`0000-9999`), steps (`0-100:5`), and reversed ranges.
- **Mutations & Depth Control:** `lower`, `UPPER`, `Title`, `sWaP`, `--leet` (`a→@ / 4`, `e→3`, `o→0`, `s→$ / 5`, `t→7`), `--reverse`, and `--depth 1|2|3`.
- **Mode-Aware Logic:** numeric-only mode stops dumping `@2024` spam; words-only mode supports `--no-digits` for pure alphabetic output.
- **Mask / Pattern Generator (`wlgen mask`):** `?l`, `?u`, `?d`, `?s`, `?a`, `?h`, `?H`, and custom `?1` / `?2` charsets (e.g. `Pass?d?d?d?d`).
- **Built-in Wordlist Utilities:** `stats`, `filter`, `merge`, `split`, and `doctor`.
- **Automation & Piping:** full CLI flags, `--stdout`, `--gzip` (`.gz`), `--dry-run`, `--json`, and reusable JSON target profiles (`--save-profile` / `--profile`).
- **English & Hinglish Interactive Mode:** `--lang en` (default) or `--lang hi`.

---

## 📦 Installation

### Android (Termux) / Linux / Kali / macOS / WSL
```bash
git clone https://github.com/Anamol-yadav7061/anamol-wordlist-generator.git
cd anamol-wordlist-generator
bash install.sh
```
Or one-line install:
```bash
curl -fsSL https://raw.githubusercontent.com/Anamol-yadav7061/anamol-wordlist-generator/main/install.sh | bash
```

### Windows (PowerShell)
```powershell
git clone https://github.com/Anamol-yadav7061/anamol-wordlist-generator.git
cd anamol-wordlist-generator
powershell -ExecutionPolicy Bypass -File install.ps1
```
Or double-click `install.bat`!

### Using pip (any OS with Python 3.9+)
```bash
pip install .
```

### Optional: Speed Up with C++17 Native Engine
The tool works out of the box with pure Python. If a C++ compiler (`g++`, `clang++`, `c++`, or MSVC `cl`) is installed, it compiles automatically. To install a compiler manually and enable it:
- **Termux:** `pkg install clang`
- **Debian / Ubuntu / Kali:** `sudo apt install g++`
- **Fedora:** `sudo dnf install gcc-c++`
- **Arch:** `sudo pacman -S gcc`
- **macOS:** `xcode-select --install`
- **Windows:** MinGW-w64 or Visual Studio Build Tools

Then run:
```bash
wlgen doctor --compile
```

---

## 🚀 Usage

### Interactive Wizard
```bash
wlgen                # English
wlgen --lang hi      # Hinglish
```

### Targeted Generation (`wlgen gen` / `wlgen generate`)
```bash
# Mixed smart wordlist with DOB, phone, leet & reverse variants
wlgen gen -m 3 -w Rahul Sharma Delhi --phone "+91 9876543210" --dob "15/08/1995" --leet --reverse -o rahul.txt

# Numeric PINs with zero-padded range
wlgen gen -m 1 --range 0000-9999 -l 50000 -o pins.txt

# Pure words only (no digits), dry-run preview first
wlgen gen -m 2 -w Anamol Cricket India --no-digits --dry-run

# Stream directly to stdout (pipe into another tool)
wlgen gen -m 3 -w admin --nums 123 2026 --stdout | head -n 20

# Compressed gzip output with size safety cap
wlgen gen -m 3 -w Target --dob 2001 --depth 3 --gzip --max-size 500MB -o target.txt.gz

# Save & reuse target profile
wlgen gen -m 3 -w Rahul --dob 1995 --save-profile rahul.wlprofile.json --dry-run
wlgen gen --profile rahul.wlprofile.json -o rahul_list.txt
```

### Mask / Pattern Generator (`wlgen mask`)
```bash
# Placeholders: ?l (a-z), ?u (A-Z), ?d (0-9), ?s (symbols), ?a (all), ?h/?H (hex), ?1/?2 (custom)
wlgen mask "Pass?d?d?d?d" --dry-run
wlgen mask "?u?l?l?l@?d?d" -o pattern.txt
wlgen mask "PIN?1?1?1?1" -1 "012345" --stdout | head
```

### Wordlist Utilities
```bash
wlgen stats mylist.txt
wlgen filter mylist.txt --min-len 8 --require-upper --require-digit --dedup -o strong.txt
wlgen merge list1.txt list2.txt --gzip -o combined.txt.gz
wlgen split big.txt --lines 500000 -o parts/
wlgen doctor
```

---

## 📁 Default Output Location
- **Android (Termux):** `~/storage/downloads/ANAMOL Wordlist/` (or `~/ANAMOL Wordlist/`)
- **Windows:** `%USERPROFILE%\Downloads\ANAMOL Wordlist\`
- **macOS / Linux:** `~/Downloads/ANAMOL Wordlist/` (respects `XDG_DOWNLOAD_DIR`)

Use `-o <path>` or `--stdout` to override anytime.

---

## 🧪 Running Tests
```bash
python3 -m unittest discover -s tests -v
```

---

## License
MIT © 2026 Anamol
