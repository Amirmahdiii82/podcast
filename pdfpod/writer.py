"""Outline + per-section dialogue scripts."""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import prompts
from .extract import pages_text
from .openrouter import OpenRouter

WORDS_PER_MIN = 130     # comfortable Persian speech rate
CHARS_PER_WORD = 5.6    # Persian incl. spaces, for audio-length estimates
MIN_SECTION_WORDS = 220


def make_outline(client: OpenRouter, model: str, extracted: dict) -> dict:
    pages = extracted["pages"]
    n = extracted["page_count"]
    toc = extracted["toc"]
    toc_note = ("Its table of contents: " + "; ".join(
        f"{'  ' * (t['level'] - 1)}{t['title']} (p{t['page']})" for t in toc)
        if toc else "It has no embedded table of contents; infer structure from headings.")
    prompt = prompts.OUTLINE.format(
        page_count=n, toc_note=toc_note,
        min_sections=max(2, min(4, n // 6)), max_sections=max(3, min(12, n // 3)),
        document=pages_text(pages, 1, n))
    outline = client.chat_json(model, [{"role": "user", "content": prompt}], temperature=0.3)
    outline["sections"] = _fix_ranges(outline.get("sections") or [], n)
    return outline


def _fix_ranges(sections: list[dict], n: int) -> list[dict]:
    """Make page ranges ordered, contiguous and covering 1..n."""
    secs = sorted((s for s in sections if isinstance(s, dict)),
                  key=lambda s: int(s.get("start_page") or 1))
    if not secs:
        return [{"title": "کل متن", "start_page": 1, "end_page": n, "skip": False,
                 "weight": 2, "summary": "", "key_points": [], "explain": []}]
    for i, s in enumerate(secs):
        s["start_page"] = 1 if i == 0 else secs[i - 1]["end_page"] + 1
        nxt = int(secs[i + 1].get("start_page") or 0) - 1 if i + 1 < len(secs) else n
        s["end_page"] = max(s["start_page"], min(nxt, n))
        s.setdefault("skip", False)
        s["weight"] = min(3, max(1, int(s.get("weight") or 2)))
    secs = [s for s in secs if s["start_page"] <= n]
    secs[-1]["end_page"] = n
    return secs


def allocate_words(outline: dict, pages: list[dict], minutes: float) -> None:
    """Distribute the total spoken length over sections by size x weight."""
    active = [s for s in outline["sections"] if not s.get("skip")]
    total_words = minutes * WORDS_PER_MIN
    scores = []
    for s in active:
        chars = len(pages_text(pages, s["start_page"], s["end_page"]))
        scores.append((chars ** 0.85) * (0.5 + 0.5 * s["weight"]))  # damp huge sections
    tot = sum(scores) or 1
    for s, sc in zip(active, scores):
        s["target_words"] = max(MIN_SECTION_WORDS, round(total_words * sc / tot / 10) * 10)


def default_minutes(page_count: int) -> float:
    return float(min(60, max(8, round(page_count * 0.8))))


def write_section(client: OpenRouter, model: str, cfg: dict, outline: dict,
                  pages: list[dict], idx: int, prev: dict | None) -> dict:
    active = [s for s in outline["sections"] if not s.get("skip")]
    sec = active[idx]
    total = len(active)

    if total == 1:
        position = prompts.POSITION_ONLY
    elif idx == 0:
        position = prompts.POSITION_FIRST
    else:
        tail = "\n".join(f"{t['speaker']}: {t['text']}" for t in (prev or {}).get("turns", [])[-3:])
        tpl = prompts.POSITION_LAST if idx == total - 1 else prompts.POSITION_MIDDLE
        position = tpl.format(prev_recap=(prev or {}).get("recap", ""), prev_tail=tail)

    if cfg["speakers"] == 2:
        cast = prompts.DUO_CAST.format(host=cfg["host_name"], cohost=cfg["cohost_name"])
    else:
        cast = prompts.SOLO_CAST.format(host=cfg["host_name"])

    outline_list = "\n".join(
        f"{i + 1}. {s['title']}" + ("   <- THIS PART" if i == idx else "")
        for i, s in enumerate(active))
    user = prompts.SECTION.format(
        cast=cast, podcast_name=cfg["podcast_name"], doc_title=outline.get("title", ""),
        one_line=outline.get("one_line", ""), big_picture=outline.get("big_picture", ""),
        index=idx + 1, total=total, outline_list=outline_list,
        title=sec["title"], start_page=sec["start_page"], end_page=sec["end_page"],
        summary=sec.get("summary", ""),
        key_points=json.dumps(sec.get("key_points", []), ensure_ascii=False),
        explain=json.dumps(sec.get("explain", []), ensure_ascii=False),
        position_note=position, words=sec["target_words"],
        source=pages_text(pages, sec["start_page"], sec["end_page"]))
    if cfg.get("instructions"):
        user += f"\n\nEXTRA INSTRUCTIONS FROM THE LISTENER (follow them):\n{cfg['instructions']}"

    allowed = {"host", "cohost"} if cfg["speakers"] == 2 else {"host"}
    data = client.chat_json(model, [{"role": "system", "content": prompts.SYSTEM_SCRIPT},
                                    {"role": "user", "content": user}],
                            temperature=0.8, max_tokens=16000)
    turns = []
    for t in data.get("turns", []):
        text = clean_for_tts(str(t.get("text", "")))
        if not text:
            continue
        spk = t.get("speaker") if t.get("speaker") in allowed else "host"
        turns.append({"speaker": spk, "text": text, "style": str(t.get("style", ""))[:60]})
    if not turns:
        raise RuntimeError(f"empty script for section {idx + 1}")
    return {"index": idx + 1, "title": sec["title"], "pages": [sec["start_page"], sec["end_page"]],
            "target_words": sec["target_words"], "words": sum(len(t["text"].split()) for t in turns),
            "recap": data.get("recap", ""), "turns": turns}


def clean_for_tts(text: str) -> str:
    text = text.replace("ي", "ی").replace("ك", "ک")
    text = re.sub(r"[*_#`>|]+", "", text)            # stray markdown
    text = re.sub(r"\[[^\]]{0,40}\]", "", text)      # [laughs], [pause]
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def load_scripts(script_dir: Path) -> list[dict]:
    return [json.loads(p.read_text("utf-8")) for p in sorted(script_dir.glob("section_*.json"))]


def write_transcript(path: Path, outline: dict, scripts: list[dict], names: dict) -> None:
    lines = [f"# {outline.get('title', '')}", "", outline.get("big_picture", ""), ""]
    for s in scripts:
        lines += [f"## {s['index']}. {s['title']}  (صفحه {s['pages'][0]}–{s['pages'][1]})", ""]
        lines += [f"**{names[t['speaker']]}:** {t['text']}\n" for t in s["turns"]]
    path.write_text("\n".join(lines), "utf-8")
