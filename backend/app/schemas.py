
"""Pydantic schemas for CampusQuery API requests and responses."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


# --- Health ---


class HealthResponse(BaseModel):
    """API health check response."""

    status: str = "healthy"
    service: str = "CampusQuery Backend"
    database: str = "sqlite"
    ai_module_integrated: bool = False


# --- Admin & Auth ---


class AdminLogin(BaseModel):
    """Credentials for admin login."""

    username: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=1, max_length=256)


class AdminCreate(BaseModel):
    """Payload to register a new admin account."""

    username: str = Field(..., min_length=3, max_length=100)
    password: str = Field(..., min_length=6, max_length=256)


class AdminResponse(BaseModel):
    """Public admin user details."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    """JWT bearer token response."""

    access_token: str
    token_type: str = "bearer"


# --- Documents & Chunks ---


class DocumentChunkResponse(BaseModel):
    """Extracted text chunk from a document page."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    page_number: int
    chunk_index: int
    content: str


class DocumentResponse(BaseModel):
    """Metadata for an uploaded PDF document."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    doc_key: str
    version: int
    is_active: bool
    file_size: int
    page_count: int
    uploaded_by: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    chunk_count: int = 0


class DocumentDetailResponse(DocumentResponse):
    """Document metadata along with extracted chunk count."""


class DocumentListResponse(BaseModel):
    """Paginated/filtered list of documents."""

    total: int
    documents: List[DocumentResponse]


class DocumentStatusUpdate(BaseModel):
    """Request to activate or deactivate a document version."""

    is_active: bool


# --- Chat & Retrieval ---


class ChatRequest(BaseModel):
    """Incoming student question."""

    question: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="User question",
    )

    top_k: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Maximum passages to retrieve",
    )

    @field_validator("question")
    @classmethod
    def validate_non_blank_question(cls, value: str) -> str:
        stripped = value.strip()

        if not stripped:
            raise ValueError("Question must not be blank.")

        return stripped


class SourceCitation(BaseModel):
    """Source citation with verification metadata."""

    filename: str = Field(..., description="Source document filename")
    page_number: int = Field(..., ge=1, description="Page number or FAQ entry ID")
    passage: str = Field(..., description="Relevant source passage")

    document_id: Optional[int] = None
    version: Optional[int] = None
    score: Optional[float] = None

    verification_status: Optional[str] = None
    caution: Optional[str] = None


class ChatResponse(BaseModel):
    """Response returned by the chat endpoint."""

    question: str
    answer: str

    # Retained for compatibility with the existing frontend.
    grounded: bool

    sources: List[SourceCitation] = Field(default_factory=list)

    note: Optional[str] = None

    # Describes the verification state of the answer.
    answer_status: str = Field(
        default="unknown",
        description="Verification classification of the answer",
    )


# --- Feedback ---


class FeedbackCreate(BaseModel):
    """User feedback payload."""

    question: str = Field(..., min_length=1, max_length=2000)
    answer: str = Field(..., min_length=1, max_length=5000)
    rating: int = Field(
        ...,
        ge=1,
        le=5,
        description="Rating from 1 (poor) to 5 (excellent)",
    )
    comment: Optional[str] = Field(default=None, max_length=2000)
    source_filename: Optional[str] = Field(default=None, max_length=255)
    page_number: Optional[int] = Field(default=None, ge=1)

    @field_validator("question", "answer")
    @classmethod
    def validate_non_blank_text(cls, value: str) -> str:
        stripped = value.strip()

        if not stripped:
            raise ValueError("Field must not be blank.")

        return stripped


class FeedbackResponse(BaseModel):
    """Stored feedback record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    question: str
    answer: str
    rating: int
    comment: Optional[str] = None
    source_filename: Optional[str] = None
    page_number: Optional[int] = None
    created_at: datetime


# --- Unanswered Questions ---


class UnansweredQuestionResponse(BaseModel):
    """Logged unanswered question for admin review."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    question: str
    reason: Optional[str] = None
    resolved: bool
    status: str = "pending"
    reviewed_by: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime


class UnansweredResolveUpdate(BaseModel):
    """Update resolution status of an unanswered question."""

    resolved: bool


class UnansweredStatusUpdate(BaseModel):
    """Update workflow status of an unanswered question."""

    status: str = Field(..., pattern="^(pending|reviewed|dismissed|resolved)$")


class ApprovedAnswerCreate(BaseModel):
    """Payload to approve and index a verified answer for an unanswered question."""

    answer: str = Field(..., min_length=1, max_length=5000)
    source_name: str = Field(default="Admin Verified Knowledge Base", min_length=1, max_length=255)
    verification_status: str = Field(default="admin_verified", max_length=100)
    caution: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("answer", "source_name")
    @classmethod
    def validate_non_blank_fields(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field must not be blank.")
        return stripped


class ApprovedAnswerResponse(BaseModel):
    """Stored admin-verified answer."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    question: str
    answer: str
    source_name: str
    verification_status: str
    caution: Optional[str] = None
    approved_by: Optional[int] = None
    source_question_id: Optional[int] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class TopicCountResponse(BaseModel):
    """Missing-information topic count."""

    topic: str
    count: int


class UnansweredClusterResponse(BaseModel):
    """Grouped semantically similar unanswered questions."""

    representative_question: str
    question_ids: List[int]
    frequency: int
    latest_asked_at: datetime
    status: str
    topic: str
    questions: List[UnansweredQuestionResponse]


class UnansweredAnalyticsResponse(BaseModel):
    """Aggregated unanswered question intelligence for the admin dashboard."""

    total_unanswered: int
    pending_count: int
    reviewed_count: int
    resolved_count: int
    dismissed_count: int
    top_topics: List[TopicCountResponse]
    clusters: List[UnansweredClusterResponse]
