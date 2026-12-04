"""Webcam-style people for teacher pairs: the faces ViViD lacks (its videos cut people off at the
mouth or eyes), seen the way Live AI sees them: a laptop camera, someone at a desk at home, facing it.

Generated with SDXL base 1.0 and the SDXL-Lightning 4-step UNet (both CreativeML OpenRAIL++-M, which
allows commercial use of what they make) and the fp16-safe SDXL VAE (MIT). No photos of real people.

    python distill/make_people.py --out data/people/webcam --count 800 [--shard 0/2]

Writes NNNNNN.jpg (16:9, like a webcam frame) and prompts-kofn.jsonl. make_pairs.py crops these the way
the extension's snapshot does (framing.snapshot_box) and drops the ones it would refuse.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time

BASE = "stabilityai/stable-diffusion-xl-base-1.0"
LIGHTNING = ("ByteDance/SDXL-Lightning", "sdxl_lightning_4step_unet.safetensors")
VAE = "madebyollin/sdxl-vae-fp16-fix"

GENDER = ["woman", "man"]
AGE = ["in their early twenties", "in their late twenties", "in their thirties", "in their forties", "in their fifties", "in their sixties"]
PEOPLE = ["South Asian", "Pakistani", "Indian", "East Asian", "Southeast Asian", "Black", "white", "Middle Eastern", "Latino", "Arab"]
BUILD = ["slim", "average build", "broad-shouldered", "heavyset", "athletic"]
HAIR = ["short hair", "long hair", "curly hair", "hair tied back", "a buzz cut", "wavy shoulder-length hair", "a headscarf", "a beard and short hair", "grey hair"]
TOP = ["plain t-shirt", "kurta", "hoodie", "knit sweater", "button-up shirt", "blouse", "polo shirt", "tank top", "sweatshirt", "flannel shirt", "shalwar kameez", "denim jacket over a t-shirt"]
COLOUR = ["white", "black", "grey", "navy", "olive green", "maroon", "beige", "light blue", "mustard yellow", "striped", "patterned"]
ROOM = ["a bedroom", "a living room", "a home office", "a small dorm room", "a kitchen", "a room with a bookshelf behind", "a plain wall behind", "a room with curtains behind"]
LIGHT = ["soft daylight from a window", "warm lamp light in the evening", "overhead room light", "bright daylight", "dim evening light", "light from the side"]
POSE = ["arms resting at their sides", "hands resting on the desk", "arms relaxed", "shoulders square to the camera"]


def prompt_for(rng: random.Random) -> str:
    return (
        f"webcam photo from a laptop camera of a {rng.choice(BUILD)} {rng.choice(PEOPLE)} {rng.choice(GENDER)} {rng.choice(AGE)} "
        f"with {rng.choice(HAIR)}, wearing a {rng.choice(COLOUR)} {rng.choice(TOP)}, sitting at a desk in {rng.choice(ROOM)}, "
        f"{rng.choice(LIGHT)}, facing the camera, looking at the screen, head, shoulders and chest in view, {rng.choice(POSE)}, "
        "natural skin, realistic, slightly soft webcam image"
    )


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", required=True)
    p.add_argument("--count", type=int, default=800)
    p.add_argument("--shard", default="0/1", help="k/n: this process makes images with index %% n == k")
    p.add_argument("--seed", type=int, default=11)
    p.add_argument("--width", type=int, default=1344)
    p.add_argument("--height", type=int, default=768)
    p.add_argument("--device", default="cuda")
    p.add_argument("--deadline", type=float, default=0, help="stop after this Unix time (0 = no limit)")
    args = p.parse_args()

    import torch
    from diffusers import AutoencoderKL, EulerDiscreteScheduler, StableDiffusionXLPipeline, UNet2DConditionModel
    from huggingface_hub import hf_hub_download
    from safetensors.torch import load_file

    k, n = (int(x) for x in args.shard.split("/"))
    os.makedirs(args.out, exist_ok=True)
    dtype = torch.float16
    unet = UNet2DConditionModel.from_config(UNet2DConditionModel.load_config(BASE, subfolder="unet")).to(args.device, dtype)
    unet.load_state_dict(load_file(hf_hub_download(*LIGHTNING), device=args.device))
    vae = AutoencoderKL.from_pretrained(VAE, torch_dtype=dtype)
    pipe = StableDiffusionXLPipeline.from_pretrained(BASE, unet=unet, vae=vae, torch_dtype=dtype, variant="fp16").to(args.device)
    # SDXL-Lightning's own settings: trailing timesteps, no classifier-free guidance.
    pipe.scheduler = EulerDiscreteScheduler.from_config(pipe.scheduler.config, timestep_spacing="trailing")
    pipe.set_progress_bar_config(disable=True)

    log = open(os.path.join(args.out, f"prompts-{k}of{n}.jsonl"), "a")
    made, t0 = 0, time.time()
    for i in range(args.count):
        if i % n != k:
            continue
        path = os.path.join(args.out, f"{i:06d}.jpg")
        if os.path.exists(path):
            continue
        if args.deadline and time.time() > args.deadline:
            print("deadline reached", flush=True)
            break
        rng = random.Random(args.seed * 1_000_003 + i)
        prompt = prompt_for(rng)
        g = torch.Generator(args.device).manual_seed(args.seed * 7919 + i)
        image = pipe(prompt, num_inference_steps=4, guidance_scale=0.0, width=args.width, height=args.height, generator=g).images[0]
        image.save(path + ".part.jpg", quality=92)
        os.replace(path + ".part.jpg", path)
        log.write(json.dumps({"i": i, "prompt": prompt}) + "\n")
        log.flush()
        made += 1
        if made % 25 == 0 or made <= 2:
            print(f"{made} people, {(time.time() - t0) / made:.1f} s each", flush=True)
    print(f"done: {made} people", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
