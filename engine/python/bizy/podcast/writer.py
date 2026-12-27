"""Three-stage Podcast Writers' Room: Model-B Draft -> Coverage Audit -> Spoken Persian Polish."""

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


def _episode_chunk_notes(kb: dict, start_page: int, end_page: int) -> list[dict]:
    notes: list[dict] = []
    for chunk in kb.get("chunk_notes") or []:
        cs = int(chunk.get("start_page") or 0)
        ce = int(chunk.get("end_page") or 0)
        if ce >= start_page and cs <= end_page:
            for pt in chunk.get("key_points") or []:
                p = int(pt.get("page") or start_page)
                if start_page <= p <= end_page:
                    notes.append(pt)
    return notes


def write_episode(
    client: OpenRouter,
    cfg: BizyConfig,
    kb: dict,
    pages: list[dict],
    ep_idx: int,
    prev_episode: dict | None = None,
    *,
    skip_coverage: bool = False,
    skip_polish: bool = False,
) -> dict:
    active = [e for e in kb["episodes"] if not e.get("skip")]
    ep = active[ep_idx]
    total = len(active)
    target_words = int(ep.get("target_words") or round(cfg.episode_minutes * WORDS_PER_MIN))

    source = pages_text(pages, ep["start_page"], ep["end_page"])
    chunk_pts = _episode_chunk_notes(kb, ep["start_page"], ep["end_page"])
    required_points = list(ep.get("required_points") or [])
    if chunk_pts and not required_points:
        required_points = [f"{p.get('topic', '')}: {p.get('detail', '')}" for p in chunk_pts]

    # Trim extremely huge raw sections gracefully while preserving full Map-extracted chunk notes
    source_words = source.split()
    max_source_words = cfg.chunk_words * 4
    if len(source_words) > max_source_words:
        print(
            f"  ! warning: section p{ep['start_page']}-{ep['end_page']} has {len(source_words)} words; "
            f"trimming raw text to {max_source_words} words (all structured Map notes preserved)"
        )
        source = " ".join(source_words[:max_source_words])
        if chunk_pts:
            source += "\n\n[STRUCTURED MAP NOTES FOR FULL SECTION]\n" + json.dumps(
                chunk_pts, ensure_ascii=False
            )

    course_num = kb.get("course_number")
    course_label = f"فصل {course_num} — " if course_num else ""
    brand_name = cfg.podcast_name.strip()
    brand_intro = f"«{brand_name}» podcast" if brand_name else "this Persian MBA & business podcast"
    if brand_name:
        brand_anchor_rule = (
            f"Weave ONE brief, natural welcome (`اینجا {brand_name}، من {cfg.guide_name}م و کنار {cfg.skeptic_name}...`) "
            "seamlessly into the flow — never breaking character or resetting the scene."
        )
    else:
        brand_anchor_rule = (
            f"Do NOT invent or state a podcast title (the show name is not finalized yet); simply have "
            f"{cfg.guide_name} and {cfg.skeptic_name} welcome listeners warmly by their own names and state the episode's topic."
        )
    if cfg.sponsor.strip():
        sponsor_opening_rule = (
            "A pre-recorded sponsor message will be inserted right after the opening welcome. "
            "Mark those first 2–3 welcome turns with `\"intro\": true` and end them cleanly before the first story/case (never mention the sponsor yourself)."
        )
    else:
        sponsor_opening_rule = "Move straight into the first story/case with `\"intro\": false` on all turns."

    prev_note = (
        f"PREVIOUS EPISODE RECAP (mention only naturally in 1 short sentence): «{active[ep_idx - 1]['title']}» — {prev_episode.get('recap', '')}"
        if ep_idx > 0 and prev_episode
        else "This is Episode 1 of this course: open smoothly with one real-world curiosity hook, weave a single brief natural welcome (no awkward double-intro, no syllabus checklist, no persona-reciting), and flow straight into the episode's first case."
    )
    next_note = (
        f"CLOSING: Land one unforgettable 1-sentence takeaway and tease Episode {ep_idx + 2} («{active[ep_idx + 1]['title']}»)."
        if ep_idx + 1 < total
        else "CLOSING: This is the final episode of the course — land a crisp 3-point mental checklist for the whole course and a warm goodbye."
    )
    extra = f"EXTRA USER INSTRUCTIONS:\n{cfg.instructions}" if cfg.instructions else ""

    system = prompts.SYSTEM_DRAFT.format(
        guide=cfg.guide_name,
        skeptic=cfg.skeptic_name,
        brand_intro=brand_intro,
        brand_anchor_rule=brand_anchor_rule,
        sponsor_opening_rule=sponsor_opening_rule,
    )
    user = prompts.EPISODE_USER.format(
        podcast_name=brand_name or "(نام پادکست هنوز نهایی نشده — نامی ذکر نکن)",
        podcast_about=cfg.podcast_about,
        course_label=course_label,
        course_title=kb.get("title", ""),
        index=ep_idx + 1,
        total=total,
        title=ep["title"],
        hook_question=ep.get("hook_question", ""),
        real_world_case=ep.get("real_world_case", ""),
        takeaways=json.dumps(ep.get("key_takeaways") or [], ensure_ascii=False),
        required_points=json.dumps(required_points, ensure_ascii=False),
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
    if not skip_coverage:
        print(f"     auditing booklet coverage with {cfg.coverage_model}...")
        audit = client.chat_json(
            cfg.coverage_model,
            [
                {"role": "system", "content": prompts.COVERAGE_SYSTEM.format(brand_intro=brand_intro)},
                {
                    "role": "user",
                    "content": prompts.COVERAGE_USER.format(
                        podcast_name=brand_name or "(بدون نام)",
                        guide=cfg.guide_name,
                        skeptic=cfg.skeptic_name,
                        required_points=json.dumps(required_points, ensure_ascii=False),
                        source=source,
                        draft_json=json.dumps(draft, ensure_ascii=False),
                    ),
                },
            ],
            temperature=0.3,
            max_tokens=16000,
        )
        missed = audit.get("missing_points") or []
        if not audit.get("complete", True) and audit.get("turns"):
            print(f"     ✓ coverage audit patched {len(missed)} missed point(s)")
            final_data = {
                "title": audit.get("title") or draft.get("title"),
                "turns": audit["turns"],
                "recap": audit.get("recap") or draft.get("recap"),
            }
        else:
            print("     ✓ coverage audit: 100% of required points covered")

    if not skip_polish:
        print(f"     polishing into natural spoken Persian with {cfg.polish_model}...")
        polished = client.chat_json(
            cfg.polish_model,
            [
                {"role": "system", "content": prompts.POLISH_SYSTEM.format(brand_intro=brand_intro)},
                {
                    "role": "user",
                    "content": prompts.POLISH_USER.format(
                        podcast_name=brand_name or "(بدون نام)",
                        guide=cfg.guide_name,
                        skeptic=cfg.skeptic_name,
                        draft_json=json.dumps(final_data, ensure_ascii=False),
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
    calm_styles = set(prompts.ALLOWED_STYLES)
    out: list[dict] = []
    for t in raw_turns:
        text = clean_for_tts(str(t.get("text", "")))
        if not text:
            continue
        speaker = t.get("speaker") if t.get("speaker") in allowed else "guide"
        try:
            pause = max(0.22, min(0.75, float(t.get("pause_after", 0.34))))
        except (TypeError, ValueError):
            pause = 0.34
        raw_style = str(t.get("style", "")).strip()
        style = raw_style if raw_style in calm_styles else (
            "calm and explanatory" if speaker == "guide" else "curious and thoughtful"
        )
        turn: dict = {
            "speaker": speaker,
            "text": text,
            "style": style,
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
