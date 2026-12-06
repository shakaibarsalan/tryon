"""Scores teacher pairs for faithfulness, so training can leave out the ones where FASHN changed the
garment, the room or the face. The student copies whatever the teacher does, mistakes included.

    python distill/score_pairs.py --data data/pairs --out runs/scores [--limit 500]

<out>/scores.csv has one row per pair:
  garment     how much of the product is in the drawn garment and vice versa, from DINOv2-small patch
              features: for every 14-pixel patch of the garment photo the best match among the patches
              of the clothes FASHN drew (the target's "clothes" pixels where it differs from the person
              picture), and the other way round, averaged. Patches, not whole pictures, so a flat-lay
              and the same garment worn still match, and a lost logo, belt, print or trim doesn't.
              Low: a different or simplified garment.
  garment_cls the same two crops compared as whole pictures ([CLS] tokens), for reference.
  background  mean |target - person| (0-1) where both pictures are background, away from the person: a
              smeared table, a repainted room.
  face        mean |target - person| (0-1) on the person's face: it should not change. Empty when the
              picture shows no face (catwalk crops).
And sheets of the worst and best pairs (person | garment | target) to set thresholds by eye; then
`train.py --scores <out>/scores.csv --min-garment X --max-background Y --max-face Z`.

Every model here allows commercial use: DINOv2-small (Apache-2.0), MediaPipe's selfie_multiclass_256x256
segmenter (Apache-2.0) run with LiteRT (ai-edge-litert, Apache-2.0). CPU is enough (~0.2 s a pair).
Inputs: make_pairs.py samples (*.npz with ca, garment, target) or its preview JPEGs (the three side by
side), which is how this was developed without downloading the packed pairs.
"""

from __future__ import annotations

import argparse
import csv
import glob
import math
import os
import sys
from typing import Dict, Iterable, List, Optional, Sequence, Set

SEGMENTER_URL = "https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_multiclass_256x256/float32/1/selfie_multiclass_256x256.tflite"
LOCAL_SEGMENTER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "extension", "vendor", "mediapipe", "selfie_multiclass_256x256.tflite")
BACKGROUND, HAIR, BODY_SKIN, FACE_SKIN, CLOTHES, OTHERS = range(6)  # the segmenter's classes
FIELDS = ["name", "garment", "background", "face", "garment_cls", "garment_px", "background_px", "face_px", "garment_from"]
TEXT_FIELDS = {"name", "garment_from"}


# ---------------------------------------------------------------- choosing pairs (standard library only)


def read_scores(path: str) -> List[Dict[str, object]]:
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            rows.append({k: (v if k in TEXT_FIELDS else (float(v) if v not in (None, "") else None)) for k, v in r.items()})
    return rows


def keep(rows: Iterable[Dict[str, object]], min_garment: float = 0.0, max_background: float = 1.0, max_face: float = 1.0) -> Set[str]:
    """Names of the pairs that pass. A score that couldn't be measured (no face in view, no clothes
    found) doesn't count against a pair, except that an unmeasured garment with min_garment > 0 does:
    if the segmenter finds no new clothes, FASHN probably didn't draw the garment."""
    out = set()
    for r in rows:
        g, b, f = r.get("garment"), r.get("background"), r.get("face")
        if min_garment > 0 and (g is None or g < min_garment):
            continue
        if b is not None and b > max_background:
            continue
        if f is not None and f > max_face:
            continue
        out.add(str(r["name"]))
    return out


def band(rows: Iterable[Dict[str, object]], key: str, lo: float, hi: float, n: int) -> List[str]:
    """Up to n names with lo <= key <= hi, spread evenly from the lowest score to the highest: the pairs
    to look at before putting a limit inside that range. key=None picks pairs where garment wasn't measured."""
    if key is None:
        hits = sorted(str(r["name"]) for r in rows if r.get("garment") is None)
    else:
        hits = [str(r["name"]) for r in sorted((r for r in rows if r.get(key) is not None and lo <= r[key] <= hi), key=lambda r: r[key])]
    if len(hits) <= n:
        return hits
    if n <= 1:
        return hits[:n]
    return [hits[round(i * (len(hits) - 1) / (n - 1))] for i in range(n)]


def kept_table(rows: Sequence[Dict[str, object]], garments: Sequence[float], backgrounds: Sequence[float]) -> List[str]:
    """Lines of 'how many pairs pass' for each pair of limits."""
    lines = ["min_garment \\ max_background " + " ".join(f"{b:>6}" for b in backgrounds)]
    for g in garments:
        lines.append(f"{g:<30}" + " ".join(f"{len(keep(rows, g, b)):>6}" for b in backgrounds))
    return lines


# ---------------------------------------------------------------- measuring (numpy)


def load_triplet(path: str):
    """(person, garment, target) as HxWx3 uint8 arrays, from a sample or a preview JPEG."""
    import numpy as np
    from PIL import Image

    if path.endswith(".npz"):
        with np.load(path) as z:
            return z["ca"], z["garment"], z["target"]
    row = np.asarray(Image.open(path).convert("RGB"))
    w = row.shape[1] // 3
    return row[:, :w], row[:, w : 2 * w], row[:, 2 * w : 3 * w]


def content_box(img):
    """(top, bottom, left, right) of the picture inside FASHN's black padding."""
    from framing import content_box as box

    return box(img.max(axis=(1, 2)).tolist(), img.max(axis=(0, 2)).tolist())


def garment_box(photo, tol: int = 18):
    """(top, bottom, left, right) of the garment on its product-photo backdrop: pixels that differ from
    the border's typical colour."""
    import numpy as np

    border = np.concatenate([photo[0], photo[-1], photo[:, 0], photo[:, -1]]).astype(np.int16)
    bg = np.median(border, axis=0)
    diff = np.abs(photo.astype(np.int16) - bg).max(axis=2) > tol
    rows, cols = np.flatnonzero(diff.any(axis=1)), np.flatnonzero(diff.any(axis=0))
    if rows.size == 0:
        return 0, photo.shape[0], 0, photo.shape[1]
    return int(rows[0]), int(rows[-1]) + 1, int(cols[0]), int(cols[-1]) + 1


def dilate(mask, r: int):
    """Binary dilation by a square of radius r (separable max filter, numpy only)."""
    import numpy as np

    if r <= 0:
        return mask.copy()
    m = mask.astype(np.uint8)
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (r, r)
        p = np.pad(m, pad)
        out = np.zeros_like(m)
        for k in range(2 * r + 1):
            out = np.maximum(out, np.take(p, range(k, k + m.shape[axis]), axis=axis))
        m = out
    return m.astype(bool)


def mean_change(a, b, mask) -> Optional[float]:
    """Mean absolute difference (0-1) of two pictures over a mask; None when the mask is empty."""
    import numpy as np

    n = int(mask.sum())
    if n == 0:
        return None
    d = np.abs(a.astype(np.int16) - b.astype(np.int16)).mean(axis=2)
    return float(d[mask].mean() / 255.0)


def patch_match(a, b) -> Optional[float]:
    """Mean best-match cosine of a's unit patch vectors in b's, both ways, averaged: are the parts of
    each picture found in the other?"""
    if len(a) == 0 or len(b) == 0:
        return None
    sim = a @ b.T
    return float((sim.max(axis=1).mean() + sim.max(axis=0).mean()) / 2)


def cosine(a, b) -> float:
    import numpy as np

    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8))


class Segmenter:
    """MediaPipe's multiclass selfie segmenter (6 classes) through LiteRT."""

    def __init__(self, model: Optional[str] = None, threads: int = 4):
        from ai_edge_litert.interpreter import Interpreter

        path = model or (LOCAL_SEGMENTER if os.path.exists(LOCAL_SEGMENTER) else self._download())
        self.it = Interpreter(model_path=path, num_threads=threads)
        self.it.allocate_tensors()
        self.inp, self.out = self.it.get_input_details()[0], self.it.get_output_details()[0]

    @staticmethod
    def _download() -> str:
        import urllib.request

        path = os.path.join("/tmp", os.path.basename(SEGMENTER_URL))
        if not os.path.exists(path):
            urllib.request.urlretrieve(SEGMENTER_URL, path + ".part")
            os.replace(path + ".part", path)
        return path

    def classes(self, img):
        """HxW class map for an HxWx3 uint8 picture."""
        import numpy as np
        from PIL import Image

        h, w = img.shape[:2]
        x = np.asarray(Image.fromarray(img).resize((256, 256), Image.BILINEAR), np.float32)[None] / 255.0
        self.it.set_tensor(self.inp["index"], x)
        self.it.invoke()
        probs = self.it.get_tensor(self.out["index"])[0]  # 256x256x6
        up = np.stack([np.asarray(Image.fromarray(probs[..., c]).resize((w, h), Image.BILINEAR)) for c in range(probs.shape[-1])], axis=-1)
        return up.argmax(axis=-1)


class Embedder:
    """DINOv2-small [CLS] embedding of a picture at 224x224."""

    def __init__(self, device: str = "cpu"):
        import torch
        from transformers import Dinov2Model

        self.torch = torch
        self.model = Dinov2Model.from_pretrained("facebook/dinov2-small").to(device).eval()
        self.device = device
        self.mean = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
        self.std = torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)

    def run(self, img, mask=None, size: int = 224, cover: float = 0.5):
        """([CLS] vector, unit patch vectors where the mask covers at least `cover` of the patch)."""
        import numpy as np
        from PIL import Image

        x = np.asarray(Image.fromarray(img).resize((size, size), Image.BICUBIC), np.float32) / 255.0
        t = (self.torch.from_numpy(x).permute(2, 0, 1)[None] - self.mean) / self.std
        with self.torch.no_grad():
            out = self.model(pixel_values=t.to(self.device))
        cls = out.pooler_output[0].cpu().numpy()
        g = size // 14
        tok = out.last_hidden_state[0, 1 : 1 + g * g].cpu().numpy()
        if mask is not None:
            m = np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).resize((g, g), Image.BOX), np.float32) / 255.0
            tok = tok[m.reshape(-1) >= cover]
        tok = tok / (np.linalg.norm(tok, axis=1, keepdims=True) + 1e-8)
        return cls, tok

    def __call__(self, img):
        return self.run(img)[0]


def drawn_garment(person, target, target_classes, box, changed_tol: float = 0.08):
    """Mask of the garment FASHN drew: the target's clothes where it differs from the person picture.
    Clothes it left alone (trousers under a new top) don't count."""
    import numpy as np

    top, bottom, left, right = box
    inside = np.zeros(target.shape[:2], bool)
    inside[top:bottom, left:right] = True
    diff = np.abs(target.astype(np.int16) - person.astype(np.int16)).mean(axis=2) / 255.0
    sw = max(1, (right - left) // 60)
    changed = dilate(diff > changed_tol, sw)
    return (target_classes == CLOTHES) & changed & inside


def masked_crop(img, mask, fill: int = 255):
    """(picture where mask is set, the rest filled white like a product backdrop; mask), both cropped to it."""
    import numpy as np

    ys, xs = np.nonzero(mask)
    out = np.full_like(img, fill)
    out[mask] = img[mask]
    sl = (slice(ys.min(), ys.max() + 1), slice(xs.min(), xs.max() + 1))
    return out[sl], mask[sl]


def product_mask(photo, tol: int = 18):
    """The garment on its product-photo backdrop (pixels unlike the border colour)."""
    import numpy as np

    border = np.concatenate([photo[0], photo[-1], photo[:, 0], photo[:, -1]]).astype(np.int16)
    bg = np.median(border, axis=0)
    return np.abs(photo.astype(np.int16) - bg).max(axis=2) > tol


def score(person, garment, target, seg: Segmenter, emb: Embedder, min_px: int = 400) -> Dict[str, object]:
    import numpy as np

    box = content_box(person)
    top, bottom, left, right = box
    inside = np.zeros(person.shape[:2], bool)
    inside[top:bottom, left:right] = True
    pc, tc = seg.classes(person), seg.classes(target)
    sw = max(1, (right - left) // 40)

    people = dilate((pc != BACKGROUND) | (tc != BACKGROUND), sw)
    background = inside & ~people
    face = (pc == FACE_SKIN) & inside
    mine, source = drawn_garment(person, target, tc, box), "drawn"
    area = (bottom - top) * (right - left)
    if mine.sum() < 0.02 * area:
        # A garment much like the old one (black on black) barely changes the pixels: use all the
        # clothes in the target instead.
        mine, source = (tc == CLOTHES) & inside, "all"

    out = {"background_px": int(background.sum()), "face_px": int(face.sum()), "garment_px": int(mine.sum()), "garment_from": source}
    out["background"] = mean_change(person, target, background) if out["background_px"] >= min_px else None
    out["face"] = mean_change(person, target, face) if out["face_px"] >= min_px else None
    out["garment"] = out["garment_cls"] = None
    if out["garment_px"] >= min_px:
        g0, g1, g2, g3 = garment_box(garment)
        photo = garment[g0:g1, g2:g3]
        drawn, drawn_mask = masked_crop(target, mine)
        pc_cls, p_tok = emb.run(photo, product_mask(photo))
        d_cls, d_tok = emb.run(drawn, drawn_mask)
        out["garment"] = patch_match(p_tok, d_tok)
        out["garment_cls"] = cosine(pc_cls, d_cls)
    return out


def sheet(paths: Sequence[str], rows: Dict[str, Dict[str, object]], dest: str, title_key: str, width: int = 240) -> None:
    """A contact sheet: one row per pair (person | garment | target), its scores written on top."""
    import numpy as np
    from PIL import Image, ImageDraw

    tiles = []
    for p in paths:
        trip = load_triplet(p)
        h = int(trip[0].shape[0] * width / trip[0].shape[1])
        row = Image.fromarray(np.concatenate([np.asarray(Image.fromarray(t).resize((width, h))) for t in trip], axis=1))
        r = rows[os.path.basename(p)]
        txt = " ".join(f"{k}={r[k]:.3f}" for k in ("garment", "background", "face") if r.get(k) is not None)
        d = ImageDraw.Draw(row)
        d.rectangle([0, 0, row.width, 14], fill=(0, 0, 0))
        d.text((4, 1), f"{os.path.basename(p)}  {txt}", fill=(255, 255, 0))
        tiles.append(row)
    if not tiles:
        return
    cols = 2
    tw, th = tiles[0].width, max(t.height for t in tiles)
    out = Image.new("RGB", (tw * cols, th * math.ceil(len(tiles) / cols)), "white")
    for i, t in enumerate(tiles):
        out.paste(t, ((i % cols) * tw, (i // cols) * th))
    out.save(dest, quality=82)


REVIEW_BANDS = (("garment", 0.12, 0.24), ("background", 0.10, 0.34))
REVIEW_GARMENT = (0.0, 0.1, 0.12, 0.15, 0.18, 0.2, 0.24)
REVIEW_BACKGROUND = (1.0, 0.34, 0.25, 0.2, 0.15, 0.12)


def review(scores: str, files: Sequence[str], out: str, n: int = 30) -> List[str]:
    """No scoring: from an earlier scores.csv, how many pairs each pair of limits keeps, and sheets of the
    pairs between the clear failures and the bulk (band-*.jpg, no-garment.jpg) to place the limits by eye."""
    rows = read_scores(scores)
    by_name = {r["name"]: r for r in rows}
    by = {os.path.basename(p): p for p in files}
    os.makedirs(out, exist_ok=True)
    lines = [f"{len(rows)} pairs scored, {sum(r.get('garment') is None for r in rows)} without a garment score"]
    lines += kept_table(rows, REVIEW_GARMENT, REVIEW_BACKGROUND)
    picks = [(key, lo, hi, f"band-{key}-{lo}-{hi}.jpg") for key, lo, hi in REVIEW_BANDS] + [(None, 0, 0, "no-garment.jpg")]
    for key, lo, hi, dest in picks:
        names = [m for m in band(rows, key, lo, hi, n) if m in by]
        sheet([by[m] for m in names], by_name, os.path.join(out, dest), key or "garment")
        lines.append(f"{dest}: {len(names)} pairs")
    return lines


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", required=True, help="folder of *.npz samples (or preview *.jpg)")
    p.add_argument("--out", required=True)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--sheet", type=int, default=24, help="pairs per worst/best sheet")
    p.add_argument("--segmenter", default=None, help="selfie_multiclass_256x256.tflite (downloaded if missing)")
    p.add_argument("--review", default=None, metavar="SCORES_CSV", help="don't score: count what limits keep and sheet the borderline pairs of this scores.csv")
    args = p.parse_args()

    files = sorted(glob.glob(os.path.join(args.data, "*.npz"))) or sorted(glob.glob(os.path.join(args.data, "*.jpg")))
    if args.limit:
        files = files[: args.limit]
    if not files:
        print(f"no pairs in {args.data}", file=sys.stderr)
        return 1
    if args.review:
        for line in review(args.review, files, args.out):
            print(line, flush=True)
        return 0
    os.makedirs(args.out, exist_ok=True)
    seg, emb = Segmenter(args.segmenter), Embedder()
    rows: Dict[str, Dict[str, object]] = {}
    with open(os.path.join(args.out, "scores.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for i, path in enumerate(files):
            r = {"name": os.path.basename(path), **score(*load_triplet(path), seg, emb)}
            rows[r["name"]] = r
            w.writerow({k: ("" if r.get(k) is None else (round(r[k], 5) if isinstance(r[k], float) else r[k])) for k in FIELDS})
            if (i + 1) % 200 == 0:
                f.flush()
                print(f"{i + 1}/{len(files)} scored", flush=True)
    by = {os.path.basename(p): p for p in files}
    for key, worst_first in (("garment", True), ("background", False), ("face", False)):
        measured = [n for n, r in rows.items() if r.get(key) is not None]
        order = sorted(measured, key=lambda n: rows[n][key], reverse=not worst_first)  # worst first
        sheet([by[n] for n in order[: args.sheet]], rows, os.path.join(args.out, f"worst-{key}.jpg"), key)
        if key == "garment":
            sheet([by[n] for n in order[::-1][: args.sheet]], rows, os.path.join(args.out, "best-garment.jpg"), key)
    vals = {k: sorted(r[k] for r in rows.values() if r.get(k) is not None) for k in ("garment", "background", "face")}
    for k, v in vals.items():
        if v:
            q = lambda f: v[min(len(v) - 1, int(f * len(v)))]  # noqa: E731
            print(f"{k}: n={len(v)} p5={q(0.05):.3f} p25={q(0.25):.3f} median={q(0.5):.3f} p75={q(0.75):.3f} p95={q(0.95):.3f}", flush=True)
    print(f"scores: {os.path.join(args.out, 'scores.csv')} ({len(rows)} pairs)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
