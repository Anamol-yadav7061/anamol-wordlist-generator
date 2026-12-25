"""Smart input parsers and mutations: words, case, leet, reverse, phone, DOB, ranges, dynamic years."""

from __future__ import annotations

import datetime
import re
from typing import Iterable

_LEET_MAP_SIMPLE = str.maketrans({
    "a": "@",
    "A": "@",
    "e": "3",
    "E": "3",
    "i": "1",
    "I": "1",
    "o": "0",
    "O": "0",
    "s": "$",
    "S": "$",
    "t": "7",
    "T": "7",
})

_LEET_MAP_NUM = str.maketrans({
    "a": "4",
    "A": "4",
    "e": "3",
    "E": "3",
    "i": "1",
    "I": "1",
    "o": "0",
    "O": "0",
    "s": "5",
    "S": "5",
    "t": "7",
    "T": "7",
})


def dedup_preserve(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def expand_word(
    raw: str,
    *,
    extra_case: bool = True,
    leet: bool = False,
    reverse: bool = False,
) -> list[str]:
    """Expand a word/phrase into realistic case, spacing, leet, and reverse variants."""
    clean = " ".join(raw.strip().split())
    if not clean:
        return []

    variants: list[str] = [clean, clean.lower(), clean.capitalize(), clean.title()]
    if extra_case:
        variants.append(clean.upper())
        if len(clean) >= 3 and clean.isalpha():
            variants.append(clean.swapcase())

    if " " in clean:
        no_space = clean.replace(" ", "")
        underscore = clean.replace(" ", "_")
        dot = clean.replace(" ", ".")
        for combo in (no_space, underscore, dot):
            variants.extend([combo, combo.lower(), combo.title()])
            if extra_case:
                variants.append(combo.upper())

    if leet:
        base_set = dedup_preserve([clean.lower(), clean.capitalize()])
        for b in base_set:
            l1 = b.translate(_LEET_MAP_SIMPLE)
            l2 = b.translate(_LEET_MAP_NUM)
            if l1 != b:
                variants.append(l1)
            if l2 != b and l2 != l1:
                variants.append(l2)

    if reverse:
        no_sp = clean.replace(" ", "")
        rev = no_sp[::-1]
        variants.extend([rev, rev.lower(), rev.capitalize()])

    return dedup_preserve(variants)


def parse_phone(phone: str) -> list[str]:
    """Extract full number, country-code-stripped 10-digit, and useful slices."""
    if not phone:
        return []
    digits = re.sub(r"\D+", "", phone)
    if not digits:
        return []

    out: list[str] = [digits]
    # Common international lengths (e.g. +91XXXXXXXXXX -> XXXXXXXXXX)
    if len(digits) > 10:
        out.append(digits[-10:])
    for n in (8, 6, 5, 4):
        if len(digits) >= n:
            out.append(digits[-n:])
    for n in (4, 6):
        if len(digits) >= n:
            out.append(digits[:n])
    return dedup_preserve(out)


def parse_date(dob: str) -> list[str]:
    """Parse flexible date/DOB strings (DD/MM/YYYY, YYYY-MM-DD, DDMMYYYY, YYYY, etc.)."""
    raw = dob.strip()
    if not raw:
        return []

    out: list[str] = []
    compact = re.sub(r"\D+", "", raw)
    if compact:
        out.append(compact)

    # Separated format: DD/MM/YYYY, DD-MM-YY, YYYY-MM-DD, etc.
    parts = [p for p in re.split(r"[/.\-\s]+", raw) if p.isdigit()]
    day = month = year = None

    if len(parts) == 3:
        if len(parts[0]) == 4:
            year, month, day = parts[0], parts[1].zfill(2), parts[2].zfill(2)
        elif len(parts[2]) == 4:
            day, month, year = parts[0].zfill(2), parts[1].zfill(2), parts[2]
        elif len(parts[2]) == 2:
            day, month = parts[0].zfill(2), parts[1].zfill(2)
            yy = int(parts[2])
            year = f"19{parts[2]}" if yy >= 30 else f"20{parts[2]}"
    elif len(parts) == 1:
        if len(compact) == 4:
            year = compact
        elif len(compact) == 8:
            # Heuristic: YYYYMMDD vs DDMMYYYY
            if compact.startswith(("19", "20")) and 1 <= int(compact[4:6]) <= 12:
                year, month, day = compact[:4], compact[4:6], compact[6:8]
            else:
                day, month, year = compact[:2], compact[2:4], compact[4:8]
        elif len(compact) == 6:
            day, month, yy_str = compact[:2], compact[2:4], compact[4:6]
            yy = int(yy_str)
            year = f"19{yy_str}" if yy >= 30 else f"20{yy_str}"

    if year:
        yy = year[-2:]
        out.extend([year, yy])
        if day and month:
            out.extend([
                f"{day}{month}{year}",
                f"{day}{month}{yy}",
                f"{month}{day}{year}",
                f"{year}{month}{day}",
                f"{day}{month}",
                f"{month}{day}",
                f"{day}{yy}",
                f"{month}{yy}",
            ])
        elif month:
            out.extend([month, f"{month}{year}", f"{month}{yy}"])
    elif len(parts) == 2:
        p0, p1 = parts[0].zfill(2), parts[1].zfill(2)
        out.extend([p0 + p1, p1 + p0, p0, p1])

    return dedup_preserve(out)


def parse_range(spec: str, *, max_items: int = 200_000) -> tuple[list[str], bool]:
    """Parse numeric range like '1000-2000', '0000-9999', '0-100:5', or '2000-1000'.

    Preserves leading zeros when endpoints are zero-padded.
    Returns (items, was_truncated).
    """
    raw = spec.strip()
    if not raw:
        return [], False

    step = 1
    if ":" in raw:
        range_part, step_part = raw.rsplit(":", 1)
        step = max(1, abs(int(step_part.strip())))
    else:
        range_part = raw

    m = re.fullmatch(r"\s*(-?\d+)\s*[-–to]+\s*(-?\d+)\s*", range_part, flags=re.IGNORECASE)
    if not m:
        raise ValueError(f"Invalid range format: {spec!r} (examples: 1000-2000, 0000-0999, 0-100:5)")

    s_str, e_str = m.group(1), m.group(2)
    start, end = int(s_str), int(e_str)
    if start > end:
        start, end = end, start
        s_str, e_str = e_str, s_str

    pad_width = 0
    if (s_str.startswith("0") and len(s_str) > 1) or (e_str.startswith("0") and len(e_str) > 1):
        pad_width = max(len(s_str), len(e_str))

    items: list[str] = []
    truncated = False
    for val in range(start, end + 1, step):
        if len(items) >= max_items:
            truncated = True
            break
        if pad_width and val >= 0:
            items.append(str(val).zfill(pad_width))
        else:
            items.append(str(val))
    return items, truncated


def parse_vehicle_or_id(raw: str) -> list[str]:
    """Extract clean tokens and digit slices from vehicle plates, usernames, or IDs."""
    clean = raw.strip()
    if not clean:
        return []
    no_space = re.sub(r"[\s\-]+", "", clean)
    out = [no_space, no_space.lower(), no_space.upper()]
    digits = re.sub(r"\D+", "", no_space)
    if digits:
        out.append(digits)
        if len(digits) >= 4:
            out.append(digits[-4:])
    return dedup_preserve(out)


def default_suffixes(mode: str, *, include_years: bool = True, no_digits: bool = False) -> list[str]:
    """Return mode-aware realistic password suffixes using dynamic current year."""
    now_year = datetime.date.today().year
    years = [str(now_year - 2), str(now_year - 1), str(now_year), str(now_year + 1)]

    if mode == "1":  # Numeric-only mode
        sufs = ["", "0", "00", "01", "1", "12", "123", "000", "111", "786", "99", "69"]
        if include_years:
            sufs.extend(years)
        return dedup_preserve(sufs)

    if mode == "2":  # Words mode
        if no_digits:
            return ["", "!", "@", "#", "_", "-", ".", "!!"]
        sufs = ["", "!", "!!", "@", "#", "$", "_", ".", "1", "12", "123", "@123", "#123", "786", "000", "111"]
        if include_years:
            sufs.extend([f"@{y}" for y in years] + years)
        return dedup_preserve(sufs)

    # Mode 3: Mixed realistic human password suffixes
    sufs = [
        "", "123", "@123", "#123", "1234", "12345",
        "!", "!!", "@", "#", "$", "_", "-", ".",
        "00", "01", "07", "99", "000", "111", "786",
    ]
    if include_years:
        for y in years:
            sufs.append(f"@{y}")
            sufs.append(y)
    return dedup_preserve(sufs)


def default_separators(mode: str) -> list[str]:
    """Return mode-aware separators."""
    if mode == "1":
        return ["", "-", "_", "."]
    if mode == "2":
        return ["", "_", ".", "-", "@", "#"]
    return ["", "@", "#", "_", "-", "."]


def build_pools(
    *,
    mode: str,
    words_raw: Iterable[str] = (),
    nums_raw: Iterable[str] = (),
    phones: Iterable[str] = (),
    dates: Iterable[str] = (),
    ids: Iterable[str] = (),
    ranges: Iterable[str] = (),
    extra_case: bool = True,
    leet: bool = False,
    reverse: bool = False,
    max_range_items: int = 200_000,
) -> tuple[list[str], list[str], list[str]]:
    """Build deduplicated (words, nums, warnings) pools from target attributes."""
    words: list[str] = []
    nums: list[str] = []
    warnings: list[str] = []

    for w in words_raw:
        words.extend(expand_word(w, extra_case=extra_case, leet=leet, reverse=reverse))

    for ph in phones:
        nums.extend(parse_phone(ph))

    for d in dates:
        nums.extend(parse_date(d))

    for raw_id in ids:
        tokens = parse_vehicle_or_id(raw_id)
        for tok in tokens:
            if tok.isdigit():
                nums.append(tok)
            else:
                words.append(tok)

    for n in nums_raw:
        clean = re.sub(r"\s+", "", n.strip())
        if clean:
            nums.append(clean)
            if len(clean) >= 6:
                nums.append(clean[-4:])

    for r in ranges:
        if not r.strip():
            continue
        r_items, truncated = parse_range(r, max_items=max_range_items)
        nums.extend(r_items)
        if truncated:
            warnings.append(
                f"Range {r!r} capped at {max_range_items:,} items (use 'wlgen mask' for full brute-force ranges)."
            )

    words = dedup_preserve(words)
    nums = dedup_preserve(nums)

    if mode == "1" and not nums:
        nums = ["1234", "5678", "0000", "786", "123456"]
    elif mode == "2" and not words:
        words = ["user", "admin", "password", "welcome"]
    elif mode == "3" and not (words or nums):
        words = ["user", "admin"]
        nums = ["1234", "2026"]

    return words, nums, warnings
