"""Tests for score_pairs.py. Choosing pairs needs only the standard library; the measuring helpers need
numpy (the FASHN venv) and are skipped without it.

    python3 -m unittest discover -s distill/tests
    ~/Drive/vton-upstream/.venv/bin/python -m unittest discover -s distill/tests
"""

from __future__ import annotations

import csv
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

try:
    import numpy as np
except ImportError:  # system python
    np = None

from score_pairs import FIELDS, band, keep, kept_table, read_scores  # noqa: E402


class KeepTests(unittest.TestCase):
    rows = [
        {"name": "good.npz", "garment": 0.62, "background": 0.02, "face": 0.005},
        {"name": "lost-logo.npz", "garment": 0.21, "background": 0.02, "face": 0.005},
        {"name": "smeared-table.npz", "garment": 0.60, "background": 0.11, "face": None},
        {"name": "new-face.npz", "garment": 0.60, "background": 0.02, "face": 0.08},
        {"name": "no-garment-found.npz", "garment": None, "background": 0.02, "face": None},
    ]

    def test_defaults_keep_everything(self):
        self.assertEqual(keep(self.rows), {r["name"] for r in self.rows})

    def test_each_limit_drops_its_failure(self):
        self.assertEqual(keep(self.rows, min_garment=0.3, max_background=0.08, max_face=0.03), {"good.npz", "no-garment-found.npz"})
        self.assertNotIn("lost-logo.npz", keep(self.rows, min_garment=0.3))
        self.assertIn("no-garment-found.npz", keep(self.rows, min_garment=0.3))  # unmeasured: not held against it
        self.assertIn("smeared-table.npz", keep(self.rows, max_face=0.03))  # no face: not held against it
        self.assertNotIn("smeared-table.npz", keep(self.rows, max_background=0.08))

    def test_reads_what_main_writes(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "scores.csv")
            with open(path, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=FIELDS)
                w.writeheader()
                w.writerow({"name": "000001.npz", "garment": 0.5, "background": "", "face": 0.01, "garment_cls": 0.4, "garment_px": 900, "background_px": 0, "face_px": 500, "garment_from": "drawn"})
            (row,) = read_scores(path)
        self.assertEqual(row["name"], "000001.npz")
        self.assertEqual(row["garment"], 0.5)
        self.assertIsNone(row["background"])
        self.assertEqual(keep([row], min_garment=0.4, max_background=0.05), {"000001.npz"})

    def test_band_spreads_from_low_to_high(self):
        rows = [{"name": f"{i:03d}.npz", "garment": i / 100, "background": 0.01} for i in range(100)]
        rows.append({"name": "none.npz", "garment": None, "background": 0.01})
        picked = band(rows, "garment", 0.10, 0.20, 3)
        self.assertEqual(picked, ["010.npz", "015.npz", "020.npz"])  # lowest, middle, highest
        self.assertEqual(len(band(rows, "garment", 0.10, 0.20, 50)), 11)  # all of them when few
        self.assertEqual(band(rows, None, 0, 0, 5), ["none.npz"])  # garment not measured

    def test_kept_table(self):
        lines = kept_table(self.rows, (0.0, 0.3), (1.0, 0.08))
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[1].split()[-2:], ["5", "4"])
        self.assertEqual(lines[2].split()[-2:], ["4", "3"])


@unittest.skipIf(np is None, "numpy not installed")
class MeasureTests(unittest.TestCase):
    def test_garment_box_finds_the_garment_on_its_backdrop(self):
        from score_pairs import garment_box, product_mask

        photo = np.full((100, 80, 3), 245, np.uint8)
        photo[20:70, 10:60] = (30, 60, 140)
        self.assertEqual(garment_box(photo), (20, 70, 10, 60))
        self.assertEqual(int(product_mask(photo).sum()), 50 * 50)

    def test_dilate_and_mean_change(self):
        from score_pairs import dilate, mean_change

        m = np.zeros((9, 9), bool)
        m[4, 4] = True
        self.assertEqual(int(dilate(m, 1).sum()), 9)
        self.assertEqual(int(dilate(m, 0).sum()), 1)
        a = np.zeros((9, 9, 3), np.uint8)
        b = a.copy()
        b[0:3] = 255
        everything = np.ones((9, 9), bool)
        self.assertAlmostEqual(mean_change(a, b, everything), 3 / 9)
        self.assertIsNone(mean_change(a, b, np.zeros((9, 9), bool)))

    def test_patch_match_both_ways(self):
        from score_pairs import patch_match

        e = np.eye(4)
        self.assertAlmostEqual(patch_match(e[:2], e[:2]), 1.0)
        # One of the product's two features is missing from the drawing: half credit that way.
        self.assertAlmostEqual(patch_match(e[:2], e[:1]), (0.5 + 1.0) / 2)
        self.assertIsNone(patch_match(e[:0], e[:2]))

    def test_drawn_garment_is_new_clothes_only(self):
        from score_pairs import CLOTHES, drawn_garment

        person = np.zeros((60, 40, 3), np.uint8)
        target = person.copy()
        target[10:30] = 200  # a new top
        classes = np.zeros((60, 40), int)
        classes[10:50] = CLOTHES  # clothes, trousers (unchanged) included
        mine = drawn_garment(person, target, classes, (0, 60, 0, 40))
        self.assertTrue(mine[15, 20])
        self.assertFalse(mine[45, 20])  # trousers it left alone

    def test_triplet_from_a_preview(self):
        from PIL import Image
        from score_pairs import load_triplet

        row = np.concatenate([np.full((30, 20, 3), v, np.uint8) for v in (10, 120, 240)], axis=1)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "000001.jpg")
            Image.fromarray(row).save(path, quality=95)
            ca, garment, target = load_triplet(path)
        self.assertEqual(ca.shape, (30, 20, 3))
        self.assertLess(abs(int(garment.mean()) - 120), 4)

    def test_review_counts_and_sheets_without_scoring(self):
        from PIL import Image
        from score_pairs import review

        with tempfile.TemporaryDirectory() as d:
            files = []
            scores = os.path.join(d, "scores.csv")
            with open(scores, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=FIELDS)
                w.writeheader()
                for i, (g, b) in enumerate([(0.15, 0.02), (0.6, 0.2), (None, 0.5), (0.7, 0.01)]):
                    path = os.path.join(d, f"{i:06d}.jpg")
                    Image.fromarray(np.full((30, 60, 3), 40 * i, np.uint8)).save(path)
                    files.append(path)
                    w.writerow({"name": os.path.basename(path), "garment": "" if g is None else g, "background": b, "face": ""})
            out = os.path.join(d, "review")
            lines = review(scores, files, out)
            self.assertTrue(lines[0].startswith("4 pairs scored, 1 without"))
            self.assertEqual(sorted(os.listdir(out)), ["band-background-0.1-0.34.jpg", "band-garment-0.12-0.24.jpg", "no-garment.jpg"])


if __name__ == "__main__":
    unittest.main()
