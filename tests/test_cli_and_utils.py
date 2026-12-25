"""Tests for wordlist utilities and CLI end-to-end commands."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from anamol_wlgen.cli import main as cli_main
from anamol_wlgen.utils_ops import compute_stats, filter_wordlist, merge_wordlists, split_wordlist


class TestUtilsAndCLI(unittest.TestCase):
    def test_stats_filter_merge_split(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            f1 = d / "a.txt"
            f2 = d / "b.txt"
            f1.write_text("alpha\nAlpha1!\nbeta\nalpha\n\n", encoding="utf-8")
            f2.write_text("beta\nGamma@2026\n123456\n", encoding="utf-8")

            st = compute_stats(f1)
            self.assertEqual(st["lines"], 5)
            self.assertEqual(st["empty_lines"], 1)
            self.assertEqual(st["duplicates_found"], 1)

            flt_out = d / "flt.txt"
            res_f = filter_wordlist(
                f1, flt_out, min_len=6, require_upper=True, require_symbol=True, dedup=True
            )
            self.assertEqual(res_f["kept"], 1)
            self.assertEqual(flt_out.read_text(encoding="utf-8").splitlines(), ["Alpha1!"])

            mrg_out = d / "merged.txt"
            res_m = merge_wordlists([f1, f2], mrg_out, dedup=True)
            self.assertEqual(res_m["files_read"], 2)
            self.assertEqual(res_m["duplicates"], 2)
            self.assertEqual(len(mrg_out.read_text(encoding="utf-8").splitlines()), 5)

            parts = split_wordlist(mrg_out, d / "parts", lines_per_part=2)
            self.assertEqual(len(parts), 3)

    def test_cli_dry_run_and_doctor(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["doctor", "--json"])
        self.assertEqual(rc, 0)
        doc = json.loads(buf.getvalue())
        self.assertIn("os", doc)
        self.assertIn("python", doc)

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = cli_main([
                "gen", "-m", "3", "-w", "Rahul", "--dob", "15/08/1995",
                "--dry-run", "--json", "--sample", "5"
            ])
        self.assertEqual(rc2, 0)
        dry = json.loads(buf2.getvalue())
        self.assertTrue(dry["dry_run"])
        self.assertEqual(len(dry["samples"]), 5)

    def test_cli_generate_and_profile(self):
        with tempfile.TemporaryDirectory() as td:
            prof = Path(td) / "target.wlprofile.json"
            out = Path(td) / "out.txt"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main([
                    "generate", "-m", "3", "-w", "Anamol", "--phone", "+919876543210",
                    "--save-profile", str(prof), "-o", str(out), "-l", "200",
                    "--engine", "python", "--json"
                ])
            self.assertEqual(rc, 0)
            self.assertTrue(prof.is_file())
            self.assertTrue(out.is_file())
            summary = json.loads(buf.getvalue())
            self.assertEqual(summary["count"], 200)

            out2 = Path(td) / "out2.txt"
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = cli_main([
                    "generate", "--profile", str(prof), "-o", str(out2), "-l", "50",
                    "--quiet", "--engine", "python"
                ])
            self.assertEqual(rc2, 0)
            self.assertEqual(len(out2.read_text(encoding="utf-8").splitlines()), 50)


if __name__ == "__main__":
    unittest.main()
