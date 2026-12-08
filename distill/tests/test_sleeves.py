"""sleeves.choose: which garments a --sleeves run keeps."""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from sleeves import choose  # noqa: E402


class ChooseTests(unittest.TestCase):
    def test_short_keeps_bare_forearms(self):
        self.assertTrue(choose({"short": 0.7, "sleeveless": 0.1, "long": 0.2}, "short", 0.1))
        self.assertTrue(choose({"short": 0.2, "sleeveless": 0.6, "long": 0.2}, "short", 0.1))  # a tank top counts
        self.assertFalse(choose({"short": 0.3, "sleeveless": 0.1, "long": 0.6}, "short", 0.1))

    def test_margin_drops_unsure_photos(self):
        self.assertFalse(choose({"short": 0.4, "sleeveless": 0.12, "long": 0.48}, "short", 0.1))
        self.assertTrue(choose({"short": 0.4, "sleeveless": 0.12, "long": 0.48}, "short", 0.0))

    def test_long(self):
        self.assertTrue(choose({"short": 0.1, "sleeveless": 0.05, "long": 0.85}, "long", 0.1))
        self.assertFalse(choose({"short": 0.5, "sleeveless": 0.1, "long": 0.4}, "long", 0.1))


if __name__ == "__main__":
    unittest.main()
