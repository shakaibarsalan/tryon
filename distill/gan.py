"""An adversarial loss for the student: a discriminator on frozen DINOv2 features.

Regression to the teacher (L2 + LPIPS) leaves a 1-2 step student soft: it averages over details it
can't place. Few-step distillation work fixes that by adding a discriminator that treats the
teacher's own images as "real" (Diffusion2GAN, ADD, DMD2, DirectTryOn). ADD found a frozen DINOv2
backbone with small trainable heads the best choice, and it is cheap here: FASHN works on pixels,
so the student's image goes straight in.

    D = Discriminator(device)
    feats = D.features(image)                      # frozen DINOv2-S/14, a few depths
    logits = D.heads(feats, D.condition(garment))  # one logit per token and depth

Hinge loss. The garment photo's DINOv2 [CLS] token conditions every head (projection), so the
discriminator judges "is this the teacher's rendering of this garment", not just "is it sharp".
DINOv2 (facebook/dinov2-small) is Apache-2.0.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

import torch
import torch.nn.functional as F
from torch import nn

BACKBONE = "facebook/dinov2-small"
LAYERS = (3, 6, 9, 12)  # hidden_states indices: 0 is the patch embedding, 12 the last block
SIZE = (448, 294)  # height, width: multiples of DINOv2's 14-pixel patch, close to FASHN's 3:2
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)


def mask_outside(x: torch.Tensor, box: Optional[Tuple[int, int, int, int]]) -> torch.Tensor:
    """Black (-1) outside the picture, so FASHN's padding can't tell real from fake."""
    if box is None:
        return x
    top, bottom, left, right = box
    m = torch.zeros_like(x[:, :1])
    m[..., top:bottom, left:right] = 1
    return x * m - (1 - m)


class Head(nn.Module):
    """Token features -> one logit per token, plus a projection term for the garment."""

    def __init__(self, dim: int, hidden: int = 128):
        super().__init__()
        self.body = nn.Sequential(
            nn.Conv2d(dim, hidden, 1),
            nn.LeakyReLU(0.2),
            nn.Conv2d(hidden, hidden, 3, padding=1),
            nn.LeakyReLU(0.2),
        )
        self.out = nn.Conv2d(hidden, 1, 1)
        self.cond = nn.Linear(dim, hidden)
        self.hidden = hidden

    def forward(self, f: torch.Tensor, c: torch.Tensor) -> torch.Tensor:
        h = self.body(f)
        proj = (self.cond(c)[:, :, None, None] * h).sum(1, keepdim=True) / math.sqrt(self.hidden)
        return self.out(h) + proj


class Discriminator(nn.Module):
    def __init__(self, device, dtype=torch.float32, layers: Sequence[int] = LAYERS, backbone: str = BACKBONE):
        super().__init__()
        from transformers import Dinov2Model

        self.backbone = Dinov2Model.from_pretrained(backbone).to(device, dtype=dtype).eval()
        self.backbone.requires_grad_(False)
        self.layers = tuple(layers)
        dim = self.backbone.config.hidden_size
        self.head_list = nn.ModuleList([Head(dim) for _ in self.layers]).to(device)  # float32
        self.dtype = dtype
        self.register_buffer("mean", torch.tensor(MEAN, device=device).view(1, 3, 1, 1), persistent=False)
        self.register_buffer("std", torch.tensor(STD, device=device).view(1, 3, 1, 1), persistent=False)

    def head_parameters(self) -> List[nn.Parameter]:
        return list(self.head_list.parameters())

    def _run(self, x: torch.Tensor):
        """x in [-1, 1], any size -> DINOv2 outputs at SIZE. Differentiable in x."""
        x = F.interpolate(x.float(), size=SIZE, mode="bilinear", align_corners=False, antialias=True)
        x = ((x + 1) / 2 - self.mean) / self.std
        return self.backbone(pixel_values=x.to(self.dtype), output_hidden_states=True)

    def features(self, x: torch.Tensor) -> List[torch.Tensor]:
        """Patch tokens at each chosen depth, as (B, dim, H/14, W/14) float32 maps."""
        out = self._run(x)
        gh, gw = SIZE[0] // 14, SIZE[1] // 14
        maps = []
        for i in self.layers:
            tok = out.hidden_states[i][:, 1:].float()  # drop [CLS]
            maps.append(tok.transpose(1, 2).reshape(tok.shape[0], -1, gh, gw))
        return maps

    @torch.no_grad()
    def condition(self, garment: torch.Tensor) -> torch.Tensor:
        """The garment photo's [CLS] token (B, dim), float32."""
        return self._run(garment).pooler_output.float()

    def heads(self, feats: List[torch.Tensor], c: torch.Tensor) -> List[torch.Tensor]:
        return [h(f, c) for h, f in zip(self.head_list, feats)]


def d_hinge(real: List[torch.Tensor], fake: List[torch.Tensor]) -> torch.Tensor:
    """Discriminator: push real logits above +1 and fake ones below -1."""
    return sum(F.relu(1 - r).mean() + F.relu(1 + f).mean() for r, f in zip(real, fake)) / len(real)


def g_hinge(fake: List[torch.Tensor]) -> torch.Tensor:
    """Student: raise the discriminator's logits on its own images."""
    return -sum(f.mean() for f in fake) / len(fake)


def ramp(it: int, start: int, weight: float, steps: int) -> float:
    """The adversarial weight, from 0 at `start` up to `weight` over `steps` optimizer steps."""
    if weight <= 0:
        return 0.0
    if steps <= 0:
        return weight
    return weight * min(1.0, max(0.0, (it - start) / steps))


def real_fraction(real: List[torch.Tensor], fake: List[torch.Tensor]) -> Dict[str, float]:
    """How often the discriminator is right, for the log (0.5 = can't tell)."""
    r = sum(float((x > 0).float().mean()) for x in real) / len(real)
    f = sum(float((x < 0).float().mean()) for x in fake) / len(fake)
    return {"d_real_ok": round(r, 3), "d_fake_ok": round(f, 3)}
