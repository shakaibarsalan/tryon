"""A few-step student of FASHN VTON 1.5 for live keyframes (stage one in reports/Own live video try on models.md).

FASHN renders with ~15 guided Euler steps of a rectified-flow MMDiT (~25 network passes). The
student is the same network plus a LoRA adapter trained (distill/train.py) so that 1-2 conditional
passes land where the teacher's whole guided trajectory lands for the same noise. Guidance is baked
in, so there is no unconditional pass either.

The adapter stays separate from the base weights: the server switches it on for live keyframes and
off for full renders ("Make it real"), which keep the teacher's quality.

Time runs from 0 (noise) to 1 (image), as upstream's sampler does (fashn_vton/pipeline.py _sample).
"""

from __future__ import annotations

import json
import math
from contextlib import contextmanager
from typing import Dict, Iterable, Iterator, List, Optional

import torch
from torch import nn

# Which linear layers get an adapter: attention, MLPs and the timestep modulation of every block.
DEFAULT_TARGETS = ("qkv", "proj", "img_mlp.0", "img_mlp.2", "txt_mlp.0", "txt_mlp.2", "linear1", "linear2", "lin")


def rf_schedule(steps: int, mu: float = 1.5) -> List[float]:
    """Upstream's shifted schedule (utils/sampling.py get_rf_schedule), 0 -> 1, steps + 1 points."""
    out = []
    for i in range(steps + 1):
        t = 1.0 - i / steps  # linspace(1, 0)
        shifted = 0.0 if t <= 0 else math.exp(-mu) / (math.exp(-mu) + (1.0 / t - 1.0))
        out.append(shifted)
    return out[::-1]


def student_sample(model: nn.Module, noise: torch.Tensor, cond: Dict[str, torch.Tensor], steps: int = 1, mu: float = 1.5, checkpoint: bool = False) -> torch.Tensor:
    """Euler steps with the conditional pass only. Differentiable (training) unless called under no_grad."""
    x = noise
    ts = rf_schedule(steps, mu)
    with adapters(model, True):
        for t_curr, t_next in zip(ts[:-1], ts[1:]):
            t_vec = torch.full((x.shape[0],), t_curr, dtype=x.dtype, device=x.device)
            if checkpoint:
                from torch.utils.checkpoint import checkpoint as recompute

                v = recompute(lambda a, b: model.forward(a, b, **cond)["x"], x, t_vec, use_reentrant=False)
            else:
                v = model.forward(x, t_vec, **cond)["x"]
            x = x + (t_next - t_curr) * v
    return x


@torch.no_grad()
def teacher_sample(model: nn.Module, noise: torch.Tensor, cond: Dict[str, torch.Tensor], steps: int = 30, guidance: float = 1.5, cfg_steps: Optional[int] = None, mu: float = 1.5) -> torch.Tensor:
    """Upstream's guided Euler sampler with explicit noise: guidance on the first `cfg_steps` steps
    (all but the last when None, as upstream's skip_cfg_last_n_steps=1), the conditional pass after."""
    x = noise
    ts = rf_schedule(steps, mu)
    guided = steps - 1 if cfg_steps is None else cfg_steps
    with adapters(model, False):
        for i, (t_curr, t_next) in enumerate(zip(ts[:-1], ts[1:])):
            t_vec = torch.full((x.shape[0],), t_curr, dtype=x.dtype, device=x.device)
            if guidance > 1.0 and i < guided:
                pred = model.forward_for_cfg(x, t_vec, **cond)
                v = pred["v_u"] + guidance * (pred["v_c"] - pred["v_u"])
            else:
                v = model.forward(x, t_vec, **cond)["x"]
            x = x + (t_next - t_curr) * v
    return x


class LoRALinear(nn.Module):
    """y = base(x) + (x A^T) B^T * alpha / rank, while enabled. B starts at zero: an untrained
    adapter changes nothing."""

    def __init__(self, base: nn.Linear, rank: int, alpha: float):
        super().__init__()
        self.base = base
        self.rank = rank
        self.scale = alpha / rank
        self.lora_a = nn.Parameter(torch.empty(rank, base.in_features, device=base.weight.device, dtype=torch.float32))
        self.lora_b = nn.Parameter(torch.zeros(base.out_features, rank, device=base.weight.device, dtype=torch.float32))
        nn.init.kaiming_uniform_(self.lora_a, a=math.sqrt(5))
        self.enabled = True

    @property
    def weight(self) -> torch.Tensor:  # some upstream code reads .weight (e.g. dtype checks)
        return self.base.weight

    @property
    def bias(self) -> Optional[torch.Tensor]:
        return self.base.bias

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        y = self.base(x)
        if not self.enabled:
            return y
        a = self.lora_a.to(x.dtype)
        b = self.lora_b.to(x.dtype)
        return y + (x @ a.t() @ b.t()) * self.scale


def _matches(name: str, targets: Iterable[str]) -> bool:
    return any(name == t or name.endswith("." + t) for t in targets)


def add_lora(model: nn.Module, rank: int = 32, alpha: float = 32.0, targets: Iterable[str] = DEFAULT_TARGETS) -> List[str]:
    """Wraps the matching nn.Linear layers in place. Returns their names."""
    targets = tuple(targets)
    names = [n for n, m in model.named_modules() if isinstance(m, nn.Linear) and _matches(n, targets)]
    for name in names:
        parent_name, _, child = name.rpartition(".")
        parent = model.get_submodule(parent_name) if parent_name else model
        setattr(parent, child, LoRALinear(getattr(parent, child), rank, alpha))
    return names


def lora_modules(model: nn.Module) -> Iterator[tuple]:
    for name, m in model.named_modules():
        if isinstance(m, LoRALinear):
            yield name, m


@contextmanager
def adapters(model: nn.Module, on: bool):
    """Switches every adapter on or off for a block of code (a no-op for a model without any)."""
    mods = [m for _, m in lora_modules(model)]
    before = [m.enabled for m in mods]
    for m in mods:
        m.enabled = on
    try:
        yield
    finally:
        for m, b in zip(mods, before):
            m.enabled = b


def lora_state_dict(model: nn.Module) -> Dict[str, torch.Tensor]:
    out = {}
    for name, m in lora_modules(model):
        out[f"{name}.lora_a"] = m.lora_a.detach().float().cpu().contiguous()
        out[f"{name}.lora_b"] = m.lora_b.detach().float().cpu().contiguous()
    return out


def save_student(model: nn.Module, path: str, meta: Dict[str, object]) -> None:
    from safetensors.torch import save_file

    mods = list(lora_modules(model))
    if not mods:
        raise ValueError("The model has no adapters to save")
    info = {"rank": mods[0][1].rank, "alpha": mods[0][1].scale * mods[0][1].rank, "targets": sorted({n.rsplit(".", 1)[-1] for n, _ in mods})}
    info.update(meta)
    save_file(lora_state_dict(model), path, metadata={"student": json.dumps(info)})


def load_student(model: nn.Module, path: str) -> Dict[str, object]:
    """Adds the adapters saved in `path` to the model (disabled until `adapters(model, True)`)."""
    from safetensors import safe_open

    with safe_open(path, framework="pt") as f:
        info = json.loads((f.metadata() or {}).get("student", "{}"))
        tensors = {k: f.get_tensor(k) for k in f.keys()}
    rank = int(info.get("rank", 0)) or next(iter(v.shape[0] for k, v in tensors.items() if k.endswith(".lora_a")))
    alpha = float(info.get("alpha", rank))
    wanted = sorted({k.rsplit(".", 1)[0] for k in tensors})
    names = add_lora(model, rank, alpha, targets=wanted)
    missing = sorted(set(wanted) - set(names))
    if missing:
        raise ValueError(f"The student doesn't fit this model: no layer for {missing[:3]}")
    for name, m in lora_modules(model):
        m.lora_a.data.copy_(tensors[f"{name}.lora_a"])
        m.lora_b.data.copy_(tensors[f"{name}.lora_b"])
        m.enabled = False
        m.requires_grad_(False)
    return info
