# Building, fine-tuning and serving an own real-time video try-on model: datasets, base models, compute and cost (as of 4 Dec 2026)

Reference point used throughout: Decart's live try-on (Lucy VTON 3.6 / 3.5, the model behind Anywear) costs $0.02 per second of active realtime generation at 720p, which is $1.20 per user-minute, and $0.04/s ($2.40/min) in "fast" mode. Rechecked 4 Dec 2026 on [Decart pricing](https://docs.platform.decart.ai/getting-started/pricing). The page has no date stamp. New accounts get free credits of an unstated amount ($1 = 100 credits). It has no subscription or minimum, and custom volume pricing is available via contact@decart.ai.

Labels: "EST" marks my own estimates, with the arithmetic shown. "Secondary" marks aggregator or blog sources rather than the primary page. All prices are USD.

## 1. Datasets for video and image try-on: size, licence, how to obtain

### Takeaway
The only sizeable video try-on dataset that is tagged for commercial use is **ViViD** (9,700 garment-video pairs, Apache-2.0 tag on Hugging Face, 32.1 GB). The image datasets most papers also train on, **VITON-HD** (CC BY-NC 4.0, "research purposes only") and **DressCode** (not released to private companies), are off-limits for a commercial model. The 2026 datasets (TripVVT-10K, VVT-Interact, OmniTryOn) are public but state no dataset licence, so a solo founder should treat them as non-commercial until the authors say otherwise.

### Cited Findings
**Video datasets**
- **ViViD (2024, Alibaba):**
  - 9,700 paired garments and high-resolution videos, given as 832x624 in the paper and 624x832 in later tables. — [ViViD paper](https://arxiv.org/abs/2405.11794); [TripVVT Table 1](https://arxiv.org/html/2604.27958v1)
  - The Hugging Face dataset card metadata says `license: apache-2.0`. The download is one `ViViD.zip` of 32.1 GB, obtained by cloning with git LFS from `huggingface.co/alibaba-yuanjing-aigclab/ViViD`. — [HF dataset](https://huggingface.co/datasets/alibaba-yuanjing-aigclab/ViViD); [GitHub](https://github.com/alibaba-yuanjing-aigclab/ViViD)
  - Caveat: this rests on the metadata tag alone. No separate LICENSE text or note on source-video rights was found.
  - MagicTryOn used 7,759 ViViD training videos. — [MagicTryOn](https://arxiv.org/html/2505.21325); [iTryOn](https://arxiv.org/html/2605.21431)
  - CatV2TON used a "ViViD-S" subset: 6,064 videos and 513,896 frontal frames. — [CatV2TON](https://arxiv.org/html/2501.11325v1)
- **VVT (2019):**
  - 791 paired person videos and clothing images at 192x256. — [TripVVT Table 1](https://arxiv.org/html/2604.27958v1); [CatV2TON](https://arxiv.org/html/2501.11325v1)
  - Too low-resolution for modern training. One paper says it chose "not to use it for training" because of the low resolution. — [3DV-TON](https://arxiv.org/pdf/2504.17414)
  - Licence: not found (see Gaps).
- **TripVVT-10K (April 2026):**
  - 10,031 triplets of (original video, garment, try-on video) at 720x1280, each clip subsampled to 121 frames.
  - Built from about 20K crawled in-the-wild videos with Gemini-2.5-Flash, SAM2, Nano Banana, ViTPose, SegFormer and Wan-Animate, then a Gemini check and manual review.
  - The authors say the dataset and benchmark are publicly released via https://shaodingbao.github.io/TripVVT/. No dataset licence is stated.
  - Source: [TripVVT](https://arxiv.org/html/2604.27958v1)
- **VVT-Interact (iTryOn, May 2026):** 5,160 training and 132 test videos. Dataset licence not stated. The paper itself is CC BY 4.0. — [iTryOn](https://arxiv.org/html/2605.21431)
- **OmniTryOn / TryAny-Bench (2026):** a paired video dataset plus an evaluation protocol. Code, model and data are said to be public on GitHub. Licence not given in the results. — [OmniTryOn](https://arxiv.org/html/2606.08514)
- **Eevee (Nov 2025, CVPR 2026 Findings):** a close-up, high-resolution video try-on benchmark. Dataset licence not found. — [Eevee](https://arxiv.org/html/2511.18957)
- **LiveVVT's training mix:** ViViD, "ViT-HD" and TikTokDress, giving 23,258 paired video samples after filtering. It also used VITON-HD and DressCode, giving 60,039 image pairs. — [LiveVVT](https://arxiv.org/html/2608.26714)
- **DreamVVT (in-house scale; authors' affiliation not checked):** a curated set of 69,643 human-centric videos and more than 1 million multi-view image pairs (1.01M after cleaning), mixed with VITON-HD, DressCode and ViViD. This is in-house data and not released. — [DreamVVT](https://arxiv.org/html/2508.02807v1)

**Image datasets**
- **VITON-HD:**
  - 11,647 training and 2,032 test pairs at 1024x768, downloaded from Google Drive (link updated 27 Apr 2025).
  - The README says the dataset was collected "for research purposes only" and that "All material is made available under Creative Commons BY-NC 4.0".
  - Source: [VITON-HD GitHub](https://github.com/shadow2496/VITON-HD)
- **DressCode:**
  - 53,792 garments, 107,584 images and more than 50k pairs at 1024x768, covering upper body, lower body and dresses.
  - Obtained through a request form that needs an institutional email (no gmail.com) and a hand-signed release agreement. Requests are checked manually each week.
  - The page says the dataset "will not be released to private companies".
  - Source: [DressCode GitHub](https://github.com/aimagelab/dress-code)
- **OpenVTON-Bench (2026, image):** licence inconsistent across versions. One says research-only with no commercial use, a later one says CC BY-NC 4.0. — [OpenVTON-Bench v3](https://arxiv.org/html/2601.22725v3)
- **FIT (2026, image):** CC BY-NC-ND 4.0. — [FIT](https://arxiv.org/html/2604.08526v1)
- **IndoFashion and Atlas (used by LiveMirror):** IndoFashion has 106k images in total. LiveMirror built 23,646 IndoFashion pairs and 1,221 Atlas pairs from on-model e-commerce photos, using self-supervised pair construction. It gave no explicit licence and noted re-fetched originals are retailer imagery. — [LiveMirror](https://arxiv.org/html/2611.30461v1)

### Inferences
- **Commercially clean data today:** ViViD (if the Apache-2.0 tag holds), plus whatever the founder builds. TripVVT shows the 2026 recipe for building it: crawl videos, swap the garment on the first frame with an image editor, then re-animate with a video model so the unedited source becomes ground truth.
  - That recipe depends on commercial APIs (Gemini, Nano Banana) and Wan-Animate, so it has its own per-call cost and terms. I found no published dollar cost for building TripVVT.
- **A model trained on VITON-HD or DressCode cannot be sold** under their stated terms. Nearly every published video try-on model (MagicTryOn, CatV2TON, LiveVVT) mixes them in, so their weights inherit that problem even where code is open.
- **LiveMirror's self-supervised pairs from on-model shop photos** show a cheap way to build image pairs without licensed datasets. Rights to retailer photos still apply, which is a legal question, not a compute one.

### Gaps
- VVT's licence and current download location: the FW-GAN project page was not reached.
- The DressCode LICENCE file's exact wording was not opened. The "private companies" exclusion comes from the README.
- No licence text found for TripVVT-10K, VVT-Interact, OmniTryOn or Eevee data.
- No primary statement found on the rights of the source videos inside ViViD.

## 2. Base video models suitable for fine-tuning into a fast try-on model

### Takeaway
**Wan 2.1 / 2.2** (Apache-2.0) is the de facto base. Every relevant real-time or try-on system found builds on it: Self-Forcing, CausVid, Krea Realtime, StreamDiffusionV2, LiveVVT and MagicTryOn. The practical route is a **1.3B causal student** distilled from a **14B try-on teacher**, which is what LiveVVT did (22.39 FPS at 512x384).
- LTX-2 is free for commercial use only below $10M annual revenue.
- HunyuanVideo's licence excludes the EU, UK and South Korea.
- Published fine-tuning compute for try-on is small (8 GPUs). The 14B distillation runs are the expensive part (about 1,000 H100-hours).

### Cited Findings
**Licences and sizes**
- **Wan2.2-TI2V-5B:**
  - About 5B dense, Apache-2.0, 720p at 24 fps (1280x704).
  - Runs on a 24 GB GPU such as the RTX 4090 with offloading.
  - A 5 s 720p clip takes "under 9 minutes on a single consumer-grade GPU" without optimisation.
  - Wan2.2 A14B is two roughly 14B experts, 27B in total.
  - Source: [Wan2.2-TI2V-5B card](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B)
- **Wan family licence (secondary):** described as "Apache 2.0, no territory list, no revenue cap". — [creativeainews roundup (secondary)](https://www.creativeainews.com/articles/best-open-source-ai-video-models-2026/)
- **Self-Forcing:**
  - Apache-2.0, built on Wan2.1-T2V-1.3B and the CausVid codebase. Needs an Nvidia GPU with 24 GB or more (RTX 4090, A100 and H100 tested). — [Self-Forcing GitHub](https://github.com/guandeh17/Self-Forcing)
  - Reports real-time streaming at about 17 FPS with sub-second latency on one H100. — [Self-Forcing paper](https://arxiv.org/abs/2506.08009)
  - Default output is 480x832 at 16 FPS. — [NVIDIA FlashDreams docs](https://nvidia.github.io/flashdreams/main/models/self_forcing.html)
- **LTX-2:**
  - LTX community licence: commercial use allowed under $10M annual company revenue, with all affiliates counted together. A paid licence is needed above that, or when reselling or building a competing product. — [LTX licence](https://ltx.io/model/license); [LTX help](https://help.ltx.io/hc/en-us/articles/37290270398610-Who-owns-the-content-I-create-with-LTX)
- **HunyuanVideo / 1.5:**
  - The licence "Territory" excludes the EU, UK and South Korea. A separate licence is needed above 100M monthly active users.
  - Source: search summary of the [HunyuanVideo Notice](https://huggingface.co/tencent/HunyuanVideo/blob/main/Notice) and [DeepWiki licence page](https://deepwiki.com/Tencent/HunyuanVideo/5-license-and-legal). I did not open the primary LICENSE text.
- **Krea Realtime 14B:**
  - Distilled from Wan 2.1 14B T2V with Self-Forcing: timestep distillation (about 30 to 4 steps) plus DMD. Runs at 11 fps with 4 steps on one B200. — [Krea blog](https://www.krea.ai/blog/krea-realtime-14b)
  - Licence conflicting: CGWORLD says code is CC BY-NC-SA 4.0 and weights are Apache-2.0. — [CGWORLD](https://cgworld.jp/flashnews/01-202511-Krea-Realtime-14B.html); [HF repo](https://huggingface.co/krea/krea-realtime-video)
- **StreamDiffusionV2 (MLSys 2026):**
  - Training-free serving system for Wan-based causal models. Reaches 64.52 FPS with the 1.3B model and 58.28 FPS with the 14B model on **four** H100s (1-step). At more denoising steps: 61.58 and 31.62 FPS. First frame within 0.5 s.
  - Project page is CC BY-SA 4.0. The code licence was not stated on that page.
  - Source: [StreamDiffusionV2](https://streamdiffusionv2.github.io); [paper](https://arxiv.org/html/2511.07399v2)
- **LongLive-2.0 (NVIDIA):** a 5B model at 45.7 FPS inference, with NVFP4 on Blackwell, 2.15x training speed-up and 1.84x inference speed-up. — [NVIDIA research](https://research.nvidia.com/labs/eai/publication/longlive-2.0/)

**Try-on models and their bases**
- **LiveVVT (Aug 2026, Tsinghua and others):**
  - Student is Wan2.1-Fun-V1.1-1.3B-Control, teacher is Wan2.1-Fun-V1.1-14B-Control, at 512x384.
  - First chunk in 1.56 s, then 22.39 FPS sustained and about 0.5 s per update. Claims 26.35x lower latency and 11.37x higher throughput than MagicTryOn.
  - Single-image try-on in 0.31 s.
  - Paper CC BY-NC-ND 4.0. No code or weights release mentioned.
  - Source: [LiveVVT](https://arxiv.org/html/2608.26714)
- **MagicTryOn:**
  - Built on Wan2.1-Fun-Control (14B cited). On one H20: 345 s for 64 frames at 624x832 with 20 steps; the 4-step "Turbo" takes 6.69 s and 21.32 GB.
  - Licence not stated in the paper.
  - Source: [MagicTryOn](https://arxiv.org/html/2505.21325)
- **CatV2TON:** DiT initialised from EasyAnimateV4 with an 89.90M-parameter pose encoder. Code at github.com/Zheng-Chong/CatV2TON. — [CatV2TON](https://arxiv.org/html/2501.11325v1)
  - My earlier repo note records the CatVTON/CatV2TON repo as CC BY-NC-SA (non-commercial). — local file `docs/research/alternatives-research.md`
- **DreamVVT:**
  - Image stage on Seedream. Video stage is a LoRA (rank 256) on an unnamed pretrained image-to-video model. Inference uses 50 Euler steps, so it is offline only.
  - Source: [DreamVVT](https://arxiv.org/html/2508.02807v1)

**Fine-tuning and distillation compute reported in papers**

| Work | What was trained | Hardware and duration as reported | GPU-hours |
|---|---|---|---|
| [Self-Forcing](https://github.com/guandeh17/Self-Forcing) | DMD distillation of Wan2.1-1.3B. Data-free (text prompts only), starting from an ODE-initialised checkpoint | 600 iterations in under 2 h on 64 H100s. README says "under 16 hours on 8 H100" should work with gradient accumulation (untested) | 128 H100-hours or less (my arithmetic) |
| [CausVid](https://arxiv.org/html/2412.07772v4) | Bidirectional to causal 4-step distillation | Third party puts it at 1.354 GPU-days. — [GPD Table 2 (secondary)](https://arxiv.org/pdf/2602.01814) | about 32 GPU-hours, if the figure is right |
| [NVIDIA FastGen blog](https://developer.nvidia.com/blog/accelerating-diffusion-models-with-an-open-plug-and-play-offering) | DMD2 distillation of Wan2.1 **14B** | Converged in 16 h on 64 H100s | 1,024 H100-hours (my arithmetic) |
| [LiveVVT](https://arxiv.org/html/2608.26714) | Three stages: 30k bidirectional VVT steps, 20k trajectory-regression steps on 6,000 precomputed 14B-teacher trajectories, and 20k CoMD (DMD + rolling flow-matching) steps | 8x A100 80GB, batch 8. **Hours not reported** | unknown; see EST in section 3 |
| [MagicTryOn](https://arxiv.org/html/2505.21325) | 45k steps (15k + 30k), batch 2, 49-frame clips; distillation of 6k ODE-init + 12k DMD iterations | 8x H20 96GB. Hours not reported | unknown |
| [DreamVVT](https://arxiv.org/html/2508.02807v1) | LoRA r=256 on an I2V model, plus image stage | "8 NVIDIA H20 (96G) GPUs for about 10 days" | about 1,920 H20-hours (my arithmetic) |
| [CatV2TON](https://arxiv.org/html/2501.11325v1) | 128k steps (batch 16), 64k steps (batch 8), then a final stage at 832x624 | 4x A100. Hours not reported | unknown |
| [TripVVT baseline](https://arxiv.org/html/2604.27958v1) | MagicTryOn-style 14B, 25k + 25k + 5.5k steps, batch 2, 49 frames | Text says "88 H100 GPUs" (possibly 8x8). Hours not reported | unknown |
| [LiveMirror](https://arxiv.org/html/2611.30461v1) | Attention-only fine-tune of CatVTON (SD1.5 inpainting UNet), 49.6M trainable parameters | 3,000 + 6,000 steps in 68 + 125 min on **one RTX 4080 16 GB**, 7.1 GB peak | **3.2 GPU-hours** |

### Inferences
- **Wan2.1 1.3B as a causal student** is the most proven path for real-time. Self-Forcing, LiveVVT and StreamDiffusionV2 all use it, and it fits a 24 GB GPU.
- **Wan2.2-TI2V-5B** is the commercially cleanest 720p-native option. As a non-causal model it is about 100x+ too slow for live use.
  - EST: 120 frames in about 540 s is about 0.22 fps, against 24 fps needed, so it would need the same Self-Forcing / DMD distillation.
- **Licensing chain risk:** the Wan2.1-Fun-Control checkpoints used by LiveVVT and MagicTryOn come from Alibaba's VideoX-Fun. I did not verify their licence, so it must be checked before building on them.
- **Training a 1.3B student is cheap compared with serving.** The published GPU counts are 8 GPUs, and the Self-Forcing distillation is about 128 H100-hours. Data and the teacher model are the hard parts.

### Gaps
- Not found: wall-clock training hours for LiveVVT, MagicTryOn, CatV2TON or TripVVT.
- Not checked: CogVideoX licence (5B and 2B).
- Not verified: licence of Wan2.1-Fun-V1.1 Control and of EasyAnimateV4.
- Not found: a primary source for Wan2.1's Apache-2.0 licence. Inferred from the Apache-2.0 Self-Forcing repo built on it, plus a secondary roundup.
- Krea Realtime 14B licence: unresolved conflict.
- No paper reports try-on at native 720p in real time. LiveVVT is 512x384 and Self-Forcing is 832x480.

## 3. Training cost in GPU-hours and dollars at current rented prices, plus free and credit programs

### Takeaway
At December 2026 rental prices, the raw GPU cost of the training runs comparable papers report is between **about $1** (the LiveMirror-style image fine-tune) and **about $3k-$8k** (a LiveVVT-style 1.3B real-time video student with a 14B teacher, including retries; EST).
- Distilling a 14B model like NVIDIA's example costs about $2.8k-$4.5k per run.
- The free programs that could cover this are startup cloud credits (Google up to $350k, AWS, Microsoft; secondary figures) and the TPU Research Cloud (free TPUs, but research must be published).
- Hugging Face ZeroGPU and Colab cannot host a live stream.

### Cited Findings
**Rental prices (fetched 3-4 Dec 2026)**

| GPU | RunPod community / secure / serverless ([RunPod](https://www.runpod.io/pricing), page dated 3 Dec 2026) | Modal ([Modal](https://modal.com/pricing), per-second x 3600) | Lambda 1x / 8x per GPU ([Lambda](https://lambda.com/pricing), no date) |
|---|---|---|---|
| RTX 4090 | $0.34 / $0.89 / $1.34 | n/a | n/a |
| RTX 5090 | $0.69 / $1.39 / $1.89 | n/a | n/a |
| L4 | $0.44 / $0.69 / $0.75 | $0.74 | n/a |
| L40S | $0.79 / $1.09 / $1.89 | $1.99 | n/a |
| RTX PRO 6000 | $1.69 / $2.69 / $3.69 | n/a | n/a |
| A100 80GB | PCIe $1.19 / $2.09; SXM $1.39 / $2.19; serverless $2.99 | $2.69 | 8x only: $3.19 |
| A100 40GB | n/a | $2.19 | $1.99 / $1.99 |
| H100 PCIe | $1.99 / $2.89 | n/a | $3.79 |
| H100 SXM | $2.69 / $4.39; serverless $5.89 | $4.29 | $4.89 / $4.59 |
| H200 | $3.59 / $5.29 / $6.99 | $4.99 | n/a |
| B200 | $5.98 / $8.99 / $12.19 | $7.49 | $7.99 / $7.69 |

- **Price changes since Oct 2026:**
  - My 4 Oct 2026 note had Modal H100 at $3.95/h and Lambda 1x H100 SXM at $4.29/h. Both are higher now ($4.29 and $4.89). — local `docs/research/alternatives-research.md` (older figure)
  - RunPod community prices are unchanged since then.
- **Vast.ai (secondary, about Oct 2026):** the H100 SXM marketplace floor is reported at about $1.49-$2.21/h, with one listing at $1.71/h. These are marketplace prices that move with supply, and I did not check them at Vast's own page. — [tech-insider (secondary)](https://tech-insider.org/runpod-vs-lambda-vs-vast-ai-2026/); [hackceleration index (secondary)](https://hackceleration.com/labs/pricing-index/gpu-cloud-pricing)

**Training cost estimates (EST, at the prices above)**

Formula: GPU-hours x $/GPU-hour.

| Path | GPU-hours | Community price | Secure / on-demand price |
|---|---|---|---|
| **A. LiveMirror-style:** image VTON fine-tune with live display by keyframes and optical flow | 3.2 h on an RTX 4080 ([LiveMirror](https://arxiv.org/html/2611.30461v1)) | RunPod RTX 4090 at $0.34: **about $1.09** | $0.89: about $2.85 |
| **B. Self-Forcing DMD distillation of Wan 1.3B** | 128 H100-hours or less ([Self-Forcing](https://github.com/guandeh17/Self-Forcing)) | $2.69: **about $344** | RunPod secure $4.39: about $562; Lambda $4.59 (8x): about $588 |
| **C. LiveVVT-style real-time try-on** (1.3B student, 14B teacher) | Hours not published. EST below: **about 400-1,250 A100-hours** | RunPod A100 SXM $1.39: **about $560-$1,740** | $2.19: about $880-$2,740 |
| **D. Wan 14B DMD distillation** (if the student is 14B like Krea's) | 1,024 H100-hours ([NVIDIA FastGen](https://developer.nvidia.com/blog/accelerating-diffusion-models-with-an-open-plug-and-play-offering)) | $2.69: **about $2,755** | $4.39: about $4,495 |
| **E. DreamVVT-scale LoRA fine-tune** | about 1,920 H20-hours ([DreamVVT](https://arxiv.org/html/2508.02807v1)) | No public H20 rental price found. Priced as A100 at $1.39 as a stand-in: about $2,670 | |

How the path C estimate was built (EST):
- Steps: 30k + 20k + 20k = 70k steps on 8x A100 ([LiveVVT](https://arxiv.org/html/2608.26714)).
- Assumed 2-6 s per step on average. This is not reported; Stage III runs a 14B teacher for the score, so it is the slowest.
- Wall-clock: 70k x 2-6 s = 39-117 h, times 8 GPUs = **311-933 A100-hours**.
- Teacher trajectories: 6,000 precomputed 14B trajectories, assumed at 1-3 min each on one A100 = **100-300 A100-hours**.
- Total: **about 400-1,250 A100-hours**.
- Add 2-3x for ablations and failed runs: **about $1.1k-$8k**.

**Free and credit programs**
- **Google TPU Research Cloud (TRC):**
  - Free access to "more than 1,000 Cloud TPU devices", supporting TensorFlow, PyTorch, JAX and Julia.
  - Accepted researchers must share the research publicly (papers, open-source code or blog posts), give Google feedback, and follow Google's AI principles.
  - The page does not mention startups or commercial use. You apply through an "Express interest" form.
  - Source: [TRC](https://sites.research.google/trc/about/)
- **Hugging Face ZeroGPU:**
  - Hardware is half an RTX Pro 6000 Blackwell (48 GB) by default, or a full card (96 GB) at 2x quota.
  - Daily quota: unauthenticated 2 min, free 5 min, PRO and Team 40 min, Enterprise 60 min. PRO, Team and Enterprise can buy more at **$1 per 10 GPU-minutes**.
  - **Gradio SDK only.** The default call limit is 60 s, configurable per function. No `torch.compile`.
  - Hosting: free accounts up to 2 Spaces, PRO up to 10.
  - Source: [HF ZeroGPU docs](https://huggingface.co/docs/hub/spaces-zerogpu)
- **Google Colab:**
  - Forbids "file hosting, media serving, or other web service offerings not related to interactive compute" on all managed runtimes.
  - On free runtimes it also forbids remote control (SSH) and "bypassing the notebook UI to work mainly through a web UI". Free sessions last at most 12 hours.
  - Source: [Colab FAQ](https://research.google.com/colaboratory/faq.html)
- **Modal:** the Starter plan includes $30/month of free compute. "Early-stage startups can get free compute credits", with no amount on the pricing page. — [Modal pricing](https://modal.com/pricing)
  - Secondary: eligibility reportedly requires backing from one of 40+ partner VCs or $1M+ raised. — [Spheron (secondary)](https://www.spheron.network/blog/free-gpu-cloud-credits-2026/)
- **Startup cloud credits** (secondary guides; figures vary, so confirm on the official pages):
  - Google for Startups Cloud: up to $350k over 2 years for the AI tier, $2k for the pre-funded tier, $200k at seed to Series A.
  - AWS Activate: Founders tier $1k (up to $5k). Portfolio tier up to $100k, though one source says it doubled to $200k.
  - Microsoft for Startups: up to $150k.
  - NVIDIA Inception: free, no fixed credits; partner offers such as $1,000 Lambda credits and "Nebius AI Lift" up to $150k.
  - RunPod Starter: $1,000. Anyscale: up to $20k.
  - Sources: [thegrantindex GPU credits (secondary)](https://thegrantindex.com/guides/free-gpu-credits-for-startups/); [thegrantindex AI credits (secondary)](https://thegrantindex.com/guides/free-ai-credits-for-startups/); [Spheron (secondary)](https://www.spheron.network/blog/free-gpu-cloud-credits-2026/)

### Inferences
- **For a founder with no budget, path A is the only one that fits today.** A LiveMirror-style keyframe try-on plus optical-flow warp costs about $1-$3 of GPU to fine-tune and needs no video dataset. It is close to the architecture this project already uses on the Mac, where a FASHN render is carried by the mirror for small moves.
- **Path C (a true real-time video model like LiveVVT)** is affordable in raw compute (about $1k-$8k EST) if Google or AWS startup credits come through.
  - The binding constraints are commercially usable training data (section 1) and engineering time.
- **TRC's free TPUs** come with a publish-your-research condition. The Wan, Self-Forcing and StreamDiffusion code is CUDA- and PyTorch-centric, so a TPU port is an added engineering cost (inference; I did not test it).
- **Neither ZeroGPU nor Colab can serve a live WebRTC session.**
  - ZeroGPU is Gradio function calls with a 60 s default limit, against 40 min/day on PRO. Its overflow rate of $6/GPU-hour is also above RunPod's H100 community rate.
  - Colab bans media serving.

### Gaps
- Kaggle's current GPU quota and serving terms were not checked.
- Not found: an official dollar figure for NVIDIA Inception credits, or the current AWS Activate Portfolio amount.
- Not found: a public H20 rental price.
- The per-step time for LiveVVT-like training is my assumption, not measured. Running a short benchmark on one rented A100 would turn the path C estimate into a measurement.
- Not found: a published dollar cost for building a TripVVT-style synthetic dataset with Gemini, Nano Banana and Wan-Animate.

## 4. Serving: streams per GPU, cost per user-minute versus Decart, and latency budgets

### Takeaway
**No published open real-time video diffusion system serves more than one live stream per GPU, even below 720p.**
- Self-Forcing: about 17 FPS at 832x480 on one H100.
- LiveVVT: 22.39 FPS at 512x384 (GPU not named).
- StreamDiffusionV2: about 16 FPS per GPU for the 1.3B model, spread over 4 H100s.
- Krea 14B: 11 fps on a B200.
- Origin Labs' 16B: 18 fps.

Even so, renting one to two H100s per live user costs **about $0.03-$0.10 per GPU per user-minute raw**. That is roughly **$0.07-$0.60 per user-minute** after allowing 2-4 GPUs for 720p and 50% utilisation (EST), against Decart's **$1.20/min**. Raw GPU cost is not what makes Decart hard to beat; matching its quality, 720p and latency without a custom inference stack is.

### Cited Findings
**Throughput of published real-time systems**
- **Self-Forcing:** about 17 FPS with sub-second latency on one H100. — [Self-Forcing](https://arxiv.org/abs/2506.08009)
  - Default output is 480x832 at 16 FPS. — [FlashDreams](https://nvidia.github.io/flashdreams/main/models/self_forcing.html)
  - README claims real-time streaming on one RTX 4090, with no FPS figure. — [GitHub](https://github.com/guandeh17/Self-Forcing)
- **CausVid:** 9.4 FPS streaming on a single GPU. — [CausVid](https://arxiv.org/html/2412.07772v4)
- **StreamDiffusionV2:**
  - 1.3B at 64.52 FPS and 14B at 58.28 FPS on **4x H100 with NVLink**, first frame under 0.5 s.
  - Uses an SLO-aware batching scheduler, but serving several concurrent users is not explicitly claimed.
  - Source: [StreamDiffusionV2](https://streamdiffusionv2.github.io)
- **LiveVVT:** 22.39 FPS sustained at 512x384. First chunk in 1.56 s, then about 0.5 s per update. The inference GPU is not stated. — [LiveVVT](https://arxiv.org/html/2608.26714)
- **Krea Realtime 14B:** 11 fps on one B200 at 4 steps. — [Krea](https://www.krea.ai/blog/krea-realtime-14b)
- **LongLive-2.0, 5B:** 45.7 FPS. — [NVIDIA](https://research.nvidia.com/labs/eai/publication/longlive-2.0/)
- **Decart MirageLSD:** needs each frame within 40 ms to sustain 24 FPS, and claims a 16x responsiveness gain. — [Decart](https://decart.ai/publications/mirage)
  - Tuned for Nvidia Hopper with architecture-aware pruning and megakernels. — [The Decoder](https://the-decoder.com/decart-launches-miragelsd-an-ai-model-that-transforms-live-video-feeds-in-real-time); [Crusoe](https://crusoe.ai/resources/blog/miragelsd-decarts-real-time-ai-video-model-is-now-available-on-crusoe-cloud)
- **Decart's own claims (company or Amazon statements, not independent):**
  - The "DOS" optimisation stack runs on Nvidia, TPU and Trainium, with full-HD video inference at up to 100 FPS.
  - Lucy2 runs on Trainium3 at more than 80% model FLOPS utilisation (Amazon's Annapurna VP).
  - Lucy responds in under 30 ms.
  - Source: [TNW, 18 May 2026](https://thenextweb.com/news/decart-300-million-radical-ventures-world-models)
- **Origin Labs Beehive:**
  - 16B video transformer at 18 fps sustained, first frame in about 2.7 s.
  - 8-frame chunks (about 0.44 s) with 2 denoising steps per chunk, a budget of about 55.6 ms per frame, FP8 on the largest layers, captured GPU graphs and at most 2 chunks in flight.
  - GPU model and streams per GPU not disclosed.
  - Source: [Origin Labs research note](https://www.originlabs.im/research/live-video-18-fps-one-gpu/); [Origin Labs model page](https://www.originlabs.im/model/)
- **LiveMirror (16 GB RTX 4080):**
  - Display at camera rate, 25 FPS at 720p, by optical-flow warping the latest keyframe. A new 384x512 try-on keyframe arrives every 370-490 ms; the denoiser takes about 138 ms per keyframe.
  - FASHN VTON 1.5 at 576x864 measured 4.7 FPS and 1,820 ms in the same setup.
  - Source: [LiveMirror](https://arxiv.org/html/2611.30461v1)

**Latency budgets**
- **WebRTC interactive streaming:** typically 200-500 ms glass-to-glass. — [AWS Well-Architected streaming lens](https://docs.aws.amazon.com/wellarchitected/latest/streaming-media-lens/smperf06-bp02.md)
- **Measured remote WebRTC chain:** 150-180 ms, with encode and decode about 10 ms each and the jitter buffer about 10 ms. — [Open Robotics discourse](https://discourse.openrobotics.org/t/where-does-latency-in-webrtc-video-streaming-come-from-an-analysis/54566)
- **Example WebRTC/SFU budget with default jitter buffer:** about 0.35 s. — [Forasoft](https://www.forasoft.com/learn/video-streaming/articles-streaming/latency-budget-calculator)

**Cost per user-minute (EST)**

Formula: ($/GPU-hour ÷ 60) x GPUs per stream ÷ utilisation. Prices are from section 3.

| Setup | 1 GPU per stream, 100% utilisation | 2 GPUs per stream, 50% utilisation | vs Decart $1.20/min |
|---|---|---|---|
| RunPod RTX 4090 community $0.34/h (LiveMirror-class or 480p Self-Forcing) | $0.0057 | $0.023 | 53-210x cheaper |
| RunPod H100 PCIe community $1.99/h | $0.033 | $0.133 | 9-36x |
| RunPod H100 SXM community $2.69/h | $0.045 | $0.179 | 7-27x |
| Modal H100 $4.29/h | $0.072 | $0.286 | 4-17x |
| RunPod H100 SXM secure $4.39/h | $0.073 | $0.293 | 4-16x |
| Lambda H100 SXM 1x $4.89/h | $0.082 | $0.326 | 4-15x |
| RunPod H100 serverless $5.89/h | $0.098 | $0.393 | 3-12x |
| RunPod B200 secure $8.99/h | $0.150 | $0.599 | 2-8x |

- **Pessimistic case** (4 H100 per stream, like StreamDiffusionV2's 4-GPU configuration, secure, 50% utilisation): 4 x $0.073 ÷ 0.5 = **$0.59/min**, still about half of Decart's price.
- **Per shopper session:** Anywear's average session is 7.8 minutes (local note `docs/research/alternatives-research.md`, from Anywear's one-pager).
  - Decart: 7.8 x $1.20 = **$9.36** per session.
  - Own H100 community, 1 GPU at 50% utilisation: 7.8 x $0.0897 = **$0.70** per session.
  - LiveMirror-class on a 4090 at 50% utilisation: 7.8 x $0.0113 = **$0.09** per session.
- **Resolution scaling:** 720p (1280x720 = 921,600 px) has 2.3x the pixels of 832x480 (399,360) and 4.7x those of 512x384 (196,608). Attention cost grows faster than pixel count, so 720p real time on open models probably needs more than one H100 per stream, or Decart-style kernel work. This is an inference.

### Inferences
- **For an own system, the cost line that matters is GPUs per stream times the price of idle warm capacity**, not per-second API pricing.
  - A small service cannot keep GPUs busy, so utilisation of 25-50% is realistic, which doubles to quadruples the raw cost.
  - Cold starts are 7-30 s on serverless (from the earlier note), which is incompatible with a "press try-on and see it in 2 s" experience, so at least one warm GPU must be kept: about $1,940-$3,160/month for one H100 at $2.69-$4.39/h, 24x30 h (EST).
- **The fixed cost of always-on capacity is the real barrier for a founder with no budget.** A single always-on RTX 4090 at $0.34/h is about $245/month (EST), which is affordable only for the LiveMirror-class approach.
- **Latency:**
  - Published open systems give a first frame in 0.5-2.7 s and then update every 0.44-0.5 s per chunk (LiveVVT, Origin Labs).
  - Decart claims under 30-40 ms per frame. With 150-500 ms of WebRTC on top, an own chunked model would feel visibly laggier than Lucy on arm and pose changes, unless display is decoupled from generation (LiveMirror's warp approach).

### Gaps
- No published concurrency figure (streams per GPU) for any real-time video diffusion system, Decart's included.
- LiveVVT's inference GPU is not named.
- StreamDiffusionV2's single-GPU and RTX 4090 numbers are only in figures, not text.
- Decart's actual GPU cost per stream is not disclosed. The "under $0.25 per hour" and "400x" claims appeared only in low-quality aggregators and are excluded.
- The Amazon claim that Decart runs "4x faster on Trainium at half the cost of GPUs" was seen only in a search summary, not confirmed at the primary page.

## 5. Startups and open projects that built their own live try-on (not on Decart)

### Takeaway
Only **one startup** was found running its own live generative try-on: Origin Labs (Singapore), with Beehive, a 16B model at 18 fps in closed beta. It discloses speed and architecture but not team, compute or cost. Two **academic** systems also exist:
- **LiveVVT:** 1.3B Wan student, 22 FPS, 8x A100 for training, no code release.
- **LiveMirror:** two authors, one RTX 4080, 3.2 GPU-hours of fine-tuning.

Other public "real-time try-on" projects are clients of Decart's API or 2D overlays.

### Cited Findings
- **Origin Labs:**
  - Singapore company (OriginLabs Pte Ltd); product Beehive in closed beta, invitation-only, with a streaming API in preview.
  - 16B video transformer with a "dual-stream" DiT and a vision-language encoder, trained with flow matching. 18 fps sustained, first frame in about 2.7 s, measured on its own deployment.
  - Planned "Beehive-1" retrained on its own try-on data, and "Lite" targets of at least 24 fps and a first frame in 1.5 s or less.
  - Not disclosed: GPU model, base model, training data or compute, team size, pricing, funding.
  - Sources: [Origin Labs](https://www.originlabs.im/); [model page](https://www.originlabs.im/model/); [18 fps research note](https://www.originlabs.im/research/live-video-18-fps-one-gpu/)
- **LiveVVT (academic):**
  - Seven authors from Tsinghua University, Zhongguancun Academy, South China University of Technology and Beijing Jiaotong University.
  - Trained on 8x A100 80GB. No code or weights release mentioned.
  - Source: [LiveVVT](https://arxiv.org/html/2608.26714)
- **LiveMirror (academic, submitted 23 Nov 2026):**
  - Two authors (Rout, Sabut).
  - Hardware: one RTX 4080 16 GB, i9-14900K and a Lenovo FHD webcam.
  - Fine-tuned CatVTON for Indian ethnic wear in 3.2 GPU-hours. Beats FASHN VTON 1.5 on ethnic-wear LPIPS at about 20x lower inference cost.
  - Code "may be made available on request".
  - Sources: [LiveMirror](https://arxiv.org/html/2611.30461v1); [abs](https://arxiv.org/abs/2611.30461)
- **Built on Decart's hosted model, not their own:**
  - LiveLook, a webcam app with gesture control on Lucy VTON over WebRTC. — [LiveLook](https://github.com/manas15/try-on)
  - A desktop GUI on `lucy-vton`. — [virtual-tryon-desktop](https://github.com/ribincao/virtual-tryon-desktop)
  - Anywear itself. — [Anywear](https://anywear.decart.ai/live-virtual-try-on)
- **OpenCV/MediaPipe overlay projects** (non-generative) are also marketed as "real-time virtual try-on". — [example](https://github.com/Ali-Kalsekar/AI-Powered-Virtual-Try-On-System)
- **Decart, for scale context:**
  - Raised $300M on 18 May 2026, led by Radical Ventures, with Nvidia, Adobe Ventures, eBay Ventures and Toyota Ventures new; total funding over $450M.
  - Earlier rounds: $100M at a reported $3.1B valuation (Aug 2025), $32M Series A at $500M (Dec 2024) and a $21M seed.
  - Headcount and revenue were not disclosed in that article.
  - Source: [TNW](https://thenextweb.com/news/decart-300-million-radical-ventures-world-models)
  - A 2025 Calcalist interview reportedly quotes the CEO as saying the company had used under $10M of investor capital and earned "tens of millions" from GPU acceleration; seen via search summary only. — [Calcalist](https://www.calcalistech.com/ctechnews/article/m7yk4c4e3)
  - Amazon is reported to be in acquisition talks; seen via search summary only. — [GeekWire](https://www.geekwire.com/2026/why-amazon-might-pay-billions-for-decart-a-3-year-old-ai-startup-that-hasnt-disclosed-its-revenue/)

### Inferences
- **The closest players to Decart's quality** are Origin Labs (16B, presumably multi-GPU or a high-end GPU, undisclosed) and LiveVVT (research, 512x384). Neither is available to a solo founder as weights.
- **The only reproduced-on-a-budget data point is LiveMirror**, and it reaches "live" by not generating every frame. That is a different product tier from Lucy: it handles small moves well, but fast turns and occlusions are untested.
- **Decart's edge** is the inference stack (DOS, megakernels, Trainium at more than 80% MFU, by its own and Amazon's claims) and a nine-figure budget. A solo founder cannot match 720p at 24-30 fps with sub-40 ms frames on open models today. A 480p or 512x384 chunked stream at about 0.5 s update latency is the realistic open-model ceiling.

### Gaps
- Origin Labs' team size, funding, GPU type, cost per stream and base model are undisclosed.
- No other startup was found that disclosed its own live try-on model's compute or cost. Snap, Perfect Corp and others with AR try-on were not researched, since they are not generative video.
- No Decart interview giving GPU cost per stream or gross margin was found.
