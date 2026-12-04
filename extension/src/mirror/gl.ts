// WebGL2 renderer for the live mirror. Three passes a frame:
//   1. background plate: a slowly built picture of the room, from pixels the segmenter calls
//      background; used to fill in where loose old clothes stuck out past the body;
//   2. garment: the skinned garment mesh into its own layer (colour + how much each pixel is torso);
//   3. composite to the canvas: the camera frame with the person's own clothes taken off (skin on
//      the body and limbs, background outside them) wherever the new garment doesn't cover, then
//      the garment with the camera's light and fold shading, and hands kept in front of the body.
// All coordinates are camera-crop pixels, unmirrored; the composite mirrors at the end.
import type { Pt } from "../lib/mirror/math";

const FULLSCREEN_VS = `#version 300 es
in vec2 aPos;
out vec2 vUv;
void main() { vUv = vec2(aPos.x * 0.5 + 0.5, 0.5 - aPos.y * 0.5); gl_Position = vec4(aPos, 0.0, 1.0); }`;

const PLATE_FS = `#version 300 es
precision mediump float;
in vec2 vUv;
uniform sampler2D uVideo, uMask, uPrev;
uniform vec4 uCrop;
uniform bool uInit, uHasMask;
uniform vec2 uMaskShift; // the body's move since the mask's camera frame (video uv)
uniform vec3 uFill;
out vec4 o;
void main() {
  vec2 vuv = uCrop.xy + vUv * uCrop.zw;
  vec3 cam = texture(uVideo, vuv).rgb;
  float cat = uHasMask ? floor(texture(uMask, vuv - uMaskShift).r * 255.0 + 0.5) : 9.0;
  vec3 prev = uInit ? uFill : texture(uPrev, vec2(vUv.x, 1.0 - vUv.y)).rgb;
  // Only where this pixel and its neighbours are all background: the mask lags a moving person by
  // a frame, and taking their edges into the plate leaves smears.
  vec2 d = vec2(0.02, 0.015) * uCrop.zw;
  bool bg = cat < 0.5;
  for (int i = 0; i < 4 && bg; i++) {
    vec2 off = i == 0 ? vec2(d.x, 0.0) : i == 1 ? vec2(-d.x, 0.0) : i == 2 ? vec2(0.0, d.y) : vec2(0.0, -d.y);
    bg = floor(texture(uMask, vuv - uMaskShift + off).r * 255.0 + 0.5) < 0.5;
  }
  o = vec4(bg ? mix(prev, cam, 0.12) : prev, 1.0);
}`;

const MESH_VS = `#version 300 es
in vec2 aPos;
in vec2 aUv;
in float aTorso;
uniform vec2 uSize;
out vec2 vUv;
out float vTorso;
void main() {
  vUv = aUv;
  vTorso = aTorso;
  gl_Position = vec4(aPos.x / uSize.x * 2.0 - 1.0, 1.0 - aPos.y / uSize.y * 2.0, 0.0, 1.0);
}`;

const MESH_FS = `#version 300 es
precision mediump float;
in vec2 vUv;
in float vTorso;
uniform sampler2D uGarment;
layout(location = 0) out vec4 oColor;
layout(location = 1) out vec4 oAux;
void main() {
  vec4 c = texture(uGarment, vUv);
  oColor = vec4(c.rgb * c.a, c.a);
  oAux = vec4(vTorso * c.a, 0.0, 0.0, c.a);
}`;

const COMPOSITE_FS = `#version 300 es
precision highp float;
in vec2 vUv;
uniform sampler2D uVideo, uMask, uPlate, uLayer, uAux, uClothes, uRender, uPrevLayer;
uniform float uFade; // 1 = the current garment only; below 1, the previous one still shows (cross-fade)
uniform vec4 uCrop;
uniform bool uHasRender;
uniform vec4 uRenderCrop; // where the AI render's photo was taken from (video uv: x, y, w, h)
uniform vec2 uRenderShift; // how far the body has moved since (video uv)
uniform float uGarmentOpacity; // an AI render fades out when the body is far from its pose
uniform vec2 uSize;
uniform bool uMirror, uTakeOff, uGarmentOn, uHasMask, uHasTorso;
uniform vec2 uMaskShift;
uniform vec4 uLimb[12];
uniform float uLimbR[12];
uniform int uLimbN;
uniform vec4 uArm[2];
uniform float uArmR[2];
uniform int uArmN;
uniform vec2 uTorso[4];
uniform vec2 uCore[4];
uniform bool uHasCore;
uniform vec4 uFace;
uniform bool uHasFace;
uniform vec3 uSkin;
uniform float uSceneLum;
uniform vec2 uCenter;
uniform bool uDebug;
uniform float uFold;
uniform float uGrain; // the camera's noise, laid on an AI render (sigma, 0..1)
uniform float uFrame;
uniform vec3 uOld;
uniform bool uHasOld;
out vec4 o;

float lum(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }
float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
float segDist(vec2 p, vec2 a, vec2 b) {
  vec2 pa = p - a, ba = b - a;
  float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-4), 0.0, 1.0);
  return length(pa - ba * h);
}
bool inTorso(vec2 p) {
  if (!uHasTorso) return false;
  float s = 0.0;
  for (int i = 0; i < 4; i++) {
    vec2 a = uTorso[i], b = uTorso[(i + 1) % 4];
    float c = (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x);
    if (s == 0.0) s = sign(c);
    else if (sign(c) != s && c != 0.0) return false;
  }
  return true;
}
bool inLimb(vec2 p) {
  for (int i = 0; i < 12; i++) { if (i >= uLimbN) break; if (segDist(p, uLimb[i].xy, uLimb[i].zw) < uLimbR[i]) return true; }
  return false;
}
// The mask is a few frames old: look where this pixel's body was when the mask was made.
float catAt(vec2 vuv) { return floor(texture(uMask, vuv - uMaskShift).r * 255.0 + 0.5); }
// How surely old clothing is here or within a few pixels, 0..1. uClothes holds 1 where the segmenter
// says clothes (red) and where it sees the person at all (green), with mipmaps. A blurred level grows
// the clothes edge a little (the mask is coarse, and an exact edge leaves a fringe of the old shirt)
// and softens it; the person's own outline stops that growth, so nothing smears onto the room. An
// on/off test at fixed offsets drew stepped outlines along the shoulders.
float clothesCover(vec2 vuv) {
  vec2 q = vuv - uMaskShift;
  float near = texture(uClothes, q).r;
  float wide = textureLod(uClothes, q, 3.0).r;
  float person = textureLod(uClothes, q, 1.0).g;
  return max(smoothstep(0.25, 0.75, near), smoothstep(0.05, 0.3, wide)) * smoothstep(0.2, 0.6, person);
}
float side(vec2 a, vec2 b, vec2 p) { return (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x); }
// Signed distance (px) to the torso between its joints (uCore): negative inside.
float coreDist(vec2 p) {
  if (!uHasCore) return 1e9;
  float e = 1e9;
  float lo = 1e9;
  float hi = -1e9;
  for (int i = 0; i < 4; i++) {
    vec2 a = uCore[i], b = uCore[(i + 1) % 4];
    e = min(e, segDist(p, a, b));
    float s = side(a, b, p);
    lo = min(lo, s);
    hi = max(hi, s);
  }
  return lo >= 0.0 || hi <= 0.0 ? -e : e;
}
// How surely this pixel is the face (mouth, chin, beard), 0..1: an oval from the pose's face points,
// and near it whatever the segmenter calls face or hair (uClothes alpha). A collar never covers it,
// however close to the camera someone sits.
float faceIn(vec2 vuv, vec2 p) {
  if (!uHasFace) return 0.0;
  float r = length((p - uFace.xy) / uFace.zw);
  float oval = 1.0 - smoothstep(0.8, 1.0, r);
  if (!uHasMask) return oval;
  // Never the old clothes: with the head turned, the oval slid down onto the neck and showed the dark
  // collar of the old shirt through the new one.
  vec4 m = texture(uClothes, vuv - uMaskShift);
  float seen = smoothstep(0.3, 0.7, m.a) * (1.0 - smoothstep(1.3, 1.7, r));
  return max(oval * (1.0 - smoothstep(0.3, 0.7, m.r)), seen);
}
// How surely this pixel is a hand or forearm in front of the torso, 0..1: bare skin (uClothes blue)
// inside a forearm capsule, inside the torso between its joints. Arms hanging at the sides are
// outside that, so a wide garment drawn over them keeps its sleeves and sides.
float handInFront(vec2 vuv, vec2 p) {
  float inCore = 1.0 - smoothstep(-6.0, 2.0, coreDist(p));
  vec4 m = texture(uClothes, vuv - uMaskShift);
  float skin = smoothstep(0.3, 0.7, m.b);
  float person = smoothstep(0.3, 0.7, m.g);
  float front = 0.0;
  for (int i = 0; i < 2; i++) {
    if (i >= uArmN) break;
    float arm = 1.0 - smoothstep(uArmR[i] - 4.0, uArmR[i] + 2.0, segDist(p, uArm[i].xy, uArm[i].zw));
    // A forearm raised towards the face (hand to the chin) is in front of the body all along, sleeve
    // and all: drawn behind the new garment it vanished, leaving skin-coloured scraps on the chest.
    vec2 d = uArm[i].zw - uArm[i].xy;
    float raised = smoothstep(0.2, 0.5, -d.y / max(1.0, length(d)));
    front = max(front, arm * max(inCore * skin, raised * person));
  }
  return front;
}
// Signed distance (px) to the body parts this garment replaces (uTorso and uLimb): negative inside.
float bodyDist(vec2 p) {
  float d = 1e9;
  if (uHasTorso) {
    float e = 1e9;
    for (int i = 0; i < 4; i++) e = min(e, segDist(p, uTorso[i], uTorso[(i + 1) % 4]));
    d = inTorso(p) ? -e : e;
  }
  for (int i = 0; i < 12; i++) { if (i >= uLimbN) break; d = min(d, segDist(p, uLimb[i].xy, uLimb[i].zw) - uLimbR[i]); }
  return d;
}
// Old clothes sticking out a little past the new garment: carry the garment over them by looking
// towards the middle of the body for its nearest edge. The colour comes from a blurred copy of the
// garment layer: mirrored or smeared fabric streaked, and neighbouring pixels that found the edge
// at different steps made speckled seams. dist is how far the edge was (px), or 1e9.
vec4 garmentEdge(vec2 uv, out float dist) {
  dist = 1e9;
  vec2 c = uCenter / uSize;
  vec2 dir = c - uv;
  if (length(dir * uSize) < 1.0) return vec4(0.0);
  dir = dir / length(dir);
  float stepUv = 0.006;
  float stepPx = length(dir * uSize) * stepUv;
  for (int i = 1; i <= 18; i++) {
    vec2 q = uv + dir * float(i) * stepUv;
    if (textureLod(uLayer, vec2(q.x, 1.0 - q.y), 1.0).a > 0.5) {
      dist = float(i) * stepPx;
      vec2 r = q + dir * 2.0 * stepUv; // a little inside, past the soft edge
      vec4 b = textureLod(uLayer, vec2(r.x, 1.0 - r.y), 3.0);
      return b.a > 0.05 ? vec4(b.rgb / b.a, 1.0) : vec4(0.0);
    }
  }
  return vec4(0.0);
}
void main() {
  vec2 uv = vec2(uMirror ? 1.0 - vUv.x : vUv.x, vUv.y);
  vec2 vuv = uCrop.xy + uv * uCrop.zw;
  vec2 fuv = vec2(uv.x, 1.0 - uv.y);
  vec3 cam = texture(uVideo, vuv).rgb;
  vec3 blur = textureLod(uVideo, vuv, 4.5).rgb;
  float cat = uHasMask ? catAt(vuv) : 0.0;
  vec2 p = uv * uSize;
  vec4 g = uGarmentOn ? texture(uLayer, fuv) : vec4(0.0);
  // A new AI keyframe blends in over a few frames instead of popping (premultiplied colours mix).
  if (uFade < 1.0) g = mix(texture(uPrevLayer, fuv), g, uFade);
  float torsoW = uGarmentOn ? texture(uAux, fuv).r : 0.0;
  float l = lum(cam);
  float lb = max(lum(blur), 0.03);
  vec3 color = cam;
  // Take the old clothes off where the new garment doesn't cover them: skin on the body parts this
  // garment replaces, the room behind loose fabric beside them. Every test here is a soft weight, so
  // the edges of what comes off are feathered rather than stepped or speckled.
  float take = 0.0;
  float behind = 0.0;
  if (uTakeOff && uGarmentOn && uHasMask) {
    // Only the clothes this garment replaces: jeans and a shirt are both "clothes" to the segmenter,
    // so the colour of the old garment (sampled mid-chest, or mid-thigh for bottoms) tells them apart.
    // A slightly blurred camera, so sensor noise doesn't flip single pixels.
    vec3 camSoft = textureLod(uVideo, vuv, 1.0).rgb;
    float same = uHasOld ? max(1.0 - smoothstep(0.24, 0.36, distance(camSoft, uOld)), 1.0 - smoothstep(0.16, 0.28, distance(blur, uOld))) : 1.0;
    // No discount for the garment's own soft edge: what comes off is drawn under the garment, so it
    // only shows where the garment lets it. Weakening it there too let the old shirt show through
    // both, as a thin light line along the collar and shoulders.
    float w = same;
    if (g.a < 0.98 && w > 0.0) {
      float onBody = 1.0 - smoothstep(-5.0, 5.0, bodyDist(p));
      float cover = clothesCover(vuv);
      take = w * onBody * cover;
      if (uHasTorso && onBody < 1.0) {
        float dt = 1e9;
        for (int i = 0; i < 4; i++) dt = min(dt, segDist(p, uTorso[i], uTorso[(i + 1) % 4]));
        behind = w * (1.0 - onBody) * cover * (1.0 - smoothstep(0.05, 0.065, dt / uSize.x));
      }
      if (uHasRender && cover > 0.05) {
        // Wearing an AI render, none of the old clothes belong next to the new garment: a sleeve cap
        // of the old shirt sticking out past the arm's shape came through as a thin sliver.
        float edgeDist;
        vec4 near = garmentEdge(uv, edgeDist);
        if (near.a > 0.0) behind = max(behind, w * cover * (1.0 - smoothstep(25.0, 45.0, edgeDist)));
      }
    }
  }
  take *= uGarmentOpacity;
  behind *= uGarmentOpacity;
  if (uHasRender && take + behind > 0.0) {
    // With an AI render of this person, what belongs where old clothes stick out from under the new
    // garment is in the render, at the same place in the camera frame: their arm where a long sleeve
    // was, the room where loose fabric was. Better than painted skin or a guessed background.
    vec2 ruv = (vuv - uRenderShift - uRenderCrop.xy) / uRenderCrop.zw;
    if (all(greaterThanEqual(ruv, vec2(0.0))) && all(lessThanEqual(ruv, vec2(1.0)))) {
      color = mix(color, texture(uRender, ruv).rgb, max(take, behind));
      take = 0.0;
      behind = 0.0;
    }
  }
  if (take > 0.0) {
    // Near the new garment's edge (a small mismatch in width or length) the garment carries on; with
    // a bigger gap, skin, from the coarse light only: fine texture of the old fabric would show through.
    float dist;
    vec4 edge = garmentEdge(uv, dist);
    float e = edge.a > 0.0 ? 1.0 - smoothstep(35.0, 60.0, dist) : 0.0;
    vec3 coarse = textureLod(uVideo, vuv, 6.5).rgb;
    color = mix(color, uSkin * clamp(lum(coarse) / uSceneLum, 0.75, 1.15), take * (1.0 - e));
    g += vec4(edge.rgb, 1.0) * (take * e) * (1.0 - g.a);
  }
  if (behind > 0.0) color = mix(color, texture(uPlate, fuv).rgb, behind);
  if (g.a > 0.002) {
    vec3 gc = g.rgb / g.a;
    // Only the camera's local folds go on the new fabric (luminance against its blurred
    // surroundings). Absolute brightness would carry over the colour of the clothes underneath.
    float fold = clamp(l / lb, 0.85, 1.15);
    gc *= mix(1.0, fold, uFold);
    // An AI render is clean and still while the camera picture around it grains and flickers: the
    // same grain, new every frame, makes it part of the picture instead of a print laid over it.
    if (uGrain > 0.0) gc += (hash(floor(p) + vec2(uFrame * 7.13, uFrame * 3.71)) + hash(floor(p) * 1.37 + uFrame) - 1.0) * uGrain * 2.45;
    float a = g.a;
    // A hand or forearm in front of the body stays in front of the garment's body (not its sleeves).
    if (uHasMask) a *= 1.0 - handInFront(vuv, p) * smoothstep(0.2, 0.4, torsoW / max(g.a, 1e-3));
    a *= 1.0 - faceIn(vuv, p);
    a *= uGarmentOpacity;
    color = mix(color, gc, a);
  }
  if (uDebug) {
    vec3 cats[6] = vec3[6](vec3(0.1), vec3(0.6, 0.3, 0.1), vec3(1.0, 0.75, 0.6), vec3(1.0, 0.5, 0.4), vec3(0.2, 0.4, 1.0), vec3(0.2, 0.9, 0.3));
    color = mix(cam, cats[int(clamp(cat, 0.0, 5.0))], 0.65);
    if (inTorso(p)) color = mix(color, vec3(1.0, 0.0, 1.0), 0.25);
    if (inLimb(p)) color = mix(color, vec3(1.0, 1.0, 0.0), 0.25);
  }
  o = vec4(color, 1.0);
}`;

function compile(gl: WebGL2RenderingContext, vs: string, fs: string): WebGLProgram {
  const program = gl.createProgram()!;
  for (const [type, src] of [
    [gl.VERTEX_SHADER, vs],
    [gl.FRAGMENT_SHADER, fs],
  ] as const) {
    const s = gl.createShader(type)!;
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(`shader: ${gl.getShaderInfoLog(s)}`);
    gl.attachShader(program, s);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(`program: ${gl.getProgramInfoLog(program)}`);
  return program;
}

function texture(gl: WebGL2RenderingContext, filter: number = gl.LINEAR): WebGLTexture {
  const t = gl.createTexture()!;
  gl.bindTexture(gl.TEXTURE_2D, t);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter === gl.NEAREST ? gl.NEAREST : gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  return t;
}

interface GarmentSlot {
  tex: WebGLTexture;
  vao: WebGLVertexArrayObject | null;
  pos: WebGLBuffer | null;
  buffers: WebGLBuffer[];
  count: number;
}

const emptySlot = (tex: WebGLTexture): GarmentSlot => ({ tex, vao: null, pos: null, buffers: [], count: 0 });

export interface Capsule {
  a: Pt;
  b: Pt;
  r: number;
}

/** MediaPipe "selfie multiclass" categories: background, body skin and clothes. */
const BACKGROUND = 0;
const HAIR = 1;
const BODY_SKIN = 2;
const FACE_SKIN = 3;
const CLOTHES = 4;

export interface FrameInput {
  video: HTMLVideoElement;
  crop: { sx: number; sy: number; sw: number; sh: number };
  mask: Uint8Array | null;
  maskWidth: number;
  maskHeight: number;
  /** Deformed garment mesh positions (crop pixels), or null to draw no garment. */
  positions: Float32Array | null;
  limbs: Capsule[];
  arms: Capsule[];
  torso: Pt[] | null;
  /** The torso between its joints, unwidened: where a forearm counts as a hand in front of the body. */
  core?: Pt[] | null;
  /** Oval over the mouth, chin and beard (canvas px), kept in front of the garment. */
  face?: { x: number; y: number; rx: number; ry: number } | null;
  skin: [number, number, number];
  sceneLum: number;
  fill: [number, number, number];
  /** The camera's sensor noise (sigma, 0..1), for an AI render worn on the body. */
  grain?: number;
  /** How far the body has moved (video px) since the photo of the AI render being worn. */
  renderShift?: { x: number; y: number } | null;
  /** 0..1: how much of the garment (and the take-off under it) to draw. */
  garmentOpacity?: number;
  /** While a new garment fades in (0..1), the previous one's mesh positions; 1 or absent = no fade. */
  fade?: number;
  prevPositions?: Float32Array | null;
  mirrored: boolean;
  takeOff: boolean;
  /** Show the body mask instead of the picture (developer view). */
  debug?: boolean;
  /** Colour of the person's own garment that the new one replaces, when known (0..1). */
  oldColour?: [number, number, number] | null;
  /** How far the body moved (crop pixels) since the camera frame the mask was made from. */
  maskShift?: Pt;
}

export interface MeshData {
  uv: Float32Array;
  torsoness: Float32Array;
  indices: Uint16Array;
}

export class MirrorRenderer {
  readonly gl: WebGL2RenderingContext;
  private readonly quad: WebGLVertexArrayObject;
  private readonly plateProg: WebGLProgram;
  private readonly meshProg: WebGLProgram;
  private readonly compProg: WebGLProgram;
  private readonly videoTex: WebGLTexture;
  private readonly maskTex: WebGLTexture;
  /** Red 255 where the mask says clothes, green where it sees the person, blue bare skin; mipmapped. */
  private readonly clothesTex: WebGLTexture;
  private clothes: Uint8Array = new Uint8Array(0);
  private lastMask: Uint8Array | null = null;
  /** How much of the camera's folds go onto the garment (0..1). */
  private fold = 0.8;
  private frameNo = 0;
  /** The garment being drawn, and the one before it while a new one fades in. */
  private cur: GarmentSlot;
  private prev: GarmentSlot;
  private readonly prevLayerTex: WebGLTexture;
  private readonly prevLayerFbo: WebGLFramebuffer;
  private readonly renderTex: WebGLTexture;
  /** Where in the camera frame (video px) the AI render's photo was taken, while one is worn. */
  private renderCrop: { sx: number; sy: number; sw: number; sh: number } | null = null;
  private plates: [WebGLTexture, WebGLTexture];
  private plateFbos: [WebGLFramebuffer, WebGLFramebuffer];
  private layerTex: WebGLTexture;
  private auxTex: WebGLTexture;
  private layerFbo: WebGLFramebuffer;
  private plateIndex = 0;
  private plateReady = false;
  private width = 0;
  private height = 0;
  private readonly pixel = new Uint8Array(4);

  constructor(private readonly canvas: HTMLCanvasElement) {
    const gl = canvas.getContext("webgl2", { premultipliedAlpha: false, preserveDrawingBuffer: true });
    if (!gl) throw new Error("this browser has WebGL 2 turned off, which the live mirror needs");
    this.gl = gl;
    this.plateProg = compile(gl, FULLSCREEN_VS, PLATE_FS);
    this.meshProg = compile(gl, MESH_VS, MESH_FS);
    this.compProg = compile(gl, FULLSCREEN_VS, COMPOSITE_FS);
    this.quad = gl.createVertexArray()!;
    gl.bindVertexArray(this.quad);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    for (const prog of [this.plateProg, this.compProg]) {
      const loc = gl.getAttribLocation(prog, "aPos");
      if (loc >= 0) {
        gl.enableVertexAttribArray(loc);
        gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
      }
    }
    gl.bindVertexArray(null);
    this.videoTex = texture(gl, gl.LINEAR_MIPMAP_LINEAR);
    this.maskTex = texture(gl, gl.NEAREST);
    this.clothesTex = texture(gl, gl.LINEAR_MIPMAP_LINEAR);
    this.cur = emptySlot(texture(gl));
    this.prev = emptySlot(texture(gl));
    this.prevLayerTex = texture(gl);
    this.prevLayerFbo = gl.createFramebuffer()!;
    this.renderTex = texture(gl);
    this.plates = [texture(gl), texture(gl)];
    this.plateFbos = [gl.createFramebuffer()!, gl.createFramebuffer()!];
    this.layerTex = texture(gl, gl.LINEAR_MIPMAP_LINEAR); // blurred levels colour the garment's carried-over edge
    this.auxTex = texture(gl);
    this.layerFbo = gl.createFramebuffer()!;
  }

  /** Sets the output size (the camera crop) and resets the screen-sized buffers. */
  resize(width: number, height: number): void {
    const gl = this.gl;
    if (width === this.width && height === this.height) return;
    this.width = width;
    this.height = height;
    this.canvas.width = width;
    this.canvas.height = height;
    for (let i = 0; i < 2; i++) {
      gl.bindTexture(gl.TEXTURE_2D, this.plates[i]!);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, width, height, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.plateFbos[i]!);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, this.plates[i]!, 0);
    }
    for (const t of [this.layerTex, this.auxTex, this.prevLayerTex]) {
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, width, height, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.layerFbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, this.layerTex, 0);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT1, gl.TEXTURE_2D, this.auxTex, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.prevLayerFbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, this.prevLayerTex, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    this.plateReady = false;
  }

  /**
   * The whole AI render being worn and the part of the camera frame its photo came from (see the
   * composite's uRender), or null.
   */
  setRender(image: HTMLImageElement | null, crop: { sx: number; sy: number; sw: number; sh: number } | null): void {
    this.renderCrop = image && crop ? crop : null;
    if (!image || !crop) return;
    const gl = this.gl;
    gl.bindTexture(gl.TEXTURE_2D, this.renderTex);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
  }

  /**
   * Uploads a garment cut-out and its mesh (uv, torso weights, triangles). `fitted`: an AI render of
   * this person, which already has its own folds and light, so the camera's folds aren't laid on it
   * (they'd print the old shirt's collar and buttons onto the new one).
   */
  setGarment(image: HTMLCanvasElement | null, mesh: MeshData | null, fitted = false, keepPrevious = false): void {
    const gl = this.gl;
    this.fold = fitted ? 0 : 0.8;
    // With keepPrevious the garment on now moves to the second slot, to fade out under the new one
    // (Live AI keyframes); otherwise whatever was there goes.
    const old = this.prev;
    if (keepPrevious && this.cur.count) {
      this.prev = this.cur;
      this.cur = old;
    }
    this.freeMesh(this.cur);
    if (!keepPrevious) this.freeMesh(this.prev);
    if (!image || !mesh) return;
    gl.bindTexture(gl.TEXTURE_2D, this.cur.tex);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
    const vao = gl.createVertexArray()!;
    gl.bindVertexArray(vao);
    const attrib = (name: string, data: Float32Array, size: number, usage: number) => {
      const loc = gl.getAttribLocation(this.meshProg, name);
      const buf = gl.createBuffer()!;
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, data, usage);
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, size, gl.FLOAT, false, 0, 0);
      this.cur.buffers.push(buf);
      return buf;
    };
    this.cur.pos = attrib("aPos", new Float32Array(mesh.uv.length), 2, gl.DYNAMIC_DRAW);
    attrib("aUv", mesh.uv, 2, gl.STATIC_DRAW);
    attrib("aTorso", mesh.torsoness, 1, gl.STATIC_DRAW);
    const ib = gl.createBuffer()!;
    this.cur.buffers.push(ib);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, mesh.indices, gl.STATIC_DRAW);
    gl.bindVertexArray(null);
    this.cur.vao = vao;
    this.cur.count = mesh.indices.length;
  }

  /** Lets the GPU memory of a garment's mesh go (its texture is reused). */
  private freeMesh(slot: GarmentSlot): void {
    const gl = this.gl;
    for (const b of slot.buffers) gl.deleteBuffer(b);
    if (slot.vao) gl.deleteVertexArray(slot.vao);
    slot.buffers = [];
    slot.vao = null;
    slot.pos = null;
    slot.count = 0;
  }

  /** Draws one garment's skinned mesh into the bound framebuffer. */
  private drawMesh(slot: GarmentSlot, positions: Float32Array): void {
    const gl = this.gl;
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.useProgram(this.meshProg);
    gl.uniform2f(gl.getUniformLocation(this.meshProg, "uSize"), this.width, this.height);
    this.bind(this.meshProg, "uGarment", 0, slot.tex);
    gl.bindVertexArray(slot.vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, slot.pos);
    gl.bufferSubData(gl.ARRAY_BUFFER, 0, positions);
    gl.drawElements(gl.TRIANGLES, slot.count, gl.UNSIGNED_SHORT, 0);
    gl.disable(gl.BLEND);
  }

  /** Blocks until the GPU has drawn the frame. Only for the developer timings (#mirror-profile). */
  finish(): void {
    this.gl.readPixels(0, 0, 1, 1, this.gl.RGBA, this.gl.UNSIGNED_BYTE, this.pixel);
  }

  render(f: FrameInput): void {
    const gl = this.gl;
    const vw = f.video.videoWidth;
    const vh = f.video.videoHeight;
    if (!vw || !vh || !this.width) return;
    const crop = [f.crop.sx / vw, f.crop.sy / vh, f.crop.sw / vw, f.crop.sh / vh] as const;

    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.videoTex);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, f.video);
    gl.generateMipmap(gl.TEXTURE_2D);
    const hasMask = !!f.mask && f.mask.length === f.maskWidth * f.maskHeight;
    if (hasMask && f.mask !== this.lastMask) {
      // A new mask (a few a second): upload it, and the clothes map built from it.
      this.lastMask = f.mask;
      const n = f.maskWidth * f.maskHeight;
      if (this.clothes.length !== 4 * n) this.clothes = new Uint8Array(4 * n);
      for (let i = 0; i < n; i++) {
        const c = f.mask![i]!;
        this.clothes[4 * i] = c === CLOTHES ? 255 : 0;
        this.clothes[4 * i + 1] = c === BACKGROUND ? 0 : 255;
        this.clothes[4 * i + 2] = c === BODY_SKIN ? 255 : 0;
        this.clothes[4 * i + 3] = c === HAIR || c === FACE_SKIN ? 255 : 0;
      }
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, this.maskTex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, f.maskWidth, f.maskHeight, 0, gl.RED, gl.UNSIGNED_BYTE, f.mask);
      gl.bindTexture(gl.TEXTURE_2D, this.clothesTex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, f.maskWidth, f.maskHeight, 0, gl.RGBA, gl.UNSIGNED_BYTE, this.clothes);
      gl.generateMipmap(gl.TEXTURE_2D);
    }

    // 1. Background plate.
    const prev = this.plateIndex;
    const next = 1 - prev;
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.plateFbos[next]!);
    gl.viewport(0, 0, this.width, this.height);
    gl.disable(gl.BLEND);
    gl.useProgram(this.plateProg);
    this.bind(this.plateProg, "uVideo", 0, this.videoTex);
    this.bind(this.plateProg, "uMask", 1, this.maskTex);
    this.bind(this.plateProg, "uPrev", 2, this.plates[prev]!);
    gl.uniform4f(gl.getUniformLocation(this.plateProg, "uCrop"), ...crop);
    gl.uniform1i(gl.getUniformLocation(this.plateProg, "uInit"), this.plateReady ? 0 : 1);
    gl.uniform1i(gl.getUniformLocation(this.plateProg, "uHasMask"), hasMask ? 1 : 0);
    gl.uniform3f(gl.getUniformLocation(this.plateProg, "uFill"), ...f.fill);
    const shift: [number, number] = f.maskShift && vw && vh ? [f.maskShift.x / vw, f.maskShift.y / vh] : [0, 0];
    gl.uniform2f(gl.getUniformLocation(this.plateProg, "uMaskShift"), ...shift);
    gl.bindVertexArray(this.quad);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    this.plateIndex = next;
    this.plateReady = true;

    // 2. Garment layer.
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.layerFbo);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    const garmentOn = !!(f.positions && this.cur.vao && this.cur.count && this.cur.pos);
    if (garmentOn) this.drawMesh(this.cur, f.positions!);
    gl.bindTexture(gl.TEXTURE_2D, this.layerTex);
    gl.generateMipmap(gl.TEXTURE_2D);
    // 2b. While a new garment fades in, the previous one, into its own layer.
    const fade = f.fade !== undefined && f.fade < 1 && f.prevPositions && this.prev.count ? Math.max(0, f.fade) : 1;
    if (fade < 1) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.prevLayerFbo);
      gl.drawBuffers([gl.COLOR_ATTACHMENT0]);
      gl.clear(gl.COLOR_BUFFER_BIT);
      this.drawMesh(this.prev, f.prevPositions!);
    } else if (this.prev.count && f.fade !== undefined && f.fade >= 1) {
      this.freeMesh(this.prev); // the fade is over
    }

    // 3. Composite to the canvas.
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, this.width, this.height);
    const p = this.compProg;
    gl.useProgram(p);
    this.bind(p, "uVideo", 0, this.videoTex);
    this.bind(p, "uMask", 1, this.maskTex);
    this.bind(p, "uPlate", 2, this.plates[this.plateIndex]!);
    this.bind(p, "uLayer", 3, this.layerTex);
    this.bind(p, "uAux", 4, this.auxTex);
    this.bind(p, "uClothes", 5, this.clothesTex);
    this.bind(p, "uRender", 6, this.renderTex);
    this.bind(p, "uPrevLayer", 7, this.prevLayerTex);
    const u = (name: string) => gl.getUniformLocation(p, name);
    gl.uniform1f(u("uFade"), fade);
    const rc = this.renderCrop;
    gl.uniform1i(u("uHasRender"), rc && this.fold === 0 ? 1 : 0);
    gl.uniform4f(u("uRenderCrop"), ...(rc ? ([rc.sx / vw, rc.sy / vh, rc.sw / vw, rc.sh / vh] as const) : ([0, 0, 1, 1] as const)));
    gl.uniform2f(u("uRenderShift"), (f.renderShift?.x ?? 0) / vw, (f.renderShift?.y ?? 0) / vh);
    gl.uniform1f(u("uGarmentOpacity"), Math.max(0, Math.min(1, f.garmentOpacity ?? 1)));
    gl.uniform4f(u("uCrop"), ...crop);
    gl.uniform2f(u("uSize"), this.width, this.height);
    gl.uniform1i(u("uMirror"), f.mirrored ? 1 : 0);
    gl.uniform1i(u("uTakeOff"), f.takeOff ? 1 : 0);
    gl.uniform1i(u("uGarmentOn"), garmentOn ? 1 : 0);
    gl.uniform1i(u("uHasMask"), hasMask ? 1 : 0);
    gl.uniform2f(u("uMaskShift"), ...shift);
    const limbs = new Float32Array(48);
    const limbR = new Float32Array(12);
    f.limbs.slice(0, 12).forEach((c, i) => {
      limbs.set([c.a.x, c.a.y, c.b.x, c.b.y], i * 4);
      limbR[i] = c.r;
    });
    gl.uniform4fv(u("uLimb"), limbs);
    gl.uniform1fv(u("uLimbR"), limbR);
    gl.uniform1i(u("uLimbN"), Math.min(12, f.limbs.length));
    const arms = new Float32Array(8);
    const armR = new Float32Array(2);
    f.arms.slice(0, 2).forEach((c, i) => {
      arms.set([c.a.x, c.a.y, c.b.x, c.b.y], i * 4);
      armR[i] = c.r;
    });
    gl.uniform4fv(u("uArm"), arms);
    gl.uniform1fv(u("uArmR"), armR);
    gl.uniform1i(u("uArmN"), Math.min(2, f.arms.length));
    const torso = new Float32Array(8);
    (f.torso ?? []).slice(0, 4).forEach((q, i) => torso.set([q.x, q.y], i * 2));
    gl.uniform2fv(u("uTorso"), torso);
    gl.uniform1i(u("uHasTorso"), f.torso && f.torso.length === 4 ? 1 : 0);
    const core = new Float32Array(8);
    (f.core ?? []).slice(0, 4).forEach((q, i) => core.set([q.x, q.y], i * 2));
    gl.uniform2fv(u("uCore"), core);
    gl.uniform1i(u("uHasCore"), f.core && f.core.length === 4 ? 1 : 0);
    gl.uniform4f(u("uFace"), f.face?.x ?? 0, f.face?.y ?? 0, Math.max(1, f.face?.rx ?? 1), Math.max(1, f.face?.ry ?? 1));
    gl.uniform1i(u("uHasFace"), f.face ? 1 : 0);
    gl.uniform3f(u("uSkin"), ...f.skin);
    gl.uniform1f(u("uSceneLum"), Math.max(0.05, f.sceneLum));
    const c = f.torso && f.torso.length ? f.torso.reduce((s, q) => ({ x: s.x + q.x / f.torso!.length, y: s.y + q.y / f.torso!.length }), { x: 0, y: 0 }) : { x: this.width / 2, y: this.height / 2 };
    gl.uniform2f(u("uCenter"), c.x, c.y);
    gl.uniform1i(u("uDebug"), f.debug ? 1 : 0);
    gl.uniform1f(u("uFold"), this.fold);
    gl.uniform1f(u("uGrain"), this.fold === 0 ? Math.min(0.05, f.grain ?? 0) : 0);
    gl.uniform1f(u("uFrame"), (this.frameNo = (this.frameNo + 1) % 997));
    gl.uniform3f(u("uOld"), ...(f.oldColour ?? [0, 0, 0]));
    gl.uniform1i(u("uHasOld"), f.oldColour ? 1 : 0);
    gl.bindVertexArray(this.quad);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    gl.bindVertexArray(null);
  }

  private bind(prog: WebGLProgram, name: string, unit: number, tex: WebGLTexture): void {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.uniform1i(gl.getUniformLocation(prog, name), unit);
  }
}
