import { describe, expect, it } from "vitest";
import { LiveClient, LiveError, LiveLoop, parseTimings, type Keyframe } from "../src/lib/live";
import type { MirrorSnap } from "../src/lib/mirror/types";

const snap: MirrorSnap = { crop: { sx: 0, sy: 0, sw: 540, sh: 720 }, centre: { x: 270, y: 400 } };

/** A fake render server: records requests, answers from a list of responders. */
function fakeServer(answers: ((req: Request) => Response)[]) {
  const seen: { method: string; url: string; auth: string | null; type: string | null }[] = [];
  const fetchFn = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = new Request(input, init);
    seen.push({ method: req.method, url: req.url, auth: req.headers.get("Authorization"), type: req.headers.get("Content-Type") });
    const next = answers.shift();
    if (!next) throw new Error("no answer left");
    return next(req);
  }) as typeof fetch;
  return { fetchFn, seen };
}

const json = (status: number, body: unknown) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const jpeg = (timings = "prep=10;render=300") => new Response(new Blob([new Uint8Array([0xff, 0xd8, 0xff])], { type: "image/jpeg" }), { status: 200, headers: { "X-Timings": timings } });

describe("LiveClient", () => {
  it("opens a session, renders keyframes and closes", async () => {
    const id = "a".repeat(32);
    const { fetchFn, seen } = fakeServer([() => json(201, { id, steps: 2 }), () => jpeg(), () => json(200, { closed: true })]);
    const c = new LiveClient({ base: "http://localhost:7861/", token: "t0k", fetch: fetchFn });
    await c.start("data:image/png;base64,AAAA", "tops", 2);
    expect(c.open).toBe(true);
    expect(c.steps).toBe(2);
    const r = await c.frame(new Blob([new Uint8Array([1])], { type: "image/jpeg" }));
    expect(r?.timings).toEqual({ prep: 10, render: 300 });
    expect(r?.blob.size).toBe(3);
    await c.stop();
    expect(c.open).toBe(false);
    expect(seen.map((s) => `${s.method} ${s.url}`)).toEqual([
      "POST http://localhost:7861/v1/live",
      `POST http://localhost:7861/v1/live/${id}/frame`,
      `DELETE http://localhost:7861/v1/live/${id}`,
    ]);
    expect(seen.every((s) => s.auth === "Bearer t0k")).toBe(true);
    expect(seen[1]!.type).toBe("image/jpeg");
  });

  it("treats busy as no render, and a lost session as closed", async () => {
    const { fetchFn } = fakeServer([
      () => json(201, { id: "b".repeat(32), steps: 1 }),
      () => json(409, { error: { code: "busy", message: "Still rendering" } }),
      () => json(404, { error: { code: "not_found", message: "Live session not found" } }),
    ]);
    const c = new LiveClient({ base: "http://x", fetch: fetchFn });
    await c.start("data:image/png;base64,AAAA", "tops");
    expect(await c.frame(new Blob([]))).toBeNull();
    await expect(c.frame(new Blob([]))).rejects.toMatchObject({ code: "not_found" });
    expect(c.open).toBe(false);
  });

  it("reports the server's error", async () => {
    const { fetchFn } = fakeServer([() => json(429, { error: { code: "rate_limited", message: "Too many live sessions" } })]);
    const c = new LiveClient({ base: "http://x", fetch: fetchFn });
    const err = await c.start("data:image/png;base64,AAAA", "tops").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(LiveError);
    expect((err as LiveError).code).toBe("rate_limited");
  });

  it("reads server timings", () => {
    expect(parseTimings("prep=589;render=9223")).toEqual({ prep: 589, render: 9223 });
    expect(parseTimings(null)).toEqual({});
    expect(parseTimings("junk;render=x")).toEqual({});
  });
});

describe("LiveLoop", () => {
  it("sends one keyframe at a time and wears each render", async () => {
    let t = 0;
    const worn: number[] = [];
    let frames = 0;
    const keyframes: (Keyframe | null)[] = [null, { blob: new Blob([]), snap }, { blob: new Blob([]), snap }];
    let loop!: LiveLoop;
    const stats: number[] = [];
    loop = new LiveLoop({
      client: {
        frame: async () => {
          frames++;
          t += 500; // each render takes 0.5 s
          return frames === 2 ? null : { blob: new Blob([]), timings: {} }; // the second time the server is busy
        },
      },
      takeKeyframe: async () => (keyframes.length ? keyframes.shift()! : { blob: new Blob([]), snap }),
      wear: async (_b, _s, ms) => {
        worn.push(ms);
        if (worn.length === 2) void loop.stop();
      },
      onStats: (s) => stats.push(s.rendersPerMinute),
      now: () => t,
      sleep: async () => {},
    });
    loop.start();
    expect(loop.active).toBe(true);
    await new Promise((r) => setTimeout(r, 20));
    await loop.stop();
    expect(worn).toEqual([500, 500]);
    expect(frames).toBe(3); // one busy answer in between
    expect(stats).toEqual([1, 2]);
    expect(loop.active).toBe(false);
  });

  it("backs off when the server fails, then recovers", async () => {
    const waits: number[] = [];
    let calls = 0;
    let loop!: LiveLoop;
    const errors: unknown[] = [];
    loop = new LiveLoop({
      client: {
        frame: async () => {
          calls++;
          if (calls <= 2) throw new Error("down");
          return { blob: new Blob([]), timings: {} };
        },
      },
      takeKeyframe: async () => ({ blob: new Blob([]), snap }),
      wear: async () => void loop.stop(),
      onError: (e) => errors.push(e),
      idleMs: 100,
      sleep: async (ms) => void waits.push(ms),
    });
    loop.start();
    await new Promise((r) => setTimeout(r, 20));
    await loop.stop();
    expect(errors).toHaveLength(2);
    expect(waits).toEqual([200, 400]);
    expect(calls).toBe(3);
  });
});
