"""Runs FASHN VTON 1.5 (github.com/fashn-AI/fashn-vton-1.5) for the render server.

Apple Silicon notes:
  * MPS has no float64, and the model's RoPE helper builds its frequencies in float64, so `rope`
    is swapped for a float32 copy when the device is MPS.
  * MPS attention builds the full attention matrix. With ~6,900 image tokens and the guidance
    batch of 2 that is several GB per layer, and a 32 GB Mac starts swapping. On MPS attention runs
    in chunks of queries instead (VTON_ATTN_CHUNK, default 1024), which gives the same result.
  * The checkpoint is loaded on the CPU and then moved, which avoids safetensors' device loader.
  * DWPose (ONNX) and the human parser run on the CPU unless the device is CUDA, as upstream does.

Before rendering, the person photo is checked with the pose detector already in the pipeline:
exactly one person, and enough of the body for the garment (shoulders for tops, so someone sitting
at a laptop with their hips out of view can try one on; hips and knees for dresses and bottoms). `garment_photo_type: "auto"` becomes "model" when a person is found in the garment
photo and "flat-lay" otherwise.
"""

from __future__ import annotations

import io
import logging
import os
import threading
import time
from typing import Dict, List, Optional, Sequence, Tuple

from jobs import Job, RenderError
from live import Busy

log = logging.getLogger("vton-server")

# COCO body keypoint indices, as DWPose's pose model returns them (before upstream's OpenPose remap).
SHOULDERS = (5, 6)
HIPS = (11, 12)
KNEES = (13, 14)
VISIBLE = 0.3  # upstream KEYPOINT_VISIBILITY_THRESHOLD

NEEDS = {
    "tops": [("shoulders", SHOULDERS)],
    "bottoms": [("hips", HIPS), ("knees", KNEES)],
    "one-pieces": [("shoulders", SHOULDERS), ("hips", HIPS), ("knees", KNEES)],
}
HINT = {
    "tops": "Use a photo that shows you from the head down to at least your chest.",
    "bottoms": "Use a photo that shows you from the waist down to at least your knees.",
    "one-pieces": "Use a photo that shows you from the head down to at least your knees.",
}


def body_problem(category: str, people: List[Dict]) -> Optional[RenderError]:
    """Checks the people found in the person photo. Returns an error, or None when it's usable.

    Each person is {"area": box area in pixels, "scores": [17 COCO body keypoint scores]}.
    """
    hint = HINT.get(category, HINT["tops"])
    if not people:
        return RenderError("pose_not_found", "We couldn't find a person in your photo. " + hint)
    biggest = max(p["area"] for p in people)
    # People much smaller than the main one (a poster, someone far behind) don't count.
    main = [p for p in people if p["area"] >= 0.2 * biggest]
    if len(main) > 1:
        return RenderError("pose_not_found", "Your photo has more than one person in it. Use a photo of just you.")
    scores = max(people, key=lambda p: p["area"])["scores"]
    missing = [name for name, idx in NEEDS.get(category, NEEDS["tops"]) if not any(scores[i] > VISIBLE for i in idx)]
    if missing:
        return RenderError("pose_not_found", f"Your {' and '.join(missing)} aren't visible in the photo. " + hint)
    return None


def _jpeg(img) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=90)
    return buf.getvalue()


class FakeRunner:
    """No model: waits a moment and returns the person photo. For UI work and smoke tests."""

    def __init__(self, seconds: float = 2.0):
        self.seconds = seconds

    def info(self) -> dict:
        return {"ready": True, "device": "fake", "dtype": "none", "model": "fake"}

    def run(self, job: Job) -> bytes:
        for i in range(job.steps):
            job.step = i + 1
            time.sleep(self.seconds / max(1, job.steps))
        if job.person is None:
            raise RenderError("provider_error", "Job has no images")
        return job.person  # already a JPEG/PNG/WebP; the fake doesn't re-encode

    def prepare_live(self, garment: bytes, category: str, photo_type: str) -> object:
        return {"category": category, "photo_type": photo_type, "garment_bytes": len(garment)}

    def render_live(self, prepared: object, person: bytes, steps: int, seed: int) -> Tuple[bytes, Dict[str, float]]:
        time.sleep(self.seconds / 10)
        return person, {"prep": 0.0, "render": self.seconds / 10}

    def render_live_pick(self, prepared: object, person: bytes, steps: int, seeds: Sequence[int]) -> Tuple[bytes, Dict[str, float], int]:
        time.sleep(self.seconds / 10 * len(seeds))
        return person, {"prep": 0.0, "render": self.seconds / 10 * len(seeds), "pick": 0.0}, seeds[0]


class FashnRunner:
    def __init__(self, weights_dir: str, device: str = "auto", dtype: str = "auto", guidance: float = 1.5, cfg_steps: int = 0, student: Optional[str] = None):
        import torch

        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
        self.device = device
        self._lock = threading.Lock()
        self._current: Optional[Job] = None
        self._patch_upstream(device)

        from fashn_vton import TryOnPipeline

        t0 = time.time()
        self.pipe = TryOnPipeline(weights_dir=weights_dir, device=device)
        want = {"float32": torch.float32, "float16": torch.float16, "bfloat16": torch.bfloat16}.get(dtype)
        if want is None and device.startswith("cuda") and torch.cuda.get_device_capability()[0] < 8:
            # Upstream picks bfloat16 whenever torch says it's supported, but before Ampere (a T4)
            # it's only emulated: float16 runs on the tensor cores.
            want = torch.float16
        if want is not None and want != self.pipe.inference_dtype:
            self.pipe.inference_dtype = want
            self.pipe.tryon_model.to(dtype=want)
        self.dtype = str(self.pipe.inference_dtype).replace("torch.", "")
        self.guidance = guidance
        self.cfg_steps = cfg_steps
        self._model_calls = 0
        if guidance <= 1.0:
            self._skip_unconditional_pass()
        elif cfg_steps > 0:
            self._guide_first_steps_only()
        # A distilled student for live keyframes (student.py), off for everything else.
        self.student: Optional[str] = None
        self._scorer = None  # seedpick.GarmentScorer, loaded by load_scorer()
        self.student_mu = 1.5  # time shift of its steps, from the adapter (train.py --mu)
        if student:
            from student import load_student

            info = load_student(self.pipe.tryon_model, student)
            self.student = os.path.basename(student)
            self.student_mu = float(info.get("mu", 1.5))
            log.info("student %s loaded (%s)", self.student, {k: info[k] for k in ("rank", "steps", "mu") if k in info})
        self.load_s = time.time() - t0
        log.info("FASHN VTON 1.5 loaded on %s (%s) in %.1f s", self.device, self.dtype, self.load_s)

    def _patch_upstream(self, device: str) -> None:
        import torch
        from einops import rearrange
        from fashn_vton import pipeline as pipeline_mod
        from fashn_vton import tryon_mmdit
        from fashn_vton.utils import checkpoint as checkpoint_mod

        if device == "mps":

            def rope(pos, dim: int, theta: int):  # upstream rope() in float32
                assert dim % 2 == 0
                scale = torch.arange(0, dim, 2, dtype=torch.float32, device=pos.device) / dim
                omega = 1.0 / (theta**scale)
                out = torch.einsum("...n,d->...nd", pos.float(), omega)
                out = torch.stack([torch.cos(out), -torch.sin(out), torch.sin(out), torch.cos(out)], dim=-1)
                out = rearrange(out, "b n d (i j) -> b n d i j", i=2, j=2)
                return out.float()

            tryon_mmdit.rope = rope

            chunk = max(128, int(os.environ.get("VTON_ATTN_CHUNK", "1024")))
            sdpa = torch.nn.functional.scaled_dot_product_attention

            def chunked_attention(q, k, v):  # q, k, v: (batch, heads, tokens, dim)
                n = q.shape[2]
                if n <= chunk:
                    return sdpa(q, k, v)
                out = torch.empty_like(q)
                for i in range(0, n, chunk):
                    out[:, :, i : i + chunk] = sdpa(q[:, :, i : i + chunk], k, v)
                return out

            tryon_mmdit._attn_processor = chunked_attention

        original_load = checkpoint_mod.load_checkpoint

        def load_on_cpu(path: str, device: str = "cpu") -> dict:
            return original_load(path, device="cpu")

        pipeline_mod.load_checkpoint = load_on_cpu

        runner = self

        def progress_tqdm(iterable, *args, **kwargs):  # stands in for tqdm in the sampling loop
            for i, item in enumerate(iterable):
                job = runner._current
                if job is not None:
                    job.step = i
                yield item

        pipeline_mod.tqdm = progress_tqdm

    def _skip_unconditional_pass(self) -> None:
        """Guidance 1.0 ignores the unconditional half of the batch, so don't compute it (about 2x faster)."""
        from fashn_vton.utils import compact

        model = self.pipe.tryon_model

        def conditional_only(*args, **kwargs):
            out = model.forward(*args, **compact(kwargs))["x"]
            return {"v_c": out, "v_u": out}

        model.forward_for_cfg = conditional_only

    def _guide_first_steps_only(self) -> None:
        """Guidance for the first `cfg_steps` steps only, then the conditional pass alone (half the cost).

        Guidance shapes the garment's layout early on: with none at all (guidance 1.0) Pangaia's small
        chest logo smeared into a stripe across the shirt and a dark line ran along the hem. Upstream
        computes the unconditional half on every step, even the final ones it doesn't guide.
        """
        from fashn_vton.utils import compact

        model = self.pipe.tryon_model
        full = model.forward_for_cfg

        def forward_for_cfg(*args, **kwargs):
            self._model_calls += 1
            if self._model_calls <= self.cfg_steps:
                return full(*args, **kwargs)
            out = model.forward(*args, **compact(kwargs))["x"]
            return {"v_c": out, "v_u": out}

        model.forward_for_cfg = forward_for_cfg

    def info(self) -> dict:
        info = {"ready": True, "device": self.device, "dtype": self.dtype, "guidance": self.guidance, "cfg_steps": self.cfg_steps, "model": "fashn-vton-1.5"}
        if self.student:
            info["student"] = self.student
        return info

    def _people(self, rgb) -> List[Dict]:
        """Every person the detector finds: box area and the 17 COCO body keypoint scores."""
        import numpy as np
        from fashn_vton.dwpose.onnxdet import inference_detector
        from fashn_vton.dwpose.onnxpose import inference_pose

        bgr = np.ascontiguousarray(rgb[..., ::-1])
        wholebody = self.pipe.pose_model.pose_estimation
        boxes = inference_detector(wholebody.session_det, bgr)
        if len(boxes) == 0:
            return []
        _, scores = inference_pose(wholebody.session_pose, boxes, bgr)
        return [
            {"area": float((b[2] - b[0]) * (b[3] - b[1])), "scores": [float(x) for x in scores[i, :17]]}
            for i, b in enumerate(boxes)
        ]

    def run(self, job: Job) -> bytes:
        import numpy as np
        from PIL import Image

        if job.person is None or job.garment is None:
            raise RenderError("provider_error", "Job has no images")
        try:
            person = Image.open(io.BytesIO(job.person)).convert("RGB")
            garment = Image.open(io.BytesIO(job.garment)).convert("RGB")
        except Exception:
            raise RenderError("image_invalid", "An image could not be decoded")

        category = "tops" if job.category == "auto" else job.category
        with self._lock:
            t0 = time.time()
            person_small = self.pipe.pre_resize(person, allow_upsampling=False)
            problem = body_problem(category, self._people(np.array(person_small)))
            if problem:
                raise problem
            photo_type = job.photo_type
            if photo_type == "auto":
                garment_small = self.pipe.pre_resize(garment, allow_upsampling=False)
                photo_type = "model" if self._people(np.array(garment_small)) else "flat-lay"
            job.timings["checks"] = time.time() - t0

            t1 = time.time()
            self._model_calls = 0
            self._current = job
            try:
                out = self.pipe(
                    person_image=person,
                    garment_image=garment,
                    category=category,
                    garment_photo_type=photo_type,
                    num_timesteps=job.steps,
                    guidance_scale=max(1.0, self.guidance),
                    seed=job.seed,
                    segmentation_free=True,
                )
            finally:
                self._current = None
                self._empty_cache()
            job.step = job.steps
            job.timings["render"] = time.time() - t1
            log.info(
                "job %s done: %s %s, %d steps, checks %.1f s, render %.1f s",
                job.id[:8], category, photo_type, job.steps, job.timings["checks"], job.timings["render"],
            )

        buf = io.BytesIO()
        out.images[0].convert("RGB").save(buf, format="JPEG", quality=92)
        return buf.getvalue()

    # ---- Live sessions (see live.py): the garment once, then one keyframe at a time ----

    def _tensor(self, img):
        from fashn_vton import pipeline as P

        t = P.normalize_uint8_to_neg1_1(P.numpy_to_torch(img).unsqueeze(0))
        # As the pipeline does: repeat(1, 1, 1, 1) also gives a one-channel pose map its batch dimension.
        return t.to(self.pipe.device).repeat(1, 1, 1, 1).to(dtype=self.pipe.inference_dtype)

    def prepare_live(self, garment_bytes: bytes, category: str, photo_type: str) -> object:
        """The garment half of the pipeline (pipeline.py __call__), done once per session."""
        import numpy as np
        import torch
        from fashn_vton import pipeline as P
        from PIL import Image

        try:
            garment = Image.open(io.BytesIO(garment_bytes)).convert("RGB")
        except Exception:
            raise RenderError("image_invalid", "The garment image could not be decoded")
        category = "tops" if category == "auto" else category
        if not self._lock.acquire(timeout=30):
            raise Busy()
        try:
            with torch.inference_mode():
                g = np.array(self.pipe.pre_resize(garment, allow_upsampling=False))
                if photo_type == "auto":
                    photo_type = "model" if self._people(g) else "flat-lay"
                pose = P.get_dummy_dw_keypoints() if photo_type == "flat-lay" else self.pipe.pose_model(g[..., ::-1])
                pose_img = P.draw_pose(pose, g.shape[0], g.shape[1], grayscale=True)
                coverage = P.CATEGORY_TO_BODY_COVERAGE.get(category)
                labels = [P.FASHN_LABELS_TO_IDS[label] for label in P.BODY_COVERAGE_TO_FASHN_LABELS.get(coverage)]
                garment_img = P.create_garment_image(
                    img_np=g,
                    seg_pred=self.pipe.hp_model.predict(g),
                    labels_to_segment_indices=labels,
                    disable_masking=photo_type == "flat-lay",
                )
                return {
                    "category": category,
                    "photo_type": photo_type,
                    "photo": g,  # the product photo, for seed picking's garment score
                    "garment": self._tensor(self.pipe.resize_pad_fn(garment_img)),
                    "garment_pose": self._tensor(self.pipe.resize_pad_fn(pose_img, interpolation=P.cv2.INTER_NEAREST_EXACT)),
                    "label": torch.tensor([self.pipe.CATEGORY_TO_LABEL[category]], device=self.pipe.device),
                }
        finally:
            self._lock.release()

    def prepare_person(self, person_bytes: bytes) -> Dict[str, object]:
        """The person half of the pipeline's inputs: the image as it is (segmentation-free) and its pose."""
        import numpy as np
        from fashn_vton import pipeline as P
        from PIL import Image

        try:
            person = Image.open(io.BytesIO(person_bytes)).convert("RGB")
        except Exception:
            raise RenderError("image_invalid", "The keyframe could not be decoded")
        p = np.array(self.pipe.pre_resize(person, allow_upsampling=False))
        pose_img = P.draw_pose(self.pipe.pose_model(p[..., ::-1]), p.shape[0], p.shape[1], grayscale=True)
        return {
            "ca": self._tensor(self.pipe.resize_pad_fn(p, mem_padding=True)),
            "pose": self._tensor(self.pipe.resize_pad_fn(pose_img, interpolation=P.cv2.INTER_NEAREST_EXACT)),
        }

    def student_image(self, prepared: Dict[str, object], person: Dict[str, object], steps: int, seed: int):
        """A distilled student (distill/): conditional passes only, 1-2 steps, guidance baked in."""
        import torch
        from fashn_vton.utils.tensor import tensor_to_pil

        from student import student_sample

        model = self.pipe.tryon_model
        gen = torch.Generator().manual_seed(seed)  # on the CPU, so a seed gives the same noise anywhere
        c, h, w = model.channels_in, *model.input_shape
        noise = torch.randn((1, c, h, w), generator=gen).to(self.pipe.device, dtype=self.pipe.inference_dtype)
        cond = {
            "ca_images": person["ca"],
            "person_poses": person["pose"],
            "garment_images": prepared["garment"],
            "garment_poses": prepared["garment_pose"],
            "garment_categories": prepared["label"],
        }
        x = student_sample(model, noise, cond, steps=max(1, min(steps, 4)), mu=self.student_mu)
        return tensor_to_pil(x[0].float().clamp(-1, 1), unnormalize=True)

    def _render_image(self, prepared: Dict[str, object], person: Dict[str, object], steps: int, seed: int):
        """One render of a prepared garment on a prepared keyframe (PIL, unpadded). Call with the lock held."""
        import torch

        if self.student is not None:
            image = self.student_image(prepared, person, steps, seed)
        else:
            # One seed for the whole session: consecutive keyframes of the same garment then
            # look alike, which keeps the switch between them small.
            torch.manual_seed(seed)
            self._model_calls = 0
            image = self.pipe._sample(
                ca_images=person["ca"],
                garment_images=prepared["garment"],
                person_poses=person["pose"],
                garment_poses=prepared["garment_pose"],
                garment_categories=prepared["label"],
                num_timesteps=steps,
                guidance_scale=max(1.0, self.guidance),
                skip_cfg_last_n_steps=1,
                use_tqdm=False,
            )[0]
        return self.pipe.resize_pad_fn.unpad(image)

    def render_live(self, prepared: object, person_bytes: bytes, steps: int, seed: int) -> Tuple[bytes, Dict[str, float]]:
        """The person half for one keyframe. Segmentation-free, as the jobs run: the person's human
        parsing would be thrown away (create_clothing_agnostic_image returns the image unchanged),
        so it isn't run. A keyframe never waits behind a job: the GPU being busy is an answer."""
        import torch

        if not self._lock.acquire(timeout=0.05):
            raise Busy()
        try:
            with torch.inference_mode():
                t0 = time.time()
                person = self.prepare_person(person_bytes)
                t1 = time.time()
                out = self._render_image(prepared, person, steps, seed)
                t2 = time.time()
        finally:
            self._lock.release()
        return _jpeg(out), {"prep": t1 - t0, "render": t2 - t1}

    def load_scorer(self) -> bool:
        """Loads seed picking's garment scorer (seedpick.py); False if it can't load."""
        from seedpick import load_scorer

        self._scorer = load_scorer()
        return self._scorer is not None

    def render_live_pick(self, prepared: object, person_bytes: bytes, steps: int, seeds: Sequence[int]) -> Tuple[bytes, Dict[str, float], int]:
        """The first keyframe of a session: rendered once per seed (the keyframe's pose only once),
        and the render whose garment looks most like the product photo wins (seedpick.py)."""
        import numpy as np
        import torch
        from PIL import Image

        from seedpick import best_seed

        if self._scorer is None:
            image, timings = self.render_live(prepared, person_bytes, steps, seeds[0])
            return image, timings, seeds[0]
        if not self._lock.acquire(timeout=0.05):
            raise Busy()
        try:
            with torch.inference_mode():
                t0 = time.time()
                person = self.prepare_person(person_bytes)
                t1 = time.time()
                renders = {seed: self._render_image(prepared, person, steps, seed) for seed in seeds}
                t2 = time.time()
        finally:
            self._lock.release()
        # Scored on the CPU, after the lock: other sessions' keyframes needn't wait for it.
        keyframe = Image.open(io.BytesIO(person_bytes)).convert("RGB")
        scores: Dict[int, Optional[float]] = {}
        for seed, out in renders.items():
            rgb = np.asarray(out.convert("RGB"))
            seen = np.asarray(keyframe.resize((rgb.shape[1], rgb.shape[0]), Image.LANCZOS))
            try:
                scores[seed] = self._scorer(seen, prepared["photo"], rgb)
            except Exception:
                log.exception("garment score failed for seed %d", seed)
                scores[seed] = None
        seed = best_seed(scores, seeds)
        t3 = time.time()
        log.info("live seed %d picked from %s", seed, {k: (None if v is None else round(v, 3)) for k, v in scores.items()})
        return _jpeg(renders[seed]), {"prep": t1 - t0, "render": t2 - t1, "pick": t3 - t2}, seed

    def _empty_cache(self) -> None:
        try:
            import torch

            if self.device == "mps":
                torch.mps.empty_cache()
            elif self.device == "cuda":
                torch.cuda.empty_cache()
        except Exception:
            pass
