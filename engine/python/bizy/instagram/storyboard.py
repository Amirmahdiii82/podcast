"""Generate Remotion-ready JSON storyboards, synthesize Reel voiceovers, and render locally."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from bizy.core.config import BizyConfig
from bizy.core.openrouter import PCM_BYTES_PER_SEC, OpenRouter
from bizy.podcast.audio import (
    _silence,
    _trim,
    apply_pronounce,
    encode_pcm,
    split_text,
)
from bizy.podcast.writer import clean_for_tts
from . import prompts

VALID_SCENE_TYPES = {
    "hook_title",
    "contrast_split",
    "sticker_explainer",
    "halftone_case",
    "podcast_bridge",
}
VALID_THEMES = {"burnt_orange", "deep_burgundy", "warm_cream", "crimson_halftone"}
VALID_SFX = {"paper_snap", "whoosh", "pop", "ding", "none"}
REEL_VOICE_STYLE = "energetic, warm, clear Persian storyteller"


def synthesize_voiceover(
    client: OpenRouter,
    cfg: BizyConfig,
    script: str,
    out_mp3: Path,
    *,
    title: str = "Bizy Reel",
) -> float:
    """Synthesize a Reel voiceover MP3 via OpenRouter TTS and return its duration in seconds."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found (install ffmpeg to encode reel voiceover)")
    cleaned = clean_for_tts(apply_pronounce(script, cfg.pronounce))
    if not cleaned:
        raise ValueError("Reel voiceover_script is empty after cleaning")

    chunks = split_text(cleaned)
    tts_model = getattr(cfg, "reel_tts_model", cfg.tts_model)
    style = REEL_VOICE_STYLE if (cfg.use_style and "gemini" in tts_model.lower()) else None
    buf = bytearray()
    for i, chunk in enumerate(chunks):
        if i > 0:
            buf += _silence(0.14)
        pcm = client.tts(tts_model, chunk, cfg.reel_voice, style)
        buf += _trim(pcm)

    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    encode_pcm(
        bytes(buf),
        out_mp3,
        title=title,
        album=cfg.podcast_name,
        track=1,
        bitrate=cfg.bitrate,
    )
    return round(len(buf) / PCM_BYTES_PER_SEC, 2)


def normalize_storyboard(
    sb: dict,
    *,
    reel_id: str,
    title: str,
    duration_sec: float,
    audio_file: str,
) -> dict:
    """Ensure LLM-generated storyboard conforms strictly to Remotion BizyReelSpec."""
    out = dict(sb)
    out["id"] = str(out.get("id") or reel_id)
    out["title"] = str(out.get("title") or title)
    out["fps"] = int(out.get("fps") or 30)
    out["width"] = int(out.get("width") or 1080)
    out["height"] = int(out.get("height") or 1920)
    out["audioFile"] = audio_file
    out.setdefault("bedFile", "audio/editorial_bed.mp3")
    out.setdefault("brandTag", "BIZY • بیزی")

    raw_scenes = out.get("scenes") or []
    scenes: list[dict] = []
    for s in raw_scenes:
        if not isinstance(s, dict):
            continue
        scene = dict(s)
        if scene.get("type") not in VALID_SCENE_TYPES:
            scene["type"] = "sticker_explainer"
        if scene.get("theme") not in VALID_THEMES:
            scene["theme"] = "burnt_orange"
        if scene.get("sfx") not in VALID_SFX:
            scene["sfx"] = "none"
        try:
            scene["durationSec"] = max(1.5, float(scene.get("durationSec") or 4.0))
        except (TypeError, ValueError):
            scene["durationSec"] = 4.0
        ill = str(scene.get("illustration") or "").strip().lstrip("./")
        if ill:
            scene["illustration"] = ill if ill.startswith("reel/") else f"reel/{ill}"
        scenes.append(scene)

    if scenes and duration_sec > 0:
        total = sum(s["durationSec"] for s in scenes)
        if total > 0 and abs(total - duration_sec) > 1.5:
            scale = duration_sec / total
            for s in scenes:
                s["durationSec"] = round(max(1.5, s["durationSec"] * scale), 2)

    out["scenes"] = scenes
    out["captions"] = [
        c for c in (out.get("captions") or []) if isinstance(c, dict) and c.get("text")
    ]
    return out


def build_storyboard(
    client: OpenRouter,
    cfg: BizyConfig,
    reel: dict,
    *,
    duration_sec: float = 45.0,
    audio_file: str = "reel/audio/voiceover.mp3",
) -> dict:
    reel_id = str(reel.get("id", "reel-01"))
    title = str(reel.get("title", ""))
    prompt = prompts.STORYBOARD_PROMPT.format(
        reel_id=reel_id,
        title=title,
        duration_sec=round(duration_sec, 2),
        total_frames=int(round(duration_sec * 30)),
        audio_file=audio_file,
        reel_json=json.dumps(reel, ensure_ascii=False, indent=2),
    )
    raw = client.chat_json(
        cfg.reel_model,
        [{"role": "user", "content": prompt}],
        temperature=0.5,
        max_tokens=8000,
    )
    return normalize_storyboard(
        raw,
        reel_id=reel_id,
        title=title,
        duration_sec=duration_sec,
        audio_file=audio_file,
    )


def render_reel_folder(
    video_dir: Path,
    reel_dir: Path,
    output_path: Path | None = None,
) -> Path:
    """Render an isolated content/reels/<slug>/ folder into <slug>/final.mp4 (or custom output)."""
    cmd = ["node", "scripts/render-reel.mjs", str(reel_dir.resolve())]
    if output_path is not None:
        cmd.append(f"--out={output_path.resolve()}")
    r = subprocess.run(cmd, cwd=str(video_dir), text=True)
    if r.returncode != 0:
        raise RuntimeError(f"Remotion render failed with exit code {r.returncode}")
    return output_path or (reel_dir / "final.mp4")
