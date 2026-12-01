// The garment photo sent to the AI try-on. Product photos on a plain backdrop often show the garment
// small in the middle (Pangaia's men's tee fills a third of its frame). The AI shrinks the photo to
// 576x768, so the garment ends up small and its outline unclear: on the owner seated at his laptop it
// rendered his own kameez in pale blue, placket and all. Cropped to the garment, the same render came
// back as a T-shirt.
//
// The backdrop itself goes white, which sets a white garment off from an off-white backdrop (sent on
// its own backdrop, Pangaia's tee came back without its logo). Only pixels within the backdrop's own
// noise of its colour count as backdrop, never a loose match: an earlier version took a white, cream
// or pale top on a model as backdrop and painted it white.
import { alphaBox, borderColour, cutOutFlatLay, keepMainBlobs } from "./mirror/math";

export interface GarmentCrop {
  /** Crop in photo pixels, 3:4; it may reach past the photo (white there). */
  x: number;
  y: number;
  width: number;
  height: number;
  /** 0 where the photo is its backdrop (within its noise, reached from the border), else 255. */
  alpha: Uint8ClampedArray;
}

/** Margin around what is cropped to, as a share of its longer side. */
const MARGIN = 0.1;

/**
 * Where to crop a product photo for the AI: around everything that isn't its plain backdrop (a
 * garment laid flat, or the whole model wearing it, which always contains the garment), when that
 * zooms in. Null when the backdrop isn't plain, the crop wouldn't zoom in, or what's left is too small
 * to be the garment (a print on a garment the colour of the backdrop).
 */
export function planGarmentCrop(rgba: Uint8ClampedArray, width: number, height: number): GarmentCrop | null {
  const border = borderColour(rgba, width, height);
  if (border.spread > 6) return null;
  // Just above the backdrop's own noise, so all of the garment and the model count: a white tee only
  // 4-7 levels off an off-white backdrop included.
  // (Noise of a level either way measures a spread of 0.67 and needs a tolerance of 2.)
  const tolerance = Math.max(3, Math.ceil(1 + 2 * border.spread));
  const alpha = cutOutFlatLay(rgba, width, height, tolerance);
  // Specks of noise left in the backdrop don't count towards the crop (under 2% of the biggest piece).
  const box = alphaBox(keepMainBlobs(alpha, width, height, 0.02), width, height);
  if (!box) return null;
  const bw = box.x1 - box.x0 + 1;
  const bh = box.y1 - box.y0 + 1;
  if (bw < 0.25 * width && bh < 0.25 * height) return null;
  const m = MARGIN * Math.max(bw, bh);
  let w = bw + 2 * m;
  let h = bh + 2 * m;
  // The AI works at 3:4: widen or heighten to that, around the centre.
  if (w / h > 3 / 4) h = (w * 4) / 3;
  else w = (h * 3) / 4;
  if (w * h > 0.6 * width * height) return null;
  const cx = (box.x0 + box.x1 + 1) / 2;
  const cy = (box.y0 + box.y1 + 1) / 2;
  return { x: Math.round(cx - w / 2), y: Math.round(cy - h / 2), width: Math.round(w), height: Math.round(h), alpha };
}

/** Longest side the photo is looked at (the crop is then taken from the full photo). */
const WORK_SIDE = 720;

/**
 * The garment photo to send to the AI: cropped as planGarmentCrop says, or the photo as it is.
 * Runs in a page (needs canvas); never fails the render, the original is the fallback.
 */
export async function garmentForRender(dataUrl: string): Promise<string> {
  try {
    const img = new Image();
    img.src = dataUrl;
    await img.decode();
    const s = Math.min(1, WORK_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
    const w = Math.max(1, Math.round(img.naturalWidth * s));
    const h = Math.max(1, Math.round(img.naturalHeight * s));
    const work = document.createElement("canvas");
    work.width = w;
    work.height = h;
    const ctx = work.getContext("2d", { willReadFrequently: true })!;
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, w, h);
    ctx.drawImage(img, 0, 0, w, h);
    const pixels = ctx.getImageData(0, 0, w, h);
    const plan = planGarmentCrop(pixels.data, w, h);
    if (!plan) return dataUrl;
    // The photo without its backdrop: the mask at work size, scaled up, cuts the full-size photo.
    for (let i = 0; i < plan.alpha.length; i++) pixels.data[i * 4 + 3] = plan.alpha[i]!;
    ctx.putImageData(pixels, 0, 0);
    const cut = document.createElement("canvas");
    cut.width = img.naturalWidth;
    cut.height = img.naturalHeight;
    const cctx = cut.getContext("2d")!;
    cctx.drawImage(work, 0, 0, cut.width, cut.height);
    cctx.globalCompositeOperation = "source-in";
    cctx.drawImage(img, 0, 0);
    const k = 1 / s;
    const out = document.createElement("canvas");
    out.width = Math.round(plan.width * k);
    out.height = Math.round(plan.height * k);
    const octx = out.getContext("2d")!;
    octx.fillStyle = "#fff";
    octx.fillRect(0, 0, out.width, out.height);
    octx.drawImage(cut, -plan.x * k, -plan.y * k);
    return out.toDataURL("image/jpeg", 0.92);
  } catch {
    return dataUrl;
  }
}
