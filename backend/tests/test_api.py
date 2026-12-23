"""API integration tests for the CampusQuery backend."""

from datetime import timedelta
from pathlib import Path
import sys

import fitz  # PyMuPDF
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Admin, Document, DocumentChunk  # noqa: E402
from app.services import document_service  # noqa: E402
from app.services.auth_service import create_access_token, hash_password  # noqa: E402
from app.services.retrieval_service import (  # noqa: E402
    FIXED_FALLBACK_ANSWER,
    BaseRetrievalService,
    PlaceholderRetrievalService,
    RetrievalResponse,
    RetrievedPassage,
    set_retrieval_service,
)


def _make_sample_pdf(text: str = "Campus library is open from 8 AM to 10 PM.") -> bytes:
    """Create a valid in-memory single-page PDF using PyMuPDF."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide a TestClient backed by an isolated temporary SQLite DB and upload dir."""
    import app.main as main_module  # noqa: E402

    db_file = tmp_path / "test_campusquery.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("CAMPUSQUERY_SKIP_AI_STARTUP", "1")

    test_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    monkeypatch.setattr(main_module, "engine", test_engine)
    monkeypatch.setattr(main_module, "SessionLocal", TestingSessionLocal)

    # Seed one test admin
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
    set_retrieval_service(PlaceholderRetrievalService())

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    set_retrieval_service(PlaceholderRetrievalService())
    test_engine.dispose()


def _login_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/v1/admin/login",
        json={"username": "admin", "password": "secret123"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_check(client: TestClient):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert data["ai_module_integrated"] is False


def test_admin_auth_and_protection(client: TestClient):
    # Unauthenticated access to protected endpoints fails
    assert client.get("/api/v1/admin/me").status_code == 401
    assert client.get("/api/v1/admin/unanswered").status_code == 401
    assert client.get("/api/v1/feedback").status_code == 401

    # Invalid login fails
    bad = client.post(
        "/api/v1/admin/login",
        json={"username": "admin", "password": "wrong"},
    )
    assert bad.status_code == 401

    # Valid login succeeds
    headers = _login_headers(client)
    me = client.get("/api/v1/admin/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == "admin"

    # Register another admin
    reg = client.post(
        "/api/v1/admin/register",
        json={"username": "admin2", "password": "password123"},
        headers=headers,
    )
    assert reg.status_code == 201
    assert reg.json()["username"] == "admin2"


def test_pdf_upload_validation_and_versioning(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    headers = _login_headers(client)

    # Unauthenticated upload rejected
    pdf_bytes = _make_sample_pdf()
    unauth = client.post(
        "/api/v1/documents/upload",
        files={"file": ("handbook.pdf", pdf_bytes, "application/pdf")},
    )
    assert unauth.status_code == 401

    # Non-PDF extension rejected
    bad_ext = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 400

    # Fake PDF header rejected
    bad_header = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("fake.pdf", b"not-a-pdf", "application/pdf")},
    )
    assert bad_header.status_code == 400

    # Oversized file rejected
    monkeypatch.setattr(document_service, "MAX_UPLOAD_BYTES", 10)
    oversized = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("big.pdf", pdf_bytes, "application/pdf")},
    )
    assert oversized.status_code == 413
    monkeypatch.setattr(document_service, "MAX_UPLOAD_BYTES", 10 * 1024 * 1024)

    # Valid upload v1
    up1 = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("handbook.pdf", pdf_bytes, "application/pdf")},
    )
    assert up1.status_code == 201
    doc1 = up1.json()
    assert doc1["version"] == 1
    assert doc1["is_active"] is True
    assert doc1["page_count"] == 1
    assert doc1["chunk_count"] >= 1

    # Valid upload v2 deactivates v1
    up2 = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("handbook.pdf", _make_sample_pdf("Updated v2 text."), "application/pdf")},
    )
    assert up2.status_code == 201
    doc2 = up2.json()
    assert doc2["version"] == 2
    assert doc2["is_active"] is True

    # List active only -> only v2 (and chunk_count is populated)
    active_list = client.get("/api/v1/documents?active_only=true")
    assert active_list.status_code == 200
    assert active_list.json()["total"] == 1
    assert active_list.json()["documents"][0]["id"] == doc2["id"]
    assert active_list.json()["documents"][0]["chunk_count"] >= 1

    # Toggle v1 back to active
    patch = client.patch(
        f"/api/v1/documents/{doc1['id']}/status",
        headers=headers,
        json={"is_active": True},
    )
    assert patch.status_code == 200
    assert patch.json()["is_active"] is True

    # Delete v1
    delete_resp = client.delete(f"/api/v1/documents/{doc1['id']}", headers=headers)
    assert delete_resp.status_code == 204
    assert client.get(f"/api/v1/documents/{doc1['id']}").status_code == 404


def test_chat_fallback_and_unanswered_logging(client: TestClient):
    headers = _login_headers(client)

    resp = client.post(
        "/api/v1/chat",
        json={"question": "What are the hostel curfew timings?"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["grounded"] is False
    assert body["answer"] == FIXED_FALLBACK_ANSWER
    assert body["sources"] == []

    # Verify question was logged for admin review
    unanswered = client.get("/api/v1/admin/unanswered", headers=headers)
    assert unanswered.status_code == 200
    items = unanswered.json()
    assert len(items) == 1
    assert items[0]["question"] == "What are the hostel curfew timings?"
    assert items[0]["resolved"] is False

    # Mark resolved
    resolved = client.patch(
        f"/api/v1/admin/unanswered/{items[0]['id']}",
        headers=headers,
        json={"resolved": True},
    )
    assert resolved.status_code == 200
    assert resolved.json()["resolved"] is True


def test_chat_with_integrated_retrieval_interface(client: TestClient):
    class MockAIService(BaseRetrievalService):
        is_integrated = True

        def retrieve_and_answer(self, question: str, db, top_k: int = 3) -> RetrievalResponse:
            return RetrievalResponse(
                found=True,
                answer="The library is open from 8 AM to 10 PM.",
                passages=[
                    RetrievedPassage(
                        filename="handbook.pdf",
                        page_number=4,
                        passage="Campus library hours are 8 AM to 10 PM Monday through Saturday.",
                        document_id=1,
                        version=1,
                        score=0.92,
                        verification_status="official_page_claim_with_revision_warning",
                        caution="Fee may be revised for AY 2026-27.",
                    )
                ],
            )

    set_retrieval_service(MockAIService())
    # Seed a real active document so the mock's document_id=1 citation is valid
    up = client.post(
        "/api/v1/documents/upload",
        headers=_login_headers(client),
        files={"file": ("handbook.pdf", _make_sample_pdf(), "application/pdf")},
    )
    assert up.status_code == 201
    assert up.json()["id"] == 1
    resp = client.post("/api/v1/chat", json={"question": "When is the library open?"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["grounded"] is True
    assert body["answer"] == "The library is open from 8 AM to 10 PM."
    assert body["answer_status"] == "official_page_claim_with_revision_warning"
    assert len(body["sources"]) == 1
    assert body["sources"][0]["filename"] == "handbook.pdf"
    assert body["sources"][0]["page_number"] == 4
    assert body["sources"][0]["verification_status"] == "official_page_claim_with_revision_warning"
    assert body["sources"][0]["caution"] == "Fee may be revised for AY 2026-27."
    assert "library hours" in body["sources"][0]["passage"]


def test_feedback_submission_and_admin_listing(client: TestClient):
    headers = _login_headers(client)

    create_resp = client.post(
        "/api/v1/feedback",
        json={
            "question": "When is the library open?",
            "answer": "8 AM to 10 PM.",
            "rating": 5,
            "comment": "Very helpful!",
            "source_filename": "handbook.pdf",
            "page_number": 4,
        },
    )
    assert create_resp.status_code == 201
    assert create_resp.json()["rating"] == 5

    list_resp = client.get("/api/v1/feedback", headers=headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
    assert list_resp.json()[0]["comment"] == "Very helpful!"


def test_invalid_and_expired_jwt_rejected(client: TestClient):
    bad_resp = client.get(
        "/api/v1/admin/me",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )
    assert bad_resp.status_code == 401

    expired_token = create_access_token(
        data={"sub": "admin", "admin_id": 1},
        expires_delta=timedelta(minutes=-5),
    )
    exp_resp = client.get(
        "/api/v1/admin/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert exp_resp.status_code == 401


def test_empty_and_encrypted_pdf_rejected(client: TestClient):
    headers = _login_headers(client)

    empty_resp = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert empty_resp.status_code == 400

    # Create an encrypted PDF using PyMuPDF
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Protected content")
    encrypted_bytes = doc.tobytes(
        encryption=fitz.PDF_ENCRYPT_AES_256,
        user_pw="user123",
        owner_pw="owner123",
    )
    doc.close()

    enc_resp = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("locked.pdf", encrypted_bytes, "application/pdf")},
    )
    assert enc_resp.status_code == 400
    assert "Encrypted" in enc_resp.json()["detail"]


def test_whitespace_chat_and_feedback_rejected(client: TestClient):
    chat_resp = client.post("/api/v1/chat", json={"question": "   \t\n  "})
    assert chat_resp.status_code == 422

    fb_resp = client.post(
        "/api/v1/feedback",
        json={"question": "   ", "answer": "Valid", "rating": 3},
    )
    assert fb_resp.status_code == 422


def test_document_cascade_delete_and_index_hooks(client: TestClient):
    events: list[tuple[str, int, int]] = []

    class SpyRetrievalService(BaseRetrievalService):
        is_integrated = True

        def retrieve_and_answer(self, question: str, db, top_k: int = 3) -> RetrievalResponse:
            return RetrievalResponse(found=False, answer=FIXED_FALLBACK_ANSWER)

        def index_document(self, document_id: int, chunks):
            assert all("chunk_id" in c and "filename" in c for c in chunks)
            events.append(("index", document_id, len(chunks)))

        def remove_document_from_index(self, document_id: int):
            events.append(("remove", document_id, 0))

    set_retrieval_service(SpyRetrievalService())
    headers = _login_headers(client)

    up1 = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("guide.pdf", _make_sample_pdf("Page one guide."), "application/pdf")},
    )
    assert up1.status_code == 201
    id1 = up1.json()["id"]

    up2 = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("guide.pdf", _make_sample_pdf("Page one guide v2."), "application/pdf")},
    )
    assert up2.status_code == 201
    id2 = up2.json()["id"]

    # Reactivate v1 -> should re-index id1
    reactivate = client.patch(
        f"/api/v1/documents/{id1}/status",
        headers=headers,
        json={"is_active": True},
    )
    assert reactivate.status_code == 200

    # Delete v2 -> should cascade-delete its chunks and call remove_document_from_index
    del_resp = client.delete(f"/api/v1/documents/{id2}", headers=headers)
    assert del_resp.status_code == 204

    override_db = next(app.dependency_overrides[get_db]())
    try:
        remaining_v2_chunks = (
            override_db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == id2)
            .count()
        )
        assert remaining_v2_chunks == 0
    finally:
        override_db.close()

    assert ("index", id1, 1) in events
    assert ("remove", id1, 0) in events
    assert ("index", id2, 1) in events
    assert ("remove", id2, 0) in events


def test_cors_headers(client: TestClient):
    resp = client.options(
        "/api/v1/chat",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_chat_exception_safe_fallback(client: TestClient):
    """Exception in retrieval service -> clean fallback, question logged."""
    class BrokenService(BaseRetrievalService):
        is_integrated = True

        def retrieve_and_answer(self, question: str, db, top_k: int = 3) -> RetrievalResponse:
            raise RuntimeError("Unexpected error from AI module")

    set_retrieval_service(BrokenService())
    headers = _login_headers(client)

    resp = client.post(
        "/api/v1/chat",
        json={"question": "What is the fee for CS admission?"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["grounded"] is False
    assert body["answer"] == FIXED_FALLBACK_ANSWER
    assert body["sources"] == []

    unanswered = client.get("/api/v1/admin/unanswered", headers=headers)
    assert unanswered.status_code == 200
    items = unanswered.json()
    assert len(items) == 1
    assert items[0]["reason"] == "retrieval_error"


def test_chat_inactive_doc_no_citation(client: TestClient):
    """Passages from inactive documents are filtered out; fallback returned."""
    from app.services.retrieval_service import RetrievedPassage

    class IntegratedService(BaseRetrievalService):
        is_integrated = True

        def retrieve_and_answer(self, question: str, db, top_k: int = 3) -> RetrievalResponse:
            return RetrievalResponse(
                found=True,
                answer="Answer from inactive doc",
                passages=[
                    RetrievedPassage(
                        filename="guide.pdf",
                        page_number=1,
                        passage="Old guide text",
                        document_id=1,
                        version=1,
                        score=0.95,
                    )
                ],
            )

    set_retrieval_service(IntegratedService())
    headers = _login_headers(client)

    # Upload a document (id will be 1 in the fresh test DB, matching the mock)
    up1 = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("guide.pdf", _make_sample_pdf(), "application/pdf")},
    )
    id1 = up1.json()["id"]

    # Deactivate the document
    client.patch(
        f"/api/v1/documents/{id1}/status",
        headers=headers,
        json={"is_active": False},
    )

    # Ask a question — should NOT produce stale citation
    resp = client.post(
        "/api/v1/chat",
        json={"question": "What is in the guide?"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["grounded"] is False
    assert body["answer"] == FIXED_FALLBACK_ANSWER
    assert body["sources"] == []

    # Verify the unanswered question was logged with reason reflecting inactive doc
    unanswered = client.get("/api/v1/admin/unanswered", headers=headers)
    assert unanswered.status_code == 200
    items = unanswered.json()
    assert len(items) == 1


def test_document_source_preview_access_and_page_navigation(client: TestClient):
    """Active PDFs can be streamed and rendered per-page; inactive/deleted PDFs are blocked."""
    headers = _login_headers(client)

    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "Page 1: Tuition fee schedule.")
    p2 = doc.new_page()
    p2.insert_text((72, 72), "Page 2: Hostel curfew rules.")
    pdf_bytes = doc.tobytes()
    doc.close()

    up = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("campus_rules.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]
    assert up.json()["page_count"] == 2

    # Stream full PDF
    file_resp = client.get(f"/api/v1/documents/{doc_id}/file")
    assert file_resp.status_code == 200
    assert file_resp.headers["content-type"] == "application/pdf"
    assert file_resp.content.startswith(b"%PDF-")

    # Render page 2 as PNG
    page_resp = client.get(f"/api/v1/documents/{doc_id}/pages/2?zoom=1.25")
    assert page_resp.status_code == 200
    assert page_resp.headers["content-type"] == "image/png"
    assert page_resp.headers.get("x-total-pages") == "2"
    assert page_resp.content.startswith(b"\x89PNG")

    # Out-of-bounds page rejected
    bad_page = client.get(f"/api/v1/documents/{doc_id}/pages/3")
    assert bad_page.status_code == 400
    zero_page = client.get(f"/api/v1/documents/{doc_id}/pages/0")
    assert zero_page.status_code == 400

    # Deactivate document -> preview access blocked (403)
    deact = client.patch(
        f"/api/v1/documents/{doc_id}/status",
        headers=headers,
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert client.get(f"/api/v1/documents/{doc_id}/file").status_code == 403
    assert client.get(f"/api/v1/documents/{doc_id}/pages/1").status_code == 403

    # Delete document -> 404
    del_resp = client.delete(f"/api/v1/documents/{doc_id}", headers=headers)
    assert del_resp.status_code == 204
    assert client.get(f"/api/v1/documents/{doc_id}/file").status_code == 404
    assert client.get(f"/api/v1/documents/{doc_id}/pages/1").status_code == 404


def test_unanswered_intelligence_auth_grouping_approval_and_reindex(client: TestClient):
    """Unanswered analytics, workflow statuses, duplicate prevention, and indexing."""
    indexed_batches = []

    class SpyRetrieval(BaseRetrievalService):
        is_integrated = True

        def retrieve_and_answer(self, question: str, db, top_k: int = 3) -> RetrievalResponse:
            return RetrievalResponse(found=False, answer=FIXED_FALLBACK_ANSWER, reason="no_evidence_found")

        def index_approved_answers(self, items):
            indexed_batches.append(list(items))

    set_retrieval_service(SpyRetrieval())

    # Unauthenticated requests must be rejected
    assert client.get("/api/v1/admin/unanswered/analytics").status_code == 401
    assert client.patch("/api/v1/admin/unanswered/1/status", json={"status": "reviewed"}).status_code == 401
    assert client.post("/api/v1/admin/unanswered/1/approve", json={"answer": "Test"}).status_code == 401
    assert client.get("/api/v1/admin/approved-answers").status_code == 401
    assert client.post("/api/v1/admin/approved-answers/reindex").status_code == 401

    # Log 3 unanswered questions (2 similar bus fee questions + 1 unrelated)
    client.post("/api/v1/chat", json={"question": "What is the college bus fee?"})
    client.post("/api/v1/chat", json={"question": "College bus fee entha?"})
    client.post("/api/v1/chat", json={"question": "When are summer holidays?"})

    headers = _login_headers(client)

    # Analytics groups the 2 bus fee questions together
    analytics = client.get("/api/v1/admin/unanswered/analytics", headers=headers)
    assert analytics.status_code == 200
    body = analytics.json()
    assert body["total_unanswered"] == 3
    assert body["pending_count"] == 3
    assert len(body["clusters"]) == 2
    assert body["clusters"][0]["frequency"] == 2
    assert body["clusters"][0]["topic"] in {"Fees & Payments", "Library & Campus"}

    # Search filter works
    filtered = client.get("/api/v1/admin/unanswered/analytics?search=summer", headers=headers)
    assert filtered.status_code == 200
    assert len(filtered.json()["clusters"]) == 1

    # Mark summer holidays question as reviewed, then dismissed
    summer_id = filtered.json()["clusters"][0]["question_ids"][0]
    rev = client.patch(
        f"/api/v1/admin/unanswered/{summer_id}/status",
        headers=headers,
        json={"status": "reviewed"},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "reviewed"

    dis = client.patch(
        f"/api/v1/admin/unanswered/{summer_id}/status",
        headers=headers,
        json={"status": "dismissed"},
    )
    assert dis.status_code == 200
    assert dis.json()["status"] == "dismissed"

    # Approve verified answer for bus fee cluster
    bus_ids = body["clusters"][0]["question_ids"]
    app_resp = client.post(
        f"/api/v1/admin/unanswered/{bus_ids[0]}/approve",
        headers=headers,
        json={
            "answer": "College transport fee depends on the route; contact the Transport Office.",
            "source_name": "Transport Circular 2026",
            "verification_status": "admin_verified",
            "caution": "Verify route-specific slab.",
        },
    )
    assert app_resp.status_code == 201
    assert app_resp.json()["source_name"] == "Transport Circular 2026"
    assert len(indexed_batches) == 1
    assert len(indexed_batches[0]) == 1

    # Duplicate approval on the same normalized question is rejected (409)
    dup_resp = client.post(
        f"/api/v1/admin/unanswered/{bus_ids[1]}/approve",
        headers=headers,
        json={
            "answer": "Duplicate answer",
            "source_name": "Transport Circular 2026",
            "verification_status": "admin_verified",
        },
    )
    assert dup_resp.status_code == 409

    # Reindex endpoint re-indexes active approved answers
    reindex_resp = client.post("/api/v1/admin/approved-answers/reindex", headers=headers)
    assert reindex_resp.status_code == 200
    assert reindex_resp.json()["reindexed"] == 1
    assert len(indexed_batches) == 2

    # Final analytics counts reflect 0 pending, 2 resolved, 1 dismissed
    final_analytics = client.get("/api/v1/admin/unanswered/analytics", headers=headers).json()
    assert final_analytics["pending_count"] == 0
    assert final_analytics["resolved_count"] == 2
    assert final_analytics["dismissed_count"] == 1
