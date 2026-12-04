# Open-weight IMAGE virtual try-on models: accuracy, speed, licences, and per-frame/keyframe use on a live webcam (as of 4 Dec 2026)

Context for the reader: our current model is FASHN VTON 1.5 (Apache-2.0), 124 s per image on a MacBook M1 Pro at 15 steps with guidance. Target is "close to Decart Lucy VTON live video try-on".
Dating: arXiv IDs 26xx.xxxxx are 2026 papers. Items from 2023-2025 are marked "(older)". Licences were checked live on 4 Dec 2026 with the Hugging Face API (`cardData.license`) and the GitHub API / LICENSE files.

## 1. Which open image try-on models are best in 2025-2026 (base, size, licence, benchmarks, published speed)?

### Takeaway
On published VITON-HD / DressCode numbers, the most accurate open image models are FitDiT (SD3-based, non-commercial), Leffa (SD1.5-based, MIT code and weights) and the one-step DirectTryOn (SD3-Medium teacher, 2026, release unclear). CatVTON and IDM-VTON come next, and OOTDiffusion and StableVITON trail. FASHN VTON 1.5 (972M, pixel-space MMDiT, Apache-2.0, Jan 2026) has no published FID/KID/SSIM/LPIPS. Still, it is one of only two dedicated try-on models with code and weights that are clearly commercial-friendly; Leffa is the other. An independent 2026 paper calls it the strongest open model it could run on a 16 GB GPU.

### Cited Findings

**Comparison table (sources in the per-model bullets below; "n/p" = not published)**

| Model (date) | Base / params | Code licence | Weights licence | Commercial? | VITON-HD unpaired FID / KID (self-reported) | Published speed |
|---|---|---|---|---|---|---|
| FASHN VTON 1.5 (Jan 2026) | Own pixel-space MMDiT, trained from scratch, 972M | Apache-2.0 | Apache-2.0 | Yes | n/p | ~5 s on H100 (vendor); 1.82 s at 8 steps, 576x864, RTX 4080 (LiveMirror) |
| Leffa (Dec 2024, older) | SD1.5, params n/p | MIT | MIT (HF tag) | Code and weights yes; check SD1.5 base and dataset terms | 8.52 / 0.32 | ~6 s on A100 (authors) |
| FitDiT (Nov 2024, older) | Customised SD3 MM-DiT, params n/p | CC BY-NC-SA 4.0 | CC BY-NC-SA 4.0 | No | 8.20 / 0.34 | 4.57 s, 1024x768, 25 steps, fp16, GPU not named |
| DirectTryOn (May 2026) | SD3-Medium MMDiT teacher, distilled to 1 step, params n/p | Release not stated | Release not stated | Unknown | 8.59 / 0.56 (768x1024) | 0.48 s, 1 step, on an Alibaba "PPU-810E" accelerator |
| CatVTON (2024, older) | SD1.5 inpainting; LiveMirror fine-tuned its 49.6M self-attention params | not re-checked (GitHub repo moved) | CC BY-NC-SA 4.0 | No | 9.02 / 1.09 (in Leffa's table) | 7.87 s (1024x768, 25 steps, FitDiT table); ~11 s A100 (FASHN blog) |
| IDM-VTON (2024, older) | n/p here; weights ~29 GB (LiveMirror) | CC BY-NC-SA 4.0 | CC BY-NC-SA 4.0 | No | 9.84 / 1.12 (Leffa table) | 9.99 s (FitDiT table); ~17 s A100 (FASHN blog) |
| OOTDiffusion (2024, older) | n/p here | CC BY-NC-SA 4.0 | CC BY-NC-SA 4.0 | No | 12.41 / 4.68 (Leffa table) | 8.51 s (FitDiT table); ~46 s L40S (FASHN blog) |
| StableVITON (2024, older) | n/p here | CC BY-NC-SA 4.0 (README) | no HF licence tag | No | 9.59 / 1.45 (FitDiT table) | 6.23 s (FitDiT table) |
| OmniTry (2025, older) | LoRA on FLUX.1-Fill-dev | Apache-2.0 | Apache-2.0 LoRA, but base is FLUX.1-dev Non-Commercial | No, in practice | n/p here | needs ≥28 GB VRAM in bf16 |
| Any2anyTryon (2025, older) | FLUX.1-dev | no LICENSE file | no HF licence tag | No in practice (FLUX.1-dev base) | 9.29 / 1.22 (DirectTryOn's eval) | 61.65 s at 30 steps (DirectTryOn's eval) |

**FASHN VTON 1.5**
- MMDiT with 8 double-stream, 16 single-stream and 4 patch-mixer blocks. Works directly on RGB pixels with a 12x12 patch embedding, so there is no VAE latent. Maskless at inference. Pose keypoints are given as grayscale images, and there are category embeddings for tops, bottoms and one-pieces. — [FASHN research page](https://fashn.ai/research/vton-1-5)
- 972M parameters, output 576x864, "~5 seconds on an H100". Trained from scratch on 18M masked pairs, then on a 50/50 mix with 4M synthetic triplets. No quantitative benchmarks or comparisons with CatVTON, Leffa or others are published, and the paper is "coming soon". — [FASHN research page](https://fashn.ai/research/vton-1-5)
- The GitHub LICENSE file is the plain Apache-2.0 text, and the HF weights are tagged apache-2.0. Weights are stored in bf16, which is used on Ampere+ GPUs; on older hardware or CPU they are converted to float32. MPS is not mentioned. — [GitHub](https://github.com/fashn-AI/fashn-vton-1.5); [HF](https://huggingface.co/fashn-ai/fashn-vton-1.5)
- A mirror of the model card lists sampling steps 20 = fast, 30 = balanced (default), 50 = quality, "~8GB VRAM" and ~5 s on an H100. This comes from a secondary mirror, not the official page. — [mirror of HF card](https://cloudfare-proxy.pages.dev/fashn-ai/fashn-vton-1.5)
- LiveMirror (Nov 2026) calls FASHN VTON 1.5 "the strongest open model we could run on 16 GB". On an RTX 4080 at 576x864 it measured 1820 ms per generation at 8 steps, and 8.5 s per image in its quality evaluation (20 steps, guidance 1.5). Self-paired LPIPS on VITON-HD: FASHN 0.116 vs CatVTON base 0.130. FASHN's trouser-failure rate on Indian ethnic wear was 54% / 40% (Atlas / IndoFashion). — [LiveMirror, arXiv 2611.30461](https://arxiv.org/abs/2611.30461)

**Leffa (CVPR 2025; released Dec 2024)**
- Built on SD1.5, trained at 512x384 and then 1024x768. — [Leffa paper](https://arxiv.org/abs/2412.08486)
- VITON-HD, paired FID / KID / SSIM / LPIPS = 4.54 / 0.05 / 0.899 / 0.048; unpaired FID / KID = 8.52 / 0.32. — [Leffa paper](https://arxiv.org/abs/2412.08486)
- DressCode (all categories), paired 2.06 / 0.07 / 0.924 / 0.031; unpaired 4.48 / 0.62. — [Leffa paper](https://arxiv.org/abs/2412.08486)
- The same table gives CatVTON on VITON-HD as 5.42 / 0.41 / 0.870 / 0.057 (unpaired 9.02 / 1.09) and IDM-VTON as 5.76 / 0.73 / 0.850 / 0.063 (unpaired 9.84 / 1.12). — [Leffa paper](https://arxiv.org/abs/2412.08486)
- Code is MIT. The authors say "generating an image in 6 seconds (on A100)", fp16 by default. — [Leffa GitHub](https://github.com/franciszzj/Leffa)
- The HF weights are tagged MIT. — [HF](https://huggingface.co/franciszzj/Leffa)
- FASHN's 2026 guide adds that the VITON-HD and DressCode training-data terms still apply. — [FASHN blog](https://fashn.ai/blog/comparing-the-top-4-open-source-virtual-try-on-viton-models)

**FitDiT (Nov 2024)**
- A customised SD3 with MM-DiT GarmentDiT and DenoisingDiT. Dropping the text encoders saves about 72% of parameters. Results at 1024x768. — [FitDiT paper](https://arxiv.org/abs/2411.10499)
- VITON-HD: SSIM 0.8985, LPIPS 0.0661, paired FID / KID 4.73 / 0.19, unpaired FID / KID 8.20 / 0.34. — [FitDiT paper](https://arxiv.org/abs/2411.10499)
- DressCode: SSIM 0.9259, LPIPS 0.0431, paired FID 2.64, unpaired FID 4.73. — [FitDiT paper](https://arxiv.org/abs/2411.10499)
- Timing table, all at fp16, 1024x768, 25 steps, GPU not named:

  | Model | Time | VRAM |
  |---|---|---|
  | FitDiT | 4.57 s | 19.6 GB |
  | StableVITON | 6.23 s | 11.0 GB |
  | CatVTON | 7.87 s | 8.4 GB |
  | OOTDiffusion | 8.51 s | 9.0 GB |
  | IDM-VTON | 9.99 s | 19.5 GB |

  — [FitDiT paper](https://arxiv.org/abs/2411.10499)
- Licence is CC BY-NC-SA 4.0. — [GitHub LICENSE](https://github.com/BoyuanJiang/FitDiT); [HF](https://huggingface.co/BoyuanJiang/FitDiT)

**Benchmark numbers conflict between papers.** Each paper reran the baselines under its own protocol.
- CatVTON VITON-HD paired FID: 5.42 in Leffa's table, 6.14 in FitDiT's (1024x768). — [Leffa](https://arxiv.org/abs/2412.08486); [FitDiT](https://arxiv.org/abs/2411.10499)
- Under DirectTryOn's protocol (768x1024, 30 steps), unpaired VITON-HD FID / KID were:
  - Leffa 9.38 / 0.92 (vs the self-reported 8.52 / 0.32)
  - CatVTON 9.40 / 1.27
  - OOTDiffusion 9.02 / 0.63
  - Any2anyTryon 9.29 / 1.22
  - DirectTryOn 8.59 / 0.56

  — [DirectTryOn](https://arxiv.org/abs/2605.12939)

**Licences of the older academic models**
- CatVTON weights: CC BY-NC-SA 4.0. — [HF](https://huggingface.co/zhengchong/CatVTON)
- IDM-VTON: CC BY-NC-SA 4.0 for both code and weights. — [GitHub](https://github.com/yisol/IDM-VTON); [HF](https://huggingface.co/yisol/IDM-VTON)
- OOTDiffusion: CC BY-NC-SA 4.0. — [GitHub](https://github.com/levihsu/OOTDiffusion)
- StableVITON: the README says "Licensed under the CC BY-NC-SA 4.0 license". — [GitHub](https://github.com/rlawjdghek/StableVITON)
- OmniTry: the LoRA and code are Apache-2.0, but it requires FLUX.1-Fill-dev and at least 28 GB VRAM in bf16. — [OmniTry README](https://github.com/Kunbyte-AI/OmniTry); [HF](https://huggingface.co/Kunbyte/OmniTry)
- FLUX.1-Fill-dev itself is under the FLUX.1 [dev] Non-Commercial License. — [FASHN blog](https://fashn.ai/blog/comparing-the-top-4-open-source-virtual-try-on-viton-models)
- Any2anyTryon: its scripts load `black-forest-labs/FLUX.1-dev`, and neither the GitHub repo nor the HF repo carries a licence file or tag. — [GitHub](https://github.com/logn-2024/Any2anyTryon); [HF](https://huggingface.co/loooooong/Any2anyTryon)

**FASHN's own comparison (Oct 2026 update; FASHN is a commercial vendor)**
- Tested 3 models in June 2025. Speeds: CatVTON ~11 s on A100, IDM-VTON ~17 s on A100, OOTDiffusion ~46 s on L40S. CatVTON was the strongest overall for garment shape and the fastest; IDM-VTON had the best textures and colours. — [FASHN blog](https://fashn.ai/blog/comparing-the-top-4-open-source-virtual-try-on-viton-models)
- The results are qualitative (best of 4 runs), with no metrics. FitDiT and Voost are called not usable for real open-source deployment. — [FASHN blog](https://fashn.ai/blog/comparing-the-top-4-open-source-virtual-try-on-viton-models)
- Recommendation: FASHN 1.5 for commercial self-hosting. — [FASHN blog](https://fashn.ai/blog/comparing-the-top-4-open-source-virtual-try-on-viton-models)

**Other 2026 items**
- An Oct 2026 licence list of open try-on models exists. I saw only its title and did not fetch it. — [XQ0820/open-virtual-try-on-models](https://github.com/XQ0820/open-virtual-try-on-models)
- OpenVTON-Bench (Jan 2026, v5 Oct 2026) is a 100K-pair benchmark up to 1536x1536. Its abstract argues that a SAM3-based metric tracks human rankings better than SSIM (Kendall τ 0.833 vs 0.611), and it publishes no per-model scores in the abstract. — [arXiv 2601.22725](https://arxiv.org/abs/2601.22725)

### Inferences
- **Accuracy ranking on the classic metrics:** FitDiT ≈ Leffa ≈ DirectTryOn > CatVTON ≈ IDM-VTON > StableVITON ≈ OOTDiffusion. Gaps between papers' reruns (e.g. Leffa 8.52 vs 9.38 unpaired FID) are as large as the gaps between models. So VITON-HD FID differences under about 1 point should not drive the decision.
- **Commercially usable dedicated try-on models:** only FASHN VTON 1.5 (Apache-2.0) and Leffa (MIT; check the SD1.5 base licence and dataset terms). Everything else in the table is non-commercial, either directly or through its FLUX.1-dev base.
- **FASHN 1.5 has no standard metrics.** A team that needs a number will have to run VITON-HD / DressCode itself. LiveMirror's self-paired LPIPS (0.116 vs CatVTON 0.130) is the only independent quantitative signal found.

### Gaps
- FASHN VTON 1.5: no published FID/KID/SSIM/LPIPS and no arXiv paper yet. The steps behind the "~5 s on H100" figure are not stated on the official page.
- Total parameter counts were not confirmed in this pass for CatVTON, Leffa, IDM-VTON, OOTDiffusion, StableVITON, FitDiT or DirectTryOn.
- Base models were not re-verified for IDM-VTON (commonly described as SDXL-based), OOTDiffusion and StableVITON (commonly SD1.5).
- CatVTON's GitHub licence could not be re-checked because the repo path `Zheng-Chong/CatVTON` returns 404 via the API. The HF weights licence was confirmed.
- DirectTryOn's code and weights release, and its licence, are not stated. It is built from SD3 Medium, whose own licence terms would apply.
- Tstars-Tryon 1.0 (Apr 2026, [arXiv 2604.19748](https://arxiv.org/abs/2604.19748)) was seen only as a title. Its benchmarks and release status were not checked.

## 2. One-step / few-step distilled try-on, and try-on through fast open image-editing models: do they exist, and what latency?

### Takeaway
Yes. DirectTryOn (May 2026) shows a one-step try-on model that matches or beats 30-step baselines on VITON-HD and DressCode FID at 0.48 s, but no weights release is stated. MC-VTON (Jan 2025) distilled FLUX.1-dev try-on to 8 steps. The general fast editors with open weights (FLUX.2 klein 4B Apache-2.0, Qwen-Image-Edit-2511 Apache-2.0 with 4-step Lightning LoRAs) are sub-second to a few seconds. However, there is no published try-on accuracy for them in step-distilled mode, and one try-on LoRA author reports that Lightning LoRAs break it.

### Cited Findings

**Dedicated few-step try-on models**
- **DirectTryOn** (arXiv 2605.12939, 13 May 2026):
  - Stage 1 straightens an MMDiT teacher initialised from SD3 Medium. Stage 2 distils it to a one-step student with Latent Adversarial Diffusion Distillation (LADD). The authors argue that try-on sampling trajectories are unusually straight because the output is tightly constrained by the inputs. — [arXiv](https://arxiv.org/abs/2605.12939)
  - 0.48 s end-to-end, including preprocessing, at 768x1024, one step, no CFG. Baselines at 30 steps on the same "PPU-810E" accelerator: OOTDiffusion 9.24 s, CatVTON 10.98 s, Leffa 11.55 s, Any2anyTryon 61.65 s. — [arXiv](https://arxiv.org/abs/2605.12939)
  - Unpaired FID / KID: VITON-HD 8.59 / 0.56, DressCode 5.08 / 0.95, best in its table. No SSIM, LPIPS or paired metrics are reported. — [arXiv](https://arxiv.org/abs/2605.12939)
  - The distillation stage took about 9 hours on VITON-HD. — [search summary of the arXiv PDF](https://arxiv.org/pdf/2605.12939)
- **MC-VTON** (Jan 2025, older): fine-tunes FLUX.1-dev for try-on and uses distillation to cut steps "from over 25 to just 8". — [arXiv 2501.03630](https://arxiv.org/abs/2501.03630)
- **LiveVVT** (Aug 2026) is a video model, but it also does single images. — [arXiv 2608.26714](https://arxiv.org/abs/2608.26714)
  - The image path uses 4 denoising steps.
  - 0.31 s per image at 512x384 (GPU not named).
  - VITON-HD: FID 5.91, KID 0.419, SSIM 0.873, LPIPS 0.054, vs CatVTON at 1.13 s with FID 6.14 / KID 0.964 / SSIM 0.869 / LPIPS 0.097.
- **LiveMirror** (Nov 2026) applied LCM-LoRA (consistency LoRA) to a fine-tuned CatVTON, on an RTX 4080 at 384x512. — [arXiv 2611.30461](https://arxiv.org/abs/2611.30461)
  - Latency per try-on:

    | Setting | Time |
    |---|---|
    | 4 steps + TAESD tiny decoder | 305 ms |
    | 6 steps + TAESD | 370 ms |
    | 6 steps + full VAE | 408 ms |
    | 10 DDIM steps + CFG 2.5 | 635 ms |
    | 768x1024, 6 steps | 1518 ms |
    | 576x768, 8 steps + full VAE | 1023 ms |

  - The denoiser alone at 4 steps takes 138 ms; the agnostic mask takes 70 ms and VAE encode 41 ms.
  - At 4 steps with TAESD, text is "blotchy" and florals "mushy". The authors blame the tiny decoder more than the step count.
  - They say a 300 ms keyframe at 720p would need a 1-2-step distilled student, which is future work.
  - torch.compile gave only 1.03-1.11x.
- **DM-VTON** (2023, older): a GAN, not diffusion. Claims 40 FPS on a Tesla T4 with 37 MB of memory, evaluated on the older VITON dataset, not VITON-HD. — [GitHub](https://github.com/KiseKloset/DM-VTON); [arXiv 2308.13798](https://arxiv.org/abs/2308.13798)

**General open image editors used for try-on**
- **FLUX.2 [klein]** (15 Jan 2026): — [BFL blog](https://bfl.ai/blog/flux2-klein-towards-interactive-visual-intelligence); [HF 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B); [HF 9B](https://huggingface.co/black-forest-labs/FLUX.2-klein-9B)
  - 4B is Apache-2.0. 9B, step-distilled to 4 steps, is under the FLUX Non-Commercial License.
  - Generation or editing takes "under 0.5s on modern hardware". The speed charts were measured on a GB200 in bf16.
  - 4B fits in about 13 GB VRAM. FP8 is up to 1.6x faster and NVFP4 up to 2.7x faster on RTX 5080/5090.
  - No try-on evaluation is published.
- **FLUX VTO** (BFL, 28 May 2026): a dedicated try-on product.
  - Hosted generations take "under four seconds", and "self-host ... in sub-second response time". The post does not say whether weights are open or under what licence. — [BFL blog](https://bfl.ai/blog/flux-vto-virtual-try-on-at-catalog-scale)
  - The docs present it as an API endpoint that is "optimized for low latency", for fitting rooms and social filters. — [BFL docs](https://docs.bfl.ai/flux_tools/flux_vto)
- **FLUX.1 Kontext [dev]**: FLUX.1-dev Non-Commercial License. — [HF](https://huggingface.co/black-forest-labs/FLUX.1-Kontext-dev)
- **Qwen-Image-Edit-2511** (Dec 2025): Apache-2.0. — [HF](https://huggingface.co/Qwen/Qwen-Image-Edit-2511)
  - 4-step and 8-step Lightning LoRAs exist for 2509 and 2511. — [lightx2v HF](https://huggingface.co/lightx2v/Qwen-Image-Edit-2511-Lightning); [Qwen-Image-Lightning GitHub](https://github.com/ModelTC/Qwen-Image-Lightning)
  - A community NVFP4 build lists 4-step times of 3.45 s (nvfp4), 6.09 s (fp8mixed) and 9.80 s (bf16). The GPU is not stated, and I saw this only in a search excerpt. — [HF](https://huggingface.co/ANXS1/Qwen-Image-Edit-2511-NVFP4)
  - A community try-on LoRA for Qwen-Image-Edit reports that both the 4-step and 8-step Lightning LoRAs "did not perform well" with it, and the author advises running without them. Seen on a mirror of the HF README. — [FoxBaze Try_On_Qwen_Edit_Lora_Alpha (mirror)](https://huggingface-proxy.pages.dev/FoxBaze/Try_On_Qwen_Edit_Lora_Alpha/blob/main/README.md?code=true)
- **Qwen-Image-2.1** (open-sourced 20 Sep 2026): — [Genlook test](https://genlook.app/blog/qwen-image-2-1-virtual-try-on)
  - 7B generator plus a Qwen3-VL 8B reader, under the Qwen Research License (non-commercial only).
  - Zero-shot try-on at 16 steps: median 9.9 s per image, including about 3 s of Comfy Cloud queueing; GPU not named.
  - Against Google Vertex AI try-on on 8 pairs: 6 ties, 1 better, 1 worse. Failures were hem length on long garments.

### Inferences
- **The best evidence that distillation works for try-on is DirectTryOn.** One step at 768x1024 in about 0.5 s, with FID/KID better than the 30-step baselines in its own table. Its recipe (straighten, then LADD) is the template for a distilled FASHN 1.5. FASHN 1.5 is also an MMDiT with flow-style sampling, but adapting the recipe to it would be our own work and is unproven.
- **General editors are not yet a proven fast try-on path.** The fastest Apache-licensed one, FLUX.2 klein 4B, has no try-on numbers. The Qwen-Image-Edit route is Apache-2.0 but large, and step-distillation reportedly conflicts with try-on LoRAs.
- **Rough arithmetic for our own model (estimate, not measured).** On an RTX 4080, FASHN 1.5 at 8 steps takes 1.82 s, about 0.23 s per step. A 1-2-step distilled FASHN might land near 0.3-0.5 s per 576x864 keyframe on that class of GPU, similar to LiveMirror's CatVTON keyframes. On the M1 Pro (124 s for 15 steps plus 10 guidance passes, about 5 s per network pass), even a 1-step model would take several seconds per frame.

### Gaps
- No open-weights one-step or few-step try-on checkpoint was found for download. DirectTryOn, LiveVVT and LiveMirror do not announce releases; LiveMirror code is "available on request".
- No published try-on accuracy (VITON-HD / DressCode) for FLUX.2 klein, Qwen-Image-Edit-2511 + Lightning, or FLUX.1 Kontext.
- It is unclear whether FLUX VTO's self-hostable weights are public or which licence they use.
- The DirectTryOn latency is on a non-GPU accelerator (PPU-810E), so it does not map directly to NVIDIA GPUs.

## 3. Has anyone run image try-on per frame / per keyframe on video or webcam? Flicker, fps and tricks

### Takeaway
Yes. LiveMirror (Nov 2026) is the closest public analogue to what we want: a live webcam mirror on one 16 GB RTX 4080. It uses asynchronous diffusion keyframes (CatVTON + LCM-LoRA, 370-490 ms each), warps each keyframe to every camera frame with CPU optical flow (DIS), and cross-fades new keyframes in over 6 frames. Display runs at 25 FPS at 720p, and keyframe switches are the main remaining flicker. Running FASHN 1.5 in the same loop gave only 4.7 FPS with much higher flicker. The alternative is a streaming video try-on model (LiveVVT, 22 FPS, Wan2.1 1.3B, no weights). Naive per-frame image try-on is consistently reported to flicker.

### Cited Findings

**LiveMirror (arXiv 2611.30461, 23 Nov 2026; KIIT University)** — [arXiv](https://arxiv.org/abs/2611.30461)
- Pipeline:
  - Try-on generation runs in its own thread and never blocks the display.
  - OpenCV DIS dense optical flow (CPU, "fast" or "ultrafast" preset) warps the latest keyframe to each camera frame.
  - A new keyframe enters through a 6-frame cross-fade, with a fixed seed per tracked person.
  - A "hold" mode regenerates only on garment change, large movement or user request.
- Measured on a synthetic 720p two-person video, 45 s, small rotations only. Flicker = mean 8-bit change inside the garment mask.

  | Configuration | Display FPS | Image age | Warp flicker | Keyframe-switch flicker |
  |---|---|---|---|---|
  | CatVTON + LCM 4 + DIS | 28.7 | 545 ms | 2.1 | 8.4 |
  | Same, RAFT-small flow | 21.8 | 599 ms | 2.9 | 8.6 |
  | No warp (frozen keyframe) | 29.1 | 519 ms | 0.0 | 9.7 (garment detaches from the body) |
  | 10 steps + CFG 2.5 | 14.9 | 886 ms | 3.5 | 12.6 |
  | **FASHN VTON 1.5** | **4.7** | **2515 ms** | **13.7** | **24.0** |

- On a real camera the display runs at 25 FPS at 720p, with keyframes every 370-490 ms. RAFT-small cost about 7 FPS because it competes for the GPU. The authors call the keyframe switch "the dominant residual artefact".
- No comparison with Decart / Lucy. Commercial smart mirrors are discussed only as 3D-overlay systems.

**LiveVVT (arXiv 2608.26714, Aug 2026)** — [arXiv](https://arxiv.org/abs/2608.26714)
- A rolling streaming video-diffusion try-on model. The student is Wan2.1-Fun-V1.1-1.3B-Control, distilled from the 14B Control teacher.
- 4 steps, 22.39 FPS sustained at 512x384. First-chunk latency 1.56 s; per-update latency about 0.5 s. The inference GPU is not named (training used 8x A100 80 GB).
- Consistency comes from a bounded temporal memory plus a persistent global appearance memory, built once from the garment and a frontal try-on keyframe. It needs a frontal A-pose keyframe at deployment.
- Not demonstrated on a live webcam. No code or weights release is mentioned.
- On ViViD-S, paired:

  | Model | VFID-I3D | VFID-ResNeXt | SSIM | LPIPS |
  |---|---|---|---|---|
  | LiveVVT | 13.19 | 0.090 | 0.838 | 0.099 |
  | MagicTryOn | 16.15 | 0.228 | 0.835 | 0.091 |

  LiveVVT also has 26.35x lower latency and 11.37x higher throughput than MagicTryOn.

**Reports that per-frame image try-on flickers (search excerpts; papers not fetched in full)**
- iTryOn: "naive frame-by-frame application of image try-on methods invariably leads to flickering artifacts and temporal discontinuities". — [iTryOn, arXiv 2605.21431](https://arxiv.org/abs/2605.21431)
- Vanast: image models applied to video show "temporal flickering and identity drift"; it composites cropped CatVTON outputs back per frame as a baseline. — [Vanast, arXiv 2604.04934](https://arxiv.org/abs/2604.04934)
- CatV2TON (2025, older) adds "3D Mask Smoothing" against flicker from frame-by-frame mask parsing. — [arXiv 2501.11325](https://arxiv.org/abs/2501.11325)
- CatV2TON weights are CC BY-NC-ND 4.0. — [HF](https://huggingface.co/zhengchong/CatV2TON)
- MagicTryOn (a Wan2.1-based video try-on model) is CC BY-NC-SA 4.0. — [GitHub](https://github.com/vivoCameraResearch/Magic-TryOn); [HF](https://huggingface.co/LuckyLiGY/MagicTryOn)

**Other 2026 offline video try-on papers (no fps in the excerpts)**
- FlowVVTON uses optical flow only during training. — [arXiv 2608.30450](https://arxiv.org/abs/2608.30450)
- BooM-VVT. — [arXiv 2609.04120](https://arxiv.org/abs/2609.04120)
- InstructVVT. — [arXiv 2608.14070](https://arxiv.org/abs/2608.14070)
- SwiftTry (2024, older) targets long-video cost. — [arXiv 2412.10178](https://arxiv.org/abs/2412.10178)

**StreamDiffusion and open webcam repos**
- LiveMirror says StreamDiffusion-style pipelines reach interactive image-to-image rates on a datacentre GPU, but "every output is a fresh sample", with no garment or person locking. It adds that streaming video generators with KV caching are the likely long-term route, but the smallest open one needs about 23 GB of weights and a 24 GB GPU. — [LiveMirror](https://arxiv.org/abs/2611.30461)
- Open webcam try-on repos found were early-stage or non-diffusion: Haigatu/clothes-try-on is "planning / early development", and varunkumarpotta/virtual_tryon uses geometric warping. — [Haigatu](https://github.com/Haigatu/clothes-try-on); [varunkumarpotta](https://github.com/varunkumarpotta/virtual_tryon)

**Decart Lucy VTON, for reference (vendor claims only)**
- 720p. The VTON models in the docs resolve to lucy-vton-3.6, and the docs promise "zero perceptible latency". Billing is 2 credits/s, or 4 credits/s in fast mode. — [Decart docs](https://docs.platform.decart.ai/models/realtime/virtual-try-on); [Decart platform](https://platform.decart.ai/models/lucy-vton-realtime)
- 30 fps is claimed for Lucy 2.1 in general. — [fal.ai](https://fal.ai/lucy-2.1)

### Inferences
- **Keyframes plus flow warping already gives a smooth display.** An image try-on model on webcam frames can reach a live-looking 25-29 FPS on a single consumer GPU. Image freshness is about 0.5 s, and visible pops occur at each keyframe switch. Garment detail is limited by the keyframe model's resolution and step count (384x512 at 4-6 steps in LiveMirror).
- **FASHN 1.5 is not a live model at its current speed.** In the same loop it gave 4.7 FPS with 2.5 s age and about 3x the keyframe-switch flicker. Becoming usable as a keyframe model needs roughly a 5-10x cut in time per keyframe on a CUDA GPU, e.g. 1-2-step distillation. This is an estimate from LiveMirror's numbers.
- **The best known flicker reducers, in rising cost:**
  - Fixed seed and cross-fades (cheap).
  - CPU optical-flow warping between keyframes.
  - A persistent appearance or garment memory and keyframe anchoring (LiveVVT).
  - A true streaming video model, which removes keyframe pops but needs a bigger, non-commercial or unreleased model today.
- **Reaching Lucy-like temporal stability (720p, 30 fps, no pops) from an image model likely needs more than per-keyframe image try-on plus warping.** That is the residual artefact LiveMirror could not remove. The claim is not quantified: there is no shared benchmark with Lucy.

### Gaps
- No paper reports a per-frame CatVTON / Leffa / FASHN baseline on video with a standard temporal metric (VFID, warp error). LiveMirror's flicker metric is its own and uses synthetic video.
- No independent measurement of Lucy VTON quality or latency was found, so "approaching Lucy's accuracy" cannot be checked numerically.
- LiveVVT's inference GPU is not named, so 22.39 FPS cannot be tied to hardware.
- FlowVVTON, BooM-VVT, InstructVVT, iTryOn and Vanast were seen only as search excerpts; their speeds are unknown.

## 4. Realistic latency per image on RTX 4090 / L4 / A10 / H100 for the fastest high-quality options

### Takeaway
Measured numbers exist for: H100 (FASHN 1.5, about 5 s, vendor claim), A100 (Leffa about 6 s; CatVTON about 11 s; IDM-VTON about 17 s), RTX 4080 (FASHN 1.5 at 8 steps 1.82 s; CatVTON + LCM 4-6 steps 0.3-0.4 s at 384x512), L40S (OOTDiffusion about 46 s) and an unnamed GPU (FitDiT 4.57 s at 25 steps). I found no published try-on numbers for RTX 4090, L4 or A10. The fastest published high-quality single images are DirectTryOn at 0.48 s (1 step, 768x1024, non-NVIDIA accelerator, weights not released) and LiveVVT at 0.31 s (4 steps, 512x384, GPU unnamed).

### Cited Findings

| Model / setting | Resolution / steps | Hardware | Time | Source |
|---|---|---|---|---|
| FASHN VTON 1.5 | 576x864, steps not stated (default reportedly 30) | H100 | ~5 s (vendor) | [FASHN research](https://fashn.ai/research/vton-1-5); [mirror card](https://cloudfare-proxy.pages.dev/fashn-ai/fashn-vton-1.5) |
| FASHN VTON 1.5 | 576x864, 8 steps | RTX 4080 16 GB | 1.82 s | [LiveMirror](https://arxiv.org/abs/2611.30461) |
| FASHN VTON 1.5 | 576x864, 20 steps, guidance 1.5 | RTX 4080 | 8.5 s | [LiveMirror](https://arxiv.org/abs/2611.30461) |
| FASHN VTON 1.5 (ours) | 576x864, 15 steps, guidance on the first 10 | MacBook M1 Pro (MPS) | 124 s | project measurement (given in the task) |
| CatVTON + LCM-LoRA | 384x512, 4 / 6 steps, TAESD | RTX 4080 | 305 / 370 ms | [LiveMirror](https://arxiv.org/abs/2611.30461) |
| CatVTON + LCM-LoRA | 768x1024, 6 steps, TAESD | RTX 4080 | 1518 ms | [LiveMirror](https://arxiv.org/abs/2611.30461) |
| DirectTryOn | 768x1024, 1 step, no CFG | Alibaba PPU-810E | 0.48 s | [DirectTryOn](https://arxiv.org/abs/2605.12939) |
| LiveVVT (image mode) | 512x384, 4 steps | not named | 0.31 s | [LiveVVT](https://arxiv.org/abs/2608.26714) |
| CatVTON | 512x384 | not named | 1.13 s | [LiveVVT](https://arxiv.org/abs/2608.26714) |
| FitDiT | 1024x768, 25 steps, fp16 | not named | 4.57 s, 19.6 GB | [FitDiT](https://arxiv.org/abs/2411.10499) |
| CatVTON / IDM-VTON / OOTD / StableVITON | 1024x768, 25 steps, fp16 | not named | 7.87 / 9.99 / 8.51 / 6.23 s | [FitDiT](https://arxiv.org/abs/2411.10499) |
| Leffa | 1024x768 (assumed), fp16 | A100 | ~6 s | [Leffa GitHub](https://github.com/franciszzj/Leffa) |
| CatVTON / IDM-VTON | default | A100 | ~11 s / ~17 s | [FASHN blog](https://fashn.ai/blog/comparing-the-top-4-open-source-virtual-try-on-viton-models) |
| OOTDiffusion | default | L40S | ~46 s | [FASHN blog](https://fashn.ai/blog/comparing-the-top-4-open-source-virtual-try-on-viton-models) |
| OOTD / CatVTON / Leffa / Any2anyTryon | 768x1024, 30 steps | PPU-810E | 9.24 / 10.98 / 11.55 / 61.65 s | [DirectTryOn](https://arxiv.org/abs/2605.12939) |
| FLUX.2 klein (general edit, not try-on) | not stated, 4 steps (9B) | GB200, bf16 | "under 0.5 s" | [BFL blog](https://bfl.ai/blog/flux2-klein-towards-interactive-visual-intelligence) |
| Qwen-Image-Edit-2511, 4-step Lightning | not stated | not stated | 3.45 s nvfp4 / 9.80 s bf16 (search excerpt) | [HF NVFP4 card](https://huggingface.co/ANXS1/Qwen-Image-Edit-2511-NVFP4) |
| Qwen-Image-2.1 try-on | 16 steps | Comfy Cloud, not named | median 9.9 s including ~3 s queue | [Genlook](https://genlook.app/blog/qwen-image-2-1-virtual-try-on) |
| FLUX VTO (API; open status unclear) | up to 2 MP | hosted / self-hosted | <4 s hosted; "sub-second" self-hosted (vendor) | [BFL blog](https://bfl.ai/blog/flux-vto-virtual-try-on-at-catalog-scale) |

- The speed-up tricks measured on try-on in LiveMirror (RTX 4080):
  - TAESD instead of the full VAE saves about 40 ms but blurs prints.
  - torch.compile gives 1.03-1.11x.
  - fp16 and bf16 are equally fast.
  - Preprocessing is not free: the agnostic mask costs 70 ms and capture / track / crop 20-25 ms.

  — [LiveMirror](https://arxiv.org/abs/2611.30461)
- FASHN 1.5 needs about 8 GB VRAM per a mirror of the model card. — [mirror card](https://cloudfare-proxy.pages.dev/fashn-ai/fashn-vton-1.5)
- CatVTON runs in under 8 GB. — [FASHN blog](https://fashn.ai/blog/comparing-the-top-4-open-source-virtual-try-on-viton-models)
- OmniTry needs at least 28 GB. — [OmniTry README](https://github.com/Kunbyte-AI/OmniTry)

### Inferences
- **The M1 Pro is far off.** The RTX 4080 runs FASHN 1.5 at about 0.23 s per step, vs about 5 s per network pass on the M1 Pro: roughly 20x per pass. A webcam keyframe loop with FASHN-class quality needs a CUDA GPU, local or cloud.
- **An RTX 4090 or H100 would be faster than the 4080, by an unmeasured margin.** If FASHN 1.5 were distilled to 1-2 steps, about 0.2-0.5 s per 576x864 keyframe on a 4080/4090-class GPU is plausible, which is 2-5 keyframes per second with flow warping in between. This extrapolates from the per-step cost above plus LiveMirror's preprocessing overheads; it is not a measured result.
- **No step-reduction path has been validated on FASHN 1.5 itself.** Of the published options, only the CatVTON + LCM-LoRA route (LiveMirror) is both fast (0.3-0.4 s) and reproducible. It is non-commercial (CC BY-NC-SA) and limited to 384x512 for that speed.

### Gaps
- No published try-on latency found for RTX 4090, L4 or A10 for any model in this list.
- The step count behind FASHN's H100 "~5 s" is not stated officially. No independent H100 measurement was found.
- DirectTryOn's PPU-810E and LiveVVT's unnamed GPU prevent a like-for-like comparison with NVIDIA cards.
