"""Chat endpoint grounded in uploaded campus documents."""

import logging
from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Document, UnansweredQuestion
from ..schemas import ChatRequest, ChatResponse, SourceCitation
from ..services.retrieval_service import (
    FIXED_FALLBACK_ANSWER,
    RetrievalResponse,
    get_retrieval_service,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


def _filter_active_citations(
    passages: List, db: Session
) -> List:
    """Drop citations whose referenced document is missing or inactive.

    Passages with document_id=None are kept (the retrieval service took
    responsibility for their validity). Prevents stale citations from
    reaching the frontend even if the retrieval index is outdated.
    """
    if not passages:
        return []
    cited_doc_ids = {
        p.document_id for p in passages if p.document_id is not None
    }
    if not cited_doc_ids:
        return list(passages)
    active_doc_ids = {
        row[0]
        for row in db.query(Document.id)
        .filter(
            Document.is_active.is_(True),
            Document.id.in_(cited_doc_ids),
        )
        .all()
    }
    return [
        p for p in passages
        if p.document_id is None or p.document_id in active_doc_ids
    ]


def _safe_retrieve(question: str, db: Session, top_k: int):
    """Call the retrieval service and convert any exception into a clean fallback."""
    service = get_retrieval_service()
    try:
        result = service.retrieve_and_answer(question=question, db=db, top_k=top_k)
        if result is None:
            result = RetrievalResponse(
                found=False,
                answer=FIXED_FALLBACK_ANSWER,
                reason="retrieval_error",
            )
        # Backstop: filter citations to currently-active documents only
        result.passages = _filter_active_citations(result.passages, db)
        if result.passages and not result.found:
            # Service returned passages but claimed found=False — trust the passages
            result.found = True
        return result
    except Exception:
        logger.exception("Retrieval service raised an exception; returning fallback")
        return RetrievalResponse(
            found=False,
            answer=FIXED_FALLBACK_ANSWER,
            reason="retrieval_error",
        )


@router.post(
    "",
    response_model=ChatResponse,
    summary="Ask a campus FAQ question",
    description=(
        "Delegates retrieval and answer generation to the configured AI retrieval "
        "service. Returns grounded citations (filename, page_number, passage) when "
        "evidence is found, or a fixed fallback message while logging unanswered questions."
    ),
)
def ask_question(
    payload: ChatRequest,
    db: Session = Depends(get_db),
) -> ChatResponse:
    """Process a student question through the retrieval service interface."""
    result = _safe_retrieve(payload.question, db, payload.top_k)
    retrieval_service = get_retrieval_service()

    if result.found and result.passages:
        sources = [
            SourceCitation(
                filename=p.filename,
                page_number=p.page_number,
                passage=p.passage,
                document_id=p.document_id,
                version=p.version,
                score=p.score,
            )
            for p in result.passages
        ]
        return ChatResponse(
            question=payload.question,
            answer=result.answer,
            grounded=True,
            sources=sources,
        )

    unanswered = UnansweredQuestion(
        question=payload.question,
        reason=result.reason or "no_evidence_found",
        resolved=False,
    )
    db.add(unanswered)
    db.commit()

    note = (
        "AI retrieval module is not integrated yet; fallback returned."
        if not retrieval_service.is_integrated
        else None
    )
    return ChatResponse(
        question=payload.question,
        answer=FIXED_FALLBACK_ANSWER,
        grounded=False,
        sources=[],
        note=note,
    )
