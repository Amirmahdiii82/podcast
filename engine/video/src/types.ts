export type ThemeKey =
  | "burnt_orange"
  | "deep_burgundy"
  | "warm_cream"
  | "crimson_halftone";

export type SfxCue = "paper_snap" | "whoosh" | "pop" | "ding" | "none";

export interface CaptionChunk {
  startSec: number;
  endSec: number;
  text: string;
  emphasis?: string;
}

export interface ContrastItem {
  badge: string;
  title: string;
  quote: string;
  positive: boolean;
}

export interface BulletPoint {
  num: string;
  label: string;
  appearAtSec: number;
}

export interface SceneSpec {
  type:
    | "hook_title"
    | "contrast_split"
    | "sticker_explainer"
    | "halftone_case"
    | "podcast_bridge";
  durationSec: number;
  theme: ThemeKey;
  sfx?: SfxCue;
  eyebrow?: string;
  headline: string;
  subline?: string;
  watermark?: string;
  illustration?: string;
  highlightLabel?: string;
  positiveLabel?: string;
  outerRingLabel?: string;
  showRings?: boolean;
  englishTag?: string;
  items?: ContrastItem[];
  bullets?: BulletPoint[];
  episodeBadge?: string;
  ctaText?: string;
}

export type BizyReelSpec = {
  id: string;
  title: string;
  fps: number;
  width: number;
  height: number;
  audioFile: string;
  bedFile?: string;
  brandTag: string;
  subtitleTag?: string;
  scenes: SceneSpec[];
  captions: CaptionChunk[];
};
