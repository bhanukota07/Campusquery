
"""Main FastAPI application for CampusQuery backend."""

from contextlib import asynccontextmanager
import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import Base, SessionLocal, engine, ensure_schema_migrations
from .routes import admin, chat, documents, feedback
from .schemas import HealthResponse
from .services.auth_service import ensure_default_admin
from .services.retrieval_service import get_retrieval_service, set_retrieval_service

logger = logging.getLogger(__name__)


def _get_cors_origins() -> list[str]:
    """Parse allowed CORS origins from environment or use development defaults."""

    default_origins = (
        "http://localhost:3000,"
        "http://localhost:5173,"
        "http://127.0.0.1:5173,"
        "http://localhost:5174,"
        "http://127.0.0.1:5174,"
        "http://172.16.11.73:5173,"
        "http://172.16.11.73:5174"
    )

    raw = os.getenv("CORS_ORIGINS", default_origins)

    return [
        origin.strip().rstrip("/")
        for origin in raw.split(",")
        if origin.strip()
    ]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables and optional default admin on startup."""

    Base.metadata.create_all(bind=engine)
    ensure_schema_migrations(engine)

    db = SessionLocal()
    try:
        ensure_default_admin(db)
        if os.getenv("CAMPUSQUERY_SKIP_AI_STARTUP", "").lower() not in {"1", "true", "yes"}:
            try:
                from .services.faiss_retrieval import FaissRetrievalService

                service = FaissRetrievalService()
                service.sync_active_documents(db)
                set_retrieval_service(service)
                logger.info("FAISS retrieval service integrated and active documents synced.")
            except Exception:
                logger.exception(
                    "AI retrieval service failed to start; falling back to placeholder."
                )
    finally:
        db.close()

    yield


app = FastAPI(
    title="CampusQuery API",
    version="1.0.0",
    description=(
        "Backend API for CampusQuery, a document-grounded college FAQ chatbot. "
        "Handles PDF ingestion via PyMuPDF, document versioning, admin JWT auth, "
        "feedback, unanswered question logging, and AI/FAISS retrieval."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)


# CORS configuration: allow the frontend to communicate with FastAPI.
app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# API routes
API_PREFIX = "/api/v1"

app.include_router(chat.router, prefix=API_PREFIX)
app.include_router(documents.router, prefix=API_PREFIX)
app.include_router(admin.router, prefix=API_PREFIX)
app.include_router(feedback.router, prefix=API_PREFIX)


# Health endpoints
@app.get("/health", response_model=HealthResponse, tags=["health"])
@app.get(f"{API_PREFIX}/health", response_model=HealthResponse, tags=["health"])
def health_check() -> HealthResponse:
    """Return service health and AI integration status."""

    return HealthResponse(
        ai_module_integrated=get_retrieval_service().is_integrated
    )
