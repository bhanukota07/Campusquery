"""
Semantic search for CampusQuery AI engine (Member 3).

FAISS stores vectors; a JSON sidecar maps each vector slot to its chunk
metadata (document, page, text). Member 2's SQLite DB can mirror this
metadata later — the engine stays self-contained for now.

Usage (what Member 2's FastAPI routes will call):

    from ai_engine import search

    search.load_on_startup()                     # once at app boot
    search.index_pdf(pdf_bytes, "Fee_Circular.pdf")
    hits = search.query("fee last date eppudu?", top_k=3)
    # hits -> [{"document": ..., "page": ..., "text": ..., "score": ...}]
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import faiss
import numpy as np

from .embeddings import Embedder
from .pdf_processor import TextChunk, is_valid_pdf, process_pdf

DATA_DIR = Path(os.getenv("AI_ENGINE_DATA", Path(__file__).parent / "data"))
INDEX_PATH = DATA_DIR / "faiss.index"
META_PATH = DATA_DIR / "chunks_meta.json"

# Calibrate with the team's Telugu/English test set — do NOT guess.
SIMILARITY_THRESHOLD = float(os.getenv("SIMILARITY_THRESHOLD", "0.40"))
TOP_K = int(os.getenv("RETRIEVAL_TOP_K", "4"))

FALLBACK_MESSAGE = (
    "I couldn't find verified information. Please contact the college office."
)

_lock = threading.RLock()
_embedder = Embedder()


@dataclass
class SearchHit:
    document: str
    page: int
    text: str
    score: float
    chunk_index: int


class KnowledgeIndex:
    """FAISS inner-product index + parallel metadata list."""

    def __init__(self) -> None:
        self.index: Optional[faiss.IndexFlatIP] = None
        self.meta: List[Dict[str, Any]] = []

    # ---------- persistence ----------
    def save(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if self.index is not None:
            faiss.write_index(self.index, str(INDEX_PATH))
        META_PATH.write_text(json.dumps(self.meta, ensure_ascii=False), encoding="utf-8")

    def load(self) -> bool:
        if not INDEX_PATH.exists() or not META_PATH.exists():
            return False
        try:
            self.index = faiss.read_index(str(INDEX_PATH))
            self.meta = json.loads(META_PATH.read_text(encoding="utf-8"))
            return self.index.ntotal == len(self.meta)
        except Exception:
            self.index = None
            self.meta = []
            return False

    # ---------- build ----------
    def rebuild(self, rows: List[Dict[str, Any]]) -> int:
        """
        Build a brand-new index from rows
        [{"document": str, "page": int, "text": str, "chunk_index": int}].
        Validated before swap — a bad build never kills the live index.
        """
        if not rows:
            self.index = None
            self.meta = []
            return 0
        texts = [r["text"] for r in rows]
        embeddings = _embedder.encode(texts)
        dim = embeddings.shape[1]

        candidate = faiss.IndexFlatIP(dim)
        candidate.add(np.ascontiguousarray(embeddings, dtype=np.float32))
        if candidate.ntotal != len(rows):
            raise RuntimeError("Index validation failed — previous index kept.")

        self.index = candidate
        self.meta = rows
        return len(rows)

    # ---------- query ----------
    def query(self, query_text: str, top_k: int = TOP_K,
              threshold: float = SIMILARITY_THRESHOLD) -> List[SearchHit]:
        q = (query_text or "").strip()
        if not q or self.index is None or self.index.ntotal == 0:
            return []
        q_vec = _embedder.encode_query(q)
        scores, positions = self.index.search(
            np.ascontiguousarray(q_vec, dtype=np.float32), top_k
        )
        hits: List[SearchHit] = []
        for pos, score in zip(positions[0], scores[0]):
            if pos < 0 or pos >= len(self.meta):
                continue
            s = float(score)
            if s < threshold:
                continue
            m = self.meta[int(pos)]
            hits.append(
                SearchHit(
                    document=m["document"],
                    page=int(m["page"]),
                    text=m["text"],
                    score=round(s, 4),
                    chunk_index=int(m.get("chunk_index", 0)),
                )
            )
        return hits


# ---------------- module-level singleton ----------------
_engine = KnowledgeIndex()
_loaded = False


def _ensure_loaded() -> None:
    global _loaded
    if not _loaded:
        _engine.load()
        _loaded = True


def load_on_startup() -> int:
    """Call once when FastAPI boots. Returns number of indexed chunks."""
    global _loaded
    with _lock:
        ok = _engine.load()
        _loaded = True
        return int(_engine.index.ntotal) if ok and _engine.index else 0


def index_pdf(pdf_bytes: bytes, filename: str) -> Dict[str, Any]:
    """
    Full ingestion: validate PDF -> extract -> chunk -> embed -> rebuild index.
    Replaces chunks from a previous upload of the SAME filename
    (document versioning: old version is dropped, new one indexed).
    """
    if not is_valid_pdf(pdf_bytes):
        raise ValueError("Invalid PDF file (missing %PDF- header).")

    chunks: List[TextChunk] = process_pdf(pdf_bytes)
    if not chunks:
        raise ValueError("No text chunks extracted from PDF.")

    safe_name = Path(filename).name or "document.pdf"

    with _lock:
        _ensure_loaded()
        # Version control: drop old chunks of same-named document
        kept = [m for m in _engine.meta if m["document"] != safe_name]
        rows = kept + [
            {
                "document": safe_name,
                "page": c.page_number,
                "text": c.text,
                "chunk_index": c.chunk_index,
            }
            for c in chunks
        ]
        indexed = _engine.rebuild(rows)
        _engine.save()

    return {
        "filename": safe_name,
        "pages": len({c.page_number for c in chunks}),
        "chunks_added": len(chunks),
        "chunks_total": indexed,
    }


def query(query_text: str, top_k: int = TOP_K) -> Dict[str, Any]:
    """
    Search the index. Returns dict ready for the /api/chat response:
      matched, answer (best passage or fallback), sources[], hits[].
    """
    with _lock:
        _ensure_loaded()
        hits = _engine.query(query_text, top_k=top_k)

    if not hits:
        return {
            "matched": False,
            "answer": FALLBACK_MESSAGE,
            "sources": [],
            "hits": [],
        }

    sources = [
        {"document": h.document, "page": h.page, "chunk_index": h.chunk_index}
        for h in hits
    ]
    return {
        "matched": True,
        "answer": hits[0].text,           # extractive: verbatim passage, no generation
        "sources": sources,
        "hits": [
            {"document": h.document, "page": h.page, "score": h.score, "text": h.text}
            for h in hits
        ],
    }


def health() -> Dict[str, Any]:
    with _lock:
        _ensure_loaded()
        n = int(_engine.index.ntotal) if _engine.index else 0
    docs = sorted({m["document"] for m in _engine.meta})
    return {
        "chunks_indexed": n,
        "documents": docs,
        "model": _embedder.model_name,
        "threshold": SIMILARITY_THRESHOLD,
    }
