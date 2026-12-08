"""Sorts garment photos by sleeve length with CLIP (zero-shot, MIT licence) and links the chosen ones
into a new folder, so make_pairs.py can draw only from them.

    python distill/sleeves.py --garments data/vivid/garments/tops --out data/tops-short --keep short

Why: the student still turns a raised forearm into a grey blob when the new garment has short
sleeves (8 Dec 2026). The teacher has to draw bare forearm skin there, and the pairs so far rarely
ask it to: most ViViD tops have long sleeves, which keep the forearm covered.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
from typing import Dict, List

# IPv4 first, as in fetch_vivid.py: a broken IPv6 route makes Python's downloads crawl.
_getaddrinfo = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: sorted(_getaddrinfo(*a, **k), key=lambda r: r[0] != socket.AF_INET)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import list_images  # noqa: E402

MODEL = "openai/clip-vit-large-patch14"
CLASSES = {
    "short": "a product photo of a short-sleeved top",
    "sleeveless": "a product photo of a sleeveless top",
    "long": "a product photo of a long-sleeved top",
}


def choose(probs: Dict[str, float], keep: str, margin: float = 0.0) -> bool:
    """keep "short": short sleeves or none (the forearm is bare); "long": long sleeves only."""
    bare = probs["short"] + probs["sleeveless"]
    if keep == "short":
        return bare > probs["long"] + margin
    return probs["long"] > bare + margin


def _features(out):
    """transformers 4 returns the projected features; 5 returns an output whose pooler_output holds them."""
    return out if hasattr(out, "norm") else out.pooler_output


def classify(paths: List[str], device: str, batch: int = 32) -> List[Dict[str, float]]:
    import torch
    from PIL import Image
    from transformers import CLIPModel, CLIPProcessor

    model = CLIPModel.from_pretrained(MODEL).to(device).eval()
    proc = CLIPProcessor.from_pretrained(MODEL)
    names = list(CLASSES)
    with torch.no_grad():
        text = proc(text=[CLASSES[n] for n in names], return_tensors="pt", padding=True).to(device)
        t = _features(model.get_text_features(**text))
        t = t / t.norm(dim=-1, keepdim=True)
        out = []
        for i in range(0, len(paths), batch):
            ims = [Image.open(p).convert("RGB") for p in paths[i : i + batch]]
            v = _features(model.get_image_features(**proc(images=ims, return_tensors="pt").to(device)))
            v = v / v.norm(dim=-1, keepdim=True)
            p = (model.logit_scale.exp() * v @ t.T).softmax(dim=-1).cpu().tolist()
            out += [dict(zip(names, row)) for row in p]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--garments", required=True, help="folder of garment photos (e.g. garments/tops)")
    ap.add_argument("--out", required=True, help="new folder: links to the chosen photos, plus sleeves.jsonl")
    ap.add_argument("--keep", choices=["short", "long"], default="short", help="short: short sleeves or sleeveless")
    ap.add_argument("--margin", type=float, default=0.1, help="how much more likely the kept class must be")
    ap.add_argument("--device", default=None)
    args = ap.parse_args()

    import torch

    device = args.device or ("cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu")
    paths = list_images(args.garments)
    if not paths:
        print(f"No garment photos in {args.garments}", file=sys.stderr)
        return 1
    probs = classify(paths, device)
    os.makedirs(args.out, exist_ok=True)
    kept = 0
    with open(os.path.join(args.out, "sleeves.jsonl"), "w") as log:
        for path, p in zip(paths, probs):
            ok = choose(p, args.keep, args.margin)
            log.write(json.dumps({"garment": os.path.relpath(path, args.garments), **{k: round(v, 3) for k, v in p.items()}, "kept": ok}) + "\n")
            if ok:
                link = os.path.join(args.out, os.path.relpath(path, args.garments).replace(os.sep, "_"))
                if not os.path.exists(link):
                    os.symlink(os.path.abspath(path), link)
                kept += 1
    print(f"sleeves: kept {kept} of {len(paths)} garments ({args.keep}, margin {args.margin})", flush=True)
    return 0 if kept else 1


if __name__ == "__main__":
    sys.exit(main())
