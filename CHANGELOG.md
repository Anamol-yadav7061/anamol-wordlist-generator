# Changelog

## v2.0.0 — 2026-12-25
- Complete cross-platform rebuild for Termux (Android), Linux/Kali, macOS, WSL, and Windows.
- Rewrote C++17 native engine (`anamol_wlgen/native/generator.cpp`) with heap-allocated I/O buffer, config-file input (no `ARG_MAX` limits), real bounded-memory deduplication, mode-aware generation, optional depth-3 combos, mask generator, clean signal handling, and JSON stats output.
- Added pure-Python fallback engine with full parity for systems without a C++ compiler.
- Added smart parsers for phones, flexible DOB/dates, vehicle/ID tokens, zero-padded/stepped/reversed ranges, leet-speak, reverse, and dynamic current-year suffixes.
- Added non-interactive CLI subcommands (`generate`, `mask`, `stats`, `filter`, `merge`, `split`, `doctor`), `--stdout`, `--gzip`, `--max-size`, `--dry-run`, `--json`, and reusable JSON target profiles.
- Added EN/HI interactive wizard, safe filename sanitization, cross-platform installers (`install.sh`, `install.ps1`, `install.bat`, `bootstrap.py`), unit tests, and GitHub Actions CI matrix.
