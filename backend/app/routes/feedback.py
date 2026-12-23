"""Feedback submission and admin review routes."""

from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Admin, Feedback
from ..schemas import FeedbackCreate, FeedbackResponse
from ..services.auth_service import get_current_admin

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post(
    "",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit feedback on a chat response",
)
def submit_feedback(
    payload: FeedbackCreate,
    db: Session = Depends(get_db),
) -> FeedbackResponse:
    """Store user feedback for a chatbot answer."""
    entry = Feedback(
        question=payload.question,
        answer=payload.answer,
        rating=payload.rating,
        comment=payload.comment,
        source_filename=payload.source_filename,
        page_number=payload.page_number,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


@router.get(
    "",
    response_model=List[FeedbackResponse],
    summary="List all submitted feedback (Admin only)",
)
def list_feedback(
    db: Session = Depends(get_db),
    _current_admin: Admin = Depends(get_current_admin),
) -> List[FeedbackResponse]:
    """Retrieve all user feedback ordered from newest to oldest."""
    return db.query(Feedback).order_by(Feedback.created_at.desc()).all()
