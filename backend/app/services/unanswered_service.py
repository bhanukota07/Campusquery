"""Unanswered question analytics, clustering, workflow management, and verified answer indexing."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Optional, Set

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai_engine.multilingual import normalize_query_for_search  # noqa: E402

from ..models import ApprovedAnswer, UnansweredQuestion
from ..schemas import (
    ApprovedAnswerCreate,
    TopicCountResponse,
    UnansweredAnalyticsResponse,
    UnansweredClusterResponse,
    UnansweredQuestionResponse,
)
from .retrieval_service import get_retrieval_service

ALLOWED_VERIFICATION_STATUSES = {
    "admin_verified",
    "official_page_claim",
    "official_page_claim_with_revision_warning",
    "official_page_claim_verify_terms",
    "official_page_claim_verify_current",
    "official_page_claim_caution",
    "not_verified_or_dynamic",
}

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "what", "when", "where",
    "which", "who", "how", "why", "do", "does", "did", "can", "could", "to",
    "of", "in", "on", "for", "with", "at", "by", "from", "and", "or", "my",
    "me", "please", "tell", "about", "get", "much",
}

_TOPIC_KEYWORDS: List[tuple[str, Set[str]]] = [
    ("Fees & Payments", {"fee", "fees", "tuition", "payment", "pay", "fine", "scholarship", "refund"}),
    ("Hostel & Mess", {"hostel", "mess", "room", "curfew", "warden", "food", "breakfast", "dinner", "lunch"}),
    ("Exams & Results", {"exam", "exams", "examination", "timetable", "result", "results", "hall", "ticket", "marks", "cgpa"}),
    ("Admissions", {"admission", "admissions", "eapcet", "seat", "counseling", "join", "eligibility"}),
    ("Certificates & Docs", {"bonafide", "certificate", "tc", "transfer", "transcript", "memo", "id"}),
    ("Library & Campus", {"library", "bus", "transport", "wifi", "lab", "timing", "timings", "holiday", "holidays", "calendar"}),
]


def normalize_question_key(question: str) -> str:
    """Build a canonical key for duplicate detection and grouping across Telugu/Tenglish/English."""
    expanded = normalize_query_for_search(question or "")
    tokens = [
        t
        for t in re.findall(r"[a-z0-9\u0C00-\u0C7F]+", expanded.lower())
        if t not in _STOPWORDS
    ]
    if not tokens:
        tokens = re.findall(r"[a-z0-9\u0C00-\u0C7F]+", (question or "").lower())
    return " ".join(tokens).strip() or (question or "").strip().lower()


def _token_set(question: str) -> Set[str]:
    return set(normalize_question_key(question).split())


def _jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def infer_topic(question: str) -> str:
    """Infer a human-readable campus topic for analytics."""
    tokens = _token_set(question)
    for topic, kws in _TOPIC_KEYWORDS:
        if tokens & kws:
            return topic
    return "General"


def build_unanswered_analytics(
    db: Session,
    search: Optional[str] = None,
    status_filter: Optional[str] = None,
) -> UnansweredAnalyticsResponse:
    """Compute counts, top missing topics, and grouped similar-question clusters."""
    all_items = (
        db.query(UnansweredQuestion)
        .order_by(UnansweredQuestion.created_at.desc())
        .all()
    )

    pending_count = sum(1 for item in all_items if (item.status or "pending") == "pending")
    reviewed_count = sum(1 for item in all_items if item.status == "reviewed")
    resolved_count = sum(1 for item in all_items if item.status == "resolved")
    dismissed_count = sum(1 for item in all_items if item.status == "dismissed")

    topic_counter: Counter[str] = Counter()
    for item in all_items:
        if (item.status or "pending") != "dismissed":
            topic_counter[infer_topic(item.question)] += 1

    filtered = all_items
    if status_filter:
        filtered = [item for item in filtered if (item.status or "pending") == status_filter]
    if search and search.strip():
        needle = search.strip().lower()
        filtered = [
            item
            for item in filtered
            if needle in item.question.lower() or needle in (item.reason or "").lower()
        ]

    # Greedy clustering by normalized key or token Jaccard >= 0.55
    clusters_raw: List[Dict[str, Any]] = []
    for item in filtered:
        tokens = _token_set(item.question)
        norm_key = normalize_question_key(item.question)
        placed = False
        for cluster in clusters_raw:
            if norm_key == cluster["norm_key"] or _jaccard(tokens, cluster["tokens"]) >= 0.55:
                cluster["items"].append(item)
                placed = True
                break
        if not placed:
            clusters_raw.append(
                {
                    "norm_key": norm_key,
                    "tokens": tokens,
                    "items": [item],
                }
            )

    clusters: List[UnansweredClusterResponse] = []
    for cl in clusters_raw:
        items_in_cluster: List[UnansweredQuestion] = cl["items"]
        # Representative = most frequent exact text, tie-broken by latest
        text_counts = Counter(i.question for i in items_in_cluster)
        rep_question = text_counts.most_common(1)[0][0]
        latest_at = max(i.created_at for i in items_in_cluster)
        statuses = [(i.status or "pending") for i in items_in_cluster]
        if "pending" in statuses:
            agg_status = "pending"
        elif "reviewed" in statuses:
            agg_status = "reviewed"
        elif "resolved" in statuses:
            agg_status = "resolved"
        else:
            agg_status = "dismissed"

        clusters.append(
            UnansweredClusterResponse(
                representative_question=rep_question,
                question_ids=[i.id for i in items_in_cluster],
                frequency=len(items_in_cluster),
                latest_asked_at=latest_at,
                status=agg_status,
                topic=infer_topic(rep_question),
                questions=[UnansweredQuestionResponse.model_validate(i) for i in items_in_cluster],
            )
        )

    clusters.sort(key=lambda c: (c.frequency, c.latest_asked_at), reverse=True)
    top_topics = [
        TopicCountResponse(topic=topic, count=count)
        for topic, count in topic_counter.most_common(6)
    ]

    return UnansweredAnalyticsResponse(
        total_unanswered=len(all_items),
        pending_count=pending_count,
        reviewed_count=reviewed_count,
        resolved_count=resolved_count,
        dismissed_count=dismissed_count,
        top_topics=top_topics,
        clusters=clusters,
    )


def update_question_workflow_status(
    db: Session,
    question_id: int,
    new_status: str,
    admin_id: int,
) -> UnansweredQuestion:
    """Update status ('pending', 'reviewed', 'dismissed', 'resolved') and audit fields."""
    item = (
        db.query(UnansweredQuestion)
        .filter(UnansweredQuestion.id == question_id)
        .first()
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Unanswered question not found.",
        )

    item.status = new_status
    item.resolved = new_status == "resolved"
    item.reviewed_by = admin_id
    item.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(item)
    return item


def approved_answers_payload(db: Session) -> List[Dict[str, Any]]:
    """Build retrieval payload for all active admin-approved answers."""
    rows = (
        db.query(ApprovedAnswer)
        .filter(ApprovedAnswer.is_active.is_(True))
        .order_by(ApprovedAnswer.id.asc())
        .all()
    )
    return [
        {
            "approved_id": row.id,
            "question": row.question,
            "answer": row.answer,
            "source_name": row.source_name,
            "verification_status": row.verification_status,
            "caution": row.caution,
        }
        for row in rows
    ]


def approve_unanswered_question(
    db: Session,
    question_id: int,
    payload: ApprovedAnswerCreate,
    admin_id: int,
) -> ApprovedAnswer:
    """Create a verified ApprovedAnswer, mark matching questions resolved, and index it."""
    if payload.verification_status not in ALLOWED_VERIFICATION_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid verification_status: {payload.verification_status}",
        )

    item = (
        db.query(UnansweredQuestion)
        .filter(UnansweredQuestion.id == question_id)
        .first()
    )
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Unanswered question not found.",
        )

    norm_key = normalize_question_key(item.question)
    existing = (
        db.query(ApprovedAnswer)
        .filter(ApprovedAnswer.normalized_question == norm_key)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An approved answer already exists for this question.",
        )

    approved = ApprovedAnswer(
        question=item.question,
        normalized_question=norm_key,
        answer=payload.answer,
        source_name=payload.source_name,
        verification_status=payload.verification_status,
        caution=payload.caution.strip() if payload.caution and payload.caution.strip() else None,
        approved_by=admin_id,
        source_question_id=item.id,
        is_active=True,
    )
    db.add(approved)

    # Mark target question and any identical-normalized pending/reviewed duplicates as resolved.
    now = datetime.now(timezone.utc)
    candidates = (
        db.query(UnansweredQuestion)
        .filter(UnansweredQuestion.status.in_(["pending", "reviewed"]))
        .all()
    )
    for cand in candidates:
        if cand.id == item.id or normalize_question_key(cand.question) == norm_key:
            cand.status = "resolved"
            cand.resolved = True
            cand.reviewed_by = admin_id
            cand.reviewed_at = now

    try:
        db.commit()
    except IntegrityError:
        # Lost the race to a concurrent approval of the same normalized question;
        # the UNIQUE constraint rejected this one.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An approved answer already exists for this question.",
        )
    db.refresh(approved)

    get_retrieval_service().index_approved_answers(approved_answers_payload(db))
    return approved


def reindex_all_approved_answers(db: Session) -> int:
    """Safely re-index all active approved answers into the retrieval service."""
    payload = approved_answers_payload(db)
    get_retrieval_service().index_approved_answers(payload)
    return len(payload)
