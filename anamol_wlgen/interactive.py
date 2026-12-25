"""Polished cross-platform interactive wizard (English & Hinglish)."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Optional

from . import __version__
from .engine import compile_cpp_engine, generate
from .generator import (
    GenerationConfig,
    estimate_mask_space,
    estimate_wordlist_upper_bound,
    preview_samples,
)
from .platform_utils import (
    format_bytes,
    get_default_output_dir,
    get_free_space_bytes,
    os_label,
    parse_size,
    sanitize_filename,
)
from .theme import Theme, tr
from .transforms import build_pools, default_separators, default_suffixes


def _ask(prompt: str, default: str = "") -> str:
    try:
        val = input(prompt).strip()
        return val if val else default
    except EOFError:
        return default


def _ask_yes_no(prompt: str, default: bool = False) -> bool:
    raw = _ask(prompt, "").lower()
    if not raw:
        return default
    return raw in ("y", "yes", "ha", "haan", "1", "true")


def _ask_int(prompt: str, default: int, *, min_val: int = 0, max_val: int = 10_000_000_000) -> int:
    raw = _ask(prompt, "")
    if not raw:
        return default
    try:
        val = int(raw)
        if val < min_val or val > max_val:
            return default
        return val
    except ValueError:
        return default


def _split_csv(val: str) -> list[str]:
    if not val:
        return []
    return [item.strip() for item in val.split(",") if item.strip()]


def print_banner(theme: Theme, lang: str, engine_label: str) -> None:
    print()
    print(theme.cyan("=" * 56))
    print(theme.cyan(f"   ⚡ ANAMOL WORDLIST GENERATOR v{__version__} ⚡"))
    print(theme.cyan("=" * 56))
    print(theme.dim(f"   OS: {os_label()} | Engine: {engine_label}"))
    print(theme.yellow(f"   {tr(lang, 'auth_notice')}"))
    print()


def run_interactive(*, lang: str = "en", engine: str = "auto", use_color: bool | None = None) -> int:
    theme = Theme(use_color=use_color)

    if engine == "python":
        engine_label = "Pure Python"
    else:
        bin_path, _err = compile_cpp_engine(quiet=False)
        engine_label = "C++17 Native (Ultra-Fast)" if bin_path else "Pure Python (fallback)"

    print_banner(theme, lang, engine_label)

    try:
        print(theme.dim(tr(lang, "skip_hint") + "\n"))
        print(theme.yellow(f"[?] {tr(lang, 'mode_prompt')}"))
        print(f"  {theme.green('1.')} {tr(lang, 'mode_1')}")
        print(f"  {theme.green('2.')} {tr(lang, 'mode_2')}")
        print(f"  {theme.green('3.')} {tr(lang, 'mode_3')}")
        print(f"  {theme.green('4.')} {tr(lang, 'mode_4')}")
        choice = _ask(theme.magenta(f"👉 {tr(lang, 'choose_mode')}"), "3")
        if choice not in ("1", "2", "3", "4"):
            choice = "3"

        if choice == "4":
            return _interactive_mask(theme, lang, engine)

        min_len = _ask_int(theme.green(f"\n[?] {tr(lang, 'min_len')}"), 4, min_val=0, max_val=256)
        max_len = _ask_int(theme.green(f"[?] {tr(lang, 'max_len')}"), 32, min_val=1, max_val=256)
        if min_len > max_len:
            min_len, max_len = max_len, min_len

        words_raw: list[str] = []
        nums_raw: list[str] = []
        phones: list[str] = []
        dates: list[str] = []
        ids: list[str] = []
        ranges: list[str] = []
        headline = "target"
        type_label = "Mixed"
        leet = False
        reverse = False
        no_digits = False

        if choice == "1":
            type_label = "Numeric"
            print(theme.blue("\n--- 🔢 NUMERIC SECTION ---"))
            ph = _ask(theme.green("[?] Mobile / Phone Number: "))
            pin = _ask(theme.green("[?] Account PIN / ID Digits: "))
            fav = _ask(theme.green("[?] Lucky / Favorite Number(s) (comma sep): "))
            dob = _ask(theme.green("[?] Birth Date / Year (e.g. 15/08/1995 or 1995): "))
            rng = _ask(theme.green("[?] Custom Range (e.g. 0000-9999 or 1000-2000:5): "))
            if ph:
                phones.append(ph)
            if pin:
                nums_raw.append(pin)
            nums_raw.extend(_split_csv(fav))
            if dob:
                dates.append(dob)
            if rng:
                ranges.append(rng)
            headline = ph or pin or "Numeric"

        elif choice == "2":
            type_label = "Words"
            print(theme.blue("\n--- 🔤 WORDS SECTION ---"))
            first = _ask(theme.green("[?] First Name: "))
            last = _ask(theme.green("[?] Surname / Last Name: "))
            nick = _ask(theme.green("[?] Nickname / Pet Name: "))
            partner = _ask(theme.green("[?] Partner / Family Name: "))
            city = _ask(theme.green("[?] Village / City / Address: "))
            hobby = _ask(theme.green("[?] Hobby / Interest / Company / School: "))
            fav_color = _ask(theme.green("[?] Favorite Color / Food: "))
            extra = _ask(theme.green("[?] Extra Keywords (comma separated): "))
            no_digits = _ask_yes_no(theme.green("[?] Pure words only (no digit suffixes)? (y/N): "), False)
            leet = _ask_yes_no(theme.green(f"[?] {tr(lang, 'leet_prompt')}"), False)
            reverse = _ask_yes_no(theme.green(f"[?] {tr(lang, 'rev_prompt')}"), False)
            for item in (first, last, nick, partner, city, hobby, fav_color):
                if item:
                    words_raw.append(item)
            words_raw.extend(_split_csv(extra))
            headline = first or last or "Words"

        else:
            type_label = "Mixed"
            print(theme.blue("\n--- 🧬 MIXED SECTION ---"))
            first = _ask(theme.green("[?] First Name: "))
            last = _ask(theme.green("[?] Surname / Last Name: "))
            nick = _ask(theme.green("[?] Nickname / Pet Name: "))
            partner = _ask(theme.green("[?] Partner / Family Name: "))
            ph = _ask(theme.green("[?] Mobile / Phone Number: "))
            dob = _ask(theme.green("[?] DOB / Year (e.g. 15/08/1995): "))
            fav = _ask(theme.green("[?] Lucky / Favorite Number(s) (comma sep): "))
            veh = _ask(theme.green("[?] Vehicle / Username / ID / PIN: "))
            city = _ask(theme.green("[?] City / Village Name: "))
            hobby = _ask(theme.green("[?] Hobby / Company / School: "))
            extra = _ask(theme.green("[?] Extra Keywords (comma separated): "))
            leet = _ask_yes_no(theme.green(f"[?] {tr(lang, 'leet_prompt')}"), False)
            reverse = _ask_yes_no(theme.green(f"[?] {tr(lang, 'rev_prompt')}"), False)
            for item in (first, last, nick, partner, city, hobby):
                if item:
                    words_raw.append(item)
            words_raw.extend(_split_csv(extra))
            if ph:
                phones.append(ph)
            if dob:
                dates.append(dob)
            nums_raw.extend(_split_csv(fav))
            if veh:
                ids.append(veh)
            headline = first or ph or "MixedTarget"

        depth = _ask_int(theme.green(f"\n[?] {tr(lang, 'depth_prompt')}"), 2, min_val=1, max_val=3)
        max_count = _ask_int(theme.green(f"[?] {tr(lang, 'limit_prompt')}"), 0, min_val=0)
        pad = False
        if max_count > 0:
            pad = _ask_yes_no(theme.green(f"[?] {tr(lang, 'pad_prompt')}"), False)

        size_raw = _ask(theme.green(f"[?] {tr(lang, 'max_size_prompt')}"), "2GB")
        try:
            max_bytes = parse_size(size_raw)
        except ValueError:
            max_bytes = parse_size("2GB")

        use_gzip = _ask_yes_no(theme.green(f"[?] {tr(lang, 'gzip_prompt')}"), False)

        words, nums, warnings = build_pools(
            mode=choice,
            words_raw=words_raw,
            nums_raw=nums_raw,
            phones=phones,
            dates=dates,
            ids=ids,
            ranges=ranges,
            leet=leet,
            reverse=reverse,
        )
        for w in warnings:
            print(theme.yellow(f"[!] {w}"))

        out_dir = get_default_output_dir()
        safe_head = sanitize_filename(headline, fallback=type_label.lower())
        ext = ".txt.gz" if use_gzip else ".txt"
        filename = f"{safe_head}_{type_label}_{random.randint(1000, 9999)}{ext}"
        out_path = out_dir / filename

        cfg = GenerationConfig(
            mode=choice,
            output=str(out_path),
            words=words,
            nums=nums,
            suffixes=default_suffixes(choice, no_digits=no_digits),
            separators=default_separators(choice),
            min_len=min_len,
            max_len=max_len,
            max_count=max_count,
            max_bytes=max_bytes,
            dedup=True,
            pad=pad,
            depth=depth,
            gzip_output=use_gzip,
            progress=True,
        )

        est_count, avg_bytes = estimate_wordlist_upper_bound(cfg)
        est_bytes = est_count * avg_bytes
        free_bytes = get_free_space_bytes(out_dir)

        print(theme.cyan("\n--- 📋 SUMMARY ---"))
        print(f"  Pool: {len(words)} words, {len(nums)} numbers")
        print(f"  Upper-bound estimate: ~{est_count:,} candidates ({format_bytes(est_bytes)})")
        if free_bytes is not None:
            print(f"  Free disk space: {format_bytes(free_bytes)}")
            if free_bytes < 50 * 1024 * 1024:
                print(theme.red("  [!] Low disk space (< 50 MB). Consider --gzip or a smaller limit."))

        samples = preview_samples(cfg, limit=8)
        if samples:
            print(theme.dim("  Sample: " + ", ".join(samples)))

        if _ask_yes_no(theme.green(f"\n[?] {tr(lang, 'save_profile')}"), False):
            profile_path = out_dir / f"{safe_head}.wlprofile.json"
            out_dir.mkdir(parents=True, exist_ok=True)
            profile_data = {
                "mode": choice,
                "min_len": min_len,
                "max_len": max_len,
                "depth": depth,
                "leet": leet,
                "reverse": reverse,
                "no_digits": no_digits,
                "words": words_raw,
                "nums": nums_raw,
                "phones": phones,
                "dates": dates,
                "ids": ids,
                "ranges": ranges,
            }
            profile_path.write_text(json.dumps(profile_data, indent=2), encoding="utf-8")
            print(theme.green(f"  [+] Profile saved: {profile_path}"))

        print(theme.blue(f"\n🚀 {tr(lang, 'running')}"))
        stats = generate(cfg, engine=engine)
        _print_stats(theme, lang, stats, out_path)
        return 0
    except KeyboardInterrupt:
        print("\n" + theme.yellow(tr(lang, "cancelled")))
        return 130


def _interactive_mask(theme: Theme, lang: str, engine: str) -> int:
    print(theme.blue("\n--- 🧩 MASK / PATTERN SECTION ---"))
    print(theme.dim("  Placeholders: ?l=a-z  ?u=A-Z  ?d=0-9  ?s=symbols  ?a=all  ?h=hex  ?1/?2=custom"))
    pattern = _ask(theme.green("[?] Mask pattern (e.g. Pass?d?d?d?d): "), "Pass?d?d?d?d")
    cs1 = _ask(theme.green("[?] Custom charset ?1 (optional): ")) if "?1" in pattern else ""
    cs2 = _ask(theme.green("[?] Custom charset ?2 (optional): ")) if "?2" in pattern else ""
    max_count = _ask_int(theme.green(f"[?] {tr(lang, 'limit_prompt')}"), 0, min_val=0)
    size_raw = _ask(theme.green(f"[?] {tr(lang, 'max_size_prompt')}"), "2GB")
    try:
        max_bytes = parse_size(size_raw)
    except ValueError:
        max_bytes = parse_size("2GB")
    use_gzip = _ask_yes_no(theme.green(f"[?] {tr(lang, 'gzip_prompt')}"), False)

    total, length = estimate_mask_space(pattern, cs1=cs1, cs2=cs2)
    est_bytes = total * (length + 1)
    print(theme.cyan(f"\n  Keyspace: {total:,} ({format_bytes(est_bytes)})"))

    out_dir = get_default_output_dir()
    ext = ".txt.gz" if use_gzip else ".txt"
    out_path = out_dir / f"mask_{sanitize_filename(pattern, 'pattern')}_{random.randint(1000, 9999)}{ext}"

    cfg = GenerationConfig(
        mode="mask",
        output=str(out_path),
        mask=pattern,
        cs1=cs1,
        cs2=cs2,
        min_len=0,
        max_len=max(length, 64),
        max_count=max_count,
        max_bytes=max_bytes,
        dedup=False,
        gzip_output=use_gzip,
        progress=True,
    )
    print(theme.blue(f"\n🚀 {tr(lang, 'running')}"))
    stats = generate(cfg, engine=engine)
    _print_stats(theme, lang, stats, out_path)
    return 0


def _print_stats(theme: Theme, lang: str, stats, out_path: Optional[Path]) -> None:
    print(theme.green(f"\n⚡ {tr(lang, 'done')}"))
    print(theme.yellow(f"   Engine     : {stats.engine.upper()}"))
    print(theme.yellow(f"   Passwords  : {stats.count:,}"))
    print(theme.yellow(f"   Duplicates : {stats.duplicates:,} skipped"))
    print(theme.yellow(f"   Raw size   : {format_bytes(stats.bytes_written)}"))
    print(theme.yellow(f"   Time       : {stats.elapsed:.2f}s ({stats.rate:,.0f} words/s)"))
    if stats.stopped != "done":
        print(theme.yellow(f"   Stopped by : {stats.stopped}"))
    if out_path is not None:
        print(theme.cyan(f"\n📁 Saved to:\n   {out_path}\n"))
