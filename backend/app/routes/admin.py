"""Admin authentication and unanswered question management routes."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Admin, UnansweredQuestion
from ..schemas import (
    AdminCreate,
    AdminLogin,
    AdminResponse,
    TokenResponse,
    UnansweredQuestionResponse,
    UnansweredResolveUpdate,
)
from ..services.auth_service import (
    authenticate_admin,
    create_access_token,
    create_admin,
    get_current_admin,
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
    _current_admin: Admin = Depends(get_current_admin),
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
    db.commit()
    db.refresh(item)
    return item
