"""Cross-platform terminal styling (respects NO_COLOR & TTY) and EN/HI i18n strings."""

from __future__ import annotations

import os
import sys

from .platform_utils import enable_windows_vt


class Theme:
    def __init__(self, use_color: bool | None = None) -> None:
        if use_color is None:
            no_color = bool(os.environ.get("NO_COLOR"))
            is_tty = sys.stdout.isatty() and sys.stderr.isatty()
            use_color = (not no_color) and is_tty and enable_windows_vt()
        self.enabled = use_color

    def _wrap(self, code: str, text: str) -> str:
        if not self.enabled:
            return text
        return f"\033[{code}m{text}\033[0m"

    def cyan(self, t: str) -> str:
        return self._wrap("1;36", t)

    def green(self, t: str) -> str:
        return self._wrap("1;32", t)

    def yellow(self, t: str) -> str:
        return self._wrap("1;33", t)

    def blue(self, t: str) -> str:
        return self._wrap("1;34", t)

    def magenta(self, t: str) -> str:
        return self._wrap("1;35", t)

    def red(self, t: str) -> str:
        return self._wrap("1;31", t)

    def dim(self, t: str) -> str:
        return self._wrap("2", t)

    def bold(self, t: str) -> str:
        return self._wrap("1", t)


MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "skip_hint": "(Press ENTER to skip any question)",
        "mode_prompt": "What do you want to do?",
        "mode_1": "Numeric only (Phone slices, PINs, Dates, Ranges)",
        "mode_2": "Words only (Names, Surnames, Cities, Keywords, Case/Leet)",
        "mode_3": "Mixed (Smart Human Passwords: Words + Numbers + Symbols)",
        "mode_4": "Mask / Pattern (e.g. Pass?d?d?d?d or ?u?l?l?l@?d?d)",
        "choose_mode": "Choose option (1/2/3/4, Default: 3): ",
        "min_len": "Minimum length (Default: 4): ",
        "max_len": "Maximum length (Default: 32): ",
        "depth_prompt": "Combination depth 1-3 (1=fast, 2=recommended, 3=deep) [2]: ",
        "leet_prompt": "Include leet-speak variants (a→@, e→3, o→0, s→$)? (y/N): ",
        "rev_prompt": "Include reversed words? (y/N): ",
        "limit_prompt": "Max passwords (0 = all natural combos, no bloat) [0]: ",
        "pad_prompt": "Enable smart padding if target count exceeds natural combos? (y/N): ",
        "max_size_prompt": "Max file size safety cap (e.g. 500MB, 2GB, 0=none) [2GB]: ",
        "gzip_prompt": "Compress output with gzip (.gz)? (y/N): ",
        "running": "Generating wordlist...",
        "done": "GENERATION COMPLETE!",
        "cancelled": "Cancelled by user.",
        "dry_run": "DRY RUN — no file written.",
        "save_profile": "Save target inputs to a JSON profile for reuse? (y/N): ",
        "auth_notice": "Authorized use only: for password auditing, security testing, and recovering your own files.",
    },
    "hi": {
        "skip_hint": "(Kisi bhi sawaal ko skip karne ke liye ENTER dabayein)",
        "mode_prompt": "Aap kis type ki wordlist banana chahte hain?",
        "mode_1": "Sirf Numbers wala (Phone, PINs, Dates, Ranges)",
        "mode_2": "Sirf Words wala (Names, Surnames, Cities, Keywords)",
        "mode_3": "Mixed (Smart Human Passwords: Words + Numbers + Symbols)",
        "mode_4": "Mask / Pattern (jaise Pass?d?d?d?d ya ?u?l?l?l@?d?d)",
        "choose_mode": "Option chunein (1/2/3/4, Default: 3): ",
        "min_len": "Minimum length (Default: 4): ",
        "max_len": "Maximum length (Default: 32): ",
        "depth_prompt": "Combination depth 1-3 (1=tez, 2=best, 3=deep) [2]: ",
        "leet_prompt": "Leet-speak variants jodein (a→@, e→3, o→0, s→$)? (y/N): ",
        "rev_prompt": "Reversed words jodein? (y/N): ",
        "limit_prompt": "Max passwords (0 = saare natural combos) [0]: ",
        "pad_prompt": "Agar natural combos kam padein to padding karein? (y/N): ",
        "max_size_prompt": "Max file size safety cap (e.g. 500MB, 2GB, 0=none) [2GB]: ",
        "gzip_prompt": "Output ko gzip (.gz) me compress karein? (y/N): ",
        "running": "Wordlist ban rahi hai...",
        "done": "WORDLIST TAYYAR HAI!",
        "cancelled": "User ne cancel kar diya.",
        "dry_run": "DRY RUN — koi file nahi bani.",
        "save_profile": "Target inputs ko JSON profile me save karein? (y/N): ",
        "auth_notice": "Sirf authorized use ke liye: apne passwords/files ki recovery aur security testing ke liye.",
    },
}


def tr(lang: str, key: str) -> str:
    table = MESSAGES.get(lang, MESSAGES["en"])
    return table.get(key, MESSAGES["en"].get(key, key))
