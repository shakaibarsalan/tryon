"""Tests for the webcam framing (framing.py) and the Kaggle notebook builder. Standard library only:

    python3 -m unittest discover -s distill/tests
"""

from __future__ import annotations

import base64
import io
import json
import os
import random
import sys
import tarfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "kaggle"))

from framing import MIN_CHEST, webcam_box  # noqa: E402


def body(nose=(500, 200), shoulders=((580, 300), (420, 300)), score=0.9):
    """17 COCO points: the nose, both shoulders (left, right: facing the camera, their left shoulder
    is on the picture's right), everything else unseen."""
    pts = [(0.0, 0.0, 0.0)] * 17
    pts[0] = (*nose, score)
    pts[5] = (*shoulders[0], score)
    pts[6] = (*shoulders[1], score)
    return pts


class WebcamBoxTests(unittest.TestCase):
    def test_frames_head_to_chest_like_the_extension(self):
        for seed in range(50):
            box = webcam_box(body(), 1000, 1400, random.Random(seed))
            self.assertIsNotNone(box)
            left, top, right, bottom = box
            sw = 160
            self.assertLess(top, 200 - 0.3 * sw)  # room above the crown
            self.assertGreaterEqual(bottom - 300, MIN_CHEST * sw - 1)  # chest the extension needs
            self.assertLessEqual(bottom - 300, 1.5 * sw + 1)  # not the whole body
            w, h = right - left, bottom - top
            self.assertGreaterEqual(w, 1.4 * sw - 1)  # shoulders and upper arms
            self.assertGreaterEqual(w, h * 3 / 4 - 2)  # at least portrait 3:4 (four edges rounded)
            self.assertAlmostEqual((left + right) / 2, 500, delta=1)  # centred on the shoulders

    def test_stays_inside_the_photo(self):
        box = webcam_box(body(nose=(90, 120), shoulders=((180, 220), (20, 220))), 600, 380, random.Random(1))
        left, top, right, bottom = box
        self.assertGreaterEqual(left, 0)
        self.assertGreaterEqual(top, 0)
        self.assertLessEqual(right, 600)
        self.assertLessEqual(bottom, 380)

    def test_unusable_people(self):
        rng = random.Random(0)
        self.assertIsNone(webcam_box(body(score=0.1), 1000, 1400, rng))  # not seen
        self.assertIsNone(webcam_box(body(shoulders=((505, 300), (495, 300))), 1000, 1400, rng))  # too small
        self.assertIsNone(webcam_box(body(nose=(500, 350)), 1000, 1400, rng))  # upside down
        self.assertIsNone(webcam_box(body(), 1000, 360, rng))  # no chest below the shoulders
        self.assertIsNone(webcam_box([], 1000, 1400, rng))


class SnapshotBoxTests(unittest.TestCase):
    """framing.snapshot_box against the extension's planSnapshot rules (framing.ts)."""

    def frame(self, wrist_y=650.0, nose_x=640.0):
        pts = [(0.0, 0.0, 0.0)] * 17
        pts[0] = (nose_x, 260.0, 0.9)
        pts[5] = (760.0, 420.0, 0.9)  # left shoulder, on the picture's right
        pts[6] = (520.0, 420.0, 0.9)
        pts[9] = (780.0, wrist_y, 0.9)
        pts[10] = (500.0, wrist_y, 0.9)
        return pts

    def test_full_height_centred_on_the_shoulders(self):
        from framing import snapshot_box

        left, top, right, bottom = snapshot_box(self.frame(), 1280, 720)
        self.assertEqual((top, bottom), (0, 720))
        self.assertEqual(right - left, round(720 * 3 / 4))  # 3:4, 540 wide (1.4 shoulder widths is 336)
        self.assertAlmostEqual((left + right) / 2, 640, delta=1)

    def test_refuses_what_the_extension_refuses(self):
        from framing import snapshot_box

        self.assertIsNone(snapshot_box(self.frame(wrist_y=300), 1280, 720))  # hand up by the face
        self.assertIsNone(snapshot_box(self.frame(nose_x=900), 1280, 720))  # turned away
        self.assertIsNone(snapshot_box(self.frame(), 1280, 500))  # no chest in view


class FacingAndPaddingTests(unittest.TestCase):
    def test_facing_camera(self):
        from framing import facing_camera

        self.assertTrue(facing_camera(body()))  # their left shoulder on the picture's right
        self.assertFalse(facing_camera(body(shoulders=((420, 300), (580, 300)))))  # seen from behind
        self.assertFalse(facing_camera(body(score=0.1)))
        self.assertFalse(facing_camera([]))

    def test_content_box_inside_black_bars(self):
        from framing import content_box

        rows = [0] * 100 + [200] * 600 + [0] * 164  # bars above and below a 600-row picture
        cols = [180] * 576
        self.assertEqual(content_box(rows, cols), (100, 700, 0, 576))
        self.assertEqual(content_box([0, 2, 0], [0, 1]), (0, 3, 0, 2))  # all black: keep everything


class PeoplePromptTests(unittest.TestCase):
    """make_people.prompt_for: the laptop's own view, and nothing CLIP would cut off (the exact token
    count is checked on the GPU with SDXL's tokenizer; 52 words measured at most 73 tokens)."""

    def test_prompts_describe_the_webcam_view(self):
        from make_people import HAIR, prompt_for

        for seed in range(500):
            text = prompt_for(random.Random(seed))
            self.assertNotIn("laptop", text)  # drew people seen from across the desk
            self.assertNotIn("desk", text)
            self.assertIn("looking into the lens", text)
            self.assertLessEqual(len(text.split()), 52)
            if " woman " in text:
                self.assertFalse(any(h in text for h in HAIR["man"] if h not in HAIR["woman"]))


    def test_hand_at_face_prompts_lead_with_the_pose_in_long_sleeves(self):
        from make_people import HAND_AT_FACE, SHORT_SLEEVES, prompt_for

        for seed in range(500):
            text = prompt_for(random.Random(seed), HAND_AT_FACE)
            pose = next(p for p in HAND_AT_FACE if p in text)
            self.assertLess(text.index(pose), text.index("wearing"))
            self.assertIn("long-sleeved", text)
            self.assertFalse(any(t in text for t in SHORT_SLEEVES))
            self.assertIn("looking into the lens", text)
            self.assertNotIn("laptop", text)
            self.assertLessEqual(len(text.split()), 52)


class NotebookTests(unittest.TestCase):
    def test_notebook_carries_the_code_and_the_run(self):
        from build_notebook import notebook

        nb = notebook("pairs", "--clips 10 --pairs 20")
        json.dumps(nb)  # valid JSON
        self.assertEqual(nb["metadata"]["kaggle"]["accelerator"], "nvidiaTeslaT4")
        src = ["".join(c["source"]) for c in nb["cells"]]
        self.assertIn("!python -u /tmp/tryon/code/distill/kaggle/run.py pairs --clips 10 --pairs 20 2>&1", src[2])
        self.assertIn("DONE-pairs.json", src[3])
        data = src[1].split('"""')[1]
        with tarfile.open(fileobj=io.BytesIO(base64.b64decode("".join(data.split()))), mode="r:gz") as t:
            names = set(t.getnames())
        for want in ("distill/kaggle/run.py", "distill/make_pairs.py", "distill/train.py", "distill/gan.py", "distill/framing.py", "vton-server/runner.py", "vton-server/student.py"):
            self.assertIn(want, names)
        self.assertFalse(any("tests" in n for n in names))


if __name__ == "__main__":
    unittest.main()
