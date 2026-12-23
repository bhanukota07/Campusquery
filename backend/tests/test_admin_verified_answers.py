"""Regression tests for admin-verified answer retrieval and display.

Covers the bug where an approved answer's stored text was replaced by the
embedding text ("Category: admin_verified / Question: ...") during hit
cleanup, so students saw the question and category instead of the answer
the admin entered.
"""

from pathlib import Path
import sys
import zlib

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_ROOT.parent
for _p in (str(REPO_ROOT), str(BACKEND_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ai_engine.search as ai_search  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Admin  # noqa: E402
from app.services.auth_service import hash_password  # noqa: E402
from app.services.faiss_retrieval import FaissRetrievalService  # noqa: E402
from app.services.retrieval_service import (  # noqa: E402
    PlaceholderRetrievalService,
    set_retrieval_service,
)

ADMIN_QUESTION = "What is the hostel fee?"
ADMIN_ANSWER = "The hostel fee is Rs. 55,000 per year and includes mess charges."
ADMIN_SOURCE = "Admin Verified Knowledge Base"


class _StubEmbedder:
    """Deterministic stand-in for the SentenceTransformer embedder.

    Hand-set vectors give exact, reproducible similarity scores so retrieval
    assertions do not depend on model weights or network access. The real
    FAISS index, metadata handling, and query path are exercised unchanged.
    """

    model_name = "stub-embedder"
    _DIM = 4

    _VECTORS = {
        "Category: admin_verified\nQuestion: What is the hostel fee?": (
            0.90, 0.30, 0.10, 0.00,
        ),
        "General campus brochure: hostel and fee details.": (
            0.95, 0.15, 0.05, 0.02,
        ),
        "What is the hostel fee?": (1.00, 0.00, 0.00, 0.00),
        "Hostel fee entha?": (0.92, 0.05, 0.03, 0.00),
        "Hostel fee how much": (0.90, 0.08, 0.02, 0.00),
    }

    @property
    def dim(self) -> int:
        return self._DIM

    def _vector(self, text: str) -> np.ndarray:
        values = self._VECTORS.get(text)
        if values is None:
            rng = np.random.default_rng(zlib.crc32(text.encode("utf-8")))
            values = tuple(rng.random(self._DIM))
        arr = np.asarray(values, dtype=np.float32)
        return arr / float(np.linalg.norm(arr))

    def encode(self, texts):
        return np.stack([self._vector(t) for t in texts]).astype(np.float32)

    def encode_query(self, text):
        return self.encode([text])[:1]


@pytest.fixture()
def stub_index(tmp_path, monkeypatch):
    """Isolated FAISS engine: stub embedder, fresh index, temporary paths."""
    monkeypatch.setattr(ai_search, "_embedder", _StubEmbedder())
    monkeypatch.setattr(ai_search, "_loaded", True)
    monkeypatch.setattr(ai_search, "_engine", ai_search.KnowledgeIndex())
    monkeypatch.setattr(ai_search, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ai_search, "INDEX_PATH", tmp_path / "faiss.index")
    monkeypatch.setattr(ai_search, "META_PATH", tmp_path / "chunks_meta.json")
    monkeypatch.setattr(ai_search, "KB_DATASET_STATE", tmp_path / "raghu_faqs.sha256")
    monkeypatch.setattr(ai_search, "WEBSITE_STATE", tmp_path / "website_pages.sha256")


@pytest.fixture()
def api_client(tmp_path, monkeypatch):
    """TestClient over an isolated temporary SQLite DB (same pattern as test_api)."""
    import app.main as main_module

    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("CAMPUSQUERY_SKIP_AI_STARTUP", "1")

    test_engine = create_engine(
        f"sqlite:///{tmp_path / 'admin_kb_test.db'}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine
    )
    Base.metadata.create_all(bind=test_engine)
    monkeypatch.setattr(main_module, "engine", test_engine)
    monkeypatch.setattr(main_module, "SessionLocal", TestingSessionLocal)

    db = TestingSessionLocal()
    db.add(
        Admin(
            username="admin",
            hashed_password=hash_password("secret123"),
            is_active=True,
        )
    )
    db.commit()
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    set_retrieval_service(PlaceholderRetrievalService())
    test_engine.dispose()


def _approved_item(answer: str = ADMIN_ANSWER, question: str = ADMIN_QUESTION) -> dict:
    return {
        "approved_id": 1,
        "question": question,
        "answer": answer,
        "source_name": ADMIN_SOURCE,
        "verification_status": "admin_verified",
        "caution": None,
    }


def test_english_question_returns_stored_admin_answer(stub_index):
    """English question: the admin's stored answer is displayed, not the question."""
    service = FaissRetrievalService()
    service.index_approved_answers([_approved_item()])

    result = service.retrieve_and_answer(ADMIN_QUESTION, db=None, top_k=3)

    assert result.found is True
    assert ADMIN_ANSWER in result.answer
    # The embedding text (category + question) must not be shown as the answer.
    assert "Category: admin_verified" not in result.answer
    assert result.passages[0].verification_status == "admin_verified"
    assert ADMIN_ANSWER in result.passages[0].passage


def test_tenglish_question_returns_stored_admin_answer(stub_index):
    """Telugu-English (Tenglish) question: same admin answer, verbatim."""
    service = FaissRetrievalService()
    service.index_approved_answers([_approved_item()])

    result = service.retrieve_and_answer("Hostel fee entha?", db=None, top_k=3)

    assert result.found is True
    assert ADMIN_ANSWER in result.answer
    assert "Category: admin_verified" not in result.answer


def test_admin_answer_survives_query_hit_expansion(stub_index):
    """_expand_pdf_hit must not overwrite a dedicated admin answer/passage."""
    engine = ai_search._engine
    engine.rebuild(
        [
            {
                "document": ADMIN_SOURCE,
                "page": 1,
                "text": "Category: admin_verified\nQuestion: What is the hostel fee?",
                "chunk_index": 0,
                "answer_text": ADMIN_ANSWER,
                "passage_text": f"Q: {ADMIN_QUESTION}\nA: {ADMIN_ANSWER}",
                "verification_status": "admin_verified",
            }
        ]
    )

    hits = engine.query(ADMIN_QUESTION, top_k=1)

    assert hits
    assert hits[0].answer_text == ADMIN_ANSWER
    assert hits[0].passage_text == f"Q: {ADMIN_QUESTION}\nA: {ADMIN_ANSWER}"
    assert hits[0].verification_status == "admin_verified"


def test_missing_admin_answer_is_not_fabricated(stub_index):
    """A blank admin answer is never indexed; retrieval falls back without inventing one."""
    service = FaissRetrievalService()
    service.index_approved_answers([_approved_item(answer="   ")])

    result = service.retrieve_and_answer(ADMIN_QUESTION, db=None, top_k=3)

    assert result.found is False
    assert result.answer  # localized fallback, never empty
    assert "Category: admin_verified" not in result.answer


def test_admin_verified_answer_precedence_over_generic_match(stub_index):
    """A comparably relevant admin-verified answer wins over a generic match."""
    service = FaissRetrievalService()
    service.index_approved_answers([_approved_item()])
    ai_search.replace_document_chunks(
        [
            {
                "chunk_id": 1,
                "document_id": 1,
                "filename": "brochure.pdf",
                "version": 1,
                "page_number": 1,
                "chunk_index": 0,
                "content": "General campus brochure: hostel and fee details.",
            }
        ]
    )

    # The generic brochure chunk scores slightly higher, but the
    # admin-verified answer is within the relevance gap and must take over.
    result = service.retrieve_and_answer(ADMIN_QUESTION, db=None, top_k=3)

    assert ADMIN_ANSWER in result.answer
    assert result.passages[0].verification_status == "admin_verified"


def test_multiple_admin_records_select_most_relevant(stub_index):
    """With several admin-verified records, the strongest match supplies the answer."""
    service = FaissRetrievalService()
    service.index_approved_answers(
        [
            {
                "approved_id": 1,
                "question": "What is the library timing?",
                "answer": "The library is open from 8 AM to 8 PM.",
                "source_name": ADMIN_SOURCE,
                "verification_status": "admin_verified",
                "caution": None,
            },
            _approved_item(),
        ]
    )

    result = service.retrieve_and_answer(ADMIN_QUESTION, db=None, top_k=3)

    assert result.found is True
    assert ADMIN_ANSWER in result.answer
    assert "The library is open from 8 AM to 8 PM." not in result.answer


def test_api_admin_approval_and_chat_flow(api_client, stub_index):
    """End-to-end: chat fallback -> admin approval -> grounded admin answer with citation."""
    client = api_client
    set_retrieval_service(FaissRetrievalService())

    # First ask: no evidence yet -> fallback, question logged for admin review.
    first = client.post("/api/v1/chat", json={"question": ADMIN_QUESTION})
    assert first.status_code == 200
    assert first.json()["grounded"] is False

    login = client.post(
        "/api/v1/admin/login",
        json={"username": "admin", "password": "secret123"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    logged = client.get("/api/v1/admin/unanswered", headers=headers).json()
    assert logged
    question_id = logged[0]["id"]

    # Blank answers are rejected by validation (422), not silently accepted.
    blank = client.post(
        f"/api/v1/admin/unanswered/{question_id}/approve",
        headers=headers,
        json={"answer": "   "},
    )
    assert blank.status_code == 422

    # Admin approves the verified answer; it is stored and indexed.
    approved = client.post(
        f"/api/v1/admin/unanswered/{question_id}/approve",
        headers=headers,
        json={
            "answer": ADMIN_ANSWER,
            "source_name": ADMIN_SOURCE,
            "verification_status": "admin_verified",
            "caution": "Amount may vary by academic year.",
        },
    )
    assert approved.status_code == 201
    assert approved.json()["answer"] == ADMIN_ANSWER
    assert approved.json()["verification_status"] == "admin_verified"

    # Same question now returns the admin-verified answer, not question text.
    second = client.post("/api/v1/chat", json={"question": ADMIN_QUESTION})
    assert second.status_code == 200
    body = second.json()
    assert body["grounded"] is True
    assert ADMIN_ANSWER in body["answer"]
    assert "Category: admin_verified" not in body["answer"]
    assert body["answer_status"] == "admin_verified"

    # The answer carries its admin-verified source citation.
    assert body["sources"], "admin answer must carry a source citation"
    src = body["sources"][0]
    assert src["filename"] == ADMIN_SOURCE
    assert src["verification_status"] == "admin_verified"
    assert ADMIN_ANSWER in src["passage"]