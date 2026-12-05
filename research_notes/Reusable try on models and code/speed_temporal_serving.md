# Faster keyframes, steadier keyframes, and free GPUs for a live demo (checked 5 Dec 2026)

Scope: open tools that cut per-keyframe latency for a ~1B MMDiT (FASHN VTON 1.5) on cheap GPUs (T4, L4, A10G, RTX 3090/4090); tools that keep successive AI keyframes consistent in a keyframe + warp mirror; browser-side (WebGPU) options; and free or near-free places to serve a live demo. This file adds to `research_notes/Own live video try on models/realtime_video_diffusion.md` and `build_and_serve_costs.md` and does not repeat their tables (StreamDiffusion/V2, StreamV2V, Self-Forcing speeds, LiveMirror, RunPod/Lambda prices, ZeroGPU/Colab basics). Labels: "EST" = my own arithmetic or estimate, with assumptions shown; "secondary" = aggregator or blog, not the primary page.

**Model facts that frame everything below (from the local upstream code and FASHN's page):**
- FASHN VTON 1.5 is a 972M-parameter MMDiT that "operates directly on RGB pixels instead of compressed latent space"; "the only spatial reduction is a 12×12 patch embedding"; output is 576×864; Apache-2.0. — [FASHN research](https://fashn.ai/research/vton-1-5)
- Config in the code: `input_shape=(864, 576)`, `hidden_size=1280`, `n_heads=10` (head dim 128), 8 double-stream + 16 single-stream blocks, `patch_size=12`, 4 patch-mixer blocks. Two image streams (person: 7 channels = noisy image + person + pose; garment: 4 channels). Attention is plain `torch.nn.functional.scaled_dot_product_attention`. — local `~/Drive/vton-upstream/fashn-vton-1.5/src/fashn_vton/tryon_mmdit.py`
- So each stream is 72×48 = 3,456 tokens and joint attention runs over **6,912 tokens** (EST from the config).
- **There is no VAE in FASHN 1.5.** The task brief says each keyframe "runs a VAE"; per FASHN's own page and the code, it does not. Tiny-VAE decoders only matter if a latent-space student or another model is adopted.

## 1. Inference acceleration for a ~1B DiT/MMDiT on cheap GPUs

### Takeaway
On a **T4** the menu is short: fp16 only (no bf16, no FP8), no official FlashAttention-2/3/4 and no official SageAttention, so the realistic wins are **TensorRT or torch.compile/AOTInductor + CUDA graphs** (TensorRT 10.x still supports SM 7.5), a better attention kernel from community Turing ports, and **fewer tokens** (lower resolution or token merging). Published end-to-end compile gains on DiTs are modest (**1.13–1.38x**). The big published speedups (2.4–3.6x) come from **FP8/INT4 on Ada/Hopper/Blackwell**, so moving from T4 to an **L4 or RTX 4090 (Ada)** unlocks more software speed than any T4 trick. **Step-caching methods (TeaCache, FBCache, MagCache, TaylorSeer, FasterCache, PAB) do not help a 1–2-step student**; their only reusable idea for us is *across keyframes*, not across steps.

### Cited Findings

**Where the time goes (EST, from the config above)**
- Linear-layer FLOPs per pass ≈ 6.5 TFLOP (8 double blocks × 2 streams × 3,456 tokens + 16 single blocks × 6,912 tokens, 12·d² weights per block, d = 1280). Attention FLOPs ≈ 4·N²·d × 24 blocks ≈ 5.9 TFLOP at N = 6,912. **Attention is roughly 45–50% of the transformer's compute**, so attention kernels and token count matter as much as GEMM speed. (EST; ignores patch-mixer and embedding cost.)
- The project's measured ~1 s per pass on a Kaggle T4 in fp16 therefore corresponds to about 12 TFLOPS achieved (EST). T4's datasheet fp16 tensor peak is 65 TFLOPS (my recollection of NVIDIA's datasheet, not re-checked this session), so there is headroom, but T4 is also power-capped.
- On a T4, bf16 is only emulated, so the teacher already runs in fp16. — local `distill/README.md`

**Compilers and runtimes**

| Tool | Measured result | GPU | Turing/T4? | Licence / status |
|---|---|---|---|---|
| torch.compile | FLUX.1-dev 13.843 s → 9.997 s (**1.38x**); Mochi 196.5 s → 149.9 s (1.31x) | A100-80GB | yes (Inductor/Triton) | BSD (PyTorch) — [ParaAttention README](https://github.com/chengzeyi/ParaAttention) |
| torch.compile (FLUX + LoRA) | 35.4 s → 31.2 s (**~1.13x**); with FP8 transformer + quantized T5 + compile: 32.3 s → 9.7 s | RTX 4090 | compile yes, FP8 no | [HF LoRA-fast blog](https://huggingface.co/blog/lora-fast) (via search summary) |
| flux-fast recipe (compile max-autotune + CUDA graphs + fused QKV + FA3 + TorchAO FP8 + AOTI) | **~2.5x** on FLUX.1-schnell and -dev; only FP8 is lossy | H100 | FA3/FP8 parts no | [PyTorch blog](https://pytorch.org/blog/presenting-flux-fast-making-flux-go-brrr-on-h100s/), code [huggingface/flux-fast](https://github.com/huggingface/flux-fast/) |
| Torch-TensorRT + FP8 (Model Optimizer) | "up to **2.4x** speedup over native PyTorch FP16" | HGX B200 | FP8 no | [NVIDIA blog](https://developer.nvidia.com/blog/double-pytorch-inference-speed-for-diffusion-models-using-torch-tensorrt/) |
| TensorRT 10.x | Support matrix 10.15.1 lists compute capability **7.5** (Turing) as supported; requirement "SM 7.5 or higher"; TensorRT 10.4 was the last for Volta. TensorRT-RTX does **not** include Turing by default | — | **yes** | [TRT 10.15.1 matrix](https://docs.nvidia.com/deeplearning/tensorrt/latest/getting-started/support-matrix-10/10.15.1.html), [support policies](https://docs.nvidia.com/deeplearning/tensorrt/latest/reference/support-policies.html), [TensorRT-RTX matrix](https://docs.nvidia.com/deeplearning/tensorrt-rtx/latest/getting-started/support-matrix.html) (via search summary) |
| stable-fast | README: "active development on stable-fast has been paused" | — | — | [stable-fast](https://github.com/chengzeyi/stable-fast) (via search summary) |
| OneDiff | No discontinuation notice found; recent activity unclear | — | — | [onediff](https://github.com/siliconflow/onediff) |

- Practical notes from flux-fast: remove CPU↔GPU syncs (e.g. `scheduler.set_begin_index(0)`), since each sync stalls compiled graphs; fuse QKV projections; use `fullgraph=True` and CUDA graphs. — [PyTorch blog](https://pytorch.org/blog/presenting-flux-fast-making-flux-go-brrr-on-h100s/)
- I found **no published TensorRT, ONNX Runtime or torch.compile benchmark of any DiT on a T4**. The only T4 TensorRT numbers found were for CNNs: FP16 TensorRT 1.8–2.2x over FP32 across batch sizes (not over fp16 PyTorch). — [DEEP-GAP arXiv](https://arxiv.org/html/2604.14552v1)

**Quantization**
- **SVDQuant / Nunchaku** (Apache-2.0 code): INT4 is "3.0× faster than the NF4 W4A16 baseline" on desktop and laptop RTX 4090; 3.6x smaller FLUX; "8.7× speedup over the 16-bit model" on a laptop 4090 (10.1x in another section), mostly from no longer offloading to CPU; NVFP4 on RTX 5090 is "3.1× faster than both BF16 and NF4". **20-series (Turing) INT4 support was added in v1.2.0 (12 Jan 2026)**, but no T4/20-series speed is published. Supported families: FLUX.1 (incl. Kontext), SANA, Qwen-Image(-Edit), Z-Image-Turbo; custom models go through DeepCompressor, with no statement that arbitrary MMDiTs are supported. — [nunchaku README](https://github.com/nunchaku-tech/nunchaku)
- **TorchAO float8** is gated to compute capability 8.9+ (Ada/Hopper and newer), so not T4 (7.5), A10G or RTX 3090 (8.6). — [search summary of TorchAO/PyTorch blog](https://pytorch.org/blog/pytorch-native-architecture-optimization/)
- **TorchAO int8 dynamic** (W8A8) on SDXL: 2.52 s → 2.43 s, a small gain; some layers must be excluded. — [Diffusers fast_diffusion tutorial](https://huggingface.co/docs/diffusers/v0.25.0/tutorials/fast_diffusion)
- An Ideogram paper (Jun 2026) reports naive "INT8" DiT paths are often *slower* on consumer Ampere because they quantize then dequantize back to bf16; a fused int8 GEMM gave only **~1.1x at 768 px on an RTX 3090**. — [arXiv 2606.12280](https://arxiv.org/html/2606.12280) (CC BY-NC-SA paper; via search summary)
- **bitsandbytes** (NF4/int8) is a memory tool; Nunchaku's 3.0x-over-NF4 figure shows NF4 is the slow baseline. FASHN in fp16 is ~1.9 GB of weights (EST), so memory is not our constraint.

**Attention kernels on Turing**
- **FlashAttention-2** supports "Ampere, Ada, or Hopper"; **FA3** is Hopper-only; **FA4** targets Hopper and Blackwell. Turing users are pointed to a separate **flash-attention-turing** repo with "a core subset of FlashAttention features". Licence BSD-3-Clause. — [flash-attention README](https://github.com/Dao-AILab/flash-attention)
- FlashAttention 1.x supported T4 but with "less speedup" because T4's SRAM is 64 KB. — [flash-attn PyPI (1.x README)](https://pypi.org/project/flash-attn-wheels) (via search summary)
- PyTorch SDPA's flash backend needs SM80; elsewhere SDPA falls back to the memory-efficient or math kernels. — [PyTorch blog](https://pytorch.org/blog/accelerating-large-language-models/), [SDPA tutorial](https://pytorch.org/tutorials/intermediate/scaled_dot_product_attention_tutorial) (via search summary). FASHN calls plain SDPA (local code), so on a T4 it is presumably running the memory-efficient kernel (EST; verify with a backend check).
- **SageAttention (official, Apache-2.0)** targets "Ampere, Ada and Hopper" plus Blackwell (SageAttention3); claims 2–5x over FlashAttention and "560T, 2.7x faster than FlashAttention2" on RTX 5090; CogVideoX1.5-5B on H20: 25'34'' with FA2 vs 12'07'' with SageAttention. Drop-in: `F.scaled_dot_product_attention = sageattn`, but the README recommends replacing attention only inside the DiT. Inputs must be fp16/bf16. — [SageAttention README](https://github.com/thu-ml/SageAttention)
- **SageAttention on Turing exists only in community builds**: a SageAttention-2.2-derived SM75 backend "tested on a Tesla T4" (per_warp quantization only; no FP8; masked attention falls back to SDPA) — [Redtash1 releases](https://github.com/Redtash1/Whl_Files/releases); an older "hacked for Turing" fork — [Ph0rk0z/SageAttention2](https://github.com/Ph0rk0z/SageAttention2); Windows wheels claiming sm75 — [Gitee fork](https://gitee.com/dfsfdsfds/SageAttention). No T4 speed numbers published. (all via search summary)

**Caching across denoising steps**
- Diffusers ships FirstBlockCache, MagCache, TaylorSeer, PAB, FasterCache, SeaCache and Text-KV cache. All reuse work **between successive denoising steps** of one image. MagCache's documented example is FLUX.1-schnell at **4 steps** with calibrated ratios; FirstBlockCache skips later blocks when early-block change is small. Custom models need `CacheMixin`, block registration and `cache_context` in the loop. — [Diffusers caching docs](https://huggingface.co/docs/diffusers/main/en/optimization/cache)
- FBCache on FLUX.1-dev (single L20): 26.36 s → 21.83 / 17.01 / 16.00 / 13.78 s at thresholds 0.06 / 0.08 / 0.10 / 0.12; "up to 2x". Few-step models are not discussed. — [ParaAttention README](https://github.com/chengzeyi/ParaAttention)
- TeaCache: Apache-2.0; FLUX support since 27 Dec 2024; the README gives no few-step or distilled-model results. — [TeaCache README](https://github.com/ali-vilab/TeaCache)

**Token merging and resolution**
- **ToMA** (ICML 2025, training-free): reduces SDXL/FLUX latency by 24%/23% when merging to 50% of tokens, with DINO Δ < 0.07; uses GPU-friendly local-window merging, because older ToMeSD/ToFu merges were GPU-inefficient. Stripe merging is incompatible with FLUX's RoPE; tile variant works. Code at github.com/WenboLuu/ToMA (licence not checked). — [ToMA arXiv v3](https://arxiv.org/html/2509.10918v3)

### Inferences
- **Caching at 1–2 steps: no.** With one step there is no previous step to reuse; with two, skipping one *is* the 1-step model. Distillation has already captured what step caching would. Drop TeaCache/FBCache/ToCa/DuCa/TaylorSeer from the plan.
- **The cheapest real T4 wins, in order (EST, untested on FASHN):**
  1. Export the student (LoRA merged) to **TensorRT fp16** or `torch.export` + AOTInductor with CUDA graphs. Expect roughly 1.2–1.6x, based on the 1.13–1.38x compile results plus CUDA-graph launch savings at batch 1.
  2. Replace SDPA in the 24 blocks with a Turing attention kernel (flash-attention-turing or a community SageAttention SM75 build). Attention is ~half the FLOPs here, so a 2x faster kernel would cut the pass by up to ~25%. Unmeasured; correctness risk with community builds.
  3. Fewer tokens. Training the student at **576×384** (1,536 tokens per stream, 3,072 joint) would cut linear FLOPs ~2.25x and attention ~5x, about 3x overall (EST), at a quality cost the teacher-at-864 targets could partly hide (upsample in the browser). Token merging (ToMA) is the training-free alternative but only gave ~23% on FLUX.
- **Garment-stream reuse.** The garment is fixed for a whole session. In a 1-step student the timestep is also fixed, so the garment stream's *input* to block 1 is constant and its first-block K/V could be computed once per session. Later blocks mix in person tokens via joint attention, so full reuse would be an approximation needing training (design idea; nothing published for FASHN).
- **Hardware matters more than T4 tricks.** L4 and RTX 4090 are Ada (sm 8.9), so TorchAO FP8, official SageAttention2 and FlashAttention-2 all apply there. On the existing LiveMirror measurement (FASHN at ~0.23 s per step on an RTX 4080, from the prior notes), a 1-step student on a 4090 plus FP8 + compile plausibly lands near or under 0.15 s per keyframe (EST).
- **Nunchaku INT4 is not a quick win for FASHN.** It needs a DeepCompressor port of a custom MMDiT, its headline speedups come from avoiding offload (which FASHN never needs) and from Ada/Blackwell, and no Turing speed is published.

### Gaps
- No measured DiT numbers on a T4 for TensorRT, ORT, torch.compile, int8 or community SageAttention builds. A 30-minute Kaggle benchmark of FASHN (SDPA backend check, compile, TensorRT fp16) would settle it.
- flash-attention-turing's own benchmark and licence were not fetched.
- xFormers' current Turing support was not checked.
- ToCa/DuCa, FasterCache and TaylorSeer papers were not opened (not needed given the 1–2-step conclusion).
- ToMA's code licence was not checked.

## 2. Faster preprocessing: pose, tiny decoders, pixel-space shortcuts

### Takeaway
FASHN is pixel-space, so there is **no VAE to shrink**. The real preprocessing cost per keyframe is **DWPose (a YOLOX detector plus an RTMPose-style whole-body model)**, which the server runs on the CPU unless the device is CUDA. Run it on the GPU via ONNX Runtime's CUDA/TensorRT provider, or skip the detector by using the browser's MediaPipe box, or skip server pose entirely by sending MediaPipe keypoints and drawing the pose map server-side (the student would need to learn that pose style). RTMPose-class models run at hundreds of fps on a Turing-class GPU, so pose should cost milliseconds, not hundreds of them.

### Cited Findings
- Local code: "DWPose (ONNX) and the human parser run on the CPU unless the device is CUDA, as upstream does." — local `vton-server/runner.py`
- FASHN feeds pose keypoints as a single-channel grayscale image concatenated to the inputs and needs no masks at inference. — [FASHN research](https://fashn.ai/research/vton-1-5)
- **RTMPose-m:** 75.8% AP on COCO with "90+ FPS on an Intel i7-11700 CPU and 430+ FPS on an NVIDIA GeForce GTX 1660 Ti GPU" (a Turing card). — [RTMPose arXiv](https://arxiv.org/abs/2303.07399v2) (via search summary)
- **RTMO-l** (one-stage, no separate detector): 74.8% AP on COCO val2017 at 141 FPS on one V100 (a secondary summary says with TensorRT FP16). It matches RTMPose-m/l accuracy and is faster in multi-person scenes. — [RTMO arXiv](https://arxiv.org/html/2312.07526v2) (via search summary)
- **rtmlib** (Apache-2.0 code) runs RTMPose, RTMO, RTMW, DWPose and ViTPose through onnxruntime, OpenCV or OpenVINO (TensorRT mentioned). Whole-body AP: DWPose 48.5 (t) to 66.5 (l, 384×288); RTMW-l 70.1 at 384×288. It warns some weights were trained on non-commercial datasets such as COCO-WholeBody. It publishes no fps. — [rtmlib README](https://github.com/Tau-J/rtmlib)
- **Tiny autoencoders** (for latent models only): TAESD has 1.22M-parameter encoder and decoder versus 34.2M/49.5M for the SD VAE; variants exist for SDXL, SD3 (TAESD3), FLUX.1 (TAEF1), FLUX.2 (TAEF2), SANA, Qwen-Image, and TAEHV for Wan/Hunyuan/LTX-2. It "tends to fudge fine details", and for video it "generates new details for each frame so the results will flicker a bit". MIT licence. — [taesd README](https://github.com/madebyollin/taesd)

### Inferences
- **DWPose on the GPU is the first fix.** If the T4 server runs it on Kaggle's 4 CPU cores, it may cost more than the GPU pass. On CUDA, RTMPose-class models take single-digit milliseconds (EST from 430 fps on a 1660 Ti).
- **Skip the YOLOX detector.** DWPose is top-down: detector, then pose. The browser already has MediaPipe pose, so send the person box with the keyframe and run only the pose model on the crop.
- **Pose from the browser (pixel-space shortcut).** MediaPipe's keypoints could be redrawn server-side in DWPose's style. The face and hand points differ (BlazePose has 33 points, DWPose 133), so the student should be trained on the remapped style. This removes all server pose work.
- **Licence check:** DWPose/RTMW weights trained on COCO-WholeBody carry the non-commercial caveat rtmlib warns about. FASHN's own pipeline already depends on DWPose, so this risk exists today.
- **A tiny VAE is irrelevant unless the project switches to a latent model.** If it ever does (e.g. a FLUX.2-klein-class base), TAEF1/TAEF2 decoders are the drop-in, with the detail and flicker costs above.

### Gaps
- No measured DWPose wall time on this server (CPU vs CUDA) in the sources; the project should time it.
- No published comparison of try-on quality with MediaPipe-derived versus DWPose pose maps.
- RTMO and RTMPose were never benchmarked on the same GPU in the sources found.

## 3. Temporal stability between AI keyframes from a live camera

### Takeaway
The video-model systems (StreamDiffusionV2, Self-Forcing, StreamV2V) need video training or per-frame generation and do not drop into a keyframe + warp mirror. The parts that do transfer are cheap:
- a **fixed noise seed per session** (LiveMirror already does this);
- a **similarity gate** that skips a keyframe when the camera barely changed (StreamDiffusion's Stochastic Similarity Filter idea);
- **cross-fades** (already in place);
- optionally, StreamV2V-style **reuse of the previous keyframe's attention K/V**, which is training-free but costs extra attention and was incompatible with TensorRT in the official code.

**Flow-warped noise** (Go-with-the-Flow) is the principled next step, but its official repo was empty when checked. For optical flow, NeuFlow v2 (Apache-2.0) and SEA-RAFT (BSD-3) are the fast, permissive models; neither has a published in-browser run.

### Cited Findings
- **StreamDiffusion**: Stochastic Similarity Filter (skip processing when the input frame is similar to the last) plus the pipeline "reduces the energy consumption by 2.39x on one RTX3060 and 1.99x on one RTX4090"; Stream Batch ~1.5x; Residual CFG up to 2.05x; up to 91.07 fps img2img on an RTX 4090. — [StreamDiffusion arXiv](https://arxiv.org/abs/2312.12491)
- **StreamV2V's feature bank** extends self-attention with stored keys and values from past frames to stop flicker. A June 2026 preprint reports that in the official code the feature bank and TensorRT cannot be combined (raises NotImplementedError), and that the 20 fps A100 TensorRT figure is with the bank off. — [StreamV2V arXiv](https://arxiv.org/pdf/2405.15757), [DreamLite-stream arXiv](https://arxiv.org/pdf/2606.05981) (via search summary; single source)
- StreamDiffusionV2 says Daydream/TouchDesigner-style image-diffusion pipelines show "poor temporal consistency" (flicker and drift). — [StreamDiffusionV2 arXiv](https://arxiv.org/html/2511.07399v2) (via search summary)
- **Go-with-the-Flow** (CVPR 2025 Oral): replaces random noise with noise warped along optical flow, using a noise-warping algorithm "fast enough to run in real time" that keeps the noise Gaussian; the paper says code and checkpoints are on GitHub. — [CVPR page](https://openaccess.thecvf.com/content/CVPR2025/html/Burgert_Go-with-the-Flow_Motion-Controllable_Video_Diffusion_Models_Using_Real-Time_Warped_Noise_CVPR_2025_paper.html), [arXiv 2501.08331](https://arxiv.org/abs/2501.08331). The `Eyeline-Research/Go-with-the-Flow` repo page showed "This repository is empty" on 5 Dec 2026; a newer org name (VGenAI-Netflix-Eyeline-Research) appears on Hugging Face. — [GitHub](https://github.com/Eyeline-Research/Go-with-the-Flow), [HF papers](https://huggingface.co/papers/2501.08331)
- **NeuFlow v2**: "over 20 FPS on 512x384 resolution images on a Jetson Orin Nano", "10x-70x speedups" with accuracy similar to state-of-the-art methods; Apache-2.0; no ONNX/TensorRT export notes in the README. — [arXiv 2408.10161](https://arxiv.org/abs/2408.10161), [repo](https://github.com/neufieldrobotics/NeuFlow_v2)
- **SEA-RAFT**: "at least 2.3x faster than existing methods"; 3.69 EPE on Spring (22.9% lower than the best published); best cross-dataset generalisation on KITTI and Spring; BSD-3-Clause; no fps or export notes in the README. — [arXiv 2405.14793](https://arxiv.org/abs/2405.14793), [repo](https://github.com/princeton-vl/SEA-RAFT)
- From the prior notes: LiveMirror's keyframe switches flicker at 8.4 grey levels against 2.1 for warp-only frames; it uses a fixed seed per person, a 6-frame cross-fade and CPU OpenCV DIS flow (RAFT-small fell to ~7 fps). — [LiveMirror](https://arxiv.org/html/2611.30461v1)

### Inferences
- **Practical for our keyframe + warp mirror, in order of effort:**
  1. *Fixed noise per session* (zero cost). With a 1-step rectified-flow student, the same noise plus similar inputs gives similar outputs, which shrinks the switch pop.
  2. *Similarity gate* (cheap). Compare the new camera crop or pose to the one behind the last keyframe; if it barely moved, skip the request. This saves GPU time (important on quota-limited free GPUs) and removes needless pops.
  3. *Pop-aware blending* (cheap, browser). Lengthen the cross-fade when the new keyframe differs a lot inside the garment mask, and shorten it when the person has moved, since a stale image is worse then.
  4. *Previous-keyframe K/V injection* (training-free, medium). StreamV2V's idea ported to FASHN's joint attention: append cached K/V of the last keyframe's person tokens. That costs about +50% attention tokens (EST), so roughly +25% per pass, which undercuts the speed goal, and it blocks a simple TensorRT export.
  5. *Flow-warped noise* (medium–high). Warp the session noise by the camera motion so the noise "sticks" to the body. It needs a flow source and probably student training with warped noise. Not shown on an image try-on model.
- **Not practical for keyframes:** Self-Forcing, StreamDiffusionV2, LiveVVT-style causal video students. They replace the keyframe + warp design rather than stabilise it (stage two of the earlier report).
- **Optical flow vs the current pose-and-segmentation warp:** the mirror warps by MediaPipe pose and segmentation. Dense flow would handle cloth folds and torso turns better. In the browser, NeuFlow v2 (Apache-2.0, ~20 fps at 512×384 on a Jetson Orin Nano) is the most plausible candidate to export to ONNX and run on WebGPU, but nobody has published that run.

### Gaps
- No public in-browser (ORT Web / WebGPU / TF.js) run of RAFT, SEA-RAFT, NeuFlow v2 or MemFlow with fps. MemFlow was not checked.
- Go-with-the-Flow code licence and noise-warp speed could not be verified (empty repo page). "How I Warped Your Noise" (ICLR 2024) was not opened.
- No paper measures keyframe-switch flicker with fixed versus random seeds on a distilled try-on model.

## 4. Browser-side: what can run on the user's GPU via WebGPU

### Takeaway
ONNX Runtime Web's WebGPU backend is production-ready, and Transformers.js and Google's LiteRT.js run vision models on WebGPU. But published *frame rates* for webcam-rate vision models are scarce: about 100 ms per background-removal pass on an M3 Max is the one concrete number found. MediaPipe (already used) remains the proven real-time path. A tiny decoder is moot for a pixel-space model. **Optical flow in the browser is the most useful WebGPU addition, and it is unproven.**

### Cited Findings
- ONNX Runtime Web's WebGPU execution provider left experimental status in 1.17; import from `onnxruntime-web/webgpu`. A background-removal model runs about **100 ms per image on an Apple M3 Max** with WebGPU after the first run, reported as 20x faster than the earlier path. — [img.ly blog](https://img.ly/blog/browser-background-removal-using-onnx-runtime-webgpu/)
- Transformers.js v3 (`@huggingface/transformers`; v2 has no WebGPU) has a **real-time webcam depth demo with Depth Anything V2**, but no published fps. — [HF Space](https://huggingface.co/spaces/Xenova/webgpu-realtime-depth-estimation/blob/main/index.html) (via search summary)
- Google's **LiteRT.js** claims "5-60x speedup compared to standard CPU execution" on GPU (vendor claim). — [Google Developers Blog](https://developers.googleblog.com/litertjs-googles-high-performance-web-ai-inference/) (via search summary)
- **optical-flow-web**: a work-in-progress Farnebäck flow in WebGL, with WebGPU "next", aimed at feeding in-browser networks. — [Volcomix/optical-flow-web](https://github.com/Volcomix/optical-flow-web)
- TAESD-class decoders are ~1.2M parameters (see section 2), small enough for any browser runtime, but irrelevant for FASHN.

### Inferences
- **Worth moving to the browser:** pose keypoints and person box (already MediaPipe; send them to the server, see section 2), the similarity gate (section 3), and possibly dense flow for the warp.
- **Not worth moving:** the 972M MMDiT itself. At ~12 TFLOP per pass (EST) it would take seconds per keyframe even on a strong laptop GPU via WebGPU.
- A classical GPU flow (Farnebäck or DIS in WebGL/WebGPU shaders) is the low-risk route. LiveMirror got good results with CPU DIS. A learned flow (NeuFlow v2 via ORT Web WebGPU) is the higher-quality, unproven route.

### Gaps
- No measured fps found for segmentation, depth or flow models on ORT Web / Transformers.js WebGPU at webcam resolution on typical laptops (Intel/AMD iGPU, M1).
- WebNN status was not researched.

## 5. Free or near-free GPU serving for a live demo

### Takeaway
- **Best free fit for a short public demo: Hugging Face ZeroGPU.** It is half an RTX Pro 6000 Blackwell (48 GB), Gradio only, with AoT compile but no `torch.compile`. Quota is charged to each *visitor* (2 min/day anonymous, 5 min/day free, 40 min/day PRO), and a FastRTC webcam-streaming demo on ZeroGPU exists. At ~0.3–0.5 s of GPU per keyframe and 2–3 keyframes per second, a free visitor gets about 5 minutes of live mirror per day (EST).
- **Best near-free fit for an always-reachable endpoint: Modal.** It gives $30/month of credit (about 55 T4-hours or 40 L4-hours) and supports HTTP, websockets and WebRTC, but has cold starts.
- **Kaggle and Colab** suit training, not public serving. Colab bans it outright; Kaggle's terms are unclear, and community ngrok tunnels exist.
- **SageMaker Studio Lab** closed to new users.

### Cited Findings
- **ZeroGPU** (HF docs, fetched 5 Dec 2026):
  - Hardware is "Half NVIDIA RTX Pro 6000 Blackwell", 48 GB (`large`, default), or a full card with 96 GB (`xlarge`, 2x quota).
  - Daily quota: unauthenticated 2 min, free 5 min, PRO/Team 40 min, Enterprise 60 min; PRO can buy more at $1 per 10 minutes. It resets 24 h after first use, and remaining quota sets queue priority.
  - Gradio SDK only; PyTorch 2.8–2.13; default 60 s per `@spaces.GPU` call (configurable, and shorter durations get better queue priority).
  - No `torch.compile`, but AoT compilation is supported (torch 2.8+).
  - Free accounts (verified, older than 30 days) can host 2 ZeroGPU Spaces; PRO can host 10.
  - Source: [ZeroGPU docs](https://huggingface.co/docs/hub/spaces-zerogpu)
- A Hugging Face staff Space runs **FastRTC webcam streaming** with a persistent `AsyncStreamHandler` described as suited to "environments like ZeroGPU", with `time_limit=120` per stream. No latency figures are given. — [multimodalart/fast-rtc-video-streaming commit](https://huggingface.co/spaces/multimodalart/fast-rtc-video-streaming/commit/c551a632e7dea5d95a85bfe53e33c97ce33a1ef4)
- Hugging Face and Cloudflare partnered to provide TURN for FastRTC on Spaces. — [HF blog](https://huggingface.co/blog/fastrtc-cloudflare) (title only, via search)
- **Modal** (fetched 5 Dec 2026):
  - Per-second prices: T4 $0.000150 (≈$0.54/h), L4 $0.000206 (≈$0.74/h), A10 $0.000275 (≈$0.99/h), L40S ≈$1.99/h, A100-80GB ≈$2.69/h, H100 ≈$4.29/h.
  - The Starter plan includes "$30 / month free credits" with 10-GPU concurrency; startup credits are mentioned (no amount); academics get "up to $10k".
  - Source: [Modal pricing](https://modal.com/pricing)
  - Modal has official WebRTC webcam examples (YOLO, FastRTC). — [Modal webrtc_yolo](https://modal.com/docs/examples/webrtc_yolo), [Modal fastrtc example](https://modal.com/docs/examples/fastrtc_flip_webcam)
- **Kaggle:**
  - About 30 GPU-hours per week (described as dynamic, sometimes 30–41) with T4 x2 or P100 (secondary).
  - Session caps are reported inconsistently: 12 h versus 9 h for GPU (secondary). The project's own notebook notes saved runs of up to 12 hours with no browser open (local `distill/README.md`).
  - Community guides run ngrok-tunnelled Ollama and Fooocus/Gradio servers from Kaggle; no Kaggle rule against tunnels was found, but the terms were not fully read.
  - Sources: [aicreditmart (secondary)](https://aicreditmart.com/ai-credits-providers/kaggle-free-gpu-tpu-30-hours-week-access-guide-2026/), [Medium guide](https://medium.com/data-science-collective/create-a-remote-llm-server-using-kaggle-notebooks-and-ollama-acb299ead1e5), [Kaggle terms](https://kaggle.com/terms)
- **Colab** forbids "media serving, or other web service offerings not related to interactive compute", and on free tiers forbids working mainly through a web UI. — [Colab FAQ](https://research.google.com/colaboratory/faq.html) (from the prior notes)
- **SageMaker Studio Lab:** 4 GPU-hours per day on a T4 for existing accounts; new-customer access closed **30 Jul 2026** (secondary blogs, not AWS). — [aicreditmart (secondary)](https://aicreditmart.com/ai-credits-providers/amazon-sagemaker-studio-lab-free-ml-environment-guide-2026/)

### Inferences
- **ZeroGPU live-loop design (EST, untested):**
  - Calling `@spaces.GPU` once per keyframe would add allocation and queue overhead to every frame. Better to hold one GPU call per stream (up to ~60–120 s, as in the FastRTC demo) that serves keyframes from a queue, then re-acquire.
  - A visitor's quota limits session length, not frame rate. Five free minutes per day is enough for a "try it" demo, not a product.
  - Blackwell hardware means official SageAttention2/3, FP8/NVFP4 and FA4 all apply there, unlike on the T4.
  - It must ship as a Gradio Space, which means a second front end beside the extension's own API.
- **Modal for the extension's own API:**
  - $30/month is about 55 h of T4 or 40 h of L4 (arithmetic). That covers hundreds of 7.8-minute sessions at 50% utilisation, but every cold start is seconds to tens of seconds (prior notes).
  - Keeping one L4 warm all month (~$534) far exceeds the credit, so a demo would cold-start on first use and stay warm only during a session window.
- **Kaggle as a demo server is risky:** quota is weekly, sessions end, the URL changes per run, and the terms are unconfirmed. Use it only for private testing by the owner.
- **Per-user GPU need at our target:** one 1-step keyframe at ~0.3–0.5 s every 0.33–0.5 s keeps one T4 almost fully busy per user. An L4 or 4090 with FP8 could plausibly serve 2–3 users (EST).

### Gaps
- Lightning AI's pricing page returned 403, so its free tier and serving rules are unchecked.
- Not researched or not found: Paperspace's current free tier, SaladCloud prices and websocket support on its Container Gateway, and Vast.ai/RunPod sign-up credits (RunPod's $1,000 startup program is in the prior notes, secondary).
- ZeroGPU per-call overhead, and whether quota is charged by declared duration or actual time, are not published.
- Kaggle's terms on tunnels or serving were not read in full.
- University programmes (NVIDIA academic grants, Modal's academic credits beyond the "up to $10k" line, NAIRR-style allocations) were not checked for eligibility.
