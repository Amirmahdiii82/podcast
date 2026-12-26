"""Structured course tables and shared knowledge base for Podcast + Instagram."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from bizy.core.openrouter import OpenRouter
from .extract import pages_text

KNOWLEDGE_PROMPT = """You are building the shared Knowledge Base for «بیزی» (Bizy), a Persian educational media brand that teaches MBA & business from zero to everyday beginners who have only heard buzzwords and don't know where to start.

From the MBA course booklet below ({page_count} pages), create TWO clean outputs in one JSON:
1. A clean linear podcast episode plan ({episode_count}) for Castbox — NO confusing extra formats, just one clear beginner-friendly progression where each episode solves ONE core question with a vivid real-world story/case.
2. A structured concept bank of 8–12 bite-sized business concepts, beginner misconceptions, and Instagram Reel hooks extracted from the booklet.

Rules:
- All text fields must be in warm, clear, jargon-free Persian (include established English term in `term_en` only when useful).
- Never refer to "the booklet", "the PDF", or "the author".
- Page ranges must be contiguous and cover pages 1..{page_count}. Mark cover/TOC/references with "skip": true.

Return JSON exactly in this shape:
{{
  "title": "نام درس به فارسی",
  "one_line": "یک جمله ساده برای مبتدی که این درس چه دردی رو حل می‌کنه",
  "big_picture": "۳ تا ۴ جمله ساده از تصویر کلی درس",
  "episodes": [
    {{
      "title": "عنوان کوتاه و جذاب قسمت (بدون شماره)",
      "hook_question": "یک سوال کنجکاوی‌برانگیز واقعی که شنونده مبتدی باهاش درگیره",
      "start_page": 1,
      "end_page": 6,
      "skip": false,
      "summary": "خلاصه دو جمله‌ای",
      "key_takeaways": ["نکته ۱", "نکته ۲"],
      "real_world_case": "یک مثال یا کیس واقعی ملموس (مثل کافه محل، آنلاین‌شاپ، اسنپ یا برند معروف)"
    }}
  ],
  "concepts": [
    {{
      "id": "pain-vs-idea",
      "term_fa": "رنج مشتری در برابر ایده",
      "term_en": "Customer Pain",
      "simple_explanation": "توضیح خیلی ساده در ۲ جمله به زبان آدمیزاد",
      "everyday_example": "مثال روزمره ملموس",
      "common_mistake": "اشتباه رایجی که مبتدی‌ها درباره این مفهوم می‌کنن",
      "reel_hook": "قلاب ۳ ثانیه اول برای ریلز اینستاگرام",
      "source_pages": [3, 4]
    }}
  ]
}}

BOOKLET:
{document}"""


def build_knowledge(
    client: OpenRouter,
    model: str,
    extracted: dict,
    *,
    course_title: str | None = None,
    course_number: int | None = None,
    episodes: int | None = None,
) -> dict:
    n = extracted["page_count"]
    ep_count = (
        f"exactly {episodes} teachable episodes"
        if episodes
        else f"{max(3, min(4, n // 8))}-{max(4, min(8, n // 5))} focused episodes"
    )
    prompt = KNOWLEDGE_PROMPT.format(
        page_count=n,
        episode_count=ep_count,
        document=pages_text(extracted["pages"], 1, n),
    )
    kb = client.chat_json(model, [{"role": "user", "content": prompt}], temperature=0.3)
    kb["episodes"] = _fix_ranges(kb.get("episodes") or [], n)
    if course_title:
        kb["title"] = course_title
    if course_number is not None:
        kb["course_number"] = course_number
    return kb


def _fix_ranges(episodes: list[dict], n: int) -> list[dict]:
    eps = sorted(
        (e for e in episodes if isinstance(e, dict)),
        key=lambda e: int(e.get("start_page") or 1),
    )
    if not eps:
        return [
            {
                "title": "مسیر اصلی درس",
                "hook_question": "اصلاً این موضوع به چه درد کار واقعی می‌خوره؟",
                "start_page": 1,
                "end_page": n,
                "skip": False,
                "summary": "",
                "key_takeaways": [],
                "real_world_case": "",
            }
        ]
    for i, ep in enumerate(eps):
        ep["start_page"] = 1 if i == 0 else eps[i - 1]["end_page"] + 1
        nxt = int(eps[i + 1].get("start_page") or 0) - 1 if i + 1 < len(eps) else n
        ep["end_page"] = max(ep["start_page"], min(nxt, n))
        ep.setdefault("skip", False)
    eps = [e for e in eps if e["start_page"] <= n]
    eps[-1]["end_page"] = n
    return eps


def load_course_table(path: Path) -> list[dict]:
    """Load structured course schedules from JSON or CSV tables."""
    if not path.exists():
        raise FileNotFoundError(f"Course table not found: {path}")
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("courses", data) if isinstance(data, dict) else data
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    raise ValueError(f"Unsupported table format: {path.suffix} (use .json or .csv)")


def save_knowledge(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
