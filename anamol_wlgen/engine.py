"""Engine dispatcher: compiles and runs the native C++17 engine when available, with Python fallback."""

from __future__ import annotations

import gzip
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

from .generator import GenerationConfig, GenerationStats, run_python_engine
from .platform_utils import (
    find_cpp_compiler,
    find_cpp_source,
    get_cache_dir,
    get_temp_dir,
    is_windows,
)


def get_binary_path() -> Path:
    exe = "generator_bin.exe" if is_windows() else "generator_bin"
    return get_cache_dir() / exe


def compile_cpp_engine(force: bool = False, quiet: bool = False) -> tuple[Optional[Path], Optional[str]]:
    """Compile native/generator.cpp into the user cache directory.

    Returns (binary_path, error_message). Never installs system packages automatically.
    """
    src = find_cpp_source()
    if src is None:
        return None, "native/generator.cpp not found."

    bin_path = get_binary_path()
    try:
        if (
            not force
            and bin_path.is_file()
            and bin_path.stat().st_mtime >= src.stat().st_mtime
        ):
            return bin_path, None
    except OSError:
        pass

    compiler = find_cpp_compiler()
    if compiler is None:
        return None, "No C++ compiler found (g++, clang++, c++). Falling back to Python engine."

    try:
        bin_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return None, f"Cannot create cache directory {bin_path.parent}: {exc}"

    if Path(compiler).name.lower().startswith("cl"):
        cmd = [compiler, "/O2", "/std:c++17", "/EHsc", str(src), f"/Fe:{bin_path}"]
    else:
        cmd = [compiler, "-O3", "-std=c++17", "-DNDEBUG", str(src), "-o", str(bin_path)]

    if not quiet:
        sys.stderr.write(f"[*] Compiling C++17 engine using {Path(compiler).name}...\n")
        sys.stderr.flush()

    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"C++ compilation failed: {exc}"

    if res.returncode != 0:
        msg = (res.stderr or res.stdout or "").strip()
        return None, f"C++ compilation error (exit {res.returncode}): {msg[:400]}"

    try:
        if not is_windows():
            os.chmod(bin_path, 0o755)
    except OSError:
        pass

    return bin_path, None


def _encode_marker(value: str) -> str:
    return "<EMPTY>" if value == "" else value


def _write_config_file(cfg: GenerationConfig, out_target: str) -> Path:
    tmp_dir = get_temp_dir()
    fd, path_str = tempfile.mkstemp(prefix="anamol_wlgen_", suffix=".cfg", dir=str(tmp_dir))
    path = Path(path_str)
    lines = [
        f"mode={cfg.mode}",
        f"output={out_target}",
        f"max_count={cfg.max_count}",
        f"max_bytes={cfg.max_bytes}",
        f"min_len={cfg.min_len}",
        f"max_len={cfg.max_len}",
        f"dedup={'1' if cfg.dedup else '0'}",
        f"dedup_cap={cfg.dedup_cap}",
        f"pad={'1' if cfg.pad else '0'}",
        f"depth={cfg.depth}",
        f"progress={'1' if cfg.progress else '0'}",
    ]
    if cfg.mode == "mask":
        lines.append(f"mask={cfg.mask}")
        if cfg.cs1:
            lines.append(f"cs1={cfg.cs1}")
        if cfg.cs2:
            lines.append(f"cs2={cfg.cs2}")
    lines.append("[words]")
    lines.extend(w.replace("\n", " ").replace("\r", "") for w in cfg.words if w)
    lines.append("[nums]")
    lines.extend(n.replace("\n", " ").replace("\r", "") for n in cfg.nums if n)
    lines.append("[suffixes]")
    lines.extend(_encode_marker(s.replace("\n", "").replace("\r", "")) for s in cfg.suffixes)
    lines.append("[separators]")
    lines.extend(_encode_marker(s.replace("\n", "").replace("\r", "")) for s in cfg.separators)

    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def _parse_stats_line(line: str, stats: GenerationStats) -> bool:
    if not line.startswith("STATS:"):
        return False
    try:
        data = json.loads(line[len("STATS:"):])
        stats.count = int(data.get("count", 0))
        stats.bytes_written = int(data.get("bytes", 0))
        stats.duplicates = int(data.get("duplicates", 0))
        stats.dedup_capped = bool(data.get("dedup_capped", False))
        stats.elapsed = float(data.get("elapsed", 0.0))
        stats.stopped = str(data.get("stopped", "done"))
        return True
    except (ValueError, TypeError):
        return False


def _run_cpp_engine(bin_path: Path, cfg: GenerationConfig) -> GenerationStats:
    use_gz = cfg.gzip_output or (cfg.output != "-" and cfg.output.endswith(".gz"))
    to_stdout = cfg.output == "-"

    if not to_stdout:
        Path(cfg.output).parent.mkdir(parents=True, exist_ok=True)

    # For gzip output, stream C++ stdout directly into gzip writer
    cpp_out_target = "-" if (to_stdout or use_gz) else cfg.output
    cfg_path = _write_config_file(cfg, cpp_out_target)
    stats = GenerationStats(engine="cpp", output_path=cfg.output)

    try:
        if use_gz:
            import threading

            if to_stdout:
                gz_file = gzip.GzipFile(fileobj=sys.stdout.buffer, mode="wb", compresslevel=5)
            else:
                gz_file = gzip.open(cfg.output, "wb", compresslevel=5)
            stderr_chunks: list[bytes] = []
            try:
                proc = subprocess.Popen(
                    [str(bin_path), "--config", str(cfg_path)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                assert proc.stdout is not None
                assert proc.stderr is not None

                def _drain_stderr() -> None:
                    while True:
                        block = proc.stderr.read(4096)  # type: ignore[union-attr]
                        if not block:
                            break
                        stderr_chunks.append(block)

                err_thread = threading.Thread(target=_drain_stderr, daemon=True)
                err_thread.start()
                while True:
                    chunk = proc.stdout.read(262_144)
                    if not chunk:
                        break
                    gz_file.write(chunk)
                rc = proc.wait()
                err_thread.join(timeout=5)
                stderr_raw = b"".join(stderr_chunks).decode("utf-8", errors="replace")
            finally:
                if proc.stdout is not None:
                    proc.stdout.close()
                if proc.stderr is not None:
                    proc.stderr.close()
                gz_file.close()
        else:
            stdout_dest = sys.stdout.buffer if to_stdout else subprocess.DEVNULL
            proc = subprocess.Popen(
                [str(bin_path), "--config", str(cfg_path)],
                stdout=stdout_dest,
                stderr=subprocess.PIPE,
                text=False,
            )
            assert proc.stderr is not None
            stderr_lines: list[str] = []
            buf = ""
            while True:
                data = proc.stderr.read(256)
                if not data:
                    break
                text = data.decode("utf-8", errors="replace")
                buf += text
                while "\r" in buf or "\n" in buf:
                    idx_r = buf.find("\r")
                    idx_n = buf.find("\n")
                    positions = [p for p in (idx_r, idx_n) if p != -1]
                    cut = min(positions)
                    part = buf[:cut]
                    buf = buf[cut + 1:]
                    if part.startswith("PROGRESS:") and cfg.progress:
                        parts = part.split(":")
                        if len(parts) == 4:
                            try:
                                cnt = int(parts[1])
                                mb = float(parts[2])
                                rate = float(parts[3])
                                sys.stderr.write(f"\r  [+] {cnt:,} words | {mb:.2f} MB | {rate:,.0f}/s")
                                sys.stderr.flush()
                            except ValueError:
                                pass
                    elif part:
                        stderr_lines.append(part)
            if buf.strip():
                stderr_lines.append(buf.strip())
            stderr_raw = "\n".join(stderr_lines)
            proc.stderr.close()
            rc = proc.wait()

        if cfg.progress:
            sys.stderr.write("\r" + " " * 64 + "\r")
            sys.stderr.flush()

        for line in stderr_raw.splitlines():
            _parse_stats_line(line.strip(), stats)

        if rc != 0:
            err_lines = [ln for ln in stderr_raw.splitlines() if ln.startswith("ERROR:")]
            detail = err_lines[0] if err_lines else f"exit code {rc}"
            raise RuntimeError(f"C++ engine failed: {detail}")

        return stats
    finally:
        try:
            cfg_path.unlink(missing_ok=True)
        except OSError:
            pass


def generate(
    cfg: GenerationConfig,
    *,
    engine: str = "auto",
    quiet: bool = False,
) -> GenerationStats:
    """Run generation using requested engine ('auto', 'cpp', or 'python')."""
    cfg.validate()
    if engine not in ("auto", "cpp", "python"):
        raise ValueError(f"Unknown engine: {engine!r} (choose auto, cpp, or python)")

    if engine == "python":
        return run_python_engine(cfg)

    bin_path, err = compile_cpp_engine(quiet=quiet or (cfg.output == "-"))
    if bin_path is None:
        if engine == "cpp":
            raise RuntimeError(err or "C++ engine unavailable.")
        if not quiet:
            sys.stderr.write(f"[!] {err}\n")
        return run_python_engine(cfg)

    return _run_cpp_engine(bin_path, cfg)
