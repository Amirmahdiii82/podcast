"""PDF -> per-page text. Falls back to LLM OCR for scanned or garbled pages."""

from __future__ import annotations

import base64
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor

import pymupdf

from .openrouter import OpenRouter
from . import prompts

OCR_BATCH = 3  # pages per OCR request


def normalize(text: str) -> str:
    # NFKC folds Arabic presentation forms (common in Persian PDFs) to base letters.
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("ي", "ی").replace("ك", "ک").replace(" ", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _looks_garbled(raw: str) -> bool:
    """Persian PDFs often extract as presentation-form glyphs in visual order."""
    letters = [c for c in raw if c.isalpha()]
    if not letters:
        return False
    pres = sum(1 for c in letters if "ﭐ" <= c <= "﷿" or "ﹰ" <= c <= "﻿")
    return pres / len(letters) > 0.05


def extract(pdf_path: str, client: OpenRouter | None, ocr: str, ocr_model: str) -> dict:
    doc = pymupdf.open(pdf_path)
    toc = [{"level": l, "title": normalize(t), "page": p} for l, t, p in doc.get_toc()]
    pages, need_ocr = [], []
    for i, page in enumerate(doc):
        raw = page.get_text("text", sort=True)
        pages.append({"page": i + 1, "text": normalize(raw)})
        if ocr == "always" or (ocr == "auto" and (len(raw.strip()) < 80 or _looks_garbled(raw))):
            need_ocr.append(i)

    # A few near-empty pages (covers, figures) are normal; OCR only if it matters.
    if ocr == "auto" and len(need_ocr) < max(2, len(pages) * 0.15):
        need_ocr = [i for i in need_ocr if _looks_garbled(doc[i].get_text())]

    method = "text"
    if need_ocr:
        if client is None:
            raise RuntimeError("OCR needed but no API client available")
        print(f"  OCR via {ocr_model} for {len(need_ocr)} page(s)...")
        batches = [need_ocr[i:i + OCR_BATCH] for i in range(0, len(need_ocr), OCR_BATCH)]
        with ThreadPoolExecutor(4) as ex:
            for result in ex.map(lambda b: _ocr_batch(doc, b, client, ocr_model), batches):
                for num, text in result.items():
                    pages[num - 1]["text"] = normalize(text)
        method = "ocr" if len(need_ocr) == len(pages) else "text+ocr"

    return {"pages": pages, "toc": toc, "method": method, "page_count": len(pages)}


def _ocr_batch(doc, idxs: list[int], client: OpenRouter, model: str) -> dict[int, str]:
    content: list = [{"type": "text", "text": prompts.OCR.format(
        pages=", ".join(str(i + 1) for i in idxs))}]
    for i in idxs:
        pix = doc[i].get_pixmap(dpi=130)
        b64 = base64.b64encode(pix.tobytes("jpeg", jpg_quality=75)).decode()
        content.append({"type": "text", "text": f"Page {i + 1}:"})
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    data = client.chat_json(model, [{"role": "user", "content": content}],
                            temperature=0.0, reasoning=None)
    out = {}
    for p in data.get("pages", []):
        try:
            out[int(p["page"])] = str(p.get("text", ""))
        except (KeyError, ValueError, TypeError):
            continue
    return out


def pages_text(pages: list[dict], start: int, end: int) -> str:
    return "\n\n".join(f"[page {p['page']}]\n{p['text']}"
                       for p in pages if start <= p["page"] <= end and p["text"])
