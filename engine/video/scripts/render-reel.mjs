#!/usr/bin/env node
/**
 * Render any isolated Reel folder under content/reels/<slug>/ into <slug>/final.mp4.
 *
 * Usage:
 *   node scripts/render-reel.mjs ../../content/reels/01-idea-vs-money
 *   node scripts/render-reel.mjs ../../content/reels/01-idea-vs-money --preview
 */
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const videoDir = path.resolve(__dirname, "..");
const repoRoot = path.resolve(videoDir, "../..");
const positionalArgs = process.argv.slice(2).filter((a) => !a.startsWith("--"));
const targetArg = positionalArgs[0] || "content/reels/01-idea-vs-money";
const previewMode = process.argv.includes("--preview");
const outFlag = process.argv.find((a) => a.startsWith("--out="));

const reelDir = path.isAbsolute(targetArg)
  ? targetArg
  : path.resolve(repoRoot, targetArg);
const reelJsonPath = path.join(reelDir, "reel.json");
const assetsDir = path.join(reelDir, "assets");
const outMp4 = outFlag
  ? path.resolve(repoRoot, outFlag.slice("--out=".length))
  : path.join(reelDir, "final.mp4");
const publicReelLink = path.join(videoDir, "public", "reel");

if (!fs.existsSync(reelJsonPath)) {
  console.error(`Missing reel.json in: ${reelDir}`);
  process.exit(1);
}

// Sanity-check that referenced per-reel assets exist before invoking Remotion
try {
  const spec = JSON.parse(fs.readFileSync(reelJsonPath, "utf-8"));
  const refs = [
    spec.audioFile,
    ...(spec.scenes || []).map((s) => s.illustration),
  ].filter((p) => typeof p === "string" && p.startsWith("reel/"));
  for (const ref of refs) {
    const abs = path.join(assetsDir, ref.slice("reel/".length));
    if (!fs.existsSync(abs)) {
      console.warn(`! warning: missing reel asset referenced by reel.json: ${abs}`);
    }
  }
} catch (err) {
  console.error(`Invalid JSON in ${reelJsonPath}: ${err.message}`);
  process.exit(1);
}

// Mount this reel's isolated assets at engine/video/public/reel
if (fs.existsSync(publicReelLink) || fs.lstatSync(publicReelLink, { throwIfNoEntry: false })) {
  fs.rmSync(publicReelLink, { recursive: true, force: true });
}
if (fs.existsSync(assetsDir)) {
  fs.symlinkSync(assetsDir, publicReelLink, "dir");
}

try {
  const args = previewMode
    ? ["remotion", "studio", "src/index.ts", `--props=${reelJsonPath}`]
    : [
        "remotion",
        "render",
        "src/index.ts",
        "BizyReel",
        outMp4,
        `--props=${reelJsonPath}`,
        "--codec=h264",
        "--crf=18",
      ];
  execFileSync("npx", args, { cwd: videoDir, stdio: "inherit" });
  if (!previewMode) {
    console.log(`\n✓ Rendered: ${outMp4}`);
  }
} finally {
  if (!previewMode && fs.lstatSync(publicReelLink, { throwIfNoEntry: false })) {
    fs.rmSync(publicReelLink, { recursive: true, force: true });
  }
}
