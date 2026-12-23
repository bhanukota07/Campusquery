"""Vercel Python catch-all function for nested FastAPI routes.

@vercel/python mounts this function at /api/*, so requests arrive at the ASGI
app with the /api prefix stripped (GET /api/v1/health -> /v1/health). The
existing import + path-restoration logic lives in api/index.py next to this
file, so load it from its file path — no dependency on `api` being an
importable package at runtime.
"""

import importlib.util
from pathlib import Path

_INDEX_PATH = Path(__file__).resolve().parent / "index.py"
_spec = importlib.util.spec_from_file_location("api_index_module", _INDEX_PATH)
_index = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_index)

# Re-export the Starlette wrapper (with the _RestoreApiPath ASGI shim) under
# the name @vercel/python detects.
app = _index.app
