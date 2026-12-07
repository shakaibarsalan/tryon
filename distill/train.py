"""Trains the 1-2 step student of FASHN VTON 1.5 on teacher pairs (make_pairs.py).

The student is FASHN with a LoRA adapter (vton-server/student.py). For a sample it starts from the
teacher's own noise (same seed), takes 1 or 2 conditional Euler steps, and is pulled towards the
teacher's image: L2 plus LPIPS (if the `lpips` package is there), and with --gan an adversarial loss
from a discriminator on frozen DINOv2 features that takes the teacher's images as real (gan.py). The
base weights stay frozen and every block is checkpointed, so it trains on a 16 GB GPU.

    python distill/train.py --data data/pairs --out runs/s1 --iters 3000
    torchrun --nproc_per_node 2 distill/train.py ...   # one process per GPU, gradients averaged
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
from framing import content_box


def box_of(sample):
    """Where the person picture sits inside FASHN's padding (framing.content_box)."""
    ca = sample["ca"]
    return content_box(ca.max(axis=(1, 2)).tolist(), ca.max(axis=(0, 2)).tolist())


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
    if device.startswith("cuda"):
        # bfloat16 from Ampere on. torch says it's supported on a T4 too, where it's only emulated.
        return torch.bfloat16 if torch.cuda.get_device_capability()[0] >= 8 else torch.float16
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


def losses(x, target, lp, lpips_weight: float, box=None):
    """L2 (+ LPIPS) over the picture itself: the padding around it is cropped off when served."""
    import torch.nn.functional as F

    x = x.float()
    if box is not None:
        top, bottom, left, right = box
        x, target = x[..., top:bottom, left:right], target[..., top:bottom, left:right]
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


def sharpness(x, target, box=None) -> float:
    """Fine detail of the student against the teacher's: mean |Laplacian| ratio inside the picture.
    1.0 matches the teacher; below is blur, above is leftover noise or grain (an untrained 1-step
    pass scores about 3)."""
    import torch
    import torch.nn.functional as F

    if box is not None:
        top, bottom, left, right = box
        x, target = x[..., top:bottom, left:right], target[..., top:bottom, left:right]
    k = torch.tensor([[0.0, 1.0, 0.0], [1.0, -4.0, 1.0], [0.0, 1.0, 0.0]], device=x.device).view(1, 1, 3, 3).repeat(3, 1, 1, 1)
    lap = lambda t: F.conv2d(t.float(), k, groups=3).abs().mean()  # noqa: E731
    return float(lap(x) / lap(target).clamp_min(1e-6))


def average_grads(params, dist, world: int) -> None:
    """All-reduce a list of parameters' gradients in one flat tensor."""
    import torch

    grads = [prm.grad if prm.grad is not None else torch.zeros_like(prm) for prm in params]
    flat = torch.cat([g.reshape(-1) for g in grads])
    dist.all_reduce(flat)
    flat.div_(world)
    offset = 0
    for prm, g in zip(params, grads):
        prm.grad = flat[offset : offset + g.numel()].view_as(g)
        offset += g.numel()


def spread(total: int, n: int) -> set:
    """n indices spread evenly over range(total), so the held-out samples and the validation grid
    cover each source in the sorted data (ViViD pairs first, then the generated people's)."""
    n = min(n, total)
    return {int((k + 0.5) * total / n) for k in range(n)}


def evaluate(model, files, steps_list, lp, device, dtype, out_dir: str, tag: str, grid: int = 4, mu: float = 1.5):
    import torch
    from PIL import Image
    from student import student_sample

    from common import to_uint8

    sums = {n: {"l2": 0.0, "lpips": 0.0, "sharp": 0.0} for n in steps_list}
    rows = []
    shape = None
    show = spread(len(files), grid)
    with torch.no_grad():
        for j, f in enumerate(files):
            s = load_sample(f)
            cond = cond_from_sample(s, device, dtype)
            target = from_uint8(s["target"], device, torch.float32)
            shape = shape or (1, model.channels_in, *model.input_shape)
            row = [s["ca"], s["garment"], s["target"]]
            for n in steps_list:
                x = student_sample(model, noise_for(int(s["seed"]), shape, device, dtype), cond, steps=n, mu=mu)
                m = losses(x, target, lp, 1.0, box_of(s))
                sums[n]["l2"] += float(m["l2"])
                sums[n]["lpips"] += float(m.get("lpips", 0.0))
                sums[n]["sharp"] += sharpness(x, target, box_of(s))
                row.append(to_uint8(x.clamp(-1, 1)))
            if j in show:
                rows.append(np.concatenate(row, axis=1))
    result = {str(n): {k: round(v / max(1, len(files)), 5) for k, v in d.items() if k != "lpips" or lp is not None} for n, d in sums.items()}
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
    p.add_argument("--mu", type=float, default=1.5, help="time shift of the student's steps (upstream's 1.5 puts a 2-step student's second pass at t=0.18, nearly all noise; 0 puts it at 0.5)")
    p.add_argument("--lpips", type=float, default=1.0, help="LPIPS weight (0 = L2 only)")
    p.add_argument("--gan", type=float, default=0.0, help="adversarial weight once ramped up (0 = off; 0.1-0.25 suggested)")
    p.add_argument("--gan-ramp", type=int, default=200, help="optimizer steps to ramp the adversarial weight up from 0")
    p.add_argument("--gan-lr", type=float, default=1e-4, help="learning rate of the discriminator heads")
    p.add_argument("--val", type=int, default=24, help="samples held out for validation")
    p.add_argument("--scores", nargs="+", default=None, help="score_pairs.py scores.csv files (one or more, for pairs scored in separate runs): leave out the pairs that fail the limits below")
    p.add_argument("--min-garment", type=float, default=0.0, help="with --scores: least garment score to keep a pair")
    p.add_argument("--max-background", type=float, default=1.0, help="with --scores: most background change to keep a pair")
    p.add_argument("--max-face", type=float, default=1.0, help="with --scores: most face change to keep a pair")
    p.add_argument("--save-every", type=int, default=250)
    p.add_argument("--weights-dir", default=os.environ.get("VTON_WEIGHTS_DIR", os.path.expanduser("~/.cache/tryon-vton/weights")))
    p.add_argument("--device", default=None)
    p.add_argument("--dtype", default="auto")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--resume", action="store_true", help="carry on from <out>/train-state.pt")
    p.add_argument("--deadline", type=float, default=0, help="save and stop after this Unix time (0 = no limit)")
    p.add_argument("--eval-only", action="store_true")
    p.add_argument("--student", default=None, help="adapter to evaluate (with --eval-only)")
    args = p.parse_args()

    import torch

    from gan import d_hinge, g_hinge, mask_outside, ramp, real_fraction
    from student import add_lora, load_student, lora_modules, save_student, student_sample

    # Under torchrun each GPU runs this with its own samples; the adapters' gradients are averaged.
    world = int(os.environ.get("WORLD_SIZE", "1"))
    rank = int(os.environ.get("RANK", "0"))
    dist = None
    if world > 1:
        import datetime

        import torch.distributed as dist

        torch.cuda.set_device(int(os.environ.get("LOCAL_RANK", "0")))
        # Long timeout: the other GPUs wait while the first one validates.
        dist.init_process_group("nccl", timeout=datetime.timedelta(minutes=60))

    files = sorted(glob.glob(os.path.join(args.data, "*.npz")))
    if args.scores:
        from score_pairs import keep, read_scores

        rows = [r for path in args.scores for r in read_scores(path)]
        kept = keep(rows, args.min_garment, args.max_background, args.max_face)
        scored = {str(r["name"]) for r in rows}
        before = len(files)
        files = [f for f in files if os.path.basename(f) not in scored or os.path.basename(f) in kept]
        if rank == 0:
            print(f"scores: kept {len(files)} of {before} pairs ({before - len(files)} left out by --min-garment {args.min_garment} --max-background {args.max_background} --max-face {args.max_face})", flush=True)
    if len(files) <= args.val:
        print(f"Only {len(files)} samples in {args.data}: need more than --val {args.val}", file=sys.stderr)
        return 1
    held = spread(len(files), args.val)
    train_files = [f for i, f in enumerate(files) if i not in held]
    val_files = [f for i, f in enumerate(files) if i in held]
    os.makedirs(args.out, exist_ok=True)
    device = args.device or default_device()
    dtype = pick_dtype(args.dtype, device)
    steps_list = [int(x) for x in args.steps_list.split(",")]
    torch.manual_seed(args.seed)
    rng = random.Random(args.seed + 7919 * rank)

    model = load_model(args.weights_dir, device, dtype)
    lp = make_lpips(device) if args.lpips > 0 else None

    if args.eval_only:
        if args.student:
            load_student(model, args.student)
        tag = os.path.splitext(os.path.basename(args.student or "base"))[0]
        print(json.dumps(evaluate(model, val_files, steps_list, lp, device, dtype, args.out, f"eval-{tag}", mu=args.mu)), flush=True)
        return 0

    add_lora(model, args.rank, args.alpha)
    params = [prm for _, m in lora_modules(model) for prm in (m.lora_a, m.lora_b)]
    for prm in params:
        prm.requires_grad_(True)
        if dist:
            dist.broadcast(prm.data, 0)  # every GPU starts from the same adapters
    checkpoint_blocks(model)
    opt = torch.optim.AdamW(params, lr=args.lr, weight_decay=0.0)
    scaler = torch.amp.GradScaler("cuda") if dtype == torch.float16 else None
    disc, dparams, dopt = None, [], None
    if args.gan > 0:
        from gan import Discriminator

        disc = Discriminator(device, dtype=dtype if str(device).startswith("cuda") else torch.float32)
        dparams = disc.head_parameters()
        for prm in dparams:
            if dist:
                dist.broadcast(prm.data, 0)
        dopt = torch.optim.AdamW(dparams, lr=args.gan_lr, betas=(0.0, 0.99), weight_decay=0.0)
    start = 0
    gan_start = 0
    state_path = os.path.join(args.out, "train-state.pt")
    if args.resume and os.path.exists(state_path):
        st = torch.load(state_path, map_location="cpu")
        for (name, m), (a, b) in zip(lora_modules(model), st["lora"]):
            m.lora_a.data.copy_(a)
            m.lora_b.data.copy_(b)
        opt.load_state_dict(st["opt"])
        for group in opt.param_groups:
            group["lr"] = args.lr  # the saved state carries the old rate: --lr wins
        start = st["iter"]
        gan_start = st.get("gan_start", start)  # a run that turns --gan on ramps up from here
        if disc is not None and "disc" in st:
            disc.head_list.load_state_dict(st["disc"])
            dopt.load_state_dict(st["dopt"])
        if world == 1:
            rng.setstate(st["rng"])
        else:
            rng.seed(args.seed + 7919 * rank + 1_000_003 * start)
        print(f"resumed at {start}", flush=True)
    n_params = sum(prm.numel() for prm in params)
    lead = rank == 0
    if lead:
        print(f"student: {len(params) // 2} adapters, {n_params / 1e6:.1f} M parameters; {len(train_files)} train / {len(val_files)} val; {device} {dtype}, {world} GPU(s)", flush=True)
        if disc is not None:
            print(f"adversarial: weight {args.gan} after {args.gan_ramp} steps from {gan_start}, {sum(q.numel() for q in dparams) / 1e6:.2f} M discriminator parameters", flush=True)

    if start == 0 and lead:
        # The new adapters start at zero, so this is the teacher's network taking 1-2 plain steps.
        base = evaluate(model, val_files, steps_list, lp, device, dtype, args.out, "base", mu=args.mu)
        print(f"before training: {json.dumps(base)}", flush=True)
        with open(os.path.join(args.out, "val.jsonl"), "a") as f:
            f.write(json.dumps({"iter": 0, "val": base}) + "\n")
    if dist:
        dist.barrier()

    def save(it: int) -> None:
        if lead:
            meta = {"iters": it, "steps": steps_list, "mu": args.mu, "lr": args.lr, "gan": args.gan, "data": len(train_files), "gpus": world}
            save_student(model, os.path.join(args.out, f"student-{it}.safetensors"), meta)
            save_student(model, os.path.join(args.out, "student.safetensors"), meta)
            state = {"iter": it, "lora": [(m.lora_a.detach().cpu(), m.lora_b.detach().cpu()) for _, m in lora_modules(model)], "opt": opt.state_dict(), "rng": rng.getstate(), "gan_start": gan_start}
            if disc is not None:
                state.update(disc=disc.head_list.state_dict(), dopt=dopt.state_dict())
            torch.save(state, state_path)
            val = evaluate(model, val_files, steps_list, lp, device, dtype, args.out, str(it), mu=args.mu)
            print(f"val at {it}: {json.dumps(val)}", flush=True)
            with open(os.path.join(args.out, "val.jsonl"), "a") as f:
                f.write(json.dumps({"iter": it, "val": val}) + "\n")
        if dist:
            dist.barrier()

    log = open(os.path.join(args.out, "log.jsonl"), "a") if lead else None
    shape = (1, model.channels_in, *model.input_shape)
    step_cycle = itertools.cycle(steps_list)
    t0 = time.time()
    last = start
    for it in range(start + 1, args.iters + 1):
        stop = bool(args.deadline) and time.time() > args.deadline
        if dist:
            flag = torch.tensor([float(stop)], device=device)
            dist.broadcast(flag, 0)  # the first GPU's clock decides, so all stop at the same step
            stop = bool(flag.item())
        if stop:
            print(f"deadline reached at {it - 1}", flush=True)
            break
        opt.zero_grad(set_to_none=True)
        if dopt:
            dopt.zero_grad(set_to_none=True)
        lam = ramp(it, gan_start, args.gan, args.gan_ramp)
        acc = {}
        for _ in range(args.grad_accum):
            s = load_sample(rng.choice(train_files))
            cond = cond_from_sample(s, device, dtype)
            target = from_uint8(s["target"], device, torch.float32)
            n = next(step_cycle)
            box = box_of(s)
            x = student_sample(model, noise_for(int(s["seed"]), shape, device, dtype), cond, steps=n, mu=args.mu)
            m = losses(x, target, lp, args.lpips, box)
            loss = m["total"]
            if disc is not None:
                c = disc.condition(from_uint8(s["garment"], device, torch.float32))
                for prm in dparams:
                    prm.requires_grad_(False)  # the student's loss moves the student only
                f_fake = disc.features(mask_outside(x.float(), box))
                m["g"] = g_hinge(disc.heads(f_fake, c))
                if lam > 0:
                    loss = loss + lam * m["g"]
                for prm in dparams:
                    prm.requires_grad_(True)
                with torch.no_grad():
                    f_real = disc.features(mask_outside(target, box))
                real, fake = disc.heads(f_real, c), disc.heads([f.detach() for f in f_fake], c)
                m["d"] = d_hinge(real, fake)
                (m["d"] / args.grad_accum).backward()
                for k, v in real_fraction(real, fake).items():
                    acc[k] = acc.get(k, 0.0) + v / args.grad_accum
            loss = loss / args.grad_accum
            (scaler.scale(loss) if scaler else loss).backward()
            for k, v in m.items():
                acc[k] = acc.get(k, 0.0) + float(v.detach()) / args.grad_accum
        if dist:
            average_grads(params, dist, world)
            if dparams:
                average_grads(dparams, dist, world)
        if scaler:
            scaler.unscale_(opt)
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        if scaler:
            scaler.step(opt)
            scaler.update()
        else:
            opt.step()
        if dopt:
            torch.nn.utils.clip_grad_norm_(dparams, 10.0)
            dopt.step()
        last = it
        if lead and (it % 10 == 0 or it == start + 1):
            rate = (time.time() - t0) / (it - start)
            line = {"iter": it, **{k: round(v, 5) for k, v in acc.items()}, "s_per_iter": round(rate, 2)}
            if disc is not None:
                line["gan_w"] = round(lam, 4)
            if str(device).startswith("cuda"):
                line["mem_gb"] = round(torch.cuda.max_memory_allocated() / 1e9, 2)
            log.write(json.dumps(line) + "\n")
            log.flush()
            print(json.dumps(line), flush=True)
        if it % args.save_every == 0:
            save(it)
    if last > start and last % args.save_every != 0:
        save(last)  # the final step, or where the deadline stopped it
    if dist:
        dist.destroy_process_group()
    return 0


if __name__ == "__main__":
    sys.exit(main())
