
"""Chat endpoint with source verification metadata."""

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
    passages: List,
    db: Session,
) -> List:
    """Remove citations belonging to inactive or missing uploaded documents."""

    if not passages:
        return []

    cited_doc_ids = {
        p.document_id
        for p in passages
        if p.document_id is not None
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
        p
        for p in passages
        if p.document_id is None
        or p.document_id in active_doc_ids
    ]


def _safe_retrieve(
    question: str,
    db: Session,
    top_k: int,
):
    """Retrieve evidence safely and handle unexpected errors."""

    service = get_retrieval_service()

    try:
        result = service.retrieve_and_answer(
            question=question,
            db=db,
            top_k=top_k,
        )

        if result is None:
            result = RetrievalResponse(
                found=False,
                answer=FIXED_FALLBACK_ANSWER,
                reason="retrieval_error",
            )

        result.passages = _filter_active_citations(
            result.passages,
            db,
        )

        if result.passages and not result.found:
            result.found = True

        return result

    except Exception:
        logger.exception(
            "Retrieval service raised an exception; returning fallback"
        )

        return RetrievalResponse(
            found=False,
            answer=FIXED_FALLBACK_ANSWER,
            reason="retrieval_error",
        )


def _classify_answer(passages: List) -> str:
    """Determine the answer's verification classification."""

    if not passages:
        return "unknown"

    # The best-matching passage determines the answer classification.
    best = passages[0]

    status = best.verification_status

    # Uploaded PDF passages do not have FAQ verification metadata.
    if status is None:
        return "document_match"

    allowed_statuses = {
        "admin_verified",
        "official_page_claim",
        "official_page_claim_with_revision_warning",
        "official_page_claim_verify_terms",
        "official_page_claim_verify_current",
        "official_page_claim_caution",
        "not_verified_or_dynamic",
    }

    if status not in allowed_statuses:
        return "unknown"

    return status


@router.post(
    "",
    response_model=ChatResponse,
    summary="Ask a campus FAQ question",
    description=(
        "Searches campus knowledge sources and returns relevant citations "
        "with verification classifications."
    ),
)
def ask_question(
    payload: ChatRequest,
    db: Session = Depends(get_db),
) -> ChatResponse:
    """Process a student question through the retrieval service."""

    result = _safe_retrieve(
        payload.question,
        db,
        payload.top_k,
    )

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
                verification_status=p.verification_status,
                caution=p.caution,
            )
            for p in result.passages
        ]

        answer_status = _classify_answer(result.passages)

        return ChatResponse(
            question=payload.question,
            answer=result.answer,
            # This means supporting evidence was retrieved,
            # not that the claim has been independently verified.
            grounded=True,
            sources=sources,
            answer_status=answer_status,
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

    fallback_answer = (
        FIXED_FALLBACK_ANSWER
        if result.found
        else (result.answer or FIXED_FALLBACK_ANSWER)
    )

    return ChatResponse(
        question=payload.question,
        answer=fallback_answer,
        grounded=False,
        sources=[],
        note=note,
        answer_status="unknown",
    )
