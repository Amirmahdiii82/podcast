import React from "react";
import {
  AbsoluteFill,
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { FONT_FAMILY, paperWobble, THEMES } from "../theme/tokens";
import type { CaptionChunk, ThemeKey } from "../types";

/**
 * Tactile paper grain, optional editorial dot-grid, or high-contrast halftone documentary backdrop.
 */
export const PaperBackground: React.FC<{
  themeKey: ThemeKey;
  children?: React.ReactNode;
}> = ({ themeKey, children }) => {
  const frame = useCurrentFrame();
  const theme = THEMES[themeKey] ?? THEMES.burnt_orange;
  const grainSeed = Math.floor(frame / 3) % 8;

  return (
    <AbsoluteFill
      style={{
        backgroundColor: theme.bg,
        fontFamily: FONT_FAMILY,
        direction: "rtl",
        overflow: "hidden",
      }}
    >
      {/* Rich depth gradient */}
      <AbsoluteFill
        style={{
          background: theme.halftone
            ? `radial-gradient(circle at 75% 22%, ${theme.bgSecondary}DD 0%, ${theme.bgSecondary}55 38%, ${theme.bg} 78%)`
            : `radial-gradient(circle at 50% 30%, ${theme.bg} 0%, ${theme.bgSecondary} 100%)`,
        }}
      />

      {/* Editorial dot-grid (Warm Cream reference style) */}
      {theme.dotGrid && (
        <AbsoluteFill
          style={{
            backgroundImage:
              "radial-gradient(rgba(28, 25, 23, 0.14) 2px, transparent 2px)",
            backgroundSize: "34px 34px",
            opacity: 0.85,
          }}
        />
      )}

      {/* High-contrast halftone dots overlay (Netflix/Tencent documentary reference style) */}
      {theme.halftone && (
        <AbsoluteFill
          style={{
            backgroundImage:
              "radial-gradient(rgba(255, 235, 235, 0.22) 2.2px, transparent 2.2px)",
            backgroundSize: "14px 14px",
            mixBlendMode: "overlay",
            opacity: 0.75,
          }}
        />
      )}

      {/* Subtle procedural paper fiber / risograph grain */}
      <svg
        width="100%"
        height="100%"
        style={{
          position: "absolute",
          inset: 0,
          opacity: theme.halftone ? 0.14 : 0.18,
          mixBlendMode: "multiply",
          pointerEvents: "none",
        }}
      >
        <filter id={`paper-grain-${themeKey}-${grainSeed}`}>
          <feTurbulence
            type="fractalNoise"
            baseFrequency="0.78"
            numOctaves="3"
            seed={grainSeed + 3}
            stitchTiles="stitch"
          />
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <rect
          width="100%"
          height="100%"
          filter={`url(#paper-grain-${themeKey}-${grainSeed})`}
        />
      </svg>

      {/* Soft cinematic edge vignette */}
      <AbsoluteFill
        style={{
          background:
            "radial-gradient(ellipse at center, transparent 58%, rgba(0,0,0,0.34) 100%)",
          pointerEvents: "none",
        }}
      />

      {children}
    </AbsoluteFill>
  );
};

/**
 * Die-cut vintage woodcut engraving sticker with spring entrance and 12fps stop-motion wobble.
 */
export const EngravingSticker: React.FC<{
  src: string;
  width: number;
  delay?: number;
  baseRotate?: number;
  seed?: number;
  style?: React.CSSProperties;
}> = ({ src, width, delay = 0, baseRotate = -2, seed = 1, style }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame: Math.max(0, frame - delay),
    fps,
    config: { damping: 12, stiffness: 170, mass: 0.8 },
  });
  const wobble = paperWobble(frame, seed);
  const scale = interpolate(enter, [0, 1], [0.55, 1]);
  const translateY = interpolate(enter, [0, 1], [75, 0]);
  const opacity = interpolate(enter, [0, 0.25], [0, 1], {
    extrapolateRight: "clamp",
  });

  return (
    <div
      style={{
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        opacity,
        transform: `translate(${wobble.dx}px, ${translateY + wobble.dy}px) rotate(${baseRotate + wobble.rot}deg) scale(${scale})`,
        filter: "drop-shadow(0px 22px 26px rgba(0, 0, 0, 0.42))",
        ...style,
      }}
    >
      <Img
        src={staticFile(src)}
        style={{
          width,
          height: "auto",
          objectFit: "contain",
        }}
      />
    </div>
  );
};

/**
 * Animated glowing marching dotted highlight outline (homage to the Tencent/Netflix reference reel).
 */
export const DottedHighlightBox: React.FC<{
  label?: string;
  color?: string;
  delay?: number;
  children: React.ReactNode;
  padding?: number;
}> = ({ label, color = "#FFE8A3", delay = 6, children, padding = 22 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const progress = spring({
    frame: Math.max(0, frame - delay),
    fps,
    config: { damping: 16, stiffness: 130 },
  });
  const dashOffset = -(frame * 2.2);

  return (
    <div
      style={{
        position: "relative",
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        padding,
      }}
    >
      <svg
        width="100%"
        height="100%"
        style={{
          position: "absolute",
          inset: 0,
          overflow: "visible",
          opacity: progress,
          filter: `drop-shadow(0 0 10px ${color}CC)`,
          pointerEvents: "none",
        }}
      >
        <rect
          x="3"
          y="3"
          width="calc(100% - 6px)"
          height="calc(100% - 6px)"
          rx="22"
          fill="none"
          stroke={color}
          strokeWidth="5"
          strokeLinecap="round"
          strokeDasharray="1 18"
          strokeDashoffset={dashOffset}
        />
      </svg>

      {label && (
        <div
          style={{
            position: "absolute",
            top: -22,
            left: 24,
            backgroundColor: "#141210",
            color: "#FFD60A",
            fontFamily: FONT_FAMILY,
            fontWeight: 900,
            fontSize: 28,
            padding: "6px 20px",
            borderRadius: 10,
            border: `2px solid ${color}`,
            transform: `scale(${progress}) rotate(-2deg)`,
            boxShadow: "0 8px 18px rgba(0,0,0,0.4)",
            whiteSpace: "nowrap",
          }}
        >
          {label}
        </div>
      )}

      {children}
    </div>
  );
};

/**
 * Editorial yellow-on-black pill subtitle synced to the audio narration.
 */
export const EditorialCaption: React.FC<{ captions: CaptionChunk[] }> = ({
  captions,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = frame / fps;

  const active = captions.find((c) => sec >= c.startSec && sec <= c.endSec);
  if (!active) return null;

  const localFrame = Math.max(0, Math.round((sec - active.startSec) * fps));
  const pop = spring({
    frame: localFrame,
    fps,
    config: { damping: 14, stiffness: 260, mass: 0.55 },
  });
  const scale = interpolate(pop, [0, 1], [0.88, 1]);
  const translateY = interpolate(pop, [0, 1], [16, 0]);

  return (
    <div
      style={{
        position: "absolute",
        bottom: 185,
        left: 56,
        right: 56,
        display: "flex",
        justifyContent: "center",
        direction: "rtl",
        zIndex: 40,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          backgroundColor: "#0B0B0D",
          color: "#FFD60A",
          fontFamily: FONT_FAMILY,
          fontWeight: 900,
          fontSize: 44,
          lineHeight: 1.45,
          padding: "16px 32px",
          borderRadius: 14,
          textAlign: "center",
          maxWidth: "94%",
          transform: `translateY(${translateY}px) scale(${scale})`,
          boxShadow: "0 14px 34px rgba(0,0,0,0.55)",
          border: "2px solid rgba(255, 214, 10, 0.25)",
        }}
      >
        {active.text}
      </div>
    </div>
  );
};

/**
 * Top progress indicator + subtle Bizy editorial masthead.
 */
export const TopProgressChrome: React.FC<{
  brandTag: string;
  subtitleTag?: string;
  totalFrames: number;
}> = ({ brandTag, subtitleTag = "MBA به زبان آدمیزاد", totalFrames }) => {
  const frame = useCurrentFrame();
  const pct = Math.min(100, Math.max(0, (frame / totalFrames) * 100));

  return (
    <div
      style={{
        position: "absolute",
        top: 56,
        left: 52,
        right: 52,
        zIndex: 50,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          height: 6,
          width: "100%",
          backgroundColor: "rgba(255,255,255,0.22)",
          borderRadius: 99,
          overflow: "hidden",
          marginBottom: 20,
        }}
      >
        <div
          style={{
            height: "100%",
            width: `${pct}%`,
            backgroundColor: "#FFD60A",
            borderRadius: 99,
          }}
        />
      </div>

      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          direction: "ltr",
        }}
      >
        <div
          style={{
            backgroundColor: "rgba(11, 11, 13, 0.78)",
            color: "#F6EFE2",
            fontFamily: FONT_FAMILY,
            fontWeight: 800,
            fontSize: 24,
            padding: "7px 18px",
            borderRadius: 999,
            letterSpacing: "0.04em",
            border: "1px solid rgba(246, 239, 226, 0.25)",
          }}
        >
          {brandTag}
        </div>
        <div
          style={{
            backgroundColor: "rgba(11, 11, 13, 0.65)",
            color: "#FFD60A",
            fontFamily: FONT_FAMILY,
            fontWeight: 800,
            fontSize: 22,
            padding: "6px 16px",
            borderRadius: 999,
          }}
        >
          {subtitleTag}
        </div>
      </div>
    </div>
  );
};
