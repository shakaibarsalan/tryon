# Open-weight video virtual try-on models (person video + garment image -> video), as of 4 December 2026

Scope: video try-on models with downloadable weights, plus notable closed or unreleased ones for comparison. The bar is Decart's Lucy VTON (behind the Anywear Chrome extension). Repo stars, licence fields and Hugging Face (HF) metadata below were read live from the GitHub and HF APIs on 4 Dec 2026. HF "downloads" is HF's rolling ~30-day count.

## 1. Which video try-on models have downloadable weights, and under what licence?

### Takeaway
Seven video try-on projects have weights you can download today. In practice there are two real choices. **MagicTryOn** (vivo; Wan2.1-14B, plus 1.3B and a 4-step Turbo) is the strongest and most active, but it is non-commercial (CC BY-NC-SA 4.0 / CC BY-NC 4.0). **3DV-TON** is the only one where both the code and the weights are marked MIT, but its pipeline pulls in non-commercial parts. Every 2026 model that is faster or better (LiveVVT, DreamVVT, KeyTailor, iTryOn, TryOnCrafter, Dress&Dance, TripVVT) has **no weights released**. Two caveats on the rest: **ViViD** has Apache-2.0 code but no licence tag on its weights, and the new Wan-based releases (**Eevee**, **OmniTryOn**) have no licence file at all.

### Cited Findings

**Released weights: inventory**

| Model | Org / authors | Date | Base model | Weights | Code licence | Weights licence | Commercial? |
|---|---|---|---|---|---|---|---|
| MagicTryOn (14B) | vivoCameraResearch (Guangyuan Li et al.) | arXiv 27 May 2025; weights 9 Jun 2025 | Wan2.1-I2V-14B | [HF LuckyLiGY/MagicTryOn](https://huggingface.co/LuckyLiGY/MagicTryOn) | CC BY-NC-SA 4.0 per README | cc-by-nc-sa-4.0 (HF tag) | No |
| MagicTryOn-1.3B | same | 26 Dec 2025 | Wan2.1 1.3B (by name; not stated on card) | [HF](https://huggingface.co/LuckyLiGY/MagicTryOn-1.3B) | as above | **cc-by-nc-4.0** (HF tag; differs from 14B) | No |
| MagicTryOn-Turbo | same | 19 Apr 2026 | distilled (ODE init + DMD), 4 steps | [HF](https://huggingface.co/LuckyLiGY/MagicTryOn-Turbo), README empty | as above | cc-by-nc-sa-4.0 | No |
| CatV2TON | Zheng-Chong et al. (CVPR 2025 Workshop) | Jan 2025 | lightweight DiT (base not confirmed, see Gaps) | [HF zhengchong/CatV2TON](https://huggingface.co/zhengchong/CatV2TON) (256 and 512 res attention + posenet) | GitHub repo is now only a "project page" | **cc-by-nc-nd-4.0** (HF tag and model card) | No |
| ViViD | alibaba-yuanjing-aigclab | May 2024 (pre-2025) | SD image-variations UNet + AnimateDiff motion module | [HF](https://huggingface.co/alibaba-yuanjing-aigclab/ViViD) | Apache-2.0 | no licence tag on HF | Unclear |
| Eevee | AMAP (Alibaba), Tianjin Univ., SIAT-CAS (Jianhao Zeng et al.); CVPR 2026 Findings | arXiv Nov 2025; LoRA on HF, card modified 17 Aug 2026 | Wan2.1-VACE-14B + LoRA (step-3000) | [HF JianhaoZeng/Eevee](https://huggingface.co/JianhaoZeng/Eevee) | none (no LICENSE file) | none | No permission by default |
| 3DV-TON | Min Wei, Chaohui Yu, Jingkai Zhou, Fan Wang; ACM MM 2025 | arXiv Apr 2025; repo Aug 2025 | SD image-variations + AnimateDiff v3 motion module | [HF 2y7c3/3DV-TON](https://huggingface.co/2y7c3/3DV-TON) | MIT | MIT (HF tag) | Code and weights yes, but dependencies may block it (see Inferences) |
| SwiftTry | VinAI (Hung Nguyen et al.); AAAI 2025 | arXiv Dec 2024 (pre-2025) | SD 1.5 + temporal attention ("ShiftCaching") | [HF NMHung/SwiftTry](https://huggingface.co/NMHung/SwiftTry) | BSD-3-Clause (GitHub API) | not checked | Possibly; TikTokDress dataset is research-only |
| OmniTryOn ("Try-On Anything") | Changliang Xia et al. (contact email at XJTU) | arXiv 7 Jun 2026 | Wan2.1-T2V-14B via Video-As-Prompt / DiffSynth-Studio | README says checkpoints released (HF link) | none (no LICENSE file) | not stated | No permission by default |

Sources for the table rows:
- MagicTryOn README news log, base model and weights links: [GitHub vivoCameraResearch/Magic-TryOn](https://github.com/vivoCameraResearch/Magic-TryOn). The repo's LICENSE.txt points to the CC BY-NC-SA 4.0 deed. GitHub's licence detector reports "NOASSERTION", and the README badge links to Apache 2.0, which contradicts the README text.
- HF licence tags and downloads, read via the HF API on 4 Dec 2026: MagicTryOn 1,500 downloads; MagicTryOn-1.3B 2,544; MagicTryOn-Turbo 0 ("not tracked"). [HF LuckyLiGY/MagicTryOn-Turbo](https://huggingface.co/LuckyLiGY/MagicTryOn-Turbo)
- MagicTryOn-Turbo distillation schedule: 6K ODE-initialisation iterations, then 12K DMD iterations; 4 steps. [arXiv 2505.21325v3](https://arxiv.org/html/2505.21325v3)
- CatV2TON weights card says `license: cc-by-nc-nd-4.0` and has 1,839 downloads. [HF zhengchong/CatV2TON](https://huggingface.co/zhengchong/CatV2TON) The GitHub repo `Zheng-Chong/CatV2TON` returns 404. `Zheng-Chong/CatV2TON-Page` (253 stars, issues disabled) describes itself as "the official project page ... providing a brief project overview and a link to the publication". [GitHub CatV2TON-Page](https://github.com/Zheng-Chong/CatV2TON-Page) A third-party licence list (checked 19 Oct 2026) says CatV2TON has "No license file" and calls it non-commercial. [XQ0820/open-virtual-try-on-models](https://github.com/XQ0820/open-virtual-try-on-models)
  - **Conflict with the background brief:** the brief says CatV2TON is CC BY-NC-SA. The HF weights say CC BY-NC-**ND** 4.0, which also forbids distributing modified versions.
- ViViD: code Apache-2.0 (GitHub API), 570 stars, last push 21 Jun 2024, 27 open issues. Weights are three UNet/pose-guider files with no HF licence tag. Inference also needs lambdalabs `sd-image-variations-diffusers`, `sd-vae-ft-mse` and AnimateDiff `mm_sd_v15_v2`. [GitHub ViViD](https://github.com/alibaba-yuanjing-aigclab/ViViD); [HF ViViD](https://huggingface.co/alibaba-yuanjing-aigclab/ViViD)
- Eevee:
  - Authors, CVPR 2026 Findings, base Wan2.1-VACE-14B, LoRA `step-3000.safetensors`, and a dataset with full-shot plus close-up videos. [GitHub AMAP-ML/Eevee](https://github.com/AMAP-ML/Eevee); [arXiv 2511.18957](https://arxiv.org/abs/2511.18957)
  - The GitHub API shows no licence and 82 stars. The HF repo has no licence tag.
  - In Jan 2026 the authors promised weights "before the New Year". [Eevee issue #1](https://github.com/AMAP-ML/Eevee/issues/1)
- 3DV-TON: MIT repo; HF weights tagged MIT (`3dvton-unet.ckpt`, `3dvton-ref_unet.ckpt`, cloth masker). It needs SD image-variations, the AnimateDiff v3 motion module, GVHMR (SMPL) and an image try-on model such as CatVTON to make the keyframe. Its TODO says the "textured 3D guidance pipeline code" is **not yet released**. [GitHub 2y7c3/3DV-TON](https://github.com/2y7c3/3DV-TON); [arXiv 2504.17414](https://arxiv.org/abs/2504.17414)
- SwiftTry: weights on HF; base SD 1.5, sd-vae-ft-mse, the sd-image-variations image encoder and DWPose. The TikTokDress dataset is "for research or educational purposes only". [GitHub VinAIResearch/SwiftTry](https://github.com/VinAIResearch/SwiftTry); [arXiv 2412.10178](https://arxiv.org/abs/2412.10178)
- OmniTryOn: README news says "We release the checkpoints of the OmniTryOn model". Training and inference run through DiffSynth-Studio `Video-As-Prompt-Wan2.1-14B` scripts. The repo has 13 stars and no licence. The arXiv abstract says the dataset, code and models are at the GitHub repo. [GitHub xcltql666/OminTryOn](https://github.com/xcltql666/OminTryOn); [arXiv 2606.08514](https://arxiv.org/abs/2606.08514)

**Adjacent open weights (not dedicated try-on, but used for clothing swaps in video)**
- **Decart Lucy-Edit-Dev**: ~5B parameters, "Built on Wan2.2 5B architecture", weights released 18 Sep 2025.
  - It edits a video from a **text** prompt; no garment reference image is mentioned. Clothing changes are rated "Best performance". Example resolution 832x480, 81 frames recommended.
  - Licence: `lucy-edit-dev-model-non-commercial-license`. [HF decart-ai/Lucy-Edit-Dev](https://huggingface.co/decart-ai/Lucy-Edit-Dev)
  - Lucy-Edit-1.1-Dev (Nov 2025) uses the same licence name. [HF Lucy-Edit-1.1-Dev](https://hf-mirror.492719920.workers.dev/decart-ai/Lucy-Edit-1.1-Dev)
- **Wan2.2-Animate-14B** is "an unified model for character animation and replacement"; weights and inference code are released. It is not a garment-image try-on model. [GitHub Wan-Video/Wan2.2](https://github.com/Wan-Video/Wan2.2)
- **VACE** (Wan-based) is used as a generic baseline in LiveVVT's try-on benchmarks (numbers in section 2). [arXiv 2608.26714](https://arxiv.org/html/2608.26714)
- **OmniVTON / OmniVTON++** (ICCV 2025 / 2026) are training-free and built on SD2 / SD1.5 inpainting. Both READMEs show a CC BY-NC 4.0 badge, and the examples are image-based (512x384). [GitHub OmniVTON](https://github.com/Jerome-Young/OmniVTON); [GitHub OmniVTON-PlusPlus](https://github.com/Jerome-Young/OmniVTON-PlusPlus)

**No weights released (for comparison)**
- **LiveVVT** ("High-Fidelity Video Virtual Try-On in Real Time"): Tsinghua, Zhongguancun Academy, SCUT and BJTU; arXiv 27/28 Aug 2026.
  - The student is initialised from Wan2.1-Fun-V1.1-1.3B-Control, with Wan2.1-Fun-V1.1-14B-Control as teacher.
  - No code or weights links. The paper itself is CC BY-NC-ND 4.0. [arXiv 2608.26714](https://arxiv.org/html/2608.26714)
- **DreamVVT**: ByteDance Intelligent Creation and Tsinghua SZ; arXiv Aug 2025; stage-wise DiT with LoRA.
  - The GitHub repo holds only a README and an architecture figure (155 stars). Issues titled "不开源就不要发在github上" (don't post on GitHub if you won't open-source) went unanswered. [GitHub Virtu-Lab/DreamVVT](https://github.com/Virtu-Lab/DreamVVT); [arXiv 2508.02807](https://www.arxiv.org/abs/2508.02807)
- **KeyTailor** ("The devil is in the details ... Keyframe-Driven Details Injection"): CVPR 2026, v3 29 Apr 2026. It brings the ViT-HD dataset: 15,070 videos at 810x1080. No code or weights links on arXiv.
  - A search result says it uses Wan2.1-I2V-14B-720P weights; that is not confirmed from the paper text. [arXiv 2512.20340](https://arxiv.org/abs/2512.20340)
- **iTryOn** (interactive video try-on; hand-garment contact): ICML 2026, May 2026. Project page only. [arXiv 2605.21431](https://arxiv.org/abs/2605.21431)
- **TryOnCrafter** (camera-controllable try-on via a 3DGS + SMPL-X proxy): ECCV 2026, v3 Nov 2026. Project page only. [arXiv 2606.26092](https://arxiv.org/abs/2606.26092)
- **TripVVT** (Apr 2026): releases the TripVVT-10K dataset and the TripVVT-Bench benchmark, not code or weights. It claims to beat "academic and commercial systems". [arXiv 2604.27958](https://arxiv.org/abs/2604.27958)
- **OIE / "Once Is Enough"** (Oct 2025): "Code and models will be released upon publication." [arXiv 2510.07654](https://arxiv.org/abs/2510.07654)
- **Dress&Dance** (Jun-Kun Chen, Aayush Bansal, Minh Phuoc Vo, Yu-Xiong Wang; Aug 2025): 5 s at 24 FPS and 1152x720, from **one user image** plus a reference motion video. No release stated. [arXiv 2508.21070](https://arxiv.org/abs/2508.21070)
- **Pre-2025, no code:** Tunnel Try-on (ACM MM 2024), GPD-VVTO (ACM MM 2024), Fashion-VDM (SIGGRAPH Asia 2024).
- **2025, no code:** "Pursuing Temporal-Consistent Video Virtual Try-On via Dynamic Pose Interaction" (CVPR 2025) and "Virtual Fitting Room" (NeurIPS 2025). The video list marks all of these as having no code link. [awesome-virtual-try-on](https://github.com/minar09/awesome-virtual-try-on)
- **LiveMirror** (23 Nov 2026): a real-time **image**-based mirror built on CatVTON. No release stated. [arXiv 2611.30461](https://arxiv.org/abs/2611.30461)

**Interest and requests**
- MagicTryOn issue #21 "License? Do you have Enterprise license?" has no reply. [issue #21](https://github.com/vivoCameraResearch/Magic-TryOn/issues/21)
- Stars on 4 Dec 2026 (GitHub API): MagicTryOn 624, ViViD 570, CatV2TON-Page 253, DreamVVT 155, Eevee 82, OmniVTON 79, OmniVTON++ 36, 3DV-TON 21, SwiftTry 18, OmniTryOn 13.
  - A trendshift listing quoted ~1.9k stars for MagicTryOn. That conflicts with the API figure, so treat it as unreliable. [trendshift](https://trendshift.io/repositories/352870)

### Inferences
- **No dedicated video try-on model with released weights is cleanly usable commercially.**
  - MagicTryOn (all three sizes) and CatV2TON are explicitly NC. CatV2TON's ND term also blocks redistributing fine-tunes.
  - Eevee and OmniTryOn have no licence, which means all rights reserved.
  - ViViD's weights carry no licence tag.
  - 3DV-TON is MIT on paper, but its pipeline uses SMPL (via GVHMR), whose standard licence is non-commercial (from general knowledge, not rechecked here). Its example keyframe model, CatVTON, is listed as non-commercial by XQ0820. The 3D-guidance code is also not released yet.
- The route open to a commercial team is to train its own try-on adapter on an Apache-2.0 base, the way Eevee did as a LoRA on Wan2.1-VACE-14B and LiveVVT as a 1.3B student. Wan2.1, Wan2.2 and VACE are generally reported as Apache-2.0; that was not rechecked in this session.
- The 2025 "background" claim still holds in Dec 2026: no open, commercially licensed, real-time video try-on model was found.

### Gaps
- CatV2TON's base DiT, and whether its inference code is still public anywhere: the code repo appears to have been removed or replaced by a page-only repo. The cause and date were not found.
- Licence of the SwiftTry HF weights (`NMHung/SwiftTry`) and of the OmniTryOn HF checkpoints: not checked or not stated.
- Whether OmniVTON / OmniVTON++ support video input: the READMEs show image pipelines only.
- Exact base model of DreamVVT, KeyTailor and TryOnCrafter: not stated on their arXiv abstract pages.
- No dedicated video try-on weights were found built on Wan2.2, CogVideoX, HunyuanVideo or LTX. MagicTryOn tested a Hunyuan variant ("MagicTryOn-Hunyuan") in the paper but did not release it.

## 2. Quality evidence: benchmarks, user studies, comparisons with commercial systems

### Takeaway
On published numbers, **MagicTryOn (14B) leads the open-weight models** on both ViViD and VVT, and CatV2TON comes second. The one third-party re-evaluation, by LiveVVT on long sequences, gives the same ordering: MagicTryOn > CatV2TON ≈ ViViD > VACE. Its absolute numbers are roughly twice as bad as MagicTryOn's own, a gap that comes from the different protocols. **No paper benchmarks against Decart Lucy VTON.** Two closed papers claim to beat unnamed "commercial" systems.

### Cited Findings
**MagicTryOn paper, ViViD test set** (VFID-I3D / VFID-ResNeXt paired, SSIM, LPIPS, VFID-I3D / VFID-ResNeXt unpaired) — [arXiv 2505.21325v3](https://arxiv.org/html/2505.21325v3)
- StableVITON 34.24 / 0.774 / 0.802 / 0.134 / 36.90 / 0.906
- OOTDiffusion 29.53 / 3.937 / 0.809 / 0.123 / 35.32 / 5.708
- IDM-VTON 20.08 / 0.367 / 0.823 / 0.116 / 25.50 / 0.717
- ViViD 17.29 / 0.621 / 0.803 / 0.122 / 21.80 / 0.821
- CatV2TON 13.60 / 0.296 / 0.873 / 0.064 / 19.51 / 0.528
- MagicTryOn-Turbo 9.41 / 0.284 / 0.875 / 0.062 / 16.22 / 0.496
- **MagicTryOn 8.40 / 0.235 / 0.901 / 0.060 / 14.71 / 0.320**
- Plain Wan2.1-I2V 18.62 / 1.230 / 0.799 / 0.179 / 22.21 / 1.009; MagicTryOn-Hunyuan 10.18 / 0.278 / 0.896 / 0.061 / 15.64 / 0.321

**MagicTryOn paper, VVT test set** (paired VFID-I3D / VFID-ResNeXt / SSIM / LPIPS) — [arXiv 2505.21325v3](https://arxiv.org/html/2505.21325v3)
- FW-GAN 8.019 / 0.1215 / 0.675 / 0.283
- MV-TON 8.367 / 0.0972 / 0.853 / 0.233
- ClothFormer 3.967 / 0.0505 / 0.921 / 0.081
- ViViD 3.793 / 0.0348 / 0.822 / 0.107
- CatV2TON 1.778 / 0.0103 / 0.900 / 0.039
- MagicTryOn 1.487 / 0.0039 / 0.917 / 0.024

**MagicTryOn user study** — [arXiv 2505.21325v3](https://arxiv.org/html/2505.21325v3)
- 50 participants, MagicTryOn vs CatV2TON only.
- Temporal consistency: MagicTryOn preferred 360/400 (90%).
- Garment consistency: 335/400 (83.75%).
- No comparison with commercial systems (Kling, Decart etc.).
- The paper has no limitations section.

**LiveVVT re-evaluation, ViViD-SL** (60 longest ViViD test clips, 194–420 frames; paired VFID-I3D / VFID-ResNeXt / SSIM / LPIPS, then unpaired VFID-I3D / VFID-ResNeXt) — [arXiv 2608.26714](https://arxiv.org/html/2608.26714)
- OOTDiff+AM 46.67 / 24.45 / 0.720 / 0.238 / 47.80 / 25.86
- CatVTON+AM 45.75 / 20.71 / 0.739 / 0.231 / 46.13 / 20.73
- VACE 18.09 / 0.418 / 0.762 / 0.149 / 27.52 / 0.871
- ViViD 20.89 / 0.337 / 0.792 / 0.130 / 27.96 / 0.462
- CatV2TON 20.69 / 0.232 / 0.815 / 0.132 / 28.34 / 0.356
- MagicTryOn 16.15 / 0.228 / 0.835 / 0.091 / 24.14 / 0.287
- **LiveVVT 13.19 / 0.090 / 0.838 / 0.099 / 23.61 / 0.213**
- On ViT-HDL and TikTokDress-L, LiveVVT again has the best VFID-I3D, and MagicTryOn is second among open-weight models. Examples:
  - ViT-HDL paired VFID-I3D: MagicTryOn 17.99, LiveVVT 15.02
  - TikTokDress-L: MagicTryOn 23.01, LiveVVT 19.67
- No user study, and no comparison with Decart or Lucy. The authors note that temporal consistency, boundary accuracy and human judgement are not measured.

**Claims of beating commercial systems (no named systems, no released weights)**
- Dress&Dance says it "outperforms existing open source and commercial solutions". [arXiv 2508.21070](https://arxiv.org/abs/2508.21070)
- TripVVT claims to outperform "academic and commercial systems". [arXiv 2604.27958](https://arxiv.org/abs/2604.27958)

**Other papers**
- Eevee reports a new garment-consistency metric (VGID). No ViViD or VVT numbers were visible on the repo page. [GitHub AMAP-ML/Eevee](https://github.com/AMAP-ML/Eevee)
- LiveMirror (image-based live mirror) says it beats FASHN VTON 1.5 on ethnic-wear metrics at about 20x lower inference cost. LPIPS falls from 0.137 to 0.077 on IndoFashion. [arXiv 2611.30461](https://arxiv.org/abs/2611.30461)

### Inferences
- MagicTryOn's self-reported ViViD VFID-I3D (8.40) and LiveVVT's re-measurement on long ViViD clips (16.15) differ about 2x. Benchmark numbers are protocol-dependent, so only within-table rankings are comparable.
- The rankings agree across both sources: MagicTryOn-14B ≥ MagicTryOn-Turbo > CatV2TON > ViViD on ViViD-style data.
- All benchmarks use ViViD, VVT or TikTokDress-style footage (fashion models, full or 3/4 body, standing). None measure webcam-style seated close-ups, so the open models' quality on the Anywear use case is unmeasured.
- There is no public quantitative evidence on how any open model compares with Lucy VTON. A side-by-side would have to be run in-house.

### Gaps
- No published comparison of any open model against Decart Lucy VTON, Kling or other commercial try-on video.
- No independent user studies, for example Arena-style rankings for video try-on.
- MagicTryOn-1.3B has no published benchmark numbers in the sources checked.
- Eevee's quantitative tables were not extracted (the GitHub page showed none).
- KeyTailor, iTryOn, TryOnCrafter and OmniTryOn numbers are not on their abstract pages.

## 3. Speed: is anything near real time or streaming? (and the Lucy VTON bar)

### Takeaway
Every open-weight video try-on model is **offline**: it takes a whole pre-recorded clip and runs at 6 s to 6 min per ~64-frame clip on a data-centre GPU. The fastest with weights is **MagicTryOn-Turbo**: 6.69 s for 64 frames at 624x832 on one H20, 4 steps, 21 GB. That is about 10 frames/s throughput, but batch, not streaming. The only video try-on model that streams near real time is **LiveVVT** (22.4 FPS at 512x384, ~0.5 s per update, causal chunks), and its **weights are not released**. Lucy VTON is a WebRTC live stream at 720p; Decart publishes no VTON-specific fps or latency.

### Cited Findings
**Inference cost, single NVIDIA H20, 64-frame video at 624x832** — [arXiv 2505.21325v3](https://arxiv.org/html/2505.21325v3)

| Model | GPU memory | Time | Steps |
|---|---|---|---|
| ViViD | 62.59 GB | 204.2 s | not given |
| CatV2TON | 27.66 GB | 209.1 s | not given |
| MagicTryOn (14B) | 51.51 GB | 345.3 s | 20 |
| MagicTryOn-Turbo | 21.32 GB | 6.69 s | 4 |
| MagicTryOn-Hunyuan | 20.02 GB | 205.1 s | not given |
| Plain Wan2.1-I2V | 56.55 GB | 359.6 s | not given |

- The authors say Turbo is about 30x faster than CatV2TON and about 50x faster than MagicTryOn.

**MagicTryOn maintainer figures from GitHub issues**
- 384x512, 64 frames, 20 steps, CFG 3.0: **41.9 s at 51 GB** without CPU offload; **245.8 s at 6 GB** with `sequential_cpu_offload`. Training needs at least 80 GB. [issue #15](https://github.com/vivoCameraResearch/Magic-TryOn/issues/15)
- Image mode, 1312x1552 on a single H800: 52.96 GB and 70 s; 5.7 GB and 130 s with offload. [issue #14](https://github.com/vivoCameraResearch/Magic-TryOn/issues/14)
- 65-frame ViViD video: "around 20 GB" VRAM. [issue #1](https://github.com/vivoCameraResearch/Magic-TryOn/issues/1)
- In Aug 2025 a maintainer promised a distilled 4-step version "making real-time performance achievable". The Turbo that shipped in Apr 2026 is still a bidirectional clip model (`bidirectional_inference_vivid.py`). [issue #16](https://github.com/vivoCameraResearch/Magic-TryOn/issues/16); [README](https://github.com/vivoCameraResearch/Magic-TryOn)

**LiveVVT (no weights)** — [arXiv 2608.26714](https://arxiv.org/html/2608.26714)
- Rolling streaming diffusion with a 4-chunk window (3 latent frames per chunk), a KV cache (L=21) and 4-step distilled sampling.
- 512x384; **22.39 FPS** sustained; first-chunk latency **1.56 s**; about **0.5 s** per update.
- 26.35x lower latency and 11.37x higher throughput than MagicTryOn; 100.64x lower latency than VACE.
- Training used 8x A100-80GB. The inference GPU and peak memory are not stated numerically.

**LiveMirror (image model, no weights)** — [arXiv 2611.30461](https://arxiv.org/abs/2611.30461)
- Shows 25 FPS at 720p on **one 16 GB consumer GPU**. A new diffusion try-on keyframe arrives every 370–490 ms, and frames in between are optical-flow warps of the last keyframe, cross-faded.
- It says diffusion VTO at "hundreds of milliseconds to seconds per image" means "every deployment today is offline or falls back to AR mirrors".

**Other speed figures**
- SwiftTry frames itself as faster through ShiftCaching, which avoids recomputing overlapping frames. No absolute figure was seen. [arXiv 2412.10178](https://arxiv.org/abs/2412.10178)
- Dress&Dance generates 5 s at 24 FPS and 1152x720, offline. [arXiv 2508.21070](https://arxiv.org/abs/2508.21070)

**The bar: Decart Lucy VTON**
- Realtime sessions over WebRTC via `realtime.connect` (raw WebSocket `wss://api.decart.ai/v1/stream`). The outfit can change mid-session with `setPrompt()` / `set()`. [Decart docs](https://docs.platform.decart.ai/models/realtime/virtual-try-on)
- Inputs are a text prompt and/or a garment image (JPEG, PNG or WebP; at least 512x512 recommended; clean product shot).
- `lucy-vton-latest` = `lucy-vton-3.6`; 3.5 is still available, at 720p. There is a "fast" mode at 2x the realtime price.
- A batch mode also exists: 1280x720 or 720x1280 MP4 up to 200 MB. [Decart docs](https://docs.platform.decart.ai/models/realtime/virtual-try-on)
- The docs give no fps or latency figures for VTON.
- fal.ai lists "Lucy 2.1 VTON Realtime" at **$0.02 per second** over WebSocket. [fal.ai](https://fal.ai/models/decart/lucy2-vton/realtime/llms.txt) fal's Lucy 2.1 page markets "30fps with near-zero latency". [fal.ai Lucy 2.1](https://fal.ai/lucy-2.1)
- Decart's general Lucy 2.5 editing model is reported at 30 FPS with sub-40 ms latency. This is a secondary source and not VTON-specific. [AlphaSignal](https://alphasignal.ai/news/decart-s-lucy-2-5-transforms-live-video-at-30-fps-without-drifting)
- Anywear page: a Chrome extension that shows the product on the live camera feed on store pages (Zara, ASOS, Amazon); "Free during Beta"; advises removing "any thick jacket or outer layer". No model or fps is stated. [Anywear](https://anywear.decart.ai/live-virtual-try-on)

### Inferences
- **Generated-video time vs compute time:**
  - MagicTryOn-14B needs ~345 s for 64 frames. At 16–25 fps output that is ~2.6–4 s of video, so roughly **85–130 s of H20 time per second of video**.
  - Turbo needs ~6.7 s for the same, so roughly **1.7–2.6 s per second of video**. That is still about 2x slower than real time, at sub-720p resolution, and needs the full clip plus per-frame masks and DensePose up front.
- LiveVVT shows the recipe for Lucy-like streaming: a Wan2.1 1.3B student, causal chunks, KV cache, 4 steps and DMD-style distillation. The ~0.5 s update latency and 512x384 resolution are still well short of a 30 fps, 720p, sub-100 ms interactive mirror.
- The LiveMirror approach (image diffusion keyframes plus optical-flow warping) is the cheapest open path to a "live" feel on one 16 GB GPU. It is not true per-frame video synthesis, and its CatVTON base is non-commercial.

### Gaps
- No released model publishes "seconds per generated second" directly. The figures above are derived from frames-per-run, and the output fps of the benchmark clips is not stated.
- No VTON-specific fps, latency or resolution figure from Decart for Lucy VTON 3.5 or 3.6 in realtime.
- LiveVVT's inference GPU and peak memory; whether its code or weights will be released.
- MagicTryOn-1.3B speed and memory: not published.
- Eevee speed: not published beyond needing enough memory for Wan2.1-VACE-14B.

## 4. Inputs: pre-recorded clip, masks, DensePose/pose; can it handle a webcam close-up (head to waist, seated)?

### Takeaway
All open models need a **pre-recorded clip** plus heavy per-frame preprocessing:
- agnostic masks
- agnostic (garment-removed) person video
- usually DensePose
- sometimes OpenPose, SMPL or a garment caption

None is built for live webcam input. **Eevee is the only one designed around close-up framing.** No paper or issue reports results on seated, head-to-waist webcam footage.

### Cited Findings
- **MagicTryOn (custom video)** — [README](https://github.com/vivoCameraResearch/Magic-TryOn)
  - Inputs: `mask.mp4`, `agnostic.mp4`, `densepose.mp4`, a garment caption and a garment line map.
  - Preprocessing: Qwen2.5-VL-7B caption, AniLines line map, an agnostic-mask script, a masked-person script, then DensePose through detectron2.
  - It has separate upper and lower scripts; dress masks need editing.
- **ViViD**: `videos`, `agnostic`, `agnostic_mask`, `densepose` and `cloth` + `cloth_mask` per clip. [GitHub ViViD](https://github.com/alibaba-yuanjing-aigclab/ViViD)
- **Eevee**: text caption, garment detail image (VACE reference), agnostic video and mask video. Masks come from OpenPose or Grounded SAM-2. The dataset adds **close-up** try-on videos because close-ups "demand high-fidelity preservation of garment details". [GitHub AMAP-ML/Eevee](https://github.com/AMAP-ML/Eevee)
  - A user asks whether full-outfit product images work at inference, since Eevee trains on garment detail references. No answer yet. [Eevee issue #6](https://github.com/AMAP-ML/Eevee/issues/6)
- **3DV-TON** — [GitHub 3DV-TON](https://github.com/2y7c3/3DV-TON)
  - Steps: agnostic mask (upper, lower or overall); a GVHMR SMPL video; an image try-on keyframe (e.g. CatVTON); a textured 3D guidance (code unreleased); DensePose.
- **SwiftTry**: DWPose keypoints plus an inpainting mask. [GitHub SwiftTry](https://github.com/VinAIResearch/SwiftTry)
- **OmniVTON++** (image): agnostic mask, pseudo-person image, garment masks, OpenPose, DensePose UV, TAPPS parsing, skin colour and a garment-type code. [GitHub OmniVTON-PlusPlus](https://github.com/Jerome-Young/OmniVTON-PlusPlus)
- **OmniTryOn** claims to be "prior-free": no garment masks. It caches wearables from the first frame and handles several items in one pass. [arXiv 2606.08514](https://arxiv.org/abs/2606.08514)
- **TripVVT** replaces garment masks with a "human-mask prior" for in-the-wild clips with clutter and several people. [arXiv 2604.27958](https://arxiv.org/abs/2604.27958)
- **LiveVVT** (streaming) still needs an inpainting mask, a DensePose map and an agnostic image per frame. At deployment it also needs a **frontal A-pose keyframe** of the person. [arXiv 2608.26714](https://arxiv.org/html/2608.26714)
  - Its stated failure modes: severe illumination change, self-occlusion, extreme articulation, large out-of-plane rotation, fast-moving body parts and fine garment boundaries.
- **Dress&Dance** needs only one user image plus a motion reference video. It animates the person rather than redrawing their real video. [arXiv 2508.21070](https://arxiv.org/abs/2508.21070)
- **Lucy VTON** takes only the live camera feed plus a garment image and/or text. Decart says that if the garment photo shows a person wearing it, run it through an image editing model first. [Decart docs](https://docs.platform.decart.ai/models/realtime/virtual-try-on)
- **Lucy-Edit-Dev** (open, non-commercial) needs only an input video plus a text prompt, with no masks or pose. It cannot take a garment photo. [HF Lucy-Edit-Dev](https://huggingface.co/decart-ai/Lucy-Edit-Dev)

### Inferences
- **What a live webcam pipeline with any open model would need:**
  - real-time segmentation, DensePose and agnostic masking on every frame, which adds latency before the diffusion model even starts;
  - for LiveVVT-style streaming, a frontal A-pose capture first;
  - a seated, head-to-waist framing, which differs from the full- and half-body standing training data (VITON-HD, DressCode, ViViD, TikTokDress).
- Upper-body garments are the realistic target for a webcam close-up. MagicTryOn's own failures on shorts and dresses (missing or split legs) are irrelevant when the legs are off-frame.

### Gaps
- No evidence, from papers, issues or demos, of any open model run on seated webcam footage.
- No published robustness numbers for partial-body crops, for example a cropped torso with arms only.
- Whether Eevee's close-up data includes seated or desk framing is not stated.

## 5. What practitioners report (GitHub issues, HF discussions, Reddit)

### Takeaway
Practitioner feedback is almost all in GitHub issues; no Reddit discussion of these models surfaced. Users keep reporting the same problems:
- results on their own footage are much worse than the showcase (ViViD, MagicTryOn);
- loss of garment text and logos, and flicker;
- body-shape failures with lower-body garments;
- heavy VRAM needs (14B models on 8–24 GB cards need CPU offload and take minutes);
- broken setup scripts.

Several authors promised releases (DreamVVT open source, ViViD training code, MagicTryOn real-time) that never fully came.

### Cited Findings
**MagicTryOn**
- An RTX 4060 8 GB user got poor results after swapping the UMT5-XXL encoder for umt5-base to fit memory. The maintainer replied: "The 14B model cannot be fully run on an RTX 4060 with 8GB of VRAM". [issue #4](https://github.com/vivoCameraResearch/Magic-TryOn/issues/4)
- A user reported "at least three minutes" per single image. The cause was `sequential_cpu_offload`; disabling it OOMs on smaller cards. Multi-GPU inference hit xfuser and transformers version conflicts. [issue #14](https://github.com/vivoCameraResearch/Magic-TryOn/issues/14)
- Shorts produced "missing legs" and dresses produced "split-leg artifacts". The maintainer confirmed these occur and attributed them to "limitations of mask-guided conditioning". [issue #23](https://github.com/vivoCameraResearch/Magic-TryOn/issues/23)
- July 2026: "outputs I obtain are noticeably worse than the ones shown in the showcase" with the default inference script. No reply. [issue #29](https://github.com/vivoCameraResearch/Magic-TryOn/issues/29)
- Turbo, Apr 2026: weights were released, but users first found no inference script, then hit `ModuleNotFoundError: No module named 'magictryon_turbo.models.wan.wan_base'`. [issue #27](https://github.com/vivoCameraResearch/Magic-TryOn/issues/27)
- Several users asked for real-time camera or stream try-on, for example 1080x1920 at 25 FPS on an RTX 4090. The maintainer pointed to the future distilled 4-step model. [issue #16](https://github.com/vivoCameraResearch/Magic-TryOn/issues/16); [issue #24](https://github.com/vivoCameraResearch/Magic-TryOn/issues/24)

**ViViD**
- Users who prepared their own masks, DensePose and garment masks report results far from the demo: "garment details aren't extracted properly". They ask how to keep printed text and logos, avoid flicker when turning, and get sharper output (steps 35, CFG 5). [issue #31](https://github.com/alibaba-yuanjing-aigclab/ViViD/issues/31)
- Similar reports: "感觉效果不是很好" (results not great); "unable to get good results"; "strange result", where a ComfyUI-node developer could not reproduce the demo. [issue #30](https://github.com/alibaba-yuanjing-aigclab/ViViD/issues/30); [issue #19](https://github.com/alibaba-yuanjing-aigclab/ViViD/issues/19); [issue #10](https://github.com/alibaba-yuanjing-aigclab/ViViD/issues/10)
- Training code was requested repeatedly from 2024 to 2025 and never released. The repo's last push was June 2024. [GitHub ViViD issues](https://github.com/alibaba-yuanjing-aigclab/ViViD/issues)

**DreamVVT**
- Users ask for weights or Volcengine deployment with no answer. One commenter says it is "不可能开源" (impossible it'll be open-sourced) and points people to MagicTryOn instead. [issue #2](https://github.com/Virtu-Lab/DreamVVT/issues/2); [issue #4](https://github.com/Virtu-Lab/DreamVVT/issues/4)

**Search for community discussion**
- The HF model page for MagicTryOn-Turbo shows no community discussion content. [HF MagicTryOn-Turbo](https://huggingface.co/LuckyLiGY/MagicTryOn-Turbo)
- On the CatV2TON HF paper page, a commenter asked whether it would be released as open source. [HF papers 2501.11325](https://huggingface.co/papers/2501.11325)

**Author-acknowledged weaknesses**
- LiveVVT names residual errors at fine garment boundaries, in heavily occluded regions and on fast-moving body parts, and limited future context hurting abrupt motion. [arXiv 2608.26714](https://arxiv.org/html/2608.26714)
- LiveMirror reports trousers below the hem still get recoloured in about 3–4% of pairs, and residual flicker from its warp-between-keyframes design. [arXiv 2611.30461](https://arxiv.org/abs/2611.30461)

### Inferences
- The gap between showcase and own footage is the most consistent complaint. It comes mostly from preprocessing quality (masks, DensePose) and domain shift from ViViD-style fashion clips.
- A team should budget substantial effort on the preprocessing pipeline, not just the model.
- Hands, faces and identity drift are not prominent in the issue threads, probably because few people run these models on long, close-up footage. The failures people do report are about the garment and the body region: logos, legs, flicker.

### Gaps
- No Reddit, X or Discord practitioner reports were found: a Reddit-targeted web search returned only papers and repos. Hugging Face discussion tabs had no substantive content.
- No practitioner reports at all on Eevee (LoRA released Aug 2026), OmniTryOn, MagicTryOn-1.3B or Turbo quality beyond setup errors.
