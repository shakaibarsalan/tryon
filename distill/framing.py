"""Webcam-style framing for teacher pairs.

Live AI sends the extension's snapshot crop (extension/src/lib/mirror/framing.ts, planSnapshot): a
laptop camera's full frame height, centred on the shoulders, portrait 3:4 unless the shoulders need
more (at least 1.4 shoulder widths wide), with at least 0.6 shoulder widths of chest below the shoulders. ViViD's people are
full-body catwalk shots, so for tops a share of the pairs crops them to that framing instead: a little
head room, the bottom edge between mid-chest and the waist, and a webcam's JPEG compression.

Standard library only, so it's tested without numpy or a model.
"""

from __future__ import annotations

import math
import random
from typing import Optional, Sequence, Tuple

NOSE, L_SHOULDER, R_SHOULDER, L_WRIST, R_WRIST = 0, 5, 6, 9, 10
SEEN = 0.3  # keypoint score that counts as visible (runner.VISIBLE)
MIN_CHEST = 0.6  # framing.ts MIN_CHEST: shoulder widths of chest the extension needs below the shoulders
MIN_WIDTH = 1.4  # framing.ts MIN_WIDTH: least crop width in shoulder widths (shoulders and upper arms)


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
    w = min(float(width), max((bottom - top) * 3 / 4, MIN_WIDTH * sw))
    left = min(max(mx - w / 2, 0.0), width - w)
    return int(round(left)), int(round(top)), int(round(left + w)), int(round(bottom))


def snapshot_box(points: Sequence[Sequence[float]], width: int, height: int) -> Optional[Tuple[int, int, int, int]]:
    """The crop the extension sends from a whole webcam frame (framing.ts planSnapshot, with COCO
    keypoints): full height, centred on the shoulders, max(3:4, 1.4 shoulder widths) wide. None where
    the extension would ask the person to change something first: shoulders unseen, not facing the
    camera, a hand raised above the shoulders, or too little chest in view."""
    if len(points) <= R_WRIST:
        return None
    ls, rs, nose = points[L_SHOULDER], points[R_SHOULDER], points[NOSE]
    if min(ls[2], rs[2]) < SEEN:
        return None
    sw = math.hypot(ls[0] - rs[0], ls[1] - rs[1])
    mx, my = (ls[0] + rs[0]) / 2, (ls[1] + rs[1]) / 2
    if sw < 1 or (nose[2] >= SEEN and not min(ls[0], rs[0]) <= nose[0] <= max(ls[0], rs[0])):
        return None
    if any(points[i][2] >= SEEN and points[i][1] < my for i in (L_WRIST, R_WRIST)):
        return None
    if height - my < MIN_CHEST * sw:
        return None
    w = min(width, max(round(height * 3 / 4), round(sw * MIN_WIDTH)))
    left = round(min(max(mx - w / 2, 0), width - w))
    return left, 0, left + w, height


def facing_camera(points: Sequence[Sequence[float]]) -> bool:
    """True when both shoulders are seen and the person faces the camera: their left shoulder is on
    the picture's right. The extension sends only such frames ("Face the camera straight on"), and
    catwalk videos turn round."""
    if len(points) <= R_SHOULDER:
        return False
    ls, rs = points[L_SHOULDER], points[R_SHOULDER]
    return min(ls[2], rs[2]) >= SEEN and ls[0] > rs[0]


def content_box(row_max: Sequence[int], col_max: Sequence[int], floor: int = 3) -> Tuple[int, int, int, int]:
    """(top, bottom, left, right) of a picture inside FASHN's black padding, from the brightest value
    of each row and column. A webcam crop is wider than FASHN's 2:3 frame, so it gets bars above and
    below; the server crops them off, so training shouldn't care what the model paints there."""
    rows = [i for i, v in enumerate(row_max) if v > floor]
    cols = [i for i, v in enumerate(col_max) if v > floor]
    if not rows or not cols:
        return 0, len(row_max), 0, len(col_max)
    return rows[0], rows[-1] + 1, cols[0], cols[-1] + 1


def webcam_quality(rng: random.Random) -> int:
    """JPEG quality for the crop: browsers encode camera snapshots at 0.8-0.92."""
    return rng.randint(72, 92)
