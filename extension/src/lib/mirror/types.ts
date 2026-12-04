// Contract between the fitting-room UI and the live mirror engine (mirror-engine.js, loaded on demand
// so the panel stays light until someone opens the camera).
import type { MirrorCategory } from "./math";

export interface MirrorGarment {
  /** Product image as a data URL (the panel already holds it as a JPEG). */
  dataUrl: string;
  category: MirrorCategory;
  /** A long top (kurta, tunic): keep its full length instead of stopping near the hips. */
  long?: boolean;
  /**
   * The photo is an AI render of this person wearing the garment (made from a mirror frame), not the
   * product photo: it already fits their body, light and pose, so it is drawn as it is, not widened.
   */
  fitted?: boolean;
  /**
   * Draw the product photo itself on the body. Off by default: on a real person a warped product
   * photo looks flat and pasted on (tested on the owner standing and seated), so the mirror shows the
   * camera alone until an AI render of the person (`fitted`) is ready. #mirror-preview turns it on.
   */
  preview?: boolean;
  /** What the status says while the garment waits for its AI render (not drawn yet). */
  waitHint?: string;
  /** With `fitted`: the snapshot the render was made from, which it lines up with. */
  snap?: MirrorSnap;
  /** Live AI: blend in over the garment on now instead of replacing it at once. */
  fadeIn?: boolean;
}

/** Where a snapshot's photo came from in the camera frame (video px), and the torso's centre then. */
export interface MirrorSnap {
  crop: { sx: number; sy: number; sw: number; sh: number };
  centre: { x: number; y: number } | null;
  /** The shoulders then (video px), to tell how far the body has moved from that pose. */
  shoulders?: { l: { x: number; y: number }; r: { x: number; y: number } };
}

export interface PreparedGarmentInfo {
  /** "on-model" when a person was found in the product photo, "flat-lay" otherwise. */
  kind: "on-model" | "flat-lay";
  width: number;
  height: number;
}

export type MirrorState = "loading" | "looking" | "tracking" | "error";

export interface MirrorStatus {
  state: MirrorState;
  message: string;
  /** Camera frames drawn in the last second. */
  fps?: number;
  /** Body-tracking answers in the last second (lower than fps when the device can't track every frame). */
  bodyFps?: number;
  /** 0 = full quality; higher = cheaper steps for slow devices (see lib/mirror/quality.ts). */
  quality?: number;
}

export interface MirrorSession {
  /** Cuts the garment out of its photo and starts drawing it on the body. null clears it. */
  setGarment(g: MirrorGarment | null): Promise<PreparedGarmentInfo | null>;
  /**
   * A camera frame for an AI photo, without the garment: waits up to 4 s for one the AI can dress (see
   * lib/mirror/framing.ts) and crops it around the shoulders. Rejects with what to change otherwise.
   */
  snapshot(category?: MirrorCategory): Promise<{ dataUrl: string; width: number; height: number; snap: MirrorSnap }>;
  /** Live AI: a usable camera frame right now (same checks and crop as snapshot), or null. */
  keyframe(category?: MirrorCategory): Promise<{ blob: Blob; snap: MirrorSnap } | null>;
  onStatus(cb: (s: MirrorStatus) => void): void;
  /** While an AI render runs on this computer: body tracking only, so the GPU is free for the render. */
  setLight(on: boolean): void;
  stop(): void;
}

export interface MirrorStartOptions {
  canvas: HTMLCanvasElement;
  stream: MediaStream;
  /** URL of the folder with the MediaPipe WASM files and models (no trailing slash). */
  assetBase: string;
  /** Draw like a mirror (default true). */
  mirrored?: boolean;
}

export interface MirrorEngine {
  start(o: MirrorStartOptions): Promise<MirrorSession>;
}

export const ENGINE_GLOBAL = "TryOnMirrorEngine";
