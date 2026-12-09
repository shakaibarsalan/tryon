"""Runs the distillation pipeline in a Kaggle notebook (GPU T4 x2, internet on).

build_notebook.py embeds this checkout's code in a notebook that calls one of:

    python distill/kaggle/run.py smoke                       # ~25 min: timings and an fp16 check
    python distill/kaggle/run.py pairs --clips 400 --pairs 1200 --hours 10
    python distill/kaggle/run.py people --people 800 --pairs 1200 --start 100000 --hours 8
    python distill/kaggle/run.py train --iters 2000 --hours 10

pairs: fetches a ViViD sample, makes teacher pairs on every GPU until --hours, and packs them into
/kaggle/working/pairs-<tag>-NN.tar (a notebook's output is kept after the session ends).
train: unpacks every pairs-*.tar under /kaggle/input (add the pairs notebook's output as an input),
carries on from a run/ found there, and trains on all GPUs. Outputs go to /kaggle/working/run.
people: makes webcam-style people with faces (make_people.py), fetches ViViD's tops only, and makes
pairs from those (packed the same way; use a --start range of its own). A further people run needs
a new --people-seed (new people) and --seed (other ViViD garments) as well as a new --start.
--poses in-front makes people with a hand or forearm in front of the body (chin on a hand, arms crossed);
--poses hand-at-face only a raised forearm with the hand at the face, in long sleeves; --sleeves short then
gives them only short-sleeved or sleeveless tops, so the teacher has to draw the bare forearm.
smoke: a few of each, to measure seconds per pair and per training step before spending the quota.
score: (CPU, no GPU quota) scores every pairs-*.tar under /kaggle/input with score_pairs.py into
/kaggle/working/scores (scores.csv and worst/best sheets). A train run that has those scores among its
inputs passes them all to train.py (one score run per batch of new pairs is fine), whose --min-garment /
--max-background / --max-face then apply.
review: (CPU) with a score notebook's output and the same pairs as inputs, no scoring: how many pairs
each pair of limits keeps, and sheets of the borderline pairs, into /kaggle/working/review.
export: (CPU) with a train notebook's output as an input, copies run/student.safetensors to
/kaggle/working/student-<iter>.safetensors.png and its sha256 into DONE-export.json. Kaggle's output
viewer hands out a download link only for files it can preview, such as images, so the adapter goes
under an image name; it is not an image. Rename it back after downloading and check the sha256.
bench: (GPU, minutes) with a train notebook's output as an input, times Live AI keyframes with its
student on one GPU (vton-server/bench_live.py, the AI-generated samples only): seconds per keyframe at
1 and 2 steps, and the first keyframe of a seed-picking session. Results in /kaggle/working/bench.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DISTILL = os.path.join(ROOT, "distill")

UPSTREAM = "https://github.com/fashn-AI/fashn-vton-1.5"
UPSTREAM_COMMIT = "7c0f10a"  # the commit the Mac's render server runs
# Exact versions, each released more than a week before use (project rule).
PIP = ["onnxruntime-gpu==1.32.0"]
PIP_NO_DEPS = ["fashn-human-parser==0.1.1", "lpips==0.1.4", "einops==0.8.2"]
PIP_PEOPLE = ["diffusers==0.43.0", "accelerate==1.16.0"]
PIP_SCORE = ["ai-edge-litert==2.4.1"]

TMP = "/tmp/tryon"
WORK = os.environ.get("TRYON_WORK", "/kaggle/working")
WEIGHTS = os.path.join(TMP, "weights")
# The teacher at the render server's own "Make it real" settings (server.py defaults).
TEACHER = ["--steps", "15", "--guidance", "1.5", "--cfg-steps", "10"]


def sh(cmd, **kw) -> None:
    print("$ " + " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


def env(**extra) -> dict:
    e = dict(os.environ, PYTHONUNBUFFERED="1", TRYON_ORT_PRELOAD="1", VTON_WEIGHTS_DIR=WEIGHTS)
    e.update({k: str(v) for k, v in extra.items()})
    return e


def gpus() -> int:
    import torch

    return torch.cuda.device_count()


def setup(extra_pip=()) -> None:
    t0 = time.time()
    try:
        importlib.metadata.version("onnxruntime")  # the CPU build shadows onnxruntime-gpu
        sh([sys.executable, "-m", "pip", "uninstall", "-q", "-y", "onnxruntime"])
    except importlib.metadata.PackageNotFoundError:
        pass
    sh([sys.executable, "-m", "pip", "install", "-q", *PIP])
    sh([sys.executable, "-m", "pip", "install", "-q", "--no-deps", *PIP_NO_DEPS])
    if extra_pip:
        sh([sys.executable, "-m", "pip", "install", "-q", *extra_pip])
    src = os.path.join(TMP, "fashn-vton-1.5")
    if not os.path.isdir(src):
        sh(["git", "clone", "-q", UPSTREAM, src])
        sh(["git", "-C", src, "checkout", "-q", UPSTREAM_COMMIT])
    sh([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "-e", src])
    if not os.path.exists(os.path.join(WEIGHTS, "model.safetensors")):
        sh([sys.executable, os.path.join(src, "scripts", "download_weights.py"), "--weights-dir", WEIGHTS], env=env())
    sh([sys.executable, "-c", "import torch, onnxruntime as o; o.preload_dlls(); print('torch', torch.__version__, 'cuda', torch.version.cuda, [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]); print('onnxruntime', o.__version__, o.get_available_providers())"], env=env())
    print(f"setup took {time.time() - t0:.0f} s", flush=True)


def run_all(jobs) -> None:
    """Runs (name, cmd, env) jobs side by side, prefixing their output; fails if any fails."""
    procs = []
    lock = threading.Lock()

    def pump(name, proc):
        for line in proc.stdout:
            with lock:
                print(f"[{name}] {line}", end="", flush=True)

    threads = []
    for name, cmd, e in jobs:
        print(f"[{name}] $ " + " ".join(cmd), flush=True)
        proc = subprocess.Popen(cmd, env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        procs.append((name, proc))
        t = threading.Thread(target=pump, args=(name, proc), daemon=True)
        t.start()
        threads.append(t)
    codes = [(name, proc.wait()) for name, proc in procs]
    for t in threads:
        t.join()
    failed = [f"{name} exited {code}" for name, code in codes if code]
    if failed:
        raise SystemExit("; ".join(failed))


def fetch(clips: int, frames: int, seed: int, extra=()) -> str:
    out = os.path.join(TMP, "vivid")
    sh([sys.executable, os.path.join(DISTILL, "fetch_vivid.py"), "--out", out, "--clips", str(clips), "--frames", str(frames), "--seed", str(seed), *extra], env=env())
    return out


def make_people(count: int, deadline: float, seed: int, poses: str = "relaxed") -> str:
    out = os.path.join(TMP, "people")
    n = max(1, gpus())
    run_all([
        (f"gpu{k}", [sys.executable, os.path.join(DISTILL, "make_people.py"), "--out", out, "--count", str(count), "--seed", str(seed), "--shard", f"{k}/{n}", "--deadline", str(deadline), "--poses", poses], env(CUDA_VISIBLE_DEVICES=k))
        for k in range(n)
    ])
    sample = os.path.join(WORK, "people-sample")
    os.makedirs(sample, exist_ok=True)
    for f in sorted(glob.glob(os.path.join(out, "*.jpg")))[:16] + glob.glob(os.path.join(out, "prompts-*.jsonl")):
        shutil.copy(f, sample)
    return out


def make_pairs(vivid: str, out: str, pairs: int, start: int, deadline: float, extra=(), devices=None, persons=None, garments=None) -> None:
    devices = list(range(gpus())) if devices is None else devices
    n = len(devices)
    jobs = []
    for k, dev in enumerate(devices):
        cmd = [
            sys.executable, os.path.join(DISTILL, "make_pairs.py"),
            "--persons", persons or os.path.join(vivid, "persons"), "--garments", garments or os.path.join(vivid, "garments"),
            "--out", out, "--pairs", str(pairs), "--start", str(start), "--shard", f"{k}/{n}",
            "--dtype", "float16", "--photo-type", "flat-lay", "--webcam", "0.6", "--deadline", str(deadline),
            *TEACHER, *extra,
        ]
        jobs.append((f"gpu{dev}", cmd, env(CUDA_VISIBLE_DEVICES=dev)))
    run_all(jobs)


def pack(src: str, tag: str, per_tar: int = 400) -> None:
    files = sorted(glob.glob(os.path.join(src, "*.npz")))
    for j in range(0, len(files), per_tar):
        path = os.path.join(WORK, f"pairs-{tag}-{j // per_tar:02d}.tar")
        with tarfile.open(path, "w") as t:
            for f in files[j : j + per_tar]:
                t.add(f, arcname=os.path.basename(f))
        print(f"packed {path}", flush=True)
    side = os.path.join(WORK, f"pairs-{tag}")
    os.makedirs(side, exist_ok=True)
    for f in glob.glob(os.path.join(src, "index-*.jsonl")):
        shutil.copy(f, side)
    if os.path.isdir(os.path.join(src, "preview")):
        shutil.copytree(os.path.join(src, "preview"), os.path.join(side, "preview"), dirs_exist_ok=True)
    print(f"{len(files)} pairs packed", flush=True)


def unpack_pairs() -> str:
    """Every pairs-*.tar under /kaggle/input, unpacked into one folder of samples."""
    data = os.path.join(TMP, "pairs")
    os.makedirs(data, exist_ok=True)
    tars = sorted(glob.glob("/kaggle/input/**/pairs-*.tar", recursive=True))
    for t in tars:
        with tarfile.open(t) as tf:
            tf.extractall(data)
    print(f"{len(tars)} tars, {len(glob.glob(os.path.join(data, '*.npz')))} pairs", flush=True)
    return data


def train(data: str, out: str, args_list, deadline: float, devices: int) -> None:
    cmd = [sys.executable, "-m", "torch.distributed.run", "--standalone", "--nproc_per_node", str(devices)] if devices > 1 else [sys.executable]
    cmd += [os.path.join(DISTILL, "train.py"), "--data", data, "--out", out, "--dtype", "float16", "--deadline", str(deadline), *args_list]
    sh(cmd, env=env())


def pair_seconds(folder: str) -> list:
    secs = []
    for f in glob.glob(os.path.join(folder, "index-*.jsonl")):
        with open(f) as fh:
            secs += [json.loads(line)["seconds"] for line in fh if line.strip()]
    return secs


def smoke(args) -> dict:
    import numpy as np

    vivid = fetch(args.clips or 12, 2, args.seed)
    n = gpus()
    s16 = os.path.join(TMP, "smoke16")
    t0 = time.time()
    make_pairs(vivid, s16, pairs=4 * max(1, n), start=0, deadline=0, extra=["--previews", "8"])
    wall16 = time.time() - t0
    # The same first two pairs in float32 on one GPU: how far float16 moves the teacher's image.
    s32 = os.path.join(TMP, "smoke32")
    make_pairs(vivid, s32, pairs=2, start=0, deadline=0, extra=["--dtype", "float32", "--previews", "0"], devices=[0])
    diffs = {}
    for name in ("000000.npz", "000001.npz"):
        a, b = os.path.join(s16, name), os.path.join(s32, name)
        if os.path.exists(a) and os.path.exists(b):
            x, y = (np.load(p)["target"].astype(np.float32) for p in (a, b))
            diffs[name] = {"mean_abs": round(float(np.abs(x - y).mean()), 3), "p99_abs": round(float(np.percentile(np.abs(x - y), 99)), 1)}
    run = os.path.join(WORK, "smoke", "run")
    t1 = time.time()
    train(s16, run, ["--iters", "6", "--grad-accum", "1", "--val", "2", "--save-every", "6"], deadline=0, devices=n)
    shutil.copytree(os.path.join(s16, "preview"), os.path.join(WORK, "smoke", "preview"), dirs_exist_ok=True)
    for f in glob.glob(os.path.join(s16, "index-*.jsonl")):
        shutil.copy(f, os.path.join(WORK, "smoke"))
    with open(os.path.join(run, "log.jsonl")) as fh:
        log = [json.loads(line) for line in fh if line.strip()]
    return {
        "gpus": n,
        "pair_seconds_fp16": pair_seconds(s16),
        "pairs_wall_s": round(wall16, 1),
        "pair_seconds_fp32": pair_seconds(s32),
        "fp16_vs_fp32_target_diff_0_255": diffs,
        "train_log": log,
        "train_wall_s": round(time.time() - t1, 1),
    }


def export_student() -> dict:
    found = sorted(glob.glob("/kaggle/input/**/run/student.safetensors", recursive=True))
    if not found:
        raise SystemExit("export needs a train notebook's output among the inputs")
    src = found[0]
    tags = [os.path.basename(f)[len("student-") : -len(".safetensors")] for f in glob.glob(os.path.join(os.path.dirname(src), "student-*.safetensors"))]
    iters = [int(t) for t in tags if t.isdigit()]
    name = f"student-{max(iters) if iters else 'last'}.safetensors.png"
    shutil.copyfile(src, os.path.join(WORK, name))
    h = hashlib.sha256()
    with open(src, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return {"file": name, "source": src, "bytes": os.path.getsize(src), "sha256": h.hexdigest()}


def bench() -> dict:
    found = sorted(glob.glob("/kaggle/input/**/run/student.safetensors", recursive=True))
    if not found:
        raise SystemExit("bench needs a train notebook's output among the inputs")
    out = os.path.join(WORK, "bench")
    cmd = [sys.executable, "-u", os.path.join(ROOT, "vton-server", "bench_live.py"), "--weights-dir", WEIGHTS, "--student", found[0], "--out", out]
    print("$ " + " ".join(cmd), flush=True)
    proc = subprocess.run(cmd, env=env(CUDA_VISIBLE_DEVICES="0"), cwd=os.path.join(ROOT, "vton-server"), capture_output=True, text=True)
    print(proc.stdout[-20000:] + proc.stderr[-5000:], flush=True)
    if proc.returncode:
        raise SystemExit(f"bench_live.py exited {proc.returncode}")
    line = [l for l in proc.stdout.splitlines() if l.startswith("SUMMARY ")][-1]
    result = json.loads(line[len("SUMMARY ") :])
    result["student"] = found[0]
    return result


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=["smoke", "pairs", "people", "train", "score", "review", "export", "bench"])
    p.add_argument("--hours", type=float, default=11.0, help="work budget from the start of this script (Kaggle stops at 12 h)")
    p.add_argument("--clips", type=int, default=0)
    p.add_argument("--frames", type=int, default=3)
    p.add_argument("--pairs", type=int, default=1200)
    p.add_argument("--start", type=int, default=0, help="first pair index (use a new range for each pairs session)")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--people", type=int, default=800, help="people to generate (people mode)")
    p.add_argument("--people-seed", type=int, default=11, help="make_people.py --seed: a new value gives new people (the first run used 11)")
    p.add_argument("--poses", choices=["relaxed", "in-front", "hand-at-face"], default="relaxed", help="make_people.py --poses (in-front: hands and forearms in front of the body; hand-at-face: a raised forearm with the hand at the face)")
    p.add_argument("--sleeves", choices=["any", "short", "long"], default="any", help="people mode: only ViViD tops with short sleeves (or none) or long sleeves, sorted by sleeves.py (CLIP)")
    p.add_argument("--iters", type=int, default=2000)
    p.add_argument("--train-args", default="", help="more train.py arguments, as one string")
    args = p.parse_args()

    began = time.time()
    deadline = began + args.hours * 3600
    os.makedirs(WORK, exist_ok=True)
    if args.mode == "export":
        result = export_student()
        print("RESULT " + json.dumps(result), flush=True)
        with open(os.path.join(WORK, f"DONE-{args.mode}.json"), "w") as f:
            json.dump(result, f)
        return 0
    if args.mode == "review":
        # CPU only, numpy and Pillow (preinstalled): reads an earlier scores.csv, scores nothing.
        data = unpack_pairs()
        scores = glob.glob("/kaggle/input/**/scores/scores.csv", recursive=True)
        if not scores:
            raise SystemExit("review needs a score notebook's output among the inputs")
        out = os.path.join(WORK, "review")
        sh([sys.executable, os.path.join(DISTILL, "score_pairs.py"), "--data", data, "--out", out, "--review", scores[0]], env=env())
        result = {"sheets": len(glob.glob(os.path.join(out, "*.jpg"))), "hours": round((time.time() - began) / 3600, 2)}
        print("RESULT " + json.dumps(result), flush=True)
        with open(os.path.join(WORK, f"DONE-{args.mode}.json"), "w") as f:
            json.dump(result, f)
        return 0
    if args.mode == "score":
        # CPU only: no FASHN, no GPU packages.
        sh([sys.executable, "-m", "pip", "install", "-q", *PIP_SCORE])
        data = unpack_pairs()
        out = os.path.join(WORK, "scores")
        sh([sys.executable, os.path.join(DISTILL, "score_pairs.py"), "--data", data, "--out", out], env=env())
        with open(os.path.join(out, "scores.csv")) as f:
            result = {"scored": sum(1 for _ in f) - 1}
        result["hours"] = round((time.time() - began) / 3600, 2)
        print("RESULT " + json.dumps(result), flush=True)
        with open(os.path.join(WORK, f"DONE-{args.mode}.json"), "w") as f:
            json.dump(result, f)
        return 0
    setup(PIP_PEOPLE if args.mode == "people" else PIP_SCORE if args.mode == "bench" else ())
    if args.mode == "bench":
        result = bench()
    elif args.mode == "smoke":
        result = smoke(args)
    elif args.mode == "pairs":
        vivid = fetch(args.clips or 400, args.frames, args.seed)
        out = os.path.join(TMP, "pairs")
        make_pairs(vivid, out, args.pairs, args.start, deadline)
        pack(out, f"{args.start:06d}")
        secs = pair_seconds(out)
        result = {"pairs": len(secs), "mean_seconds": round(sum(secs) / max(1, len(secs)), 1)}
    elif args.mode == "people":
        # About an eighth of the budget for the people (SDXL-Lightning: a few seconds each).
        people = make_people(args.people, began + args.hours * 3600 / 8, args.people_seed, args.poses)
        vivid = fetch(args.clips or 600, 0, args.seed, ["--categories", "upper_body", "--garments-only"])
        garments = os.path.join(vivid, "garments", "tops")
        if args.sleeves != "any":
            chosen = os.path.join(TMP, f"tops-{args.sleeves}")
            sh([sys.executable, os.path.join(DISTILL, "sleeves.py"), "--garments", garments, "--out", chosen, "--keep", args.sleeves], env=env())
            garments = chosen
        out = os.path.join(TMP, "pairs")
        make_pairs(vivid, out, args.pairs, args.start, deadline, persons=people, garments=garments)
        pack(out, f"{args.start:06d}")
        secs = pair_seconds(out)
        result = {"people": len(glob.glob(os.path.join(people, "*.jpg"))), "pairs": len(secs), "mean_seconds": round(sum(secs) / max(1, len(secs)), 1)}
    else:
        data = unpack_pairs()
        out = os.path.join(WORK, "run")
        extra = ["--iters", str(args.iters), *args.train_args.split()]
        scores = sorted(glob.glob("/kaggle/input/**/scores/scores.csv", recursive=True))
        if scores:
            extra += ["--scores", *scores]
            print(f"pair scores from {', '.join(scores)}", flush=True)
        states = glob.glob("/kaggle/input/**/run/train-state.pt", recursive=True)
        if states:
            shutil.copytree(os.path.dirname(states[0]), out, dirs_exist_ok=True)
            extra.append("--resume")
            print(f"resuming from {states[0]}", flush=True)
        train(data, out, extra, deadline - 600, devices=max(1, gpus()))  # 10 min to save the outputs
        result = {"run": out}
    result["hours"] = round((time.time() - began) / 3600, 2)
    print("RESULT " + json.dumps(result), flush=True)
    with open(os.path.join(WORK, f"DONE-{args.mode}.json"), "w") as f:
        json.dump(result, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
