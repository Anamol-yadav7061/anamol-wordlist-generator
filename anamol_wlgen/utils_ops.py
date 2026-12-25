"""Wordlist utility operations: stats, filter, dedup, merge, split."""

from __future__ import annotations

import gzip
import random
import re
from pathlib import Path
from typing import Iterable, Iterator, Optional, TextIO


def _open_text_read(path: Path) -> TextIO:
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8", errors="replace")
    return open(path, "r", encoding="utf-8", errors="replace")


def _open_text_write(path: Path, use_gzip: bool = False) -> TextIO:
    path.parent.mkdir(parents=True, exist_ok=True)
    if use_gzip or path.suffix == ".gz":
        return gzip.open(path, "wt", encoding="utf-8", compresslevel=5, newline="\n")
    return open(path, "w", encoding="utf-8", newline="\n")


def iter_lines(path: Path) -> Iterator[str]:
    with _open_text_read(path) as fh:
        for line in fh:
            yield line.rstrip("\r\n")


def compute_stats(path: Path, *, sample_dedup_cap: int = 1_000_000) -> dict:
    """Analyze a wordlist file and return counts, lengths, char classes, and size."""
    total = 0
    empty = 0
    min_len = 0
    max_len = 0
    sum_len = 0
    has_lower = has_upper = has_digit = has_symbol = 0
    seen: set[str] = set()
    dup_count = 0
    dedup_capped = False

    for line in iter_lines(path):
        total += 1
        ln = len(line)
        if ln == 0:
            empty += 1
            continue
        if min_len == 0 or ln < min_len:
            min_len = ln
        if ln > max_len:
            max_len = ln
        sum_len += ln
        if any(c.islower() for c in line):
            has_lower += 1
        if any(c.isupper() for c in line):
            has_upper += 1
        if any(c.isdigit() for c in line):
            has_digit += 1
        if any(not c.isalnum() for c in line):
            has_symbol += 1

        if len(seen) < sample_dedup_cap:
            if line in seen:
                dup_count += 1
            else:
                seen.add(line)
        else:
            dedup_capped = True

    size_bytes = path.stat().st_size if path.exists() else 0
    non_empty = total - empty
    return {
        "file": str(path),
        "size_bytes": size_bytes,
        "lines": total,
        "empty_lines": empty,
        "duplicates_found": dup_count,
        "unique_counted": len(seen),
        "dedup_capped": dedup_capped,
        "min_len": min_len,
        "max_len": max_len,
        "avg_len": round(sum_len / non_empty, 2) if non_empty else 0.0,
        "contains_lower": has_lower,
        "contains_upper": has_upper,
        "contains_digit": has_digit,
        "contains_symbol": has_symbol,
    }


def filter_wordlist(
    input_path: Path,
    output_path: Optional[Path],
    *,
    min_len: int = 0,
    max_len: int = 0,
    require_lower: bool = False,
    require_upper: bool = False,
    require_digit: bool = False,
    require_symbol: bool = False,
    regex: Optional[str] = None,
    dedup: bool = False,
    dedup_cap: int = 2_000_000,
    sort_lines: bool = False,
    shuffle: bool = False,
    limit: int = 0,
    use_gzip: bool = False,
) -> dict:
    """Filter, deduplicate, sort, shuffle, or trim an existing wordlist."""
    pat = re.compile(regex) if regex else None
    seen: set[str] = set()
    kept = 0
    dropped = 0
    dups = 0

    def _matches(line: str) -> bool:
        nonlocal dups
        ln = len(line)
        if ln == 0:
            return False
        if min_len and ln < min_len:
            return False
        if max_len and ln > max_len:
            return False
        if require_lower and not any(c.islower() for c in line):
            return False
        if require_upper and not any(c.isupper() for c in line):
            return False
        if require_digit and not any(c.isdigit() for c in line):
            return False
        if require_symbol and not any(not c.isalnum() for c in line):
            return False
        if pat and not pat.search(line):
            return False
        if dedup:
            if len(seen) < dedup_cap:
                if line in seen:
                    dups += 1
                    return False
                seen.add(line)
            elif line in seen:
                dups += 1
                return False
        return True

    if sort_lines or shuffle:
        items = [ln for ln in iter_lines(input_path) if _matches(ln)]
        if sort_lines:
            items.sort()
        if shuffle:
            random.shuffle(items)
        if limit > 0:
            items = items[:limit]
        kept = len(items)
        if output_path is None:
            for item in items:
                print(item)
        else:
            with _open_text_write(output_path, use_gzip=use_gzip) as out:
                for item in items:
                    out.write(item + "\n")
    else:
        out_fh = _open_text_write(output_path, use_gzip=use_gzip) if output_path else None
        try:
            for line in iter_lines(input_path):
                if not _matches(line):
                    dropped += 1
                    continue
                if out_fh is None:
                    print(line)
                else:
                    out_fh.write(line + "\n")
                kept += 1
                if limit > 0 and kept >= limit:
                    break
        finally:
            if out_fh is not None:
                out_fh.close()

    return {
        "kept": kept,
        "dropped": dropped,
        "duplicates": dups,
        "output": str(output_path) if output_path else "-",
    }


def merge_wordlists(
    inputs: Iterable[Path],
    output_path: Path,
    *,
    dedup: bool = True,
    dedup_cap: int = 2_000_000,
    min_len: int = 0,
    max_len: int = 0,
    use_gzip: bool = False,
) -> dict:
    """Merge multiple wordlists into one with optional deduplication and length filter."""
    seen: set[str] = set()
    written = 0
    dups = 0
    files_read = 0

    with _open_text_write(output_path, use_gzip=use_gzip) as out:
        for p in inputs:
            files_read += 1
            for line in iter_lines(p):
                if not line:
                    continue
                if min_len and len(line) < min_len:
                    continue
                if max_len and len(line) > max_len:
                    continue
                if dedup:
                    if len(seen) < dedup_cap:
                        if line in seen:
                            dups += 1
                            continue
                        seen.add(line)
                    elif line in seen:
                        dups += 1
                        continue
                out.write(line + "\n")
                written += 1

    return {
        "files_read": files_read,
        "written": written,
        "duplicates": dups,
        "output": str(output_path),
    }


def split_wordlist(
    input_path: Path,
    output_dir: Path,
    *,
    lines_per_part: int = 0,
    max_mb_per_part: float = 0.0,
    use_gzip: bool = False,
) -> list[Path]:
    """Split a large wordlist into numbered parts by line count or approximate MB size."""
    if lines_per_part <= 0 and max_mb_per_part <= 0:
        raise ValueError("Specify either lines_per_part > 0 or max_mb_per_part > 0.")

    max_bytes = int(max_mb_per_part * 1024 * 1024) if max_mb_per_part > 0 else 0
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = input_path.stem
    if input_path.suffix == ".gz" and stem.endswith(".txt"):
        stem = stem[:-4]
    ext = ".txt.gz" if use_gzip else ".txt"

    parts: list[Path] = []
    part_idx = 0
    cur_lines = 0
    cur_bytes = 0
    out_fh: Optional[TextIO] = None

    def _rotate() -> None:
        nonlocal part_idx, cur_lines, cur_bytes, out_fh
        if out_fh is not None:
            out_fh.close()
        part_idx += 1
        cur_lines = 0
        cur_bytes = 0
        part_path = output_dir / f"{stem}_part{part_idx:03d}{ext}"
        parts.append(part_path)
        out_fh = _open_text_write(part_path, use_gzip=use_gzip)

    try:
        for line in iter_lines(input_path):
            enc_len = len(line.encode("utf-8")) + 1
            need_new = (
                out_fh is None
                or (lines_per_part > 0 and cur_lines >= lines_per_part)
                or (max_bytes > 0 and cur_bytes + enc_len > max_bytes and cur_lines > 0)
            )
            if need_new:
                _rotate()
            assert out_fh is not None
            out_fh.write(line + "\n")
            cur_lines += 1
            cur_bytes += enc_len
    finally:
        if out_fh is not None:
            out_fh.close()

    return parts
