// The garment photo sent to the AI try-on. Product photos on a plain backdrop often show the garment
// small in the middle (Pangaia's men's tee fills a third of its frame). The AI shrinks the photo to
// 576x768, so the garment ends up small and its outline unclear: on the owner seated at his laptop it
// rendered his own kameez in pale blue, placket and all. Cropped to the garment, the same render came
// back as a T-shirt.
//
// The crop only ever cuts the photo down; it never repaints a pixel. An earlier version cut the
// garment out and painted the rest white, and on a model wearing a white, cream or pale top on a
// white backdrop the top went with the backdrop and came out pure white.
import { alphaBox, borderColour, cutOutFlatLay, keepMainBlobs } from "./mirror/math";

export interface GarmentCrop {
  /** Crop in photo pixels, 3:4; it may reach past the photo, where the backdrop colour fills in. */
  x: number;
  y: number;
  width: number;
  height: number;
  /** The photo's backdrop colour. */
  backdrop: [number, number, number];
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
  const tolerance = Math.max(3, Math.ceil(1 + 3 * border.spread));
  // Specks of noise left in the backdrop don't count (under 2% of the biggest piece).
  const alpha = keepMainBlobs(cutOutFlatLay(rgba, width, height, tolerance), width, height, 0.02);
  const box = alphaBox(alpha, width, height);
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
  return { x: Math.round(cx - w / 2), y: Math.round(cy - h / 2), width: Math.round(w), height: Math.round(h), backdrop: border.colour };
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
    const plan = planGarmentCrop(ctx.getImageData(0, 0, w, h).data, w, h);
    if (!plan) return dataUrl;
    const k = 1 / s;
    const out = document.createElement("canvas");
    out.width = Math.round(plan.width * k);
    out.height = Math.round(plan.height * k);
    const octx = out.getContext("2d")!;
    octx.fillStyle = `rgb(${plan.backdrop.join(",")})`;
    octx.fillRect(0, 0, out.width, out.height);
    octx.drawImage(img, -plan.x * k, -plan.y * k);
    return out.toDataURL("image/jpeg", 0.92);
  } catch {
    return dataUrl;
  }
}
