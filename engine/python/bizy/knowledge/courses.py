"""Structured course tables and shared knowledge base for Podcast + Instagram."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from bizy.core.openrouter import OpenRouter
from .extract import pages_text

MAP_CHUNK_PAGES = 6
MAP_CHUNK_OVERLAP = 1

MAP_CHUNK_PROMPT = """You are a meticulous MBA curriculum analyst extracting EVERY teachable detail from pages {start_page}–{end_page} of a Persian business booklet so ZERO information is lost later.

Rules:
- Capture EVERY concept, definition, framework/model, distinction, formula, number/statistic, table/diagram insight, real-world example, and beginner misconception on these pages.
- Write in clear Persian (keep established English business terms in parentheses where helpful).
- Mark pages that are only cover/TOC/references as "is_front_or_back_matter": true.

Return JSON:
{{
  "start_page": {start_page},
  "end_page": {end_page},
  "is_front_or_back_matter": false,
  "section_headings": ["..."],
  "key_points": [
    {{
      "page": {start_page},
      "topic": "عنوان کوتاه نکته",
      "detail": "توضیح دقیق و کامل بدون حذف جزئیات مهم، اعداد یا مثال‌ها",
      "term_en": "",
      "example": "مثال ذکر شده در متن (در صورت وجود)",
      "common_mistake": "اشتباه رایج یا تله‌ای که متن به آن اشاره کرده"
    }}
  ]
}}

PAGES {start_page}–{end_page}:
{chunk_text}"""

REDUCE_KNOWLEDGE_PROMPT = """You are building the shared Knowledge Base for «بیزی» (Bizy), a Persian educational media brand that teaches MBA & business from zero to everyday beginners.

Below is the COMPLETE page-by-page Map extraction of a {page_count}-page MBA booklet (nothing was truncated). Synthesize it into TWO clean outputs in one JSON while ensuring ZERO important concepts from the chunk notes are dropped:
1. A clean linear podcast episode plan ({episode_count}) for Castbox — each episode covers a contiguous page range, solves ONE core question with a vivid real-world story/case, and includes `required_points` listing EVERY concrete concept/distinction/fact from its pages that the scriptwriter MUST NOT miss.
2. A structured concept bank of 8–14 bite-sized business concepts, beginner misconceptions, and Instagram Reel hooks.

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
      "required_points": ["تمام نکات، مدل‌ها، تفاوت‌ها و مثال‌های ضروری این صفحات که نباید حذف شوند"],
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

TABLE OF CONTENTS:
{toc_json}

COMPLETE MAP EXTRACTION:
{chunk_notes_json}"""

KNOWLEDGE_PROMPT = """You are building the shared Knowledge Base for «بیزی» (Bizy), a Persian educational media brand that teaches MBA & business from zero to everyday beginners who have only heard buzzwords and don't know where to start.

From the MBA course booklet below ({page_count} pages), create TWO clean outputs in one JSON:
1. A clean linear podcast episode plan ({episode_count}) for Castbox — NO confusing extra formats, just one clear beginner-friendly progression where each episode solves ONE core question with a vivid real-world story/case and lists `required_points` (every concrete concept/fact from those pages that MUST NOT be missed).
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
      "required_points": ["تمام نکات، مدل‌ها، تفاوت‌ها و مثال‌های ضروری این صفحات که نباید حذف شوند"],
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


def _chunk_ranges(page_count: int, size: int = MAP_CHUNK_PAGES, overlap: int = MAP_CHUNK_OVERLAP) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    start = 1
    step = max(1, size - overlap)
    while start <= page_count:
        end = min(page_count, start + size - 1)
        ranges.append((start, end))
        if end >= page_count:
            break
        start += step
    return ranges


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

    chunk_notes: list[dict] = []
    if n > MAP_CHUNK_PAGES + 2:
        ranges = _chunk_ranges(n)
        print(f"  • Map-Reduce extraction: {len(ranges)} chunks across {n} pages...")
        batch_msgs = [
            [
                {
                    "role": "user",
                    "content": MAP_CHUNK_PROMPT.format(
                        start_page=s,
                        end_page=e,
                        chunk_text=pages_text(extracted["pages"], s, e),
                    ),
                }
            ]
            for s, e in ranges
        ]
        chunk_notes = client.chat_json_batch(model, batch_msgs, temperature=0.2, max_tokens=8000)
        reduce_prompt = REDUCE_KNOWLEDGE_PROMPT.format(
            page_count=n,
            episode_count=ep_count,
            toc_json=json.dumps(extracted.get("toc") or [], ensure_ascii=False),
            chunk_notes_json=json.dumps(chunk_notes, ensure_ascii=False),
        )
        kb = client.chat_json(model, [{"role": "user", "content": reduce_prompt}], temperature=0.3, max_tokens=12000)
    else:
        prompt = KNOWLEDGE_PROMPT.format(
            page_count=n,
            episode_count=ep_count,
            document=pages_text(extracted["pages"], 1, n),
        )
        kb = client.chat_json(model, [{"role": "user", "content": prompt}], temperature=0.3, max_tokens=12000)

    kb["episodes"] = _fix_ranges(kb.get("episodes") or [], n)
    if chunk_notes:
        kb["chunk_notes"] = chunk_notes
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
