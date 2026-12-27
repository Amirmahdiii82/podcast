import React from "react";
import { AbsoluteFill, Audio, Sequence, staticFile } from "remotion";
import {
  EditorialCaption,
  TopProgressChrome,
} from "../components/EditorialChrome";
import {
  ContrastSplitScene,
  HalftoneCaseScene,
  HookTitleScene,
  PodcastBridgeScene,
  StickerExplainerScene,
} from "../scenes/Scenes";
import { FONT_FACE_CSS } from "../theme/tokens";
import type { BizyReelSpec, SceneSpec, SfxCue } from "../types";

const SFX_FILES: Record<Exclude<SfxCue, "none">, string> = {
  paper_snap: "audio/paper_snap.mp3",
  whoosh: "audio/whoosh.mp3",
  pop: "audio/pop.mp3",
  ding: "audio/ding.mp3",
};

const renderScene = (scene: SceneSpec) => {
  switch (scene.type) {
    case "hook_title":
      return <HookTitleScene scene={scene} />;
    case "contrast_split":
      return <ContrastSplitScene scene={scene} />;
    case "sticker_explainer":
      return <StickerExplainerScene scene={scene} />;
    case "halftone_case":
      return <HalftoneCaseScene scene={scene} />;
    case "podcast_bridge":
      return <PodcastBridgeScene scene={scene} />;
    default:
      return <StickerExplainerScene scene={scene} />;
  }
};

export const BizyReel: React.FC<BizyReelSpec> = (spec) => {
  const fps = spec.fps || 30;
  let cursor = 0;
  const scheduled = spec.scenes.map((scene) => {
    const durationInFrames = Math.max(15, Math.round(scene.durationSec * fps));
    const from = cursor;
    cursor += durationInFrames;
    return { scene, from, durationInFrames };
  });
  const totalFrames = Math.max(1, cursor);

  return (
    <AbsoluteFill style={{ backgroundColor: "#0B0B0E" }}>
      <style>{FONT_FACE_CSS}</style>

      {/* Main voiceover narration */}
      {spec.audioFile && (
        <Audio src={staticFile(spec.audioFile)} volume={1.0} />
      )}

      {/* Subtle rhythmic editorial documentary bed ducked cleanly under voice */}
      {spec.bedFile && (
        <Audio src={staticFile(spec.bedFile)} volume={0.18} loop />
      )}

      {/* Scene timeline + synchronized micro-SFX cues */}
      {scheduled.map(({ scene, from, durationInFrames }, idx) => {
        const sfxKey =
          scene.sfx && scene.sfx !== "none" && scene.sfx in SFX_FILES
            ? scene.sfx
            : null;
        return (
          <Sequence
            key={idx}
            from={from}
            durationInFrames={durationInFrames}
            name={`${idx + 1}-${scene.type}`}
          >
            {renderScene(scene)}
            {sfxKey && (
              <Audio
                src={staticFile(SFX_FILES[sfxKey])}
                volume={sfxKey === "whoosh" ? 0.34 : 0.45}
              />
            )}
          </Sequence>
        );
      })}

      {/* Synchronized yellow-on-black Persian editorial captions */}
      <EditorialCaption captions={spec.captions} />

      {/* Top progress bar & Bizy masthead */}
      <TopProgressChrome
        brandTag={spec.brandTag || "BIZY • بیزی"}
        subtitleTag={spec.subtitleTag}
        totalFrames={totalFrames}
      />
    </AbsoluteFill>
  );
};
