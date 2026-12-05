"""Tests for the adversarial loss (gan.py). They need torch (the FASHN venv) and are skipped elsewhere;
the DINOv2 test also needs facebook/dinov2-small in the Hugging Face cache.

    ~/Drive/vton-upstream/.venv/bin/python -m unittest discover -s distill/tests
"""

from __future__ import annotations

import os
import sys
import unittest

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # read once when huggingface_hub is imported: never reach the Hub
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

try:
    import torch
except ImportError:  # system python without torch
    torch = None


@unittest.skipIf(torch is None, "torch not installed")
class GanTests(unittest.TestCase):
    def test_mask_outside_blacks_out_the_padding(self):
        from gan import mask_outside

        x = torch.ones(1, 3, 8, 6)
        m = mask_outside(x, (2, 6, 1, 5))
        self.assertTrue(torch.all(m[..., 2:6, 1:5] == 1))
        self.assertTrue(torch.all(m[..., :2, :] == -1))
        self.assertTrue(torch.all(m[..., :, 5:] == -1))
        self.assertIs(mask_outside(x, None), x)

    def test_ramp(self):
        from gan import ramp

        self.assertEqual(ramp(100, 100, 0.2, 200), 0.0)
        self.assertAlmostEqual(ramp(200, 100, 0.2, 200), 0.1)
        self.assertEqual(ramp(900, 100, 0.2, 200), 0.2)
        self.assertEqual(ramp(5, 0, 0.0, 200), 0.0)
        self.assertEqual(ramp(5, 0, 0.2, 0), 0.2)

    def test_hinge_losses(self):
        from gan import d_hinge, g_hinge

        sure = [torch.full((1, 1, 2, 2), 2.0)], [torch.full((1, 1, 2, 2), -2.0)]
        self.assertEqual(float(d_hinge(*sure)), 0.0)  # right with margin: nothing to learn
        fooled = [torch.full((1, 1, 2, 2), -1.0)], [torch.full((1, 1, 2, 2), 1.0)]
        self.assertEqual(float(d_hinge(*fooled)), 4.0)
        self.assertEqual(float(g_hinge([torch.full((1, 1, 2, 2), 3.0)])), -3.0)

    def test_head_uses_the_garment(self):
        from gan import Head

        torch.manual_seed(0)
        h = Head(16, hidden=8)
        f = torch.randn(2, 16, 4, 3)
        a, b = torch.randn(2, 16), torch.randn(2, 16)
        self.assertEqual(tuple(h(f, a).shape), (2, 1, 4, 3))
        self.assertFalse(torch.allclose(h(f, a), h(f, b)))

    def test_dinov2_discriminator_end_to_end(self):
        try:
            from huggingface_hub import try_to_load_from_cache

            cached = try_to_load_from_cache("facebook/dinov2-small", "model.safetensors")
        except Exception:
            cached = None
        if not isinstance(cached, str):
            self.skipTest("facebook/dinov2-small not in the Hugging Face cache")
        from gan import Discriminator, d_hinge, g_hinge

        torch.manual_seed(0)
        d = Discriminator("cpu")
        x = (torch.rand(1, 3, 96, 64) * 2 - 1).requires_grad_(True)
        garment = torch.rand(1, 3, 96, 64) * 2 - 1
        c = d.condition(garment)
        self.assertEqual(tuple(c.shape), (1, d.backbone.config.hidden_size))
        feats = d.features(x)
        self.assertEqual(len(feats), 4)
        self.assertEqual(tuple(feats[0].shape[-2:]), (32, 21))
        for prm in d.head_parameters():
            prm.requires_grad_(False)
        g_hinge(d.heads(feats, c)).backward()
        self.assertIsNotNone(x.grad)  # the student's image gets a gradient through DINOv2
        self.assertTrue(all(p.grad is None for p in d.head_parameters()))
        self.assertTrue(all(p.grad is None for p in d.backbone.parameters()))  # frozen
        for prm in d.head_parameters():
            prm.requires_grad_(True)
        d_hinge(d.heads([f.detach() for f in feats], c), d.heads([f.detach() for f in feats], c)).backward()
        self.assertTrue(all(p.grad is not None for p in d.head_parameters()))


if __name__ == "__main__":
    unittest.main()
