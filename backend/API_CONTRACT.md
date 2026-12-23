# CampusQuery API Contract

Every endpoint in this document was verified against the current implementation in `app/routes/`, `app/schemas.py`, `app/services/`.

Base URL: `http://localhost:8000` (default uvicorn port)
API prefix: `/api/v1`
Content type: `application/json` unless noted

All admin-protected endpoints require a JWT bearer token obtained from `POST /api/v1/admin/login`:

```
Authorization: Bearer <access_token>
```

Token expires after `ACCESS_TOKEN_EXPIRE_MINUTES` (default 60). Invalid/missing tokens → `401`.

---

## Running as a LAN server

The server binds to all interfaces by default so other devices on the
same Wi-Fi/LAN can reach it:

```bash
# from the backend/ directory
python -m app.main                    # reads HOST / PORT from env, defaults 0.0.0.0:8000
HOST=0.0.0.0 PORT=8000 python -m app.main
# or: uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Frontends on other machines point `VITE_API_BASE_URL` (or the API base
constant in `frontend/src/services/api.js`) at `http://<your-LAN-IP>:8000`,
then add that origin to `CORS_ORIGINS` in `backend/.env` — e.g.
`CORS_ORIGINS=http://192.168.1.50:5173`. Wildcard `*` is never accepted
(the server always sends `allow_credentials=True`, which browsers reject
for wildcard origins); a `*` in the env value is dropped with a warning.

Concurrency notes:

- SQLite runs in WAL mode with a 30 s busy timeout, so many client
  requests read/write simultaneously without "database is locked" errors.
- The FAISS index and embedding model load once per server process
  (module-level singleton in `ai_engine/search.py`), not per request.
- Concurrent admin uploads of the same `doc_key` are serialized in-process
  by a version lock, so version numbers stay sequential.
- Two separate uvicorn **worker processes** would share one WAL database
  fine, but each would hold its own in-memory FAISS index — run a single
  worker per process (the default) for LAN deployments.

---

## Health

### `GET /api/v1/health`
Also mounted at `GET /health` (no prefix).

No authentication.

**Response 200:**
```json
{
  "status": "healthy",
  "service": "CampusQuery Backend",
  "database": "sqlite",
  "ai_module_integrated": false
}
```
`ai_module_integrated` is `true` only after Member 3's retrieval service is swapped in via `set_retrieval_service()`.

---

## Chat

### `POST /api/v1/chat`

No authentication (public student-facing endpoint).

**Request body:**
```json
{
  "question": "string, required, 1–2000 chars, not blank (whitespace-only rejected)",
  "top_k": 3
}
```
| Field | Type | Constraints |
|---|---|---|
| `question` | `str` | required, `min_length=1`, `max_length=2000`, stripped of leading/trailing whitespace; blank after strip → `422` |
| `top_k` | `int` | optional, default `3`, range `1–10` |

**Successful response 200** (grounded answer — only when the retrieval service finds passages):
```json
{
  "question": "What is the fee for CS admission?",
  "answer": "The CS admission fee is ₹50,000 as stated on page 3 of the fee schedule.",
  "grounded": true,
  "sources": [
    {
      "filename": "fee_schedule.pdf",
      "page_number": 3,
      "passage": "Admission fee for B.Tech CS: ₹50,000",
      "document_id": 4,
      "version": 1,
      "score": 0.87
    }
  ],
  "note": null
}
```

| Field | Type | Notes |
|---|---|---|
| `question` | `str` | echo of submitted question |
| `answer` | `str` | generated answer or fixed fallback |
| `grounded` | `bool` | `true` only when passages were found |
| `sources` | `SourceCitation[]` | empty list when `grounded=false` |
| `note` | `str\|null` | set to `"AI retrieval module is not integrated yet; fallback returned."` when the placeholder service is active; `null` otherwise |

**`SourceCitation` object:**

| Field | Type | Required | Notes |
|---|---|---|---|
| `filename` | `str` | yes | source PDF filename |
| `page_number` | `int` | yes | 1-indexed, `ge=1` |
| `passage` | `str` | yes | relevant text passage |
| `document_id` | `int\|null` | no | internal DB id |
| `version` | `int\|null` | no | document version number |
| `score` | `float\|null` | no | relevance score from retrieval engine |

**Fallback response 200** (no evidence found, or placeholder service active):
```json
{
  "question": "What is the fee for CS admission?",
  "answer": "I'm sorry, I couldn't find verified information in the uploaded campus documents to answer your question. Your question has been logged for review.",
  "grounded": false,
  "sources": [],
  "note": "AI retrieval module is not integrated yet; fallback returned."
}
```
`note` is `null` in this case if the AI module IS integrated but found no evidence. The question is always logged to `UnansweredQuestion` in this branch.

**Errors:**
| Status | When |
|---|---|
| `422` | validation failure (blank question, `top_k` out of range, missing `question`) |

---

## Documents

### `POST /api/v1/documents/upload`

Admin only. `Authorization: Bearer <token>` required.

**Request:** `multipart/form-data`

| Field | Type | Required | Notes |
|---|---|---|---|
| `file` | file (PDF) | yes | `.pdf` extension, `Content-Type: application/pdf` (or `application/octet-stream`); max size `MAX_UPLOAD_SIZE_MB` (default 10 MB); must have valid `%PDF-` header; must not be encrypted/password-protected; non-empty |
| `doc_key` | string | no | logical key for version grouping; if omitted, derived from filename stem (lowercased, non-alphanumeric → `_`); empty result falls back to `"document"` |
| `deactivate_previous` | bool | no | default `true`; when `true`, all previously-active versions of same `doc_key` are deactivated |

**Response 201:**
```json
{
  "id": 5,
  "filename": "fee_schedule_2025.pdf",
  "doc_key": "fee_schedule_2025",
  "version": 2,
  "is_active": true,
  "file_size": 245760,
  "page_count": 8,
  "uploaded_by": 1,
  "created_at": "2026-01-15T10:30:00+00:00",
  "updated_at": "2026-01-15T10:30:00+00:00",
  "chunk_count": 24
}
```
`uploaded_by` is `null` when the admin has no FK match (should not occur in practice).

**Errors:**
| Status | Detail |
|---|---|
| `400` | missing filename / not `.pdf` / unsupported content type / empty file / bad PDF header / corrupted PDF / encrypted PDF |
| `401` | missing or invalid bearer token |
| `413` | file exceeds `MAX_UPLOAD_SIZE_MB` |

---

### `GET /api/v1/documents`

No authentication.

**Query params:**
| Param | Type | Notes |
|---|---|---|
| `active_only` | `bool` | optional; filter by `is_active` |
| `doc_key` | `string` | optional; exact match on `doc_key` |

**Response 200:**
```json
{
  "total": 2,
  "documents": [
    {
      "id": 5,
      "filename": "fee_schedule_2025.pdf",
      "doc_key": "fee_schedule_2025",
      "version": 2,
      "is_active": true,
      "file_size": 245760,
      "page_count": 8,
      "uploaded_by": 1,
      "created_at": "2026-01-15T10:30:00+00:00",
      "updated_at": "2026-01-15T10:30:00+00:00"
    }
  ]
}
```
Ordered by `doc_key` ascending, `version` descending.

---

### `GET /api/v1/documents/{document_id}`

No authentication.

**Response 200:** `DocumentDetailResponse` (same as upload, includes `chunk_count`).

**Errors:** `404` — `{"detail": "Document not found."}`

---

### `PATCH /api/v1/documents/{document_id}/status`

Admin only.

**Request body:**
```json
{ "is_active": false }
```

**Response 200:** `DocumentResponse` (same shape as list items).

Side effect: deactivating calls `remove_document_from_index`; activating calls `index_document` on all stored chunks for that document.

**Errors:** `401`, `404`.

---

### `DELETE /api/v1/documents/{document_id}`

Admin only.

**Response 204** — no body.

Side effect: deletes DB record, all associated chunks (cascade), and the local PDF file; calls `remove_document_from_index`.

**Errors:** `401`, `404`.

---

## Admin

### `POST /api/v1/admin/login`

No authentication.

**Request body:**
```json
{ "username": "admin", "password": "change-me-in-production" }
```
`username`: 1–100 chars, required. `password`: 1–256 chars, required.

**Response 200:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer"
}
```

**Errors:**
| Status | Detail |
|---|---|
| `401` | `{"detail": "Incorrect username or password"}` — also returned when account is inactive; `WWW-Authenticate: Bearer` header set |

---

### `POST /api/v1/admin/register`

Admin only.

**Request body:**
```json
{ "username": "newadmin", "password": "secret123" }
```
`username`: 3–100 chars. `password`: 6–256 chars.

**Response 201:**
```json
{
  "id": 2,
  "username": "newadmin",
  "is_active": true,
  "created_at": "2026-01-15T10:30:00+00:00"
}
```

**Errors:** `401`, `409` (`{"detail": "Admin username already exists"}`), `422` (validation).

---

### `GET /api/v1/admin/me`

Admin only.

**Response 200:** `AdminResponse` object for the authenticated admin.

**Errors:** `401`.

---

### `GET /api/v1/admin/unanswered`

Admin only.

**Query param:** `resolved` — optional `bool`. Omit to get all questions regardless of resolution status.

**Response 200:**
```json
[
  {
    "id": 1,
    "question": "What is the fee for CS admission?",
    "reason": "ai_module_not_integrated",
    "resolved": false,
    "created_at": "2026-01-15T10:31:00+00:00"
  }
]
```
Ordered by `created_at` descending.

**Errors:** `401`.

---

### `PATCH /api/v1/admin/unanswered/{question_id}`

Admin only.

**Request body:**
```json
{ "resolved": true }
```

**Response 200:** `UnansweredQuestionResponse` for the updated record.

**Errors:** `401`, `404` (`{"detail": "Unanswered question not found."}`).

---

## Feedback

### `POST /api/v1/feedback`

No authentication (public).

**Request body:**
```json
{
  "question": "What is the fee for CS admission?",
  "answer": "The fee is ₹50,000.",
  "rating": 4,
  "comment": "Good but missing a reference link",
  "source_filename": "fee_schedule.pdf",
  "page_number": 3
}
```
| Field | Type | Constraints |
|---|---|---|
| `question` | `str` | required, 1–2000, not blank |
| `answer` | `str` | required, 1–5000, not blank |
| `rating` | `int` | required, `1–5` |
| `comment` | `str\|null` | optional, max 2000 |
| `source_filename` | `str\|null` | optional, max 255 |
| `page_number` | `int\|null` | optional, `ge=1` |

**Response 201:**
```json
{
  "id": 1,
  "question": "What is the fee for CS admission?",
  "answer": "The fee is ₹50,000.",
  "rating": 4,
  "comment": "Good but missing a reference link",
  "source_filename": "fee_schedule.pdf",
  "page_number": 3,
  "created_at": "2026-01-15T10:35:00+00:00"
}
```

**Errors:** `422` — validation failure (blank field, rating out of range, etc.).

---

### `GET /api/v1/feedback`

Admin only.

**Response 200:** `FeedbackResponse[]` ordered `created_at` descending.

**Errors:** `401`.

---

## Retrieval Service Interface (Member 3 — AI/FAISS Module)

Located: `app/services/retrieval_service.py`

The backend routes and document service are fully decoupled from Member 3's implementation. The integration point is the `BaseRetrievalService` abstract class and the `set_retrieval_service()` function.

### What Member 3 must implement

```python
class BaseRetrievalService(ABC):
    is_integrated: bool = False   # class attribute; override to True in the concrete class

    @abstractmethod
    def retrieve_and_answer(
        self,
        question: str,
        db: Session,             # SQLAlchemy session — read chunks from DocumentChunk directly
        top_k: int = 3,
    ) -> RetrievalResponse:
        """
        Retrieve relevant active document passages and generate a grounded answer.

        - May query the db session to read DocumentChunk rows
          (fields: id, document_id, page_number, chunk_index, content)
          and Document rows (for filename, doc_key, version, is_active).
        - Must respect document versioning: only use passages from
          is_active=True documents.
        - Must return found=True and a non-empty passages list when
          evidence exists.
        - Must return found=False with a reason string when no evidence
          is found (do NOT fabricate an answer).
        """

    def index_document(
        self,
        document_id: int,
        chunks: List[Dict[str, Any]],
    ) -> None:
        """
        Called after PDF extraction or reactivation.
        Update FAISS (or other) index with new/updated chunks.

        Each chunk dict:
          chunk_id: int       – DocumentChunk.id
          document_id: int    – Document.id
          filename: str       – original uploaded filename
          version: int        – document version number
          page_number: int    – 1-indexed page number
          chunk_index: int    – sequential chunk index within document
          content: str        – extracted text passage
        """

    def remove_document_from_index(
        self,
        document_id: int,
    ) -> None:
        """
        Called when a document is deactivated, replaced by a new version,
        or deleted. Remove all chunks for this document_id from the index.
        """
```

Register the implementation:
```python
from app.services.retrieval_service import set_retrieval_service
set_retrieval_service(MyFaissRetrievalService())
```

### Return type: `RetrievalResponse`

```python
@dataclass
class RetrievalResponse:
    found: bool                      # True when grounded passages exist
    answer: str                      # generated answer text (fallback string when found=False)
    passages: List[RetrievedPassage] # empty list when found=False
    reason: Optional[str]            # e.g. "no_evidence_found"; None when found=True
```

### Return type: `RetrievedPassage`

```python
@dataclass
class RetrievedPassage:
    filename: str                   # original PDF filename (required)
    page_number: int                # 1-indexed page (required)
    passage: str                    # relevant text passage (required)
    document_id: Optional[int]      # internal DB id (optional)
    version: Optional[int]          # document version (optional)
    score: Optional[float]          # relevance score (optional)
```

### Fallback behavior (implemented in `POST /api/v1/chat`)

| Condition | Response |
|---|---|
| `result.found=True` AND `result.passages` non-empty | `grounded=true`, `sources` populated from `passages`, `note=null` |
| `result.found=False` OR `passages` empty, AND service is placeholder (`is_integrated=False`) | `answer=FIXED_FALLBACK_ANSWER`, `grounded=false`, `sources=[]`, `note="AI retrieval module is not integrated yet; fallback returned."`, question logged to `UnansweredQuestion` with `reason="ai_module_not_integrated"` |
| `result.found=False` OR `passages` empty, AND service is integrated (`is_integrated=True`) | `answer=FIXED_FALLBACK_ANSWER`, `grounded=false`, `sources=[]`, `note=null`, question logged to `UnansweredQuestion` with `reason=result.reason or "no_evidence_found"` |

`FIXED_FALLBACK_ANSWER` constant:
```
"I'm sorry, I couldn't find verified information in the uploaded campus documents to answer your question. Your question has been logged for review."
```

### Chunk payload passed to `index_document` (exact dict keys)

Produced by `document_service.process_pdf_upload()` and `update_document_status()`:

```python
{
    "chunk_id":    int,   # DocumentChunk.id
    "document_id": int,   # Document.id
    "filename":    str,   # Document.filename
    "version":     int,   # Document.version
    "page_number": int,   # 1-indexed
    "chunk_index": int,   # sequential within document
    "content":     str,   # extracted text
}
```

---

## Environment Variables

All read at import time from `backend/.env` (via `load_dotenv`).

| Variable | Default | Description |
|---|---|---|
| `SECRET_KEY` | `dev-insecure-secret-change-in-production` | JWT signing secret. Warns in logs if unset. |
| `ALGORITHM` | `HS256` | JWT algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Token lifetime |
| `DATABASE_URL` | `sqlite:///./campusquery.db` | SQLAlchemy connection string |
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Comma-separated allowed origins |
| `MAX_UPLOAD_SIZE_MB` | `10` | PDF upload size cap |
| `UPLOAD_DIR` | `./uploads` | PDF storage directory (relative to `backend/`) |
| `DEFAULT_ADMIN_USERNAME` | *(empty)* | Seed admin username (dev only) |
| `DEFAULT_ADMIN_PASSWORD` | *(empty)* | Seed admin password (dev only) |

Default admin is seeded only on first start when both `DEFAULT_ADMIN_USERNAME` and `DEFAULT_ADMIN_PASSWORD` are set and the `admins` table is empty.

---

## Error Format (all 4xx/5xx)

FastAPI standard:
```json
{ "detail": "human-readable error message" }
```
