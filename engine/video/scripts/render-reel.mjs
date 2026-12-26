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
const targetArg = process.argv[2] || "content/reels/01-idea-vs-money";
const previewMode = process.argv.includes("--preview");

const reelDir = path.isAbsolute(targetArg)
  ? targetArg
  : path.resolve(repoRoot, targetArg);
const reelJsonPath = path.join(reelDir, "reel.json");
const assetsDir = path.join(reelDir, "assets");
const outMp4 = path.join(reelDir, "final.mp4");
const publicReelLink = path.join(videoDir, "public", "reel");

if (!fs.existsSync(reelJsonPath)) {
  console.error(`Missing reel.json in: ${reelDir}`);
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
  const propsJson = fs.readFileSync(reelJsonPath, "utf-8");
  const args = previewMode
    ? ["remotion", "studio", "src/index.ts", `--props=${propsJson}`]
    : [
        "remotion",
        "render",
        "src/index.ts",
        "BizyReel",
        outMp4,
        `--props=${propsJson}`,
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
