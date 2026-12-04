# Real-time and streaming video diffusion for live webcam try-on (checked 4 Dec 2026)

Scope: published methods that turn video diffusion models into live, low-latency video-to-video systems; what Decart has said about MirageLSD, Lucy 2.x and Lucy VTON; any real-time garment-conditioned try-on; how to condition on a garment at real-time speed; and a GPU-per-user estimate for 720p at 20-30 fps. All speed numbers below are the authors' or vendor's own figures unless marked. Nobody has reproduced them independently that I found. Dates are first arXiv or announcement dates. Items from before 2026 are marked "(2023)", "(2024)" or "(2025)".

## 1. Published real-time / streaming video diffusion methods: fps, latency, resolution, GPU, steps, licences

### Takeaway
The working recipe as of Dec 2026 has four parts. Take a pretrained bidirectional video DiT, usually Wan 2.1 1.3B or 14B. Make it causal (block-wise autoregressive with a rolling KV cache). Distill it to 1-4 steps with DMD or adversarial post-training. Train on its own rollouts (Self-Forcing family) to stop error from piling up. Single-GPU, single-stream speeds are about 17-32 fps at 480p on H100/B200 class GPUs. 720p-to-1K at 24-30 fps is reported only on one B200, one RTX 5090 with an efficient 2B linear-attention model, or 8 H100s. The open code is mostly Apache-2.0, but several important weights (CausVid, LongLive, Krea's code, MagicTryOn) are non-commercial.

### Cited Findings

**Summary table (each row's numbers come from the linked source)**

| Method (date) | Task | Model / steps | Resolution | Measured speed | GPU | Code / weights licence |
|---|---|---|---|---|---|---|
| StreamDiffusion (Dec 2023) | img2img per frame | SD-Turbo-class, 1 step | 512 px | up to 91.07 fps | 1x RTX 4090 | Apache-2.0 [repo](https://github.com/cumulo-autumn/StreamDiffusion) |
| StreamV2V (May 2024) | V2V | SD + feature bank | 512x512 | 20 fps | 1x A100 | UT Austin Research License [repo](https://github.com/Jeff-LiangF/streamv2v) |
| CausVid (Dec 2024, CVPR 2025) | T2V/I2V, causal | Wan-class 1.3B, 4 steps | 832x480 / 640x320 | 9.4 fps (own claim); 17.0 fps, 0.69 s latency (as measured in Self-Forcing paper) | 1x H100 | code CC BY-NC-SA 4.0, weights CC BY-NC 4.0 |
| Self-Forcing (Jun 2025, NeurIPS 2025) | T2V, causal | Wan2.1-1.3B, 4 steps | 832x480 | chunk-wise 17.0 fps / 0.69 s; frame-wise 8.9 fps / 0.45 s | 1x H100 | Apache-2.0 code and weights |
| Seaweed APT2 / AAPT (Jun 2025) | interactive streaming | 8B, 1 forward pass per latent frame | 736x416 / 1280x720 | 24 fps, 0.16 s latency | 1x H100 (736x416); 8x H100 (720p) | closed |
| LongLive (Sep 2025) | T2V, interactive | 1.3B | 832x480 | 20.7 fps | 1x H100 | code Apache-2.0, weights CC BY-NC-SA 4.0 |
| Rolling Forcing (Sep 2025, ICLR 2026) | T2V | Wan2.1-1.3B | 832x480 | 16 fps | 1 GPU (type not in snippet) | Tencent custom licence |
| Krea Realtime 14B (Oct 2025) | T2V (Self-Forcing distill of Wan2.1-14B) | 14B, 4 steps | not checked | 11 fps | 1x B200 | code CC BY-NC-SA 4.0, weights Apache-2.0 |
| MotionStream (Nov 2025, ICLR 2026) | motion-controlled I2V | Self-Forcing + DMD, attention sinks | 480p / 720p | up to 29 fps; 17 fps 480p, 10 fps 720p | 1x H100 | not stated |
| StreamDiffusionV2 (Nov 2025, MLSys 2026) | **live V2V** | Wan2.1 1.3B / 14B via CausVid, 1-4 steps | 512x512 / 832x480 | 1.3B: 61.57-64.52 fps at 512x512, 42.26 fps at 480p; 14B: 58.28 fps at 512x512, 39.24 fps at 480p; first frame under 0.5 s | **4x H100**; 4x RTX 4090: ~16 fps 480p, 24 fps 512x512 | code Apache-2.0 |
| Live Avatar (Dec 2025, ECCV 2026) | audio-driven avatar | Wan2.2-S2V-14B + LoRA, 4 steps | not checked | 20 fps (paper); 45 fps (project page) | 5x H800 | Apache-2.0 code and LoRA |
| SANA-Streaming (May/Jun 2026, NVIDIA) | **live V2V editing** (text instruction) | 2B hybrid linear/softmax DiT, 4 steps | 1280x704 | 24 fps end-to-end, DiT alone 58 fps | **1x RTX 5090** | weights/code status not verified |
| Ultra Flash (Jun 2026, JD Explore) | T2V + streaming SR | Wan2.1-1.3B + 1-step SR, 4 steps | 960x1664 (1K) / 1440x2496 (2K) | ~30 fps 1K, ~18 fps 2K (B200); ~17 / ~10 fps (H200) | 1x B200 / H200 | no release found |
| DreamLite-stream (Jun 2026) | V2V stylisation edit | 0.39B U-Net + 2.13B Qwen3-VL encoder | 512x512 | 27-30 fps; 55 fps (4090), 74 fps (5090) steady state | RTX 3090 Ti | Apache-2.0 code |
| JoyAI-Video-Edit (Aug 2026, JD) | **live V2V editing** | 16B, 2 steps | 720p | ~30 fps end-to-end | **1x B200** | code Apache-2.0; weights not confirmed |
| Vidu S2 (Sep 2026, Vidu team) | live avatar + live editing (incl. clothing replacement) | DiT, size not stated | 720p (avatar) | avatar 25-42 fps | GPU and count not stated | closed (online demo) |

**Per-method details**

- StreamDiffusion (2023) reports up to 91.07 fps on one RTX 4090 for image-to-image. — [StreamDiffusion arXiv](https://arxiv.org/html/2312.12491v2). StreamV2V notes that applying StreamDiffusion directly to video "leads to noticeable pixel flickering" because frames are treated independently. — [StreamV2V arXiv](https://arxiv.org/abs/2405.15757v3)
- StreamV2V (2024) runs 512x512 V2V at 20 fps on one A100 using a feature bank of past frames. — [StreamV2V arXiv](https://arxiv.org/abs/2405.15757v3). Its licence file is the "UT Austin Research License (Noncommercial source code)" header. — [repo](https://github.com/Jeff-LiangF/streamv2v)
- **StreamDiffusionV2** (Nov 2025) is the closest open analogue to a live webcam V2V system.
  - Hardware: 4x H100 (NVLink) and 4x RTX 4090, bf16, no TensorRT or quantization, 1-4 denoising steps. The paper gives no single-GPU numbers.
  - Latency: time to first frame 0.47 s at 16 fps and 0.37 s at 30 fps throughput. With an online V2V 1 s budget (H100, 512x512, 1 step), P50 latency is 361 ms, P99 585 ms and the miss rate 0.2%. CausVid gets 1,672 ms P50 and a 99.9% miss rate.
  - Techniques: SLO-aware batching, sink tokens with RoPE refresh, a motion-aware noise scheduler, a DiT block scheduler, Stream-VAE and pipeline parallelism.
  - Communication cost: Ulysses / Ring-Attention overhead is about 40-120 ms.
  - Quality: warp error 73.31, against 78.71 for CausVid, 102.99 for StreamV2V and 117.01 for StreamDiffusion.
  - Source: [StreamDiffusionV2 arXiv](https://arxiv.org/html/2511.07399v2). The repo is Apache-2.0, and its V2V examples use 480x832, 16 fps, 2 steps. — [repo](https://github.com/chenfengxu714/StreamDiffusionV2)
- **Self-Forcing** (Jun 2025): Wan2.1-T2V-1.3B, 4-step, all speed tests on a single H100.
  - Speed (Table 1): chunk-wise 17.0 fps with 0.69 s latency; frame-wise 8.9 fps with 0.45 s latency. In the same table, Wan2.1 runs at 0.78 fps (103 s), SkyReels-V2 1.3B at 0.49 fps (112 s) and MAGI-1 4.5B at 0.19 fps (282 s).
  - Training cost: one DMD run converges in about 1.5 h on 64 H100s (EST about 96 H100-hours).
  - Rolling KV cache: recomputing the cache dropped speed to 4.6 fps. A naive rolling cache caused "severe artifacts" until the model was trained without seeing the initial latent, which gave 16.1 fps.
  - Source: [Self-Forcing arXiv](https://arxiv.org/html/2506.08009v2). Code and weights are Apache-2.0. — [GitHub](https://github.com/guandeh17/Self-Forcing), [HF](https://huggingface.co/gdhe17/Self-Forcing)
- CausVid's own page claims 9.4 fps streaming on a single GPU thanks to KV caching. — [CausVid project](https://causvid.github.io/). Self-Forcing's table lists CausVid at 17.0 fps / 0.69 s on H100. — [Self-Forcing arXiv](https://arxiv.org/html/2506.08009v2). Licences: code CC BY-NC-SA 4.0 ([repo LICENSE](https://github.com/tianweiy/CausVid)), weights CC BY-NC 4.0 ([HF](https://huggingface.co/tianweiy/CausVid)).
- **Conflict on 480p speeds.** Ultra Flash's Table 2 ("single GPU", 480x832, 4 steps) lists much higher numbers: CausVid 29.4 fps / 34 ms, Self Forcing 32.0 fps / 31 ms, Causal Forcing 31.2 fps, DummyForcing 28.0 fps. Self Forcing + FlashVSR reaches 15.0 fps at 768x1408. Ultra Flash itself reaches 30 fps / 40 ms at 1K and 18 fps / 56 ms at 2K. The same paper says 1K/2K speeds are B200 numbers, with ~17 fps (1K) and ~10 fps (2K) on H200. — [Ultra Flash arXiv](https://arxiv.org/html/2606.09150v2). The latency definitions also differ: Self-Forcing counts time to first chunk (0.69 s); Ultra Flash's ms figures look like per-frame time.
- MAGI-1 (Apr 2025) is chunk-wise autoregressive (24B and 4.5B). Code and weights are Apache-2.0. — [GitHub](https://github.com/SandAI-org/MAGI-1), [HF](https://huggingface.co/sand-ai/MAGI-1). Its measured speed in the Self-Forcing table is 0.19 fps for 4.5B on H100, so not real-time. — [Self-Forcing arXiv](https://arxiv.org/html/2506.08009v2)
- SkyReels-V2 (Apr 2025) is diffusion forcing for infinite-length film. It runs 0.49 fps (1.3B, 960x540, H100) per the Self-Forcing table, not real-time. — [Self-Forcing arXiv](https://arxiv.org/html/2506.08009v2). Its HF licence field is "other" (custom). — [HF](https://huggingface.co/Skywork/SkyReels-V2-DF-1.3B-540P)
- Seaweed APT2 / AAPT (ByteDance Seed, Jun 2025):
  - Speed: the 8B model does 24 fps streaming at 736x416 on a single H100, or 1280x720 on 8x H100, up to 1 minute (1440 frames), with 0.16 s latency.
  - Generation unit: one latent frame (4 video frames) per forward pass.
  - Weights: closed.
  - Source: [AAPT arXiv](https://arxiv.org/abs/2506.09350)
- LongLive (NVIDIA, Sep 2025) sustains 20.7 fps on a single H100 and supports up to 240 s videos. — [LongLive arXiv](https://arxiv.org/html/2509.22622v2). Code is Apache-2.0 ([GitHub](https://github.com/NVlabs/LongLive)), weights CC BY-NC-SA 4.0 ([HF](https://huggingface.co/Efficient-Large-Model/LongLive-1.3B)).
- Rolling Forcing (Sep 2025) does real-time streaming T2V at 16 fps on a single GPU from Wan2.1-1.3B. — [Rolling Forcing arXiv](https://arxiv.org/html/2509.25161v1). Licence: Tencent's custom "License Terms of RollingForcing". — [repo](https://github.com/TencentARC/RollingForcing)
- Reward Forcing reports 23.1 fps streaming on a single H100 (search snippet; paper not opened). — [arXiv 2512.04678](https://arxiv.org/pdf/2512.04678)
- MotionStream (ICLR 2026; affiliations not on the abstract page) claims "up to 29 FPS streaming generation on a single GPU" with sub-second latency. It uses Self Forcing + DMD, sliding-window causal attention with attention sinks, and a rolling KV cache. — [MotionStream arXiv](https://arxiv.org/abs/2511.01266). A search snippet of v3 gives 17 fps at 480p and 10 fps at 720p on one H100. — [MotionStream v3](https://arxiv.org/html/2511.01266v3)
- Krea Realtime 14B (Oct 2025) is distilled from Wan 2.1 14B with Self-Forcing. One stage started from LightX2V's few-step distillation. It runs 11 fps with 4 steps on one B200. — [Krea blog](https://www.krea.ai/blog/krea-realtime-14b). Code is CC BY-NC-SA 4.0 ([repo LICENSE](https://github.com/krea-ai/realtime-video)), weights Apache-2.0 ([HF](https://huggingface.co/krea/krea-realtime-video)). A community MLX port exists; I found no measured Mac fps. — [HF](https://huggingface.co/SceneWorks/krea-realtime-14b-mlx)
- Live Avatar (Alibaba Quark, Dec 2025) is a 14B model with 4-step DMD that reaches "20 FPS" end-to-end on 5x H800. — [arXiv](https://arxiv.org/abs/2512.04677v3). The project site and README claim 45 fps on the same 5x H800. — [project](https://liveavatar.github.io/), [GitHub](https://github.com/Alibaba-Quark/LiveAvatar). It ships as a LoRA on Wan2.2-S2V-14B, Apache-2.0, with timestep-forcing pipeline parallelism. — [HF](https://huggingface.co/Quark-Vision/Live-Avatar)
- **SANA-Streaming** (NVIDIA with MIT, THU, NUS, HKU; May/Jun 2026) is the best consumer-GPU 720p-class datapoint.
  - Model: a 2B hybrid DiT with 15 Gated DeltaNet linear blocks and 5 softmax blocks (sliding window plus a persistent sink chunk), distilled to 4 steps. It uses the LTX2 VAE (32x spatial, 8x temporal), converted to a causal streaming decoder.
  - Conditioning: the source video latent is concatenated on channels, plus a text instruction. There is no reference-image input.
  - Speed: "1280x704 resolution editing at 24 end-to-end FPS on a single RTX 5090 GPU, with the DiT core running at 58 FPS".
  - Speed-ups: mixed NVFP4/FP8/BF16 quantization gives 1.59x on DiT latency; a fused Triton GDN kernel gives 1.5-2.2x.
  - Source: [SANA-Streaming arXiv](https://arxiv.org/html/2605.30409v1). The parent NVlabs/Sana repo is Apache-2.0, but I did not confirm that SANA-Streaming weights are released. — [repo](https://github.com/NVlabs/Sana)
- JoyAI-Video-Edit (JD, Aug 2026) is a 16B autoregressive diffusion editor with "two-step generation" and about 30 fps end-to-end at 720p on a single B200. — [arXiv](https://arxiv.org/abs/2608.03974)
  - Techniques: chunk-wise AR adaptation, Source-Anchored DMD (keeps source fidelity), and Long-Horizon AR Distillation (fights drift).
  - Latency: a search result summary mentions 226 ms request-to-response; I did not confirm it on the abstract page.
  - Licence: repo Apache-2.0. — [repo](https://github.com/jd-opensource/JoyAI-Video-Edit)
- DreamLite-stream (Jun 2026, single author) is MLLM-conditioned V2V editing at 512x512.
  - Speed: 27-30 fps on an RTX 3090 Ti over 480 frames; steady state 55 fps on RTX 4090 and 74 fps on RTX 5090. It reports throughput, "not interactive low latency".
  - Source: [arXiv](https://arxiv.org/abs/2606.05981). Code is Apache-2.0 (4 stars). — [repo](https://github.com/otanl/dreamlite-stream)
- Vidu S2 (Sep 2026).
  - Avatar: 720p real time at "25~42 FPS", with a one-step SR refiner.
  - Optimizations: layer-wise SageAttention / SpargeAttention / Sparse-Linear Attention, W8A8 GEMM, CUDA Graphs and Ulysses context parallelism. The GPU type and count are not given.
  - Drift: Self-Replay Forcing plus DMD on replayed blocks.
  - Source: [Vidu S2 arXiv](https://arxiv.org/html/2609.11638)
- Daydream "Scope" is an open tool for running real-time generative video pipelines. Its licence is CC BY-NC-SA 4.0. — [repo](https://github.com/daydreamlive/scope)

### Inferences
- Throughput and latency are different problems. Multi-GPU pipelining (StreamDiffusionV2, Live Avatar) raises fps, but the first-chunk latency stays around 0.3-0.7 s. For a "mirror" feel, per-frame or small-chunk generation (frame-wise Self-Forcing 0.45 s; APT2 0.16 s; MirageLSD under 40 ms per frame) matters more than headline fps.
- Most methods are T2V or I2V. The open, truly V2V streaming systems are StreamDiffusion(V2), StreamV2V, SANA-Streaming, JoyAI-Video-Edit and DreamLite-stream. For try-on, the V2V editors are the right base, not the T2V ones.
- Commercially usable open bases: Wan2.1 (Apache-2.0), Self-Forcing (Apache-2.0), StreamDiffusionV2 code (Apache-2.0), JoyAI code (Apache-2.0), MAGI-1 (Apache-2.0), Krea weights (Apache-2.0, code NC). Avoid CausVid, LongLive weights, Daydream Scope and MagicTryOn for commercial use (NC).
- The 480p speed spread (17 fps H100 vs ~30 fps in Ultra Flash's table) is most likely due to GPU generation (B200 vs H100) and implementation. Treat 17 fps/H100 at 480p for a 1.3B causal Wan model as the conservative baseline.

### Gaps
- I could not open the Reward Forcing and Rolling Forcing papers' speed tables. The Rolling Forcing GPU and MotionStream per-resolution numbers come from search snippets.
- No single-GPU StreamDiffusionV2 numbers are published.
- I found no independent re-measurement of any number above.
- Krea Realtime resolution was not checked.
- Not verified: whether SANA-Streaming weights and inference code are public, and whether JoyAI weights are public.
- I found no published fps for any of these models on Apple Silicon (MPS/MLX).

## 2. What Decart has published about MirageLSD, Lucy 2.x and Lucy VTON

### Takeaway
Decart has published no paper, parameter count or step count, only blog-level hints. Its models are causal, autoregressive "pure diffusion" transformers built on diffusion forcing. They are trained against their own errors ("history augmentation", later "Smart History Augmentation" and "Self-Anchoring"), distilled ("shortcut distillation") and pruned. They run on hand-fused "megakernels": first on Hopper GPUs, later with NVFP4/MXFP8 quantization and sparse-attention kernels, and partly on AWS Trainium. Lucy VTON is exposed only as a hosted WebRTC service at 1280x720, 30 fps nominal.

### Cited Findings
- **MirageLSD (Jul 2025).**
  - Approach: Decart's "Live Stream Diffusion" generates each frame individually instead of whole sequences. — [The Decoder, 19 Jul 2025](https://the-decoder.com/decart-launches-miragelsd-an-ai-model-that-transforms-live-video-feeds-in-real-time)
  - Decart's page (search snippet; the page now 404s or redirects to Lucy 2): each frame must be generated in under 40 ms to sustain 24 fps. This uses "optimized Mega Kernels and architecture-aware pruning techniques running on Hopper GPUs". — [decart.ai/mirage-lsd via search](https://decart.ai/mirage-lsd)
  - The Decoder reports 20 fps at 768x432, which conflicts with the 24 fps claim (search snippet; the article is paywalled). — [The Decoder](https://the-decoder.com/?p=25552)
- **Decart engineering post (Kfir Aberman, founding member, 21 Nov 2025) on "LSD v2":**
  - Architecture: a causal, autoregressive video model using diffusion forcing with history augmentation to limit error accumulation.
  - Latency target: under 40 ms per frame, on Nvidia Hopper GPUs.
  - Mega kernel: many small kernels are merged into a single "mega kernel", which gave about an order-of-magnitude speed-up.
  - Other speed-ups: architecture-aware pruning, and "shortcut distillation" so a coherent frame needs fewer denoising steps.
  - Batching: large-batch GPU execution conflicts with low-latency causal models; the post does not say how they batch.
  - Source: [Techzine](https://www.techzine.eu/experts/analytics/136536/how-our-team-optimizes-infrastructure-for-minimal-ai-video-processing-latency)
- **Founder interviews.**
  - Dean Leitersdorf says that in 2025 "you actually have to write your own CUDA kernels". — [Sequoia Training Data podcast](https://sequoiacap.com/podcast/training-data-dean-leitersdorf)
  - A Mirage interview says the team wrote low-level GPU assembly to reach both real-time speed and unit economics good enough to run the product free (search snippet). — [TBPN digest, 17 Jul 2025](https://www.tbpndigest.com/story/2025-07-17/decart-founder-on-mirage-real-time-ai-that-applies-cyberpunk-and-other-styles-to-live-video-streams-for-free)
  - Leitersdorf says industry video generation costs about $100 per hour of video and Decart's costs about $0.25 (search snippet; context unclear, likely the Oasis/world-model era). — [Madan interview](https://madan.org.il/en/news/dean-leitersdorf-and-moshe-shalev)
- **AWS Trainium (4 Dec 2025).**
  - Leitersdorf claims "up to 4x faster frame generation at half the cost of GPUs" on Trainium3.
  - The article states Lucy has a 40 ms time-to-first-frame and up to 30 fps, and that Trainium3 can output up to 100 fps.
  - Source: [AI News](https://www.artificialintelligence-news.com/news/decart-uses-aws-trainium3-for-real-time-video-generation/)
- **Lucy 2.0 (26 Jan 2026).**
  - Claims: "30fps 1080p" with "near-zero latency". It is called "a pure diffusion model" built on MirageLSD and Lucy Edit 1.0, with no depth maps, meshes or 3D.
  - Conditioning: text prompts and reference images during the stream.
  - Drift: a proprietary "Smart History Augmentation" trains on the model's own imperfect outputs and penalizes drift. Decart says streams persist for hours without identity collapse.
  - Systems: mega-kernels, an architecture tuned with a "cycle-level model of the chip", and a custom WebRTC pipeline.
  - Applications listed include "virtual try-ons" and "clothing changes". No parameter count, step count or chip name is given.
  - Source: [Decart Lucy 2 post](https://decart.ai/publications/lucy-2-introducing-sota-video-generation-in-realtime)
  - Decart's X post says it ran "in real time on Trainium3" (search snippet). — [Decart on X](https://x.com/DecartAI/status/2016134190509498740)
- **Lucy 2.5 (16 Jul 2026).**
  - Speed claims: 30 fps, 1080p, "even lower latency".
  - Self-Anchoring: a snapshot of the model's own output is taken "shortly into a stream" as a new reference, and the model is trained under those self-anchored conditions to counter error accumulation.
  - Training data: a "massive synthetic corpus" made by propagating image edits across videos with a dedicated model.
  - Inference: MXFP8 and NVFP4 quantization ("up to 4x speedups on compute-bound operations"), dynamic sparse attention with tailored kernels, deeper kernel fusion and "improved megakernels".
  - Lists "change clothing" and "live virtual try-ons".
  - Source: [Decart Lucy 2.5 post](https://decart.ai/publications/lucy-2-5-raising-the-bar-for-live-ai)
- **Lucy 2.6 (reported 5 Nov 2026).**
  - It is the default `lucy-latest`. Real-time is 1280x720 at 30 fps; batch is 1280x720 at 20 fps.
  - Decart claims qualitatively better consistency of characters, clothing and products with a supplied reference image. It has published no numeric benchmark and no latency figure.
  - The article's author notes weak spots with fast camera motion, occlusion and small objects.
  - Source: [AlphaSignal](https://alphasignal.ai/news/decart-s-lucy-2-6-stops-ai-video-faces-and-clothes-from-drifting)
- **Lucy VTON, as exposed (no architecture published).**
  - Decart's Python SDK defines `lucy-vton-3.5`, `lucy-vton-3.6` and `lucy-vton-latest` (which resolves to 3.6) at fps=30, 1280x720 for realtime, and fps=20, 1280x720 for batch jobs. — [decart-python models.py](https://github.com/DecartAI/decart-python/blob/main/decart/models.py)
  - Inputs: the garment image (JPEG, PNG or WebP, at least 512x512 recommended, plain background) plus a text prompt, sent with `set()`. `setPrompt()` changes the outfit mid-session without reconnecting.
  - Fast mode gives lower latency and higher throughput at 2x the price. Transport is WebRTC with a `wss://api.decart.ai/v1/stream` endpoint.
  - "The model reproduces what it sees". An optional VLM writes prompts from the garment image.
  - Source: [Decart VTON docs](https://docs.platform.decart.ai/models/realtime/virtual-try-on)
  - A third-party desktop client reports `lucy-vton-latest` → "1088x624 @ 30 fps" nominal. It observed about 17 fps returned and a 2.7-3.8 s connection handshake. This conflicts with the SDK's 1280x720, possibly an older SDK version. — [ribincao/virtual-tryon-desktop](https://github.com/ribincao/virtual-tryon-desktop)
  - Decart's official examples (MIT) send a 1280x720 webcam stream over WebRTC and crop to 720x1280 for portrait mirrors. — [DecartAI/tryon-examples](https://github.com/DecartAI/tryon-examples)
  - Price: $0.02/s realtime, $0.04/s fast mode. — [AlphaSignal citing Decart pricing](https://alphasignal.ai/news/decart-s-lucy-2-6-stops-ai-video-faces-and-clothes-from-drifting); [Decart pricing docs](https://docs.platform.decart.ai/getting-started/pricing)
- Reported, not confirmed: Amazon is in talks to acquire Decart for about $7B, centred on its optimization stack. — [AlphaSignal citing Startup Fortune](https://alphasignal.ai/news/decart-s-lucy-2-6-stops-ai-video-faces-and-clothes-from-drifting); [digidai blog](https://digidai.github.io/2026/11/24/amazon-decart-ai-chip-optimization-talent-deal/)

### Inferences
- Lucy VTON is very likely a Lucy 2.x editing model fine-tuned or prompted for garment swaps, with the garment image as the "reference image" input that Lucy 2.0 introduced. The shared SDK structure, fast mode and price support this. Decart has not said so.
- NVFP4 is natively supported only on NVIDIA Blackwell (B200/GB200, RTX 50-series). Lucy 2.5's mention of NVFP4 "native hardware support" therefore suggests Blackwell serving alongside Hopper and Trainium.
- Decart's moat is systems work (megakernels, per-chip tuning, quantization, sparse attention, custom WebRTC) on top of known model recipes (diffusion forcing, self-generated-history training, distillation). An open stack can approximate the model recipe. It will not easily match their per-stream cost at 720p/30 fps.
- At $0.02/s, Decart's list price is $72 per user-hour (EST, arithmetic).

### Gaps
- Not published: parameter counts, step counts, glass-to-glass latency for Lucy VTON, users per GPU, and whether Lucy VTON is a separate model or a Lucy 2.x fine-tune.
- The MirageLSD primary page could not be fetched (404). Its numbers come from search snippets.
- The Trainium "40 → 10 ms" figure is only from a search summary.

## 3. Published or open-sourced real-time / streaming garment try-on

### Takeaway
As of Dec 2026, one academic system does true streaming video-to-video try-on with a garment image: LiveVVT (Aug 2026), at 22 fps and 512x384 from a 1.3B Wan-Fun-Control student. Its code is "under preparation", with no weights yet. LiveMirror (Nov 2026) gets a live 25 fps mirror on a 16 GB RTX 4080 by running image try-on keyframes at about 2-3 per second and warping them with optical flow. That is the same idea as this project's current mirror. Vidu S2-Editing (closed) lists clothing replacement in a real-time editor. Every hobby "live try-on" repo found is a client of Decart's API or a 2D overlay.

### Cited Findings
- **LiveVVT** (Tsinghua and others; arXiv v2 dated 28 Aug 2026) is a rolling streaming diffusion system for video try-on.
  - Model: a student initialised from Wan2.1-Fun-V1.1-1.3B-Control, with a Wan2.1-Fun-V1.1-14B-Control teacher.
  - Garment input: the garment latent is "prepended temporally". CLIP image and UMT5 text embeddings enter through cross-attention. Mask, DensePose and the garment-agnostic image are concatenated on channels. Garment key/value features are cached once in a persistent "global appearance memory". A bounded FIFO temporal KV memory (L = 21) handles motion and occlusion.
  - Steps: 4-step schedule over N = 4 rolling chunks.
  - Speed: at 512x384, first chunk in 1.56 s, then a sustained 22.39 fps, with per-update latency about 0.5 s.
  - Against MagicTryOn-1.3B: 26.35x lower latency and 11.37x higher throughput. Against VACE: 100.64x and 72.22x.
  - The GPU for timing is not named (training used 8x A100 80 GB).
  - Training addresses appearance drift, loss of bidirectional priors (progressive distillation) and exposure bias (CoMD with real-video rolling flow matching).
  - Source: [LiveVVT arXiv](https://arxiv.org/html/2608.26714)
  - The official repo is Apache-2.0. As of 4 Dec 2026 its README says "The code is under preparation and will be released soon" (16 stars). — [caoyushe/LiveVVT](https://github.com/caoyushe/LiveVVT)
  - Its base Wan2.1-Fun-V1.1-1.3B-Control is Apache-2.0. — [HF](https://huggingface.co/alibaba-pai/Wan2.1-Fun-V1.1-1.3B-Control)
- **LiveMirror** (KIIT University, India; 23 Nov 2026).
  - Model: CatVTON (SD1.5 inpainting UNet) with self-attention fine-tuning (49.6M params) plus LCM-LoRA, 6 steps, no CFG. The person crop is 384x512.
  - Hardware: RTX 4080 16 GB. "A new try-on arrives every 370–490 ms."
  - Display: 25 fps at 720p from a real 1280x720 camera; 28.7 fps in a synthetic benchmark with LCM-4 + TAESD.
  - Between keyframes, frames are made by warping the last try-on patch with OpenCV DIS optical flow on the CPU (RAFT-small cost about 7 fps). New keyframes cross-fade over 6 frames, with a fixed seed per person.
  - Flicker: 2.1 grey levels for warp-only frames versus 8.4 at keyframe switches.
  - Baseline: FASHN VTON 1.5 takes about 8.5 s per image on the same GPU.
  - Release: code "may be made available on request".
  - Source: [LiveMirror arXiv](https://arxiv.org/html/2611.30461v1)
- **Vidu S2-Editing** (Sep 2026) is a closed real-time editor covering "clothing replacement".
  - Conditioning: source-video and reference-image tokens are concatenated with noisy target tokens. Frame-aligned attention lets each target frame read only its own source frame, while reference tokens are visible to all frames. Source frames are not kept in the cache.
  - No fps or GPU is given for editing.
  - Source: [Vidu S2 arXiv](https://arxiv.org/html/2609.11638)
- **Non-real-time video try-on.**
  - MagicTryOn (1.3B and 14B Wan-based) is CC BY-NC-SA 4.0. — [repo](https://github.com/vivoCameraResearch/Magic-TryOn)
  - "Once Is Enough" (Oct 2025) injects the garment once, by image try-on on the first frame, then propagates with pose and mask. It reports no speed numbers and has no code yet. — [arXiv](https://arxiv.org/abs/2510.07654)
- **Hobby and open "live try-on" projects** found on GitHub (e.g. `ribincao/virtual-tryon-desktop`, `meitswami/decart-clone`, `manas15/try-on`) are clients of Decart's `lucy-vton` API, not local models. — [virtual-tryon-desktop](https://github.com/ribincao/virtual-tryon-desktop); [Decart VTON example search](https://github.com/DecartAI/tryon-examples). A GitHub search for "real-time virtual try-on video diffusion" returned no repos on 4 Dec 2026 (gh search, this session).
- An earlier internal review (2 Dec 2026) likewise found no open, commercially licensed, real-time, garment-conditioned video model. — [docs/research/alternatives-research.md, internal]

### Inferences
- LiveVVT is the most direct published blueprint for an own model: a Wan-Fun-Control 1.3B student, garment KV cached once, a rolling 4-step window and self-rollout distillation. Its 22 fps at 512x384 (GPU unknown) is well short of Lucy VTON's 1280x720 at 30 fps. That is about 4.7x more pixels per frame.
- LiveMirror-style "keyframe + flow warp" is the only approach proven on a 16 GB consumer GPU. It inherits warp artefacts on large motion and keyframe-switch flicker.

### Gaps
- LiveVVT: GPU used for its fps numbers, weights, and any 720p results.
- No published Vidu S2 try-on fps.
- I found no hobby project running a realistic streaming try-on model locally.

## 4. Conditioning on a garment image at real-time speed, and known pitfalls

### Takeaway
The proven real-time pattern is:
- encode the garment once;
- keep its tokens as a persistent, always-visible prefix or "sink" whose K/V are cached (LiveVVT, Vidu S2, Lucy's reference images);
- put the cheap dense conditions (pose, mask, agnostic image, source frame) on the channel axis or behind frame-aligned attention, so per-chunk token count stays bounded;
- train on the model's own rollouts, with re-anchoring, to fight drift.

The main pitfalls are error accumulation from autoregression, garment and identity drift across windows, rolling-cache artefacts, flicker from per-frame processing or keyframe switches, and the gap between nominal and delivered fps.

### Cited Findings
- **Cached garment prefix plus channel concat.** LiveVVT prepends the garment latent, caches garment K/V once in a global appearance memory, and concatenates mask, DensePose and agnostic image on channels. The appearance memory targets appearance drift across windows. — [LiveVVT](https://arxiv.org/html/2608.26714)
- **In-context reference tokens with frame-aligned attention.** Vidu S2-Editing: reference tokens are visible to all frames; each target frame reads only its own source frame; source frames are not kept in the cache. — [Vidu S2](https://arxiv.org/html/2609.11638)
- **Channel concat of the source video (V2V editing).** SANA-Streaming concatenates the source video latent on channels, with no extra tokens. — [SANA-Streaming](https://arxiv.org/html/2605.30409v1)
- **Self-anchoring.** Lucy 2.5 takes a snapshot of its own output shortly into the stream as a new reference and trains under that condition against error accumulation. — [Decart Lucy 2.5](https://decart.ai/publications/lucy-2-5-raising-the-bar-for-live-ai). Lucy 2.6 claims better consistency with the reference image for clothing and products, without metrics. — [AlphaSignal](https://alphasignal.ai/news/decart-s-lucy-2-6-stops-ai-video-faces-and-clothes-from-drifting)
- **Attention sinks and anchors.**
  - StreamDiffusionV2 sink tokens plus dynamic noising improve warp error from 79.51 to 73.13. — [StreamDiffusionV2](https://arxiv.org/html/2511.07399v2)
  - MotionStream uses sliding-window causal attention with attention sinks, trained with self-rollout. — [MotionStream](https://arxiv.org/abs/2511.01266)
  - SANA-Streaming keeps a persistent sink chunk in its softmax blocks. — [SANA-Streaming](https://arxiv.org/html/2605.30409v1)
- **Error accumulation / exposure bias.**
  - Self-Forcing trains on self-generated context with a video-level distribution-matching loss. — [Self-Forcing](https://arxiv.org/html/2506.08009v2)
  - Decart uses diffusion forcing with history augmentation, later "Smart History Augmentation". — [Techzine](https://www.techzine.eu/experts/analytics/136536/how-our-team-optimizes-infrastructure-for-minimal-ai-video-processing-latency); [Decart Lucy 2](https://decart.ai/publications/lucy-2-introducing-sota-video-generation-in-realtime)
  - JoyAI uses Long-Horizon AR Distillation against drift and Source-Anchored DMD for fidelity to the source. — [JoyAI](https://arxiv.org/abs/2608.03974)
  - Vidu uses Self-Replay Forcing. — [Vidu S2](https://arxiv.org/html/2609.11638)
- **Rolling-cache artefacts.** A naive rolling KV cache gave "severe artifacts" until training removed the dependence on the initial latent, and recomputing the KV cache cut speed to 4.6 fps. — [Self-Forcing](https://arxiv.org/html/2506.08009v2)
- **Flicker.**
  - Per-frame image diffusion flickers (StreamDiffusion → StreamV2V feature bank). — [StreamV2V](https://arxiv.org/abs/2405.15757v3)
  - Keyframe-switch flicker in a keyframe + flow mirror is 8.4 vs 2.1 grey levels. — [LiveMirror](https://arxiv.org/html/2611.30461v1)
- **One-time garment injection on the first frame**, then propagation, is an alternative that cuts cost (no speed numbers). — [Once Is Enough](https://arxiv.org/abs/2510.07654)
- **Delivered vs nominal fps.** A Decart client observed about 17 fps returned against a nominal 30. — [virtual-tryon-desktop](https://github.com/ribincao/virtual-tryon-desktop). The AlphaSignal author advises measuring end-to-end latency, because a 30 fps model target does not guarantee 30 fps delivery. — [AlphaSignal](https://alphasignal.ai/news/decart-s-lucy-2-6-stops-ai-video-faces-and-clothes-from-drifting)

### Inferences
- **Cost of the garment prefix.** A cached garment prefix adds only K/V reads per chunk, not new queries. With 1-2 latent frames of garment tokens against a ~21-frame temporal window (LiveVVT's L), attention cost should rise only modestly. This is my estimate, not measured.
- **Identity drift is the try-on-specific risk.** The person's face and body must stay those of the live camera, not drift toward the garment model or the training prior. Channel-concat of the live source frame (SANA/LiveVVT style) plus frame-aligned attention (Vidu) is the mechanism that ties each output frame to the matching input frame.
- **Best order of work for an own system:**
  1. Fine-tune a causal V2V editor that is already fast (StreamDiffusionV2-style Wan 1.3B, or a SANA-Streaming-like linear model if weights are released) with a garment prefix.
  2. Distill with Self-Forcing/DMD on try-on data (LiveVVT recipe).
  3. Then quantize to FP8/NVFP4 and fuse kernels.

### Gaps
- No paper reports the measured fps cost of adding a garment reference to a streaming model compared with no reference.
- No public metric compares garment fidelity of Lucy VTON against LiveVVT.

## 5. Rough GPU class needed per concurrent live user at 720p, ~20-30 fps

### Takeaway
From published numbers, plan on roughly one Blackwell data-center GPU (B200 class) per concurrent 720p/24-30 fps user for a 2-16B causal DiT. Alternatively, plan on one RTX 5090 per user only with a very efficient ~2B linear-attention design plus FP8/NVFP4 (SANA-Streaming). Standard softmax 1.3B Wan-based causal models need about 3-4 H100s' worth of throughput at 720p, and an 8B model needed 8 H100s (APT2). Current published try-on-specific speed (LiveVVT, 22 fps at 512x384) is about 4.7x short of 720p on whatever GPU it used.

### Cited Findings (720p-class datapoints)
- 1280x704 V2V editing at 24 fps end-to-end (DiT 58 fps), 2B hybrid linear model, 4 steps, NVFP4/FP8, **1x RTX 5090**. — [SANA-Streaming](https://arxiv.org/html/2605.30409v1)
- 720p V2V editing at ~30 fps end-to-end, 16B, 2 steps, **1x B200**. — [JoyAI-Video-Edit](https://arxiv.org/abs/2608.03974)
- 1K (960x1664) streaming T2V at ~30 fps on **1x B200**, or ~17 fps on 1x H200 (1.3B + 1-step SR). — [Ultra Flash](https://arxiv.org/html/2606.09150v2)
- 1280x720 at 24 fps with an 8B model needed **8x H100**; 736x416 needed 1x H100. — [AAPT/APT2](https://arxiv.org/abs/2506.09350)
- 720p at 10 fps on 1x H100 (MotionStream, snippet). — [MotionStream v3](https://arxiv.org/html/2511.01266v3)
- 832x480 at 17 fps for 1.3B on 1x H100. — [Self-Forcing](https://arxiv.org/html/2506.08009v2)
- 480p at ~42 fps for 1.3B, 1 step, on **4x H100**; ~16 fps on 4x RTX 4090. — [StreamDiffusionV2](https://arxiv.org/html/2511.07399v2)
- 14B avatar at 20 fps on **5x H800** (45 fps claimed on the project page). — [Live Avatar](https://arxiv.org/abs/2512.04677v3), [project](https://liveavatar.github.io/)
- Garment try-on V2V at 512x384, 22.39 fps (GPU not named). — [LiveVVT](https://arxiv.org/html/2608.26714)
- Keyframe try-on with a flow-warped 25 fps display at 720p on **1x RTX 4080 16 GB**. — [LiveMirror](https://arxiv.org/html/2611.30461v1)
- Decart runs Lucy VTON at a nominal 1280x720/30 fps ([SDK](https://github.com/DecartAI/decart-python/blob/main/decart/models.py)) and claims Trainium3 gives "up to 4x faster frame generation at half the cost of GPUs" ([AI News](https://www.artificialintelligence-news.com/news/decart-uses-aws-trainium3-for-real-time-video-generation/)). It prices realtime at $0.02/s ([Decart pricing docs](https://docs.platform.decart.ai/getting-started/pricing)).

### Inferences
- **Pixel scaling (my arithmetic).**
  - 1280x720 = 921,600 px: 2.31x 832x480, 3.0x 736x416, and 4.69x 512x384.
  - Attention in softmax DiTs grows faster than linearly with tokens, so linear scaling is optimistic.
  - A 1.3B Self-Forcing-style model (17 fps at 480p on H100) would give ≤7 fps at 720p on one H100. Hitting 25 fps needs about ≥3.5x: FP8/NVFP4 plus sparse attention on a B200, or 3-4 H100s in pipeline parallel, which adds latency.
  - LiveVVT scaled linearly from 22 fps at 512x384 gives ≤5 fps at 720p on the same (unnamed) GPU.
- **Per-user GPU classes.**
  - Data-center: one B200/GB200 per user is the realistic floor for a garment-conditioned 1-2B causal model at 720p/24-30 fps, after FP8/NVFP4 and kernel fusion. Two to four H100s per user without Blackwell-only formats.
  - Consumer: one RTX 5090 per user is plausible only with a SANA-Streaming-like 2B linear-attention model plus NVFP4 and a causal light decoder. A garment prefix would cost some of SANA's headroom between its 58 fps DiT and 24 fps end-to-end, because the VAE and decode stages dominate.
  - Mac (M1 Pro): no published real-time numbers. Expect it to be far below any of the above, given that FASHN VTON 1.5 takes 124 s per photo on this Mac (internal measurement in this project).
- **Cost.** Decart's $72 per user-hour list price is the benchmark (EST from $0.02/s). Self-hosting beats it per user only if a fully used B200-class GPU-hour costs less than that. GPU rental prices were not researched here.
- **Cheapest path that works today.** For a hobby or personal build on one 16-24 GB consumer GPU, the proven option is LiveMirror's design: image try-on keyframes at about 2-3 per second plus optical-flow warping. True per-frame generative try-on at 720p/30 fps is not shown on consumer hardware.

### Gaps
- No published measurement exists of any garment-conditioned streaming model at 720p.
- No users-per-GPU figure from Decart.
- No B200 or H100 numbers for SANA-Streaming at 720p with a reference image.
- GPU rental prices were not collected, so no $/user-hour for self-hosting is given.
