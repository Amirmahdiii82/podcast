"""PDF -> normalized per-page text with automatic LLM OCR for garbled Persian PDFs."""

from __future__ import annotations

import base64
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor

import pymupdf

from bizy.core.openrouter import OpenRouter

OCR_BATCH = 3

OCR_PROMPT = """Transcribe the attached PDF page images ({pages}) faithfully so zero educational information is lost.
- Keep the original language exactly (do not translate). Persian/Arabic text must be in correct logical reading order.
- Keep headings, lists, and paragraph breaks. Render tables completely as "col1 | col2 | col3".
- For every figure, diagram, framework, or chart, write a detailed [Figure: ...] block capturing ALL labels, arrows, axes, numbers, and relationships shown.
- Write equations in plain text. Skip running headers, footers and page numbers.
Return JSON: {{"pages": [{{"page": <number>, "text": "<transcription>"}}]}}"""


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("ي", "ی").replace("ك", "ک").replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _looks_garbled(raw: str) -> bool:
    """Persian PDFs frequently encode presentation-form glyphs in visual order."""
    letters = [c for c in raw if c.isalpha()]
    if not letters:
        return False
    pres = sum(1 for c in letters if "\ufb50" <= c <= "\ufdff" or "\ufe70" <= c <= "\ufeff")
    return pres / len(letters) > 0.05


def _has_visual_content(page) -> bool:
    """Detect embedded charts/diagrams or dense vector tables/frameworks on a PDF page."""
    try:
        if len(page.get_images()) > 0:
            return True
        if len(page.get_drawings()) > 25:
            return True
    except Exception:
        pass
    return False


def extract_pdf(pdf_path: str, client: OpenRouter | None, ocr: str, ocr_model: str) -> dict:
    with pymupdf.open(pdf_path) as doc:
        toc = [{"level": lvl, "title": normalize(title), "page": page} for lvl, title, page in doc.get_toc()]
        pages, need_ocr, visual_pages = [], [], set()
        for i, page in enumerate(doc):
            raw = page.get_text("text", sort=True)
            pages.append({"page": i + 1, "text": normalize(raw)})
            has_vis = _has_visual_content(page)
            if has_vis:
                visual_pages.add(i)
            if ocr == "always" or (ocr == "auto" and (len(raw.strip()) < 80 or _looks_garbled(raw) or has_vis)):
                need_ocr.append(i)

        if ocr == "auto" and len(need_ocr) < max(2, len(pages) * 0.15):
            need_ocr = [
                i for i in need_ocr if _looks_garbled(doc[i].get_text()) or i in visual_pages
            ]

        method = "text"
        if need_ocr:
            if client is None:
                raise RuntimeError("OCR needed for garbled/scanned Persian pages, but no API client available")
            print(f"  OCR via {ocr_model} for {len(need_ocr)} page(s)...")
            # Render pixmaps on the main thread (PyMuPDF Document is not thread-safe)
            rendered: list[tuple[int, str]] = []
            for i in need_ocr:
                pix = doc[i].get_pixmap(dpi=130)
                b64 = base64.b64encode(pix.tobytes("jpeg", jpg_quality=75)).decode()
                rendered.append((i + 1, b64))
            batches = [rendered[i : i + OCR_BATCH] for i in range(0, len(rendered), OCR_BATCH)]
            with ThreadPoolExecutor(4) as ex:
                for result in ex.map(lambda b: _ocr_batch(b, client, ocr_model), batches):
                    for num, text in result.items():
                        if 1 <= num <= len(pages):
                            pages[num - 1]["text"] = normalize(text)
            method = "ocr" if len(need_ocr) == len(pages) else "text+ocr"

    return {"pages": pages, "toc": toc, "method": method, "page_count": len(pages)}


def _ocr_batch(page_images: list[tuple[int, str]], client: OpenRouter, model: str) -> dict[int, str]:
    content: list = [
        {"type": "text", "text": OCR_PROMPT.format(pages=", ".join(str(num) for num, _ in page_images))}
    ]
    for num, b64 in page_images:
        content.append({"type": "text", "text": f"Page {num}:"})
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    data = client.chat_json(model, [{"role": "user", "content": content}], temperature=0.0, reasoning=None)
    out: dict[int, str] = {}
    for p in data.get("pages", []):
        try:
            out[int(p["page"])] = str(p.get("text", ""))
        except (KeyError, ValueError, TypeError):
            continue
    return out


def pages_text(pages: list[dict], start: int, end: int) -> str:
    return "\n\n".join(
        f"[page {p['page']}]\n{p['text']}" for p in pages if start <= p["page"] <= end and p["text"]
    )
