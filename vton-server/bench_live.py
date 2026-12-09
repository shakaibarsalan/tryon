"""Times live keyframes with a distilled student: what one Live AI picture costs on this machine.

    python bench_live.py --student run/student.safetensors [--steps 1,2] [--repeats 10] [--seeds 2,42,1]

Uses the AI-generated samples in extension/dev/samples (no real person's photo): the model photo as
the keyframe, the shirt and the kurti as garments. For each garment: the garment half once
(prepare_live), a warm-up, then --repeats keyframes per step count (render_live: the keyframe's pose
plus the student's passes, JPEG in and out), and the first keyframe of a seed-picking session
(render_live_pick). Prints one JSON line per measurement and a summary line starting "SUMMARY ".
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time

from runner import FashnRunner
from seedpick import parse_seeds

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(HERE, "..", "extension", "dev", "samples")


def stats(values):
    v = sorted(values)
    return {"mean": round(statistics.mean(v), 3), "p50": round(v[len(v) // 2], 3), "p90": round(v[min(len(v) - 1, int(len(v) * 0.9))], 3), "min": round(v[0], 3)}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--weights-dir", default=os.environ.get("VTON_WEIGHTS_DIR", os.path.expanduser("~/.cache/tryon-vton/weights")))
    p.add_argument("--student", required=True)
    p.add_argument("--device", default="auto")
    p.add_argument("--dtype", default="auto")
    p.add_argument("--steps", default="1,2")
    p.add_argument("--repeats", type=int, default=10)
    p.add_argument("--seeds", default="2,42,1", help="seed picking's candidates, as server.py --live-seeds")
    p.add_argument("--out", default=os.path.join(HERE, "..", "eval", "out", "bench-live"))
    args = p.parse_args()
    os.makedirs(args.out, exist_ok=True)

    t0 = time.time()
    runner = FashnRunner(args.weights_dir, device=args.device, dtype=args.dtype, student=args.student)
    loaded = time.time() - t0
    t0 = time.time()
    scorer = runner.load_scorer()
    print(json.dumps({"event": "loaded", "device": runner.device, "dtype": runner.dtype, "seconds": round(loaded, 1), "scorer": scorer, "scorer_s": round(time.time() - t0, 1)}), flush=True)
    with open(os.path.join(SAMPLES, "model.jpg"), "rb") as f:
        person = f.read()
    seeds = parse_seeds(args.seeds)
    summary = {"device": runner.device, "dtype": runner.dtype, "load_s": round(loaded, 1), "keyframe": "model.jpg 768x1024", "garments": {}}
    for garment in ("shirt", "kurti"):
        with open(os.path.join(SAMPLES, f"{garment}.jpg"), "rb") as f:
            photo = f.read()
        t0 = time.time()
        prepared = runner.prepare_live(photo, "tops", "auto")
        prep_s = time.time() - t0
        runner.render_live(prepared, person, 2, 42)  # warm-up (kernels, allocator)
        g = {"prepare_s": round(prep_s, 2)}
        for steps in parse_seeds(args.steps):
            total, pose, render = [], [], []
            for i in range(args.repeats):
                t0 = time.time()
                image, timings = runner.render_live(prepared, person, steps, 42)
                total.append(time.time() - t0)
                pose.append(timings["prep"])
                render.append(timings["render"])
                if i == 0:
                    with open(os.path.join(args.out, f"{garment}-{steps}step.jpg"), "wb") as f:
                        f.write(image)
            g[f"{steps}_step"] = {"total_s": stats(total), "pose_s": stats(pose), "student_s": stats(render), "per_second": round(1 / statistics.mean(total), 2)}
            print(json.dumps({"event": "keyframes", "garment": garment, "steps": steps, **g[f"{steps}_step"]}), flush=True)
        if len(seeds) > 1 and scorer:
            t0 = time.time()
            image, timings, seed = runner.render_live_pick(prepared, person, 2, seeds)
            g["first_keyframe_pick"] = {"total_s": round(time.time() - t0, 2), "seeds": list(seeds), "picked": seed, **{k: round(v, 2) for k, v in timings.items()}}
            with open(os.path.join(args.out, f"{garment}-picked-s{seed}.jpg"), "wb") as f:
                f.write(image)
            print(json.dumps({"event": "pick", "garment": garment, **g["first_keyframe_pick"]}), flush=True)
        summary["garments"][garment] = g
    print("SUMMARY " + json.dumps(summary), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
