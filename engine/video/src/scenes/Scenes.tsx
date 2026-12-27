import React from "react";
import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {
  DottedHighlightBox,
  EngravingSticker,
  PaperBackground,
} from "../components/EditorialChrome";
import { FONT_FAMILY, paperWobble, THEMES } from "../theme/tokens";
import type { SceneSpec } from "../types";

/**
 * Scene 1: High-impact Paper-Cut Cover / Hook (Burnt Orange / Burgundy editorial aesthetic).
 */
export const HookTitleScene: React.FC<{ scene: SceneSpec }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const theme = THEMES[scene.theme] ?? THEMES.burnt_orange;

  const camScale = interpolate(frame, [0, scene.durationSec * fps], [1.0, 1.055], {
    extrapolateRight: "clamp",
  });
  const titlePop = spring({
    frame,
    fps,
    config: { damping: 13, stiffness: 180 },
  });
  const badgePop = spring({
    frame: Math.max(0, frame - 6),
    fps,
    config: { damping: 14, stiffness: 190 },
  });

  return (
    <PaperBackground themeKey={scene.theme}>
      <AbsoluteFill
        style={{
          transform: `scale(${camScale})`,
          padding: "170px 64px 310px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "space-between",
          textAlign: "center",
        }}
      >
        {/* Top editorial eyebrow pill */}
        {scene.eyebrow && (
          <div
            style={{
              backgroundColor: theme.accent,
              color: theme.accentText,
              fontWeight: 800,
              fontSize: 30,
              padding: "12px 30px",
              borderRadius: 999,
              transform: `scale(${badgePop}) rotate(-1.5deg)`,
              boxShadow: "0 10px 24px rgba(0,0,0,0.3)",
            }}
          >
            {scene.eyebrow}
          </div>
        )}

        {/* Bold condensed editorial headline */}
        <div
          style={{
            color: theme.text,
            fontWeight: 900,
            fontSize: 92,
            lineHeight: 1.22,
            whiteSpace: "pre-line",
            textShadow: "0 10px 28px rgba(0,0,0,0.32)",
            transform: `translateY(${interpolate(titlePop, [0, 1], [48, 0])}px) scale(${interpolate(titlePop, [0, 1], [0.9, 1])})`,
          }}
        >
          {scene.headline}
        </div>

        {/* Die-cut engraving sticker with marching dotted highlight */}
        {scene.illustration && (
          <DottedHighlightBox label={scene.highlightLabel} delay={10}>
            <EngravingSticker
              src={scene.illustration}
              width={430}
              delay={4}
              baseRotate={-3}
              seed={1}
            />
          </DottedHighlightBox>
        )}

        {scene.subline && (
          <div
            style={{
              color: theme.mutedText,
              fontWeight: 700,
              fontSize: 34,
              opacity: interpolate(frame, [10, 22], [0, 1], {
                extrapolateRight: "clamp",
              }),
            }}
          >
            {scene.subline}
          </div>
        )}
      </AbsoluteFill>
    </PaperBackground>
  );
};

/**
 * Scene 2: Paper-Cut Contrast Split (Myth vs Reality / Polite Praise vs Real Payment).
 */
export const ContrastSplitScene: React.FC<{ scene: SceneSpec }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const theme = THEMES[scene.theme] ?? THEMES.burnt_orange;
  const items = scene.items ?? [];

  const headerIn = spring({
    frame,
    fps,
    config: { damping: 15, stiffness: 170 },
  });

  return (
    <PaperBackground themeKey={scene.theme}>
      <AbsoluteFill
        style={{
          padding: "175px 60px 320px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <div
          style={{
            textAlign: "center",
            transform: `translateY(${interpolate(headerIn, [0, 1], [35, 0])}px)`,
            opacity: headerIn,
          }}
        >
          {scene.eyebrow && (
            <div
              style={{
                color: theme.accent,
                fontWeight: 800,
                fontSize: 30,
                marginBottom: 10,
              }}
            >
              {scene.eyebrow}
            </div>
          )}
          <div
            style={{
              color: theme.text,
              fontWeight: 900,
              fontSize: 66,
              lineHeight: 1.25,
              whiteSpace: "pre-line",
            }}
          >
            {scene.headline}
          </div>
        </div>

        {/* Center sticker floating slightly behind/between cards */}
        {scene.illustration && (
          <div style={{ margin: "-20px 0" }}>
            <EngravingSticker
              src={scene.illustration}
              width={255}
              delay={6}
              baseRotate={4}
              seed={2}
            />
          </div>
        )}

        {/* Two stacked tactile paper-cut cards */}
        <div
          style={{
            width: "100%",
            display: "flex",
            flexDirection: "column",
            gap: 30,
          }}
        >
          {items.map((item, idx) => {
            const cardDelay = idx === 0 ? 12 : 48;
            const pop = spring({
              frame: Math.max(0, frame - cardDelay),
              fps,
              config: { damping: 13, stiffness: 165 },
            });
            const wobble = paperWobble(frame, idx + 5);
            const baseRot = idx === 0 ? -1.4 : 1.3;
            const cardContent = (
              <div
                style={{
                  width: "100%",
                  backgroundColor: item.positive ? "#F6EFE2" : "#260914",
                  color: item.positive ? "#181412" : "#F5DCE4",
                  border: item.positive
                    ? "4px solid #E3B23C"
                    : "3px solid rgba(255, 110, 130, 0.5)",
                  borderRadius: 24,
                  padding: "28px 34px",
                  boxShadow: "0 18px 34px rgba(0,0,0,0.4)",
                  display: "flex",
                  flexDirection: "column",
                  gap: 10,
                }}
              >
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                  }}
                >
                  <span style={{ fontWeight: 900, fontSize: 40 }}>
                    {item.title}
                  </span>
                  <span
                    style={{
                      backgroundColor: item.positive ? "#15803D" : "#DC2626",
                      color: "#FFFFFF",
                      fontWeight: 900,
                      fontSize: 26,
                      padding: "6px 18px",
                      borderRadius: 10,
                    }}
                  >
                    {item.badge}
                  </span>
                </div>
                <div
                  style={{
                    fontWeight: 700,
                    fontSize: 31,
                    opacity: 0.9,
                  }}
                >
                  {item.quote}
                </div>
              </div>
            );

            return (
              <div
                key={idx}
                style={{
                  opacity: pop,
                  transform: `translateX(${interpolate(pop, [0, 1], [idx === 0 ? 120 : -120, 0])}px) rotate(${baseRot + wobble.rot * 0.35}deg)`,
                }}
              >
                {item.positive ? (
                  <DottedHighlightBox
                    label={scene.positiveLabel || scene.highlightLabel || "معیار واقعی"}
                    color="#FFD60A"
                    delay={cardDelay + 8}
                    padding={14}
                  >
                    <div style={{ width: 880 }}>{cardContent}</div>
                  </DottedHighlightBox>
                ) : (
                  cardContent
                )}
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
    </PaperBackground>
  );
};

/**
 * Scene 3: Warm Cream Dot-Grid Editorial Explainer (Reference Image 3 aesthetic + animated market ring).
 */
export const StickerExplainerScene: React.FC<{ scene: SceneSpec }> = ({
  scene,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const theme = THEMES[scene.theme] ?? THEMES.burnt_orange;

  const circleExpand = spring({
    frame: Math.max(0, frame - 8),
    fps,
    config: { damping: 14, stiffness: 120 },
  });
  const innerRing = spring({
    frame: Math.max(0, frame - 55),
    fps,
    config: { damping: 12, stiffness: 160 },
  });
  const titleIn = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 170 },
  });

  return (
    <PaperBackground themeKey={scene.theme}>
      <AbsoluteFill
        style={{
          padding: "175px 64px 310px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "space-between",
          textAlign: "center",
        }}
      >
        <div
          style={{
            transform: `translateY(${interpolate(titleIn, [0, 1], [40, 0])}px)`,
            opacity: titleIn,
          }}
        >
          {scene.englishTag && (
            <div
              style={{
                display: "inline-block",
                backgroundColor: "#1C1917",
                color: "#F4EFE6",
                fontWeight: 900,
                fontSize: 28,
                letterSpacing: "0.1em",
                padding: "8px 24px",
                borderRadius: 10,
                marginBottom: 16,
              }}
            >
              {scene.englishTag}
            </div>
          )}
          <div
            style={{
              color: theme.text,
              fontWeight: 900,
              fontSize: 78,
              lineHeight: 1.2,
              whiteSpace: "pre-line",
            }}
          >
            {scene.headline}
          </div>
          {scene.subline && (
            <div
              style={{
                color: theme.accent,
                fontWeight: 800,
                fontSize: 38,
                marginTop: 12,
              }}
            >
              {scene.subline}
            </div>
          )}
        </div>

        {/* Layered editorial cutout circles (opt-in) or clean framed engraving sticker */}
        {scene.outerRingLabel || scene.showRings ? (
          <div
            style={{
              position: "relative",
              width: 680,
              height: 680,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            {/* Outer bold blue editorial cutout circle */}
            <div
              style={{
                position: "absolute",
                width: 630,
                height: 630,
                borderRadius: "50%",
                backgroundColor: "#2196C4",
                border: "12px solid #FFFDF9",
                boxShadow: "0 20px 40px rgba(28, 25, 23, 0.22)",
                transform: `scale(${circleExpand})`,
              }}
            />

            {/* Label for outer circle */}
            {scene.outerRingLabel && (
              <div
                style={{
                  position: "absolute",
                  top: 32,
                  backgroundColor: "#1C1917",
                  color: "#FFFDF9",
                  fontWeight: 800,
                  fontSize: 26,
                  padding: "8px 20px",
                  borderRadius: 999,
                  opacity: circleExpand,
                }}
              >
                {scene.outerRingLabel}
              </div>
            )}

            {/* Floating orange accent dot */}
            <div
              style={{
                position: "absolute",
                right: 20,
                bottom: 90,
                width: 96,
                height: 96,
                borderRadius: "50%",
                backgroundColor: "#E05A2B",
                opacity: circleExpand,
                transform: `scale(${circleExpand})`,
                boxShadow: "0 10px 24px rgba(224,90,43,0.4)",
              }}
            />

            {/* Inner realistic accessible share circle */}
            <div
              style={{
                position: "absolute",
                width: 390,
                height: 390,
                borderRadius: "50%",
                backgroundColor: "#E05A2B",
                border: "8px dashed #FFFDF9",
                transform: `scale(${innerRing})`,
                opacity: innerRing,
              }}
            />

            {scene.illustration && (
              <EngravingSticker
                src={scene.illustration}
                width={400}
                delay={12}
                baseRotate={-2}
                seed={3}
              />
            )}
          </div>
        ) : (
          scene.illustration && (
            <DottedHighlightBox
              label={scene.highlightLabel}
              color={theme.accent}
              delay={10}
              padding={28}
            >
              <EngravingSticker
                src={scene.illustration}
                width={440}
                delay={8}
                baseRotate={-2}
                seed={3}
              />
            </DottedHighlightBox>
          )
        )}
      </AbsoluteFill>
    </PaperBackground>
  );
};

/**
 * Scene 4: High-Contrast Crimson-Black Halftone Documentary (Direct homage to Tencent/Netflix MP4!).
 */
export const HalftoneCaseScene: React.FC<{ scene: SceneSpec }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = frame / fps;
  const bullets = scene.bullets ?? [];

  const camZoom = interpolate(frame, [0, scene.durationSec * fps], [1.0, 1.07], {
    extrapolateRight: "clamp",
  });
  const wmSlide = interpolate(frame, [0, 30], [100, 0], {
    extrapolateRight: "clamp",
  });

  const themeKey = THEMES[scene.theme] ? scene.theme : "crimson_halftone";

  return (
    <PaperBackground themeKey={themeKey}>
      {/* Giant dramatic red watermark behind content (like the Netflix N!) */}
      {scene.watermark && (
        <div
          style={{
            position: "absolute",
            top: 230,
            left: -40,
            right: -40,
            textAlign: "center",
            fontSize: 220,
            fontWeight: 900,
            color: "rgba(225, 29, 36, 0.24)",
            lineHeight: 0.95,
            transform: `translateX(${wmSlide}px) scale(${camZoom})`,
            userSelect: "none",
            pointerEvents: "none",
          }}
        >
          {scene.watermark}
        </div>
      )}

      <AbsoluteFill
        style={{
          padding: "180px 60px 330px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <div style={{ textAlign: "center" }}>
          {scene.eyebrow && (
            <div
              style={{
                display: "inline-block",
                backgroundColor: "#E11D24",
                color: "#FFFFFF",
                fontWeight: 900,
                fontSize: 28,
                padding: "8px 24px",
                borderRadius: 8,
                marginBottom: 16,
              }}
            >
              {scene.eyebrow}
            </div>
          )}
          <div
            style={{
              color: "#FAF7F2",
              fontWeight: 900,
              fontSize: 72,
              lineHeight: 1.22,
              textShadow: "0 12px 30px rgba(0,0,0,0.7)",
            }}
          >
            {scene.headline}
          </div>
        </div>

        {/* Glowing dotted documentary frame revealing the real-world constraints in sync with audio */}
        <DottedHighlightBox
          label={scene.highlightLabel || "نکات کلیدی"}
          color="#FFD60A"
          delay={6}
          padding={30}
        >
          <div
            style={{
              width: 840,
              backgroundColor: "rgba(15, 15, 20, 0.86)",
              borderRadius: 20,
              padding: "34px 36px",
              display: "flex",
              flexDirection: "column",
              gap: 24,
            }}
          >
            {bullets.map((b, i) => {
              const active = sec >= b.appearAtSec;
              const localF = Math.max(0, Math.round((sec - b.appearAtSec) * fps));
              const pop = active
                ? spring({
                    frame: localF,
                    fps,
                    config: { damping: 13, stiffness: 200 },
                  })
                : 0;
              return (
                <div
                  key={i}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 22,
                    padding: "20px 24px",
                    borderRadius: 16,
                    backgroundColor: active
                      ? "rgba(225, 29, 36, 0.22)"
                      : "rgba(255,255,255,0.04)",
                    border: active
                      ? "2px solid #E11D24"
                      : "2px solid rgba(255,255,255,0.08)",
                    opacity: active ? 1 : 0.28,
                    transform: `translateX(${interpolate(pop, [0, 1], [40, 0])}px) scale(${interpolate(pop, [0, 1], [0.94, 1])})`,
                  }}
                >
                  <div
                    style={{
                      width: 66,
                      height: 66,
                      borderRadius: 14,
                      backgroundColor: active ? "#FFD60A" : "#27272A",
                      color: active ? "#0B0B0E" : "#71717A",
                      fontWeight: 900,
                      fontSize: 32,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      flexShrink: 0,
                    }}
                  >
                    {b.num}
                  </div>
                  <div
                    style={{
                      color: "#FAF7F2",
                      fontWeight: 800,
                      fontSize: 38,
                    }}
                  >
                    {b.label}
                  </div>
                </div>
              );
            })}
          </div>
        </DottedHighlightBox>

        {scene.subline && (
          <div
            style={{
              color: "#FCA5A5",
              fontWeight: 800,
              fontSize: 34,
              textAlign: "center",
            }}
          >
            {scene.subline}
          </div>
        )}
      </AbsoluteFill>
    </PaperBackground>
  );
};

/**
 * Scene 5: Signature Bizy Podcast Bridge Outro (Drives Instagram viewers directly to Castbox).
 */
export const PodcastBridgeScene: React.FC<{ scene: SceneSpec }> = ({
  scene,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const theme = THEMES[scene.theme] ?? THEMES.burnt_orange;

  const cardPop = spring({
    frame,
    fps,
    config: { damping: 13, stiffness: 160 },
  });

  const bars = Array.from({ length: 19 }, (_, idx) => {
    const h =
      26 +
      Math.abs(Math.sin(frame * 0.24 + idx * 0.65)) * 78 *
        (1 - Math.abs(idx - 9) / 11);
    return h;
  });

  return (
    <PaperBackground themeKey={scene.theme}>
      <AbsoluteFill
        style={{
          padding: "200px 64px 200px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 44,
          textAlign: "center",
        }}
      >
        {/* Podcast waveform badge */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            gap: 10,
            height: 120,
            padding: "0 36px",
            backgroundColor: "#141210",
            borderRadius: 28,
            border: "3px solid #F6EFE2",
            transform: `scale(${cardPop})`,
            boxShadow: "0 20px 44px rgba(0,0,0,0.42)",
          }}
        >
          {bars.map((h, i) => (
            <div
              key={i}
              style={{
                width: 11,
                height: h,
                borderRadius: 99,
                backgroundColor: i % 3 === 0 ? "#FFD60A" : "#F6EFE2",
              }}
            />
          ))}
        </div>

        <div
          style={{
            color: theme.text,
            fontWeight: 900,
            fontSize: 78,
            lineHeight: 1.25,
            whiteSpace: "pre-line",
            transform: `scale(${cardPop})`,
          }}
        >
          {scene.headline}
        </div>

        {scene.episodeBadge && (
          <div
            style={{
              backgroundColor: "#F6EFE2",
              color: "#161412",
              fontWeight: 900,
              fontSize: 36,
              padding: "24px 40px",
              borderRadius: 22,
              border: "4px solid #161412",
              boxShadow: "0 16px 32px rgba(0,0,0,0.35)",
              transform: `rotate(-1.2deg) scale(${cardPop})`,
              maxWidth: 880,
            }}
          >
            {scene.episodeBadge}
          </div>
        )}

        {scene.ctaText && (
          <div
            style={{
              backgroundColor: "#141210",
              color: "#FFD60A",
              fontWeight: 900,
              fontSize: 36,
              padding: "18px 44px",
              borderRadius: 999,
              boxShadow: "0 12px 26px rgba(0,0,0,0.4)",
            }}
          >
            {scene.ctaText}
          </div>
        )}
      </AbsoluteFill>
    </PaperBackground>
  );
};
