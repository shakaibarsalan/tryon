import { describe, expect, it } from "vitest";
import { planGarmentCrop } from "../src/lib/garment-photo";

/** w x h RGBA image of `bg`, with `paint` giving a pixel's colour (or null for the backdrop), plus noise. */
function image(w: number, h: number, bg: number[], paint: (x: number, y: number) => number[] | null, noise = 0) {
  let seed = 11;
  const rand = () => (seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296;
  const rgba = new Uint8ClampedArray(w * h * 4);
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const c = paint(x, y) ?? bg;
      const n = (rand() - 0.5) * noise;
      rgba.set([c[0]! + n, c[1]! + n, c[2]! + n, 255], (y * w + x) * 4);
    }
  return rgba;
}

/** The crop covers the box x0..x1, y0..y1 (inclusive). */
function covers(c: { x: number; y: number; width: number; height: number }, x0: number, y0: number, x1: number, y1: number) {
  return c.x <= x0 && c.y <= y0 && c.x + c.width > x1 && c.y + c.height > y1;
}

// A T-shirt shape, 80 x 80, in the middle of a 300 x 400 photo.
const tee = (x: number, y: number) => (y >= 160 && y <= 180 && x >= 110 && x <= 190) || (y > 180 && y <= 240 && x >= 130 && x <= 170);

describe("planGarmentCrop", () => {
  it("crops a small flat-lay to 3:4 around it, white on off-white included", () => {
    const rgba = image(300, 400, [236, 231, 227], (x, y) => (tee(x, y) ? [232, 227, 234] : null));
    const c = planGarmentCrop(rgba, 300, 400)!;
    expect(c.width / c.height).toBeCloseTo(3 / 4, 2);
    expect(covers(c, 110, 160, 190, 240)).toBe(true);
    expect(c.width).toBeLessThan(120); // zoomed in: the shirt fills most of the crop's width
    expect(c.alpha[200 * 300 + 150]).toBe(255); // the shirt stays
    expect(c.alpha[10 * 300 + 10]).toBe(0); // the backdrop goes white
  });

  it("keeps all of a model wearing a pale top on a white backdrop", () => {
    // Head, a white tee with fold lines, arms and blue jeans on a white backdrop, with sensor noise,
    // small enough in the photo to be cropped. An earlier version took the jeans for the garment and
    // painted the tee white.
    const W = 1080, H = 1440, dx = 270, dy = 300;
    const inHead = (x: number, y: number) => ((x - 270) / 42) ** 2 + ((y - 95) / 52) ** 2 <= 1;
    const person = (px: number, py: number) => {
      const x = px - dx, y = py - dy;
      if (inHead(x, y)) return [222, 182, 158];
      if (y > 160 && y <= 400 && x >= 195 && x <= 345) return x % 37 < 4 ? [227, 227, 225] : [241, 241, 239];
      if (y > 160 && y <= 250 && ((x >= 160 && x < 195) || (x > 345 && x <= 380))) return [241, 241, 239];
      if (y > 250 && y <= 420 && ((x >= 165 && x < 192) || (x > 348 && x <= 375))) return [222, 182, 158];
      if (y > 400 && y <= 690 && ((x >= 205 && x <= 262) || (x >= 278 && x <= 335))) return [70, 90, 130];
      return null;
    };
    const c = planGarmentCrop(image(W, H, [246, 246, 246], person, 3), W, H)!;
    expect(c).not.toBeNull();
    // The whole tee and sleeves are in the crop, and none of the tee counts as backdrop.
    expect(covers(c, dx + 160, dy + 160, dx + 380, dy + 400)).toBe(true);
    let lost = 0;
    for (let y = dy + 161; y <= dy + 400; y++) for (let x = dx + 196; x <= dx + 344; x++) if (c.alpha[y * W + x]! < 128) lost++;
    expect(lost).toBe(0);
  });

  it("leaves a photo the garment already fills", () => {
    const rgba = image(300, 400, [250, 250, 250], (x, y) => (x > 10 && x < 290 && y > 10 && y < 390 ? [40, 40, 120] : null));
    expect(planGarmentCrop(rgba, 300, 400)).toBeNull();
  });

  it("leaves a photo without a plain backdrop", () => {
    const busy = image(300, 400, [0, 0, 0], (x, y) => (tee(x, y) ? [200, 30, 30] : [(x * 37) % 256, (y * 53) % 256, ((x + y) * 11) % 256]));
    expect(planGarmentCrop(busy, 300, 400)).toBeNull();
  });

  it("doesn't crop to a print alone (a garment the colour of its backdrop)", () => {
    const print = image(300, 400, [250, 250, 250], (x, y) => (x >= 140 && x <= 170 && y >= 180 && y <= 200 ? [20, 20, 20] : null));
    expect(planGarmentCrop(print, 300, 400)).toBeNull();
  });
});
