"""PDF pages and bounded crops. Image-only pages require explicit opt-in to local OCR."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from ..common import number
from ..config import UserError, require


def _document(raw):
    try:
        import pypdfium2 as pdf
    except ImportError as exc:
        raise UserError("Install the pdf extra for PDF operations") from exc
    try:
        document = pdf.PdfDocument(raw)
    except pdf.PdfiumError as exc:
        raise UserError("This PDF cannot be opened normally") from exc
    require(1 <= len(document) <= 300, "PDF must have 1–300 pages")
    return document


def _render(page):
    width, height = page.get_size()
    require(0 < width <= 4096 and 0 < height <= 4096, "Unexpected page dimensions")
    return page.render(scale=min(2.25, 3200 / max(width, height))).to_pil().copy()


def windows_ocr(image, language="en-US"):
    require(os.name == "nt", "This OCR adapter requires Windows and the selected language pack")
    with TemporaryDirectory(prefix="scholar-ocr-") as tmp:
        file = Path(tmp) / "page.png"
        image.save(file)
        job = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-File",
                str(Path(__file__).with_name("ocr.ps1")),
                str(file),
                language,
            ],
            capture_output=True,
            timeout=60,
        )
        require(job.returncode == 0, "Local OCR failed; check the language pack")
        return job.stdout.decode("utf-8-sig").strip()


def pages(raw: bytes, ocr: str | None = None) -> list[str]:
    out = []
    with _document(raw) as doc:
        for i in range(len(doc)):
            page = doc[i]
            tp = page.get_textpage()
            try:
                value = tp.get_text_bounded().strip()
                if not value and ocr:
                    value = windows_ocr(_render(page), ocr)
                require(
                    value and "\0" not in value and "\ufffd" not in value,
                    f"Check PDF text or OCR at page {i + 1}",
                )
                out.append(value)
            finally:
                tp.close()
                page.close()
    return out


def box4(box):
    require(isinstance(box, list) and len(box) == 4, "Expected normalized [left,top,right,bottom]")
    left, top, right, bottom = (number(x, 1) for x in box)
    require(left < right and top < bottom, "Empty region")
    return left, top, right, bottom


def crop(raw: bytes, page_number: int, box: list):
    left, top, right, bottom = box4(box)
    with _document(raw) as doc:
        require(type(page_number) is int and 1 <= page_number <= len(doc), "Invalid page")
        page = doc[page_number - 1]
        try:
            image = _render(page)
        finally:
            page.close()
    w, h = image.size
    image = image.crop((round(left * w), round(top * h), round(right * w), round(bottom * h)))
    require(min(image.size) > 1, "Empty crop")
    return image
