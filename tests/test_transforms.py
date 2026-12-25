"""Tests for smart input transforms and parsers."""

import unittest

from anamol_wlgen.platform_utils import parse_size, sanitize_filename
from anamol_wlgen.transforms import (
    build_pools,
    default_suffixes,
    expand_word,
    parse_date,
    parse_phone,
    parse_range,
)


class TestTransforms(unittest.TestCase):
    def test_expand_word_basic_and_mutations(self):
        v = expand_word("New Delhi", extra_case=True, leet=True, reverse=True)
        self.assertIn("new delhi", v)
        self.assertIn("NewDelhi", v)
        self.assertIn("new_delhi", v)
        self.assertIn("NEWDELHI", v)
        self.assertIn("ihledwen", [x.lower() for x in v])
        self.assertTrue(any("3" in x for x in v))  # leet e -> 3
        self.assertEqual(len(v), len(set(v)))  # no duplicates

    def test_parse_phone_slices(self):
        p = parse_phone("+91 98765-43210")
        self.assertIn("919876543210", p)
        self.assertIn("9876543210", p)
        self.assertIn("3210", p)
        self.assertIn("543210", p)
        self.assertIn("76543210", p)
        self.assertIn("9198", p)

    def test_parse_date_formats(self):
        d1 = parse_date("15/08/1995")
        for expected in ("15081995", "150895", "08151995", "19950815", "1995", "95", "1508", "0815"):
            self.assertIn(expected, d1)

        d2 = parse_date("1995-08-15")
        self.assertIn("15081995", d2)
        self.assertIn("1995", d2)

        d3 = parse_date("1999")
        self.assertIn("1999", d3)
        self.assertIn("99", d3)

    def test_parse_range_zero_pad_and_reverse(self):
        items, trunc = parse_range("0000-0005")
        self.assertFalse(trunc)
        self.assertEqual(items, ["0000", "0001", "0002", "0003", "0004", "0005"])

        items_rev, _ = parse_range("10-16:2")
        self.assertEqual(items_rev, ["10", "12", "14", "16"])

        items_swap, _ = parse_range("5-2")
        self.assertEqual(items_swap, ["2", "3", "4", "5"])

        items_cap, trunc_cap = parse_range("1-100", max_items=10)
        self.assertTrue(trunc_cap)
        self.assertEqual(len(items_cap), 10)

    def test_default_suffixes_mode_aware(self):
        num_sufs = default_suffixes("1")
        self.assertFalse(any("@" in s for s in num_sufs))
        word_pure = default_suffixes("2", no_digits=True)
        self.assertFalse(any(any(c.isdigit() for c in s) for s in word_pure))

    def test_build_pools_defaults_when_empty(self):
        words, nums, warnings = build_pools(mode="1")
        self.assertEqual(words, [])
        self.assertTrue(len(nums) > 0)
        self.assertEqual(warnings, [])

    def test_sanitize_filename_and_parse_size(self):
        self.assertEqual(sanitize_filename("CON"), "wl_CON")
        self.assertEqual(sanitize_filename('a/b:c*d?"e'), "a_b_c_d_e")
        self.assertEqual(parse_size("2MB"), 2 * 1024 * 1024)
        self.assertEqual(parse_size("0"), 0)
        with self.assertRaises(ValueError):
            parse_size("abc")


if __name__ == "__main__":
    unittest.main()
