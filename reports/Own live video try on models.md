# Distill now, train streaming try-on later

No model you can download today does what Lucy VTON does, under any licence. Lucy redraws a live 720p webcam feed at about 30 fps wearing a garment from a product photo. Every open video try-on model with weights works offline on a pre-recorded clip, taking from 6.7 seconds to almost six minutes per 64-frame clip on a data-centre GPU, and none is cleanly licensed for a commercial product. The closest published system, LiveVVT (August 2026), streams try-on at 22 fps, but only at 512x384 (4.7 times fewer pixels than Lucy), with about half a second between updates. It has no released weights, and its training data is itself research-only. Owning an Anywear-class system therefore means training one. The most plausible design is a LiveVVT-style 1.3B causal student on Apache-2.0 Wan 2.1 and Self-Forcing, at roughly $1k–$8k of rented compute (my estimate). The binding constraint is not compute but the lack of commercially usable video try-on data, and serving such a model at 720p and 30 fps takes about one B200, or two to four H100s, per concurrent user. For a zero-budget solo founder the best path has two stages. Stage one moves FASHN VTON 1.5 off the M1 Pro (124 s per image) onto a rented CUDA GPU, distills it to one or two steps, and feeds the existing WebGL mirror two to three fresh renders per second. LiveMirror ran this keyframe-plus-warp design at 25 fps on one 16 GB RTX 4080. It would cost roughly $0.09 of GPU per 7.8-minute session, against $9.36 at Decart's list price. Stage two, only once startup credits arrive, trains the streaming model and uses those FASHN renders as its appearance anchor. Stage one will not match Lucy on fast turns, occlusion or freshness, and stage two, on public recipes, lands near 480p with half-second updates. No public benchmark compares any model with Lucy, so "Anywear-level" can only be judged side by side on the founder's own footage.

## No downloadable model streams try-on at Lucy's 720p bar

### What Lucy delivers

The bar is a hosted service whose internals Decart has never published. Its SDK defines `lucy-vton-3.5` and `lucy-vton-3.6` at **1280x720 and 30 fps** for realtime WebRTC sessions ([decart-python](https://github.com/DecartAI/decart-python/blob/main/decart/models.py)). A session takes only the camera feed plus a garment image (at least 512x512 on a plain background) or a text prompt, and the outfit can change mid-session ([Decart docs](https://docs.platform.decart.ai/models/realtime/virtual-try-on)). It costs **$0.02 per second**, or $0.04 in fast mode ([Decart pricing](https://docs.platform.decart.ai/getting-started/pricing)), which comes to $72 per user-hour.

Decart's disclosures are at blog depth only:

| Release | What Decart disclosed |
|---|---|
| LSD v2 (Nov 2025) | Causal autoregressive diffusion with diffusion forcing; "history augmentation" against error build-up; "shortcut distillation" to cut steps; pruning; hand-fused megakernels aiming at **under 40 ms per frame** on Hopper GPUs ([Techzine](https://www.techzine.eu/experts/analytics/136536/how-our-team-optimizes-infrastructure-for-minimal-ai-video-processing-latency)) |
| Lucy 2.5 (Jul 2026) | "Self-anchoring"; a massive synthetic training corpus made by propagating image edits across videos; MXFP8/NVFP4 quantization with sparse attention ([Decart Lucy 2.5](https://decart.ai/publications/lucy-2-5-raising-the-bar-for-live-ai)) |

Lucy delivers less than its spec. A third-party desktop client measured about **17 fps returned** against a nominal 30, plus a 2.7–3.8 s connection handshake ([virtual-tryon-desktop](https://github.com/ribincao/virtual-tryon-desktop)). A reviewer of Lucy 2.6 notes weak spots with fast camera motion, occlusion and small objects ([AlphaSignal](https://alphasignal.ai/news/decart-s-lucy-2-6-stops-ai-video-faces-and-clothes-from-drifting)). Anywear itself tells users to take off thick jackets first ([Anywear](https://anywear.decart.ai/live-virtual-try-on)). Behind the product is a company that has raised more than **$450M** ([TNW](https://thenextweb.com/news/decart-300-million-radical-ventures-world-models)).

### Open video try-on models with weights

Against that bar, the open video try-on field is offline and blocked by licences:

| Model | Base | Weights licence | Published speed | Live input? |
|---|---|---|---|---|
| MagicTryOn 14B | Wan2.1-I2V-14B | CC BY-NC-SA 4.0 | 345 s per 64 frames at 624x832, 51 GB | No |
| MagicTryOn-Turbo | 4-step DMD distillation | CC BY-NC-SA 4.0 | 6.69 s per 64 frames, 21 GB | No (bidirectional clip model) |
| MagicTryOn-1.3B | Wan2.1 1.3B | CC BY-NC 4.0 | not published | No |
| CatV2TON | EasyAnimateV4 DiT | CC BY-NC-ND 4.0 | 209 s per 64 frames | No |
| ViViD | SD + AnimateDiff | no tag (code Apache-2.0) | 204 s per 64 frames | No |
| Eevee | Wan2.1-VACE-14B LoRA | none | not published | No |
| OmniTryOn | Wan2.1-T2V-14B | none | not published | No |
| 3DV-TON | SD + AnimateDiff | MIT, but the pipeline needs SMPL and CatVTON, and its 3D code is unreleased | not published | No |
| LiveVVT (no weights) | Wan2.1-Fun 1.3B student | not released | 22.39 fps at 512x384, ~0.5 s per update | Streams, but not shown on a webcam |

Sources for the table:
- Speeds: all on one NVIDIA H20, from the MagicTryOn paper ([MagicTryOn](https://arxiv.org/html/2505.21325v3)).
- Licences: the model cards for [MagicTryOn](https://huggingface.co/LuckyLiGY/MagicTryOn), [MagicTryOn-1.3B](https://huggingface.co/LuckyLiGY/MagicTryOn-1.3B), [CatV2TON](https://huggingface.co/zhengchong/CatV2TON), [ViViD](https://huggingface.co/alibaba-yuanjing-aigclab/ViViD), [Eevee](https://github.com/AMAP-ML/Eevee), [OmniTryOn](https://github.com/xcltql666/OminTryOn) and [3DV-TON](https://github.com/2y7c3/3DV-TON).
- LiveVVT row: [LiveVVT](https://arxiv.org/html/2608.26714).

Even the fastest of these, Turbo, needs the whole clip up front. It still takes about two seconds of H20 time per second of video (my arithmetic). Its maintainers promised in 2025 that a 4-step version would make real-time use possible, but what shipped is still a clip model ([MagicTryOn #16](https://github.com/vivoCameraResearch/Magic-TryOn/issues/16)). The only open Decart weights, Lucy-Edit-Dev, are non-commercial and take a text prompt, not a garment photo ([HF Lucy-Edit-Dev](https://huggingface.co/decart-ai/Lucy-Edit-Dev)).

### What the benchmarks show

On quality, **MagicTryOn 14B leads the open models**. It scores ViViD VFID-I3D 8.40 against CatV2TON's 13.60, and won 90% of temporal-consistency votes against CatV2TON in a 50-person study ([MagicTryOn](https://arxiv.org/html/2505.21325v3)).

The more useful signal comes from LiveVVT's re-evaluation on long ViViD clips. There the real-time 1.3B student beat the 14B offline model on VFID-I3D (**13.19 vs 16.15**) and nearly matched it on LPIPS (0.099 vs 0.091) ([LiveVVT](https://arxiv.org/html/2608.26714)). This self-reported result is the strongest evidence that streaming need not cost accuracy.

Three caveats cut against every number here:
- Every benchmark uses standing fashion-model footage. None tests a seated, head-to-waist webcam frame, and none includes Lucy.
- Practitioners report results on their own footage well below the showcase ([MagicTryOn #29](https://github.com/vivoCameraResearch/Magic-TryOn/issues/29)), with garment details lost ([ViViD #31](https://github.com/alibaba-yuanjing-aigclab/ViViD/issues/31)).
- Every open model needs per-frame masks, a garment-removed "agnostic" video and DensePose prepared ahead ([MagicTryOn README](https://github.com/vivoCameraResearch/Magic-TryOn)). LiveVVT also needs a frontal A-pose keyframe. It lists self-occlusion, extreme articulation and fast-moving body parts among its failure modes ([LiveVVT](https://arxiv.org/html/2608.26714)), which is exactly where hands live.

### Streaming systems that exist but are out of reach

The systems that do stream are unavailable:
- **LiveVVT**: its Apache-2.0 repo says only that the code is still being prepared ([LiveVVT repo](https://github.com/caoyushe/LiveVVT)). It trained on VITON-HD, DressCode and TikTokDress ([LiveVVT](https://arxiv.org/html/2608.26714)). VITON-HD is CC BY-NC ([VITON-HD](https://github.com/shadow2496/VITON-HD)), DressCode is not released to private companies ([DressCode](https://github.com/aimagelab/dress-code)), and TikTokDress is for research or education only ([SwiftTry](https://github.com/VinAIResearch/SwiftTry)). So even released weights would inherit non-commercial data terms.
- **Vidu S2-Editing** lists clothing replacement in a closed real-time editor ([Vidu S2](https://arxiv.org/html/2609.11638)).
- **Origin Labs' Beehive** is the only startup found running its own live try-on. It is a 16B model at **18 fps with a 2.7 s first frame**, in closed beta ([Origin Labs](https://www.originlabs.im/research/live-video-18-fps-one-gpu/)).

Every hobby live try-on repo found is a client of Decart's API. "Run it ourselves" therefore means building a system, not downloading one.

## The streaming recipe is public, but 720p costs a data-centre GPU per user

### The recipe

How to make video diffusion live is no longer secret. The working recipe has four steps:
1. Take a pretrained video DiT, usually Wan 2.1 1.3B or 14B.
2. Make it causal with a rolling KV cache.
3. Distill it to one to four steps with DMD.
4. Train it on its own rollouts so errors stop piling up (Self-Forcing).

Self-Forcing, with **Apache-2.0 code and weights**, runs Wan2.1-1.3B at **17 fps at 832x480 on one H100**, with 0.69 s to the first chunk ([Self-Forcing](https://arxiv.org/html/2506.08009v2), [GitHub](https://github.com/guandeh17/Self-Forcing)). A later paper lists the same model at 32 fps at 480p on a single unnamed GPU, which looks like a B200 figure ([Ultra Flash](https://arxiv.org/html/2606.09150v2)). The 17 fps H100 number is the conservative baseline.

### What 720p costs

The 720p datapoints show where the per-user cost lands:

| System | Task | Resolution | Speed | Hardware | Release |
|---|---|---|---|---|---|
| Self-Forcing (Jun 2025) | text-to-video, causal | 832x480 | 17 fps | 1x H100 | Apache-2.0 code and weights |
| StreamDiffusionV2 (Nov 2025) | live video-to-video | 832x480 | 42 fps (1.3B) | 4x H100 | Apache-2.0 code |
| SANA-Streaming (May 2026) | live editing by text | 1280x704 | 24 fps end-to-end | 1x RTX 5090 | weights not confirmed |
| JoyAI-Video-Edit (Aug 2026) | live editing, 16B, 2 steps | 720p | ~30 fps | 1x B200 | Apache-2.0 code, weights not confirmed |
| Seaweed APT2 (Jun 2025) | interactive streaming, 8B | 1280x720 | 24 fps | 8x H100 | closed |
| LiveVVT (Aug 2026) | garment try-on | 512x384 | 22.39 fps | not named | code not yet released |

Sources: [Self-Forcing](https://arxiv.org/html/2506.08009v2), [StreamDiffusionV2](https://arxiv.org/html/2511.07399v2), [SANA-Streaming](https://arxiv.org/html/2605.30409v1), [JoyAI-Video-Edit](https://arxiv.org/abs/2608.03974), [APT2](https://arxiv.org/abs/2506.09350), [LiveVVT](https://arxiv.org/html/2608.26714).

The scaling arithmetic is unforgiving. A 1280x720 frame has 2.31 times the pixels of 832x480 and 4.69 times those of 512x384, and attention cost grows faster than pixel count. A Self-Forcing-class 1.3B model would therefore manage **at most about 7 fps at 720p on one H100**, and LiveVVT at most about 5 fps on its unnamed GPU (my estimates).

Reaching 25–30 fps takes about **one B200 per user** after FP8/NVFP4 quantization and kernel fusion, or two to four H100s run in a pipeline, which adds latency. The only consumer-GPU 720p result is SANA-Streaming on one RTX 5090. It relies on a 2B hybrid linear-attention model, has no garment-reference input, and its weights are not confirmed public ([SANA-Streaming](https://arxiv.org/html/2605.30409v1)). No garment-conditioned streaming model has been measured at 720p by anyone except Decart.

### Conditioning on the garment

How to condition on a garment at speed is also known:
- **Encode the garment once** and keep its keys and values as a persistent, always-visible prefix. LiveVVT calls this a "global appearance memory". Vidu makes reference tokens visible to every frame, while each output frame reads only its own source frame ([LiveVVT](https://arxiv.org/html/2608.26714), [Vidu S2](https://arxiv.org/html/2609.11638)).
- **Concatenate the cheap dense inputs** (source frame, mask, pose) on the channel axis, so the token count per chunk stays bounded ([SANA-Streaming](https://arxiv.org/html/2605.30409v1)).
- **Re-anchor during training.** Lucy 2.5's self-anchoring and JoyAI's "Source-Anchored DMD" both do this to stop identity and garment drift.

The traps are concrete. A naive rolling KV cache produced severe artefacts until training removed the dependence on the first latent, and recomputing the cache instead cut speed to 4.6 fps ([Self-Forcing](https://arxiv.org/html/2506.08009v2)). No paper measures how much fps a garment reference costs.

### Latency is the gap that hides behind fps

Open chunked systems take 0.37–0.7 s to the first output and update in chunks. LiveVVT needs 1.56 s to its first chunk, then about 0.5 s per update ([LiveVVT](https://arxiv.org/html/2608.26714)). Decart claims under 40 ms per frame. WebRTC adds 200–500 ms glass-to-glass on top of either ([AWS streaming lens](https://docs.aws.amazon.com/wellarchitected/latest/streaming-media-lens/smperf06-bp02.md)). An own chunked model would visibly lag Lucy when an arm moves.

No published fps exists for any of these models on Apple Silicon, so the MacBook stays a development machine.

## A distilled FASHN keyframe mirror fits a zero budget

### The LiveMirror design

The only live try-on reproduced on consumer hardware is LiveMirror (November 2026). It runs on one RTX 4080 16 GB:
- A CatVTON model with an LCM-LoRA makes a 384x512 try-on keyframe every **370–490 ms** in a background thread.
- CPU optical flow (OpenCV DIS) warps the latest keyframe onto each camera frame.
- New keyframes fade in over six frames, with a fixed seed per person.
- The display holds **25 fps at 720p** from a real webcam ([LiveMirror](https://arxiv.org/html/2611.30461v1)).

Flicker inside the garment is 2.1 grey levels on warped frames and 8.4 at keyframe switches, and the authors name the keyframe switch as the main remaining artefact. This is the same idea as this project's WebGL mirror, with one difference: the keyframe arrives twice a second instead of once every two minutes.

### FASHN as the keyframe model

Run as-is in that loop, FASHN VTON 1.5 fails. LiveMirror measured it at **4.7 fps display, 2.5 s image age, and roughly three times the flicker** (13.7 warp, 24.0 switch). Yet FASHN is the right model to fix:
- **Quality**: LiveMirror rates it the strongest open model it could run on a 16 GB card, with self-paired LPIPS of 0.116 against CatVTON's 0.130.
- **Licence**: code and weights are Apache-2.0 ([FASHN GitHub](https://github.com/fashn-AI/fashn-vton-1.5)), while CatVTON, the model inside LiveMirror, is CC BY-NC-SA ([HF CatVTON](https://huggingface.co/zhengchong/CatVTON)).

Distillation is the fix, and the evidence for it is good:
- **DirectTryOn** (May 2026) distilled an SD3-Medium MMDiT try-on teacher to **one step**: 0.48 s at 768x1024, with unpaired VITON-HD FID 8.59, beating 30-step Leffa and CatVTON in the same protocol ([DirectTryOn](https://arxiv.org/abs/2605.12939)). Its distillation stage took about nine hours ([DirectTryOn PDF](https://arxiv.org/pdf/2605.12939)).
- **FASHN** is also an MMDiT. It works in pixel space, so it has no VAE decode, and it needs no mask at inference ([FASHN research](https://fashn.ai/research/vton-1-5)). Applying the recipe to it is our own unproven work.
- **Expected speed**: FASHN's measured 1.82 s for 8 steps on the 4080 is about 0.23 s per step, so a one- or two-step FASHN would plausibly make a 576x864 keyframe in **0.3–0.5 s** (estimate). That is the 2–3 keyframes per second LiveMirror needs.
- **General-purpose editors** are a weaker bet. FLUX.2 klein 4B (Apache-2.0) edits in under half a second on a GB200 but has no try-on benchmark ([BFL](https://bfl.ai/blog/flux2-klein-towards-interactive-visual-intelligence)). The author of one Qwen-Image-Edit try-on LoRA reports that the 4- and 8-step Lightning LoRAs performed poorly with it ([FoxBaze LoRA, mirror](https://huggingface-proxy.pages.dev/FoxBaze/Try_On_Qwen_Edit_Lora_Alpha/blob/main/README.md?code=true)).

### Why the Mac is out, and what a GPU costs

The M1 Pro cannot do any of this live. The 124 s render is 15 steps with guidance on the first ten, which is about 25 network passes at **5 s each**. The 4080 takes 0.23 s per step, about 20 times faster per step (my arithmetic). Even a one-step model would take seconds per frame on the Mac.

A rented RTX 4090 costs $0.34/h on RunPod's community cloud ([RunPod](https://www.runpod.io/pricing)). At 50% utilisation that is **$0.011 per user-minute**, or about $0.09 for a 7.8-minute session, the average Anywear session length ([Anywear one-pager](https://anywear.decart.ai/one-pager)). Keeping one warm all month costs about $245 (estimate).

### What this design would and would not match

The browser already does the warping, so the server only answers two or three image requests per second. That is a much simpler service than a WebRTC video stream (my inference).

The design also opens one place to beat Lucy outright. The face and hands could come straight from the camera, with only the garment region taken from the render, so identity cannot drift. Decart has spent several releases fighting that drift: its Lucy 2 post claims streams that run for hours without identity collapsing ([Decart Lucy 2](https://decart.ai/publications/lucy-2-introducing-sota-video-generation-in-realtime)). This is a design inference, not a measured result, and it means hands crossing the garment need careful segmentation.

The limits are equally plain:
- **Freshness**: the image is about half a second old.
- **Pops**: keyframe switches stay visible.
- **Big motion**: LiveMirror tested only small rotations on synthetic video, so warps on large turns are untested.
- **Detail**: garment detail is capped at FASHN's 576x864 output.
- **Licences**: FASHN's optional human parser falls under NVIDIA's SegFormer licence ([fashn-human-parser](https://github.com/fashn-AI/fashn-human-parser), [SegFormer LICENSE](https://raw.githubusercontent.com/NVlabs/SegFormer/master/LICENSE)), so leave it off or replace it. The distillation inputs must also be clean, which leads to the real wall.

## Data licences, not GPU hours, block an own streaming model

### Training data

The datasets nearly every video try-on paper trains on are closed to a commercial product:
- **VITON-HD** is CC BY-NC 4.0 and research-only ([VITON-HD](https://github.com/shadow2496/VITON-HD)).
- **DressCode** is not released to private companies ([DressCode](https://github.com/aimagelab/dress-code)).
- **TikTokDress** is for research or education only ([SwiftTry](https://github.com/VinAIResearch/SwiftTry)).

The only sizeable video set tagged for commercial use is **ViViD**: 9,700 garment-video pairs, 32.1 GB, carrying an Apache-2.0 metadata tag ([HF dataset](https://huggingface.co/datasets/alibaba-yuanjing-aigclab/ViViD)). That tag is the only evidence of its licence; there is no separate statement on the rights to its source videos. The 2026 sets, such as TripVVT-10K (10,031 triplets at 720x1280), state no licence ([TripVVT](https://arxiv.org/html/2604.27958v1)).

TripVVT does show how to make data:
1. Crawl videos.
2. Swap the garment on the first frame with an image editor.
3. Re-animate the edited frame with Wan-Animate, so the untouched original becomes the ground truth.

TripVVT used Gemini and Nano Banana for the edit. FASHN 1.5 could do that step under Apache-2.0, and Wan2.2-Animate is open ([Wan2.2](https://github.com/Wan-Video/Wan2.2)). A commercially clean synthetic set is therefore plausible but unproven. The rights to the source videos remain a legal question, not a compute one. Lucy 2.5's large synthetic corpus, built by propagating image edits across videos, suggests Decart solved its data problem the same way.

### Base models

The base models are clean if chosen carefully:

| Status | Base models |
|---|---|
| Commercially usable | Wan2.2 is Apache-2.0 ([Wan2.2-TI2V-5B](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B)); the Wan2.1-Fun-V1.1-1.3B-Control checkpoint that LiveVVT starts from is Apache-2.0 ([HF](https://huggingface.co/alibaba-pai/Wan2.1-Fun-V1.1-1.3B-Control)); Self-Forcing and the StreamDiffusionV2 code are Apache-2.0 ([StreamDiffusionV2 repo](https://github.com/chenfengxu714/StreamDiffusionV2)) |
| Non-commercial | CausVid, LongLive weights, MagicTryOn and Lucy-Edit-Dev |
| Restricted | LTX-2 is free only below $10M annual revenue ([LTX licence](https://ltx.io/model/license)); HunyuanVideo excludes the EU, UK and South Korea ([HunyuanVideo Notice](https://huggingface.co/tencent/HunyuanVideo/blob/main/Notice)) |

### Compute

Compute, by contrast, is affordable with credits:

| Training run | GPU-hours | Rented cost |
|---|---|---|
| LiveMirror-style image fine-tune | 3.2 h on one RTX 4080 ([LiveMirror](https://arxiv.org/html/2611.30461v1)) | about $1 |
| One- to two-step FASHN distillation | 9–72 H100-hours (estimate from DirectTryOn's ~9 h on 1–8 GPUs) | about $24–$194 per attempt |
| Self-Forcing DMD of Wan 1.3B | 128 H100-hours or less ([Self-Forcing](https://github.com/guandeh17/Self-Forcing)) | about $344 community, $562 secure |
| LiveVVT-style 1.3B student with 14B teacher | about 400–1,250 A100-hours (estimate; the paper gives no hours) | $560–$1,740, or **$1.1k–$8k** with failed runs |
| Wan 14B DMD distillation | 1,024 H100-hours ([NVIDIA FastGen](https://developer.nvidia.com/blog/accelerating-diffusion-models-with-an-open-plug-and-play-offering)) | about $2,755 |

Prices are RunPod's December 2026 rates: $2.69/h for an H100 and $1.39/h for an A100 in the community cloud ([RunPod](https://www.runpod.io/pricing)).

### Free programs

Free compute can cover training but not serving:
- **Startup credits**: Google for Startups advertises up to $350k on its AI tier, and AWS Activate's Founders tier gives $1k (secondary figures, [grant index](https://thegrantindex.com/guides/free-gpu-credits-for-startups/)).
- **Google TPU Research Cloud**: free TPUs, but you must publish the research ([TRC](https://sites.research.google/trc/about/)), and the Wan stack is written for CUDA.
- **ZeroGPU**: Gradio-only, with a 60 s default call limit and 40 minutes a day on PRO ([ZeroGPU](https://huggingface.co/docs/hub/spaces-zerogpu)).
- **Colab**: bans media serving ([Colab FAQ](https://research.google.com/colaboratory/faq.html)).

### The scale of effort

LiveVVT was the work of seven authors from four institutions with eight A100s. That is the honest scale of stage two, before the extra work of reaching 720p.

## Self-hosting undercuts Decart only while the GPU stays busy

### Cost per session

Per minute of use, owning is far cheaper than Decart's list price:

| Setup | GPU cost per user-minute (50% utilisation) | Per 7.8-minute session | Warm GPU per month |
|---|---|---|---|
| Decart Lucy VTON, list price | $1.20 | $9.36 | none (billed per second) |
| Keyframe mirror, 1x RTX 4090 at $0.34/h | $0.011 | $0.09 | about $245 |
| Streaming at about 480p, 1x H100 at $2.69/h | $0.090 | $0.70 | about $1,940 |
| Streaming at 720p, 1x B200 at $8.99/h (secure) | $0.30 | $2.34 | about $6,470 |
| Streaming at 720p, 4x H100 at $4.39/h (secure) | $0.59 | $4.57 | about $12,640 |

The arithmetic is $/h ÷ 60 × GPUs ÷ utilisation, at prices from [RunPod](https://www.runpod.io/pricing). Decart's figures are from [Decart pricing](https://docs.platform.decart.ai/getting-started/pricing). Warm cost is 720 hours a month.

### The fixed-cost catch

Serverless cold starts of seconds to tens of seconds rule out a "press and see it" experience, so at least one GPU has to stay warm. Decart bills only for active seconds.

That warm GPU flips the comparison at low volume. A 720p streaming service on one B200 must serve about 690 sessions a month just to match what those sessions would cost on Decart. A 480p service on one H100 needs about 210, and the keyframe mirror needs about 26 (my arithmetic). For a product with a handful of users, only the keyframe mirror is cheaper in cash than the API the founder refuses to use.

There is one more trade-off. Lucy's whole computation sits in the cloud, which is why Anywear runs on weak laptops. The keyframe mirror keeps segmentation, pose and warping in the browser, so it is lighter on the server and heavier on the client.

### The three paths side by side

| | Path A: distilled FASHN keyframe mirror | Path B: own streaming model, LiveVVT-style | Path C: today's open video try-on weights |
|---|---|---|---|
| What the user sees | Live camera; render refreshed 2–3 times a second, warped in between | Fully redrawn video; ~22 fps at 512x384 in the paper | An offline clip after seconds to minutes |
| Gap to Lucy | Pops, ~0.5 s staleness, breaks on large turns; identity stays exact | 4.7x fewer pixels, ~0.5 s updates; closest in feel | Not live at all |
| Build cost | ~$25–$200 of compute plus engineering | ~$1.1k–$8k of compute, a clean dataset, months of research | ~$0 |
| Licence | Clean (Apache-2.0), if the distillation inputs are clean | Clean, if the base is Apache and the data is own | Non-commercial or unlicensed |
| GPU per live user | One RTX 4090 class | One B200 or 2–4 H100s at 720p | Not applicable |

### The order of work

**Measure first.** No public benchmark exists, so build a side-by-side on the founder's own raw webcam recordings against screen captures of Anywear, which is free in beta. Judge garment fidelity, face, hands and lag frame by frame.

**Confirm the GPU numbers.** Rent a 4090 for an hour and confirm FASHN's speed per step there.

**Build stage one.** Distill FASHN to one or two steps, then connect the keyframe loop to the mirror with fixed seeds and cross-fades.

**Fund stage two.** Apply for startup credits, and start stage two only if they arrive. In the meantime, watch three releases that would change the plan:
- LiveVVT's code, for the training pipeline, even though its weights would be non-commercial.
- SANA-Streaming's weights, which would make a consumer GPU per user plausible.
- JoyAI-Video-Edit's weights, which would make a strong 720p editing base available.

## Conclusion

Every serious system converges on the same structure: an image try-on anchor plus a cheap propagator. LiveVVT builds its appearance memory from a frontal try-on keyframe. "Once Is Enough" injects the garment once, through image try-on on the first frame, then propagates it ([OIE](https://arxiv.org/abs/2510.07654)). Lucy 2.5 re-anchors on a snapshot of its own output. The founder's FASHN render plus WebGL mirror is therefore not a dead end. It is the anchor half of the eventual system with a crude propagator. A distilled FASHN keeps its value when the warp is later replaced by a learned streaming model, because that model needs exactly such a keyframe as its anchor. Stage one is the first half of stage two, not a detour from it.

Decart's lead is not a secret model idea. The recipe is in public papers. The lead is in the serving stack (megakernels, NVFP4, Trainium) and in a large licensed synthetic dataset, and both are capital-intensive. A solo founder can realistically beat Lucy on cost per session (about a hundredfold, at full utilisation), on identity fidelity (real pixels instead of redrawn ones) and on ownership. The founder cannot beat Lucy on motion realism at 720p and 30 fps without becoming a funded video-model company. Origin Labs, with a 16B model, still sits at 18 fps. Insisting on owning the system is achievable; insisting on owning it *and* matching Lucy's motion handling this year is not. The decision worth making now is which of those two the product needs first.
