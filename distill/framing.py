"""Webcam-style framing for teacher pairs.

Live AI sends the extension's snapshot crop (extension/src/lib/mirror/framing.ts, planSnapshot): a
laptop camera's full frame height, centred on the shoulders, at least portrait 3:4 and 2.4 shoulder
widths wide, with at least 0.6 shoulder widths of chest below the shoulders. ViViD's people are
full-body catwalk shots, so for tops a share of the pairs crops them to that framing instead: a little
head room, the bottom edge between mid-chest and the waist, and a webcam's JPEG compression.

Standard library only, so it's tested without numpy or a model.
"""

from __future__ import annotations

import math
import random
from typing import Optional, Sequence, Tuple

NOSE, L_SHOULDER, R_SHOULDER = 0, 5, 6
SEEN = 0.3  # keypoint score that counts as visible (runner.VISIBLE)
MIN_CHEST = 0.6  # framing.ts MIN_CHEST: shoulder widths of chest the extension needs below the shoulders
ARMS = 2.4  # framing.ts: crop width in shoulder widths, so the sleeves stay inside


def webcam_box(points: Sequence[Sequence[float]], width: int, height: int, rng: random.Random) -> Optional[Tuple[int, int, int, int]]:
    """A crop (left, top, right, bottom) of a full-body photo that frames the person the way a laptop
    camera at a desk does. `points` are the 17 COCO body keypoints (x, y, score) in pixels. None when
    the face or shoulders aren't seen, or the person is too small to crop."""
    if len(points) <= R_SHOULDER:
        return None
    nose, ls, rs = points[NOSE], points[L_SHOULDER], points[R_SHOULDER]
    if min(nose[2], ls[2], rs[2]) < SEEN:
        return None
    sw = math.hypot(ls[0] - rs[0], ls[1] - rs[1])
    mx, my = (ls[0] + rs[0]) / 2, (ls[1] + rs[1]) / 2
    if sw < 16 or nose[1] >= my:
        return None
    # The crown is about a third of a shoulder width above the nose; a webcam leaves a little room over it.
    top = max(0.0, nose[1] - rng.uniform(0.45, 0.8) * sw)
    bottom = min(float(height), my + rng.uniform(MIN_CHEST + 0.15, 1.5) * sw)
    if bottom - my < MIN_CHEST * sw:
        return None
    w = min(float(width), max((bottom - top) * 3 / 4, ARMS * sw))
    left = min(max(mx - w / 2, 0.0), width - w)
    return int(round(left)), int(round(top)), int(round(left + w)), int(round(bottom))


def webcam_quality(rng: random.Random) -> int:
    """JPEG quality for the crop: browsers encode camera snapshots at 0.8-0.92."""
    return rng.randint(72, 92)
