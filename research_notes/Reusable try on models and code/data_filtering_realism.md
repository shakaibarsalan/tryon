# Data, automatic filtering and realism helpers for a webcam try-on student (as of 5 Dec 2026)

Scope note: this file adds to `reports/Own live video try on models.md` and `research_notes/Own live video try on models/build_and_serve_costs.md`. It does not repeat what those already establish: ViViD (Apache-2.0 tag only), VITON-HD (CC BY-NC 4.0), DressCode (no private companies), TikTokDress (research only), TripVVT-10K, VVT-Interact, OmniTryOn and Eevee (no dataset licence), FIT (CC BY-NC-ND 4.0), IndoFashion/Atlas, and fashn-human-parser falling under NVIDIA's SegFormer licence. Labels: "commercial OK", "research-only", "unclear". "Inference" marks my own reasoning, not a sourced fact.

## 1. Datasets for try-on or distillation: licence, size, and fit for webcam-style training

### Takeaway
I found only one sizeable paired try-on set that is licensed for commercial use: the **Glance VTON Synthetic Pairs** set (CC BY 4.0). It has 45,365 training pairs, each a flat-lay or invisible-mannequin garment plus a full-height model, all generated with FLUX Dev. The other new paired sets are research-only or have no licence: IGPair, OpenVTON-Bench, StreetTryOn/DeepFashion2, DeepFashion, H2G, InstructVVT, VITON-HD-edit and LAION-Garment. **No dataset of webcam-style, indoor, half-body people with faces is licensed for commercial use.** Open Images (CC BY 2.0 images) and Unsplash Lite (25k images, commercial OK) are the only commercially usable pools of real in-the-wild photos found. Self-generated webcam people therefore remain necessary.

### Cited Findings

**Paired try-on sets new to these notes**

| Set | Size | Licence (verdict) | Faces / setting | Source |
|---|---|---|---|---|
| **Glance VTON Synthetic Pairs** (2026) | 45,365 train + 7,683 test pairs in 4 subsets (men's/women's upper and lower wear); 53,048 rows, 19.6 GB | **CC BY 4.0, commercial OK** with attribution; provided "as is" | Synthetic. Flat-lay or invisible-mannequin front-view garment, plus a full-height model facing the camera on a neutral background; includes plus-size and curvy builds | [HF card (duplicate of glanceai/VTON-Synthetic-Pairs)](https://huggingface.co/datasets/rohithh12/VTON-Synthetic-Pairs) |
| **IGPair** (IMAGDressing-v1, AAAI 2025) | 86,873 garments, 18 types, 324,857 pairs | **Research-only.** The metadata says CC-BY-4.0, but the gated terms say non-commercial research only, with no redistribution and internal use at one site | Real social-media and shop photos | [HF IGPair](https://huggingface.co/datasets/IMAGDressing/IGPair), [paper](https://arxiv.org/abs/2407.12705v2) |
| **OpenVTON-Bench** (2026) | 99,925 pairs, at least 1024 px on each side | **Research-only.** v3 says it will ship under a "strict research-only license that prohibits commercial use". This updates the earlier note, which called the licence "inconsistent" | About 30K pairs are a refined subset of IGPair; the rest is e-commerce and web-collected images | [OpenVTON-Bench v3](https://arxiv.org/html/2601.22725v3), [repo](https://github.com/RenxingIntelligence/OpenVTON-Bench) |
| **StreetTryOn** | 12,364 train + 2,089 val in-the-wild images, filtered from DeepFashion2 | **Inherits DeepFashion2's licence.** You need DeepFashion2's password form to unzip the images | Street photos, many with faces | [repo](https://www.github.com/cuiaiyu/street-tryon-benchmark), [paper](https://arxiv.org/abs/2311.16094) |
| **DeepFashion2** | Not checked | **Unclear, probably research-only.** Access is by form and password; images come from DeepFashion and shopping websites | Consumer and shop photos | [repo](https://github.com/switchablenorms/DeepFashion2), [paper](https://arxiv.org/abs/1901.07973) |
| **DeepFashion** (incl. In-shop) | Not checked | **Research-only.** "Available for non-commercial research purposes only", signed agreement, no redistribution | Shop photos with models | [MMLAB page](https://mmlab.ie.cuhk.edu.hk/projects/DeepFashion.html), [agreement](https://mmlab.ie.cuhk.edu.hk/projects/DeepFashion/DeepFashionAgreement_sample.pdf) |
| **H2G-UH / H2G-FH** (EARSB, CVPR 2025) | 12,730 upper-body + 8,939 full-body synthetic pairs | **Unclear.** No licence stated. Sources are DeepFashion2 and UPT | Synthetic garments made from real people photos | [paper](https://arxiv.org/html/2501.04666), [code](https://github.com/NannanLi999/earsb) |
| **InstructVVT triplets** (Aug 2026) | About 100K image triplets + 10K video triplets | **Unclear.** Licence appendix not read. Built from VITON-HD persons, DressCode garments, CatVTON and MagicTryOn outputs | Catwalk / VITON-HD style | [InstructVVT](https://arxiv.org/html/2608.14070) |
| **VITON-HD-edit** (CtrlVTON, 2026) | Not checked | **Unclear.** The paper says it is "publicly release[d]" with no licence. Derived from VITON-HD | VITON-HD style | [CtrlVTON](https://arxiv.org/html/2607.09362), [code](https://github.com/nxnai/CtrlVTON) |
| **LAION-Garment** (Any2AnyTryon, ICCV 2025) | Not checked | **Unclear.** No licence found. Compiled from multiple existing datasets | Mixed | [paper](https://arxiv.org/abs/2501.15891v1), HF `loooooong/LAION-Garment` (card not opened) |
| **VTON-QBench** (human-quality labels, 2026) | 62,688 try-on images from 14 models, with 431,800 annotations | **Research-only** (CC BY-NC-SA 4.0). Released 28 May 2026 | VITON-HD / DressCode style | [paper](https://arxiv.org/html/2603.13057v1), [repo](https://github.com/litelightlite/VTON-IQA) |
| **VTONQA** (2026) | 8,132 images from 11 models, 748 pairs, 24,396 MOS | **Not released** (marked not open-source in VTON-QBench's table) | Not checked | [VTONQA](https://arxiv.org/html/2601.02945), [VTON-QBench Table 1](https://arxiv.org/html/2603.13057v1) |
| **VTBench** (May 2025) | Not stated | **Unclear.** Test sets, protocols and human annotations "will be open-sourced"; no licence stated | Adds real-world, complex-background and hand-occlusion test sets | [VTBench](https://arxiv.org/abs/2505.19571), [repo](https://github.com/HUuxiaobin/VTBench) |

How Glance was built:
- Prompts came from about 19k third-party catalogue items, varied by body, age, skin tone, hair and pose.
- Images were made with **FLUX Dev** at 1536x1024 and split into two 768x1024 halves.
- **Gemini-2.0-flash-exp filtered mismatched pairs**, and Detectron2 supplied pose and DensePose.
- Source: [HF card](https://huggingface.co/datasets/rohithh12/VTON-Synthetic-Pairs).

FIT (1.13M synthetic triplets) is also generated rather than photographed, but it is CC BY-NC-ND (already noted). Source: [FIT](https://arxiv.org/html/2604.08526v1).

**In-the-wild and webcam-style people**
- **No clean webcam set found.** Every webcam or indoor people set found excludes commercial use or is unclear:
  - Kaggle "Selfies and Videos" is CC BY-NC-ND 4.0.
  - Kaggle "Phone and Webcam Video" states no licence and needs a subscription.
  - Edinburgh office video and CITIC-MTMC are CC BY-NC-SA.
  - Zenodo "2-real" camera frames are restricted to approved researchers under a data use agreement.
  - Sources: [Kaggle selfies](https://www.kaggle.com/datasets/tapakah68/selfies-and-video-dataset-4-000-people), [Kaggle phone/webcam](https://www.kaggle.com/datasets/unidpro/phone-and-webcam-video), [Edinburgh](https://homepages.inf.ed.ac.uk/rbf/OFFICEDATA/), [CITIC-MTMC](https://github.com/GTEC-UDC/citic-mtmc-dataset), [Zenodo 2-real](https://zenodo.org/records/24338805)
- **Open Images V7:** images are under CC BY 2.0 (from Flickr) and annotations under CC BY 4.0. Google's V4 paper says CC-BY allows use with attribution, "e.g. in commercial applications". Mirrors warn that each image's licence should be checked individually. — [Open Images README](https://www.github.com/openimages/dataset/blob/main/READMEV2.md), [V4 paper](https://arxiv.org/pdf/1811.00982v2.pdf)
- **Unsplash Lite:** 25,000 images, "free for commercial and non-commercial usage" under its TERMS.md, but the images themselves may not be redistributed. The Full set (2M+) is non-commercial only. — [Unsplash datasets](https://github.com/unsplash/datasets), [unsplash.com/data](https://unsplash.com/data)

**Garment product photos**
- **Fashionpedia:** annotations are CC BY 4.0, and the images and annotations are hosted by CVDF. Per-image licences were not checked. — [HF card](https://huggingface.co/datasets/detection-datasets/fashionpedia/blame/main/README.md), [Fashionpedia API](https://www.github.com/KMnP/fashionpedia-api)
- **Kaggle "Fashion Product Images":** 44k products. No licence text found. — [arXiv 2005.08170 (uses it)](https://arxiv.org/pdf/2005.08170)
- **DeepFashion In-shop:** research-only (see the table above).

### Inferences
- **Glance is the best addition to today's data.** Its roughly 45k flat-lay and invisible-mannequin garments are the only large commercial-OK garment pool found. Pairing them with the SDXL-Lightning webcam people and running FASHN would add garment variety (patterns, belts, outerwear) beyond ViViD's tops.
  - Use only its garment halves, not its full-height people, because those are catwalk-style rather than webcam.
  - Two risks to weigh:
    - **Generator licence.** FLUX [dev] outputs may be used commercially except to train a model "competitive with a FLUX [dev] Model" (Section 2 below). A try-on student is arguably not competitive, but that is a legal judgment.
    - **Look-alike designs.** The prompts came from third-party catalogue items, so some garments may copy real designs or logos.
  - CC BY also requires attribution.
- **Nothing licensed for commercial use matches "webcam, indoor, half-body, faces".** Generating people stays the core of the data plan.
- **Open Images and Unsplash Lite** are usable as real-photo realism references, for example a FID/KID reference pool of real indoor half-body people. They show real identifiable people, so the project's no-real-people-in-repo rule and privacy should govern any use. Using them only as metric statistics, never committing images, fits that rule.
- **Everything derived from VITON-HD, DressCode, DeepFashion, DeepFashion2 or IGPair** (StreetTryOn, OpenVTON-Bench, H2G, InstructVVT, VITON-HD-edit) should be treated as research-only. These sets are still useful as evaluation references, not as training data.

### Gaps
- VVT licence: still not found, as in the earlier notes.
- DeepFashion2's exact licence text: the form was not opened.
- LAION-Garment card, Fashionpedia image-level licences and size, and Kaggle Fashion Product Images licence: not checked.
- InstructVVT's asset-licence appendix (Appendix H): not read.
- No 2025–2026 dataset of seated, head-to-waist, laptop-webcam people under any licence was found.

## 2. Open image models for synthetic people and flat-lay garments: licences and T4 speed

### Takeaway
The licence-clean photoreal options are:
- **Z-Image-Turbo** (Apache-2.0, 6B)
- **FLUX.1-schnell** (Apache-2.0)
- **FLUX.2 [klein] 4B** (Apache-2.0)
- **Qwen-Image** (Apache-2.0)
- **Lumina-Image-2.0** (Apache-2.0, with an open question on its Gemma text encoder)
- **RealVisXL V5** (CreativeML Open RAIL++-M, like SDXL)

Avoid these for training data:
- **FLUX.1-dev and FLUX.2 klein 9B:** non-commercial model use, and outputs may not train a "competitive" model.
- **SD3.5:** the Community License is free only under $1M revenue, and Stability says its outputs may not train new foundational models.
- **Sana weights:** NVIDIA licence, treated as non-commercial by mirrors.
- **Juggernaut XL v7 and later:** no paid-API deployment without a licence; v11 is CC BY-NC-ND.
- **HiDream-I1:** MIT transformer, but its Llama 3.1 text encoder carries Llama licence terms.

No reliable T4 timings exist for any of them. The only figure found is a community estimate of 15–25 s per image for FLUX.1-schnell (4 steps, fp8) on a Colab T4.

### Cited Findings
**Licences**

| Model | Licence (verdict) | Notes | Source |
|---|---|---|---|
| Z-Image-Turbo (Tongyi-MAI) | Apache-2.0 (commercial OK) | 6B. About 16 GB VRAM for BF16, with FP8 and GGUF options. Sub-second on H800 is claimed. Described as very photoreal (one reviewer's opinion), but one arena ranks it 48th of 72 | [HF card](https://huggingface.co/Tongyi-MAI/Z-Image-Turbo/blame/main/README.md), [GGUF](https://huggingface.co/leejet/Z-Image-Turbo-GGUF), [review (secondary)](https://saascrmreview.com/z-image-turbo-review/) |
| FLUX.1-schnell | Apache-2.0 (commercial OK) | 4 steps. The model card's example uses `enable_model_cpu_offload()` | [HF card](https://huggingface.co/black-forest-labs/FLUX.1-schnell/blob/main/README.md?code=true) |
| FLUX.2 [klein] 4B | Apache-2.0 (commercial OK) | BFL release: "Apache 2.0 on 4B models, open weights for 9B models" | [BFL blog](https://bfl.ai/blog/flux2-klein-towards-interactive-visual-intelligence), [VentureBeat](https://venturebeat.com/technology/black-forest-labs-launches-open-source-flux-2-klein-to-generate-ai-images-in) |
| FLUX.2 [klein] 9B | FLUX Non-Commercial License | Same terms as the dev licence | as above |
| FLUX.1-dev | FLUX [dev] Non-Commercial License v2.0 (revised 25 Nov 2025) | See the clause details below | [BFL licence](https://bfl.ai/legal/non-commercial-license-terms) |
| SD3.5 | Stability AI Community License (commercial only under $1M annual revenue) | You own the outputs. A Stability spokesperson said it is not permitted to train new foundational models on SD3 outputs. Civitai briefly banned models trained on SD3 outputs | [Stability licence](https://stability.ai/license), [Decrypt](https://decrypt.co/235866/sd3-license-stability-ai-civit-ai-ban), [Decrypt revamp](https://decrypt.co/238871/stable-diffusion-3-license-revamped-amid-blowback) |
| Qwen-Image | Apache-2.0 (commercial OK) | Qwen-Image-2.0 and 2.0 Pro (2026) are API-only (secondary) | [HF Qwen-Image](https://huggingface.co/Qwen/Qwen-Image), [licence matrix (secondary)](https://invideo.io/blog/open-source-image-models-licenses/) |
| HiDream-I1 | MIT for the transformer only | The VAE is from FLUX.1-schnell; the text encoders are T5 (Apache) and Llama-3.1-8B-Instruct (Llama 3.1 Community License) | [HF HiDream-I1-Fast](https://huggingface.co/HiDream-ai/HiDream-I1-Fast) |
| Sana / SANA 1.5 / Sprint | Code Apache-2.0 (since Nov 2024). Weights "NSCL v2-custom" / NVIDIA licence (**unclear, treat as non-commercial**) | Mirrors call it non-commercial, for research and evaluation only | [NVlabs/Sana](https://github.com/NVlabs/Sana), [HF Sana 1.6B](https://huggingface.co/Efficient-Large-Model/Sana_1600M_1024px/blob/main/README.md) |
| Lumina-Image-2.0 | Apache-2.0 (the org confirmed in an HF discussion) | A commenter flags the Gemma text encoder's terms; unresolved | [HF card](https://huggingface.co/Alpha-VLLM/Lumina-Image-2.0), [discussion](https://huggingface.co/Alpha-VLLM/Lumina-Image-2.0/discussions/2) |
| RealVisXL V5.0 | CreativeML Open RAIL++-M per Civitai; HF tag not confirmed (a mirror says "unknown") | SDXL fine-tune; a Lightning variant exists | [Civitai licence](https://civitai.com/models/license/297320), [HF](https://huggingface.co/SG161222/RealVisXL_V5.0) |
| Juggernaut XL | v6: Open RAIL-M, "personal and creative work". v7, v8, X v10: "may not be deployed behind paid API services without explicit licensing". XI v11: CC BY-NC-ND 4.0 | Commercial licensing via RunDiffusion | [v6](https://huggingface.co/RunDiffusion/Juggernaut-XL-v6), [X v10](https://huggingface.co/RunDiffusion/Juggernaut-X-v10), [XI v11](https://huggingface.co/RunDiffusion/Juggernaut-XI-v11) |

FLUX [dev] Non-Commercial License v2.0, the clauses that matter:
- "You may use Output for any purpose (including for commercial purposes), except as expressly prohibited herein."
- "You may not use the Output to train, fine-tune, or distill a model that is competitive with a FLUX [dev] Model."
- Non-Commercial Purpose excludes use "(a) for revenue-generating activity … (c) to train, fine tune, or distill other models for commercial use".
- Source: [BFL licence](https://bfl.ai/legal/non-commercial-license-terms)

**Speed on a T4**
- **FLUX.1-schnell:** "~15–25 sec/image on T4" for 4 steps, from a community ComfyUI notebook using fp8 weights and `--lowvram`. This is not an fp16 diffusers figure. — [free-flux-schnell-colab](https://github.com/lancedesk/free-flux-schnell-colab)
  - CPU offload in diffusers is reported as slow. — [HF forum](https://discuss.huggingface.co/t/flux-1-schnell-is-too-slow/133620)
- **SDXL-Lightning:** Baseten says it runs "on as small as a T4 GPU", but publishes no T4 timing. It is well under 1 s for 4 steps on an A100. — [Baseten](https://www.baseten.co/library/sdxl-lightning/about/)
- **Z-Image-Turbo, Qwen-Image, Lumina 2, FLUX.2 klein 4B:** no T4 timing found. — [search summary of Z-Image sources](https://tech-insider.org/z-image-turbo-local-setup-2026)

### Inferences
- **The best candidate to replace or complement SDXL-Lightning for webcam people is Z-Image-Turbo (Apache-2.0).** FLUX.2 klein 4B (Apache-2.0) is the faster, smaller alternative.
- **Treat FLUX.1-dev, FLUX.2 klein 9B, SD3.5 and Sana as off-limits** for building training data for a commercial student. Each licence either excludes using the model to make commercial training data, or has a "competitive model" or "foundational model" restriction whose reach is a legal call.
- **On a T4, expect 6B–12B DiTs to be slow and memory-bound.**
  - The T4 (Turing) has no native bf16, so BF16-released models must run in fp16 (overflow risk) or in fp8/GGUF quantised form with offload. That is consistent with the 15–25 s schnell figure.
  - SDXL-class models (2.6B UNet) with 4-step Lightning remain the cheapest per image on a T4.
  - A sensible split is SDXL-Lightning or RealVisXL-Lightning for volume, and Z-Image-Turbo for a smaller "hard case" set.
  - These T4 points are inferences, not measurements.
- **Flat-lay garments are better taken from Glance (CC BY 4.0) or ViViD** than generated. Generated garments would need their own fidelity checks, and the teacher's failures are on real garment patterns.

### Gaps
- No measured T4 seconds per image for Z-Image-Turbo, FLUX.2 klein 4B, Qwen-Image, Lumina 2 or SDXL-Lightning. A 10-minute benchmark on the Kaggle T4 is needed.
- Not compared: photorealism of half-body, indoor, webcam-lit people across these models (no benchmark found).
- Not opened: the primary SD3.5 licence text on "foundational model" scope, and the NVIDIA licence text for Sana weights.
- Not checked: Chroma, HunyuanImage, and the licence of Lumina's Gemma encoder.

## 3. Automatic filtering of bad teacher outputs: metrics, judges, detectors and thresholds that have worked

### Takeaway
The most human-aligned automatic signal found is **DINO-feature similarity computed only inside the garment mask**:
- OpenVTON-Bench's multi-scale DINOv3 metric reaches Kendall τ 0.833 against humans, versus 0.611 for SSIM, 0.667 for LPIPS and 0.722 for a VLM judge.
- A trained DINOv3 quality model, **VTON-IQA**, reaches SRCC 0.750, against 0.760 between humans. It is CC BY-NC-SA, so it is research-only.

**Small open VLM judges are weak at 1–5 scoring of try-on quality:**
- Qwen3-VL-8B scores SROCC 0.28 against humans on garment attributes, versus 0.51 for Gemini-3.1.
- CtrlVTON found Qwen3-VL-8B could not separate five strong methods.

The only published filter thresholds found are InstructVVT's two:
- pose similarity above 0.95 (Sapiens keypoints);
- a VIEScore-style harmonic mean above 0.9.

The CVPR 2025 synthetic-pairs paper filters on background cleanliness, frontal pose and LPIPS reconstruction error, without giving numbers. No published metric targets stripe or plaid loss.

### Cited Findings
**Filters used by published synthetic-data pipelines**
- **InstructVVT (Aug 2026):**
  - Pose filter: Sapiens 17 keypoints, kept only where confidence is above 0.3 in both images. Mean normalised displacement is turned into a similarity score, and **candidates must score above 0.95**.
  - VIEScore-style evaluator: scores perceptual quality and semantic consistency (clothing naturalness, artifact severity, identity preservation, garment-transfer correctness). The two scores are combined by harmonic mean, and **samples must exceed 0.9**.
  - Not reported: the VLM used, the keep rate, and any ablation of the filter's effect.
  - Video: a source-mask stability filter (area change, inter-frame IoU, centroid jumps), plus a YOLO pose check that the mask sits in a plausible body region for its garment type.
  - Source: [InstructVVT](https://arxiv.org/html/2608.14070)
- **"Enhancing VTON with Synthetic Pairs and Error-Aware Noise Scheduling" (CVPR 2025):**
  - Three criteria: a clean background (low pixel variance outside the human), a frontal view (classified from DensePose), and a small LPIPS reconstruction error when a try-on model rebuilds the person from the (person, synthetic garment) pair.
  - No numeric thresholds. The result was 12,730 + 8,939 pairs.
  - Gains were small: StableVITON unpaired FID went from 8.25 to 8.17.
  - **Naively mixing synthetic with real data hurt (FID 9.64).** The fix was to condition the model on a real/synthetic flag.
  - Source: [arXiv 2501.04666](https://arxiv.org/html/2501.04666)
- **Glance:** Gemini-2.0-flash-exp filtered mismatched pairs. — [HF card](https://huggingface.co/datasets/rohithh12/VTON-Synthetic-Pairs)
- **FASHN VTON 1.5:**
  - Phase 2 trained on 4M synthetic triplets generated by its own Phase 1 checkpoint.
  - The page describes no quality filtering, and notes that "some body characteristics may still shift slightly".
  - Listed limitations include original garments remaining in maskless mode (long-to-short and bulky-to-slim swaps).
  - The page does not list patterns, stripes, belts or open garments as failure modes.
  - Source: [FASHN research](https://fashn.ai/research/vton-1-5)

**Garment-fidelity and full-image metrics, with human agreement**
- **OpenVTON-Bench multi-scale representation metric:**
  - SAM3 masks the garment in the ground truth and in the result. Erosion levels k = 0–3 separate boundary from interior fabric, and DINOv3 cosine similarity is averaged across levels.
  - Agreement with humans (Kendall τ): **0.833 (Spearman 0.933)**, versus SSIM 0.611, LPIPS 0.667, FID 0.722 and the VLM average 0.722. Its Pearson (0.701) is below the VLM's (0.828).
  - The metric needs a ground-truth image. For teacher pairs, that means comparing the garment photo with the result's garment region, which is a harder cross-domain comparison.
  - Source: [OpenVTON-Bench v3](https://arxiv.org/html/2601.22725v3)
- **VTON-IQA (reference-free; inputs are person, garment and result):**
  - Backbone: DINOv3 ViT-L/16 plus interleaved cross-attention.
  - **SRCC 0.750 / PLCC 0.751**, against a human-vs-human SRCC of 0.760. Without cross-attention, SRCC is 0.617.
  - Zero-shot baselines on the same test set (PLCC): DINOv3 0.261, LPIPS 0.387 (full-reference), SSIM 0.135.
  - Code, weights and data were released May 2026 under **CC BY-NC-SA 4.0 (research-only)**. Usage is `VTONScorerOnce("ckpt")(person, garment, tryon)`.
  - Sources: [paper](https://arxiv.org/html/2603.13057v1), [repo](https://github.com/litelightlite/VTON-IQA)
- **M-DINO and M-CLIP-I (CtrlVTON, following OmniTry):** cosine similarity between the reference garment and the generated garment crop. M-DINO captures local geometry, M-CLIP-I global semantics. LPIPS and SSIM are excluded in unpaired settings, and FID is called "poorly aligned with try-on quality". — [CtrlVTON](https://arxiv.org/html/2607.09362)
- **DreamSim:**
  - Default ensemble of CLIP, DINO and OpenCLIP ViT-B/16; single-branch models are about 3x faster.
  - NIGHTS human agreement: 96.2% for the ensemble, 94.6% for DINO-B/16 alone.
  - Lower scores mean more similar. No threshold guidance, and no DINOv2 variant.
  - Code licence not confirmed (the repo links a LICENSE file).
  - Source: [DreamSim repo](https://github.com/ssnl/dreamsim)
- **Patterns:**
  - No published stripe, plaid or periodicity metric was found.
  - FitDiT adds a frequency-spectra distance loss "to retain complex patterns". — [FitDiT](https://arxiv.org/html/2411.10499v2)
  - One benchmark notes that SSIM punishes a correct print that is slightly shifted, and adds an OCR-feature similarity for text prints. — [arXiv 2607.14807](https://arxiv.org/pdf/2607.14807)
- **VTBench:** five dimensions (image quality, texture preservation, complex-background consistency, cross-category size, hand occlusion), each with its own test set and human preference labels. The metrics are not named on the abstract page. — [VTBench](https://arxiv.org/abs/2505.19571)

**VLM judges**
- **DAT ("Beyond Global Realism", Aug 2026):** grades seven garment dimensions from 1 to 5 or NA: silhouette, colour, neckline and sleeve shape, major decoration and structure, material texture, fine detail, and logo.
  - Overall agreement with humans:

    | Judge | Balanced accuracy | SROCC | PLCC |
    |---|---|---|---|
    | Qwen3-VL-8B base | 58.2% | 0.284 | 0.364 |
    | Qwen3.7-plus | 69.4% | 0.455 | 0.553 |
    | GPT-5.5 | 74.2% | 0.469 | 0.545 |
    | Gemini-3.1 | 75.9% | 0.509 | 0.571 |
    | DAT (Qwen3-VL-8B LoRA) | 76.6% | 0.547 | 0.615 |

  - DAT's training: about 50K samples weakly labelled by Gemini, then 10K labelled by the median of three proprietary judges. Scores 4–5 count as "positive".
  - It was used as a Flow-GRPO reward on a 4-step Qwen-Image-Edit try-on model, raising the seven scores by about 0.35. Release is not stated.
  - Source: [arXiv 2608.29804](https://arxiv.org/html/2608.29804)
- **CtrlVTON:** judge is Gemini 3.0 Flash, scoring 0–5 on three axes:
  - GTC (garment transfer consistency);
  - PBC (person, pose, held belongings and background);
  - PR (physical realism: drape, occlusion, lighting).
  - The prompt is told to be strict, reserves 5 for "no perceivable issues", and asks for JSON only.
  - Re-run with **Qwen3-VL-8B-Instruct**, every method scored 4.74–5.00 with overlapping 95% intervals. The authors conclude that open-weight VLMs "lack the discriminative power that reliable VTO evaluation requires".
  - Source: [CtrlVTON appendix F.2](https://arxiv.org/html/2607.09362)
- **OpenVTON-Bench's Qwen-VL-Plus judge** scored five dimensions from 1 to 5. It ran generous against humans for some methods (UNO: 3.94 VLM vs 2.94 human). — [OpenVTON-Bench v3](https://arxiv.org/html/2601.22725v3)
- **VTON-VLLM** fine-tunes a multimodal LLM on human annotations of garment consistency and image quality, then uses it to align try-on models. Release status not checked. — [OpenReview PDF](https://openreview.net/pdf/4370147f13f27355fe1eddb2f490b4d17972ea3d.pdf)
- **Licences of small open VLMs:**
  - Qwen3-VL 4B and 8B are Apache-2.0; the tech report says the whole family is Apache-2.0. — [HF Qwen3-VL-4B](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct), [Qwen3-VL report](https://arxiv.org/abs/2511.21631v1)
  - Qwen2.5-VL-3B is reportedly under the Qwen *Research* licence (forum evidence only). — [HF discussion](https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct/discussions/35)
  - InternVL3.5 weights are tagged Apache-2.0 (2B, 14B). — [HF InternVL3.5-2B](https://huggingface.co/OpenGVLab/InternVL3_5-2B)
  - Florence-2's licence was not verified this session.

**Human-artifact detectors**
- **HADM** (Adobe/academic, Nov 2024):
  - Two detectors: HADM-L for local artifacts and HADM-G for global ones. Built on EVA-02 ViTDet / Detectron2, and trained on HAD (more than 37k generated images from SDXL, DALL-E 2/3 and Midjourney, plus real-human sets).
  - HADM-L scores bbox AP 24.9 and AP50 43.3 overall (AP 21.1 on SDXL).
  - Weights and dataset are on Dropbox. **No licence file found (unclear).**
  - Sources: [repo](https://github.com/wangkaihong/HADM), [paper](https://arxiv.org/abs/2411.13842v1)

### Inferences
- **Proposed cascade for this project's teacher pairs** (inference; each step is cheap on a T4 and every component has a permissive licence):
  1. **Background and "table smear" check.** Compute SSIM or LPIPS between the input person image and the result, outside a dilated person mask. The mask can come from MediaPipe's multi-class segmenter or SAM 2.1 (Section 4). FASHN is maskless, so any change outside the person is a failure.
     - This is the CVPR 2025 "LPIPS reconstruction" idea and CtrlVTON's PBC axis made local.
  2. **Pose and placement check.**
     - Compare body keypoints of the input and the result, as InstructVVT does with a 0.95 threshold. Use an Apache pose model rather than Sapiens, which is non-commercial.
     - Require the result's "clothes" mask to sit on the torso, between shoulder and hip keypoints, with a plausible area ratio. This catches the "plaid coat as a blanket over the lap" case, in the spirit of InstructVVT's YOLO anatomical check.
  3. **Garment fidelity.** Compute M-DINO and M-CLIP-I between the garment photo and the eroded interior of the result's garment mask, following OpenVTON's erosion trick. Add a Lab colour-histogram distance, and an FFT band-energy ratio for stripes and plaids, inspired by FitDiT's frequency loss. Optionally add DreamSim.
  4. **Structural attributes with a small VLM.** Use Qwen3-VL-4B (Apache) for **binary attribute questions**, not 1–5 quality scores. Examples: "does the result show a belt?", "is the front closed like the product?", "is the pattern pinstripe or plaid?". Ask the same questions of the product photo and flag disagreements.
     - The evidence (DAT, CtrlVTON) says small open VLMs rank overall quality poorly. Attribute agreement is an untested but more tractable use.
  5. **Calibrate every threshold** on about 200–300 hand-labelled pairs from the project's own data, and pick cut-offs by precision at fixed recall. No published threshold transfers to webcam data.
- **Best-of-N per pair** is cheap offline: render 2–4 seeds per (person, garment) with FASHN and keep the top-scoring one. This turns the filter into a selector instead of discarding pairs. It is untested here, but DAT's GRPO result shows these scores carry learnable signal.
- **VTON-IQA is the strongest ready-made scorer, but it is CC BY-NC-SA.** Using it to choose training data for a commercial model is risky. It is fine for research comparisons of student against teacher.
- **Keep a real/synthetic flag**, or keep synthetic and ViViD pairs separately identifiable. The CVPR 2025 paper found that naive mixing hurt, so the student may need a flag input or loss weighting when mixing SDXL-people pairs with ViViD pairs.

### Gaps
- No published threshold for M-DINO, M-CLIP-I, DreamSim or colour-histogram filters on try-on data.
- No stripe or plaid fidelity metric exists in the literature found.
- VTONQA's correlation tables for its 17 IQA metrics were not read. The dataset itself is unreleased.
- Not found: the VLM, prompt and keep rate behind InstructVVT's VIEScore filter; whether DAT or VTON-VLLM weights are released.
- Not found: a T4 benchmark for any VLM judge.
  - Qwen3-VL-4B in fp16 needs about 8 GB of weights (arithmetic: 4B parameters × 2 bytes), which fits a 16 GB T4.
  - The 8B model needs 8-bit or 4-bit weights. FlashAttention-2 is unavailable on Turing (my understanding; not re-checked).
- Not researched: UnifiedReward, Q-Align/DeQA, HPSv3, RichHF-18K and PAL4VST as general artifact or quality scorers.

## 4. Garment segmentation, human parsing and matting: licences and browser options

### Takeaway
Human parsers trained on LIP, ATR or CIHP carry non-commercial or unclear terms:
- SCHP weights: unclear.
- segformer_b2_clothes: NVIDIA SegFormer licence.
- Sapiens: CC BY-NC 4.0.
- Sapiens2: a proprietary "Sapiens2 License", terms unverified.

The licence-clean stack is:
- **MediaPipe multi-class selfie segmenter** (Apache-2.0, has a "clothes" class, runs in the browser);
- **SAM 2/2.1** (Apache-2.0);
- **SAM 3** (custom SAM License, commercial allowed with restrictions);
- **BiRefNet** (MIT code and weights, lite model about 34 FPS, already run in browsers with ONNX Runtime Web);
- **MODNet** (now Apache-2.0).

RMBG-2.0 is CC BY-NC 4.0, and RMBG-1.4 is non-commercial.

### Cited Findings
| Tool | Licence (verdict) | What it does / speed | Source |
|---|---|---|---|
| **MediaPipe multi-class selfie segmentation** | Apache-2.0 (commercial OK) | Per-pixel classes: background, hair, body-skin, face-skin, **clothes**, others. Runs through MediaPipe Tasks, including Web; an ONNX conversion exists. A vendor-packaged build may carry other terms | [Google guide](https://developers.google.com/edge/mediapipe/solutions/vision/image_segmenter), [model card PDF](https://dcmpx.remotevs.com/com/googleapis/storage/SL/mediapipe-assets/Model%20Card%20Multiclass%20Segmentation.pdf), [Qualcomm listing](https://aihub.qualcomm.com/models/mediapipe_selfie) |
| **SAM / SAM 2** | Apache-2.0 (per Roboflow's comparison) | Promptable masks | [Roboflow SAM 3 licence page](https://roboflow.com/model-licenses/segment-anything-3) |
| **SAM 3** (Nov 2025) | Custom "SAM License": royalty-free and commercial use allowed. Carve-outs (military, nuclear, espionage, sanctions/ITAR, no reverse engineering) from secondary summaries; derivatives must include the licence and credit Meta; Meta may change the terms | Text-prompted ("concept") segmentation. OpenVTON-Bench uses it for garment masks | [Roboflow](https://roboflow.com/model-licenses/segment-anything-3), [HF facebook/sam3 LICENSE](https://huggingface.co/facebook/sam3/blob/main/LICENSE), [OpenVTON-Bench](https://arxiv.org/html/2601.22725v3) |
| **Sapiens** (v1) | **CC BY-NC 4.0 (research-only)** | 28-class body-part segmentation | [HF sapiens-seg-1b](https://huggingface.co/facebook/sapiens-seg-1b) |
| **Sapiens2** | "Sapiens2 License" (**unclear**). A mirror calls it proprietary, with bans on surveillance, biometric ID and deepfakes | 29 classes; 0.4B / 0.8B / 1B / 5B task models; input 1024x768 | [HF sapiens2-seg-1b](https://huggingface.co/facebook/sapiens2-seg-1b), [GitHub](https://github.com/facebookresearch/sapiens2), [mirror](https://huggingface.co/AEmotionStudio/sapiens2-seg) |
| **SCHP** | Code MIT per mirrors. Weights trained on LIP, ATR and Pascal-Person-Part (**unclear**). One downstream project labels its SCHP weights non-commercial | Classic try-on preprocessing parser | [HF mirror](https://huggingface.co/aravindhv10/Self-Correction-Human-Parsing), [paper](https://arxiv.org/abs/1910.09777v1) |
| **segformer_b2_clothes** (mattmdjaga) | MIT tag, but the card's licence link points to NVIDIA's SegFormer LICENSE (**unclear, likely non-commercial**). Fine-tuned on ATR | Clothes and human parsing; popular in try-on Spaces | [HF card](https://huggingface.co/mattmdjaga/segformer_b2_clothes) |
| **BiRefNet** | **MIT** (code; weights published by the author) | General, matting, portrait-matting (trained on P3M-10k + humans data), HR 2048, dynamic and lite variants. About 17 FPS at 1024² on an RTX 4090 in FP16. BiRefNet-V2 lite reaches 34.1 FPS and 2 GB on an RTX 5090. ONNX available; BiRefNet_lite runs in-browser via ONNX Runtime Web in Sticraft and SafeResize | [GitHub](https://github.com/ZhengPeng7/BiRefNet) |
| **RMBG-2.0** (BRIA) | **CC BY-NC 4.0.** Commercial use needs a BRIA agreement. Built on the BiRefNet architecture with BRIA's own data | Background removal | [HF briaai/RMBG-2.0](https://huggingface.co/briaai/rmbg-2.0), [GitHub](https://github.com/Bria-AI/RMBG-2.0) |
| **RMBG-1.4** | Non-commercial (IC-Light README says to replace it with BiRefNet for commercial use) | Background removal | [IC-Light](https://github.com/lllyasviel/IC-Light) |
| **MODNet** | **Apache-2.0** in the current README ("code, models, and demos … excluding GIF files"). An older README was CC BY-NC-SA and promised a change after publication. The OpenVINO model zoo also lists Apache-2.0 | Real-time portrait matting; an ONNX port exists for transformers.js | [GitHub](https://github.com/ZHKKKe/MODNet), [OpenVINO](https://docs.openvino.ai/2023.3/omz_models_model_modnet_webcam_portrait_matting.html), [Xenova/modnet](https://huggingface.co/Xenova/modnet) |

### Inferences
- **For the filter cascade and the browser mirror, use MediaPipe multi-class segmentation as the clothes, skin and hair mask.** It is commercially clean, runs in the browser, and gives the clothes, face and body-skin split needed to:
  - locate the garment region on the teacher output;
  - keep the real face and hands from the camera at display time.
- **For sharper offline garment masks** on teacher outputs and product photos, use SAM 2.1 (Apache), or SAM 3 with a text prompt such as "coat" or "blouse" if its licence carve-outs are acceptable. Use BiRefNet (MIT) for the garment-photo foreground.
- **Avoid as shipped dependencies:** Sapiens (v1 and v2), SCHP weights, segformer_b2_clothes, fashn-human-parser and RMBG. Using them only offline to filter data is still "use" under their licences.
- **BiRefNet's portrait-matting weights were trained on P3M-10k.** P3M-10k's own terms were not checked, so the general BiRefNet weights are the safer choice.

### Gaps
- Licence files not verified this session: EfficientSAM, Grounded-SAM / Grounding DINO, and SAM 2.1's LICENSE (Apache-2.0 here rests on a secondary comparison page).
- Sapiens2 licence text: not read.
- Not found: any commercially licensed, fashion-specific garment parser. A SegFormer-free model (for example Mask2Former) trained on Fashionpedia (CC BY 4.0 annotations) would be the clean route, but no ready checkpoint with a clear licence was checked.
- MediaPipe's clothes-class accuracy on seated webcam frames is not measured.

## 5. Realism post-processing: face and hand fixes, relighting, harmonisation, super-resolution; identity drift and flicker

### Takeaway
- **Face restorers are a licence and temporal risk.** CodeFormer is non-commercial (S-Lab License 1.0). GFPGAN is Apache-2.0 apart from listed third-party components. Both introduce **frame-to-frame flicker and identity fluctuation** when applied per frame, and several 2024–2025 papers exist to fix exactly that.
- **IC-Light:** the v1 code is Apache-2.0, but the official weights are tagged CreativeML OpenRAIL-M. v2 (FLUX-based) is non-commercial or available only as a hosted API.
- **Real-ESRGAN** is BSD-3.

For this project, the safer realism step is compositing the real camera face and hands over the render, not restoring generated faces.

### Cited Findings
- **CodeFormer:** licensed under S-Lab License 1.0; "Redistribution and use for non-commercial purposes" only; earlier versions were CC BY-NC-SA 4.0. — [CodeFormer](https://github.com/sczhou/CodeFormer)
- **GFPGAN:**
  - "Licensed under the Apache License Version 2.0 except for the third-party components listed".
  - Parts of its code are reportedly copied from CodeFormer, which is S-Lab.
  - Training uses FFHQ-derived assets (a StyleGAN2 model trained on FFHQ, FFHQ landmarks).
  - Sources: [GFPGANv1 licence file](https://huggingface.co/TencentARC/GFPGANv1/blame/main/License_GFPGAN.txt), [licence notices](https://huggingface.co/spaces/pysunny/test_sd/blob/main/html/licenses.html), [GFPGAN README](https://raw.githubusercontent.com/tencentarc/gfpgan/master/README.md)
- **Real-ESRGAN:** BSD 3-Clause. — [licence notices](https://huggingface.co/spaces/pysunny/test_sd/blob/main/html/licenses.html)
- **Flicker and identity drift, with evidence:**
  - A benchmark applying GFPGAN, RestoreFormer++ and CodeFormer frame by frame to video found jitter and flicker, and built a temporal-consistency network to fix it. — [arXiv 2410.11828](https://arxiv.org/html/2410.11828v1)
  - KEEP (video face super-resolution) reports visible discontinuity around the eyes and wrinkles with GFPGAN, CodeFormer and RestoreFormer. CodeFormer's identity similarity fluctuated over a clip (0.4552 rising to 0.6392, then falling). — [KEEP, arXiv 2408.05205](https://arxiv.org/pdf/2408.05205)
  - Identity drift in face video is "especially hard" because the viewing angle keeps changing; one paper proposes reference-image guidance. — [arXiv 2507.10293](https://arxiv.org/html/2507.10293v1)
  - Temporal fixes: PGTFormer, DicFace and an efficient spatial-temporal codebook. — [PGTFormer](https://arxiv.org/pdf/2404.13640), [DicFace](https://arxiv.org/pdf/2506.13355), [arXiv 2411.16468](https://arxiv.org/pdf/2411.16468)
- **IC-Light:**
  - The code repo is Apache-2.0, but the official HF weights page says creativeml-openrail-m.
  - The README warns that the bundled BRIA RMBG 1.4 is non-commercial: "replace it with other background replacer like BiRefNet".
  - v2 (FLUX-based) is described as non-commercial for open weights, and sold as a hosted API on fal.
  - Sources: [IC-Light GitHub](https://github.com/lllyasviel/IC-Light), [HF lllyasviel/ic-light](https://huggingface.co/lllyasviel/ic-light/blob/main/README.md), [comfyui-wiki](https://comfyui-wiki.com/en/models/ic-light), [fal iclight-v2](https://fal.ai/models/fal-ai/iclight-v2/examples)
- **Harmonisation models:** no 2025–2026 open harmonisation model with a verified commercial licence was found in this search.

### Inferences
- **Do not "fix" teacher targets with face restorers or relighting.** If a target's face or light differs from the input person, the student learns to change identity and lighting: exactly the drift the mirror design avoids.
  - Better: rebuild each training target by pasting the input person's original face, hair, hands and background back over the teacher result, outside a dilated garment mask (MediaPipe classes). The student then learns "change only the garment".
  - This also removes the "table smear" class of failure from targets.
  - This is an inference, consistent with the background-preservation axis (PBC) used by CtrlVTON and OpenVTON-Bench.
- **At display time, the live mirror already takes the face and hands from the camera.** Per-frame face restoration would add flicker (see the cited findings above) for no gain.
- **If sharpening is wanted, use Real-ESRGAN (BSD-3) on the keyframe only.** Keyframes cross-fade, so any per-keyframe change would show as a pop. Test flicker before adopting it.
- **IC-Light v1 is usable only if the OpenRAIL-M weights are acceptable.** Relighting the garment region to match webcam light is untested and risks changing garment colour, which the fidelity filter would then penalise.

### Gaps
- Hand refiners (HandRefiner, RealisHuman and similar): licences and drift not researched.
- No harmonisation model with a confirmed commercial licence was found.
- Tiny super-resolution models suitable for the browser (SPAN, Swin2SR and similar): licences and speed not checked.
- No measurements found of flicker from applying SR or relighting to try-on keyframes specifically.
