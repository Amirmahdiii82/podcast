"""Generate Remotion-ready JSON storyboards and render isolated Reel folders locally."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from bizy.core.config import BizyConfig
from bizy.core.openrouter import OpenRouter
from . import prompts


def build_storyboard(
    client: OpenRouter,
    cfg: BizyConfig,
    reel: dict,
    *,
    duration_sec: float = 45.0,
    audio_file: str = "reel/audio/voiceover.mp3",
) -> dict:
    prompt = prompts.STORYBOARD_PROMPT.format(
        reel_id=reel.get("id", "reel-01"),
        title=reel.get("title", ""),
        duration_sec=round(duration_sec, 2),
        total_frames=int(round(duration_sec * 30)),
        audio_file=audio_file,
        reel_json=json.dumps(reel, ensure_ascii=False, indent=2),
    )
    return client.chat_json(cfg.reel_model, [{"role": "user", "content": prompt}], temperature=0.5, max_tokens=8000)


def render_reel_folder(video_dir: Path, reel_dir: Path) -> Path:
    """Render an isolated content/reels/<slug>/ folder into <slug>/final.mp4."""
    cmd = ["node", "scripts/render-reel.mjs", str(reel_dir.resolve())]
    r = subprocess.run(cmd, cwd=str(video_dir), text=True)
    if r.returncode != 0:
        raise RuntimeError(f"Remotion render failed with exit code {r.returncode}")
    return reel_dir / "final.mp4"
