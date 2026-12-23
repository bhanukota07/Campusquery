"""Concurrency and LAN-deployment tests for the CampusQuery backend."""

from __future__ import annotations

import concurrent.futures
from pathlib import Path
import sys
from threading import Barrier

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.database import (  # noqa: E402
    BACKEND_DIR,
    Base,
    apply_sqlite_pragmas,
    get_db,
)
from app.main import app  # noqa: E402
from app.models import Admin, Feedback, UnansweredQuestion, ApprovedAnswer, Document, DocumentChunk  # noqa: E402
from app.services.auth_service import hash_password  # noqa: E402
from test_api import _make_sample_pdf  # noqa: E402


def _make_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """TestClient over an isolated WAL-enabled SQLite DB, no lifespan side
    effects on the real database (get_db is overridden; the client is used
    without a context manager so startup code never runs)."""
    db_file = tmp_path / "conc_test.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))

    test_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    event.listen(test_engine, "connect", apply_sqlite_pragmas)
    Base.metadata.create_all(bind=test_engine)

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    db = TestingSessionLocal()
    db.add(Admin(username="admin", hashed_password=hash_password("secret123"), is_active=True))
    db.commit()
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db

    client = TestClient(app)  # no `with` -> lifespan (real engine) never runs
    client._conc_engine = test_engine  # type: ignore[attr-defined]
    client._conc_sessionmaker = TestingSessionLocal  # type: ignore[attr-defined]
    return client


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    c = _make_client(tmp_path, monkeypatch)
    yield c
    app.dependency_overrides.clear()
    c._conc_engine.dispose()  # type: ignore[attr-defined]


def test_sqlite_wal_and_pragmas(tmp_path: Path):
    """WAL journal mode + busy_timeout are applied on every new connection
    via the shared apply_sqlite_pragmas hook."""
    engine = create_engine(f"sqlite:///{tmp_path / 'wal.db'}")
    event.listen(engine, "connect", apply_sqlite_pragmas)

    with engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert int(conn.exec_driver_sql("PRAGMA busy_timeout").scalar()) == 30000
        assert int(conn.exec_driver_sql("PRAGMA foreign_keys").scalar()) == 1
    engine.dispose()


def test_concurrent_writers_no_lock_errors(tmp_path: Path):
    """8 threads x 5 feedback inserts against one WAL-enabled SQLite DB must
    all commit — this is the multi-client-on-LAN write pattern."""
    engine = create_engine(f"sqlite:///{tmp_path / 'writers.db'}")
    event.listen(engine, "connect", apply_sqlite_pragmas)
    Base.metadata.create_all(bind=engine)

    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    threads, rows_per_thread = 8, 5
    barrier = Barrier(threads)

    def worker(tid: int) -> None:
        s = Session()
        try:
            barrier.wait()  # make all threads write at the same instant
            for i in range(rows_per_thread):
                s.add(
                    Feedback(
                        question=f"Q t{tid} {i}",
                        answer="a",
                        rating=5,
                    )
                )
                s.commit()
        finally:
            s.close()

    with concurrent.futures.ThreadPoolExecutor(max_workers=threads) as pool:
        list(pool.map(worker, range(threads)))

    s = Session()
    total = s.query(Feedback).count()
    s.close()
    assert total == threads * rows_per_thread
    engine.dispose()


def test_concurrent_same_doc_key_uploads_get_sequential_versions(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Simultaneous admin uploads of the same doc_key must get distinct,
    sequential version numbers (upload version lock), no 500s.

    Each thread gets its own TestClient but they all share the fixture's
    dependency override, so every upload hits the same test DB."""

    def do_upload(tid: int) -> int:
        c = TestClient(app)  # reuses app.dependency_overrides -> fixture DB
        resp = c.post(
            "/api/v1/admin/login",
            json={"username": "admin", "password": "secret123"},
        )
        assert resp.status_code == 200
        token = resp.json()["access_token"]
        up = c.post(
            "/api/v1/documents/upload",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("samekey.pdf", _make_sample_pdf(f"v{tid}"), "application/pdf")},
        )
        assert up.status_code == 201, up.text
        return up.json()["version"]

    threads = 4
    with concurrent.futures.ThreadPoolExecutor(max_workers=threads) as pool:
        versions = list(pool.map(do_upload, range(threads)))

    assert sorted(versions) == [1, 2, 3, 4], f"got {sorted(versions)}"


def test_concurrent_chat_and_feedback_no_lost_rows(client: TestClient):
    """Concurrent chat (unanswered logging) + feedback writes survive WAL."""

    def worker(tid: int) -> int:
        c = TestClient(app)
        ok = 0
        for i in range(5):
            r1 = c.post("/api/v1/chat", json={"question": f"Q from t{tid} {i}?"})
            r2 = c.post(
                "/api/v1/feedback",
                json={
                    "question": f"Q t{tid} {i}",
                    "answer": "a",
                    "rating": 3,
                },
            )
            ok += (r1.status_code == 200) + (r2.status_code == 201)
        return ok

    threads = 6
    with concurrent.futures.ThreadPoolExecutor(max_workers=threads) as pool:
        results = list(pool.map(worker, range(threads)))
    assert all(r == 10 for r in results), results

    s = client._conc_sessionmaker()  # type: ignore[attr-defined]
    fb = s.query(Feedback).count()
    s.close()
    assert fb == threads * 5


def test_cors_wildcard_never_allowed_with_credentials(monkeypatch):
    """'*' in CORS_ORIGINS is dropped, never echoed to browsers."""
    import app.main as main_module

    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000,*")
    origins = main_module._get_cors_origins()
    assert "*" not in origins
    assert "http://localhost:3000" in origins

    monkeypatch.setenv("CORS_ORIGINS", "*")
    assert "*" not in main_module._get_cors_origins()


def test_app_host_port_env(monkeypatch):
    """HOST / PORT env vars set the server bind address."""
    import app.main as main_module
    import importlib

    monkeypatch.setenv("HOST", "10.0.0.5")
    monkeypatch.setenv("PORT", "9100")
    importlib.reload(main_module)
    assert main_module.APP_HOST == "10.0.0.5"
    assert main_module.APP_PORT == 9100

    monkeypatch.delenv("HOST", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    importlib.reload(main_module)
    assert main_module.APP_HOST == "0.0.0.0"
    assert main_module.APP_PORT == 8000


def test_default_database_url_cwd_independent():
    """Default DB path is anchored to the backend dir, not the process CWD."""
    from app.database import DATABASE_URL

    assert DATABASE_URL == f"sqlite:///{(BACKEND_DIR / 'campusquery.db').as_posix()}"


# ---- STAGE 3: shared data + concurrency hardening ----

def test_concurrent_duplicate_approvals_single_winner(client: TestClient):
    """Requirement #8: N admins approving the same normalized question
    concurrently must yield exactly ONE ApprovedAnswer row.

    The service guards this two ways: a pre-check (409) and, if the pre-checks
    both pass simultaneously, the UNIQUE(normalized_question) constraint via
    IntegrityError -> 409. Exactly one request gets 201, the rest 409, and
    the DB holds exactly one row."""
    s = client._conc_sessionmaker()  # type: ignore[attr-defined]
    s.add(UnansweredQuestion(question="What is the fee for CS admission?", resolved=False, status="pending"))
    s.commit()
    uid = s.query(UnansweredQuestion).first().id
    s.close()

    def approve() -> int:
        c = TestClient(app)
        token = c.post("/api/v1/admin/login", json={"username": "admin", "password": "secret123"}).json()["access_token"]
        r = c.post(
            f"/api/v1/admin/unanswered/{uid}/approve",
            json={"answer": "The fee is 50000.", "source_name": "KB", "verification_status": "admin_verified"},
            headers={"Authorization": f"Bearer {token}"},
        )
        return r.status_code

    threads = 5
    barrier = Barrier(threads)

    def approve_with_barrier(_tid: int) -> int:
        barrier.wait()
        return approve()

    with concurrent.futures.ThreadPoolExecutor(max_workers=threads) as pool:
        codes = list(pool.map(approve_with_barrier, range(threads)))

    assert codes.count(201) == 1, f"expected exactly one 201, got {codes}"
    assert all(c in (201, 409) for c in codes), f"unexpected statuses {codes}"

    s = client._conc_sessionmaker()  # type: ignore[attr-defined]
    rows = s.query(ApprovedAnswer).count()
    s.close()
    assert rows == 1


def test_data_persists_across_engine_restart(client: TestClient, tmp_path: Path):
    """Requirement #11: durable state is the SQLite DB, not the in-memory
    index. After the app process dies and restarts, documents/chunks,
    feedback, unanswered and approved answers must still be queryable, and
    startup sync must rebuild the index from the active document rows only."""
    token = client.post(
        "/api/v1/admin/login", json={"username": "admin", "password": "secret123"}
    ).json()["access_token"]

    up = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("fee.pdf", _make_sample_pdf("Fee is 50000 rupees."), "application/pdf")},
    )
    assert up.status_code == 201, up.text

    assert client.post("/api/v1/feedback", json={"question": "q", "answer": "a", "rating": 4}).status_code == 201
    assert client.post("/api/v1/chat", json={"question": "random xyz 123"}).status_code == 200  # logs an unanswered

    s = client._conc_sessionmaker()  # type: ignore[attr-defined]
    s.add(ApprovedAnswer(
        question="What is the fee?",
        normalized_question="fee what",
        answer="50000 rupees",
        source_name="KB",
        verification_status="admin_verified",
        is_active=True,
    ))
    s.commit()
    s.close()

    # Simulate restart: a brand-new engine on the same file.
    restart_engine = create_engine(str(client._conc_engine.url),  # type: ignore[attr-defined]
                                    connect_args={"check_same_thread": False})
    rs = sessionmaker(autocommit=False, autoflush=False, bind=restart_engine)()
    assert rs.query(Document).count() == 1
    assert rs.query(DocumentChunk).count() >= 1
    assert rs.query(Feedback).count() == 1
    assert rs.query(UnansweredQuestion).count() == 1
    assert rs.query(ApprovedAnswer).count() == 1

    # Startup sync must target only ACTIVE document rows (index rebuild input).
    active_docs = [d.id for d in rs.query(Document).filter(Document.is_active.is_(True)).all()]
    assert active_docs == [rs.query(Document).first().id]
    restart_engine.dispose()


def test_chat_during_upload_still_succeeds(client: TestClient):
    """Requirement #12: an admin upload/reindex must not 500 concurrent chat
    requests. ai_engine serializes index writes and chat queries under one
    process-wide RLock, so both complete and the chat returns 200."""
    token = client.post(
        "/api/v1/admin/login", json={"username": "admin", "password": "secret123"}
    ).json()["access_token"]

    barrier = Barrier(2)

    def uploader() -> int:
        barrier.wait()
        r = client.post(
            "/api/v1/documents/upload",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("busy.pdf", _make_sample_pdf("Room allocation opens Monday."), "application/pdf")},
        )
        return r.status_code

    def chatter() -> int:
        barrier.wait()
        r = client.post("/api/v1/chat", json={"question": "When do rooms open?"})
        return r.status_code

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        up_f = pool.submit(uploader)
        ch_f = pool.submit(chatter)
        up_code, ch_code = up_f.result(), ch_f.result()

    assert up_code == 201, f"upload failed: {up_code}"
    assert ch_code == 200, f"chat failed: {ch_code}"
