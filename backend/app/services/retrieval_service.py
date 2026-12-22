
"""Retrieval service interface for integrating Member 3's AI/FAISS module."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session


FIXED_FALLBACK_ANSWER = (
    "I'm sorry, I couldn't find verified information in the uploaded campus "
    "documents to answer your question. Your question has been logged for review."
)


@dataclass
class RetrievedPassage:
    """Single grounded passage returned by the AI retrieval engine."""

    filename: str
    page_number: int
    passage: str
    document_id: Optional[int] = None
    version: Optional[int] = None
    score: Optional[float] = None
    verification_status: Optional[str] = None
    caution: Optional[str] = None


@dataclass
class RetrievalResponse:
    """Structured result returned by a retrieval service implementation."""

    found: bool
    answer: str
    passages: List[RetrievedPassage] = field(default_factory=list)
    reason: Optional[str] = None


class BaseRetrievalService(ABC):
    """Interface for the AI + FAISS retrieval implementation."""

    is_integrated: bool = False

    @abstractmethod
    def retrieve_and_answer(
        self,
        question: str,
        db: Session,
        top_k: int = 3,
    ) -> RetrievalResponse:
        """Retrieve relevant active document passages."""

    def index_document(
        self,
        document_id: int,
        chunks: List[Dict[str, Any]],
    ) -> None:
        """Hook called after PDF extraction or document reactivation."""
        return None

    def remove_document_from_index(self, document_id: int) -> None:
        """Hook called when a document is deactivated or deleted."""
        return None

    def index_approved_answers(self, items: List[Dict[str, Any]]) -> None:
        """Hook called when admin-verified answers are approved or re-indexed."""
        return None


class PlaceholderRetrievalService(BaseRetrievalService):
    """Fallback service used when the AI retrieval module is unavailable."""

    is_integrated: bool = False

    def retrieve_and_answer(
        self,
        question: str,
        db: Session,
        top_k: int = 3,
    ) -> RetrievalResponse:
        return RetrievalResponse(
            found=False,
            answer=FIXED_FALLBACK_ANSWER,
            passages=[],
            reason="ai_module_not_integrated",
        )


_retrieval_service: BaseRetrievalService = PlaceholderRetrievalService()


def get_retrieval_service() -> BaseRetrievalService:
    """Return the active retrieval service instance."""
    return _retrieval_service


def set_retrieval_service(service: BaseRetrievalService) -> None:
    """Set the active retrieval service."""
    global _retrieval_service
    _retrieval_service = service
