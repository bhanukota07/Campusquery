"""Main FastAPI application for CampusQuery backend."""

from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import Base, SessionLocal, engine
from .routes import admin, chat, documents, feedback
from .schemas import HealthResponse
from .services.auth_service import ensure_default_admin
from .services.retrieval_service import get_retrieval_service


def _get_cors_origins() -> list[str]:
    """Parse allowed CORS origins from the CORS_ORIGINS environment variable."""
    raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables and optional default admin on startup."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_default_admin(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="CampusQuery API",
    version="1.0.0",
    description=(
        "Backend API for CampusQuery, a document-grounded college FAQ chatbot. "
        "Handles PDF ingestion via PyMuPDF, document versioning, admin JWT auth, "
        "feedback, unanswered question logging, and a replaceable retrieval interface "
        "for Member 3's AI/FAISS module."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"
app.include_router(chat.router, prefix=API_PREFIX)
app.include_router(documents.router, prefix=API_PREFIX)
app.include_router(admin.router, prefix=API_PREFIX)
app.include_router(feedback.router, prefix=API_PREFIX)


@app.get("/health", response_model=HealthResponse, tags=["health"])
@app.get(f"{API_PREFIX}/health", response_model=HealthResponse, tags=["health"])
def health_check() -> HealthResponse:
    """Return service health and AI integration status."""
    return HealthResponse(ai_module_integrated=get_retrieval_service().is_integrated)
