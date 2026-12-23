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

import hashlib
import json
import math
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import faiss
import numpy as np

from .embeddings import Embedder
from .multilingual import detect_language, normalize_query_for_search
from .pdf_processor import TextChunk, is_valid_pdf, process_pdf

DATA_DIR = Path(os.getenv("AI_ENGINE_DATA", Path(__file__).parent / "data"))
INDEX_PATH = DATA_DIR / "faiss.index"
META_PATH = DATA_DIR / "chunks_meta.json"

# Calibrate with the team's Telugu/English test set — do NOT guess.
SIMILARITY_THRESHOLD = float(os.getenv("SIMILARITY_THRESHOLD", "0.60"))
TOP_K = int(os.getenv("RETRIEVAL_TOP_K", "4"))

FALLBACK_MESSAGE = (
    "I couldn't find verified information. Please contact the college office."
)

KB_DATASET_JSON = Path(
    os.getenv(
        "RAGHU_KB_JSON",
        Path(__file__).parent.parent
        / "Raghu_Complete_College_Knowledge_Base"
        / "data"
        / "raghu_faqs.json",
    )
)
KB_SOURCES_JSON = KB_DATASET_JSON.with_name("sources.json")
KB_DATASET_STATE = DATA_DIR / "raghu_faqs.sha256"
_KB_FORMAT_VERSION = "v3"

WEBSITE_CACHE_JSON = DATA_DIR / "website_pages.json"
WEBSITE_STATE = DATA_DIR / "website_pages.sha256"
KB_DOCUMENT_NAME = "Raghu College Knowledge Base"
ADMIN_KB_DOCUMENT_NAME = "Admin Verified Knowledge Base"

_lock = threading.RLock()
_embedder = Embedder()


@dataclass
class SearchHit:
    document: str
    page: int
    text: str
    score: float
    chunk_index: int
    answer_text: str = ""
    passage_text: str = ""
    document_id: Optional[int] = None
    version: Optional[int] = None
    verification_status: Optional[str] = None
    caution: Optional[str] = None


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


    # ---------- PDF result cleanup ----------

    def _expand_pdf_hit(self, hit: SearchHit) -> None:
        """Remove incomplete trailing text without appending unrelated chunks."""
        if hit.document == KB_DOCUMENT_NAME:
            return

        # Rows carrying a dedicated answer (e.g. admin-verified Q&A entries)
        # already hold a complete answer and passage; never replace them with
        # the embedding text ("Category: ...\nQuestion: ...").
        if hit.answer_text and hit.answer_text.strip() != hit.text.strip():
            return

        original_text = hit.text.strip()
        endings = list(
            re.finditer(
                r"""[.!?](?:["']?)(?=\s|$)""",
                original_text,
            )
        )

        if not endings:
            return

        cleaned_text = original_text[:endings[-1].end()].strip()
        hit.text = cleaned_text
        hit.answer_text = cleaned_text
        hit.passage_text = cleaned_text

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
                    answer_text=m.get("answer_text") or m["text"],
                    passage_text=m.get("passage_text") or "",
                    document_id=m.get("document_id"),
                    version=m.get("version"),
                    verification_status=m.get("verification_status"),
                    caution=m.get("caution"),
                )
            )
        if hits:
            self._expand_pdf_hit(hits[0])
        return hits


# ---------------- module-level singleton ----------------
_engine = KnowledgeIndex()
_loaded = False


def _source_lookup() -> tuple[Dict[str, str], Dict[str, str]]:
    title_by_id: Dict[str, str] = {}
    url_by_id: Dict[str, str] = {}
    if not KB_SOURCES_JSON.exists():
        return title_by_id, url_by_id
    try:
        sources = json.loads(KB_SOURCES_JSON.read_text(encoding="utf-8"))
    except Exception:
        return title_by_id, url_by_id
    for src in sources:
        sid = str(src.get("id") or "")
        if sid:
            title_by_id[sid] = str(src.get("title") or sid)
            url_by_id[sid] = str(src.get("url") or "")
    return title_by_id, url_by_id


def _raghu_dataset() -> tuple[List[Dict[str, Any]], Optional[str]]:
    if not KB_DATASET_JSON.exists():
        return [], None
    raw = KB_DATASET_JSON.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    records = json.loads(raw.decode("utf-8"))
    title_by_id, url_by_id = _source_lookup()

    rows: List[Dict[str, Any]] = []
    for rec in records:
        question = str(rec.get("question") or "").strip()
        answer = str(rec.get("answer") or "").strip()
        if not question or not answer:
            continue

        category = str(rec.get("category") or "general")
        source_ids = [str(s) for s in (rec.get("source_ids") or [])]
        source_parts = []
        for sid in source_ids:
            title = title_by_id.get(sid, sid)
            url = url_by_id.get(sid, "")
            source_parts.append(f"{title} ({url})" if url else title)
        sources_text = "; ".join(source_parts)
        caution = str(rec.get("caution") or "").strip()
        verification_status = str(
            rec.get("verification_status") or "unknown"
        ).strip()

        # Match on the question only so each FAQ is a fixed Q -> fixed A pair.
        embed_text = f"Category: {category}\nQuestion: {question}"

        answer_text = answer
        if caution:
            answer_text += f"\n\nNote: {caution}"

        passage_text = f"Q: {question}\nA: {answer_text}"
        if sources_text:
            passage_text += f"\n\nSources: {sources_text}"

        rows.append(
            {
                "document": KB_DOCUMENT_NAME,
                "page": int(rec.get("id") or (len(rows) + 1)),
                "text": embed_text,
                "chunk_index": len(rows),
                "answer_text": answer_text,
                "passage_text": passage_text,
                "verification_status": verification_status,
                "caution": caution or None,
            }
        )
    return rows, digest


def _maybe_load_raghu_dataset() -> int:
    """Load/update the extracted Raghu FAQ JSON into the FAISS index once per file change."""
    rows, digest = _raghu_dataset()
    if not rows or digest is None:
        return 0

    existing = sum(1 for m in _engine.meta if m.get("document") == KB_DOCUMENT_NAME)
    expected_state = f"{digest}:{_KB_FORMAT_VERSION}"
    try:
        state = KB_DATASET_STATE.read_text(encoding="utf-8").strip()
    except Exception:
        state = ""
    if state == expected_state and existing == len(rows):
        return len(rows)

    kept = [m for m in _engine.meta if m.get("document") != KB_DOCUMENT_NAME]
    indexed = _engine.rebuild(kept + rows)
    _engine.save()
    KB_DATASET_STATE.parent.mkdir(parents=True, exist_ok=True)
    KB_DATASET_STATE.write_text(expected_state, encoding="utf-8")
    return int(indexed)


def _website_rows() -> tuple[List[Dict[str, Any]], Optional[str]]:
    """Build index rows from the cached official-website crawl."""
    if not WEBSITE_CACHE_JSON.exists():
        return [], None
    raw = WEBSITE_CACHE_JSON.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    pages = json.loads(raw.decode("utf-8"))

    rows: List[Dict[str, Any]] = []
    for page in pages:
        title = str(page.get("title") or "Official Website")
        url = str(page.get("url") or "")
        doc_name = f"{title} — Official Website"
        for idx, chunk in enumerate(page.get("chunks") or []):
            chunk = str(chunk).strip()
            if not chunk:
                continue
            rows.append(
                {
                    "document": doc_name,
                    "page": idx + 1,
                    "text": chunk,
                    "chunk_index": len(rows),
                    "answer_text": chunk,
                    "passage_text": f"{title}\nSource: {url}\n\n{chunk}",
                    "website": True,
                }
            )
    return rows, digest


def _maybe_load_website() -> int:
    """(Re)index official-website chunks whenever the crawler cache changes."""
    rows, digest = _website_rows()
    if not rows or digest is None:
        return 0

    existing = sum(1 for m in _engine.meta if m.get("website"))
    try:
        state = WEBSITE_STATE.read_text(encoding="utf-8").strip()
    except Exception:
        state = ""
    if state == digest and existing == len(rows):
        return len(rows)

    kept = [m for m in _engine.meta if not m.get("website")]
    indexed = _engine.rebuild(kept + rows)
    _engine.save()
    WEBSITE_STATE.write_text(digest, encoding="utf-8")
    return int(indexed)


def _ensure_loaded() -> None:
    global _loaded
    if not _loaded:
        _engine.load()
        _loaded = True
        _maybe_load_raghu_dataset()
        _maybe_load_website()


def load_on_startup() -> int:
    """Call once when FastAPI boots. Returns number of indexed chunks."""
    global _loaded
    with _lock:
        _ensure_loaded()
        return int(_engine.index.ntotal) if _engine.index else 0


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


def remove_document(filename: str) -> Dict[str, Any]:
    """
    Deactivate/remove a document: drops ALL its chunks from the index and
    rebuilds. Returns counts. Used by DELETE /api/documents/{id}.
    """
    safe_name = Path(filename).name
    with _lock:
        _ensure_loaded()
        before = len(_engine.meta)
        kept = [m for m in _engine.meta if m["document"] != safe_name]
        removed = before - len(kept)
        if removed:
            _engine.rebuild(kept)
            _engine.save()
    return {"filename": safe_name, "chunks_removed": removed}


def list_indexed_documents() -> List[str]:
    """Document filenames currently present in the search index."""
    with _lock:
        _ensure_loaded()
        return sorted({m["document"] for m in _engine.meta})


def replace_document_chunks(chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Replace all indexed rows for the given document_id(s) with new chunk rows.

    Each chunk dict (matches the backend retrieval contract):
      chunk_id, document_id, filename, version, page_number, chunk_index, content
    """
    doc_ids = {int(c["document_id"]) for c in chunks}
    rows = [
        {
            "document": str(c.get("filename") or "document"),
            "page": int(c.get("page_number") or 1),
            "text": str(c.get("content") or ""),
            "chunk_index": int(c.get("chunk_index") or 0),
            "document_id": int(c["document_id"]),
            "version": c.get("version"),
        }
        for c in chunks
        if str(c.get("content") or "").strip()
    ]
    with _lock:
        _ensure_loaded()
        kept = [m for m in _engine.meta if m.get("document_id") not in doc_ids]
        indexed = _engine.rebuild(kept + rows)
        _engine.save()
    return {"documents": sorted(doc_ids), "chunks_indexed": len(rows), "chunks_total": indexed}


def reset_document_index() -> Dict[str, Any]:
    """Drop every row that belongs to an uploaded document (document_id set).

    Knowledge-base FAQ rows have no document_id and are always kept.
    """
    with _lock:
        _ensure_loaded()
        before = len(_engine.meta)
        kept = [m for m in _engine.meta if m.get("document_id") is None]
        removed = before - len(kept)
        if removed or _engine.index is None:
            _engine.rebuild(kept)
            _engine.save()
    return {"chunks_removed": removed}


def remove_document_id(document_id: int) -> Dict[str, Any]:
    """Drop every indexed row belonging to a backend document_id."""
    with _lock:
        _ensure_loaded()
        before = len(_engine.meta)
        kept = [m for m in _engine.meta if m.get("document_id") != int(document_id)]
        removed = before - len(kept)
        if removed:
            _engine.rebuild(kept)
            _engine.save()
    return {"document_id": document_id, "chunks_removed": removed}


def replace_approved_answers(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Replace all admin-approved Q&A rows without touching FAQ, website, or PDF rows."""
    rows = [
        {
            "approved_id": int(item["approved_id"]),
            "document": str(item.get("source_name") or "Admin Verified Knowledge Base"),
            "page": int(item["approved_id"]),
            "text": f"Category: admin_verified\nQuestion: {str(item.get('question') or '').strip()}",
            "chunk_index": idx,
            "answer_text": str(item.get("answer") or "").strip(),
            "passage_text": (
                f"Q: {str(item.get('question') or '').strip()}\n"
                f"A: {str(item.get('answer') or '').strip()}\n\n"
                f"Source: {str(item.get('source_name') or 'Admin Verified Knowledge Base')}"
            ),
            "verification_status": str(item.get("verification_status") or "admin_verified"),
            "caution": item.get("caution") or None,
        }
        for idx, item in enumerate(items)
        if str(item.get("question") or "").strip() and str(item.get("answer") or "").strip()
    ]
    with _lock:
        _ensure_loaded()
        kept = [m for m in _engine.meta if m.get("approved_id") is None]
        indexed = _engine.rebuild(kept + rows)
        _engine.save()
    return {"approved_indexed": len(rows), "chunks_total": indexed}


def query(query_text: str, top_k: int = TOP_K,
          threshold: Optional[float] = None) -> Dict[str, Any]:
    """
    Search the index. Returns dict ready for the /api/chat response:
      matched, answer (best passage or fallback), sources[], hits[].
    """
    effective_threshold = SIMILARITY_THRESHOLD if threshold is None else threshold
    lang = detect_language(query_text)
    normalized_query = normalize_query_for_search(query_text) if lang != "en" else query_text

    with _lock:
        _ensure_loaded()
        hits = _engine.query(
            query_text,
            top_k=top_k,
            threshold=effective_threshold,
        )
        if lang != "en" and normalized_query and normalized_query != query_text.strip():
            norm_hits = _engine.query(
                normalized_query,
                top_k=top_k,
                threshold=effective_threshold,
            )
            if norm_hits:
                # Merge hits by (document, page, chunk_index), keeping the highest score.
                merged: Dict[tuple[str, int, int], SearchHit] = {
                    (h.document, h.page, h.chunk_index): h for h in hits
                }
                for nh in norm_hits:
                    key = (nh.document, nh.page, nh.chunk_index)
                    if key not in merged or nh.score > merged[key].score:
                        merged[key] = nh
                hits = sorted(merged.values(), key=lambda h: h.score, reverse=True)[:top_k]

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
        "answer": hits[0].answer_text or hits[0].text,
        "sources": sources,
        "hits": [
            {
                "document": h.document,
                "page": h.page,
                "score": h.score,
                "text": h.text,
                "answer_text": h.answer_text,
                "passage_text": h.passage_text,
                "chunk_index": h.chunk_index,
                "document_id": h.document_id,
                "version": h.version,
                "verification_status": h.verification_status,
                "caution": h.caution,
            }
            for h in hits
        ],
    }


_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "what", "when", "where",
    "which", "who", "whom", "whose", "how", "why", "do", "does", "did",
    "can", "could", "should", "would", "will", "shall", "may", "might",
    "to", "of", "in", "on", "for", "with", "at", "by", "from", "and",
    "or", "but", "about", "tell", "me", "please", "you", "your", "my",
    "we", "they", "he", "she", "it", "its", "this", "that", "these",
    "those", "there", "here", "not", "no", "yes", "if", "then", "than",
    "so", "such", "into", "over", "under", "between", "through", "during",
    "before", "after", "up", "down", "out", "off", "any", "some", "only",
    "own", "same", "too", "very", "just", "also", "now", "get", "got",
}


def keyword_query(query_text: str, top_k: int = TOP_K) -> List[SearchHit]:
    """
    Fallback lexical search over indexed chunks.

    Embedding models score table-like PDF content poorly, so when semantic
    search finds nothing we match on token coverage instead. A chunk must
    contain at least half of the question's content tokens (substring match,
    so roll numbers / room codes / codes like 'E2' work).
    """
    tokens = [
        t
        for t in re.findall(r"[a-z0-9]+", (query_text or "").lower())
        if len(t) > 1 and t not in _STOPWORDS
    ]
    if not tokens:
        return []

    with _lock:
        _ensure_loaded()
        if _engine.index is None:
            return []
        meta_texts = [str(m.get("text") or "").lower() for m in _engine.meta]
        n_rows = max(1, len(meta_texts))
        # IDF weighting: rare tokens (subject names, roll numbers, room codes)
        # matter more than common words like "exam" or "fee".
        idf = {}
        for t in set(tokens):
            df = sum(1 for txt in meta_texts if t in txt)
            idf[t] = math.log((n_rows + 1) / (df + 1)) + 1.0
        total_idf = sum(idf.values())

        scored = []
        for pos, (m, text) in enumerate(zip(_engine.meta, meta_texts)):
            matched_tokens = [t for t in tokens if t in text]
            matched = len(matched_tokens)
            if matched == 0:
                continue
            coverage = sum(idf[t] for t in matched_tokens) / total_idf
            scored.append((coverage, matched, -pos, m))

    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    min_matched = min(2, len(tokens))
    hits: List[SearchHit] = []
    for coverage, matched, neg_pos, m in scored:
        if matched < min_matched or coverage < 0.5:
            break
        hits.append(
            SearchHit(
                document=m["document"],
                page=int(m["page"]),
                text=m["text"],
                score=round(coverage, 4),
                chunk_index=int(m.get("chunk_index", 0)),
                answer_text=m.get("answer_text") or m["text"],
                passage_text=m.get("passage_text") or "",
                document_id=m.get("document_id"),
                version=m.get("version"),
                verification_status=m.get("verification_status"),
                caution=m.get("caution"),
            )
        )
        if len(hits) >= top_k:
            break
    return hits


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
