"""Tests for the distilled student's adapter and samplers (student.py). Needs torch, so they run with
the FASHN venv (~/Drive/vton-upstream/.venv/bin/python) and are skipped elsewhere."""

from __future__ import annotations

import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import torch
    from torch import nn
except ImportError:  # the stdlib-only test run
    torch = None


class Block(nn.Module if torch else object):
    def __init__(self):
        super().__init__()
        self.qkv = nn.Linear(4, 12)
        self.proj = nn.Linear(4, 4)
        self.other = nn.Linear(4, 4)


class Tiny(nn.Module if torch else object):
    """Stands in for TryOnModel: forward(x, t, **cond) -> {"x": velocity}."""

    channels_in = 1
    input_shape = (2, 2)

    def __init__(self):
        super().__init__()
        self.blocks = nn.ModuleList([Block(), Block()])

    def forward(self, x, times, ca_images=None, mask=None, **_):
        h = x.flatten(1)
        for b in self.blocks:
            h = b.proj(h) + b.other(h)
        if mask is not None:  # unconditional half: ignore the condition
            h = torch.where(mask[:, None], h + ca_images.flatten(1), h)
        elif ca_images is not None:
            h = h + ca_images.flatten(1)
        return {"x": h.view_as(x) + times.view(-1, 1, 1, 1)}

    def forward_for_cfg(self, x, times, **cond):
        mask = torch.tensor([True] * x.shape[0] + [False] * x.shape[0])
        out = self.forward(torch.cat([x, x]), torch.cat([times, times]), mask=mask, **{k: torch.cat([v, v]) for k, v in cond.items()})["x"]
        c, u = out.split(x.shape[0])
        return {"v_c": c, "v_u": u}


@unittest.skipIf(torch is None, "torch not installed")
class StudentTests(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(0)

    def test_schedule_matches_upstream(self):
        from student import rf_schedule

        for steps in (1, 2, 4, 15, 30):
            t = torch.linspace(1, 0, steps + 1)
            mu = -1.5
            ref = (math.exp(mu) / (math.exp(mu) + (1 / t - 1) ** 1.0)).tolist()[::-1]
            ours = rf_schedule(steps)
            self.assertEqual(len(ours), steps + 1)
            for a, b in zip(ours, ref):
                self.assertAlmostEqual(a, b, places=6)
            self.assertEqual((ours[0], ours[-1]), (0.0, 1.0))

    def test_shift_moves_the_two_step_midpoint(self):
        from student import rf_schedule

        self.assertAlmostEqual(rf_schedule(2)[1], 0.182, places=3)  # upstream's shift: second pass nearly all noise
        self.assertAlmostEqual(rf_schedule(2, mu=0.0)[1], 0.5, places=6)  # train.py --mu 0: halfway

    def test_new_adapters_change_nothing_and_switch(self):
        from student import adapters, add_lora, lora_modules

        m = Tiny()
        x = torch.randn(1, 4)
        before = m.blocks[0].proj(x)
        names = add_lora(m, rank=2, alpha=2.0)
        self.assertEqual(sorted(names), ["blocks.0.proj", "blocks.0.qkv", "blocks.1.proj", "blocks.1.qkv"])
        self.assertTrue(torch.allclose(m.blocks[0].proj(x), before))
        for _, mod in lora_modules(m):
            mod.lora_b.data.fill_(0.5)
        changed = m.blocks[0].proj(x)
        self.assertFalse(torch.allclose(changed, before))
        with adapters(m, False):
            self.assertTrue(torch.allclose(m.blocks[0].proj(x), before))
        self.assertTrue(torch.allclose(m.blocks[0].proj(x), changed))

    def test_save_and_load_round_trip(self):
        from student import add_lora, adapters, load_student, lora_modules, save_student

        a = Tiny()
        base_state = {k: v.clone() for k, v in a.state_dict().items()}
        add_lora(a, rank=2, alpha=4.0, targets=("proj",))
        for _, mod in lora_modules(a):
            mod.lora_b.data.normal_()
        x = torch.randn(1, 4)
        want = a.blocks[1].proj(x)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "s.safetensors")
            save_student(a, path, {"steps": [1, 2]})
            b = Tiny()
            b.load_state_dict(base_state)
            info = load_student(b, path)
        self.assertEqual((info["rank"], info["alpha"], info["steps"]), (2, 4.0, [1, 2]))
        self.assertTrue(torch.allclose(b.blocks[1].proj(x), b.blocks[1].proj.base(x)))  # loaded switched off
        with adapters(b, True):
            self.assertTrue(torch.allclose(b.blocks[1].proj(x), want, atol=1e-6))

    def test_samplers(self):
        from student import add_lora, lora_modules, student_sample, teacher_sample

        m = Tiny()
        noise = torch.randn(1, 1, 2, 2)
        cond = {"ca_images": torch.randn(1, 1, 2, 2)}
        # One Euler step from t=0 to 1 is noise + v(noise, 0).
        want = noise + m.forward(noise, torch.zeros(1), **cond)["x"]
        self.assertTrue(torch.allclose(student_sample(m, noise, cond, steps=1), want))
        # Guidance 1.0 is the conditional pass alone: same as the student without adapters.
        self.assertTrue(torch.allclose(teacher_sample(m, noise, cond, steps=3, guidance=1.0), student_sample(m, noise, cond, steps=3)))
        # The teacher never uses the adapters.
        add_lora(m, rank=2, alpha=2.0)
        plain = teacher_sample(m, noise, cond, steps=3, guidance=1.5)
        for _, mod in lora_modules(m):
            mod.lora_b.data.fill_(1.0)
        self.assertTrue(torch.allclose(teacher_sample(m, noise, cond, steps=3, guidance=1.5), plain))
        self.assertFalse(torch.allclose(student_sample(m, noise, cond, steps=1), want))
        # The student is differentiable in its adapters.
        student_sample(m, noise, cond, steps=2).sum().backward()
        self.assertIsNotNone(dict(lora_modules(m))["blocks.0.proj"].lora_a.grad)  # qkv is unused here


if __name__ == "__main__":
    unittest.main()
