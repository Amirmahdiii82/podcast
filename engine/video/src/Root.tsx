import React from "react";
import { Composition } from "remotion";
import { BizyReel } from "./compositions/BizyReel";
import type { BizyReelSpec } from "./types";

const FALLBACK_SPEC: BizyReelSpec = {
  id: "fallback",
  title: "Bizy Reel",
  fps: 30,
  width: 1080,
  height: 1920,
  audioFile: "",
  brandTag: "BIZY • بیزی",
  scenes: [
    {
      type: "hook_title",
      durationSec: 4,
      theme: "burnt_orange",
      eyebrow: "بیزی • استودیوی ویدیو",
      headline: "آماده رندر\nریلز بعدی!",
    },
  ],
  captions: [],
};

const calcFrames = (spec: BizyReelSpec) => {
  const fps = spec.fps || 30;
  return Math.max(
    30,
    (spec.scenes || []).reduce((acc, s) => acc + Math.round(s.durationSec * fps), 0)
  );
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="BizyReel"
      component={BizyReel}
      durationInFrames={calcFrames(FALLBACK_SPEC)}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={FALLBACK_SPEC}
      calculateMetadata={({ props }) => ({
        durationInFrames: calcFrames(props),
        fps: props.fps || 30,
        width: props.width || 1080,
        height: props.height || 1920,
      })}
    />
  );
};
