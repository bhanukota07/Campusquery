
"""FAISS/semantic retrieval service for CampusQuery."""

from __future__ import annotations

import sys
import zlib
from pathlib import Path
from typing import Any, Dict, List

# ai_engine lives at the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from sqlalchemy.orm import Session  # noqa: E402

from ai_engine import search as ai_search  # noqa: E402
from ai_engine.multilingual import (  # noqa: E402
    detect_language,
    format_grounded_answer,
    get_fallback_answer,
)

from ..models import ApprovedAnswer, Document, DocumentChunk  # noqa: E402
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

# Secondary results must be reasonably close to the best result.
SECONDARY_SCORE_GAP = 0.12

# Maximum number of citations shown to the student.
MAX_CITATIONS = 3


def _casual_answer(question: str, answer: str) -> str:
    idx = (
        zlib.crc32(question.strip().lower().encode("utf-8"))
        % len(_CASUAL_PREFIXES)
    )
    return f"{_CASUAL_PREFIXES[idx]} {answer.strip()}"


def _filter_relevant_hits(hits: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Keep the strongest result and closely related supporting results."""

    if not hits:
        return []

    best = hits[0]
    best_score = float(best.get("score") or 0)
    best_document = str(best.get("document") or "")

    relevant = [best]

    for hit in hits[1:]:
        score = float(hit.get("score") or 0)
        document = str(hit.get("document") or "")

        # Admin-verified hits are always worth citing, even from another
        # document: they may supply the displayed answer.
        if hit.get("verification_status") != "admin_verified":
            # Do not mix unrelated documents into the answer.
            if document != best_document:
                continue

            # Avoid weak secondary matches.
            if best_score - score > SECONDARY_SCORE_GAP:
                continue

        relevant.append(hit)

        if len(relevant) >= MAX_CITATIONS:
            break

    return relevant


def _select_answer_hit(hits: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Pick the hit that should supply the displayed answer.

    A comparably relevant admin-verified hit wins over a stronger generic
    match (within SECONDARY_SCORE_GAP of the best score); otherwise the
    strongest hit supplies the answer.
    """

    best = hits[0]
    if best.get("verification_status") == "admin_verified":
        return best

    best_score = float(best.get("score") or 0)

    for hit in hits[1:]:
        score = float(hit.get("score") or 0)
        if (
            hit.get("verification_status") == "admin_verified"
            and best_score - score <= SECONDARY_SCORE_GAP
        ):
            return hit

    return best


class FaissRetrievalService(BaseRetrievalService):
    """Semantic search over the Raghu FAQ knowledge base and uploaded PDFs."""

    is_integrated = True

    def __init__(self) -> None:
        ai_search.load_on_startup()

    # ---------- startup sync ----------

    def sync_active_documents(self, db: Session) -> None:
        """Index chunks belonging only to active documents."""

        ai_search.reset_document_index()

        docs = (
            db.query(Document)
            .filter(Document.is_active.is_(True))
            .all()
        )

        for doc in docs:
            self.index_document(
                doc.id,
                self._chunks_payload(db, doc),
            )

        approved_rows = (
            db.query(ApprovedAnswer)
            .filter(ApprovedAnswer.is_active.is_(True))
            .order_by(ApprovedAnswer.id.asc())
            .all()
        )
        self.index_approved_answers(
            [
                {
                    "approved_id": row.id,
                    "question": row.question,
                    "answer": row.answer,
                    "source_name": row.source_name,
                    "verification_status": row.verification_status,
                    "caution": row.caution,
                }
                for row in approved_rows
            ]
        )

    @staticmethod
    def _chunks_payload(
        db: Session,
        doc: Document,
    ) -> List[Dict[str, Any]]:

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

        lang = detect_language(question)
        fallback_answer = get_fallback_answer(lang, FIXED_FALLBACK_ANSWER)

        result = ai_search.query(
            question,
            top_k=max(top_k, MAX_CITATIONS),
        )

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
                    "verification_status": h.verification_status,
                    "caution": h.caution,
                }
                for h in kw_hits
            ]
        if not hits:
            return RetrievalResponse(
                found=False,
                answer=fallback_answer,
                passages=[],
                reason="no_evidence_found",
            )

        # Filter weak and unrelated secondary matches.
        hits = _filter_relevant_hits(hits)

        if not hits:
            return RetrievalResponse(
                found=False,
                answer=fallback_answer,
                passages=[],
                reason="no_relevant_evidence",
            )

        # Use the complete answer belonging to the selected result: prefer a
        # comparably relevant admin-verified answer over generic matches.
        best = _select_answer_hit(hits)

        passages: List[RetrievedPassage] = []

        # Lead with the answer's own source so citations and the answer
        # classification agree with the displayed answer.
        for hit in [best] + [h for h in hits if h is not best]:
            passages.append(
                RetrievedPassage(
                    filename=str(hit.get("document") or "document"),
                    page_number=int(hit.get("page") or 1),
                    passage=(
                        hit.get("passage_text")
                        or hit.get("answer_text")
                        or hit.get("text")
                        or ""
                    ),
                    document_id=hit.get("document_id"),
                    version=hit.get("version"),
                    score=hit.get("score"),
                    verification_status=hit.get("verification_status"),
                    caution=hit.get("caution"),
                )
            )

        grounded_answer = (
            best.get("answer_text")
            or best.get("text")
            or best.get("passage_text")
            or ""
        ).strip()

        if not grounded_answer:
            return RetrievalResponse(
                found=False,
                answer=fallback_answer,
                passages=[],
                reason="empty_answer",
            )

        return RetrievalResponse(
            found=True,
            answer=format_grounded_answer(question, grounded_answer, lang, _casual_answer),
            passages=passages,
            reason=None,
        )

    # ---------- index lifecycle hooks ----------

    def index_document(
        self,
        document_id: int,
        chunks: List[Dict[str, Any]],
    ) -> None:

        if chunks:
            ai_search.replace_document_chunks(chunks)
        else:
            ai_search.remove_document_id(document_id)

    def remove_document_from_index(
        self,
        document_id: int,
    ) -> None:

        ai_search.remove_document_id(document_id)

    def index_approved_answers(self, items: List[Dict[str, Any]]) -> None:
        ai_search.replace_approved_answers(items)
