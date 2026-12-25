"""Command-line interface for ANAMOL Wordlist Generator (`wlgen` / `anamol-wlgen`)."""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Optional

from . import __app_name__, __version__
from .engine import compile_cpp_engine, generate
from .generator import (
    GenerationConfig,
    estimate_mask_space,
    estimate_wordlist_upper_bound,
    preview_samples,
)
from .interactive import run_interactive
from .platform_utils import (
    ensure_utf8_stdio,
    find_cpp_compiler,
    find_cpp_source,
    format_bytes,
    get_cache_dir,
    get_default_output_dir,
    get_free_space_bytes,
    os_label,
    parse_size,
    sanitize_filename,
)
from .theme import Theme
from .transforms import build_pools, default_separators, default_suffixes
from .utils_ops import compute_stats, filter_wordlist, merge_wordlists, split_wordlist


def _default_output_file(label: str, use_gzip: bool) -> Path:
    ext = ".txt.gz" if use_gzip else ".txt"
    safe = sanitize_filename(label, fallback="wordlist")
    return get_default_output_dir() / f"{safe}_{random.randint(1000, 9999)}{ext}"


def _cmd_generate(args: argparse.Namespace) -> int:
    theme = Theme(use_color=False if args.no_color else None)
    words_raw = list(args.words or [])
    nums_raw = list(args.nums or [])
    phones = list(args.phone or [])
    dates = list(args.dob or [])
    ids = list(args.id or [])
    ranges = list(args.range or [])
    mode = args.mode
    min_len = args.min_len
    max_len = args.max_len
    depth = args.depth
    leet = args.leet
    reverse = args.reverse
    no_digits = args.no_digits

    if args.profile:
        prof = json.loads(Path(args.profile).read_text(encoding="utf-8"))
        mode = str(prof.get("mode", mode))
        min_len = int(prof.get("min_len", min_len))
        max_len = int(prof.get("max_len", max_len))
        depth = int(prof.get("depth", depth))
        leet = leet or bool(prof.get("leet", False))
        reverse = reverse or bool(prof.get("reverse", False))
        no_digits = no_digits or bool(prof.get("no_digits", False))
        words_raw.extend(prof.get("words", []))
        nums_raw.extend(prof.get("nums", []))
        phones.extend(prof.get("phones", []))
        dates.extend(prof.get("dates", []))
        ids.extend(prof.get("ids", []))
        ranges.extend(prof.get("ranges", []))

    words, nums, warnings = build_pools(
        mode=mode,
        words_raw=words_raw,
        nums_raw=nums_raw,
        phones=phones,
        dates=dates,
        ids=ids,
        ranges=ranges,
        extra_case=not args.basic_case,
        leet=leet,
        reverse=reverse,
    )
    for w in warnings:
        sys.stderr.write(f"[!] {w}\n")

    if args.save_profile:
        prof_path = Path(args.save_profile)
        prof_path.parent.mkdir(parents=True, exist_ok=True)
        prof_path.write_text(
            json.dumps(
                {
                    "mode": mode,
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
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    use_gz = bool(args.gzip or (args.output and args.output.endswith(".gz")))
    if args.stdout:
        out_target = "-"
    elif args.output:
        out_target = args.output
    else:
        head = words_raw[0] if words_raw else (phones[0] if phones else "wordlist")
        out_target = str(_default_output_file(f"{head}_{mode}", use_gz))

    suffixes = (
        [s for s in args.suffixes.split(",")]
        if args.suffixes is not None
        else default_suffixes(mode, include_years=not args.no_years, no_digits=no_digits)
    )
    separators = (
        [s for s in args.separators.split(",")]
        if args.separators is not None
        else default_separators(mode)
    )

    max_bytes = parse_size(args.max_size)
    cfg = GenerationConfig(
        mode=mode,
        output=out_target,
        words=words,
        nums=nums,
        suffixes=suffixes,
        separators=separators,
        min_len=min_len,
        max_len=max_len,
        max_count=args.limit,
        max_bytes=max_bytes,
        dedup=not args.no_dedup,
        dedup_cap=args.dedup_cap,
        pad=args.pad,
        depth=depth,
        gzip_output=use_gz,
        progress=not (args.quiet or args.stdout or args.json),
    )

    if args.dry_run:
        est_count, avg_b = estimate_wordlist_upper_bound(cfg)
        samples = preview_samples(cfg, limit=args.sample)
        summary = {
            "dry_run": True,
            "mode": mode,
            "words_pool": len(words),
            "nums_pool": len(nums),
            "estimated_upper_bound": est_count,
            "estimated_bytes": int(est_count * avg_b),
            "samples": samples,
        }
        if args.json:
            print(json.dumps(summary, indent=2))
        else:
            print(theme.cyan("DRY RUN — no file written"))
            print(f"  Pool: {len(words)} words, {len(nums)} numbers")
            print(f"  Upper bound: ~{est_count:,} candidates ({format_bytes(est_count * avg_b)})")
            print("  Samples:")
            for s in samples:
                print(f"    {s}")
        return 0

    stats = generate(cfg, engine=args.engine, quiet=args.quiet or args.stdout or args.json)
    if args.json:
        print(
            json.dumps(
                {
                    "engine": stats.engine,
                    "output": out_target,
                    "count": stats.count,
                    "duplicates": stats.duplicates,
                    "dedup_capped": stats.dedup_capped,
                    "bytes": stats.bytes_written,
                    "elapsed": round(stats.elapsed, 4),
                    "rate": round(stats.rate, 1),
                    "stopped": stats.stopped,
                },
                indent=2,
            )
        )
    elif not args.stdout and not args.quiet:
        print(theme.green(f"[+] Generated {stats.count:,} passwords ({format_bytes(stats.bytes_written)})"))
        print(f"    Engine: {stats.engine.upper()} | Duplicates skipped: {stats.duplicates:,} | Time: {stats.elapsed:.2f}s")
        print(f"    Saved : {out_target}")
        if stats.stopped != "done":
            print(theme.yellow(f"    Stopped by: {stats.stopped}"))
    return 0


def _cmd_mask(args: argparse.Namespace) -> int:
    theme = Theme(use_color=False if args.no_color else None)
    total, length = estimate_mask_space(args.pattern, cs1=args.cs1, cs2=args.cs2)
    use_gz = bool(args.gzip or (args.output and args.output.endswith(".gz")))
    out_target = "-" if args.stdout else (args.output or str(_default_output_file(f"mask_{args.pattern}", use_gz)))

    cfg = GenerationConfig(
        mode="mask",
        output=out_target,
        mask=args.pattern,
        cs1=args.cs1,
        cs2=args.cs2,
        min_len=args.min_len,
        max_len=max(args.max_len, length),
        max_count=args.limit,
        max_bytes=parse_size(args.max_size),
        dedup=False,
        gzip_output=use_gz,
        progress=not (args.quiet or args.stdout or args.json),
    )

    if args.dry_run:
        samples = preview_samples(cfg, limit=args.sample)
        summary = {
            "dry_run": True,
            "pattern": args.pattern,
            "length": length,
            "keyspace": total,
            "estimated_bytes": total * (length + 1),
            "samples": samples,
        }
        if args.json:
            print(json.dumps(summary, indent=2))
        else:
            print(theme.cyan("DRY RUN — no file written"))
            print(f"  Pattern : {args.pattern} (length {length})")
            print(f"  Keyspace: {total:,} ({format_bytes(total * (length + 1))})")
            print("  Samples : " + ", ".join(samples))
        return 0

    stats = generate(cfg, engine=args.engine, quiet=args.quiet or args.stdout or args.json)
    if args.json:
        print(
            json.dumps(
                {
                    "engine": stats.engine,
                    "output": out_target,
                    "count": stats.count,
                    "bytes": stats.bytes_written,
                    "elapsed": round(stats.elapsed, 4),
                    "rate": round(stats.rate, 1),
                    "stopped": stats.stopped,
                },
                indent=2,
            )
        )
    elif not args.stdout and not args.quiet:
        print(theme.green(f"[+] Generated {stats.count:,} candidates ({format_bytes(stats.bytes_written)})"))
        print(f"    Engine: {stats.engine.upper()} | Time: {stats.elapsed:.2f}s")
        print(f"    Saved : {out_target}")
    return 0


def _cmd_stats(args: argparse.Namespace) -> int:
    path = Path(args.file)
    if not path.is_file():
        sys.stderr.write(f"[-] File not found: {path}\n")
        return 1
    info = compute_stats(path)
    if args.json:
        print(json.dumps(info, indent=2))
    else:
        print(f"File       : {info['file']}")
        print(f"Size       : {format_bytes(info['size_bytes'])}")
        print(f"Lines      : {info['lines']:,} (empty: {info['empty_lines']:,})")
        print(f"Unique     : {info['unique_counted']:,}{' (cap reached)' if info['dedup_capped'] else ''}")
        print(f"Duplicates : {info['duplicates_found']:,}")
        print(f"Length     : min={info['min_len']}, max={info['max_len']}, avg={info['avg_len']}")
        print(
            f"Char types : lower={info['contains_lower']:,}, upper={info['contains_upper']:,}, "
            f"digit={info['contains_digit']:,}, symbol={info['contains_symbol']:,}"
        )
    return 0


def _cmd_filter(args: argparse.Namespace) -> int:
    in_path = Path(args.file)
    if not in_path.is_file():
        sys.stderr.write(f"[-] File not found: {in_path}\n")
        return 1
    out_path = None if args.stdout else Path(args.output or f"{in_path.stem}_filtered.txt")
    result = filter_wordlist(
        in_path,
        out_path,
        min_len=args.min_len,
        max_len=args.max_len,
        require_lower=args.require_lower,
        require_upper=args.require_upper,
        require_digit=args.require_digit,
        require_symbol=args.require_symbol,
        regex=args.regex,
        dedup=args.dedup,
        sort_lines=args.sort,
        shuffle=args.shuffle,
        limit=args.limit,
        use_gzip=args.gzip,
    )
    if args.json:
        print(json.dumps(result, indent=2))
    elif not args.stdout:
        print(f"[+] Kept {result['kept']:,} lines (dropped: {result['dropped']:,}, dups: {result['duplicates']:,})")
        print(f"    Saved: {result['output']}")
    return 0


def _cmd_merge(args: argparse.Namespace) -> int:
    inputs = [Path(p) for p in args.files]
    for p in inputs:
        if not p.is_file():
            sys.stderr.write(f"[-] File not found: {p}\n")
            return 1
    result = merge_wordlists(
        inputs,
        Path(args.output),
        dedup=not args.no_dedup,
        min_len=args.min_len,
        max_len=args.max_len,
        use_gzip=args.gzip,
    )
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"[+] Merged {result['files_read']} files -> {result['written']:,} lines (dups removed: {result['duplicates']:,})")
        print(f"    Saved: {result['output']}")
    return 0


def _cmd_split(args: argparse.Namespace) -> int:
    in_path = Path(args.file)
    if not in_path.is_file():
        sys.stderr.write(f"[-] File not found: {in_path}\n")
        return 1
    out_dir = Path(args.output_dir or f"{in_path.stem}_parts")
    parts = split_wordlist(
        in_path,
        out_dir,
        lines_per_part=args.lines,
        max_mb_per_part=args.size_mb,
        use_gzip=args.gzip,
    )
    if args.json:
        print(json.dumps({"parts": [str(p) for p in parts]}, indent=2))
    else:
        print(f"[+] Split into {len(parts)} parts inside {out_dir}")
        for p in parts:
            print(f"    - {p.name}")
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    compiler = find_cpp_compiler()
    src = find_cpp_source()
    out_dir = get_default_output_dir()
    free_b = get_free_space_bytes(out_dir)
    bin_path, compile_err = (None, None)
    if args.compile or (compiler and src):
        bin_path, compile_err = compile_cpp_engine(force=args.compile, quiet=True)

    report = {
        "app": __app_name__,
        "version": __version__,
        "os": os_label(),
        "python": sys.version.split()[0],
        "cpp_compiler": compiler,
        "cpp_source": str(src) if src else None,
        "cpp_binary": str(bin_path) if bin_path else None,
        "cpp_error": compile_err,
        "cache_dir": str(get_cache_dir()),
        "default_output_dir": str(out_dir),
        "free_space": format_bytes(free_b) if free_b is not None else "unknown",
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"{__app_name__} v{__version__}")
        print(f"  OS          : {report['os']}")
        print(f"  Python      : {report['python']}")
        print(f"  C++ Compiler: {compiler or 'not found (pure-Python fallback active)'}")
        print(f"  C++ Source  : {report['cpp_source'] or 'not found'}")
        print(f"  C++ Engine  : {'READY (' + str(bin_path) + ')' if bin_path else 'UNAVAILABLE (' + str(compile_err) + ')'}")
        print(f"  Output Dir  : {report['default_output_dir']}")
        print(f"  Free Space  : {report['free_space']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wlgen",
        description=(
            f"{__app_name__} v{__version__} — Cross-platform smart wordlist & mask generator "
            "(C++17 native engine + pure-Python fallback).\n"
            "Authorized use only: password auditing, security testing, and recovering your own files."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--lang", choices=["en", "hi"], default="en", help="Interactive language (en/hi)")
    parser.add_argument("--engine", choices=["auto", "cpp", "python"], default="auto", help="Generation engine")
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI colors")

    sub = parser.add_subparsers(dest="command")

    # generate
    p_gen = sub.add_parser("generate", aliases=["gen"], help="Generate targeted wordlist via flags")
    p_gen.add_argument("-m", "--mode", choices=["1", "2", "3"], default="3", help="1=numeric, 2=words, 3=mixed")
    p_gen.add_argument("-w", "--words", nargs="+", default=[], help="Target words / names / keywords")
    p_gen.add_argument("-n", "--nums", nargs="+", default=[], help="Target numbers / PINs / lucky digits")
    p_gen.add_argument("--phone", action="append", default=[], help="Phone number (auto-slices)")
    p_gen.add_argument("--dob", action="append", default=[], help="DOB / date (e.g. 15/08/1995 or 1995)")
    p_gen.add_argument("--id", action="append", default=[], help="Username / vehicle plate / ID")
    p_gen.add_argument("--range", action="append", default=[], help="Numeric range (e.g. 0000-9999 or 1000-2000:5)")
    p_gen.add_argument("--profile", help="Load target inputs from JSON profile")
    p_gen.add_argument("--save-profile", help="Save target inputs to JSON profile")
    p_gen.add_argument("--min-len", type=int, default=4, help="Minimum password length")
    p_gen.add_argument("--max-len", type=int, default=32, help="Maximum password length")
    p_gen.add_argument("--depth", type=int, choices=[1, 2, 3], default=2, help="Combo depth (1-3)")
    p_gen.add_argument("--leet", action="store_true", help="Add leet-speak mutations")
    p_gen.add_argument("--reverse", action="store_true", help="Add reversed word mutations")
    p_gen.add_argument("--basic-case", action="store_true", help="Skip UPPER and sWaP case variants")
    p_gen.add_argument("--no-digits", action="store_true", help="No digit suffixes in mode 2")
    p_gen.add_argument("--no-years", action="store_true", help="Exclude dynamic current-year suffixes")
    p_gen.add_argument("--suffixes", default=None, help="Custom comma-separated suffixes")
    p_gen.add_argument("--separators", default=None, help="Custom comma-separated separators")
    p_gen.add_argument("-l", "--limit", type=int, default=0, help="Max passwords (0 = all natural combos)")
    p_gen.add_argument("--pad", action="store_true", help="Pad with item@index to reach --limit")
    p_gen.add_argument("--max-size", default="2GB", help="Max output size safety cap (e.g. 500MB, 2GB, 0)")
    p_gen.add_argument("--no-dedup", action="store_true", help="Disable deduplication for max speed")
    p_gen.add_argument("--dedup-cap", type=int, default=2_000_000, help="Max entries held in dedup set")
    p_gen.add_argument("-o", "--output", help="Output file path")
    p_gen.add_argument("--stdout", action="store_true", help="Stream output to stdout")
    p_gen.add_argument("--gzip", action="store_true", help="Compress output with gzip (.gz)")
    p_gen.add_argument("--dry-run", action="store_true", help="Estimate and show sample passwords only")
    p_gen.add_argument("--sample", type=int, default=12, help="Sample count for --dry-run")
    p_gen.add_argument("--engine", choices=["auto", "cpp", "python"], default=argparse.SUPPRESS)
    p_gen.add_argument("--quiet", "-q", action="store_true")
    p_gen.add_argument("--json", action="store_true")
    p_gen.add_argument("--no-color", action="store_true", default=argparse.SUPPRESS)

    # mask
    p_mask = sub.add_parser("mask", help="Generate Crunch/Hashcat-style mask pattern wordlist")
    p_mask.add_argument("pattern", help="Pattern using ?l ?u ?d ?s ?a ?h ?H ?1 ?2 (e.g. Pass?d?d?d?d)")
    p_mask.add_argument("-1", "--cs1", default="", help="Custom charset for ?1")
    p_mask.add_argument("-2", "--cs2", default="", help="Custom charset for ?2")
    p_mask.add_argument("--min-len", type=int, default=0)
    p_mask.add_argument("--max-len", type=int, default=64)
    p_mask.add_argument("-l", "--limit", type=int, default=0)
    p_mask.add_argument("--max-size", default="2GB")
    p_mask.add_argument("-o", "--output")
    p_mask.add_argument("--stdout", action="store_true")
    p_mask.add_argument("--gzip", action="store_true")
    p_mask.add_argument("--dry-run", action="store_true")
    p_mask.add_argument("--sample", type=int, default=12)
    p_mask.add_argument("--engine", choices=["auto", "cpp", "python"], default=argparse.SUPPRESS)
    p_mask.add_argument("--quiet", "-q", action="store_true")
    p_mask.add_argument("--json", action="store_true")
    p_mask.add_argument("--no-color", action="store_true", default=argparse.SUPPRESS)

    # stats
    p_stats = sub.add_parser("stats", help="Show statistics for a wordlist file")
    p_stats.add_argument("file", help="Path to wordlist (.txt or .txt.gz)")
    p_stats.add_argument("--json", action="store_true")

    # filter
    p_flt = sub.add_parser("filter", help="Filter, deduplicate, sort, or shuffle a wordlist")
    p_flt.add_argument("file")
    p_flt.add_argument("-o", "--output")
    p_flt.add_argument("--stdout", action="store_true")
    p_flt.add_argument("--min-len", type=int, default=0)
    p_flt.add_argument("--max-len", type=int, default=0)
    p_flt.add_argument("--require-lower", action="store_true")
    p_flt.add_argument("--require-upper", action="store_true")
    p_flt.add_argument("--require-digit", action="store_true")
    p_flt.add_argument("--require-symbol", action="store_true")
    p_flt.add_argument("--regex")
    p_flt.add_argument("--dedup", action="store_true")
    p_flt.add_argument("--sort", action="store_true")
    p_flt.add_argument("--shuffle", action="store_true")
    p_flt.add_argument("-l", "--limit", type=int, default=0)
    p_flt.add_argument("--gzip", action="store_true")
    p_flt.add_argument("--json", action="store_true")

    # merge
    p_mrg = sub.add_parser("merge", help="Merge and deduplicate multiple wordlists")
    p_mrg.add_argument("files", nargs="+")
    p_mrg.add_argument("-o", "--output", required=True)
    p_mrg.add_argument("--no-dedup", action="store_true")
    p_mrg.add_argument("--min-len", type=int, default=0)
    p_mrg.add_argument("--max-len", type=int, default=0)
    p_mrg.add_argument("--gzip", action="store_true")
    p_mrg.add_argument("--json", action="store_true")

    # split
    p_spl = sub.add_parser("split", help="Split a large wordlist into parts")
    p_spl.add_argument("file")
    p_spl.add_argument("-o", "--output-dir")
    p_spl.add_argument("--lines", type=int, default=0, help="Max lines per part")
    p_spl.add_argument("--size-mb", type=float, default=0.0, help="Max MB per part")
    p_spl.add_argument("--gzip", action="store_true")
    p_spl.add_argument("--json", action="store_true")

    # doctor
    p_doc = sub.add_parser("doctor", help="Check OS, Python, C++ engine, and storage")
    p_doc.add_argument("--compile", action="store_true", help="Force recompile C++17 engine")
    p_doc.add_argument("--json", action="store_true")

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    ensure_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command is None:
            return run_interactive(
                lang=args.lang,
                engine=args.engine,
                use_color=False if args.no_color else None,
            )
        if args.command in ("generate", "gen"):
            return _cmd_generate(args)
        if args.command == "mask":
            return _cmd_mask(args)
        if args.command == "stats":
            return _cmd_stats(args)
        if args.command == "filter":
            return _cmd_filter(args)
        if args.command == "merge":
            return _cmd_merge(args)
        if args.command == "split":
            return _cmd_split(args)
        if args.command == "doctor":
            return _cmd_doctor(args)
        parser.print_help()
        return 1
    except KeyboardInterrupt:
        sys.stderr.write("\n[!] Interrupted.\n")
        return 130
    except (ValueError, RuntimeError, OSError) as exc:
        sys.stderr.write(f"[-] Error: {exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
