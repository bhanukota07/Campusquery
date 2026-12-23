"""Vercel Python Function entry point.

Exposes the existing FastAPI app (backend/app/main.py) as a serverless
function. Vercel's @vercel/python runtime mounts this function at /api, so
requests arrive at the framework with the /api prefix stripped — e.g.
GET /api/v1/chat reaches the app as /v1/chat, which would 404 because all
routes are mounted under /api/v1. The small ASGI shim below restores the
full path when it is missing, so the existing FastAPI routes keep working
unchanged.
"""

import sys
from pathlib import Path

# The app lives in backend/, and ai_engine lives at the repo root; both must
# be importable as top-level packages (ai_engine is imported directly by
# ai_engine.search and backend.app.services.unanswered_service).
_REPO_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(_REPO_ROOT), str(_REPO_ROOT / "backend")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from starlette.applications import Starlette  # noqa: E402
from starlette.routing import Mount  # noqa: E402

from app.main import app as _TARGET  # noqa: E402

# Routes that exist WITHOUT the /api/v1 prefix on the FastAPI app.
_NATIVE_PREFIXES = ("api", "health", "docs", "redoc", "openapi.json", "assets")


class _RestoreApiPath:
    """ASGI wrapper that re-adds the /api prefix when Vercel stripped it.

    If the path already starts with a native app prefix (Vercel did not
    strip it, or the request targeted /health, /docs, ...), it is passed
    through untouched.
    """

    def __init__(self, inner):
        self._inner = inner

    async def __call__(self, scope, receive, send):
        if scope.get("type") in ("http", "websocket"):
            path = scope.get("path") or ""
            if not any(path.startswith(f"/{p}") for p in _NATIVE_PREFIXES):
                fixed = "/api" + path
                scope = {
                    **scope,
                    "path": fixed,
                    "raw_path": fixed.encode("latin-1"),
                    "root_path": "",
                }
        await self._inner(scope, receive, send)


# Starlette catch-all mount: full ASGI passthrough (raw request bodies for
# PDF uploads, streaming responses, docs) to the existing FastAPI app.
# Exported as `app` so @vercel/python detects and wraps it as a framework.
app = Starlette(routes=[Mount("/", app=_RestoreApiPath(_TARGET))])
