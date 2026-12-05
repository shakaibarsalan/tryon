# Few-step and one-step distillation code for a ~1B MMDiT rectified-flow try-on model (checked 5 Dec 2026)

Scope: what we can reuse or learn from to turn FASHN VTON 1.5 (972M, pixel-space MMDiT, rectified flow, 864x576) into a sharp 1-2-step student on Kaggle T4 x2 (fp16 only, no FlashAttention-2), within about 10-25 GPU-hours per training round. This adds to, and in one place corrects, `reports/Own live video try on models.md` (section "A distilled FASHN keyframe mirror fits a zero budget") and `research_notes/Own live video try on models/realtime_video_diffusion.md`. Those notes already cover DirectTryOn's headline numbers, MagicTryOn-Turbo (4-step DMD, CC BY-NC-SA), LiveMirror (CatVTON + LCM-LoRA) and the FoxBaze report that Qwen-Image-Edit Lightning LoRAs work badly with a try-on LoRA; they are not repeated here except where new detail changes them. Dates are first arXiv or release dates; anything from before 2026 is marked as older. "Our setup" refers to `distill/train.py` and `vton-server/student.py` in this repo: a rank-32 LoRA (29.8M of 972M params, about 3%), L2 + LPIPS(VGG) against the teacher image from the same noise, Euler steps on upstream's shifted schedule (mu = 1.5).

**Correction to the earlier report.** The report estimates one- to two-step FASHN distillation at "9-72 H100-hours (estimate from DirectTryOn's ~9 h on 1-8 GPUs)". DirectTryOn's paper says its LADD stage ran 40 epochs in about 9 hours **on 16 PPU-810E processors with 100 GB each** (VITON-HD), and 20 epochs in about 18 hours on DressCode ([DirectTryOn](https://arxiv.org/html/2605.12939)). That is about 144 and 288 accelerator-hours, so the earlier range was too low by roughly 2-16x. This does not include the 6-11 days of Stage-1 teacher straightening.

## 1. Which few-step distillation methods have public training code that works on rectified-flow / MMDiT models?

### Takeaway
The best single codebase to borrow from is NVIDIA FastGen (Apache-2.0, 2026). It implements KD (our current regression), LADD, DMD2, Phased DMD, sCM/TCM/MeanFlow and Self-Forcing behind one trainer, with FLUX.1/FLUX.2/Qwen-Image/Wan networks, but no SD3/SANA wrapper and no stated LoRA support. Among single-method repos with MMDiT training code and a permissive licence, the most relevant are TwinFlow (SD3.5 training code, no extra networks), pi-Flow (L2-only, LoRA with tied base weights), eDMD and TDM (4-step DMD-family, SD3-Medium results), and PCM (older, SD3 LoRA script). The continuous-time consistency family (sCM, SANA-Sprint, rCM, MeanFlow) gives the best published 1-2-step numbers but needs JVPs through attention plus architecture changes, which is a poor fit for fp16 T4s without FlashAttention-2.

### Cited Findings

**Summary table** (numbers are each source's own; "n/s" = not stated in the source I read)

| Method (date) | Code / repo | Licence (code; weights) | MMDiT/RF evidence | LoRA-only training | Compute reported | Quality at 1 / 2 / 4 steps |
|---|---|---|---|---|---|---|
| **NVIDIA FastGen** (2026, v0.1.0) | [NVlabs/FastGen](https://github.com/NVlabs/FastGen) | Apache-2.0 | FLUX.1, FLUX.2, Qwen-Image, Wan2.1/2.2, Cosmos, LTX-2; SD3 and SANA not listed; custom networks supported | not mentioned | DDP/FSDP2, examples on 8 GPUs; torch>=2.10 | used for Qwen-Image-Flash (4-step DMD2) and Baseten FLUX.2 (8-step DMD2); no FID table in README |
| **DMD2** (May 2024, older) | [tianweiy/DMD2](https://github.com/tianweiy/DMD2) | CC BY-NC-SA 4.0 | UNet only (SD1.5, SDXL) | 4-step LoRA released; 1-step only as full UNet; README: LoRA training "slower than full finetuning and takes the same amount of memory" | SDXL: 64 A100, batch 128, 20K (4-step) / 25K (1-step) iterations, about 60 h | SDXL FID 19.01 (1 step), 19.32 (4 step) vs teacher 19.36; patch FID 26.98 / 20.86 vs 21.38 |
| **LADD** (Mar 2024, older; SD3-Turbo) | no official code; implemented in FastGen and in SANA-Sprint's repo | n/a | SD3 MMDiT student and teacher | n/s | 10K-iteration experiments | SD3-Turbo matches SD3 image quality "in four instead of 50 steps"; 1-step inpainting FID 9.44 vs 8.94 for the 50-step teacher |
| **SANA-Sprint** (Mar 2025, older) | [NVlabs/Sana](https://github.com/NVlabs/Sana) | weights Apache-2.0 per a mirror card; code licence not checked | SANA linear-attention DiT; claims it can help FLUX/SD3 but untested | full fine-tune | 32 A100; teacher prep 5K iter at batch 1,024; distillation 20K iter at batch 512 | 0.6B FID 7.04 / 6.54 / 6.48; 1.6B 7.69 / 6.50 / 6.54 (1/2/4 steps) |
| **rCM** (Oct 2025, older; ICLR 2026) | [NVlabs/rcm](https://github.com/NVlabs/rcm) | Apache-2.0 | Wan2.1 1.3B/14B, Cosmos | not mentioned | 8-GPU torchrun examples, FSDP2, FlashAttention-2 JVP kernel | "high quality in only 2~4 steps"; 1/2/4-step samples |
| **TDM** (Mar 2025, older; ICCV 2025) | [Luo-Yihong/TDM](https://huggingface.co/luo-yihong/tdm_cogvideox-2b_lora) links github.com/Luo-Yihong/TDM | code licence n/s | SD3 LoRA released; PixArt-α DiT | "TDM-LoRA" trained image-free; SD3 release is a LoRA | PixArt-α: **500 iterations, 2 A800-hours**, batch 32; SDXL 2 A800-days | SD1.5 HPS 28.90 (1 step), 31.31 (4 step); SD3-Medium 4-step HPSv3++ 10.386 vs teacher 8.554 (eDMD's table) |
| **eDMD** (Nov 2026) | [Westlake-AGI-Lab/eDMD](https://github.com/Westlake-AGI-Lab/eDMD) | Apache-2.0 per search listing; not confirmed on the repo | SD3-Medium, FLUX.2-klein 4B/9B, Qwen-Image-2.1 | n/s | 2,000 updates on 191,500 prompts (SD3, FLUX.2); 5 fake updates per student update; no real images | 4-step only. SD3-Medium HPSv3++: teacher 8.554, DMD2 10.270, TDM 10.386, eDMD 11.171 |
| **Phased DMD** (Oct 2025; CVPR 2026) | project page links [ModelTC/Wan2.2-Lightning](https://github.com/ModelTC/Wan2.2-Lightning); also in FastGen | n/s | Qwen-Image 20B, Wan2.2 28B | n/s | n/s | 4 steps, CFG 1; better diversity than DMD2 (Wan2.1 image LPIPS-diversity 0.544 vs 0.521) |
| **Decoupled DMD** (Nov 2025; ICLR 2026) | paper points to [Tongyi-MAI/Z-Image](https://huggingface.co/TONGYI-MAI/Z-Image-Turbo); training script not confirmed | Z-Image-Turbo weights Apache-2.0 (not re-checked here) | Z-Image (S3-DiT) | n/s | n/s | 8-step Z-Image-Turbo |
| **TwinFlow** (Dec 2025; ICLR 2026) | [inclusionAI/TwinFlow](https://github.com/inclusionAI/TwinFlow) | Apache-2.0 | training code "on SD3.5 and OpenUni under src"; Qwen-Image-20B weights | not mentioned | "easy to scale on 20B full-parameter training"; no numbers | GenEval 0.83 (v1) / 0.86 (v2) at 1 NFE; Qwen-Image-20B at 1 NFE matches the 100-NFE original on GenEval and DPG |
| **pi-Flow** (Oct 2025; ICLR 2026) | [Lakonik/piFlow](https://github.com/Lakonik/piFlow) | Apache-2.0 (base-model licences still apply) | FLUX.1-12B, FLUX.2, Qwen-Image-20B | **yes: LoRA with base weights tied across teacher, student and EMA** | DDP/FSDP; hours n/s; latest news 21 Nov 2026 | 4-step models released; no 1-step model |
| **RDM** (Jul 2026) | [vita-epfl/RDM](https://github.com/vita-epfl/RDM) | Apache-2.0 | FLUX.2 klein-4B (4-step teacher) | no, full fine-tune | **~90 GPU-hours (8x H200)** to step 180 | 1-step GenEval 0.8258 vs 4-step teacher 0.7944 (naive 1 step ~0.42) |
| **Flash Diffusion** (2024, older) | [gojasper/flash-diffusion](https://github.com/gojasper/flash-diffusion) | CC BY-NC 4.0 | SD3 training script included (plus SD1.5, SDXL, PixArt) | LoRA-compatible checkpoints | "several GPU hours" | 4 NFE |
| **PCM** (2024, older) | [G-U-N/Phased-Consistency-Model](https://github.com/G-U-N/Phased-Consistency-Model) | Apache-2.0 | SD3 LoRA weights and training script (19 Jun 2024) | yes | SD1.5 on 8 A800; "a single GPU can also achieve good results" | SD3 2-step and 4-step deterministic LoRAs; no FID table |
| **Hyper-SD** (2024, older) | weights only, [ByteDance/Hyper-SD](https://huggingface.co/ByteDance/Hyper-SD) | weights; card licence not shown | SD3 CFG LoRAs (4/8/16 step), FLUX.1-dev LoRAs (8/16 step) | LoRAs | training code withheld ("company policy", [HF discussion](https://huggingface.co/ByteDance/Hyper-SD/discussions/18)) | SDXL/SD1.5 unified 1-step LoRAs exist |
| **LCM-LoRA** (2023, older) | [diffusers consistency_distillation](https://github.com/huggingface/diffusers/tree/main/examples/consistency_distillation) | Apache-2.0 (diffusers) | SD1.5 and SDXL scripts only; nothing for SD3 or FLUX | yes (rank 64 example) | 1,000 steps, batch 12, fp16 | n/s in README |
| **Shortcut models** (Oct 2024, older) | kvfrans/shortcut-models | MIT per a third-party index | trained from scratch, not a distillation of a pretrained model | n/a | n/s | "a remaining gap between many-step and one-step quality" |

**Per-method details**

- **FastGen** lists trajectory-matching methods "CM, ECT, sCM, TCM, MeanFlow, AYF, KD, CausalKD, PDD", distribution-matching methods "DMD2, f-Distill, Phased DMD, LADD, AnyFlow, CausVid, Self-Forcing, Causal-Forcing", and SFT. It says it is "designed to be agnostic to the network and data" but "Not all combinations of methods and networks are currently supported". Results in READMEs come from "FastGen v0.1.0"; it pins `torch>=2.10,<2.11`. — [FastGen README](https://raw.githubusercontent.com/NVlabs/FastGen/main/README.md)
- **Qwen-Image-Flash** (NVIDIA, 23 Jul 2026), built with FastGen: "a four-step, DMD2-distilled version of Qwen/Qwen-Image", static shift-3 schedule with sigmas [1.0, 0.9, 0.75, 0.5, 0.0], teacher CFG 4.0 baked in. Data: 1,000,000 teacher-generated 1024x1024 images, of which "a subset" was used. Full 20B weights, NVIDIA Open Model Agreement ("ready for commercial or non-commercial use"). Qwen-Image-Bench: teacher 49.070, Lightning 46.980, Flash 47.080. — [HF card](https://huggingface.co/nvidia/Qwen-Image-Flash)
- **DMD2** ablations on SDXL (4-step, 10K COCO prompts): without GAN FID 26.90 / patch FID 27.66; without distribution matching 13.77 / 27.96; full DMD2 19.32 / 20.86. On ImageNet-64, removing the regression loss without TTUR gives 3.48 FID; with TTUR 2.61; adding the GAN gives 1.51. Hyperparameters: 5 fake-score updates per generator update; SDXL generator lr 5e-7; GAN weight 3e-3 (ImageNet) and 1e-3 (SD1.5, stage 2 only, 5K iterations at lr 5e-7); the GAN head is a small conv classifier on the fake-score network's bottleneck; 500K LAION images as GAN "real" data; 4-step timesteps 999, 749, 499, 249. — [DMD2 paper](https://arxiv.org/html/2405.14867v2). The 1-step SDXL generator is conditioned at timestep 399, not 999. — [DMD2 README via search](https://github.com/tianweiy/DMD2)
- **LADD** student timesteps: training on t ∈ [1, 0.75, 0.5, 0.25]; 2-step inference at t ∈ [1, 0.5]; for >512² a warm-up of p = [0, 0, 0.5, 0.5] then p = [0.7, 0.1, 0.1, 0.1] after 500 iterations. "Synthetic data significantly outperforms real data"; with synthetic data a distillation loss "offers no advantage" so the adversarial loss alone is used. Student size had the largest effect on quality, "surpassing both data quality and teacher model size". SD3-edit (channel-concatenated conditioning) at one step "matches the performance of its teacher" but loses control over guidance strength. — [LADD](https://arxiv.org/html/2403.12015)
- **SANA-Sprint** loss ablation: sCM only FID 8.93, LADD only 12.20 (unstable), sCM + LADD 8.11; sCM:LADD weight 1:0.5 by default. Converting a flow-matching model to TrigFlow needed a dense time embedding (c_noise(t) = t instead of 1000t) and QK RMS-norm, applied in a 5K-iteration teacher fine-tune. Because PyTorch has no FlashAttention JVP kernel, the method relies on linear attention to get JVPs. — [SANA-Sprint](https://arxiv.org/html/2503.09641v4)
- **rCM** ships a Triton FlashAttention-2 JVP kernel (`rcm/utils/flash_attention_jvp_triton.py`) and installs FlashAttention-2 v2.7.4.post1. — [NVlabs/rcm](https://github.com/NVlabs/rcm). FlashAttention-2 supports Ampere, Ada and Hopper GPUs, and Turing (T4) users are pointed to FlashAttention 1.x. — [flash-attention README](https://github.com/Dao-AILab/flash-attention)
- **MeanFlow-style flow maps from a pretrained model.** Decoupled MeanFlow turns a pretrained flow model into a flow map by conditioning only the final blocks on the next timestep, and reports that fine-tuning only the decoder "substantially accelerates sampling while preserving quality"; code link given as github.com/kyungmnlee/dmf. — [DMF](https://arxiv.org/html/2510.24474v1). A 2026 paper scales MeanFlow distillation to FLUX.1-dev (12B) and HunyuanImage 3.0 (80B); no code link seen. — [arXiv 2605.17834](https://arxiv.org/pdf/2605.17834). MeanFlow's training target uses a Jacobian-vector product. — [MeanFlow](https://arxiv.org/abs/2505.13447)
- **TDM** conditions student and fake score on the target step count K. Without that conditioning SD1.5 HPS drops from 28.90 to 26.11 at 1 step and from 31.31 to 29.39 at 4 steps. Learning rates: generator 2e-6, fake score 2e-5 (SD1.5, PixArt); AdamW β1 = 0. Image-free: uses only JourneyDB prompts. — [TDM](https://arxiv.org/html/2503.06674v2). The SD3 LoRA must be loaded at scale 0.125. — [TDM_sd3_lora](https://huggingface.co/Luo-Yihong/TDM_sd3_lora)
- **eDMD** trains one shared fake model only on the student's final outputs; on FLUX.2-klein-4B, 4-step HPSv3++ at a fixed 2K-update budget: DMD2 11.055, TDM 10.254, eDMD 12.699 (teacher 9.236). DMD2 was run without its GAN loss in these comparisons. — [eDMD](https://arxiv.org/html/2611.17194)
- **Decoupled DMD** argues that "CFG Augmentation" is the "engine" of DMD-style distillation and distribution matching is a "regularizer", and decouples their noise schedules; it is the algorithm behind 8-step Z-Image-Turbo. — [Decoupled DMD](https://arxiv.org/abs/2511.22677), [Z-Image-Turbo card](https://huggingface.co/TONGYI-MAI/Z-Image-Turbo)
- **TwinFlow** needs no discriminator, frozen teacher or fake-score network; the authors contrast this with VSD, SiD and DMD/DMD2, which need three models. — [TwinFlow HF README](https://huggingface.co/inclusionAI/TwinFlow/blob/main/README.md), [arXiv](https://arxiv.org/abs/2512.05150)
- **pi-Flow** uses "a single L2 loss between the policy and the teacher, with no JVPs, auxiliary networks, or GANs". — [search summary of arXiv 2510.14974](https://arxiv.org/abs/2510.14974); LoRA with tied base weights — [piFlow README](https://github.com/Lakonik/piFlow)
- **RDM**'s loss is a "per-encoder self-normalized ∇log(MMD²)" over 10 frozen vision encoders (Inception, ConvNeXt, MAE, CLIP, DINOv3, PE-core, SigLIP2, AIMv2, WebSSL-DINO, DreamSim). — [RDM card](https://huggingface.co/epfl-vita/flux2-klein-1step-rdm)
- **Teacher-Feature Drifting** (May 2026) uses the teacher's own hidden states as features for a drifting-model objective; 1-step SDXL FID 18.4; no code link found. — [arXiv 2605.07327](https://arxiv.org/abs/2605.07327)
- **Older reflow-family items.** PeRFlow (May 2024) has public training and inference code at magic-research/piecewise-rectified-flow; licence not confirmed. — [PeRFlow](https://arxiv.org/abs/2405.07510). SwiftBrush v1 weights are CC BY-NC-SA 4.0. — [HF swiftbrush](https://huggingface.co/thuanz123/swiftbrush)

### Inferences
- Our current method is what FastGen calls KD: regression from fixed noise to the teacher's output (my reading of the method list). FastGen's LADD and DMD2 implementations are the cleanest Apache-2.0 reference code to copy loss functions from, even if we never run its trainer. Wrapping FASHN as a FastGen network is probably more work than porting one loss into `train.py`.
- **JVP methods (sCM, SANA-Sprint, rCM, MeanFlow) are a bad fit for this round.** They need forward-mode autodiff through attention. The only fast kernel is FlashAttention-2-based, which T4s cannot run. SANA-Sprint also needed architecture changes and a teacher fine-tune at batch 1,024. In fp16 the JVP is a further numerical risk (no direct source; my judgement).
- **DMD-family methods fit LoRA well on paper.** Our `student.py` already switches adapters on and off over one frozen base, so a second adapter could serve as the fake score (as pi-Flow ties base weights). The real cost is passes, not memory: DMD2 and eDMD use 5 fake-score updates per generator update plus guided teacher passes. My estimate is 3-5x the per-step cost of our current loop, or about 100-400 generator steps per round. TDM's PixArt result (500 iterations at batch 32) suggests that could be enough for 4 steps, but not clearly for 1-2 steps.
- TwinFlow is the only permissive repo I found with training code on an MMDiT (SD3.5) that reports strong 1-NFE text-to-image results and needs no extra network. It is worth reading, but it is unproven on conditional tasks and gives no LoRA or compute figures.

### Gaps
- AMD Nitro-1, InstaFlow code status and licence, SwiftBrush v2 code, and Flash Diffusion's full loss set (the README describes only the distillation loss) were not verified.
- Licences of the TDM, OSEDiff, WaDi and Phased DMD code, and the eDMD licence on the repo itself, were not confirmed.
- No source reports any of these methods trained in fp16 on Turing GPUs. Whether FastGen's torch 2.10 pin runs on Kaggle's T4 image was not checked.
- No source gives memory figures for LoRA-only DMD on a ~1B model.

## 2. Which losses or tricks fix the blur of a 1-step student trained only with L2 + LPIPS to a teacher?

### Takeaway
The best-evidenced fix is to **keep the regression loss and add an adversarial loss whose "real" samples are the teacher's own outputs**. Diffusion2GAN did exactly our setup (noise-to-teacher-image pairs, perceptual regression) and closed most of the gap to the teacher only once it added a conditional GAN: FID 14.72 to 9.45, against 8.74 for the teacher. DMD2, ADD, LADD, OSEDiff and DirectTryOn all point the same way. Two cheap discriminator choices suit a pixel-space model:
- **ADD-style:** a frozen DINOv2 ViT-S on the output pixels, with small trainable heads.
- **LADD/DirectTryOn-style:** small conv heads on the frozen teacher's own hidden states, which can also "see" the garment condition.

Distribution-matching terms such as VSD, DMD or RDM also sharpen, but they cost more passes.

### Cited Findings
**Regression alone is blurry, and a GAN fixes most of it (Diffusion2GAN, ECCV 2024, older)**
- The paper notes that direct regression from noise to the ODE solution "yields blurry outputs". It frames distillation as paired image-to-image translation trained on noise-to-image pairs from the teacher. — [Diffusion2GAN](https://arxiv.org/html/2405.05967v3)
- **Regression only** (SD1.5 with CFG 3, 20K iterations, batch 256), FID / CLIP:
  - pixel LPIPS 25.94 / 0.288
  - latent MSE 110.55
  - pseudo-Huber 87.60
  - E-LatentLPIPS 22.95
  - E-LatentLPIPS at batch 2048: **14.72**

  — [Diffusion2GAN](https://arxiv.org/html/2405.05967v3)
- **Adding the GAN**, starting from the best regression model:
  - GigaGAN discriminator: 13.97
  - diffusion discriminator initialised from the teacher UNet: 12.04
  - plus z-conditioning: 11.97
  - plus single-sample R1 (γ = 0.01 every 16 steps): 10.60
  - plus multi-scale: 9.58
  - plus mix-and-match augmentation: **9.45**
  - teacher: 8.74

  The generator loss is L = L_E-LatentLPIPS + λ_GAN·L_GAN, with λ_GAN = 0.25 for SD and 1.0 for SDXL. The discriminator's "real" samples are the teacher's ODE outputs ("we did not use any real images"). The SD-CFG-3 run used 3.0M pairs: 150K regression iterations, then 10K GAN iterations, on 16 GPUs (43.6 GPU-days). — [Diffusion2GAN](https://arxiv.org/html/2405.05967v3)

**Distribution-matching students: the GAN term buys the fine detail (DMD2, 2024, older)**
- Without the GAN, SDXL patch FID (a detail measure) is 27.66, against 20.86 with it, and FID is 26.90 against 19.32. — [DMD2](https://arxiv.org/html/2405.14867v2)

**What the discriminator should look at (ADD, Nov 2023, older)**
- Feature networks compared, FID / CLIP:
  - DINOv2 ViT-S: 20.6 / 0.319 (best)
  - DINOv1 ViT-S: 21.5
  - CLIP ViT-L: 23.3
  - DINOv2 ViT-L: 24.0

  — [ADD](https://arxiv.org/html/2311.17042)
- Conditioning the heads on text and on an image embedding (the DINOv2 ViT-L CLS token) helped: 21.2 with no conditioning, 21.1 with the image only, 20.6 with both. — [ADD](https://arxiv.org/html/2311.17042)
- Loss settings: hinge loss; R1 γ = 1e-5 computed on the head inputs, not on pixels; distillation weight λ = 2.5. — [ADD](https://arxiv.org/html/2311.17042)
- Ablations ran only 4,000 iterations at batch 128. Adversarial-only training already gives 20.8, and adversarial + distillation gives 20.6. — [ADD](https://arxiv.org/html/2311.17042)

**Discriminator on the teacher's own features (LADD, Mar 2024, older)**
- The discriminator uses the frozen teacher: noisy inputs go through it, the tokens after each attention block are reshaped to 2D, and independent conv heads score each layer. The heads are conditioned on noise level and pooled text embedding. — [LADD](https://arxiv.org/html/2403.12015)
- **The noise level fed to the discriminator controls what it judges.** Biasing toward low noise gives "realistic textures but missing global coherence". Very high noise (m = 2, s = 2) loses fine detail. They chose logit-normal(m = 1, s = 1). — [LADD](https://arxiv.org/html/2403.12015)
- SANA-Sprint used a LADD discriminator noise distribution of (P_mean, P_std) = (−0.6, 1.0). LADD on its own was unstable there (FID 12.20). — [SANA-Sprint](https://arxiv.org/html/2503.09641v4)

**The same recipe applied to try-on (DirectTryOn, May 2026)**
- The student is initialised from the teacher. The losses are:
  - a reconstruction loss on the predicted clean latent against offline teacher outputs (type and weight not stated)
  - an adversarial loss in which teacher targets and student predictions are re-noised, passed through the frozen teacher, and scored from hidden states of 8 of the 24 SD3-Medium blocks by "lightweight convolutional discriminator heads"
- Settings: lr 1e-5, batch 48.
- Result: one-step unpaired VITON-HD FID went from 9.53 (straightened teacher sampled in 1 step) to 8.59 after LADD.
- Stage 1 also used a "garment preservation loss" (α = 0.1) and a self-consistency loss (β = 0.05).
- No code or weights statement.

— [DirectTryOn](https://arxiv.org/html/2605.12939)

**Regression + VSD with LoRA on a conditional one-step task (OSEDiff, Jun 2024, older; real-world super-resolution)**
- Data loss MSE + 2·LPIPS, plus a latent VSD regulariser (weight 1). — [OSEDiff](https://arxiv.org/html/2406.08177v3)
- LoRA rank 4 on the generator and on the fine-tuned regulariser (8.5M trainable of 1,775M). lr 5e-5, batch 16, about 1 day on 4 A100s. — [OSEDiff](https://arxiv.org/html/2406.08177v3)
- Ablation on RealSR, LPIPS / MUSIQ / CLIPIQA:
  - without VSD: 0.2934 / 65.23 / 0.5876
  - GAN loss instead: 0.2760 / 67.29 / 0.6254
  - latent VSD: 0.2921 / 69.09 / 0.6693

  — [OSEDiff](https://arxiv.org/html/2406.08177v3)
- Code: [cswry/OSEDiff](https://github.com/cswry/OSEDiff).

**Discriminator-free distribution matching in feature space (RDM, Jul 2026)**
- MMD over 10 frozen encoders' features lifts a naive 1-step FLUX.2-klein from GenEval ~0.42 to 0.8258, above its 4-step teacher (0.7944). Cost: ~90 H200-hours, full fine-tune. — [RDM](https://huggingface.co/epfl-vita/flux2-klein-1step-rdm)

**Timestep shift in published few-step LoRAs**
- FLUX.1-Turbo-Alpha trained with "time shift as 3" at a fixed guidance of 3.5. — [FLUX.1-Turbo-Alpha](https://huggingface.co/alimama-creative/FLUX.1-Turbo-Alpha)
- Qwen-Image-Lightning: "We use shift=3 in distillation". — [lightx2v HF card via search](https://huggingface.co/lightx2v/Qwen-Image-Lightning)
- Qwen-Image-2.1-Lightning uses 4 sigmas [1.0, 0.75, 0.5, 0.25]. — [card](https://huggingface.co/lightx2v/Qwen-Image-2.1-Lightning)
- Qwen-Image-Flash uses [1.0, 0.9, 0.75, 0.5]. — [card](https://huggingface.co/nvidia/Qwen-Image-Flash)

**Few-step LoRAs still blur fine detail**
- Qwen-Image-Lightning's README warns that on hair-like details "the distilled models may yield outputs that appear either noticeably blurred or excessively sharpened", and that the base model is better at dense or small text. — [Qwen-Image-Lightning](https://github.com/ModelTC/Qwen-Image-Lightning)

**DINOv2 itself**
- The DINOv2 ViT-S/14 backbone has about 21M parameters, and the code and weights are Apache-2.0. — [DINOv2 repo](https://github.com/facebookresearch/dinov2)

### Inferences
- **Why our 1-step student is soft.** From fixed noise, the teacher's image is a deterministic target. The student blurs where it cannot resolve the noise-dependent detail (fabric micro-texture, hair, skin), so L2/LPIPS pulls it toward the average. A GAN term fixes exactly that. Logos, stripes and text are set by the condition, not the noise, so if *those* are soft the cause is capacity or conditioning. A quick diagnostic: compute val LPIPS separately inside and outside the garment region.
- **Cheapest add-on (my estimate: about 10-20% more time per step):** an ADD-style discriminator.
  - Frozen DINOv2 ViT-S (fp16) on the student's pixel output and on the teacher image, both cropped to the content box. Several small trainable heads on 3-4 layers.
  - Hinge loss with R1 on the head inputs.
  - Heads conditioned on a DINOv2 embedding of the garment photo, following ADD's image-conditioning result, so the discriminator penalises "real-looking but wrong garment".
  - Because FASHN works in pixel space there is no VAE decode, which is the cost LADD was invented to avoid.
- **More garment-aware but costlier (my estimate: about 1.5-2x per step):** LADD/DirectTryOn-style heads on 6-8 of FASHN's own frozen blocks, fed re-noised student and teacher images with the same person and garment conditioning. The fake branch needs a backward pass through the frozen 1B network's activations. DirectTryOn shows this works for try-on at one step, but at about 144 accelerator-hours per run on 100 GB devices.
- Following LADD's finding, a discriminator meant to restore texture should sample lower noise levels than LADD's default (m = 1). Too low loses global coherence. This is a tunable, not a proven setting for our model.
- Expect LPIPS-to-teacher to stop being a sufficient gate once a GAN is added: OSEDiff's sharper variants moved LPIPS only slightly while no-reference quality rose a lot. Add a realism or sharpness measure, such as KID against held-out teacher images, a high-frequency energy ratio, or CLIPIQA/MUSIQ, plus side-by-side crops of logos and text.
- **fp16 GAN stability on T4 (no source; standard practice):**
  - keep the discriminator heads and their optimiser in fp32
  - use hinge loss and a small R1
  - start the GAN weight low (Diffusion2GAN used 0.25; DMD2 used 1e-3 to 3e-3 on its own loss scale) and warm-start from the current regression LoRA, as Diffusion2GAN and DMD2 both added the GAN as a second stage

### Gaps
- I found no paper that tests a perceptual loss restricted to garment crops, or any garment-specific sharpening loss, for one-step try-on. DirectTryOn's "garment preservation loss" is not defined in detail on the HTML page I read.
- No source reports the ADD/LADD/DMD2 GAN terms trained in fp16 (all use bf16 or fp32 on A100-class hardware).
- No ablation isolates how much data or how many steps the GAN stage needs at our scale (thousands of pairs, batch 8). The closest are ADD (4K iterations × 128) and Diffusion2GAN (10K iterations × 256 for the GAN stage).

## 3. Are there one-step or few-step virtual try-on models or papers with code?

### Takeaway
No. As of 5 Dec 2026 there is still **no released one- or two-step image try-on model with code or weights**. DirectTryOn (1 step, SD3-Medium MMDiT, LADD) remains the only published one-step try-on result, with no release statement. The rest are:
- few-step but closed: MC-VTON (8 steps), Tstars-Tryon (DMD-distilled 5B), FDM-MFVT (6 steps)
- non-commercial: MagicTryOn-Turbo (4-step video), FastFit (cache-based speed-up, not step distillation)
- a general editor: Qwen-Image Lightning LoRAs (4 steps, with a try-on example on the card)

The names "TurboVTON", "VTON-Turbo", "OneStep VTON" and distilled CatVTON, IDM-VTON, Leffa or FitDiT variants did not turn up.

### Cited Findings
- **DirectTryOn** (13 May 2026, SJTU): 1 step, no CFG, 0.48 s at 768x1024 on a PPU-810E, against 9.24 s for 30-step OOTDiffusion. Unpaired FID / KID: VITON-HD 8.59 / 0.56, DressCode 5.08 / 0.95. No code or weights statement, and the arXiv HTML is CC BY-NC-SA 4.0 (the paper's own licence). It is initialised from SD3 Medium, whose licence would apply to any weights. — [DirectTryOn](https://arxiv.org/html/2605.12939), [search check, no repo found](https://huggingface.co/papers/2605.12939)
- **MC-VTON** (Jan 2025, older): FLUX.1-dev try-on, cut from "over 25 to just 8" steps with LADD in latent space; no code found. — [MC-VTON](https://arxiv.org/html/2501.03630v2)
- **Tstars-Tryon 1.0** (Apr 2026): a 5B DiT "streamlined ... to support low-latency live deployment". It combines CFG distillation and step distillation (DMD, Yin et al. 2024) to reach 3.92 s for single-garment try-on and 6.74 s for multi-garment; no weights found. — [Tstars-Tryon](https://arxiv.org/pdf/2604.19748)
- **FDM-MFVT** (Jun 2026): mask-free try-on with "comparable results to 30-step baselines with only 6 inference steps". It uses an outfit-aware noise-optimisation module and a new 30,000-pair MFVT dataset; code status not confirmed. — [FDM-MFVT](https://arxiv.org/pdf/2606.29319)
- **FastFit** (Aug 2025, older): SD1.5-inpainting multi-reference try-on. Its 3.5x speed-up comes from caching reference features, not from fewer steps. Inference code released; "FastFit Non-Commercial License" (seen via a README mirror). — [FastFit arXiv](https://arxiv.org/abs/2508.20586), [repo](https://github.com/Zheng-Chong/FastFit)
- **MagicTryOn-Turbo** (video): weights updated on HF on 19 Apr 2026, last commit 30 Apr 2026. Already covered in the earlier report: 4-step DMD, CC BY-NC-SA 4.0. — [Magic-TryOn](https://github.com/vivoCameraResearch/Magic-TryOn)
- **LiveMirror** (Nov 2026): names a 1-2-step distilled try-on student as future work. I found no released distilled checkpoint. — [LiveMirror](https://arxiv.org/html/2611.30461v1)
- **Qwen-Image-2.1-Lightning** (lightx2v, 13 Oct 2026):
  - a 4-step DMD LoRA for generation and editing, CFG off, sigmas [1.0, 0.75, 0.5, 0.25]
  - trained on 16 Ascend 910B NPUs with FP32 latents
  - the card shows a backpack try-on example at 40 vs 4 steps, with no metrics, and states no licence

  — [HF card](https://huggingface.co/lightx2v/Qwen-Image-2.1-Lightning), [ComfyUI wiki](https://comfyui-wiki.com/en/news/2026-10-13-qwen-image-2-1-lightning)
- **Layering Virtual Try-On** (Jul 2026) fine-tunes Qwen-Image-Edit with LoRA for try-on; few-step use not stated. — [arXiv 2607.22924](https://arxiv.org/html/2607.22924)
- An older (2024) KAIST paper reduces try-on sampling to one step with an altered diffusion model. I did not check its code or quality. — [arXiv 2403.07371](https://arxiv.org/abs/2403.07371v3)

### Inferences
- The only directly transferable try-on recipe is DirectTryOn's: initialise the student from the teacher, use a reconstruction loss to offline teacher outputs (which we already have), and add an adversarial loss from heads on frozen teacher blocks. It also argues that try-on trajectories are unusually straight. Our own numbers fit that: an untrained 2-step pass already reaches LPIPS 0.171, and 500 LoRA steps bring 1 step to 0.124. So the remaining gap is more likely sharpness than layout.
- Tstars-Tryon is evidence that a commercial team chose DMD-style step distillation plus CFG distillation for a "live" try-on product, but at 3.9 s it is not real-time.
- For a commercial product, nothing on this list can be reused as weights: each is closed, non-commercial or a general editor. FASHN plus our own distillation remains the only clean path.

### Gaps
- No code, weights or licence for DirectTryOn, MC-VTON, Tstars-Tryon or FDM-MFVT.
- No FLUX-Kontext try-on LoRA combined with a turbo LoRA was found, and no quantitative try-on benchmark exists for any Lightning/Turbo editing LoRA.
- No VITON-HD or DressCode SSIM/LPIPS numbers for DirectTryOn's 1-step student against its own multi-step teacher.

## 4. Are there ready-made few-step Lightning / Turbo / Hyper LoRAs for MMDiT models showing how a LoRA-only student reaches 1-4 steps, and with what parameters?

### Takeaway
Yes, for 4-8 steps, and their published parameters are sparse. One step via LoRA is the weak spot: SDXL-Lightning and DMD2 ship their 1-step models only as full weights, and call 1 step unstable or much worse than 4. On MMDiT/flow models, the published LoRA students are 2-step at best (PCM-SD3) and usually 4-8 steps (TDM-SD3, Hyper-SD3, Qwen-Image-Lightning, FLUX-Turbo-Alpha, Hyper-FLUX). The ranks that are published are small (4-64). The concrete hyperparameters below are the best public anchors.

### Cited Findings
| LoRA (base) | Steps | Method | Published parameters | Source |
|---|---|---|---|---|
| Qwen-Image-Lightning (20B MMDiT), Aug 2025 to Jan 2026 | 4, 8 | not named in README; Glance's comparison table calls it VSD with "0.4M data, 3072 GPU-hours" (secondary) | shift 3; rank n/s; Apache-2.0; no training code; fp8-base LoRA fixed "grid-like" artifacts | [GitHub](https://github.com/ModelTC/Qwen-Image-Lightning), [Glance Table](https://arxiv.org/html/2512.02899) |
| Qwen-Image-2.1-Lightning, Oct 2026 | 4 | DMD | sigmas [1.0, 0.75, 0.5, 0.25]; 16 Ascend 910B; FP32 latents | [HF](https://huggingface.co/lightx2v/Qwen-Image-2.1-Lightning) |
| FLUX.1-Turbo-Alpha (FLUX.1-dev), 2024 (older) | 8 | adversarial, multi-head discriminator on FLUX transformer layers | lr 2e-5, batch 64, bf16, 1024², ~1M images (aesthetic > 6.3), guidance 3.5, shift 3; rank n/s | [HF](https://huggingface.co/alimama-creative/FLUX.1-Turbo-Alpha) |
| Hyper-SD3 CFG LoRA / Hyper-FLUX LoRA (2024, older) | SD3: 4, 8, 16; FLUX: 8, 16 | TSCD (paper) | fuse at scale ~0.125; SD3 guidance 3/5/7 at 4/8/16 steps; no training code | [HF](https://huggingface.co/ByteDance/Hyper-SD) |
| TDM SD3 LoRA (2025, older) | 4 | trajectory distribution matching | load at scale 0.125 | [HF](https://huggingface.co/Luo-Yihong/TDM_sd3_lora) |
| PCM SD3 LoRAs (2024, older) | 2, 4 | phased consistency (+ optional adversarial) | training script public; "adv loss might harm a bit on FID when NFE >= 4 but generally has better visual effects" | [GitHub](https://github.com/G-U-N/Phased-Consistency-Model) |
| DiffSynth Qwen-Image-Distill-LoRA | 15 steps, CFG 1 (vs 40 steps, CFG 4) | teacher trajectory imitation (as "Distill-Full") | 16,000 teacher images; ~1 day on 8 MI308X; Apache-2.0 | [HF](https://huggingface.co/DiffSynth-Studio/Qwen-Image-Distill-LoRA) |
| Glance Slow/Fast LoRA (Dec 2025) | 8-10 (x2 for Qwen) | two phase-specific LoRAs | **Qwen: rank 32, α 128, lr 3e-4; FLUX: rank 16, α 64, lr 5e-4; 1 training sample, 60 steps, batch 1, 1 V100-hour**; 92.6% of the teacher's OneIG score, weak on text (0.734 vs 0.888) | [Glance](https://arxiv.org/html/2512.02899) |
| LCM-LoRA (diffusers, SD1.5/SDXL, 2023, older) | 2-8 | latent consistency | rank 64, lr 1e-4, batch 12, 1,000 steps, fp16, Huber loss | [diffusers](https://github.com/huggingface/diffusers/tree/main/examples/consistency_distillation) |
| OSEDiff (SD2.1, conditional SR, 2024, older) | **1** | MSE + LPIPS + VSD | **rank 4**, 8.5M trainable, lr 5e-5, batch 16, 1 day on 4 A100 | [OSEDiff](https://arxiv.org/html/2406.08177v3) |
| SDXL-Lightning (2024, older) | LoRA 2/4/8; 1-step full UNet only | progressive adversarial | "The 1-step model is only experimental and the quality is much less stable"; OpenRAIL++ | [HF](https://huggingface.co/ByteDance/SDXL-Lightning) |
| DMD2 SDXL (2024, older) | LoRA 4; 1-step full UNet only | DMD + GAN | README: 4-step "much higher quality than 1 step" | [DMD2](https://github.com/tianweiy/DMD2) |
| Hyper-SDXL / SD15 1-step LoRA (2024, older) | 1-8 (TCD scheduler) | TSCD | unified 1-step LoRA exists for UNets only | [HF](https://huggingface.co/ByteDance/Hyper-SD) |

**Evidence on how much rank one-step needs**
- WaDi (Mar 2026) found that the weight change from multi-step to one-step (DMD2 vs SD1.5) is low-rank: "retaining 30% of its rank recovers 93% of the information". In a VSD one-step setting, a standard LoRA of 120.9M params gave FID 25.27 against 20.86 for its rotation adapter of 83.8M, both about 10% of the network's parameters. — [WaDi](https://arxiv.org/html/2603.08258), code [gudaochangsheng/WaDi](https://github.com/gudaochangsheng/WaDi)
- LADD reapplied a rank-256 LoRA (DPO, all linear layers) onto its student, with a 56% win rate. That is not distillation, but it shows high-rank LoRA on MMDiT works. — [LADD](https://arxiv.org/html/2403.12015)

### Inferences
- Our rank-32 LoRA is about 3% of FASHN's parameters (29.8M / 972M, my arithmetic). That is in line with 2-8-step LoRAs, but below what WaDi's analysis suggests a one-step change spans (about 10%). The UNet-era 1-step results (SDXL-Lightning, DMD2) needed full weights.
- Rank is unlikely to be the main cause of softness: regression-only students are blurry even with full fine-tuning (Diffusion2GAN). But a rank increase is cheap to test once a GAN term is in, for example rank 64-128 on attention and MLP plus fully trainable modulation (`lin`) and final layers.
- Glance shows few-step LoRAs at 8-10 steps need almost no data, but its text-rendering loss (0.734 vs 0.888) is a warning for logos and text on garments. Fine detail is what suffers first as steps drop.

### Gaps
- Ranks for Qwen-Image-Lightning, FLUX-Turbo-Alpha, Hyper-SD, TDM and PCM LoRAs are not published on the pages I read. Reading the safetensors headers would settle it.
- No published 1-step LoRA exists for any MMDiT or flow model; only 2-step and up (PCM-SD3) or full weights (TwinFlow, SANA-Sprint, RDM).

## 5. Concrete recipe: what is the best-evidenced next change for our setup?

### Takeaway
In order of evidence-per-GPU-hour:
1. **Add an adversarial term to the existing L2 + LPIPS loss, warm-started from the current LoRA, with teacher outputs as "real".** This is the strongest-evidenced fix for 1-step softness (Diffusion2GAN, DMD2, ADD, OSEDiff, DirectTryOn). Start with a DINOv2-S discriminator (cheap). Move to heads on FASHN's own frozen blocks (DirectTryOn-style) if garment detail, not texture, is what stays soft.
2. **Make 2 steps the production target, and tune its intermediate noise level.** Our 2-step schedule spends its first pass on a very small move, and published 2-step students put the midpoint lower.
3. **Keep growing the pairs to ~6k, but spend the next rounds on steps with the new loss**, since we have seen fewer than 2 epochs.
4. Raise LoRA rank only as a cheap side test.
5. Do not move to full fp16 fine-tuning with 8-bit Adam or to JVP methods this round.

### Cited Findings
- **Budget anchor.** Our loop does about 35 s per optimizer step at batch 8 on 2 T4s, so a 10-25 GPU-hour round is about 510-1,290 optimizer steps, or 4k-10k samples seen (my arithmetic from the task brief). Published reference points:
  - TDM distilled PixArt-α in 500 iterations at batch 32 (2 A800-hours). — [TDM](https://arxiv.org/html/2503.06674v2)
  - ADD ablations ran 4,000 iterations at batch 128. — [ADD](https://arxiv.org/html/2311.17042)
  - Diffusion2GAN's GAN stage was 10K iterations at batch 256. — [Diffusion2GAN](https://arxiv.org/html/2405.05967v3)
  - DirectTryOn's LADD was 40 VITON-HD epochs at batch 48. — [DirectTryOn](https://arxiv.org/html/2605.12939)
- **Regression benefits from seeing more samples.** At equal iterations, raising the batch from 256 to 2048 took E-LatentLPIPS-only FID from 22.95 to 14.72. Diffusion2GAN's SD runs used 3M-12M teacher pairs. — [Diffusion2GAN](https://arxiv.org/html/2405.05967v3)
- **Synthetic teacher data is the right data.** LADD: synthetic data "significantly outperforms" real. Diffusion2GAN's discriminator used only teacher outputs as "real". — [LADD](https://arxiv.org/html/2403.12015), [Diffusion2GAN](https://arxiv.org/html/2405.05967v3)
- **Data-free alternatives exist.** TDM and eDMD need only conditioning inputs (prompts), no teacher images; eDMD ran 2,000 updates. — [TDM](https://arxiv.org/html/2503.06674v2), [eDMD](https://arxiv.org/html/2611.17194)
- **Our 2-step schedule.** `rf_schedule(2, mu=1.5)` evaluates at t = 0 and then t = 0.182 (time 0 = noise, 1 = image). The second pass therefore starts from a state that is still about 82% noise (computed from `vton-server/student.py`). Published 2-step and 4-step students differ here:
  - LADD's 2-step inference uses t ∈ [1, 0.5] on the noise scale. — [LADD](https://arxiv.org/html/2403.12015)
  - DMD2's 4-step uses 999/749/499/249. — [DMD2](https://arxiv.org/html/2405.14867v2)
  - Qwen-Image-2.1-Lightning uses [1.0, 0.75, 0.5, 0.25]. — [card](https://huggingface.co/lightx2v/Qwen-Image-2.1-Lightning)
  - Qwen-Image-Flash keeps a shift-3 schedule [1.0, 0.9, 0.75, 0.5], whose 2-step equivalent would put the midpoint at 0.75. — [card](https://huggingface.co/nvidia/Qwen-Image-Flash)
  - DMD2's 1-step SDXL generator is conditioned at timestep 399 rather than 999. — [DMD2 README](https://github.com/tianweiy/DMD2)
- **Step-count conditioning helps.** TDM's step-count-aware conditioning raised 1-step HPS from 26.11 to 28.90 when one model serves several step counts. — [TDM](https://arxiv.org/html/2503.06674v2)
- **One model for 1-4 steps is possible.** SANA-Sprint serves 1-4 steps from one model, and its 2-step FID (6.50-6.54) is clearly better than 1 step (7.04-7.69) while 4 steps adds little. — [SANA-Sprint](https://arxiv.org/html/2503.09641v4)
- **Full fine-tuning has not been shown to fix blur.** DMD2's authors found their LoRA training "takes the same amount of memory" as full fine-tuning in their implementation. All one-step successes at 1 step (DMD2, SDXL-Lightning, SANA-Sprint, RDM, DirectTryOn) used full weights on A100/H200/100 GB-class hardware. — [DMD2](https://github.com/tianweiy/DMD2), [SDXL-Lightning](https://huggingface.co/ByteDance/SDXL-Lightning), [RDM](https://huggingface.co/epfl-vita/flux2-klein-1step-rdm), [DirectTryOn](https://arxiv.org/html/2605.12939)
- diffusers' LCM scripts expose `--use_8bit_adam` as a memory option. — [diffusers](https://github.com/huggingface/diffusers/tree/main/examples/consistency_distillation)

### Inferences
**Recommended next round, about 20 GPU-hours.** My synthesis; nothing here has been tested on FASHN.

1. **Warm start.** Load the current 500-step LoRA. Keep L2 + LPIPS at their current weights; they anchor garment fidelity. DMD2 and Diffusion2GAN both added the GAN as a second stage on a converged regression model.
2. **Add an ADD-style discriminator.**
   - Frozen DINOv2 ViT-S/14 in fp16; trainable 1D/2D conv heads (fp32) on about 4 evenly spaced layers.
   - Heads conditioned on the DINOv2 CLS of the garment photo.
   - Input: the content box, resized so the shorter side is about 448 (a multiple of 14), plus a random 224 crop from the garment region for detail.
   - Hinge loss, R1 γ ≈ 1e-5 on head inputs (ADD).
   - λ_adv ramped from 0 to about 0.1-0.25 over 200 steps (Diffusion2GAN used 0.25 against a perceptual regression).
   - Head lr about 1e-4, LoRA lr cut to about 3e-5 (DMD2 lowers the generator lr for its GAN stage).
   - "Real" = the stored teacher image for the same pair; "fake" = the student output.
3. **Alternate 1 and 2 steps as now, and add the 2-step midpoint as a sweep.** Run 3 short runs or one run per setting, with the second evaluation at t_image ∈ {0.18 (current), 0.35, 0.5}, judged on held-out pairs. If the step count is fed to the model at all, prefer TDM-style step conditioning over a separate LoRA per step count. A crude version: a distinct timestep value per step count.
4. **Gate on more than LPIPS-to-teacher.** Add KID or FID against held-out teacher images, a high-frequency energy ratio (student/teacher) inside the garment mask, and fixed crops of logos and stripes. Accept a small LPIPS rise if sharpness and realism improve.
5. **Data.** Keep generating pairs toward 6k in parallel; at under 2 epochs per round, more steps on existing pairs is not yet a risk. Webcam-style people with faces, as `distill/README.md` already plans, matter more than raw count, because the discriminator will learn the teacher's look on the data it sees.
6. **Cheap side test.** Rank 64 with the `lin` (modulation) layers made fully trainable. Do it only after step 2 shows whether the remaining gap is texture (the GAN fixes it) or garment structure (capacity or conditioning).
7. **Hold off this round:**
   - Full fine-tuning in fp16 + 8-bit Adam. My arithmetic for 972M params: about 1.9 GB fp16 weights, 3.9 GB fp32 master weights (pure-fp16 updates are unsafe), 1.9 GB grads and about 1.9 GB 8-bit Adam state, roughly 9.7 GB before activations at 864x576 per T4. Feasible only with aggressive checkpointing at batch 1-2, and not evidenced to fix blur.
   - JVP methods (no FlashAttention-2 on T4, plus architecture changes).
   - Full DMD2 (3-5x the per-step passes, my estimate).
8. **If the GAN round leaves garment-detail errors rather than texture blur**, try DirectTryOn-style heads on 6-8 frozen FASHN blocks with re-noised inputs at mostly low-to-mid noise (LADD: low noise favours texture). This makes the discriminator condition-aware. Alternatively, try a TDM/eDMD-style 2-step DMD term with a second LoRA on the same base as the fake score; it uses unpaired person/garment inputs, so it needs no extra 25-pass teacher renders.

### Gaps
- No study measures how a one-step student's quality scales with the number of teacher pairs in the 1k-10k range for a strongly conditioned task. LADD and TDM work with prompts only, and Diffusion2GAN with millions of pairs.
- No source tests the 2-step intermediate timestep for a high-shift (mu ≈ 1.5) pixel-space flow model; the sweep above is untested.
- Whether a DINOv2 discriminator trained on teacher outputs will push FASHN's student toward the teacher's own artefacts, such as paint in the padding bars (already masked by `content_box`), is unknown.
- No fp16 or T4 reproduction of any adversarial distillation was found, so the stability advice is general practice, not evidence.
