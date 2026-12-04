// Live mirror engine, all on the device. For each camera frame:
//   * MediaPipe's pose landmarker finds shoulders, elbows, wrists, hips, knees and ankles;
//   * MediaPipe's segmenter labels skin, hair, clothes and background;
//   * both run in Web Workers (mirror-worker.js, see lib/mirror/lanes.ts) where the browser allows,
//     so the picture keeps the camera's frame rate on a slow device and the garment updates as often
//     as the models manage there;
//   * the garment, cut out of its product photo once, is a mesh skinned to those joints (see
//     lib/mirror/skin.ts), so sleeves follow the arms and a skirt follows the legs;
//   * the WebGL renderer (gl.ts) takes the person's own clothes off where the new garment doesn't
//     cover them, draws the garment with the camera's light and folds, and keeps hands in front.
// It is still a preview made from the product photo, not an AI render: "Make it real" in the UI
// sends a still frame to the render service for that. Built as its own bundle (mirror-engine.js).
import { FilesetResolver, ImageSegmenter, PoseLandmarker } from "@mediapipe/tasks-vision";
import { LIMITS } from "@tryon/shared";
import { dataUrlToBlob } from "../lib/dataurl";
import { encodeJpeg } from "../lib/image";
import { planPortraitCrop, type CropPlan } from "../lib/image-math";
import {
  LANDMARK,
  borderColour,
  closeGaps,
  defringe,
  cutOutFlatLay,
  flatLayAnchors,
  keepMainBlobs,
  sleeveJoints,
  toCanvas,
  topHemRow,
  noiseSigma,
  withHips,
  type AnchorKey,
  type Anchors,
  type MirrorCategory,
  type Pt,
} from "../lib/mirror/math";
import { InlineLane, WorkerLane, readMask, readPose, startWorker, type Lane, type Landmark, type MaskAnswer, type WorkerLike } from "../lib/mirror/lanes";
import { POSE_MODEL, POSE_SETTINGS, SEGMENT_MODEL } from "../lib/mirror/models";
import { QUALITY_LEVELS, QualityGovernor } from "../lib/mirror/quality";
import { AnchorTracker } from "../lib/mirror/track";
import { MIN_CHEST, faceOval, planSnapshot } from "../lib/mirror/framing";
import { buildMesh, deformMesh, segmentDistance, type GarmentMesh } from "../lib/mirror/skin";
import { ENGINE_GLOBAL, type MirrorEngine, type MirrorGarment, type MirrorSession, type MirrorSnap, type MirrorStatus, type PreparedGarmentInfo } from "../lib/mirror/types";
import { MirrorRenderer, type Capsule } from "./gl";

/** Landmarks below this visibility are treated as not seen. */
const VISIBLE = 0.5;
/** Garment photos are worked on at this size; plenty for an overlay. */
const WORK_SIDE = 720;
/** MediaPipe "selfie multiclass" categories: 0 background, 1 hair, 2 body skin, 3 face skin, 4 clothes, 5 others. */
const BODY_SKIN = 2;
const CLOTHES = 4;
/**
 * The garment is drawn a little larger than the body points, to cover the clothes underneath. A
 * laid-flat garment gets more width: its points sit on the outer shoulder seams, while the pose
 * model's shoulder points are the joints, a few centimetres further in.
 */
const INFLATE = { "on-model": { x: 1.06, y: 1.03 }, "flat-lay": { x: 1.2, y: 1.05 }, fitted: { x: 1.02, y: 1.0 } } as const;

/** Camera frames go to the workers at most this size on the long side (the models work at 256). */
const GRAB_SIDE = 640;
/** A body mask older than this no longer matches a moving body, so the old clothes stay on. */
/** How long a new Live AI keyframe takes to blend in over the previous one. */
const FADE_MS = 250;
const MASK_MAX_AGE_MS = 600;

/** Models for garment photos: used once per garment, on this thread. */
interface PhotoModels {
  image: PoseLandmarker;
  segmenter: ImageSegmenter;
}

/** The camera models on this thread, only when they can't run in workers. */
interface VideoModels {
  video: PoseLandmarker;
  liveSegmenter: ImageSegmenter;
}

interface Lanes {
  pose: Lane<Landmark[]>;
  segment: Lane<MaskAnswer>;
}

type Delegate = "GPU" | "CPU";
const pose = (vision: Awaited<ReturnType<typeof FilesetResolver.forVisionTasks>>, base: string, mode: "VIDEO" | "IMAGE", delegate: Delegate) =>
  PoseLandmarker.createFromOptions(vision, { baseOptions: { modelAssetPath: `${base}/${POSE_MODEL}`, delegate }, runningMode: mode, ...POSE_SETTINGS });
const segmenter = (vision: Awaited<ReturnType<typeof FilesetResolver.forVisionTasks>>, base: string, mode: "VIDEO" | "IMAGE", delegate: Delegate) =>
  ImageSegmenter.createFromOptions(vision, {
    baseOptions: { modelAssetPath: `${base}/${SEGMENT_MODEL}`, delegate },
    runningMode: mode,
    outputCategoryMask: mode === "VIDEO",
    outputConfidenceMasks: mode === "IMAGE",
  });

/** Builds models on the GPU, or on the CPU when the GPU can't (old drivers, blocklisted GPUs). */
function onGpuOrCpu<T>(base: string, make: (vision: Awaited<ReturnType<typeof FilesetResolver.forVisionTasks>>, d: Delegate) => Promise<T>): Promise<T> {
  return FilesetResolver.forVisionTasks(base).then((vision) =>
    make(vision, "GPU").catch((e) => {
      console.warn("[try-on] MediaPipe GPU delegate failed, using the CPU:", e);
      return make(vision, "CPU");
    }),
  );
}

function once<T>(load: () => Promise<T>): () => Promise<T> {
  let p: Promise<T> | undefined;
  return () => {
    p ??= load();
    p.catch(() => (p = undefined));
    return p;
  };
}

let assetBase = "";
const photoModels = once<PhotoModels>(() =>
  onGpuOrCpu(assetBase, async (v, d) => {
    const [image, seg] = await Promise.all([pose(v, assetBase, "IMAGE", d), segmenter(v, assetBase, "IMAGE", d)]);
    return { image, segmenter: seg };
  }),
);
const videoModels = once<VideoModels>(() =>
  onGpuOrCpu(assetBase, async (v, d) => {
    const [video, liveSegmenter] = await Promise.all([pose(v, assetBase, "VIDEO", d), segmenter(v, assetBase, "VIDEO", d)]);
    return { video, liveSegmenter };
  }),
);

/** mirror-worker.js sits next to this bundle. */
const WORKER_URL = (() => {
  const src = typeof document !== "undefined" ? (document.currentScript as HTMLScriptElement | null)?.src : undefined;
  return src ? new URL("mirror-worker.js", src).href : undefined;
})();

/** The two camera workers, or null where they can't run (the models then run on the page). Kept between sessions. */
const cameraWorkers = once<{ pose: WorkerLike; segment: WorkerLike; delegate: string } | null>(async () => {
  if (!WORKER_URL || typeof Worker === "undefined" || typeof createImageBitmap !== "function") return null;
  const make = () => new Worker(WORKER_URL) as unknown as WorkerLike;
  // Chrome runs every WebGL context, workers' included, through one GPU queue, so pose on the GPU waits
  // behind each segmentation (55-90 ms on an M1 Pro) and ends up several times slower than alone. On
  // the CPU (17 ms there) it doesn't queue at all. The segmenter is the one that needs the GPU: on the
  // CPU it takes over 200 ms.
  const started = await Promise.allSettled([
    startWorker(make, "pose", assetBase, ["CPU", "GPU"]),
    startWorker(make, "segment", assetBase, ["GPU", "CPU"]),
  ]);
  const [p, sg] = started;
  if (p.status === "fulfilled" && sg.status === "fulfilled") {
    const delegate = p.value.delegate === sg.value.delegate ? p.value.delegate : `${p.value.delegate}+${sg.value.delegate}`;
    return { pose: p.value.worker, segment: sg.value.worker, delegate };
  }
  for (const r of started) if (r.status === "fulfilled") r.value.worker.terminate();
  const why = started.find((r): r is PromiseRejectedResult => r.status === "rejected")?.reason;
  console.warn("[try-on] the mirror's models can't run in workers here, so they run on the page:", why);
  return null;
});

/** The camera frame for a worker, scaled down to GRAB_SIDE. */
function grabFrame(video: HTMLVideoElement): Promise<ImageBitmap> {
  const scale = Math.min(1, GRAB_SIDE / Math.max(video.videoWidth, video.videoHeight));
  if (scale >= 1) return createImageBitmap(video);
  const size = { resizeWidth: Math.round(video.videoWidth * scale), resizeHeight: Math.round(video.videoHeight * scale) };
  return createImageBitmap(video, { ...size, resizeQuality: "medium" }).catch(() => createImageBitmap(video));
}

async function startLanes(video: HTMLVideoElement): Promise<Lanes & { where: string }> {
  const workers = await cameraWorkers();
  if (workers) {
    const grab = () => grabFrame(video);
    return { pose: new WorkerLane(workers.pose, grab, readPose), segment: new WorkerLane(workers.segment, grab, readMask), where: `workers, ${workers.delegate}` };
  }
  const m = await videoModels();
  return {
    pose: new InlineLane((ts) => m.video.detectForVideo(video, ts).landmarks[0] ?? []),
    segment: new InlineLane((ts) => {
      const r = m.liveSegmenter.segmentForVideo(video, ts);
      const cm = r.categoryMask;
      const answer = cm ? { mask: cm.getAsUint8Array().slice(), width: cm.width, height: cm.height } : undefined;
      r.close();
      return answer;
    }),
    where: "page",
  };
}

/** Middle of the shoulders and hips that are in view (two at least). */
function torsoCentre(a: Anchors): Pt | null {
  const pts = [a.ls, a.rs, a.lh, a.rh].filter((p): p is Pt => !!p);
  if (pts.length < 2) return null;
  return { x: pts.reduce((s, p) => s + p.x, 0) / pts.length, y: pts.reduce((s, p) => s + p.y, 0) / pts.length };
}

function anchorsFrom(lm: Landmark[] | undefined, map: (p: Landmark) => Pt): Anchors {
  const out: Anchors = {};
  if (!lm) return out;
  for (const [key, index] of Object.entries(LANDMARK) as [AnchorKey, number][]) {
    const p = lm[index];
    if (p && (p.visibility ?? 1) >= VISIBLE && p.x > -0.05 && p.x < 1.05 && p.y > -0.05 && p.y < 1.05) out[key] = map(p);
  }
  return out;
}

async function loadImage(src: string): Promise<HTMLImageElement> {
  const img = new Image();
  img.decoding = "async";
  img.src = src;
  await img.decode();
  return img;
}

interface PreparedGarment {
  canvas: HTMLCanvasElement;
  /** Rest body points on the cut-out (pulled in a little, so the garment is drawn slightly larger). */
  anchors: Anchors;
  mesh: GarmentMesh;
  category: MirrorCategory;
  info: PreparedGarmentInfo;
}

const avg = (a?: number, b?: number) => (a !== undefined && b !== undefined ? (a + b) / 2 : (a ?? b));

/** Centre of four points, when all are known. */
function midpoint(...pts: (Pt | undefined)[]): Pt | null {
  if (!pts.every(Boolean)) return null;
  return { x: pts.reduce((s, p) => s + p!.x, 0) / pts.length, y: pts.reduce((s, p) => s + p!.y, 0) / pts.length };
}

/** Cuts the garment out of its product photo, finds its body points and builds the skinned mesh. */
async function prepareGarment(g: MirrorGarment, m: PhotoModels): Promise<PreparedGarment> {
  const img = await loadImage(g.dataUrl);
  const scale = Math.min(1, WORK_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
  const w = Math.max(1, Math.round(img.naturalWidth * scale));
  const h = Math.max(1, Math.round(img.naturalHeight * scale));
  const work = document.createElement("canvas");
  work.width = w;
  work.height = h;
  const ctx = work.getContext("2d", { willReadFrequently: true })!;
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, w, h);
  ctx.drawImage(img, 0, 0, w, h);
  const pixels = ctx.getImageData(0, 0, w, h);

  const lm = m.image.detect(work).landmarks[0];
  const seen = anchorsFrom(lm, (p) => ({ x: p.x * w, y: p.y * h }));
  // A top needs only the shoulders: a photo cut off above the hips (a close crop, or an AI render of
  // someone sitting at a laptop) gets its hips guessed. A dress still needs a hip in the photo.
  const onModel = g.category === "bottoms" ? !!(seen.lh && seen.rh) : !!(seen.ls && seen.rs && (g.category === "tops" || seen.lh || seen.rh));
  const body = g.category === "bottoms" ? seen : withHips(seen);

  let alpha: Uint8ClampedArray;
  let anchors: Anchors | null;
  if (g.fitted && !onModel) throw new Error("The AI render doesn't show your shoulders");
  if (onModel) {
    const seg = m.segmenter.segment(work);
    const mask = seg.confidenceMasks?.[CLOTHES]?.getAsFloat32Array();
    const skinMask = g.fitted ? seg.confidenceMasks?.[BODY_SKIN]?.getAsFloat32Array() : undefined;
    seg.close();
    if (!mask || mask.length !== w * h) throw new Error("The clothes segmenter returned no mask");
    // Confidence to alpha with a short ramp: crisp, slightly soft edges.
    const ramp = (c: number) => Math.max(0, Math.min(1, (c - 0.35) / 0.3)) * 255;
    const clothes = new Uint8ClampedArray(w * h);
    for (let i = 0; i < mask.length; i++) clothes[i] = ramp(mask[i]!);
    // What the mirror shows. An AI render of the person also shows their arms and neck as the new
    // garment leaves them (bare forearms under a tee, a bare neck above its collar): those come along,
    // so the old long sleeves and collar don't show around the garment. Not the hands, which move on
    // their own: skin within a hand's reach of a wrist stays the live camera's.
    const wear = clothes.slice();
    // The arms alone (skin beyond the garment), which carry on below its hem: cut there, a forearm
    // hanging past a T-shirt's hem ended in a straight line.
    const arms = new Uint8ClampedArray(w * h);
    if (skinMask && skinMask.length === w * h) {
      const sw = Math.max(1, seen.ls && seen.rs ? Math.hypot(seen.ls.x - seen.rs.x, seen.ls.y - seen.rs.y) : 0);
      // Each hand: from the wrist on along the forearm (straight down without an elbow), about half
      // a shoulder width long, which is how far fingers reach past the wrist.
      const hands: [Pt, Pt][] = [];
      for (const [wrist, elbow] of [
        [seen.lw, seen.le],
        [seen.rw, seen.re],
      ] as const) {
        if (!wrist) continue;
        const d = elbow ? Math.hypot(wrist.x - elbow.x, wrist.y - elbow.y) : 0;
        const dir = elbow && d > 1 ? { x: (wrist.x - elbow.x) / d, y: (wrist.y - elbow.y) / d } : { x: 0, y: 1 };
        hands.push([wrist, { x: wrist.x + dir.x * 0.5 * sw, y: wrist.y + dir.y * 0.5 * sw }]);
      }
      // The neck stays the camera's: it turns with the head, and the render's neck drawn on a turned
      // or leaning body showed as a second chin beside the real one.
      const neck = seen.ls && seen.rs ? { x: (seen.ls.x + seen.rs.x) / 2, y: (seen.ls.y + seen.rs.y) / 2 } : null;
      for (let i = 0; i < skinMask.length; i++) {
        let v = ramp(skinMask[i]!);
        if (v <= wear[i]!) continue;
        const x = i % w, y = (i - x) / w;
        if (neck && Math.abs(x - neck.x) < 0.4 * sw && y < neck.y + 0.3 * sw) continue;
        // Fading out over the hand, so the live hand takes over without a seam.
        for (const [a, b] of hands) v *= Math.min(1, Math.max(0, (segmentDistance({ x, y }, a, b) / sw - 0.15) / 0.15));
        arms[i] = v;
        wear[i] = Math.max(wear[i]!, v);
      }
    }

    const shoulderY = avg(body.ls?.y, body.rs?.y) ?? 0;
    const hipY = avg(body.lh?.y, body.rh?.y) ?? h * 0.55;
    const torso = Math.max(10, hipY - shoulderY);
    const ankleY = avg(body.la?.y, body.ra?.y);
    const xs = [body.ls, body.rs, body.lh, body.rh, body.lk, body.rk, body.le, body.re].filter(Boolean).map((p) => p!.x);
    const shoulderW = body.ls && body.rs ? Math.abs(body.ls.x - body.rs.x) : torso * 0.8;
    let top: number;
    let bottom: number;
    let reach = 0.9; // how far past the body points sleeves or a flared skirt may go, in shoulder widths
    if (g.category === "tops") {
      top = shoulderY - 0.45 * torso;
      // Same-colour trousers or shorts would continue the top in the mask, so a regular top stops
      // a little below the hips; a long top (kurta, tunic) follows its colour down to the knees.
      const hem = topHemRow(pixels.data, clothes, w, h, { shoulderY, hipY, x0: Math.min(...xs), x1: Math.max(...xs), maxY: ankleY ?? h - 1 });
      bottom = Math.min(hem + 2, hipY + (g.long ? 1.25 : 0.2) * torso);
    } else if (g.category === "one-pieces") {
      top = shoulderY - 0.45 * torso;
      bottom = (ankleY ?? h) - 0.04 * torso;
      reach = 1.2;
    } else {
      top = hipY - 0.2 * torso;
      bottom = (ankleY ?? h) - 0.04 * torso;
    }
    const left = Math.min(...xs) - reach * shoulderW;
    const right = Math.max(...xs) + reach * shoulderW;
    // On a plain studio background, pixels of the background colour are never the garment.
    const border = borderColour(pixels.data, w, h);
    const plain = border.spread < 14;
    const [br, bg, bb] = border.colour;
    const feather = Math.max(4, torso * 0.04);
    alpha = new Uint8ClampedArray(w * h);
    for (let y = Math.max(0, Math.floor(top)); y < Math.min(h, Math.ceil(bottom)); y++) {
      const fade = Math.min(1, (bottom - y) / feather); // soft hem where the cut is straight
      for (let x = Math.max(0, Math.floor(left)); x < Math.min(w, Math.ceil(right)); x++) {
        const i = y * w + x;
        if (plain && Math.abs(pixels.data[i * 4]! - br) + Math.abs(pixels.data[i * 4 + 1]! - bg) + Math.abs(pixels.data[i * 4 + 2]! - bb) < 45) continue;
        alpha[i] = Math.max(wear[i]! * fade, arms[i]!);
      }
    }
    // Below the garment's hem only the arms go on, down to the hands.
    for (let y = Math.max(0, Math.ceil(bottom)); y < h; y++) {
      for (let x = Math.max(0, Math.floor(left)); x < Math.min(w, Math.ceil(right)); x++) alpha[y * w + x] = arms[y * w + x]!;
    }
    alpha = keepMainBlobs(alpha, w, h, 0.15);
    // Strands of the model's hair across the garment are left out by the segmenter: close those thin gaps.
    alpha = closeGaps(alpha, w, h, 3);
    anchors = body;
  } else {
    alpha = cutOutFlatLay(pixels.data, w, h);
    anchors = flatLayAnchors(alpha, w, h, g.category);
    if (anchors && g.category !== "bottoms") anchors = { ...anchors, ...sleeveJoints(alpha, w, h, anchors) };
    if (anchors?.lk && anchors.rk && anchors.lh && g.category !== "tops") {
      // Laid flat, a skirt or trouser hem is about where the ankles would be.
      const shin = (anchors.lk.y - anchors.lh.y) * 0.9;
      anchors.la = { x: anchors.lk.x, y: Math.min(h - 1, anchors.lk.y + shin) };
      anchors.ra = { x: anchors.rk.x, y: anchors.la.y };
    }
  }
  if (!anchors) throw new Error("Couldn't find the garment's shape in this photo");

  // The soft edge takes the fabric's colour: otherwise the photo's backdrop (or skin at a neckline)
  // draws a light line around the garment on the person.
  defringe(pixels.data, alpha, w, h);

  // Apply the mask and crop to the garment.
  let x0 = w, y0 = h, x1 = -1, y1 = -1;
  for (let i = 0; i < w * h; i++) {
    const a = alpha[i]!;
    pixels.data[i * 4 + 3] = a;
    if (a >= 96) {
      const x = i % w;
      const yy = (i - x) / w;
      if (x < x0) x0 = x;
      if (x > x1) x1 = x;
      if (yy < y0) y0 = yy;
      if (yy > y1) y1 = yy;
    }
  }
  if (x1 < 0) throw new Error("Couldn't find the garment in this photo");
  ctx.putImageData(pixels, 0, 0);
  const pad = 6;
  x0 = Math.max(0, x0 - pad);
  y0 = Math.max(0, y0 - pad);
  x1 = Math.min(w - 1, x1 + pad);
  y1 = Math.min(h - 1, y1 + pad);
  const cut = document.createElement("canvas");
  cut.width = x1 - x0 + 1;
  cut.height = y1 - y0 + 1;
  cut.getContext("2d")!.drawImage(work, x0, y0, cut.width, cut.height, 0, 0, cut.width, cut.height);

  // Rest points on the cut-out, pulled towards the middle so the garment comes out a bit larger.
  const kind = onModel ? "on-model" : "flat-lay";
  // An AI render of the person already fits them: only the slightest widening, over the seams.
  const k = g.fitted ? INFLATE.fitted : INFLATE[kind];
  const pts = Object.values(anchors) as Pt[];
  const c = { x: pts.reduce((s, p) => s + p.x, 0) / pts.length - x0, y: pts.reduce((s, p) => s + p.y, 0) / pts.length - y0 };
  const rest: Anchors = {};
  for (const [key, p] of Object.entries(anchors) as [AnchorKey, Pt][]) {
    rest[key] = { x: c.x + (p.x - x0 - c.x) / k.x, y: c.y + (p.y - y0 - c.y) / k.y };
  }
  return {
    canvas: cut,
    anchors: rest,
    mesh: buildMesh(cut.width, cut.height, rest, g.category),
    category: g.category,
    info: { kind, width: cut.width, height: cut.height },
  };
}

/**
 * Capsules around the limbs and a torso outline, for the body parts this garment replaces (clothes
 * there are taken off), plus forearms and hands (kept in front). A top replaces the shirt, not the
 * trousers; bottoms replace the trousers; a dress replaces both.
 */
function bodyShapes(a: Anchors, category: MirrorCategory | null): { limbs: Capsule[]; arms: Capsule[]; torso: Pt[] | null; core: Pt[] | null } {
  const sw = a.ls && a.rs ? Math.hypot(a.ls.x - a.rs.x, a.ls.y - a.rs.y) : a.lh && a.rh ? Math.hypot(a.lh.x - a.rh.x, a.lh.y - a.rh.y) * 1.3 : 0;
  const limbs: Capsule[] = [];
  const arms: Capsule[] = [];
  if (!sw) return { limbs, arms, torso: null, core: null };
  const add = (from?: Pt, to?: Pt, r = 0.15) => {
    if (from && to) limbs.push({ a: from, b: to, r: r * sw });
  };
  const upper = category !== "bottoms";
  const lower = category !== "tops";
  if (upper) {
    add(a.ls, a.le, 0.25);
    add(a.le, a.lw, 0.17);
    add(a.rs, a.re, 0.25);
    add(a.re, a.rw, 0.17);
    // Shoulder caps: the old sleeve's top sits around the joint, wider than the arm.
    add(a.ls, a.ls, 0.3);
    add(a.rs, a.rs, 0.3);
  }
  if (lower) {
    add(a.lh, a.lk, 0.27);
    add(a.lk, a.la, 0.2);
    add(a.rh, a.rk, 0.27);
    add(a.rk, a.ra, 0.2);
  }
  for (const [e, wr] of [
    [a.le, a.lw],
    [a.re, a.rw],
  ] as const) {
    if (e && wr) arms.push({ a: e, b: { x: wr.x + (wr.x - e.x) * 0.4, y: wr.y + (wr.y - e.y) * 0.4 }, r: 0.13 * sw });
  }
  let torso: Pt[] | null = null;
  let core: Pt[] | null = null;
  const quad = category === "bottoms" ? [a.lh, a.rh, a.rk, a.lk] : [a.ls, a.rs, a.rh, a.lh];
  if (quad.every(Boolean)) {
    const q = quad as Pt[];
    // The body between its own joints: an arm hanging at the side is outside it, a hand in front of
    // the stomach inside (the renderer keeps such hands in front of the garment).
    core = q;
    const cx = q.reduce((s, p) => s + p.x, 0) / 4;
    const cy = q.reduce((s, p) => s + p.y, 0) / 4;
    torso = q.map((p) => ({ x: cx + (p.x - cx) * 1.22, y: cy + (p.y - cy) * 1.3 }));
  }
  return { limbs, arms, torso, core };
}

async function start(o: { canvas: HTMLCanvasElement; stream: MediaStream; assetBase: string; mirrored?: boolean }): Promise<MirrorSession> {
  const mirrored = o.mirrored ?? true;
  // Developer view of the live body mask: add #mirror-debug to the page address.
  const debug = /mirror-debug/.test(location.hash);
  // Developer timings: add #mirror-profile to the page address. Each second globalThis.__mirrorProfile
  // gets the average milliseconds per stage, a number in globalThis.__mirrorLevel pins the speed step,
  // and globalThis.__mirrorSync = true also waits for the GPU after each frame (slows the mirror down).
  // globalThis.__mirrorTrace keeps the last minute of body points and frame times, to replay smoothing
  // and prediction offline (lib/mirror/track.ts), globalThis.__mirrorGarment the garment cut-out and
  // __mirrorRest its body points.
  const profile = /mirror-profile/.test(location.hash);
  const dev = globalThis as unknown as {
    __mirrorProfile?: Record<string, number>;
    __mirrorLevel?: number;
    __mirrorSync?: boolean;
    __mirrorTrace?: { width: number; height: number; frames: number[]; poses: { at: number; recv: number; raw: Anchors }[] };
    /** The garment cut-out, as drawn on the body (PNG data URL). */
    __mirrorGarment?: string;
    __mirrorRest?: Anchors;
  };
  const trace = profile ? { width: 0, height: 0, frames: [] as number[], poses: [] as { at: number; recv: number; raw: Anchors }[] } : null;
  if (trace) dev.__mirrorTrace = trace;
  const spent: Record<string, number> = {};
  const lap = (stage: string, since: number): number => {
    const t = performance.now();
    spent[stage] = (spent[stage] ?? 0) + t - since;
    return t;
  };
  const listeners = new Set<(s: MirrorStatus) => void>();
  let status: MirrorStatus = { state: "loading", message: "Starting the camera…" };
  const emit = (s: MirrorStatus) => {
    const next = { ...s, fps: s.fps ?? status.fps, bodyFps: s.bodyFps ?? status.bodyFps, quality: s.quality ?? status.quality };
    const same = next.state === status.state && next.message === status.message && next.fps === status.fps;
    if (same && next.bodyFps === status.bodyFps && next.quality === status.quality) return;
    status = next;
    for (const l of listeners) l(next);
  };

  const video = document.createElement("video");
  video.muted = true;
  video.playsInline = true;
  video.srcObject = o.stream;
  await video.play();
  if (!video.videoWidth) await new Promise((r) => video.addEventListener("loadedmetadata", r, { once: true }));

  // The camera shows straight away and the body tracker loads behind it: on a first visit to the web
  // version that's about 24 MB to download.
  const renderer = new MirrorRenderer(o.canvas);
  assetBase = o.assetBase;
  emit({ state: "loading", message: "Loading the body tracker…" });
  const photoReady = photoModels();
  photoReady.catch(() => {});
  let lanes: Lanes | null = null;
  let broken = false;
  startLanes(video).then(
    (l) => {
      lanes = l;
      console.info(`[try-on] live mirror models: ${l.where}`);
    },
    (e) => {
      broken = true;
      emit({ state: "error", message: `The body tracker couldn't start: ${e instanceof Error ? e.message : String(e)}` });
    },
  );

  let crop: CropPlan = planPortraitCrop(video.videoWidth, video.videoHeight, 3 / 4);
  let videoW = 0;
  let videoH = 0;
  const fit = () => {
    videoW = video.videoWidth;
    videoH = video.videoHeight;
    crop = planPortraitCrop(videoW, videoH, 3 / 4);
    renderer.resize(Math.round(crop.sw), Math.round(crop.sh));
  };
  fit();

  // Skin colour, room light and a background colour, sampled from a small copy of the frame.
  const probe = document.createElement("canvas");
  probe.width = 48;
  probe.height = 64;
  const pctx = probe.getContext("2d", { willReadFrequently: true })!;
  let skin: [number, number, number] = [0.78, 0.6, 0.5];
  let oldColour: [number, number, number] | null = null;
  let fill: [number, number, number] = [0.85, 0.85, 0.85];
  let sceneLum = 0.5;
  // The mask is a few frames old; maskShift is how far the body has moved since (crop pixels).
  let maskShift: Pt = { x: 0, y: 0 };
  const maskAtVideo = (m: Uint8Array, vx: number, vy: number): number => {
    const x = Math.floor((vx - maskShift.x / videoW) * maskW);
    const y = Math.floor((vy - maskShift.y / videoH) * maskH);
    return x < 0 || y < 0 || x >= maskW || y >= maskH ? -1 : m[y * maskW + x]!;
  };
  // The camera's noise, from a patch of its frame at full resolution (a corner: usually wall).
  const noisePatch = document.createElement("canvas");
  noisePatch.width = 64;
  noisePatch.height = 64;
  const nctx = noisePatch.getContext("2d", { willReadFrequently: true })!;
  let grain = 0;
  const sample = (mask: Uint8Array | null) => {
    nctx.drawImage(video, crop.sx + 8, crop.sy + 8, 64, 64, 0, 0, 64, 64);
    const sigma = noiseSigma(nctx.getImageData(0, 0, 64, 64).data, 64, 64);
    grain = grain ? grain * 0.7 + sigma * 0.3 : sigma;
    pctx.drawImage(video, crop.sx, crop.sy, crop.sw, crop.sh, 0, 0, probe.width, probe.height);
    const px = pctx.getImageData(0, 0, probe.width, probe.height).data;
    const skinAcc = [0, 0, 0, 0];
    const bgAcc = [0, 0, 0, 0];
    let lum = 0;
    for (let j = 0; j < probe.height; j++) {
      for (let i = 0; i < probe.width; i++) {
        const k = (j * probe.width + i) * 4;
        const r = px[k]! / 255, g = px[k + 1]! / 255, b = px[k + 2]! / 255;
        lum += 0.299 * r + 0.587 * g + 0.114 * b;
        if (!mask) continue;
        const vx = (crop.sx + ((i + 0.5) / probe.width) * crop.sw) / videoW;
        const vy = (crop.sy + ((j + 0.5) / probe.height) * crop.sh) / videoH;
        const cat = maskAtVideo(mask, vx, vy);
        const acc = cat === 2 || cat === 3 ? skinAcc : cat === 0 ? bgAcc : null;
        if (acc) {
          acc[0]! += r;
          acc[1]! += g;
          acc[2]! += b;
          acc[3]! += 1;
        }
      }
    }
    sceneLum = 0.8 * sceneLum + 0.2 * (lum / (probe.width * probe.height));
    // The person's own garment that the new one replaces: clothes pixels around mid-chest, or
    // mid-thigh for bottoms.
    const g = garment;
    const at = g?.category === "bottoms" ? midpoint(target.lh, target.rh, target.lk, target.rk) : midpoint(target.ls, target.rs, target.lh, target.rh);
    if (mask && at) {
      const old = [0, 0, 0, 0];
      const pi = Math.round((at.x / crop.sw) * probe.width);
      const pj = Math.round((at.y / crop.sh) * probe.height);
      for (let j = pj - 3; j <= pj + 3; j++) {
        for (let i = pi - 2; i <= pi + 2; i++) {
          if (i < 0 || j < 0 || i >= probe.width || j >= probe.height) continue;
          const vx = (crop.sx + ((i + 0.5) / probe.width) * crop.sw) / videoW;
          const vy = (crop.sy + ((j + 0.5) / probe.height) * crop.sh) / videoH;
          if (maskAtVideo(mask, vx, vy) !== CLOTHES) continue;
          const k = (j * probe.width + i) * 4;
          old[0]! += px[k]! / 255;
          old[1]! += px[k + 1]! / 255;
          old[2]! += px[k + 2]! / 255;
          old[3]! += 1;
        }
      }
      if (old[3]! >= 5) {
        const c: [number, number, number] = [old[0]! / old[3]!, old[1]! / old[3]!, old[2]! / old[3]!];
        oldColour = oldColour ? [0, 1, 2].map((i) => oldColour![i]! * 0.7 + c[i]! * 0.3) as [number, number, number] : c;
      }
    }
    const blend = (cur: [number, number, number], a: number[], weight: number): [number, number, number] =>
      a[3]! > 4 ? [0, 1, 2].map((i) => cur[i]! * (1 - weight) + (a[i]! / a[3]!) * weight) as [number, number, number] : cur;
    skin = blend(skin, skinAcc, 0.3);
    fill = blend(fill, bgAcc, 0.3);
  };

  // Smooths the body points and carries them forward to the frame being drawn (lib/mirror/track.ts).
  const tracker = new AnchorTracker();
  // Torso centre as drawn in the last second of frames: the segmenter's mask is 50-150 ms old, so it
  // is moved by how far the body went since its frame, or the old clothes come off where the body was.
  const drawn: { t: number; x: number; y: number }[] = [];
  let garment: PreparedGarment | null = null;
  // A picked garment that isn't drawn: it waits for its AI render (see MirrorGarment.preview).
  let waiting: { category: MirrorCategory; hint: string } | null = null;
  const previewAll = /mirror-preview/.test(location.hash);
  // The part of the camera frame the last snapshot sent to the AI: its render lines up with it.
  // The snapshot of the AI render being worn: its fill follows the body from where it was then.
  let wornSnap: MirrorSnap | null = null;
  // How well the body still matches the pose of the AI render being worn (1 = as it was, 0 = far off).
  let poseFit = 1;
  // Live AI: the garment before the newest keyframe, fading out under it (FADE_MS from fadeStart).
  let prevGarment: PreparedGarment | null = null;
  let prevPositions: Float32Array<ArrayBuffer> | null = null;
  let fadeStart = 0;
  let garmentToken = 0;
  let preparing = false;
  let stopped = false;
  let lastSeen = 0;
  let frames = 0;
  let fpsFrames = 0;
  let fpsSince = performance.now();
  let lastVideoTime = -1;
  let lastFrameAt = 0;
  let target: Anchors = {};
  let poseAt = -1;
  let mask: Uint8Array | null = null;
  let maskAt = -1;
  let maskW = 0;
  let maskH = 0;
  let positions: Float32Array<ArrayBuffer> | null = null;
  // Cheaper steps when tracking falls behind the camera (older laptops, phones): see lib/mirror/quality.ts.
  const governor = new QualityGovernor();
  // setLight(true): body tracking only while an AI render needs the GPU, then back to where it was.
  let light = false;
  let levelBeforeLight = 0;
  // One pass per camera frame. requestAnimationFrame runs at the screen's rate (120 Hz on some
  // laptops), and a live video's currentTime moves on every time, so the fallback paces itself by the
  // camera's own frame rate instead.
  const rvfc = typeof video.requestVideoFrameCallback === "function";
  const cameraRate = o.stream.getVideoTracks()[0]?.getSettings().frameRate ?? 30;
  let presented = 0;
  let presentedSince = 0;
  const schedule = () => {
    if (stopped) return;
    if (rvfc) {
      video.requestVideoFrameCallback((_, meta) => {
        presented = meta.presentedFrames;
        frame();
      });
    } else requestAnimationFrame(frame);
  };

  const frame = () => {
    if (stopped) return;
    const now = performance.now();
    if (video.videoWidth && (video.videoWidth !== videoW || video.videoHeight !== videoH)) fit();
    if (profile && typeof dev.__mirrorLevel === "number") governor.level = dev.__mirrorLevel;
    if (light) governor.level = QUALITY_LEVELS.length - 1;
    const fresh = rvfc ? true : video.currentTime !== lastVideoTime && now - lastFrameAt >= 800 / cameraRate;
    if (video.readyState >= 2 && fresh) {
      lastVideoTime = video.currentTime;
      lastFrameAt = now;
      let t = now;
      const level = governor.current;
      if (lanes) {
        lanes.pose.submit(now);
        if (level.segmentEvery > 0 && frames % level.segmentEvery === 0) lanes.segment.submit(now);
        if (profile) t = lap("models", t);
        if (lanes.pose.at !== poseAt) {
          poseAt = lanes.pose.at;
          const raw = anchorsFrom(lanes.pose.latest ?? undefined, (p) => toCanvas(p, { width: videoW, height: videoH }, crop, false));
          tracker.update(raw, poseAt);
          if (raw.ls || raw.lh) lastSeen = now;
          if (trace) {
            trace.poses.push({ at: poseAt, recv: now, raw });
            if (trace.poses.length > 2400) trace.poses.splice(0, 600);
          }
        }
        const m = lanes.segment.latest;
        if (level.segmentEvery === 0) mask = null;
        else if (m && lanes.segment.at !== maskAt) {
          maskAt = lanes.segment.at;
          mask = m.mask;
          maskW = m.width;
          maskH = m.height;
        }
      }
      // Where the body is now: the newest answer is for a frame taken a little earlier. Sitting at a
      // laptop, the hips are usually out of view: for a top or a dress they're guessed from the shoulders.
      target = tracker.at(now);
      if (garment?.category !== "bottoms") target = withHips(target);
      const centre = torsoCentre(target);
      // An AI render fits the pose it was made from. Far from it (much nearer or further, tilted,
      // moved aside) it would be drawn in the wrong place, so it fades out until the person is back.
      const snapSh = wornSnap?.shoulders;
      if (snapSh && target.ls && target.rs) {
        const swNow = Math.hypot(target.ls.x - target.rs.x, target.ls.y - target.rs.y);
        const swThen = Math.max(1, Math.hypot(snapSh.l.x - snapSh.r.x, snapSh.l.y - snapSh.r.y));
        const tilt = (a: Pt, b: Pt) => Math.atan2(a.y - b.y, a.x - b.x);
        const dTilt = Math.abs(((tilt(target.ls, target.rs) - tilt(snapSh.l, snapSh.r) + 3 * Math.PI) % (2 * Math.PI)) - Math.PI);
        const midNow = { x: (target.ls.x + target.rs.x) / 2 + crop.sx, y: (target.ls.y + target.rs.y) / 2 + crop.sy };
        const midThen = { x: (snapSh.l.x + snapSh.r.x) / 2, y: (snapSh.l.y + snapSh.r.y) / 2 };
        const off = Math.max(Math.abs(Math.log(Math.max(1, swNow) / swThen)) / 0.3, dTilt / 0.3, Math.hypot(midNow.x - midThen.x, midNow.y - midThen.y) / (0.9 * swThen));
        const fit = 1 - Math.min(1, Math.max(0, (off - 0.75) / 0.25));
        poseFit = poseFit * 0.8 + fit * 0.2;
      } else poseFit = 1;
      if (centre) drawn.push({ t: now, ...centre });
      while (drawn.length && drawn[0]!.t < now - 1000) drawn.shift();
      const then = centre ? drawn.find((d) => d.t === maskAt) : undefined;
      maskShift = centre && then ? { x: centre.x - then.x, y: centre.y - then.y } : { x: 0, y: 0 };
      if (trace) {
        trace.width = crop.sw;
        trace.height = crop.sh;
        trace.frames.push(now);
        if (trace.frames.length > 2400) trace.frames.splice(0, 600);
      }
      const liveMask = mask && now - maskAt < MASK_MAX_AGE_MS ? mask : null;
      if (frames % 12 === 0) sample(liveMask);
      if (profile) t = lap("sample", t);
      frames++;
      fpsFrames++;
      const seen = now - lastSeen < 700;
      positions = garment && seen ? deformMesh(garment.mesh, garment.anchors, target, garment.category, positions ?? undefined) : null;
      // The outgoing keyframe keeps following the body while it fades.
      const fade = prevGarment ? Math.min(1, (now - fadeStart) / FADE_MS) : 1;
      if (prevGarment && fade < 1 && seen) prevPositions = deformMesh(prevGarment.mesh, prevGarment.anchors, target, prevGarment.category, prevPositions ?? undefined);
      if (fade >= 1) {
        prevGarment = null;
        prevPositions = null;
      }
      const shapes = bodyShapes(target, garment?.category ?? null);
      if (profile) t = lap("mesh", t);
      renderer.render({
        video,
        crop,
        mask: liveMask,
        maskWidth: maskW,
        maskHeight: maskH,
        debug,
        oldColour,
        positions,
        limbs: shapes.limbs,
        arms: shapes.arms,
        torso: shapes.torso,
        core: shapes.core,
        face: garment ? faceOval(lanes?.pose.latest, (p) => toCanvas(p, { width: videoW, height: videoH }, crop, false)) : null,
        skin,
        sceneLum,
        fill,
        grain,
        renderShift: wornSnap?.centre && centre ? { x: centre.x + crop.sx - wornSnap.centre.x, y: centre.y + crop.sy - wornSnap.centre.y } : null,
        garmentOpacity: poseFit,
        fade,
        prevPositions: fade < 1 ? prevPositions : null,
        mirrored,
        takeOff: level.takeOff && liveMask !== null,
        maskShift,
      });
      if (profile) {
        t = lap("draw", t);
        if (dev.__mirrorSync) {
          renderer.finish(); // waits for the GPU, so its time shows here and not in the next stage
          t = lap("gpu", t);
        }
        lap("frame", now);
      }
      // Until the tracker is ready (or if it failed) the status already says so.
      if (lanes && !broken) {
        const category = garment?.category ?? waiting?.category;
        // Sitting close to a laptop, a top has only a strip of chest to sit on: say how to fix that.
        const close = category !== "bottoms" && target.ls && target.rs && crop.sh - (target.ls.y + target.rs.y) / 2 < MIN_CHEST * Math.hypot(target.ls.x - target.rs.x, target.ls.y - target.rs.y);
        const lost = category === "bottoms" ? "Step back until your hips and knees are in view." : "Face the camera, with your shoulders in view.";
        if (garment) {
          if (seen && positions) {
            const far = wornSnap && poseFit < 0.5;
            emit({ state: "tracking", message: far ? "Sit the way you did for the photo: the AI version fits that pose." : close ? "Sit back a little, so your chest shows." : "Move around: the garment follows you." });
          }
          else emit({ state: "looking", message: lost });
        } else if (waiting && !preparing) {
          if (seen && (target.ls || target.lh)) emit({ state: "tracking", message: close ? "Sit back a little, so your chest shows." : waiting.hint });
          else emit({ state: "looking", message: lost });
        } else if (!preparing) emit({ state: "tracking", message: "Pick a garment to see it on you." });
      }
    }
    if (now - fpsSince >= 1000) {
      const secs = (now - fpsSince) / 1000;
      const fps = Math.round(fpsFrames / secs);
      // Frames the camera delivered (the fallback loop can only go by what the camera promised).
      const camera = rvfc ? Math.round((presented - presentedSince) / secs) : Math.round(cameraRate);
      presentedSince = presented;
      const body = lanes?.pose.stats();
      const masks = lanes?.segment.stats();
      const bodyFps = body ? Math.round(body.answers / secs) : undefined;
      const quality = body ? governor.update({ camera, drawn: fps, body: bodyFps ?? 0 }) : governor.level;
      emit({ ...status, fps, bodyFps, quality });
      if (profile) {
        const per: Record<string, number> = { fps, camera, body: bodyFps ?? 0, masks: Math.round((masks?.answers ?? 0) / secs), level: governor.level };
        per.poseMs = Math.round((body?.ms ?? 0) * 10) / 10;
        per.segMs = Math.round((masks?.ms ?? 0) * 10) / 10;
        for (const k of Object.keys(spent)) {
          per[k] = Math.round((spent[k]! / Math.max(1, fpsFrames)) * 10) / 10;
          spent[k] = 0;
        }
        dev.__mirrorProfile = per;
      }
      fpsFrames = 0;
      fpsSince = now;
    }
    schedule();
  };
  schedule();

  // The camera frame for an AI photo now, if it is usable (lib/mirror/framing.ts), cropped around the
  // shoulders, with where it came from in the frame; otherwise what to change.
  const takeFrame = async (
    wanted: MirrorCategory | undefined,
    maxSide: number,
    quality: number,
  ): Promise<{ dataUrl: string; width: number; height: number; snap: MirrorSnap } | { problem: string }> => {
    const category = wanted ?? garment?.category ?? waiting?.category ?? "tops";
    const fresh = lanes && performance.now() - lanes.pose.at < 400 ? lanes.pose.latest : null;
    const plan = planSnapshot(fresh, videoW, videoH, category, crop);
    if (!("crop" in plan)) return plan;
    // Torso centre and shoulders in video pixels when the photo was taken.
    const c = torsoCentre(target);
    const toVideo = (p: Pt) => ({ x: p.x + crop.sx, y: p.y + crop.sy });
    const snap: MirrorSnap = {
      crop: plan.crop,
      centre: c ? toVideo(c) : null,
      shoulders: target.ls && target.rs ? { l: toVideo(target.ls), r: toVideo(target.rs) } : undefined,
    };
    const enc = await encodeJpeg(video, maxSide, plan.crop, { quality });
    return { dataUrl: enc.dataUrl, width: enc.width, height: enc.height, snap };
  };

  return {
    async setGarment(g) {
      const token = ++garmentToken;
      if (!g || (!g.fitted && !g.preview && !previewAll)) {
        garment = null;
        waiting = g ? { category: g.category, hint: g.waitHint ?? "Press “Make it real” to see yourself in it, live." } : null;
        preparing = false;
        renderer.setGarment(null, null);
        renderer.setRender(null, null);
        wornSnap = null;
        return null;
      }
      waiting = null;
      // From here until the garment is on, the status says what's happening, not "Pick a garment".
      preparing = true;
      try {
        const models = await photoReady; // may still be loading on a first visit
        if (token !== garmentToken) return null; // another garment arrived meanwhile
        emit({ state: "loading", message: "Cutting the garment out of its photo…" });
        const prepared = await prepareGarment(g, models);
        if (token !== garmentToken) return prepared.info;
        // A Live AI keyframe fades in over the one before it, which keeps its own mesh meanwhile.
        const fadeIn = !!g.fadeIn && garment !== null;
        prevGarment = fadeIn ? garment : null;
        prevPositions = fadeIn ? positions : null;
        fadeStart = performance.now();
        garment = prepared;
        positions = null;
        poseFit = 1; // a fresh render matches the body as it is now
        renderer.setGarment(prepared.canvas, prepared.mesh, !!g.fitted, fadeIn);
        // The render as a whole lines up with the frame it was made from (same shape): it fills in
        // where the old clothes stick out from under the new garment.
        // The snapshot this render was made from (not simply the latest one: renders are kept per
        // garment and type, and the person may have moved and taken other snapshots since).
        const snap = g.fitted ? (g.snap ?? null) : null;
        const render = snap ? await loadImage(g.dataUrl).catch(() => null) : null;
        if (token !== garmentToken) return prepared.info;
        const fits = render && snap && Math.abs(render.naturalWidth / render.naturalHeight - snap.crop.sw / snap.crop.sh) < 0.03;
        wornSnap = fits ? snap : null;
        renderer.setRender(fits ? render : null, fits ? snap.crop : null);
        if (profile) {
          dev.__mirrorGarment = prepared.canvas.toDataURL("image/png");
          dev.__mirrorRest = prepared.anchors;
        }
        if (!lanes && !broken) emit({ state: "loading", message: "Loading the body tracker…" });
        return prepared.info;
      } finally {
        if (token === garmentToken) preparing = false;
      }
    },
    async snapshot(wanted) {
      // Waits up to 4 s for a frame the AI can dress (facing the camera, hands down, chest in view)
      // and sends the part of the camera frame around the shoulders, not the mirror's narrow crop.
      let problem = "Face the camera, so it can see you.";
      for (const end = performance.now() + 4000; performance.now() < end; ) {
        const take = await takeFrame(wanted, LIMITS.personMaxSide, 0.9);
        if ("dataUrl" in take) return take;
        problem = take.problem;
        await new Promise((r) => setTimeout(r, 100));
      }
      throw new Error(problem);
    },
    async keyframe(wanted) {
      // Live AI: this frame or none. The renderer works at 576x768, so a smaller JPEG uploads faster.
      const take = await takeFrame(wanted, 864, 0.85);
      return "dataUrl" in take ? { blob: dataUrlToBlob(take.dataUrl), snap: take.snap } : null;
    },
    onStatus(cb) {
      listeners.add(cb);
      cb(status);
    },
    setLight(on) {
      if (on === light) return;
      light = on;
      if (on) levelBeforeLight = governor.level;
      else governor.level = levelBeforeLight;
    },
    stop() {
      stopped = true;
      for (const t of o.stream.getTracks()) t.stop();
      video.srcObject = null;
      listeners.clear();
    },
  };
}

const engine: MirrorEngine = { start };
(globalThis as unknown as Record<string, MirrorEngine>)[ENGINE_GLOBAL] = engine;
