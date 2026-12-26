"""Two-stage Podcast Writers' Room: Model-B draft + Spoken Persian Polish pass."""

from __future__ import annotations

import json
import re
from pathlib import Path

from bizy.core.config import BizyConfig
from bizy.core.openrouter import OpenRouter
from bizy.knowledge.extract import pages_text
from . import prompts

WORDS_PER_MIN = 135
CHARS_PER_WORD = 5.5


def write_episode(
    client: OpenRouter,
    cfg: BizyConfig,
    kb: dict,
    pages: list[dict],
    ep_idx: int,
    prev_episode: dict | None = None,
    *,
    skip_polish: bool = False,
) -> dict:
    active = [e for e in kb["episodes"] if not e.get("skip")]
    ep = active[ep_idx]
    total = len(active)
    target_words = int(ep.get("target_words") or round(cfg.episode_minutes * WORDS_PER_MIN))

    source = pages_text(pages, ep["start_page"], ep["end_page"])
    # Trim extremely huge sections gracefully to avoid bloated textbook recitation
    source_words = source.split()
    if len(source_words) > cfg.chunk_words * 4:
        source = " ".join(source_words[: cfg.chunk_words * 4])

    course_num = kb.get("course_number")
    course_label = f"فصل {course_num} — " if course_num else ""
    prev_note = (
        f"PREVIOUS EPISODE RECAP (mention only naturally in 1 short sentence): «{active[ep_idx - 1]['title']}» — {prev_episode.get('recap', '')}"
        if ep_idx > 0 and prev_episode
        else "This is Episode 1 of this course: open with a sharp relatable hook, briefly introduce the hosts and why this course matters to someone starting from zero."
    )
    next_note = (
        f"CLOSING: Land one unforgettable 1-sentence takeaway and tease Episode {ep_idx + 2} («{active[ep_idx + 1]['title']}»)."
        if ep_idx + 1 < total
        else "CLOSING: This is the final episode of the course — land a crisp 3-point mental checklist for the whole course and a warm goodbye."
    )
    extra = f"EXTRA USER INSTRUCTIONS:\n{cfg.instructions}" if cfg.instructions else ""

    system = prompts.SYSTEM_DRAFT.format(guide=cfg.guide_name, skeptic=cfg.skeptic_name)
    user = prompts.EPISODE_USER.format(
        podcast_name=cfg.podcast_name,
        podcast_about=cfg.podcast_about,
        course_label=course_label,
        course_title=kb.get("title", ""),
        index=ep_idx + 1,
        total=total,
        title=ep["title"],
        hook_question=ep.get("hook_question", ""),
        real_world_case=ep.get("real_world_case", ""),
        takeaways=json.dumps(ep.get("key_takeaways") or [], ensure_ascii=False),
        prev_note=prev_note,
        next_note=next_note,
        target_words=target_words,
        extra_instructions=extra,
        source=source,
    )

    draft = client.chat_json(
        cfg.script_model,
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0.85,
        max_tokens=16000,
    )

    final_data = draft
    if not skip_polish:
        print("     polishing into natural spoken Persian...")
        polished = client.chat_json(
            cfg.polish_model,
            [
                {"role": "system", "content": prompts.POLISH_SYSTEM},
                {
                    "role": "user",
                    "content": prompts.POLISH_USER.format(
                        podcast_name=cfg.podcast_name,
                        guide=cfg.guide_name,
                        skeptic=cfg.skeptic_name,
                        draft_json=json.dumps(draft, ensure_ascii=False),
                    ),
                },
            ],
            temperature=0.6,
            max_tokens=16000,
        )
        if polished.get("turns"):
            final_data = polished

    turns = _clean_turns(final_data.get("turns") or [])
    if not turns:
        raise RuntimeError("Model returned an empty podcast script")

    return {
        "index": ep_idx + 1,
        "title": str(final_data.get("title") or ep["title"]).strip(),
        "hook_question": ep.get("hook_question", ""),
        "pages": [ep["start_page"], ep["end_page"]],
        "target_words": target_words,
        "words": sum(len(t["text"].split()) for t in turns),
        "recap": str(final_data.get("recap") or "").strip(),
        "intro_end": _extract_intro_end(turns),
        "turns": turns,
    }


def _clean_turns(raw_turns: list[dict]) -> list[dict]:
    allowed = {"guide", "skeptic"}
    out: list[dict] = []
    for t in raw_turns:
        text = clean_for_tts(str(t.get("text", "")))
        if not text:
            continue
        speaker = t.get("speaker") if t.get("speaker") in allowed else "guide"
        try:
            pause = max(0.10, min(0.75, float(t.get("pause_after", 0.26))))
        except (TypeError, ValueError):
            pause = 0.26
        turn: dict = {
            "speaker": speaker,
            "text": text,
            "style": str(t.get("style", "warm and conversational"))[:60],
            "pause_after": pause,
        }
        if t.get("intro") is True:
            turn["intro"] = True
        if t.get("break") is True and out and not out[-1].get("break"):
            turn["break"] = True
        out.append(turn)
    return out


def _extract_intro_end(turns: list[dict]) -> int | None:
    n = 0
    while n < len(turns) and turns[n].pop("intro", False):
        n += 1
    for t in turns[n:]:
        t.pop("intro", None)
    return n or None


def clean_for_tts(text: str) -> str:
    text = text.replace("ي", "ی").replace("ك", "ک")
    text = re.sub(r"[*_#`>|]+", "", text)
    text = re.sub(r"\[[^\]]{0,40}\]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def write_transcript_md(path: Path, kb: dict, episodes: list[dict], names: dict[str, str]) -> None:
    lines = [f"# {kb.get('title', '')}", "", kb.get("big_picture", ""), ""]
    for ep in episodes:
        lines += [f"## قسمت {ep['index']} — {ep['title']}", ""]
        if ep.get("hook_question"):
            lines += [f"> قلاب قسمت: {ep['hook_question']}", ""]
        for t in ep["turns"]:
            if t.get("break"):
                lines.append("*〰 افکت گذر*\n")
            lines.append(f"**{names.get(t['speaker'], t['speaker'])}:** {t['text']}\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
