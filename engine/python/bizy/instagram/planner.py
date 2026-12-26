"""Plan and script a batch of Instagram Reels directly from a course Knowledge Base."""

from __future__ import annotations

import json
from pathlib import Path

from bizy.core.config import BizyConfig
from bizy.core.openrouter import OpenRouter
from . import prompts


def plan_reels(client: OpenRouter, cfg: BizyConfig, kb: dict, *, count: int | None = None) -> dict:
    n = count or cfg.reel_count
    prompt = prompts.REEL_PLAN_PROMPT.format(
        count=n,
        course_title=kb.get("title", ""),
        knowledge_json=json.dumps(kb, ensure_ascii=False, indent=2),
    )
    return client.chat_json(cfg.reel_model, [{"role": "user", "content": prompt}], temperature=0.8, max_tokens=12000)


def write_reels_markdown(path: Path, plan: dict) -> None:
    lines = [f"# برنامه ریلز اینستاگرام — {plan.get('course_title', '')}", ""]
    for i, r in enumerate(plan.get("reels", []), 1):
        lines += [
            f"## {i}. {r.get('title', '')} (`{r.get('format')}` · `{r.get('mood')}`)",
            "",
            f"- **قلاب ۳ ثانیه اول:** {r.get('hook_3s', '')}",
            f"- **پل به پادکست:** قسمت {r.get('podcast_bridge_episode', 1)} ({r.get('podcast_cta', '')})",
            "",
            "### متن گوینده",
            r.get("voiceover_script", ""),
            "",
            "### کپشن اینستاگرام",
            r.get("caption_instagram", ""),
            "",
            "### پیشنهاد استیکرهای گراوور",
            *[f"- {p}" for p in r.get("illustration_prompts") or []],
            "",
        ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
