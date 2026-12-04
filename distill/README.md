# Distilling FASHN VTON 1.5 for Live AI

Live AI (the mirror's opt-in mode) sends camera keyframes to the render server and wears each
render as it comes back. FASHN VTON 1.5 needs about 25 network passes per image (15 guided Euler
steps), which is 2 minutes on an M1 Pro and still seconds on a GPU. A **student** that reaches the
same image in 1–2 conditional passes is what makes live keyframes possible: about 1/25 of the work.

The student is FASHN plus a LoRA adapter (`vton-server/student.py`). The server switches the
adapter on for live keyframes only, so "Make it real" keeps the full teacher.

## Steps

1. **Inputs** (people and garments, commercially clean):
   `fetch_vivid.py` takes frames and garment photos from a sample of ViViD
   (Hugging Face `alibaba-yuanjing-aigclab/ViViD`, tagged Apache-2.0) by reading only the members it
   needs from the 32 GB zip. AI-generated people (FLUX.1-schnell, Apache-2.0) can be added to the same
   folders. They are only ever inputs to the teacher, never targets. No store photos, no photos of real
   users.
2. **Teacher pairs:** `make_pairs.py` renders each (person, garment) pair with the teacher at full
   quality (30 guided steps) from noise with a known seed. It saves the model inputs, the seed and
   the result (`NNNNNN.npz`). It is resumable and shardable across GPUs.
3. **Training:** `train.py` trains the adapter so that 1 and 2 conditional steps from the same noise
   land on the teacher's image (L2 + LPIPS). The base model is frozen and the blocks are checkpointed,
   so it fits a 16 GB GPU. It validates on held-out pairs and writes side-by-side JPEGs.
4. **Serving:** `python vton-server/server.py --student runs/s1/student.safetensors --live-steps 1`.

Use the FASHN venv's Python (3.12). The system Python 3.9 on this Mac hangs on HTTPS.

```bash
PY=~/Drive/vton-upstream/.venv/bin/python
$PY distill/fetch_vivid.py --out data/vivid --clips 400 --frames 3
$PY distill/make_pairs.py --persons data/vivid/persons --garments data/vivid/garments --out data/pairs --pairs 1500
pip install lpips   # BSD-2, for the perceptual loss
$PY distill/train.py --data data/pairs --out runs/s1 --iters 3000
```

`data/` and `runs/` stay out of git: they hold frames of people.

## On Kaggle (free T4 x2)

`kaggle/run.py` does all of the above in a Kaggle notebook: it sets up FASHN (upstream commit and
pinned packages), fetches ViViD, makes pairs on both GPUs at once and trains with one process per GPU.
`kaggle/build_notebook.py` packs this checkout's code into a notebook to import:

```bash
python3 distill/kaggle/build_notebook.py smoke -o /tmp/tryon-smoke.ipynb   # ~25 min: s/pair, s/step, fp16 vs fp32
python3 distill/kaggle/build_notebook.py pairs --run-args "--pairs 1200 --hours 11" -o /tmp/tryon-pairs.ipynb
python3 distill/kaggle/build_notebook.py train --run-args "--iters 2000 --hours 11" -o /tmp/tryon-train.ipynb
```

On kaggle.com: open a new notebook, choose File > Import Notebook, set Accelerator "GPU T4 x2" and
Internet on, then Save Version > Save & Run All. A saved run carries on with no browser open, up to
12 hours. Pairs are written to the notebook's output as `pairs-<start>-NN.tar`. For training, add
that output as an input. Training resumes from a `run/` it finds among the inputs.

On a T4 the teacher runs in float16 (bfloat16 is only emulated there). Teacher settings are the
server's "Make it real" ones: 15 steps, guidance 1.5 for the first 10. With `--webcam 0.6`, most
tops pairs crop the person the way a laptop camera frames someone at a desk (`framing.py`).

## Known gap

ViViD's people are full-body studio and catwalk shots, while Live AI sees upper-body webcam frames
(often seated, face close). `make_pairs.py --webcam` crops ViViD people to webcam framing (and every pair skips people seen from behind), which fixes
the framing but not the setting: studio light and standing poses, never a room, a chair or a laptop's
camera noise. Worse, ViViD's videos cut most people off at the mouth or eyes, so its pairs teach almost
nothing about faces, which Live AI must keep. People generated in webcam settings, with faces, are the
next data source to add (FLUX.1-schnell is Apache-2.0 but slow on a T4).

Training ignores FASHN's black padding (`framing.content_box`): a webcam crop is wider than FASHN's 2:3
frame, the teacher paints clothes into the bars, and the server crops them off anyway.

## Gate

Keep the smallest step count whose held-out renders stay close to the teacher (LPIPS in
`val.jsonl`, and side by side in `val-*.jpg`), then compare live on real webcam clips. Applying
one-step distillation to FASHN is our own work and unproven, so each stage is checked before the next.
