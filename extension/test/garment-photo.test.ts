import { describe, expect, it } from "vitest";
import { planGarmentCrop } from "../src/lib/garment-photo";

/** w x h RGBA image of `bg`, with `paint` giving a pixel's colour (or null for the backdrop). */
function image(w: number, h: number, bg: number[], paint: (x: number, y: number) => number[] | null) {
  const rgba = new Uint8ClampedArray(w * h * 4);
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) rgba.set([...(paint(x, y) ?? bg), 255], (y * w + x) * 4);
  return rgba;
}

// A T-shirt shape, 80 x 80, in the middle of a 300 x 400 photo.
const tee = (x: number, y: number) => (y >= 160 && y <= 180 && x >= 110 && x <= 190) || (y > 180 && y <= 240 && x >= 130 && x <= 170);

describe("planGarmentCrop", () => {
  it("crops a small garment on a plain backdrop to 3:4 around it", () => {
    const rgba = image(300, 400, [236, 231, 227], (x, y) => (tee(x, y) ? [232, 227, 234] : null)); // white on off-white
    const c = planGarmentCrop(rgba, 300, 400)!;
    expect(c.width / c.height).toBeCloseTo(3 / 4, 2);
    // The garment (x 110-190, y 160-240) is inside with a margin, and fills most of the crop's width.
    expect(c.x).toBeLessThan(110);
    expect(c.x + c.width).toBeGreaterThan(191);
    expect(c.y).toBeLessThan(160);
    expect(c.y + c.height).toBeGreaterThan(241);
    expect(c.width).toBeLessThan(110);
    expect(c.alpha[200 * 300 + 150]).toBe(255);
    expect(c.alpha[10 * 300 + 10]).toBe(0);
  });

  it("leaves a photo the garment already fills", () => {
    const rgba = image(300, 400, [250, 250, 250], (x, y) => (x > 10 && x < 290 && y > 10 && y < 390 ? [40, 40, 120] : null));
    expect(planGarmentCrop(rgba, 300, 400)).toBeNull();
  });

  it("leaves a photo without a plain backdrop", () => {
    const busy = image(300, 400, [0, 0, 0], (x, y) => (tee(x, y) ? [200, 30, 30] : [(x * 37) % 256, (y * 53) % 256, ((x + y) * 11) % 256]));
    expect(planGarmentCrop(busy, 300, 400)).toBeNull();
  });
});
