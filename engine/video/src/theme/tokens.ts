import { staticFile } from "remotion";
import type { ThemeKey } from "../types";

export interface ThemeTokens {
  bg: string;
  bgSecondary: string;
  text: string;
  mutedText: string;
  accent: string;
  accentText: string;
  cardBg: string;
  cardBorder: string;
  dotGrid: boolean;
  halftone: boolean;
}

export const THEMES: Record<ThemeKey, ThemeTokens> = {
  burnt_orange: {
    bg: "#D9480F",
    bgSecondary: "#B83808",
    text: "#F6EFE2",
    mutedText: "#FFE2C8",
    accent: "#161412",
    accentText: "#F6EFE2",
    cardBg: "#F6EFE2",
    cardBorder: "#161412",
    dotGrid: false,
    halftone: false,
  },
  deep_burgundy: {
    bg: "#480E23",
    bgSecondary: "#2F0816",
    text: "#F5EDE0",
    mutedText: "#E5B8C5",
    accent: "#E3B23C",
    accentText: "#161412",
    cardBg: "#F5EDE0",
    cardBorder: "#1D1518",
    dotGrid: false,
    halftone: false,
  },
  warm_cream: {
    bg: "#F4EFE6",
    bgSecondary: "#EAE1D2",
    text: "#1C1917",
    mutedText: "#57534E",
    accent: "#E05A2B",
    accentText: "#FFFDF9",
    cardBg: "#FFFDF9",
    cardBorder: "#1C1917",
    dotGrid: true,
    halftone: false,
  },
  crimson_halftone: {
    bg: "#0B0B0E",
    bgSecondary: "#C91A1A",
    text: "#FAF7F2",
    mutedText: "#FCA5A5",
    accent: "#E11D24",
    accentText: "#FFFFFF",
    cardBg: "#15151A",
    cardBorder: "#E11D24",
    dotGrid: false,
    halftone: true,
  },
};

export const FONT_FAMILY = "'Vazirmatn', system-ui, sans-serif";

export const FONT_FACE_CSS = `
@font-face {
  font-family: 'Vazirmatn';
  src: url('${staticFile("fonts/Vazirmatn-Regular.ttf")}') format('truetype');
  font-weight: 400;
  font-style: normal;
}
@font-face {
  font-family: 'Vazirmatn';
  src: url('${staticFile("fonts/Vazirmatn-Bold.ttf")}') format('truetype');
  font-weight: 700;
  font-style: normal;
}
@font-face {
  font-family: 'Vazirmatn';
  src: url('${staticFile("fonts/Vazirmatn-ExtraBold.ttf")}') format('truetype');
  font-weight: 800;
  font-style: normal;
}
@font-face {
  font-family: 'Vazirmatn';
  src: url('${staticFile("fonts/Vazirmatn-Black.ttf")}') format('truetype');
  font-weight: 900;
  font-style: normal;
}
`;

/**
 * Quantize a 30fps frame number to ~10–12fps stop-motion steps
 * for authentic hand-crafted paper-cut collage motion.
 */
export function steppedFrame(frame: number, step = 3): number {
  return Math.floor(frame / step);
}

/** Deterministic subtle stop-motion wobble (rotation & translation). */
export function paperWobble(frame: number, seed = 1) {
  const s = steppedFrame(frame, 4) + seed * 17;
  const rot = Math.sin(s * 2.3) * 1.4;
  const dx = Math.cos(s * 1.7) * 2.5;
  const dy = Math.sin(s * 3.1) * 2.5;
  return { rot, dx, dy };
}
