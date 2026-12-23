"""
PDF processing for CampusQuery AI engine (Member 3).

Responsibilities:
- Validate uploaded PDF bytes (magic header, not filename/MIME).
- Extract text page-by-page with PyMuPDF.
- Split into overlapping chunks while preserving page numbers,
  so every retrieved passage can cite document + page.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Union

import pymupdf

MAX_FILE_BYTES = 20 * 1024 * 1024  # 20 MB
MIN_PAGE_TEXT = 20                 # chars — skip covers/blank pages


@dataclass
class PageContent:
    page_number: int  # 1-based
    text: str


@dataclass
class TextChunk:
    page_number: int
    text: str
    chunk_index: int


def is_valid_pdf(data: bytes) -> bool:
    """Check the real PDF magic bytes — never trust filename or MIME type."""
    return data[:5] == b"%PDF-"


def extract_pages(source: Union[str, Path, bytes]) -> List[PageContent]:
    """
    Extract text from a PDF given a file path or raw bytes.
    Returns one PageContent per non-empty page (1-based page numbers).
    Raises ValueError for invalid or text-less (scanned) PDFs.
    """
    data = Path(source).read_bytes() if isinstance(source, (str, Path)) else source

    if not is_valid_pdf(data):
        raise ValueError("Invalid PDF: missing %PDF- header.")
    if len(data) > MAX_FILE_BYTES:
        raise ValueError(f"PDF too large (max {MAX_FILE_BYTES // (1024 * 1024)} MB).")

    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        pages: List[PageContent] = []
        for i, page in enumerate(doc):
            raw = page.get_text("text") or ""
            text = " ".join(raw.split())
            if len(text) >= MIN_PAGE_TEXT:
                pages.append(PageContent(page_number=i + 1, text=text))
        if not pages:
            raise ValueError(
                "No extractable text found. Scanned PDFs need OCR (out of scope)."
            )
        return pages
    finally:
        doc.close()


def chunk_pages(
    pages: List[PageContent],
    chunk_size: int = 550,
    overlap: int = 100,
) -> List[TextChunk]:
    """
    Split each page into ~chunk_size char windows with `overlap` chars of
    carried context. Chunks never cross page boundaries so citations stay exact.
    """
    if chunk_size <= overlap:
        raise ValueError("chunk_size must be greater than overlap")

    chunks: List[TextChunk] = []
    for page in pages:
        text = page.text
        start = 0
        idx = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            piece = text[start:end].strip()
            if piece:
                chunks.append(
                    TextChunk(page_number=page.page_number, text=piece, chunk_index=idx)
                )
                idx += 1
            if end == len(text):
                break
            start = end - overlap
    return chunks


def process_pdf(source: Union[str, Path, bytes]) -> List[TextChunk]:
    """One-call helper: PDF bytes/path -> list of TextChunk."""
    return chunk_pages(extract_pages(source))
