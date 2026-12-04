"""Trains the 1-2 step student of FASHN VTON 1.5 on teacher pairs (make_pairs.py).

The student is FASHN with a LoRA adapter (vton-server/student.py). For a sample it starts from the
teacher's own noise (same seed), takes 1 or 2 conditional Euler steps, and is pulled towards the
teacher's image: L2 plus LPIPS (if the `lpips` package is there). The base weights stay frozen and
every block is checkpointed, so it trains on a 16 GB GPU.

    python distill/train.py --data data/pairs --out runs/s1 --iters 3000
    python distill/train.py --data data/pairs --out runs/s1 --eval-only --student runs/s1/student.safetensors

Writes <out>/student.safetensors (latest), student-<iter>.safetensors, log.jsonl, val.jsonl and
val-<iter>.jpg (person | garment | teacher | student at each step count).
"""

from __future__ import annotations

import argparse
import glob
import itertools
import json
import os
import random
import sys
import time
import types

import numpy as np

from common import cond_from_sample, default_device, from_uint8, load_sample, noise_for


def load_model(weights_dir: str, device: str, dtype):
    import torch
    from runner import FashnRunner

    FashnRunner._patch_upstream(types.SimpleNamespace(_current=None), device)  # MPS fixes, CPU loading
    from fashn_vton.tryon_mmdit import TryOnModel
    from fashn_vton.utils.checkpoint import load_checkpoint

    model = TryOnModel()
    model.load_state_dict(load_checkpoint(os.path.join(weights_dir, "model.safetensors"), device="cpu"))
    model.to(device, dtype=dtype).eval()
    model.requires_grad_(False)
    return model


def checkpoint_blocks(model) -> None:
    """Recompute each transformer block in the backward pass instead of keeping its activations."""
    from torch.utils.checkpoint import checkpoint

    blocks = list(getattr(model, "x_patch_mixer", [])) + list(model.double_blocks) + list(model.single_blocks)
    for block in blocks:
        forward = block.forward

        def wrapped(*args, _forward=forward, **kwargs):
            return checkpoint(_forward, *args, use_reentrant=False, **kwargs)

        block.forward = wrapped


def pick_dtype(name: str, device: str):
    import torch

    if name != "auto":
        return getattr(torch, name)
    if device == "cuda":
        return torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    return torch.float32


def make_lpips(device):
    try:
        import lpips  # pip install lpips (BSD-2)
    except ImportError:
        print("lpips isn't installed: training on L2 alone", flush=True)
        return None
    net = lpips.LPIPS(net="vgg", verbose=False).to(device).eval()
    net.requires_grad_(False)
    return net


def losses(x, target, lp, lpips_weight: float):
    import torch.nn.functional as F

    x = x.float()
    l2 = F.mse_loss(x, target)
    out = {"l2": l2}
    total = l2
    if lp is not None:
        # At half size: the VGG features of a 864x576 image cost more memory than they add.
        small = lambda t: F.interpolate(t, scale_factor=0.5, mode="area")  # noqa: E731
        d = lp(small(x.clamp(-1, 1)), small(target)).mean()
        out["lpips"] = d
        total = total + lpips_weight * d
    out["total"] = total
    return out


def evaluate(model, files, steps_list, lp, device, dtype, out_dir: str, tag: str, grid: int = 3):
    import torch
    from PIL import Image
    from student import student_sample

    from common import to_uint8

    sums = {n: {"l2": 0.0, "lpips": 0.0} for n in steps_list}
    rows = []
    shape = None
    with torch.no_grad():
        for j, f in enumerate(files):
            s = load_sample(f)
            cond = cond_from_sample(s, device, dtype)
            target = from_uint8(s["target"], device, torch.float32)
            shape = shape or (1, model.channels_in, *model.input_shape)
            row = [s["ca"], s["garment"], s["target"]]
            for n in steps_list:
                x = student_sample(model, noise_for(int(s["seed"]), shape, device, dtype), cond, steps=n)
                m = losses(x, target, lp, 1.0)
                sums[n]["l2"] += float(m["l2"])
                sums[n]["lpips"] += float(m.get("lpips", 0.0))
                row.append(to_uint8(x.clamp(-1, 1)))
            if j < grid:
                rows.append(np.concatenate(row, axis=1))
    result = {str(n): {k: round(v / max(1, len(files)), 5) for k, v in d.items() if k == "l2" or lp is not None} for n, d in sums.items()}
    if rows:
        img = Image.fromarray(np.concatenate(rows, axis=0))
        img.thumbnail((2400, 2400))
        img.save(os.path.join(out_dir, f"val-{tag}.jpg"), quality=85)
    return result


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", required=True, help="folder of make_pairs.py samples (*.npz)")
    p.add_argument("--out", required=True)
    p.add_argument("--iters", type=int, default=3000, help="optimizer steps")
    p.add_argument("--grad-accum", type=int, default=4)
    p.add_argument("--lr", type=float, default=1e-4)
    p.add_argument("--rank", type=int, default=32)
    p.add_argument("--alpha", type=float, default=32.0)
    p.add_argument("--steps-list", default="1,2", help="student step counts, taken in turn")
    p.add_argument("--lpips", type=float, default=1.0, help="LPIPS weight (0 = L2 only)")
    p.add_argument("--val", type=int, default=24, help="samples held out for validation")
    p.add_argument("--save-every", type=int, default=250)
    p.add_argument("--weights-dir", default=os.environ.get("VTON_WEIGHTS_DIR", os.path.expanduser("~/.cache/tryon-vton/weights")))
    p.add_argument("--device", default=None)
    p.add_argument("--dtype", default="auto")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--resume", action="store_true", help="carry on from <out>/train-state.pt")
    p.add_argument("--eval-only", action="store_true")
    p.add_argument("--student", default=None, help="adapter to evaluate (with --eval-only)")
    args = p.parse_args()

    import torch

    from student import add_lora, load_student, lora_modules, save_student, student_sample

    files = sorted(glob.glob(os.path.join(args.data, "*.npz")))
    if len(files) <= args.val:
        print(f"Only {len(files)} samples in {args.data}: need more than --val {args.val}", file=sys.stderr)
        return 1
    train_files, val_files = files[: -args.val], files[-args.val :]
    os.makedirs(args.out, exist_ok=True)
    device = args.device or default_device()
    dtype = pick_dtype(args.dtype, device)
    steps_list = [int(x) for x in args.steps_list.split(",")]
    torch.manual_seed(args.seed)
    rng = random.Random(args.seed)

    model = load_model(args.weights_dir, device, dtype)
    lp = make_lpips(device) if args.lpips > 0 else None

    if args.eval_only:
        if args.student:
            load_student(model, args.student)
        tag = os.path.splitext(os.path.basename(args.student or "base"))[0]
        print(json.dumps(evaluate(model, val_files, steps_list, lp, device, dtype, args.out, f"eval-{tag}")), flush=True)
        return 0

    add_lora(model, args.rank, args.alpha)
    params = [prm for _, m in lora_modules(model) for prm in (m.lora_a, m.lora_b)]
    for prm in params:
        prm.requires_grad_(True)
    checkpoint_blocks(model)
    opt = torch.optim.AdamW(params, lr=args.lr, weight_decay=0.0)
    scaler = torch.amp.GradScaler("cuda") if dtype == torch.float16 else None
    start = 0
    state_path = os.path.join(args.out, "train-state.pt")
    if args.resume and os.path.exists(state_path):
        st = torch.load(state_path, map_location="cpu")
        for (name, m), (a, b) in zip(lora_modules(model), st["lora"]):
            m.lora_a.data.copy_(a)
            m.lora_b.data.copy_(b)
        opt.load_state_dict(st["opt"])
        start = st["iter"]
        rng.setstate(st["rng"])
        print(f"resumed at {start}", flush=True)
    n_params = sum(prm.numel() for prm in params)
    print(f"student: {len(params) // 2} adapters, {n_params / 1e6:.1f} M parameters; {len(train_files)} train / {len(val_files)} val; {device} {dtype}", flush=True)

    if start == 0:
        # The new adapters start at zero, so this is the teacher's network taking 1-2 plain steps.
        base = evaluate(model, val_files, steps_list, lp, device, dtype, args.out, "base")
        print(f"before training: {json.dumps(base)}", flush=True)
        with open(os.path.join(args.out, "val.jsonl"), "a") as f:
            f.write(json.dumps({"iter": 0, "val": base}) + "\n")

    log = open(os.path.join(args.out, "log.jsonl"), "a")
    shape = (1, model.channels_in, *model.input_shape)
    step_cycle = itertools.cycle(steps_list)
    t0 = time.time()
    for it in range(start + 1, args.iters + 1):
        opt.zero_grad(set_to_none=True)
        acc = {}
        for _ in range(args.grad_accum):
            s = load_sample(rng.choice(train_files))
            cond = cond_from_sample(s, device, dtype)
            target = from_uint8(s["target"], device, torch.float32)
            n = next(step_cycle)
            x = student_sample(model, noise_for(int(s["seed"]), shape, device, dtype), cond, steps=n)
            m = losses(x, target, lp, args.lpips)
            loss = m["total"] / args.grad_accum
            (scaler.scale(loss) if scaler else loss).backward()
            for k, v in m.items():
                acc[k] = acc.get(k, 0.0) + float(v.detach()) / args.grad_accum
        if scaler:
            scaler.unscale_(opt)
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        if scaler:
            scaler.step(opt)
            scaler.update()
        else:
            opt.step()
        if it % 10 == 0 or it == start + 1:
            rate = (time.time() - t0) / (it - start)
            line = {"iter": it, **{k: round(v, 5) for k, v in acc.items()}, "s_per_iter": round(rate, 2)}
            log.write(json.dumps(line) + "\n")
            log.flush()
            print(json.dumps(line), flush=True)
        if it % args.save_every == 0 or it == args.iters:
            meta = {"iters": it, "steps": steps_list, "lr": args.lr, "data": len(train_files)}
            save_student(model, os.path.join(args.out, f"student-{it}.safetensors"), meta)
            save_student(model, os.path.join(args.out, "student.safetensors"), meta)
            torch.save({"iter": it, "lora": [(m.lora_a.detach().cpu(), m.lora_b.detach().cpu()) for _, m in lora_modules(model)], "opt": opt.state_dict(), "rng": rng.getstate()}, state_path)
            val = evaluate(model, val_files, steps_list, lp, device, dtype, args.out, str(it))
            print(f"val at {it}: {json.dumps(val)}", flush=True)
            with open(os.path.join(args.out, "val.jsonl"), "a") as f:
                f.write(json.dumps({"iter": it, "val": val}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
