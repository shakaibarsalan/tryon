"""Choosing the noise seed of a live session.

With the distilled student the seed changes a render more than four training rounds did: on the owner's
own frames (Dec 2026) seed 42 often lost a shirt's collar and buttons while seed 2 kept them, and no one
seed was best for every garment. So a live session renders its first keyframe with a few seeds, keeps
the one whose garment looks most like the product photo, and renders every later keyframe with it
(consecutive keyframes then look alike, which keeps the switch between them small).

The measure is distill/score_pairs.py's garment score: DINOv2-small patch features of the product photo
against the clothes in the render, both ways. It runs on the CPU in about 0.2 s a render.
"""

from __future__ import annotations

import logging
import os
import sys
from typing import Dict, Optional, Sequence

log = logging.getLogger("vton.seedpick")

DISTILL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "distill")


def parse_seeds(text: str) -> tuple:
    """'2, 42,1' -> (2, 42, 1); duplicates dropped, order kept; '' -> ()."""
    out = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        seed = int(part)
        if not 0 <= seed < 2**31:
            raise ValueError(f"seed out of range: {seed}")
        if seed not in out:
            out.append(seed)
    return tuple(out)


def best_seed(scores: Dict[int, Optional[float]], order: Sequence[int]) -> int:
    """The seed with the highest score; a render that couldn't be scored (no garment found) counts
    lowest, and ties go to the seed listed first."""
    best, best_score = order[0], None
    for seed in order:
        s = scores.get(seed)
        if s is not None and (best_score is None or s > best_score):
            best, best_score = seed, s
    return best


class GarmentScorer:
    """score_pairs.score's garment value for (keyframe, product photo, render), all HxWx3 uint8."""

    def __init__(self) -> None:
        if DISTILL not in sys.path:
            sys.path.insert(0, DISTILL)
        import score_pairs

        self._score = score_pairs.score
        self._seg = score_pairs.Segmenter()
        self._emb = score_pairs.Embedder("cpu")

    def __call__(self, person, garment, render) -> Optional[float]:
        value = self._score(person, garment, render, self._seg, self._emb).get("garment")
        return None if value is None else float(value)


def load_scorer() -> Optional[GarmentScorer]:
    """The scorer, or None (with a warning) when its models or packages aren't available: live
    sessions then keep one fixed seed."""
    try:
        return GarmentScorer()
    except Exception as e:  # missing ai-edge-litert / transformers, or no network for DINOv2
        log.warning("seed picking off: the garment scorer could not load (%s: %s)", type(e).__name__, e)
        return None
