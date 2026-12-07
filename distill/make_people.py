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

AGE = ["in their twenties", "in their thirties", "in their forties", "in their fifties", "in their sixties"]
PEOPLE = ["South Asian", "Pakistani", "Indian", "East Asian", "Southeast Asian", "Black", "white", "Middle Eastern", "Latino", "Arab"]
BUILD = ["slim", "average", "stocky", "heavyset", "athletic"]
HAIR = {
    "woman": ["short hair", "long hair", "curly hair", "hair tied back", "wavy hair", "a headscarf", "grey hair", "a bob cut"],
    "man": ["short hair", "curly hair", "a buzz cut", "a beard", "a stubble beard", "grey hair", "long hair", "a moustache"],
}
TOP = {
    "woman": ["plain t-shirt", "kurta", "hoodie", "knit sweater", "button-up shirt", "blouse", "tank top", "sweatshirt", "shalwar kameez", "denim jacket", "cardigan"],
    "man": ["plain t-shirt", "kurta", "hoodie", "knit sweater", "button-up shirt", "polo shirt", "tank top", "sweatshirt", "flannel shirt", "shalwar kameez", "denim jacket"],
}
COLOUR = ["white", "black", "grey", "navy", "olive green", "maroon", "beige", "light blue", "mustard yellow", "striped", "patterned"]
ROOM = ["bedroom", "living room", "home office", "dorm room", "kitchen", "bookshelf behind", "plain wall behind", "curtains behind"]
LIGHT = ["window daylight", "warm lamp light", "overhead light", "bright daylight", "dim evening light", "side light"]
POSE = ["arms relaxed", "arms at their sides", "hands resting in front"]
# Hands and forearms in front of the body, wrists below the shoulders (the snapshot refuses a raised
# hand): the student turned his raised forearm into a grey blob on 7 Dec 2026, and the pairs so far
# have almost no arm in front of the garment.
IN_FRONT = ["chin resting on one hand", "one hand touching their chin", "arms crossed", "one hand on their chest",
            "holding a mug at chest height", "hands clasped at chest height", "one hand at their collar", "elbow up, hand at chin"]
# A raised forearm across the chest with the hand at the face, in long sleeves: what the round 5 student
# still turned into a grey blob on his real frames (8 Dec 2026). people3/people4 drew this pose in only
# ~2 of 48 samples, as the pose sat late in the prompt, so this set puts it right after the person.
HAND_AT_FACE = ["resting their chin on one hand", "one hand at their chin, thinking", "one hand on their cheek",
                "chin on a fist, elbow low", "fingers touching their lips", "rubbing their chin with one hand",
                "forearm across the chest, hand at jaw", "one hand over their mouth, thinking"]
SHORT_SLEEVES = {"plain t-shirt", "tank top", "polo shirt"}
POSE_SETS = {"relaxed": POSE, "in-front": IN_FRONT, "hand-at-face": HAND_AT_FACE}
MAX_TOKENS = 77  # CLIP's limit in both SDXL text encoders: words past it are dropped


def prompt_for(rng: random.Random, poses=POSE) -> str:
    """What the laptop's own camera sees on a video call: the person facing the lens, waist up, no
    laptop or desk in view (an earlier wording drew people seen from across the desk, or in profile,
    which the extension's snapshot refuses), short enough for CLIP's 77 tokens. With HAND_AT_FACE the
    pose comes right after the person (SDXL mostly ignored it late in the prompt) and the top has
    long sleeves (the sleeve on the raised forearm is the hard case)."""
    gender = rng.choice(["woman", "man"])
    build = rng.choice(BUILD)
    person = f"{'an' if build[0] in 'aeiou' else 'a'} {build} {rng.choice(PEOPLE)} {gender} {rng.choice(AGE)}"
    if poses is HAND_AT_FACE:
        pose = rng.choice(poses)
        top = rng.choice([t for t in TOP[gender] if t not in SHORT_SLEEVES])
        return (
            f"webcam video call, front view of {person}, {pose}, with {rng.choice(HAIR[gender])}, "
            f"wearing a long-sleeved {rng.choice(COLOUR)} {top}, looking into the lens, waist-up, "
            f"at home, {rng.choice(ROOM)}, {rng.choice(LIGHT)}, realistic photo, natural skin, webcam quality"
        )
    return (
        f"webcam video call, front view of {person} "
        f"with {rng.choice(HAIR[gender])}, wearing a {rng.choice(COLOUR)} {rng.choice(TOP[gender])}, sitting upright, "
        f"looking into the lens, waist-up, chest in frame, {rng.choice(poses)}, at home, {rng.choice(ROOM)}, "
        f"{rng.choice(LIGHT)}, realistic photo, natural skin, webcam quality"
    )


def longest_prompt(tokenizer, seed: int, tries: int = 2000, poses=POSE) -> int:
    """Token count of the longest of `tries` prompts, so a wording past CLIP's limit fails at once."""
    return max(len(tokenizer(prompt_for(random.Random(seed * 1_000_003 + i), poses)).input_ids) for i in range(tries))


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
    p.add_argument("--poses", choices=sorted(POSE_SETS), default="relaxed", help="in-front: hands and forearms in front of the body; hand-at-face: a raised forearm with the hand at the face, long sleeves")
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
    poses = POSE_SETS[args.poses]
    longest = longest_prompt(pipe.tokenizer, args.seed, poses=poses)
    if longest > MAX_TOKENS:
        sys.exit(f"prompts reach {longest} tokens, over CLIP's {MAX_TOKENS}: shorten the lists in make_people.py")
    print(f"prompts up to {longest} of {MAX_TOKENS} tokens", flush=True)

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
        prompt = prompt_for(rng, poses)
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
