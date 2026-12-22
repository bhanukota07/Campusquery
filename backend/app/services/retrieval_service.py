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


@dataclass
class RetrievalResponse:
    """Structured result returned by a retrieval service implementation."""

    found: bool
    answer: str
    passages: List[RetrievedPassage] = field(default_factory=list)
    reason: Optional[str] = None


class BaseRetrievalService(ABC):
    """Abstract interface that Member 3's AI + FAISS module should implement.

    Keeping this contract separate allows the backend routes and database layer
    to stay decoupled from the internal function names and vector store logic
    chosen by the AI module.
    """

    is_integrated: bool = False

    @abstractmethod
    def retrieve_and_answer(
        self,
        question: str,
        db: Session,
        top_k: int = 3,
    ) -> RetrievalResponse:
        """Retrieve relevant active document passages and generate a grounded answer."""

    def index_document(self, document_id: int, chunks: List[Dict[str, Any]]) -> None:
        """Hook called after PDF extraction or reactivation so the AI module can update its FAISS index.

        Each item in ``chunks`` contains:
        ``chunk_id`` (int), ``document_id`` (int), ``filename`` (str), ``version`` (int),
        ``page_number`` (int, 1-indexed), ``chunk_index`` (int), and ``content`` (str).
        """
        return None

    def remove_document_from_index(self, document_id: int) -> None:
        """Hook called when a document is deactivated or deleted."""
        return None


class PlaceholderRetrievalService(BaseRetrievalService):
    """Default stub used until Member 3's AI retrieval module is connected.

    Does not implement a duplicate AI engine; always returns the fixed fallback
    so unanswered questions are logged cleanly without fabricated answers.
    """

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
    """Swap in Member 3's AI retrieval service implementation at startup or in tests."""
    global _retrieval_service
    _retrieval_service = service
