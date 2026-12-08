// Whether a camera frame is worth sending to the AI try-on, and which part of it to send. The live
// mirror shows a narrow portrait crop; sitting close to a laptop, that crop cuts off the shoulders,
// and a photo taken while a hand is at the chin or the head is turned gives the AI no shirt to
// replace. Tested on the owner seated at his MacBook: the portrait crop held his face and the top of
// his chest only, and the render came back without the garment.
import type { CropPlan } from "../image-math";
import type { Landmark } from "./lanes";
import type { MirrorCategory } from "./math";

const NOSE = 0;
const L_SHOULDER = 11;
const R_SHOULDER = 12;
const L_WRIST = 15;
const R_WRIST = 16;
const VISIBLE = 0.5;

/** Chest below the shoulder line, in shoulder widths, that a top needs in the picture. */
export const MIN_CHEST = 0.6;

/**
 * Least crop width, in shoulder widths: the shoulders and upper arms. The crop is otherwise portrait
 * 3:4, the AI's own shape. A wider crop (2.4 shoulder widths, to keep bent elbows in) reaches the AI
 * letterboxed with the person small in it: tested on the owner seated at his MacBook (6 seeds, a shirt
 * and a kurti), the 3:4 crop scored 0.59 for garment fidelity against 0.47 and drew a collared,
 * buttoned shirt on every seed.
 * The mirror shows a centred 3:4 crop anyway, so the elbows it leaves out are mostly out of view.
 */
export const MIN_WIDTH = 1.4;

export type SnapshotPlan = { crop: CropPlan } | { problem: string };

/** Pixel position of a landmark that is in the frame and visible, else undefined. */
function at(lm: Landmark[], i: number, w: number, h: number): { x: number; y: number } | undefined {
  const p = lm[i];
  if (!p || (p.visibility ?? 1) < VISIBLE || p.x < 0 || p.x > 1 || p.y < 0 || p.y > 1) return undefined;
  return { x: p.x * w, y: p.y * h };
}

/**
 * Checks the newest pose (normalised landmarks of the whole camera frame) and plans the crop to send:
 * the full height, centred on the shoulders, portrait 3:4 unless the shoulders need more (MIN_WIDTH). Bottoms and dresses keep the mirror's own crop rules (no check here).
 */
export function planSnapshot(lm: Landmark[] | null | undefined, width: number, height: number, category: MirrorCategory, fallback: CropPlan): SnapshotPlan {
  if (category === "bottoms") return { crop: fallback };
  if (!lm?.length) return { problem: "Face the camera, so it can see you." };
  const ls = at(lm, L_SHOULDER, width, height);
  const rs = at(lm, R_SHOULDER, width, height);
  if (!ls || !rs) return { problem: "Face the camera, with both shoulders in view." };
  const sw = Math.hypot(ls.x - rs.x, ls.y - rs.y);
  const mid = { x: (ls.x + rs.x) / 2, y: (ls.y + rs.y) / 2 };
  const nose = at(lm, NOSE, width, height);
  if (sw < 1 || (nose && (nose.x < Math.min(ls.x, rs.x) || nose.x > Math.max(ls.x, rs.x)))) return { problem: "Face the camera straight on." };
  for (const i of [L_WRIST, R_WRIST]) {
    const wrist = at(lm, i, width, height);
    if (wrist && wrist.y < mid.y) return { problem: "Lower your hands, away from your face and chest." };
  }
  if (height - mid.y < MIN_CHEST * sw) return { problem: "Sit back a little, so your chest shows." };
  const sw0 = Math.min(width, Math.max(Math.round((height * 3) / 4), Math.round(sw * MIN_WIDTH)));
  const sx = Math.round(Math.min(Math.max(mid.x - sw0 / 2, 0), width - sw0));
  return { crop: { sx, sy: 0, sw: sw0, sh: height } };
}

const L_EYE = 2;
const R_EYE = 5;
const L_EAR = 7;
const R_EAR = 8;
const MOUTH_L = 9;
const MOUTH_R = 10;

/**
 * An oval over the mouth, chin and beard, from the pose's face points mapped by `map` (to canvas
 * pixels): centred on the mouth, reaching 1.1 eye-to-mouth heights down (past the chin) and about
 * the jaw's width across. Null when the eyes or mouth aren't seen.
 */
export function faceOval(lm: Landmark[] | null | undefined, map: (p: Landmark) => { x: number; y: number }): { x: number; y: number; rx: number; ry: number } | null {
  if (!lm?.length) return null;
  const seen = (i: number) => (lm[i] && (lm[i]!.visibility ?? 1) >= VISIBLE ? map(lm[i]!) : undefined);
  const le = seen(L_EYE), re = seen(R_EYE), ml = seen(MOUTH_L), mr = seen(MOUTH_R);
  if (!le || !re || !ml || !mr) return null;
  const eyes = { x: (le.x + re.x) / 2, y: (le.y + re.y) / 2 };
  const mouth = { x: (ml.x + mr.x) / 2, y: (ml.y + mr.y) / 2 };
  const em = Math.hypot(mouth.x - eyes.x, mouth.y - eyes.y);
  const la = seen(L_EAR), ra = seen(R_EAR);
  const across = la && ra ? Math.hypot(la.x - ra.x, la.y - ra.y) * 0.42 : Math.hypot(le.x - re.x, le.y - re.y) * 0.95;
  if (em < 1 || across < 1) return null;
  return { x: mouth.x, y: mouth.y, rx: across, ry: em * 1.1 };
}
