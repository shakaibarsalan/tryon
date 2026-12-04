// Live AI: the mirror keeps sending camera keyframes to our render server and wears each render as
// it comes back (the LiveMirror design: a fresh render every so often, the WebGL mirror warps the
// newest one onto every camera frame in between). The server prepares the garment once per session
// (vton-server/live.py). One keyframe is in flight at a time, so the loop runs as fast as the server
// answers: about 10 s a keyframe on an M1 Pro, a few a second on a GPU with the distilled model.

import type { MirrorSnap } from "./mirror/types";

export interface LiveOptions {
  /** The render server, e.g. http://localhost:7861. */
  base: string;
  /** Bearer token, when the server wants one. */
  token?: string;
  fetch?: typeof fetch;
}

export class LiveError extends Error {
  constructor(
    public readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

/** A render for one keyframe, and how long the server took (ms). */
export interface LiveRender {
  blob: Blob;
  timings: Record<string, number>;
}

/** One session on the render server: a garment, then keyframes. */
export class LiveClient {
  private readonly base: string;
  private readonly fetch: typeof fetch;
  private sessionId: string | null = null;
  steps = 0;

  constructor(private readonly o: LiveOptions) {
    this.base = o.base.replace(/\/+$/, "");
    this.fetch = o.fetch ?? globalThis.fetch.bind(globalThis);
  }

  get open(): boolean {
    return this.sessionId !== null;
  }

  private headers(extra: Record<string, string> = {}): Record<string, string> {
    return this.o.token ? { Authorization: `Bearer ${this.o.token}`, ...extra } : extra;
  }

  private async fail(res: Response): Promise<never> {
    let code = "provider_error";
    let message = `The render server answered ${res.status}`;
    try {
      const body = (await res.json()) as { error?: { code?: string; message?: string } };
      code = body.error?.code ?? code;
      message = body.error?.message ?? message;
    } catch {
      /* not JSON */
    }
    throw new LiveError(code, message);
  }

  /** Opens a session for a garment (a JPEG/PNG data URL). */
  async start(garmentDataUrl: string, category: string, steps?: number): Promise<void> {
    const res = await this.fetch(`${this.base}/v1/live`, {
      method: "POST",
      headers: this.headers({ "Content-Type": "application/json" }),
      body: JSON.stringify({ garment_image: garmentDataUrl, category, ...(steps ? { num_timesteps: steps } : {}) }),
    });
    if (!res.ok) await this.fail(res);
    const body = (await res.json()) as { id: string; steps: number };
    this.sessionId = body.id;
    this.steps = body.steps;
  }

  /** Renders one keyframe. Null when the server is still busy with the previous one. */
  async frame(keyframe: Blob): Promise<LiveRender | null> {
    if (!this.sessionId) throw new LiveError("not_found", "No live session");
    const res = await this.fetch(`${this.base}/v1/live/${this.sessionId}/frame`, {
      method: "POST",
      headers: this.headers({ "Content-Type": keyframe.type || "image/jpeg" }),
      body: keyframe,
    });
    if (res.status === 409 || res.status === 503) return null;
    if (res.status === 404) this.sessionId = null; // expired or the server restarted: start again
    if (!res.ok) await this.fail(res);
    return { blob: await res.blob(), timings: parseTimings(res.headers.get("X-Timings")) };
  }

  /** Ends the session (best effort). */
  async stop(): Promise<void> {
    const id = this.sessionId;
    this.sessionId = null;
    if (!id) return;
    try {
      await this.fetch(`${this.base}/v1/live/${id}`, { method: "DELETE", headers: this.headers() });
    } catch {
      /* the server forgets it after 5 minutes anyway */
    }
  }
}

/** "prep=12;render=340" -> { prep: 12, render: 340 } */
export function parseTimings(header: string | null): Record<string, number> {
  const out: Record<string, number> = {};
  for (const part of (header ?? "").split(";")) {
    const [k, v] = part.split("=");
    const n = Number(v);
    if (k && v !== undefined && Number.isFinite(n)) out[k.trim()] = n;
  }
  return out;
}

/** A keyframe the mirror could take now, and where in the camera frame it came from. */
export interface Keyframe {
  blob: Blob;
  snap: MirrorSnap;
}

export interface LiveStats {
  /** Renders in the last LiveLoop window. */
  rendersPerMinute: number;
  /** Round trip of the newest keyframe, from taking it to wearing its render (ms). */
  lastMs: number;
}

export interface LiveLoopOptions {
  client: Pick<LiveClient, "frame">;
  /** The next usable camera frame, or null when there is none right now (nobody in view, too close…). */
  takeKeyframe: () => Promise<Keyframe | null>;
  /** Puts a render on the mirror (resolves once it is worn). */
  wear: (render: Blob, snap: MirrorSnap, ms: number) => Promise<void>;
  onStats?: (s: LiveStats) => void;
  onError?: (e: unknown) => void;
  /** Pause before trying again when no keyframe was usable or the server was busy (ms). */
  idleMs?: number;
  now?: () => number;
  sleep?: (ms: number) => Promise<void>;
}

/** Sends keyframes one at a time for as long as it runs, and wears each render. */
export class LiveLoop {
  private running = false;
  private done: Promise<void> | null = null;
  private readonly renders: number[] = [];

  constructor(private readonly o: LiveLoopOptions) {}

  get active(): boolean {
    return this.running;
  }

  start(): void {
    if (this.running) return;
    this.running = true;
    this.done = this.run();
  }

  /** Stops after the keyframe in flight (its render is not worn). */
  async stop(): Promise<void> {
    this.running = false;
    await this.done;
  }

  private async run(): Promise<void> {
    const now = this.o.now ?? (() => performance.now());
    const sleep = this.o.sleep ?? ((ms: number) => new Promise<void>((r) => setTimeout(r, ms)));
    const idle = this.o.idleMs ?? 250;
    let failures = 0;
    while (this.running) {
      try {
        const key = await this.o.takeKeyframe();
        if (!this.running) break;
        if (!key) {
          await sleep(idle);
          continue;
        }
        const t0 = now();
        const render = await this.o.client.frame(key.blob);
        if (!this.running) break;
        if (!render) {
          await sleep(idle);
          continue;
        }
        const ms = now() - t0;
        await this.o.wear(render.blob, key.snap, ms);
        failures = 0;
        const t = now();
        this.renders.push(t);
        while (this.renders.length && this.renders[0]! < t - 60_000) this.renders.shift();
        this.o.onStats?.({ rendersPerMinute: this.renders.length, lastMs: Math.round(ms) });
      } catch (e) {
        this.o.onError?.(e);
        // A failing server shouldn't be hammered: back off, up to 8 s.
        failures++;
        await sleep(Math.min(8000, idle * 2 ** failures));
      }
    }
  }
}
