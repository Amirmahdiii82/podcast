"""PDF -> normalized per-page text with automatic LLM OCR for garbled Persian PDFs."""

from __future__ import annotations

import base64
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor

import pymupdf

from bizy.core.openrouter import OpenRouter

OCR_BATCH = 3

OCR_PROMPT = """Transcribe the attached PDF page images ({pages}) faithfully.
- Keep the original language exactly (do not translate). Persian/Arabic text must be in correct logical reading order.
- Keep headings, lists and paragraph breaks. Render tables as simple lines "col1 | col2".
- Describe figures/charts in one short bracketed line, e.g. [Figure: bar chart of X].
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


def extract_pdf(pdf_path: str, client: OpenRouter | None, ocr: str, ocr_model: str) -> dict:
    doc = pymupdf.open(pdf_path)
    toc = [{"level": lvl, "title": normalize(title), "page": page} for lvl, title, page in doc.get_toc()]
    pages, need_ocr = [], []
    for i, page in enumerate(doc):
        raw = page.get_text("text", sort=True)
        pages.append({"page": i + 1, "text": normalize(raw)})
        if ocr == "always" or (ocr == "auto" and (len(raw.strip()) < 80 or _looks_garbled(raw))):
            need_ocr.append(i)

    if ocr == "auto" and len(need_ocr) < max(2, len(pages) * 0.15):
        need_ocr = [i for i in need_ocr if _looks_garbled(doc[i].get_text())]

    method = "text"
    if need_ocr:
        if client is None:
            raise RuntimeError("OCR needed for garbled/scanned Persian pages, but no API client available")
        print(f"  OCR via {ocr_model} for {len(need_ocr)} page(s)...")
        batches = [need_ocr[i : i + OCR_BATCH] for i in range(0, len(need_ocr), OCR_BATCH)]
        with ThreadPoolExecutor(4) as ex:
            for result in ex.map(lambda b: _ocr_batch(doc, b, client, ocr_model), batches):
                for num, text in result.items():
                    pages[num - 1]["text"] = normalize(text)
        method = "ocr" if len(need_ocr) == len(pages) else "text+ocr"

    return {"pages": pages, "toc": toc, "method": method, "page_count": len(pages)}


def _ocr_batch(doc, idxs: list[int], client: OpenRouter, model: str) -> dict[int, str]:
    content: list = [
        {"type": "text", "text": OCR_PROMPT.format(pages=", ".join(str(i + 1) for i in idxs))}
    ]
    for i in idxs:
        pix = doc[i].get_pixmap(dpi=130)
        b64 = base64.b64encode(pix.tobytes("jpeg", jpg_quality=75)).decode()
        content.append({"type": "text", "text": f"Page {i + 1}:"})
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
