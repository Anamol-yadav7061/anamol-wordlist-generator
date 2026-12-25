"""Tests for Python and C++17 generation engines."""

import gzip
import tempfile
import unittest
from pathlib import Path

from anamol_wlgen.engine import compile_cpp_engine, generate
from anamol_wlgen.generator import (
    GenerationConfig,
    estimate_mask_space,
    preview_samples,
    run_python_engine,
)


class TestEngines(unittest.TestCase):
    def _make_cfg(self, out_path: str, **kwargs) -> GenerationConfig:
        base = dict(
            mode="3",
            output=out_path,
            words=["ab", "a", "bc", "c", "Alpha"],
            nums=["12", "34"],
            suffixes=["", "123", "@123", "!"],
            separators=["", "_", "@"],
            min_len=3,
            max_len=16,
            dedup=True,
            depth=2,
            progress=False,
        )
        base.update(kwargs)
        return GenerationConfig(**base)

    def test_python_engine_zero_duplicates_and_bounds(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "py.txt"
            cfg = self._make_cfg(str(out))
            stats = run_python_engine(cfg)
            lines = out.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), stats.count)
            self.assertEqual(len(lines), len(set(lines)))  # zero duplicates!
            self.assertGreater(stats.duplicates, 0)  # collisions actually caught
            self.assertTrue(all(3 <= len(x) <= 16 for x in lines))

    def test_python_mask_and_gzip(self):
        total, length = estimate_mask_space("P?1?d", cs1="ab")
        self.assertEqual(total, 20)
        self.assertEqual(length, 3)

        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "mask.txt.gz"
            cfg = GenerationConfig(
                mode="mask",
                output=str(out),
                mask="P?1?d",
                cs1="ab",
                gzip_output=True,
                progress=False,
            )
            stats = run_python_engine(cfg)
            self.assertEqual(stats.count, 20)
            with gzip.open(out, "rt", encoding="utf-8") as fh:
                lines = [ln.strip() for ln in fh]
            self.assertEqual(len(lines), 20)
            self.assertEqual(lines[0], "Pa0")
            self.assertEqual(lines[-1], "Pb9")

    def test_python_pad_and_max_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "pad.txt"
            cfg = self._make_cfg(
                str(out),
                words=["user"],
                nums=[],
                suffixes=[""],
                separators=[""],
                min_len=4,
                max_len=12,
                max_count=50,
                pad=True,
            )
            stats = run_python_engine(cfg)
            lines = out.read_text(encoding="utf-8").splitlines()
            self.assertEqual(stats.count, 50)
            self.assertEqual(len(lines), len(set(lines)))
            self.assertTrue(all(4 <= len(x) <= 12 for x in lines))

            out_cap = Path(td) / "cap.txt"
            cfg_cap = self._make_cfg(str(out_cap), max_bytes=200)
            stats_cap = run_python_engine(cfg_cap)
            self.assertLessEqual(stats_cap.bytes_written, 200)
            self.assertEqual(stats_cap.stopped, "max_bytes")

    def test_cpp_engine_matches_python_parity(self):
        bin_path, err = compile_cpp_engine(quiet=True)
        if bin_path is None:
            self.skipTest(f"No C++ compiler available: {err}")

        with tempfile.TemporaryDirectory() as td:
            py_out = Path(td) / "py.txt"
            cpp_out = Path(td) / "cpp.txt"
            py_stats = generate(self._make_cfg(str(py_out)), engine="python", quiet=True)
            cpp_stats = generate(self._make_cfg(str(cpp_out)), engine="cpp", quiet=True)

            py_lines = py_out.read_text(encoding="utf-8").splitlines()
            cpp_lines = cpp_out.read_text(encoding="utf-8").splitlines()
            self.assertEqual(cpp_stats.engine, "cpp")
            self.assertEqual(cpp_stats.count, py_stats.count)
            self.assertEqual(cpp_lines, py_lines)

            # Test C++ mask + gzip
            gz_out = Path(td) / "cpp_mask.txt.gz"
            cfg_m = GenerationConfig(
                mode="mask",
                output=str(gz_out),
                mask="X?1?d",
                cs1="qr",
                gzip_output=True,
                progress=False,
            )
            m_stats = generate(cfg_m, engine="cpp", quiet=True)
            self.assertEqual(m_stats.count, 20)
            with gzip.open(gz_out, "rt", encoding="utf-8") as fh:
                self.assertEqual(len(fh.read().splitlines()), 20)

    def test_preview_samples_no_file_created(self):
        cfg = self._make_cfg("/nonexistent/should_not_exist.txt")
        samples = preview_samples(cfg, limit=5)
        self.assertEqual(len(samples), 5)
        self.assertFalse(Path("/nonexistent/should_not_exist.txt").exists())


if __name__ == "__main__":
    unittest.main()
