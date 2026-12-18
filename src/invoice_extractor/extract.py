"""Text extraction (native PDF text, OCR fallback for scans) and template-based parsing."""
from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path

import pdfplumber

from .models import Invoice, LineItem
from .templates import Template, pick_template

log = logging.getLogger(__name__)
MIN_TEXT_CHARS = 40   # less than this on a page => treat it as a scanned image


def preprocess_for_ocr(pil_image):
    """Clean a scan before OCR: grayscale, binarize, and erase table grid lines.

    Tesseract often skips whole table rows when cell borders touch the text,
    so horizontal/vertical lines are detected with morphology and painted white.
    """
    import cv2
    import numpy as np
    from PIL import Image

    gray = cv2.cvtColor(np.array(pil_image.convert("RGB")), cv2.COLOR_RGB2GRAY)
    binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    lines = np.zeros_like(binary)
    for size in [(60, 1), (1, 60)]:  # long horizontal, then long vertical strokes
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, size)
        lines |= cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel, iterations=1)
    lines = cv2.dilate(lines, np.ones((3, 3), np.uint8))
    cleaned = cv2.bitwise_not(cv2.bitwise_and(binary, cv2.bitwise_not(lines)))
    return Image.fromarray(cleaned)


def fix_ocr_digits(value: str | None) -> str | None:
    """Common OCR confusion in codes: letter O read instead of zero (F001 -> FO01)."""
    if not value:
        return value
    return re.sub(r"(?<=[A-Z0-9])[Oo](?=\d)|(?<=\d)[Oo]", "0", value)


def page_text(page, ocr_lang: str = "eng+spa") -> tuple[str, bool]:
    """Return (text, used_ocr). Uses the PDF text layer when present, OCR otherwise."""
    text = page.extract_text() or ""
    if len(text.strip()) >= MIN_TEXT_CHARS:
        return text, False
    import pytesseract  # imported lazily: only needed for scanned documents

    image = preprocess_for_ocr(page.to_image(resolution=300).original)
    try:
        return pytesseract.image_to_string(image, lang=ocr_lang, config="--psm 6"), True
    except pytesseract.TesseractError:  # language pack missing -> fall back to English
        return pytesseract.image_to_string(image, config="--psm 6"), True


def read_pdf(path: Path, ocr_lang: str = "eng+spa") -> tuple[str, bool]:
    with pdfplumber.open(path) as pdf:
        results = [page_text(p, ocr_lang) for p in pdf.pages]
    return "\n".join(t for t, _ in results), any(o for _, o in results)


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def parse_invoice(text: str, template: Template, source: str, used_ocr: bool) -> Invoice:
    raw_date = template.field("date", text)
    fmt = template.fields.get("date_format", "%Y-%m-%d")
    items = []
    for m in template.line_re.finditer(text):
        g = m.groupdict()
        items.append(LineItem(description=" ".join(g["description"].split()), code=g.get("code"),
                              qty=float(g["qty"]), unit_price=_num(g["unit_price"]), amount=_num(g["amount"])))
    return Invoice(
        source_file=source, vendor=template.vendor, ocr=used_ocr,
        invoice_no=fix_ocr_digits(template.field("invoice_no", text)) if used_ocr else template.field("invoice_no", text),
        date=datetime.strptime(raw_date, fmt).date() if raw_date else None,
        client=template.field("client", text), client_ruc=template.field("ruc", text),
        subtotal=template.total("subtotal", text), tax=template.total("tax", text),
        total=template.total("total", text), tax_rate=template.tax_rate, items=items,
    )


def process_file(path: str | Path, templates: list[Template], ocr_lang: str = "eng+spa") -> Invoice:
    """Top-level function (picklable) so it can run in a process pool."""
    path = Path(path)
    text, used_ocr = read_pdf(path, ocr_lang)
    template = pick_template(text, templates)
    if template is None:
        return Invoice(source_file=path.name, vendor=None, ocr=used_ocr,
                       errors=["No template matches this document (unknown vendor/layout)"])
    inv = parse_invoice(text, template, path.name, used_ocr)
    inv.validate_amounts()
    return inv
