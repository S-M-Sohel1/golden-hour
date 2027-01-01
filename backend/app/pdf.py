"""Reads PDFs. Scans have no text, so those come back as page images."""
from dataclasses import dataclass

import pymupdf

ENOUGH_TEXT = 40
SCAN_DPI = 110
MAX_SCANNED_PAGES = 3


@dataclass(frozen=True)
class PdfContent:
    text: str
    images: tuple[bytes, ...]


def read_pdf(data: bytes) -> PdfContent:
    with pymupdf.open(stream=data, filetype="pdf") as document:
        text = "\n".join(page.get_text() for page in document).strip()
        if len(text) >= ENOUGH_TEXT:
            return PdfContent(text, ())
        pages = list(document)[:MAX_SCANNED_PAGES]
        return PdfContent("", tuple(page.get_pixmap(dpi=SCAN_DPI).tobytes("png") for page in pages))
