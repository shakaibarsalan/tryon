"""Teacher pairs for distilling FASHN VTON 1.5 into a 1-2 step student (stage one, step 5).

For each (person, garment) pair the teacher (FASHN at full quality: 30 guided steps by default)
renders from noise drawn from a known seed. A sample keeps exactly what the student needs to learn
to reach the same image in 1-2 passes: the model inputs (person image, its pose, garment, garment
pose, category), the seed, and the teacher's image. Preprocessing is the render server's own
(vton-server/runner.py), so training sees what serving sees.

    python distill/make_pairs.py --persons data/vivid/persons --garments data/vivid/garments \\
        --out data/pairs --pairs 1000 [--shard 0/2]

Garments: one folder per category (tops/, bottoms/, one-pieces/); loose files count as tops.
With --webcam, that share of the tops pairs crops the person like a laptop camera at a desk
(framing.py), as Live AI sees people. Landscape person pictures are webcam frames (make_people.py):
they get the extension's own snapshot crop, and are skipped where it would refuse them. Resumable: samples already written are skipped, so a run can stop and go on later (Kaggle sessions
end after 12 h). Shards split the work between GPUs or machines.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import random
import sys
import time

import numpy as np

from common import CATEGORIES, default_device, list_images, noise_for, save_sample, to_uint8
from framing import facing_camera, snapshot_box, webcam_box, webcam_quality


def garment_list(root: str):
    out = []
    for path in list_images(root):
        rel = os.path.relpath(path, root).split(os.sep)
        cat = rel[0] if len(rel) > 1 and rel[0] in CATEGORIES else "tops"
        out.append((path, cat))
    return out


def main_keypoints(runner, rgb):
    """The biggest person's 17 COCO body keypoints as (x, y, score) in rgb's pixels, or None."""
    from fashn_vton.dwpose.onnxdet import inference_detector
    from fashn_vton.dwpose.onnxpose import inference_pose

    bgr = np.ascontiguousarray(rgb[..., ::-1])
    wholebody = runner.pipe.pose_model.pose_estimation
    boxes = inference_detector(wholebody.session_det, bgr)
    if len(boxes) == 0:
        return None
    kps, scores = inference_pose(wholebody.session_pose, boxes, bgr)
    i = int(np.argmax([(b[2] - b[0]) * (b[3] - b[1]) for b in boxes]))
    return [(float(x), float(y), float(s)) for (x, y), s in zip(kps[i, :17], scores[i, :17])]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--persons", required=True)
    p.add_argument("--garments", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--pairs", type=int, default=1000)
    p.add_argument("--start", type=int, default=0, help="first sample index (to add more later)")
    p.add_argument("--shard", default="0/1", help="k/n: this process makes samples with index %% n == k")
    p.add_argument("--steps", type=int, default=30)
    p.add_argument("--guidance", type=float, default=1.5)
    p.add_argument("--cfg-steps", type=int, default=None, help="guide the first N steps only (default all but the last)")
    p.add_argument("--seed", type=int, default=1234)
    p.add_argument("--weights-dir", default=os.environ.get("VTON_WEIGHTS_DIR", os.path.expanduser("~/.cache/tryon-vton/weights")))
    p.add_argument("--device", default=None)
    p.add_argument("--dtype", default="auto")
    p.add_argument("--previews", type=int, default=8, help="also save this many side-by-side JPEGs")
    p.add_argument("--photo-type", default="auto", help="garment photos: auto, flat-lay or model")
    p.add_argument("--webcam", type=float, default=0.0, help="share of tops pairs with a webcam-style crop of the person")
    p.add_argument("--deadline", type=float, default=0, help="stop cleanly after this Unix time (0 = no limit)")
    args = p.parse_args()

    import torch
    from PIL import Image

    from runner import FashnRunner, body_problem
    from student import teacher_sample

    k, n = (int(x) for x in args.shard.split("/"))
    persons = list_images(args.persons)
    garments = garment_list(args.garments)
    if not persons or not garments:
        print("No person or garment images found", file=sys.stderr)
        return 1
    os.makedirs(args.out, exist_ok=True)
    prev_dir = os.path.join(args.out, "preview")
    os.makedirs(prev_dir, exist_ok=True)

    runner = FashnRunner(args.weights_dir, device=args.device or default_device(), dtype=args.dtype, guidance=args.guidance)
    model = runner.pipe.tryon_model
    dev, dt = runner.pipe.device, runner.pipe.inference_dtype
    shape = (1, model.channels_in, *model.input_shape)
    providers = runner.pipe.pose_model.pose_estimation.session_det.get_providers()
    print(f"teacher on {dev} ({dt}), {args.steps} steps, guidance {args.guidance}; pose on {providers[0]}; {len(persons)} people, {len(garments)} garments", flush=True)

    garment_cache: dict = {}
    index = open(os.path.join(args.out, f"index-{k}of{n}.jsonl"), "a")
    made = skipped = 0
    t_start = time.time()
    for i in range(args.start, args.start + args.pairs):
        if i % n != k:
            continue
        path = os.path.join(args.out, f"{i:06d}.npz")
        if os.path.exists(path):
            continue
        if args.deadline and time.time() > args.deadline:
            print("deadline reached", flush=True)
            break
        rng = random.Random(args.seed * 1_000_003 + i)
        gpath, cat = rng.choice(garments)
        # A person who suits the garment (shoulders for tops, hips and knees for the rest).
        person = None
        webcam = cat == "tops" and rng.random() < args.webcam
        for _ in range(8):
            ppath = rng.choice(persons)
            img = Image.open(ppath).convert("RGB")
            full = np.array(img)
            points = main_keypoints(runner, full)
            if not points or not facing_camera(points):  # catwalk videos turn round
                continue
            frame = full.shape[1] > full.shape[0]  # a whole webcam frame: crop it as the extension does
            if frame or webcam:
                box = snapshot_box(points, full.shape[1], full.shape[0]) if frame else webcam_box(points, full.shape[1], full.shape[0], rng)
                if box is None:
                    continue
                buf = io.BytesIO()
                img.crop(box).save(buf, format="JPEG", quality=webcam_quality(rng))
                raw = buf.getvalue()
                img = Image.open(io.BytesIO(raw)).convert("RGB")
            else:
                with open(ppath, "rb") as f:
                    raw = f.read()
            rgb = np.array(runner.pipe.pre_resize(img, allow_upsampling=False))
            if body_problem(cat, runner._people(rgb)) is None:
                person = raw
                framing = "frame" if frame else "crop" if webcam else "full"
                break
        if person is None:
            skipped += 1
            continue
        t0 = time.time()
        with torch.inference_mode():
            if gpath not in garment_cache:
                if len(garment_cache) >= 64:
                    garment_cache.pop(next(iter(garment_cache)))
                with open(gpath, "rb") as f:
                    garment_cache[gpath] = runner.prepare_live(f.read(), cat, args.photo_type)
            g = garment_cache[gpath]
            pp = runner.prepare_person(person)
            cond = {
                "ca_images": pp["ca"],
                "person_poses": pp["pose"],
                "garment_images": g["garment"],
                "garment_poses": g["garment_pose"],
                "garment_categories": g["label"],
            }
            seed = args.seed * 7919 + i
            x = teacher_sample(model, noise_for(seed, shape, dev, dt), cond, steps=args.steps, guidance=args.guidance, cfg_steps=args.cfg_steps)
        sample = {
            "ca": to_uint8(pp["ca"]),
            "ppose": to_uint8(pp["pose"]),
            "garment": to_uint8(g["garment"]),
            "gpose": to_uint8(g["garment_pose"]),
            "label": np.int64(int(g["label"][0])),
            "seed": np.int64(seed),
            "target": to_uint8(x.clamp(-1, 1)),
        }
        save_sample(path, sample)
        secs = time.time() - t0
        index.write(json.dumps({"i": i, "person": os.path.relpath(ppath, args.persons), "garment": os.path.relpath(gpath, args.garments), "category": cat, "photo_type": g["photo_type"], "framing": framing, "seed": seed, "steps": args.steps, "guidance": args.guidance, "seconds": round(secs, 2)}) + "\n")
        index.flush()
        made += 1
        if made <= args.previews:
            row = np.concatenate([sample["ca"], sample["garment"], sample["target"]], axis=1)
            Image.fromarray(row).save(os.path.join(prev_dir, f"{i:06d}.jpg"), quality=85)
        if made % 10 == 0 or made <= 3:
            rate = (time.time() - t_start) / made
            print(f"{made} made ({skipped} skipped), {secs:.1f} s this one, {rate:.1f} s each", flush=True)
    print(f"done: {made} made, {skipped} skipped (no suitable person)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
