// Build the extension into extension/dist (load that folder unpacked in Chrome).
//
//   node build.mjs              dev build: sourcemaps, dev harness in dist/dev/
//   node build.mjs --release    minified, no sourcemaps, no dev harness
//   node build.mjs --watch      dev build, rebuild on change
//
// TRYON_API (env) sets the API base URL; default http://localhost:8787. Its origin becomes the
// only entry in host_permissions.
import * as esbuild from "esbuild";
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { buildManifest, ICON_SIZES } from "./scripts/manifest.mjs";
import { modelsReady, MODELS, VENDOR_DIR } from "./scripts/fetch-models.mjs";
import { legalPage } from "./scripts/legal.mjs";
import { iconPng } from "./scripts/png.mjs";

const root = dirname(fileURLToPath(import.meta.url));
const dist = join(root, "dist");
const args = new Set(process.argv.slice(2));
const release = args.has("--release");
const watch = args.has("--watch");
const apiUrl = (process.env.TRYON_API || "http://localhost:8787").replace(/\/+$/, "");
// The Try-On web site: the extension opens its sign-in page and accepts the account token from it.
const webUrl = (process.env.TRYON_WEB || "http://localhost:5178").replace(/\/+$/, "");
// The render server for Live AI (vton-server). For a GPU elsewhere, an SSH tunnel keeps it on localhost.
const liveUrl = (process.env.TRYON_LIVE || "http://localhost:7861").replace(/\/+$/, "");

const brand = JSON.parse(readFileSync(join(root, "src", "brand.json"), "utf8"));
const pkg = JSON.parse(readFileSync(join(root, "package.json"), "utf8"));

const common = {
  bundle: true,
  target: ["chrome116"],
  platform: "browser",
  minify: release,
  sourcemap: release ? false : "linked",
  legalComments: "none",
  logLevel: "warning",
  define: {
    __TRYON_API__: JSON.stringify(apiUrl),
    __TRYON_WEB__: JSON.stringify(webUrl),
    __TRYON_LIVE__: JSON.stringify(liveUrl),
    __TRYON_DEV__: JSON.stringify(!release),
  },
};

const entries = [
  { in: "src/background.ts", out: "background.js", format: "esm" },
  // The live mirror's engine (MediaPipe pose + garment cutout), loaded only when the mirror opens.
  { in: "src/mirror/engine.ts", out: "mirror-engine.js", format: "iife" },
  // Its camera models, run off the page's thread (one worker for pose, one for the body segmenter).
  { in: "src/mirror/worker.ts", out: "mirror-worker.js", format: "iife" },
  { in: "src/mirror.ts", out: "mirror.js", format: "iife" },
  { in: "src/content.ts", out: "content.js", format: "iife" },
  { in: "src/sidepanel.ts", out: "sidepanel.js", format: "iife" },
  { in: "src/camera.ts", out: "camera.js", format: "iife" },
];
// The web try page (try.html) and the store widget: in dev builds and the site, not in the extension package.
const webEntries = [{ in: "src/widget.ts", out: "widget.js", format: "iife" }];
const devEntries = [
  { in: "dev/fake-chrome.ts", out: "dev/fake-chrome.js", format: "iife" },
  { in: "dev/harness.ts", out: "dev/harness.js", format: "iife" },
];

function templateHtml(html) {
  return html.replaceAll("%BRAND_NAME%", brand.name);
}

/** Copy static/ into dist/, filling %BRAND_NAME% in HTML files. */
function copyStatic() {
  const src = join(root, "static");
  const walk = (dir) => {
    for (const name of readdirSync(dir)) {
      const from = join(dir, name);
      const to = join(dist, relative(src, from));
      if (statSync(from).isDirectory()) {
        mkdirSync(to, { recursive: true });
        walk(from);
      } else if (name.endsWith(".html")) {
        writeFileSync(to, templateHtml(readFileSync(from, "utf8")));
      } else {
        cpSync(from, to);
      }
    }
  };
  walk(src);
}

/** The web try page: the side panel UI as a normal page (no chrome.*), at the site root. */
function writeWebPages() {
  const html = templateHtml(readFileSync(join(root, "static", "sidepanel.html"), "utf8"));
  writeFileSync(join(dist, "try.html"), html.replace('<html lang="en">', '<html lang="en" data-host="web">'));
}

/** Dev copies of the extension pages that load the fake `chrome` before the real script. */
function writeDevPages() {
  mkdirSync(join(dist, "dev"), { recursive: true });
  for (const page of ["sidepanel.html", "camera.html"]) {
    let html = templateHtml(readFileSync(join(root, "static", page), "utf8"));
    html = html.replace(/(href|src)="(?!https?:|data:|#|\.\.\/)([^"]+\.(?:css|js|png))"/g, '$1="../$2"');
    html = html.replace(/<script /, '<script src="fake-chrome.js"></script>\n  <script ');
    writeFileSync(join(dist, "dev", page === "sidepanel.html" ? "panel.html" : page), html);
  }
  // harness.html is the developer view; demo.html is the same harness with visitor-facing copy (the public demo);
  // store.html is a sample product page with the store widget on it.
  for (const page of ["harness.html", "demo.html", "store.html"]) {
    writeFileSync(join(dist, "dev", page), templateHtml(readFileSync(join(root, "dev", page), "utf8")));
  }
  // Sample model, garments and their real AI renders used by both pages.
  cpSync(join(root, "dev", "samples"), join(dist, "dev", "samples"), { recursive: true });
}

function writeIcons() {
  mkdirSync(join(dist, "icons"), { recursive: true });
  for (const size of ICON_SIZES) writeFileSync(join(dist, "icons", `icon-${size}.png`), iconPng(size, brand.colors));
}

/**
 * MediaPipe for the live mirror: the WASM runtime from @mediapipe/tasks-vision and the two models
 * from vendor/ (npm run fetch-models). Everything is bundled; nothing is fetched at run time.
 */
function writeMirrorAssets() {
  const out = join(dist, "mediapipe");
  mkdirSync(out, { recursive: true });
  const wasm = join(root, "..", "node_modules", "@mediapipe", "tasks-vision", "wasm");
  for (const f of ["vision_wasm_internal.js", "vision_wasm_internal.wasm"]) cpSync(join(wasm, f), join(out, f));
  if (!modelsReady()) {
    console.warn("\nLive mirror models are missing: run `npm run fetch-models -w extension`, then build again.\n");
    return;
  }
  for (const m of MODELS) cpSync(join(VENDOR_DIR, m.file), join(out, m.file));
}

/** Privacy notice and terms, built from docs/legal/*.md (one copy of each text). */
function writeLegalPages() {
  const docs = join(root, "..", "docs", "legal");
  for (const name of ["privacy", "terms"]) {
    const md = readFileSync(join(docs, `${name}.md`), "utf8");
    writeFileSync(join(dist, `${name}.html`), legalPage(md, { brandName: brand.name }));
  }
}

function writeManifest() {
  const manifest = buildManifest({ brand, version: pkg.version, apiUrl, webUrl });
  writeFileSync(join(dist, "manifest.json"), JSON.stringify(manifest, null, 2) + "\n");
}

function sizeReport() {
  const rows = [];
  let total = 0;
  const walk = (dir) => {
    for (const name of readdirSync(dir)) {
      const p = join(dir, name);
      const st = statSync(p);
      if (st.isDirectory()) walk(p);
      else {
        const rel = relative(dist, p).replaceAll("\\", "/");
        if (!rel.endsWith(".map")) total += st.size;
        if (/\.(js|html|json|css)$/.test(rel) && !rel.startsWith("dev/")) rows.push([rel, st.size]);
      }
    }
  };
  walk(dist);
  const kb = (n) => `${(n / 1024).toFixed(1)} KB`;
  console.log(`\n${brand.name} ${pkg.version} -> ${relative(process.cwd(), dist) || "dist"}  (API ${apiUrl}${release ? ", release" : ", dev"})`);
  for (const [rel, size] of rows.sort((a, b) => b[1] - a[1])) console.log(`  ${rel.padEnd(28)} ${kb(size).padStart(10)}`);
  console.log(`  ${"total (excl. .map)".padEnd(28)} ${kb(total).padStart(10)}\n`);
}

function writeAssets() {
  copyStatic();
  writeIcons();
  writeLegalPages();
  writeMirrorAssets();
  writeManifest();
  if (!release) {
    writeWebPages();
    writeDevPages();
  }
}

async function main() {
  if (existsSync(dist)) rmSync(dist, { recursive: true, force: true });
  mkdirSync(dist, { recursive: true });
  const all = release ? entries : [...entries, ...webEntries, ...devEntries];
  const options = all.map((e) => ({
    ...common,
    entryPoints: [join(root, e.in)],
    outfile: join(dist, e.out),
    format: e.format,
  }));

  if (watch) {
    for (const o of options) {
      const ctx = await esbuild.context(o);
      await ctx.watch();
    }
    writeAssets();
    console.log(`watching… (static/ changes need a restart) API ${apiUrl}`);
    return;
  }

  await Promise.all(options.map((o) => esbuild.build(o)));
  writeAssets();
  sizeReport();
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
