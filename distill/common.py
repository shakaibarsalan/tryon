"""Shared bits of the distillation scripts: the render server's runner (for FASHN and its
preprocessing), uint8 <-> model tensors, and one training sample on disk."""

from __future__ import annotations

import os
import sys
from typing import Dict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "vton-server"))

if os.environ.get("TRYON_ORT_PRELOAD") == "1":
    # onnxruntime-gpu next to a pip-installed torch (Kaggle): load the CUDA libraries torch brought,
    # or DWPose silently falls back to the CPU.
    try:
        import torch  # noqa: F401
        import onnxruntime

        onnxruntime.preload_dlls()
    except Exception as e:  # the CPU is slower, not wrong
        print(f"onnxruntime.preload_dlls failed: {e}", file=sys.stderr)

CATEGORIES = ("tops", "bottoms", "one-pieces")
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")


def default_device() -> str:
    import torch

    return "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"


def to_uint8(t) -> np.ndarray:
    """A model tensor (1, C, H, W) in [-1, 1] -> HxWxC (or HxW) uint8."""
    a = ((t.detach().float().cpu()[0] + 1.0) * 127.5).round().clamp(0, 255).to(dtype=__import__("torch").uint8).numpy()
    a = np.transpose(a, (1, 2, 0))
    return a[..., 0] if a.shape[2] == 1 else a


def from_uint8(a: np.ndarray, device, dtype):
    """HxWxC (or HxW) uint8 -> (1, C, H, W) in [-1, 1], as upstream's normalize_uint8_to_neg1_1."""
    import torch

    if a.ndim == 2:
        a = a[..., None]
    t = torch.from_numpy(np.ascontiguousarray(np.transpose(a, (2, 0, 1)))).float().unsqueeze(0)
    return (t / 127.5 - 1.0).to(device=device, dtype=dtype)


def noise_for(seed: int, shape, device, dtype):
    """The same noise for a seed on any device (drawn on the CPU)."""
    import torch

    g = torch.Generator().manual_seed(int(seed))
    return torch.randn(shape, generator=g).to(device=device, dtype=dtype)


def save_sample(path: str, sample: Dict[str, object]) -> None:
    tmp = path + ".tmp.npz"
    np.savez_compressed(tmp, **sample)
    os.replace(tmp, path)


def load_sample(path: str) -> Dict[str, np.ndarray]:
    with np.load(path) as z:
        return {k: z[k] for k in z.files}


def cond_from_sample(s: Dict[str, np.ndarray], device, dtype) -> Dict[str, object]:
    import torch

    return {
        "ca_images": from_uint8(s["ca"], device, dtype),
        "person_poses": from_uint8(s["ppose"], device, dtype),
        "garment_images": from_uint8(s["garment"], device, dtype),
        "garment_poses": from_uint8(s["gpose"], device, dtype),
        "garment_categories": torch.tensor([int(s["label"])], device=device),
    }


def list_images(root: str):
    out = []
    for d, _, files in os.walk(root):
        out += [os.path.join(d, f) for f in files if f.lower().endswith(IMAGE_EXT)]
    return sorted(out)
