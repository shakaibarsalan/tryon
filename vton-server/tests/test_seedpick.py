"""Tests for seedpick.py's pure parts. Stdlib only, no model needed."""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from seedpick import best_seed, parse_seeds  # noqa: E402


class SeedPickTests(unittest.TestCase):
    def test_parse_seeds(self):
        self.assertEqual(parse_seeds("2, 42,1"), (2, 42, 1))
        self.assertEqual(parse_seeds("5,5,3,"), (5, 3))
        self.assertEqual(parse_seeds(""), ())
        with self.assertRaises(ValueError):
            parse_seeds("2,x")
        with self.assertRaises(ValueError):
            parse_seeds("-1")

    def test_best_seed(self):
        self.assertEqual(best_seed({2: 0.55, 42: 0.61, 1: 0.58}, (2, 42, 1)), 42)
        self.assertEqual(best_seed({2: 0.6, 42: 0.6}, (2, 42)), 2)  # a tie goes to the first listed
        self.assertEqual(best_seed({2: None, 42: 0.3}, (2, 42)), 42)  # unscored counts lowest
        self.assertEqual(best_seed({2: None, 42: None}, (2, 42)), 2)
        self.assertEqual(best_seed({}, (7, 8)), 7)


if __name__ == "__main__":
    unittest.main()
