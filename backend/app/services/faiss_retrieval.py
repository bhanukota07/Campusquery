"""FAISS/semantic retrieval service implementing the backend's BaseRetrievalService.

Wraps the ``ai_engine`` package (sentence-transformers embeddings + FAISS index)
so the FastAPI routes stay decoupled from the vector-store internals.

The Raghu knowledge-base FAQs are loaded automatically by ``ai_engine.search``
on startup; uploaded PDF chunks are synced from the ``document_chunks`` table
so only ``is_active`` documents can produce citations.
"""

from __future__ import annotations

import sys
import zlib
from pathlib import Path
from typing import Any, Dict, List

# ai_engine lives at the repo root, one level above backend/
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from sqlalchemy.orm import Session  # noqa: E402

from ai_engine import search as ai_search  # noqa: E402

from ..models import Document, DocumentChunk  # noqa: E402
from .retrieval_service import (  # noqa: E402
    FIXED_FALLBACK_ANSWER,
    BaseRetrievalService,
    RetrievalResponse,
    RetrievedPassage,
)

_CASUAL_PREFIXES = [
    "Sure!",
    "Here you go:",
    "Good question —",
    "Absolutely —",
    "Yep —",
    "No worries —",
]


def _casual_answer(question: str, answer: str) -> str:
    idx = zlib.crc32(question.strip().lower().encode("utf-8")) % len(_CASUAL_PREFIXES)
    return f"{_CASUAL_PREFIXES[idx]} {answer.strip()}"


class FaissRetrievalService(BaseRetrievalService):
    """Semantic search over the Raghu FAQ knowledge base + uploaded PDFs."""

    is_integrated = True

    def __init__(self) -> None:
        ai_search.load_on_startup()

    # ---------- startup sync ----------
    def sync_active_documents(self, db: Session) -> None:
        """Rebuild PDF chunk rows from the DB so only active documents are indexed."""
        ai_search.reset_document_index()
        docs = db.query(Document).filter(Document.is_active.is_(True)).all()
        for doc in docs:
            self.index_document(doc.id, self._chunks_payload(db, doc))

    @staticmethod
    def _chunks_payload(db: Session, doc: Document) -> List[Dict[str, Any]]:
        chunks = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == doc.id)
            .order_by(DocumentChunk.chunk_index.asc())
            .all()
        )
        return [
            {
                "chunk_id": c.id,
                "document_id": doc.id,
                "filename": doc.filename,
                "version": doc.version,
                "page_number": c.page_number,
                "chunk_index": c.chunk_index,
                "content": c.content,
            }
            for c in chunks
        ]

    # ---------- retrieval ----------
    def retrieve_and_answer(
        self,
        question: str,
        db: Session,
        top_k: int = 3,
    ) -> RetrievalResponse:
        result = ai_search.query(question, top_k=top_k)
        hits = result.get("hits") or []
        if not hits:
            # Lexical fallback for table-like PDFs (timetables, seat plans)
            # where embedding similarity scores too low.
            kw_hits = ai_search.keyword_query(question, top_k=top_k)
            hits = [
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
                }
                for h in kw_hits
            ]
        if not hits:
            return RetrievalResponse(
                found=False,
                answer=FIXED_FALLBACK_ANSWER,
                passages=[],
                reason="no_evidence_found",
            )

        passages = [
            RetrievedPassage(
                filename=str(h.get("document") or "document"),
                page_number=int(h.get("page") or 1),
                passage=(
                    h.get("passage_text")
                    or h.get("answer_text")
                    or h.get("text")
                    or ""
                ),
                document_id=h.get("document_id"),
                version=h.get("version"),
                score=h.get("score"),
            )
            for h in hits
        ]
        best = hits[0]
        grounded_answer = best.get("answer_text") or best.get("text") or ""
        return RetrievalResponse(
            found=True,
            answer=_casual_answer(question, grounded_answer),
            passages=passages,
            reason=None,
        )

    # ---------- index lifecycle hooks ----------
    def index_document(self, document_id: int, chunks: List[Dict[str, Any]]) -> None:
        if chunks:
            ai_search.replace_document_chunks(chunks)
        else:
            ai_search.remove_document_id(document_id)

    def remove_document_from_index(self, document_id: int) -> None:
        ai_search.remove_document_id(document_id)
