"""Admin authentication and unanswered question management routes."""

from datetime import datetime, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Admin, ApprovedAnswer, UnansweredQuestion
from ..schemas import (
    AdminCreate,
    AdminLogin,
    AdminResponse,
    ApprovedAnswerCreate,
    ApprovedAnswerResponse,
    TokenResponse,
    UnansweredAnalyticsResponse,
    UnansweredQuestionResponse,
    UnansweredResolveUpdate,
    UnansweredStatusUpdate,
)
from ..services.auth_service import (
    authenticate_admin,
    create_access_token,
    create_admin,
    get_current_admin,
)
from ..services.unanswered_service import (
    approve_unanswered_question,
    build_unanswered_analytics,
    reindex_all_approved_answers,
    update_question_workflow_status,
)

router = APIRouter(prefix="/admin", tags=["admin"])


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Admin login",
)
def login_admin(
    payload: AdminLogin,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate an admin user and return a JWT bearer token."""
    admin = authenticate_admin(db, payload.username, payload.password)
    if not admin:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(data={"sub": admin.username, "admin_id": admin.id})
    return TokenResponse(access_token=token)


@router.post(
    "/register",
    response_model=AdminResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new admin account (Admin only)",
)
def register_admin(
    payload: AdminCreate,
    db: Session = Depends(get_db),
    _current_admin: Admin = Depends(get_current_admin),
) -> AdminResponse:
    """Create a new administrator account."""
    return create_admin(db=db, username=payload.username, password=payload.password)


@router.get(
    "/me",
    response_model=AdminResponse,
    summary="Get current authenticated admin",
)
def get_me(current_admin: Admin = Depends(get_current_admin)) -> AdminResponse:
    """Return details of the currently authenticated admin."""
    return current_admin


@router.get(
    "/unanswered",
    response_model=List[UnansweredQuestionResponse],
    summary="List unanswered questions (Admin only)",
)
def list_unanswered_questions(
    resolved: Optional[bool] = None,
    db: Session = Depends(get_db),
    _current_admin: Admin = Depends(get_current_admin),
) -> List[UnansweredQuestionResponse]:
    """Retrieve logged unanswered questions for admin review."""
    query = db.query(UnansweredQuestion)
    if resolved is not None:
        query = query.filter(UnansweredQuestion.resolved.is_(resolved))
    return query.order_by(UnansweredQuestion.created_at.desc()).all()


@router.patch(
    "/unanswered/{question_id}",
    response_model=UnansweredQuestionResponse,
    summary="Mark unanswered question resolved/unresolved (Admin only)",
)
def update_unanswered_status(
    question_id: int,
    payload: UnansweredResolveUpdate,
    db: Session = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
) -> UnansweredQuestionResponse:
    """Update resolution status of an unanswered question."""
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
    item.resolved = payload.resolved
    item.status = "resolved" if payload.resolved else "pending"
    item.reviewed_by = current_admin.id
    item.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(item)
    return item


@router.get(
    "/unanswered/analytics",
    response_model=UnansweredAnalyticsResponse,
    summary="Get unanswered question analytics and grouped clusters (Admin only)",
)
def get_unanswered_analytics(
    search: Optional[str] = None,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db),
    _current_admin: Admin = Depends(get_current_admin),
) -> UnansweredAnalyticsResponse:
    """Return summary counts, top missing topics, and grouped similar unanswered questions."""
    return build_unanswered_analytics(db=db, search=search, status_filter=status_filter)


@router.patch(
    "/unanswered/{question_id}/status",
    response_model=UnansweredQuestionResponse,
    summary="Update workflow status of an unanswered question (Admin only)",
)
def set_unanswered_workflow_status(
    question_id: int,
    payload: UnansweredStatusUpdate,
    db: Session = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
) -> UnansweredQuestionResponse:
    """Mark an unanswered question as pending, reviewed, dismissed, or resolved."""
    return update_question_workflow_status(
        db=db,
        question_id=question_id,
        new_status=payload.status,
        admin_id=current_admin.id,
    )


@router.post(
    "/unanswered/{question_id}/approve",
    response_model=ApprovedAnswerResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Approve and index a verified answer for an unanswered question (Admin only)",
)
def approve_question(
    question_id: int,
    payload: ApprovedAnswerCreate,
    db: Session = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
) -> ApprovedAnswerResponse:
    """Store an admin-verified answer and index it into the retrieval engine."""
    return approve_unanswered_question(
        db=db,
        question_id=question_id,
        payload=payload,
        admin_id=current_admin.id,
    )


@router.get(
    "/approved-answers",
    response_model=List[ApprovedAnswerResponse],
    summary="List admin-approved answers (Admin only)",
)
def list_approved_answers(
    db: Session = Depends(get_db),
    _current_admin: Admin = Depends(get_current_admin),
) -> List[ApprovedAnswerResponse]:
    """List all admin-verified answers ordered newest first."""
    return db.query(ApprovedAnswer).order_by(ApprovedAnswer.created_at.desc()).all()


@router.post(
    "/approved-answers/reindex",
    summary="Re-index all active admin-approved answers (Admin only)",
)
def reindex_approved(
    db: Session = Depends(get_db),
    _current_admin: Admin = Depends(get_current_admin),
) -> Dict[str, int]:
    """Safely rebuild approved-answer entries in the retrieval index."""
    count = reindex_all_approved_answers(db=db)
    return {"reindexed": count}
