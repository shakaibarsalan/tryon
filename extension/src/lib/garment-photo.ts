// The garment photo sent to the AI try-on. Product photos on a plain backdrop often show the garment
// small in the middle (Pangaia's men's tee fills a third of its frame), and a white garment is barely
// apart from an off-white backdrop. The AI shrinks the photo to 576x768, so the garment ends up small
// and its outline unclear: on the owner seated at his laptop it rendered his own kameez in pale blue,
// placket and all. Cropped to the garment on white, the same render came back as a T-shirt.
import { alphaBox, borderColour, cutOutFlatLay, looksLikeGarment } from "./mirror/math";

export interface GarmentCrop {
  /** Crop in photo pixels, 3:4, centred on the garment; it may reach past the photo (filled white). */
  x: number;
  y: number;
  width: number;
  height: number;
  /** Garment mask over the photo (255 = garment), the same size as the photo. */
  alpha: Uint8ClampedArray;
}

/** Margin around the garment, as a share of its longer side. */
const MARGIN = 0.08;

/**
 * Where to crop a product photo for the AI: around the garment cut out of a plain backdrop, when the
 * garment fills less than half of the photo. Null when the backdrop isn't plain (a lifestyle photo,
 * where the cut-out can't be trusted) or the garment already fills the photo.
 */
export function planGarmentCrop(rgba: Uint8ClampedArray, width: number, height: number): GarmentCrop | null {
  if (borderColour(rgba, width, height).spread > 6) return null;
  const alpha = cutOutFlatLay(rgba, width, height);
  if (!looksLikeGarment(alpha, width, height)) return null;
  const box = alphaBox(alpha, width, height);
  if (!box) return null;
  const bw = box.x1 - box.x0 + 1;
  const bh = box.y1 - box.y0 + 1;
  if (bw * bh > 0.5 * width * height) return null;
  const m = MARGIN * Math.max(bw, bh);
  let w = bw + 2 * m;
  let h = bh + 2 * m;
  // The AI works at 3:4: widen or heighten to that, around the garment's centre.
  if (w / h > 3 / 4) h = (w * 4) / 3;
  else w = (h * 3) / 4;
  const cx = (box.x0 + box.x1 + 1) / 2;
  const cy = (box.y0 + box.y1 + 1) / 2;
  return { x: Math.round(cx - w / 2), y: Math.round(cy - h / 2), width: Math.round(w), height: Math.round(h), alpha };
}

/** Longest side the photo is cut out at (the crop is then taken from the full photo). */
const WORK_SIDE = 720;

/**
 * The garment photo to send to the AI: cropped to the garment on white (see planGarmentCrop), or the
 * photo as it is. Runs in a page (needs canvas); never fails the render, the original is the fallback.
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
    // The garment alone, then onto white at the crop, at the photo's own resolution.
    for (let i = 0; i < plan.alpha.length; i++) pixels.data[i * 4 + 3] = plan.alpha[i]!;
    ctx.putImageData(pixels, 0, 0);
    const k = 1 / s;
    const out = document.createElement("canvas");
    out.width = Math.round(plan.width * k);
    out.height = Math.round(plan.height * k);
    const octx = out.getContext("2d")!;
    octx.fillStyle = "#fff";
    octx.fillRect(0, 0, out.width, out.height);
    // The mask at work size, smoothed by scaling, cuts the full-size photo.
    const cut = document.createElement("canvas");
    cut.width = img.naturalWidth;
    cut.height = img.naturalHeight;
    const cctx = cut.getContext("2d")!;
    cctx.drawImage(work, 0, 0, cut.width, cut.height);
    cctx.globalCompositeOperation = "source-in";
    cctx.drawImage(img, 0, 0);
    octx.drawImage(cut, -plan.x * k, -plan.y * k);
    return out.toDataURL("image/jpeg", 0.92);
  } catch {
    return dataUrl;
  }
}
