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
# Spoken words per source word. "full" retells everything with explanations on
# top; "detailed" covers everything more compactly; "summary" is length-by-page.
DEPTH_RATIO = {"full": 1.2, "detailed": 0.7}
SHORT_RETRY = 0.7       # ask for a fuller rewrite below this share of the target
_SENT_END = re.compile(r"[.!?؟:؛…»)\]]\s*$")

def make_outline(client: OpenRouter, model: str, extracted: dict, episodes: int | None) -> dict:
    pages = extracted["pages"]
    n = extracted["page_count"]
    toc = extracted["toc"]
    toc_note = ("Its table of contents: " + "; ".join(
        f"{'  ' * (t['level'] - 1)}{t['title']} (p{t['page']})" for t in toc)
        if toc else "It has no embedded table of contents; infer structure from headings.")
    if episodes:
        count = (f"exactly {episodes} teachable sections (plus any skipped ones), of roughly "
                 "balanced length")
    else:
        count = f"{max(2, min(4, n // 6))}-{max(3, min(12, n // 3))} sections"
    prompt = prompts.OUTLINE.format(
        page_count=n, toc_note=toc_note, section_count=count,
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


def allocate_words(outline: dict, extracted: dict, depth: str, minutes: float | None) -> float:
    """Distribute the total spoken length over sections; returns total minutes."""
    pages = extracted["pages"]
    active = [s for s in outline["sections"] if not s.get("skip")]
    texts = [pages_text(pages, s["start_page"], s["end_page"]) for s in active]
    if depth == "summary":
        scores = [(len(t) ** 0.85) * (0.5 + 0.5 * s["weight"])  # damp huge sections
                  for t, s in zip(texts, active)]
    else:
        scores = [len(t.split()) for t in texts]  # airtime proportional to content
    if minutes:
        total_words = minutes * WORDS_PER_MIN
    elif depth in DEPTH_RATIO:
        total_words = sum(len(t.split()) for t in texts) * DEPTH_RATIO[depth]
    else:
        total_words = default_minutes(extracted["page_count"]) * WORDS_PER_MIN
    tot = sum(scores) or 1
    for s, sc in zip(active, scores):
        s["target_words"] = max(MIN_SECTION_WORDS, round(total_words * sc / tot / 10) * 10)
    return sum(s["target_words"] for s in active) / WORDS_PER_MIN


def default_minutes(page_count: int) -> float:
    return float(min(60, max(8, round(page_count * 0.8))))


def source_chunks(pages: list[dict], start: int, end: int, limit: int) -> list[str]:
    """Split a section's text into consecutive pieces of about `limit` words,
    cutting where a line closes a sentence. Each piece gets its own script
    request, so long sections are retold in full instead of compressed."""
    limit = limit if limit and limit > 0 else 10 ** 9
    pieces, buf, words, page = [], [], 0, None
    for p in pages:
        if not (start <= p["page"] <= end) or not p["text"]:
            continue
        for line in p["text"].splitlines():
            if buf and words >= limit and (_SENT_END.search(buf[-1]) or words >= limit * 1.2):
                pieces.append("\n".join(buf))
                buf, words, page = [], 0, None
            if p["page"] != page:
                if buf:
                    buf.append("")
                page = p["page"]
            buf.append(line)
            words += len(line.split())
    if buf:
        if pieces and words < limit * 0.3:  # don't leave a tiny tail piece
            pieces[-1] += "\n" + "\n".join(buf)
        else:
            pieces.append("\n".join(buf))
    return pieces or [""]


def write_section(client: OpenRouter, model: str, cfg: dict, outline: dict,
                  pages: list[dict], idx: int, prev: dict | None) -> dict:
    active = [s for s in outline["sections"] if not s.get("skip")]
    sec = active[idx]
    total = len(active)
    full = cfg["depth"] != "summary"

    if cfg["speakers"] == 2:
        cast = prompts.DUO_CAST.format(host=cfg["host_name"], cohost=cfg["cohost_name"])
    else:
        cast = prompts.SOLO_CAST.format(host=cfg["host_name"])
    system = prompts.SYSTEM_SCRIPT.replace(
        "{coverage}", prompts.COVERAGE_FULL if full else prompts.COVERAGE_SUMMARY)
    allowed = {"host", "cohost"} if cfg["speakers"] == 2 else {"host"}

    outline_list = "\n".join(
        f"{i + 1}. {s['title']}" + ("   <- THIS EPISODE" if i == idx else "")
        for i, s in enumerate(active))
    course = {"podcast_name": cfg["podcast_name"], "course_title": outline.get("title", ""),
              "course_label": _course_label(cfg.get("course_number"))}
    pieces = source_chunks(pages, sec["start_page"], sec["end_page"], cfg["chunk_words"])
    sizes = [max(1, len(p.split())) for p in pieces]

    turns, points, recaps = [], [], []
    for pi, src in enumerate(pieces):
        target = max(60, round(sec["target_words"] * sizes[pi] / sum(sizes) / 10) * 10)
        user = prompts.SECTION.format(
            cast=cast, podcast_about=cfg["podcast_about"], **course,
            one_line=outline.get("one_line", ""), big_picture=outline.get("big_picture", ""),
            index=idx + 1, total=total, outline_list=outline_list, title=sec["title"],
            piece=pi + 1, pieces=len(pieces), summary=sec.get("summary", ""),
            key_points=json.dumps(sec.get("key_points", []), ensure_ascii=False),
            explain=json.dumps(sec.get("explain", []), ensure_ascii=False),
            position_note=_position(active, idx, pi, len(pieces), prev, turns, course),
            words=target, length_rule=prompts.LENGTH_FULL if full else prompts.LENGTH_SUMMARY,
            source=src)
        if cfg.get("instructions"):
            user += f"\n\nEXTRA INSTRUCTIONS FROM THE LISTENER (follow them):\n{cfg['instructions']}"
        data, new = _write_piece(client, model, system, user, allowed, target, retry_short=full)
        if len(pieces) > 1:
            print(f"     piece {pi + 1}/{len(pieces)}: {_words(new)} words (target {target})")
        turns += new
        points += [str(x) for x in data.get("source_points") or []]
        if data.get("recap"):
            recaps.append(str(data["recap"]))
    return {"index": idx + 1, "title": sec["title"], "pages": [sec["start_page"], sec["end_page"]],
            "target_words": sec["target_words"], "words": _words(turns),
            "recap": recaps[-1] if recaps else "", "episode_recap": " ".join(recaps),
            "source_points": points, "turns": turns}


def _course_label(number) -> str:
    """Lets the hosts say «درس سوم» when the course's place in the series is known."""
    return f"number {number} of the series, " if number else ""


def _position(active: list[dict], idx: int, pi: int, n: int, prev: dict | None,
              turns: list[dict], course: dict) -> str:
    total = len(active)
    if pi > 0:
        tail = "\n".join(f"{t['speaker']}: {t['text']}" for t in turns[-3:])
        opening = prompts.OPEN_CONTINUE.format(piece=pi + 1, pieces=n, prev_tail=tail)
    elif idx == 0:
        opening = prompts.OPEN_COURSE.format(**course)
    else:
        opening = prompts.OPEN_EPISODE.format(
            index=idx + 1, total=total, prev_title=active[idx - 1]["title"],
            prev_recap=(prev or {}).get("episode_recap") or active[idx - 1].get("summary", ""),
            **course)
    if pi < n - 1:
        closing = prompts.CLOSE_PIECE
    elif idx == total - 1:
        closing = prompts.CLOSE_COURSE.format(**course)
    else:
        closing = prompts.CLOSE_EPISODE.format(next_title=active[idx + 1]["title"])
    return f"{opening}\n\n{closing}"


def _write_piece(client: OpenRouter, model: str, system: str, user: str, allowed: set,
                 target: int, retry_short: bool) -> tuple[dict, list[dict]]:
    def ask(prompt: str) -> tuple[dict, list[dict]]:
        d = client.chat_json(model, [{"role": "system", "content": system},
                                     {"role": "user", "content": prompt}],
                             temperature=0.8, max_tokens=16000)
        return d, _turns(d, allowed)

    data, turns = ask(user)
    if retry_short and _words(turns) < target * SHORT_RETRY:
        # A fresh request with a firmer length note; some models return empty
        # responses when their own long JSON is fed back as a conversation.
        print(f"     ! only {_words(turns)}/{target} words, asking for a fuller version")
        try:
            data2, turns2 = ask(user + "\n\n" + prompts.TOO_SHORT.format(
                words=_words(turns), target=target))
        except (RuntimeError, ValueError) as e:
            print(f"     ! retry failed ({str(e)[:80]}), keeping the first draft")
        else:
            if _words(turns2) > _words(turns):
                data, turns = data2, turns2
    if not turns:
        raise RuntimeError("model returned an empty script")
    return data, turns


def _turns(data: dict, allowed: set) -> list[dict]:
    turns = []
    for t in data.get("turns", []):
        text = clean_for_tts(str(t.get("text", "")))
        if not text:
            continue
        spk = t.get("speaker") if t.get("speaker") in allowed else "host"
        turns.append({"speaker": spk, "text": text, "style": str(t.get("style", ""))[:60]})
    return turns


def _words(turns: list[dict]) -> int:
    return sum(len(t["text"].split()) for t in turns)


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
