"""Pure-Python wordlist & mask generator (cross-platform fallback with C++ parity)."""

from __future__ import annotations

import dataclasses
import gzip
import signal
import sys
import time
from pathlib import Path
from typing import BinaryIO, Iterator, Optional

MASK_CHARSETS = {
    "l": "abcdefghijklmnopqrstuvwxyz",
    "u": "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "d": "0123456789",
    "s": "!@#$%^&*()-_=+[]{}|;:,.<>?/~",
    "h": "0123456789abcdef",
    "H": "0123456789ABCDEF",
}
MASK_CHARSETS["a"] = (
    MASK_CHARSETS["l"] + MASK_CHARSETS["u"] + MASK_CHARSETS["d"] + MASK_CHARSETS["s"]
)


@dataclasses.dataclass
class GenerationConfig:
    mode: str = "3"  # "1", "2", "3", or "mask"
    output: str = "-"  # file path or "-" for stdout
    words: list[str] = dataclasses.field(default_factory=list)
    nums: list[str] = dataclasses.field(default_factory=list)
    suffixes: list[str] = dataclasses.field(default_factory=lambda: [""])
    separators: list[str] = dataclasses.field(default_factory=lambda: [""])
    min_len: int = 0
    max_len: int = 64
    max_count: int = 0  # 0 = all natural combos
    max_bytes: int = 0  # 0 = unlimited
    dedup: bool = True
    dedup_cap: int = 2_000_000
    pad: bool = False
    depth: int = 2
    gzip_output: bool = False
    progress: bool = True
    mask: str = ""
    cs1: str = ""
    cs2: str = ""

    def validate(self) -> None:
        if self.min_len < 0 or self.max_len < 0:
            raise ValueError("Lengths cannot be negative.")
        if self.min_len > self.max_len:
            raise ValueError(f"min_len ({self.min_len}) cannot exceed max_len ({self.max_len}).")
        if self.max_count < 0:
            raise ValueError("max_count cannot be negative.")
        if self.max_bytes < 0:
            raise ValueError("max_bytes cannot be negative.")
        if self.depth not in (1, 2, 3):
            raise ValueError("depth must be 1, 2, or 3.")


@dataclasses.dataclass
class GenerationStats:
    count: int = 0
    bytes_written: int = 0
    duplicates: int = 0
    dedup_capped: bool = False
    elapsed: float = 0.0
    stopped: str = "done"
    engine: str = "python"
    output_path: str = "-"

    @property
    def rate(self) -> float:
        return self.count / max(self.elapsed, 0.0001)


def parse_mask(pattern: str, cs1: str = "", cs2: str = "") -> list[str]:
    """Parse a Crunch/Hashcat-style mask pattern into deduplicated character slots."""
    if not pattern:
        raise ValueError("Mask pattern cannot be empty.")
    slots: list[str] = []
    i = 0
    n = len(pattern)
    while i < n:
        ch = pattern[i]
        if ch == "?":
            if i + 1 >= n:
                raise ValueError("Trailing '?' in mask pattern.")
            code = pattern[i + 1]
            i += 2
            if code == "?":
                raw_cs = "?"
            elif code == "1":
                if not cs1:
                    raise ValueError("Mask uses ?1 but custom charset 1 (--cs1) is empty.")
                raw_cs = cs1
            elif code == "2":
                if not cs2:
                    raise ValueError("Mask uses ?2 but custom charset 2 (--cs2) is empty.")
                raw_cs = cs2
            elif code in MASK_CHARSETS:
                raw_cs = MASK_CHARSETS[code]
            else:
                raise ValueError(f"Unknown mask placeholder: ?{code}")
            # Deduplicate preserving order
            slots.append("".join(dict.fromkeys(raw_cs)))
        else:
            slots.append(ch)
            i += 1
    return slots


def estimate_mask_space(pattern: str, cs1: str = "", cs2: str = "") -> tuple[int, int]:
    """Return (total_combinations, password_length)."""
    slots = parse_mask(pattern, cs1=cs1, cs2=cs2)
    total = 1
    for s in slots:
        total *= len(s)
    return total, len(slots)


def estimate_wordlist_upper_bound(cfg: GenerationConfig) -> tuple[int, float]:
    """Return a rough upper bound on (count, avg_bytes_per_line)."""
    if cfg.mode == "mask":
        total, length = estimate_mask_space(cfg.mask, cs1=cfg.cs1, cs2=cfg.cs2)
        if cfg.min_len > length or cfg.max_len < length:
            return 0, float(length + 1)
        if cfg.max_count > 0:
            total = min(total, cfg.max_count)
        return total, float(length + 1)

    pool = _build_pool(cfg)
    p = len(pool)
    s = max(1, len(cfg.suffixes))
    sep = max(1, len(cfg.separators))
    total = p * s
    if cfg.depth >= 2:
        total += p * max(0, p - 1) * sep * s
    if cfg.depth >= 3:
        short_seps = sum(1 for x in cfg.separators if x in ("", "_", ".", "-", "@")) or 1
        short_sufs = min(4, s)
        total += p * max(0, p - 1) * max(0, p - 2) * short_seps * short_sufs
    if cfg.max_count > 0 and not cfg.pad:
        total = min(total, cfg.max_count)
    elif cfg.pad and cfg.max_count > 0:
        total = cfg.max_count

    avg_len = (sum(len(x) for x in pool) / p) if p else 8.0
    if cfg.depth >= 2 and p >= 2:
        avg_len *= 1.85
    avg_len += 2.0
    avg_len = max(float(cfg.min_len), min(float(cfg.max_len), avg_len))
    return total, avg_len + 1.0


def _build_pool(cfg: GenerationConfig) -> list[str]:
    seen: set[str] = set()
    pool: list[str] = []
    source = (
        cfg.nums if cfg.mode == "1"
        else cfg.words if cfg.mode == "2"
        else list(cfg.words) + list(cfg.nums)
    )
    for item in source:
        if item and item not in seen:
            seen.add(item)
            pool.append(item)
    if not pool:
        pool = ["1234", "5678", "0000", "786"] if cfg.mode == "1" else ["user", "admin", "password"]
    return pool


def iter_candidates(cfg: GenerationConfig) -> Iterator[str]:
    """Yield raw candidate passwords according to config."""
    if cfg.mode == "mask":
        slots = parse_mask(cfg.mask, cs1=cfg.cs1, cs2=cfg.cs2)
        import itertools
        for combo in itertools.product(*slots):
            yield "".join(combo)
        return

    pool = _build_pool(cfg)
    pool_low = [p.lower() for p in pool]
    sufs = cfg.suffixes or [""]
    seps = cfg.separators or [""]
    max_len = cfg.max_len

    # Phase 1: Single item + suffix
    for item in pool:
        for suf in sufs:
            yield item + suf

    if cfg.depth < 2:
        return

    # Phase 2: Two distinct items + separator + suffix
    n = len(pool)
    for i in range(n):
        pi, pli = pool[i], pool_low[i]
        for j in range(n):
            if i == j or pli == pool_low[j]:
                continue
            pj = pool[j]
            for sep in seps:
                base = f"{pi}{sep}{pj}"
                if len(base) > max_len:
                    continue
                for suf in sufs:
                    yield base + suf

    if cfg.depth < 3:
        return

    # Phase 3: Three distinct items (primary separators & top suffixes)
    short_seps = [s for s in seps if s in ("", "_", ".", "-", "@")] or [""]
    short_sufs = [s for s in sufs if s in ("", "!", "123", "@123")][:4] or [""]
    for i in range(n):
        pi, pli = pool[i], pool_low[i]
        for j in range(n):
            if i == j or pli == pool_low[j]:
                continue
            pj, plj = pool[j], pool_low[j]
            for k in range(n):
                if k == i or k == j or pool_low[k] == pli or pool_low[k] == plj:
                    continue
                pk = pool[k]
                for sep in short_seps:
                    base = f"{pi}{sep}{pj}{sep}{pk}"
                    if len(base) > max_len:
                        continue
                    for suf in short_sufs:
                        yield base + suf


def run_python_engine(cfg: GenerationConfig) -> GenerationStats:
    """Execute generation in pure Python with streaming writes, dedup, and safety caps."""
    cfg.validate()
    stats = GenerationStats(engine="python", output_path=cfg.output)
    start = time.monotonic()
    last_report = start
    stop_flag = False

    def _sig_handler(_signum: int, _frame: object) -> None:
        nonlocal stop_flag
        stop_flag = True

    prev_sigint = signal.getsignal(signal.SIGINT)
    try:
        signal.signal(signal.SIGINT, _sig_handler)
    except (ValueError, OSError):
        pass  # non-main thread

    use_dedup = cfg.dedup and cfg.mode != "mask"
    seen: set[str] = set()
    to_stdout = cfg.output == "-"
    stream: Optional[BinaryIO] = None
    owns_stream = False
    chunk: list[bytes] = []
    chunk_bytes = 0

    def _flush() -> None:
        nonlocal chunk_bytes
        if stream is not None and chunk:
            stream.write(b"".join(chunk))
            chunk.clear()
            chunk_bytes = 0

    def _report() -> None:
        nonlocal last_report
        if not cfg.progress:
            return
        now = time.monotonic()
        if now - last_report >= 0.4:
            el = max(now - start, 0.001)
            mb = stats.bytes_written / (1024.0 * 1024.0)
            rate = stats.count / el
            sys.stderr.write(f"\r  [+] {stats.count:,} words | {mb:.2f} MB | {rate:,.0f}/s")
            sys.stderr.flush()
            last_report = now

    def _emit(pwd: str) -> bool:
        nonlocal stop_flag, chunk_bytes
        if stop_flag:
            stats.stopped = "signal"
            return False
        ln = len(pwd)
        if ln < cfg.min_len or ln > cfg.max_len:
            return True
        if use_dedup:
            if len(seen) < cfg.dedup_cap:
                if pwd in seen:
                    stats.duplicates += 1
                    return True
                seen.add(pwd)
            else:
                stats.dedup_capped = True
                if pwd in seen:
                    stats.duplicates += 1
                    return True
        encoded = (pwd + "\n").encode("utf-8")
        if cfg.max_bytes > 0 and (stats.bytes_written + len(encoded)) > cfg.max_bytes:
            stats.stopped = "max_bytes"
            return False
        chunk.append(encoded)
        chunk_bytes += len(encoded)
        stats.count += 1
        stats.bytes_written += len(encoded)
        if chunk_bytes >= 262_144:
            _flush()
            _report()
        if cfg.max_count > 0 and stats.count >= cfg.max_count:
            stats.stopped = "max_count"
            return False
        return True

    try:
        if to_stdout:
            if cfg.gzip_output:
                stream = gzip.GzipFile(fileobj=sys.stdout.buffer, mode="wb", compresslevel=5)
                owns_stream = True
            else:
                stream = sys.stdout.buffer
        else:
            out_path = Path(cfg.output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            if cfg.gzip_output or str(out_path).endswith(".gz"):
                stream = gzip.open(out_path, "wb", compresslevel=5)
            else:
                stream = open(out_path, "wb", buffering=1024 * 1024)
            owns_stream = True

        for cand in iter_candidates(cfg):
            if not _emit(cand):
                break

        # Optional padding mode
        if cfg.pad and cfg.mode != "mask" and cfg.max_count > 0 and stats.stopped == "done":
            pool = _build_pool(cfg)
            sep = "" if cfg.mode == "1" else "@"
            idx = 0
            no_prog = 0
            max_no_prog = len(pool) * 10_000 + 1_000
            while stats.stopped == "done" and stats.count < cfg.max_count and no_prog < max_no_prog:
                base = pool[idx % len(pool)]
                num_s = str(idx)
                idx += 1
                cand = f"{base}{sep}{num_s}"
                if not (cfg.min_len <= len(cand) <= cfg.max_len):
                    cand = f"{base}{num_s}"
                    if not (cfg.min_len <= len(cand) <= cfg.max_len):
                        no_prog += 1
                        continue
                before = stats.count
                if not _emit(cand):
                    break
                no_prog = 0 if stats.count > before else no_prog + 1

        _flush()
    except BrokenPipeError:
        stats.stopped = "signal"
    finally:
        if owns_stream and stream is not None:
            try:
                stream.close()
            except Exception:
                pass
        elif stream is not None:
            try:
                stream.flush()
            except Exception:
                pass
        try:
            signal.signal(signal.SIGINT, prev_sigint)
        except (ValueError, OSError):
            pass
        if cfg.progress:
            sys.stderr.write("\r" + " " * 64 + "\r")
            sys.stderr.flush()

    stats.elapsed = max(time.monotonic() - start, 0.0001)
    return stats


def preview_samples(cfg: GenerationConfig, limit: int = 12) -> list[str]:
    """Generate up to `limit` unique sample passwords without writing any file."""
    cfg.validate()
    out: list[str] = []
    seen: set[str] = set()
    for cand in iter_candidates(cfg):
        if cfg.min_len <= len(cand) <= cfg.max_len:
            if cfg.dedup and cfg.mode != "mask":
                if cand in seen:
                    continue
                seen.add(cand)
            out.append(cand)
            if len(out) >= limit:
                break
    return out
