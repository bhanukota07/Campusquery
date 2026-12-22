"""Crawl the official Raghu Engineering College website and cache page text.

Fetches the public pages listed in the knowledge-base sources.json, extracts
readable text with BeautifulSoup, splits it into chunks, and writes the result
to ``ai_engine/data/website_pages.json``. ``search.py`` indexes that file on
startup, so website content becomes searchable like any other document.

Usage:
    python -m ai_engine.website_crawler            # crawl all pages
    python -m ai_engine.website_crawler --max-pages 3
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List

import requests
from bs4 import BeautifulSoup

DATA_DIR = Path(__file__).parent / "data"
CACHE_PATH = DATA_DIR / "website_pages.json"
SOURCES_JSON = (
    Path(__file__).parent.parent
    / "Raghu_Complete_College_Knowledge_Base"
    / "data"
    / "sources.json"
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml",
}

CHUNK_SIZE = 900
CHUNK_OVERLAP = 120
REQUEST_TIMEOUT = 20
DELAY_SECONDS = 0.8

_STRIP_TAGS = ["script", "style", "noscript", "svg", "iframe", "form", "button"]


def _website_urls() -> List[Dict[str, str]]:
    """Official HTML pages from the knowledge-base sources (skip PDFs/portals)."""
    sources = json.loads(SOURCES_JSON.read_text(encoding="utf-8"))
    pages = []
    for src in sources:
        url = str(src.get("url") or "")
        if not url.startswith("https://www.raghuenggcollege.com/"):
            continue
        if url.lower().endswith(".pdf"):
            continue
        pages.append({"id": str(src.get("id") or ""), "title": str(src.get("title") or url), "url": url})
    return pages


def _extract_text(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    title = (soup.title.string or "").strip() if soup.title else ""
    for tag in soup(_STRIP_TAGS):
        tag.decompose()
    # Prefer main/article content when present.
    main = soup.find("main") or soup.find("article") or soup.body or soup
    text = main.get_text(separator="\n", strip=True)
    text = re.sub(r"\n{2,}", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return title, text.strip()


def _split_chunks(text: str) -> List[str]:
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    if len(cleaned) <= CHUNK_SIZE:
        return [cleaned]
    chunks: List[str] = []
    step = max(1, CHUNK_SIZE - CHUNK_OVERLAP)
    start = 0
    while start < len(cleaned):
        end = start + CHUNK_SIZE
        chunks.append(cleaned[start:end])
        if end >= len(cleaned):
            break
        start += step
    return chunks


def crawl(max_pages: int | None = None) -> Dict[str, Any]:
    pages = _website_urls()
    if max_pages:
        pages = pages[:max_pages]

    results: List[Dict[str, Any]] = []
    for page in pages:
        try:
            resp = requests.get(page["url"], headers=HEADERS, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
            page_title, text = _extract_text(resp.text)
            chunks = _split_chunks(text)
            results.append(
                {
                    "id": page["id"],
                    "title": page_title or page["title"],
                    "url": page["url"],
                    "text": text,
                    "chunks": chunks,
                }
            )
            print(f"[ok] {page['url']} -> {len(chunks)} chunks ({len(text)} chars)")
        except Exception as exc:
            print(f"[fail] {page['url']}: {exc}")
        time.sleep(DELAY_SECONDS)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(results, ensure_ascii=False, indent=2)
    CACHE_PATH.write_text(payload, encoding="utf-8")
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return {
        "pages": len(results),
        "chunks": sum(len(r["chunks"]) for r in results),
        "cache": str(CACHE_PATH),
        "digest": digest,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Crawl Raghu Engineering College website")
    parser.add_argument("--max-pages", type=int, default=None)
    args = parser.parse_args()
    print(json.dumps(crawl(args.max_pages), indent=2))


if __name__ == "__main__":
    main()
