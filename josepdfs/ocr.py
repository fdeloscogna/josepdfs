"""PDF -> text. Tries the embedded text layer first (fast, exact); falls back to
Tesseract OCR for scanned pages. Generic and domain-free."""
from __future__ import annotations

import io
from typing import List


def pdf_to_text(pdf_path: str, ocr_lang: str = "eng", min_chars: int = 100) -> str:
    """Return the plain text of a PDF. If the embedded text layer is thin
    (scanned document), rasterize each page and OCR it."""
    text = _embedded_text(pdf_path)
    if len(text.strip()) >= min_chars:
        return text
    ocr = _ocr_text(pdf_path, ocr_lang)
    return ocr if len(ocr.strip()) > len(text.strip()) else text


def _embedded_text(pdf_path: str) -> str:
    try:
        import pdfplumber
    except ImportError:
        return ""
    out: List[str] = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                out.append(page.extract_text() or "")
    except Exception:  # noqa: BLE001
        return ""
    return "\n".join(out)


def _ocr_text(pdf_path: str, lang: str) -> str:
    try:
        import pytesseract
        from pdf2image import convert_from_path
    except ImportError:
        return ""
    out: List[str] = []
    try:
        for img in convert_from_path(pdf_path, dpi=300):
            out.append(pytesseract.image_to_string(img, lang=lang))
    except Exception:  # noqa: BLE001
        return ""
    return "\n".join(out)
