import { describe, expect, it } from "vitest";
import { faceOval, planSnapshot } from "../src/lib/mirror/framing";
import type { Landmark } from "../src/lib/mirror/lanes";

const W = 1280;
const H = 720;
const portrait = { sx: 370, sy: 0, sw: 540, sh: 720 };

/** A pose from pixel positions in a 1280x720 frame; points not given are not visible. */
function pose(points: Record<number, [number, number]>): Landmark[] {
  return Array.from({ length: 33 }, (_, i) => {
    const p = points[i];
    return p ? { x: p[0] / W, y: p[1] / H, z: 0, visibility: 0.99 } : { x: 0.5, y: 1.4, z: 0, visibility: 0.05 };
  });
}

// Seated close to a MacBook (measured on a real frame): shoulders 592 px apart near the bottom.
const close = pose({ 0: [639, 425], 11: [954, 582], 12: [362, 626] });
// Sitting back in the chair: shoulders 300 px apart in the middle of the picture.
const back = pose({ 0: [640, 250], 11: [790, 350], 12: [490, 352] });

describe("planSnapshot", () => {
  it("asks someone too close to sit back, instead of sending a strip of chest", () => {
    expect(planSnapshot(close, W, H, "tops", portrait)).toEqual({ problem: "Sit back a little, so your chest shows." });
  });

  it("sends a portrait 3:4 crop around the shoulders", () => {
    const far = pose({ 0: [640, 200], 11: [740, 260], 12: [540, 262] }); // 200 px apart
    expect(planSnapshot(far, W, H, "tops", portrait)).toEqual({ crop: { sx: 370, sy: 0, sw: 540, sh: 720 } });
    // 300 px apart: still 3:4 (the elbows may fall outside; the mirror's own 3:4 view leaves them out too).
    expect(planSnapshot(back, W, H, "tops", portrait)).toEqual({ crop: { sx: 370, sy: 0, sw: 540, sh: 720 } });
    // Off centre, the crop follows the shoulders, not the middle of the frame.
    const left = pose({ 0: [400, 250], 11: [550, 350], 12: [250, 352] });
    expect(planSnapshot(left, W, H, "tops", portrait)).toEqual({ crop: { sx: 130, sy: 0, sw: 540, sh: 720 } });
  });

  it("widens the crop to keep broad shoulders in it", () => {
    const near = pose({ 0: [640, 220], 11: [880, 330], 12: [400, 330] }); // 480 px apart
    const plan = planSnapshot(near, W, H, "tops", portrait);
    expect(plan).toEqual({ crop: { sx: 304, sy: 0, sw: 672, sh: 720 } }); // 1.4 shoulder widths
    // Off to one side, the crop stays inside the frame.
    const side = pose({ 0: [1100, 220], 11: [1250, 330], 12: [950, 330] });
    const s = planSnapshot(side, W, H, "tops", portrait) as { crop: { sx: number; sw: number } };
    expect(s.crop.sx + s.crop.sw).toBe(W);
  });

  it("waits for hands down and a face to the camera", () => {
    const chin = pose({ 0: [640, 250], 11: [790, 350], 12: [490, 352], 16: [600, 300] });
    expect(planSnapshot(chin, W, H, "tops", portrait)).toEqual({ problem: "Lower your hands, away from your face and chest." });
    const turned = pose({ 0: [520, 250], 11: [640, 350], 12: [560, 352] });
    expect(planSnapshot(turned, W, H, "tops", portrait)).toEqual({ problem: "Face the camera straight on." });
    expect(planSnapshot(pose({ 0: [640, 250], 11: [790, 350] }), W, H, "tops", portrait)).toEqual({ problem: "Face the camera, with both shoulders in view." });
    expect(planSnapshot([], W, H, "tops", portrait)).toEqual({ problem: "Face the camera, so it can see you." });
  });

  it("leaves bottoms to the mirror's own crop", () => {
    expect(planSnapshot(close, W, H, "bottoms", portrait)).toEqual({ crop: portrait });
  });
});

describe("faceOval", () => {
  const px = (p: Landmark) => ({ x: p.x * W, y: p.y * H });
  it("covers the mouth, chin and beard, about the jaw's width", () => {
    // Eyes at y 330, mouth at y 470 (140 px lower), ears 330 px apart.
    const face = faceOval(pose({ 2: [575, 330], 5: [705, 330], 7: [470, 360], 8: [800, 360], 9: [600, 470], 10: [680, 470] }), px)!;
    expect(face.x).toBeCloseTo(640);
    expect(face.y).toBeCloseTo(470);
    expect(face.ry).toBeCloseTo(154); // reaches 154 px below the mouth: past the chin
    expect(face.rx).toBeCloseTo(138.6);
  });

  it("needs the eyes and the mouth", () => {
    expect(faceOval(pose({ 2: [570, 330], 5: [700, 330] }), px)).toBeNull();
    expect(faceOval(null, px)).toBeNull();
  });
});
