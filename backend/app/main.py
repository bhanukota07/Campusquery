
"""Main FastAPI application for CampusQuery backend."""

import sys
from contextlib import asynccontextmanager
from pathlib import Path
import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .database import Base, SessionLocal, engine, ensure_schema_migrations
from .routes import admin, chat, documents, feedback
from .schemas import HealthResponse
from .services.auth_service import ensure_default_admin
from .services.retrieval_service import get_retrieval_service, set_retrieval_service

# Ensure repo-root packages (ai_engine) are importable even when the app is
# imported as `backend.app.main` (e.g. by the Vercel entrypoint in api/index.py).
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

logger = logging.getLogger(__name__)


def _get_cors_origins() -> list[str]:
    """Parse allowed CORS origins from environment or use development defaults.

    Returns a list of specific origins — never wildcard — so that
    allow_credentials=True remains browser-safe.
    """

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

    origins = [
        origin.strip().rstrip("/")
        for origin in raw.split(",")
        if origin.strip()
    ]

    # Sanity-check: never allow wildcard with credentials.
    # If a user somehow passes "*", replace with the safe defaults.
    if "*" in origins:
        logger.warning(
            "CORS_ORIGINS contains '*'; replacing with safe defaults since "
            "allow_credentials=True prohibits wildcard origins."
        )
        origins = [
            origin.strip().rstrip("/")
            for origin in default_origins.split(",")
            if origin.strip()
        ]

    return origins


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


# Configurable host and port for LAN deployment (override via environment).
# 0.0.0.0 listens on all network interfaces so other devices on the Wi-Fi
# can reach the server; 8000 is the uvicorn default used by the frontend.
APP_HOST = os.getenv("HOST", "0.0.0.0")
APP_PORT = int(os.getenv("PORT", "8000"))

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
# Origins must be specific — never wildcard — so that allow_credentials=True
# remains safe for browser-based clients on the same LAN.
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


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=APP_HOST, port=APP_PORT)


# ---------- Production static frontend ----------
# Serves the built React app (frontend/dist) on the same port as the API so
# LAN clients open one URL: http://<LAN-IP>:8000/. No Vite dev server.
#
# - /api/v1/*, /health, /docs keep priority: StaticFiles mounts last, and the
#   catch-all below skips any path starting with /api (API is never swallowed).
# - Unknown non-API paths fall back to index.html so React client-side
#   routing survives a page refresh.

_DIST_ENV = os.getenv("FRONTEND_DIST_DIR", "").strip()
_DIST_DIR = (
    Path(_DIST_ENV)
    if _DIST_ENV
    else (Path(__file__).resolve().parents[2] / "frontend" / "dist")
)

if _DIST_DIR.is_dir():
    _dist_index = _DIST_DIR / "index.html"

    app.mount(
        "/assets",
        StaticFiles(directory=_DIST_DIR),
        name="frontend-static",
    )

    @app.get("/{full_path:path}")
    def _frontend_spa_catch_all(full_path: str) -> FileResponse:
        # Skip API routes so the fallback never shadows /api/v1/*.
        if full_path.startswith("api/"):
            from fastapi import HTTPException

            raise HTTPException(status_code=404, detail="Not found")

        # Return an existing static file if present (favicon, manifest, ...),
        # otherwise the SPA entry point.
        candidate = (_DIST_DIR / full_path).resolve()
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_dist_index)
else:
    logger.info(
        "frontend/dist not found (%s); production static files disabled. "
        "Run 'npm run build' to enable LAN deployment.",
        _DIST_DIR,
    )
