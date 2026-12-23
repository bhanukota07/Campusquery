# CampusQuery Vercel Deployment Readiness Audit

## 1. Project Directory Structure & Entry Points

```
campusquery-integration/
├── backend/                    # FastAPI backend
│   ├── app/
│   │   ├── main.py            # FastAPI app entry point (lifespan, routes, static files)
│   │   ├── database.py        # SQLAlchemy engine, session, migrations
│   │   ├── models.py          # ORM models (Admin, Document, DocumentChunk, Feedback, UnansweredQuestion, ApprovedAnswer)
│   │   ├── schemas.py         # Pydantic request/response schemas
│   │   ├── routes/
│   │   │   ├── __init__.py
│   │   │   ├── chat.py        # POST /api/v1/chat
│   │   │   ├── documents.py   # Document upload, list, preview, delete
│   │   │   ├── admin.py       # Admin auth, unanswered Q mgmt, approved answers
│   │   │   └── feedback.py    # Feedback submission & listing
│   │   └── services/
│   │       ├── auth_service.py      # JWT, PBKDF2 hashing
│   │       ├── document_service.py  # PDF upload, extraction, versioning, preview
│   │       ├── retrieval_service.py # Base interface + placeholder
│   │       ├── faiss_retrieval.py   # FAISS integration (Member 3)
│   │       └── unanswered_service.py # Clustering, analytics, approval workflow
│   ├── requirements.txt
│   ├── .env.example
│   └── uploads/               # PDF file storage (local FS)
├── ai_engine/                  # Member 3's AI retrieval engine
│   ├── search.py              # FAISS index + metadata JSON persistence
│   ├── embeddings.py          # SentenceTransformer lazy loader
│   ├── multilingual.py        # Telugu/Tenglish/English normalization
│   ├── pdf_processor.py       # PyMuPDF extraction + chunking
│   └── data/                  # FAISS index + metadata (persisted)
│       ├── faiss.index        # ~204 KB
│       ├── chunks_meta.json   # ~104 KB
│       ├── raghu_faqs.sha256
│       └── website_pages.sha256
├── frontend/                   # React + Vite
│   ├── src/
│   │   ├── main.jsx
│   │   ├── App.jsx            # Main chat UI + AdminPanel
│   │   ├── components/
│   │   │   ├── AdminPanel.jsx # Documents, Unanswered, Feedback tabs
│   │   │   └── PdfPreviewModal.jsx
│   │   ├── services/api.js    # Central API client (VITE_API_BASE_URL)
│   │   └── utils/chatHelpers.js
│   ├── vite.config.js         # Dev proxy to localhost:8000
│   └── .env.example
├── start-server.ps1           # LAN deployment script
└── LAN_DEPLOYMENT.md
```

**Key Entry Points:**
- Backend: `backend/app/main.py` → `uvicorn app.main:app`
- Frontend dev: `npm run dev` (Vite on :5173, proxies `/api` to :8000)
- Frontend build: `npm run build` → `frontend/dist/`
- Production: FastAPI serves both API and static `frontend/dist` on single port

---

## 2. Frontend API Request Configuration

**File:** `frontend/src/services/api.js`
- Uses `import.meta.env.VITE_API_BASE_URL` (empty string by default)
- Dev mode: Relative `/api/v1/...` paths → Vite proxy → `http://localhost:8000`
- Production: Can set `VITE_API_BASE_URL=http://<server-ip>:8000` for separate static hosting
- When built and served by FastAPI (same-origin): all API calls are relative, no CORS needed

**Vite Proxy** (`frontend/vite.config.js`):
```js
proxy: {
  "/api": { target: "http://localhost:8000", changeOrigin: true }
}
```

---

## 3. SQLite Read/Write Locations

**File:** `backend/app/database.py`
- `DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{(BACKEND_DIR / 'campusquery.db').as_posix()}")`
- Default: `backend/campusquery.db` (anchored to backend directory)
- WAL mode + busy_timeout=30000ms via connect event listener
- `check_same_thread=False` for concurrent access

**Write Operations:**
- `ensure_schema_migrations()` - ALTER TABLE on startup
- `ensure_default_admin()` - INSERT admin on first run
- All CRUD via `get_db()` dependency in routes
- Document upload: INSERT Document + DocumentChunk rows
- Admin approvals: INSERT ApprovedAnswer + UPDATE UnansweredQuestion
- Feedback: INSERT Feedback

**Read Operations:**
- All list/get endpoints via `get_db()` sessions
- FAISS sync on startup queries Documents + DocumentChunks + ApprovedAnswers

---

## 4. PDF Upload, Storage, Retrieval & Preview

**Upload** (`backend/app/services/document_service.py`):
- `process_pdf_upload()` saves to `UPLOAD_DIR` (default `./uploads`)
- Filename pattern: `{doc_key}_v{version}_{uuid}.pdf`
- `MAX_UPLOAD_SIZE_MB=10` (10 MB limit)
- Thread lock `_UPLOAD_VERSION_LOCK` serializes version assignment

**Storage:**
- Local filesystem: `backend/uploads/`
- File path stored in `Document.file_path` column
- `get_accessible_document_file()` validates path is under upload root

**Preview** (routes in `documents.py`):
- `GET /documents/{id}/file` → `FileResponse` streams PDF inline
- `GET /documents/{id}/pages/{page_number}` → PyMuPDF renders PNG at zoom level

**Delete:**
- `delete_document()` removes DB row + physical file via `Path.unlink()`

---

## 5. FAISS Index & Metadata Lifecycle

**File:** `ai_engine/search.py`
- Singleton `KnowledgeIndex` with `faiss.IndexFlatIP` + parallel `meta` list
- Persistence: `INDEX_PATH = DATA_DIR / "faiss.index"`, `META_PATH = DATA_DIR / "chunks_meta.json"`
- `DATA_DIR = Path(os.getenv("AI_ENGINE_DATA", Path(__file__).parent / "data"))`

**Operations:**
| Operation | Function | Persistence |
|-----------|----------|-------------|
| Load on startup | `load_on_startup()` → `_ensure_loaded()` → `_engine.load()` | Reads `faiss.index` + `chunks_meta.json` |
| Rebuild full index | `_engine.rebuild(rows)` → `_engine.save()` | Writes both files atomically |
| Sync active docs | `FaissRetrievalService.sync_active_documents()` → `reset_document_index()` + per-doc `index_document()` | Full rebuild + save |
| Add/Update document | `replace_document_chunks()` / `index_document()` | Filter meta, rebuild, save |
| Remove document | `remove_document_id()` / `remove_document()` | Filter meta, rebuild, save |
| Approved answers | `replace_approved_answers()` | Filter meta, rebuild, save |
| Keyword fallback | `keyword_query()` | Reads in-memory meta |

**State Tracking:**
- `KB_DATASET_STATE` (SHA256 + format version) tracks Raghu KB JSON changes
- `WEBSITE_STATE` tracks website crawl cache changes
- Rebuilds only when source data changes

---

## 6. Sentence Transformers Model Download & Initialization

**File:** `ai_engine/embeddings.py`
```python
MODEL_NAME = os.getenv("EMBEDDING_MODEL", "paraphrase-multilingual-MiniLM-L12-v2")

class Embedder:
    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            try:
                self._model = SentenceTransformer(self.model_name, local_files_only=True)
            except Exception:
                self._model = SentenceTransformer(self.model_name)  # Downloads if missing
        return self._model
```

**Behavior:**
- First request triggers download (~120 MB model) to `~/.cache/huggingface`
- `local_files_only=True` attempted first (fails on cold start)
- Falls back to download on first run
- Model stays in memory as singleton (`_embedder = Embedder()`)

**Vercel Concerns:**
- Cold start: model download blocks first request (30s+ timeout risk)
- Function size: model weights exceed 50 MB limit if bundled
- No persistent filesystem between invocations (re-downloads each cold start)

---

## 7. Background Tasks, Locks, Singletons & Startup Events

| Component | Location | Type | Vercel Risk |
|-----------|----------|------|-------------|
| `lifespan` | `main.py` | FastAPI lifespan context | Runs on each cold start |
| `Base.metadata.create_all()` | `lifespan` | DB schema init | OK on managed DB |
| `ensure_schema_migrations()` | `lifespan` | ALTER TABLE | OK |
| `ensure_default_admin()` | `lifespan` | Seed admin | OK |
| `FaissRetrievalService()` init | `lifespan` | Loads model + FAISS index | **HIGH RISK** - slow, large |
| `ai_search.load_on_startup()` | `faiss_retrieval.py` | Loads index + embeds KB | **HIGH RISK** |
| `_UPLOAD_VERSION_LOCK` | `document_service.py` | `threading.Lock()` | **BROKEN** - no shared memory across invocations |
| `_engine` singleton | `search.py` | Module-level `KnowledgeIndex` | **BROKEN** - not persisted across invocations |
| `_embedder` singleton | `embeddings.py` | Module-level `Embedder` | **BROKEN** - re-downloads each cold start |
| `_lock` | `search.py` | `threading.RLock()` | **BROKEN** - no cross-invocation locking |

---

## 8. Environment Variables & Secrets Required

**Backend** (`backend/.env.example`):
```
HOST=0.0.0.0
PORT=8000
SECRET_KEY=<strong random>          # JWT signing - REQUIRED
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
DATABASE_URL=sqlite:///./campusquery.db  # Will change for managed DB
CORS_ORIGINS=http://localhost:3000,...  # Must include Vercel frontend URL
MAX_UPLOAD_SIZE_MB=10
UPLOAD_DIR=./uploads                  # Will change for object storage
DEFAULT_ADMIN_USERNAME=admin          # Dev only
DEFAULT_ADMIN_PASSWORD=change-me      # Dev only
FRONTEND_DIST_DIR=                    # Optional: custom frontend build path
CAMPUSQUERY_SKIP_AI_STARTUP=          # Optional: skip FAISS init
```

**AI Engine** (implicit):
```
EMBEDDING_MODEL=paraphrase-multilingual-MiniLM-L12-v2
SIMILARITY_THRESHOLD=0.60
RETRIEVAL_TOP_K=4
AI_ENGINE_DATA=./ai_engine/data       # FAISS persistence path
RAGHU_KB_JSON=.../data/raghu_faqs.json
```

**Frontend** (`frontend/.env.example`):
```
VITE_API_BASE_URL=                    # Empty = same-origin; set for separate hosting
```

---

## 9. Python Dependency Sizes & Vercel Compatibility

| Package | Version | Size (est.) | Vercel Concern |
|---------|---------|-------------|----------------|
| fastapi | 0.115+ | ~10 MB | OK |
| uvicorn[standard] | 0.30+ | ~5 MB | OK (but Vercel uses own ASGI) |
| sqlalchemy | 2.0+ | ~8 MB | OK |
| pydantic | 2.0+ | ~15 MB | OK |
| pyjwt | 2.9+ | ~1 MB | OK |
| **pymupdf** | 1.24+ | **~30 MB** | **Large binary (C extension)** |
| python-multipart | 0.0.9 | ~1 MB | OK |
| python-dotenv | 1.0+ | ~1 MB | OK |
| **sentence-transformers** | 3.0+ | **~150 MB+** | **HUGE - includes torch, transformers, safetensors** |
| **faiss-cpu** | 1.8+ | **~50 MB** | **Large binary (C++)** |
| beautifulsoup4 | 4.12+ | ~2 MB | OK |
| requests | 2.31+ | ~2 MB | OK |
| httpx | 0.27+ | ~2 MB | OK |

**Total cold-install size: ~270+ MB** — far exceeds Vercel's 250 MB deployment package limit and 50 MB function size limit.

**Critical Blockers:**
- `sentence-transformers` pulls in `torch` (~1 GB), `transformers`, `tokenizers`, `safetensors`
- `faiss-cpu` is a C++ binary with AVX2 requirements
- `pymupdf` (fitz) is a C extension

---

## 10. Features That Break in Serverless (Vercel)

| Feature | Why It Breaks | Severity |
|---------|---------------|----------|
| **FAISS index in local filesystem** | Ephemeral FS; index lost on each cold start; no cross-invocation persistence | **BLOCKER** |
| **SentenceTransformer model load** | 120 MB download on cold start > 30s timeout; no persistent cache | **BLOCKER** |
| **Threading locks (`_UPLOAD_VERSION_LOCK`, `_lock`)** | No shared memory across functions; race conditions on concurrent uploads | **BLOCKER** |
| **Module-level singletons (`_engine`, `_embedder`)** | Re-initialized per invocation; FAISS index rebuilt from scratch each request | **BLOCKER** |
| **Local PDF file storage (`UPLOAD_DIR`)** | Ephemeral FS; uploaded files vanish after request | **BLOCKER** |
| **PDF preview rendering (PyMuPDF)** | Requires local file path; C extension may not work in Vercel Python runtime | **HIGH** |
| **SQLite local file** | Ephemeral FS; data loss; no concurrent write support | **BLOCKER** |
| **Vite dev proxy** | Dev-only; production uses FastAPI static mount | N/A (dev only) |

**Features That WORK with Changes:**
- JWT auth (stateless) ✓
- Chat API (with external retrieval service) ✓
- Admin CRUD (with managed DB) ✓
- Feedback submission ✓
- Frontend (static build) ✓

---

# PROPOSED VERCEL-COMPATIBLE ARCHITECTURE

## High-Level Design

```
┌─────────────────────────────────────────────────────────────────┐
│                         VERCEL                                   │
│  ┌──────────────────┐         ┌────────────────────────────┐   │
│  │  Frontend        │         │  Backend (FastAPI)         │   │
│  │  (Static Build)  │────────▶│  @vercel/python            │   │
│  │  Vercel Static   │  HTTPS  │  Serverless Functions      │   │
│  └──────────────────┘         └───────────┬────────────────┘   │
│                                            │                    │
│                                            ▼                    │
│  ┌─────────────────────────────────────────────────────────┐  │
│  │              EXTERNAL MANAGED SERVICES                   │  │
│  │  ┌─────────────┐  ┌──────────────┐  ┌────────────────┐  │  │
│  │  │ PostgreSQL  │  │ Object Store │  │  Vector Index  │  │  │
│  │  │ (Neon/      │  │ (S3/R2/      │  │  Service       │  │  │
│  │  │  Supabase/  │  │  Cloudflare  │  │  (Pinecone/    │  │  │
│  │  │  PlanetScale)    │  R2)          │  │  Weaviate/     │  │  │
│  │  └─────────────┘  └──────────────┘  │  Upstash)      │  │  │
│  │       ▲               ▲             └────────────────┘  │  │
│  │       │               │                  ▲               │  │
│  │       └───────────────┼──────────────────┘               │  │
│  │                       ▼                                  │  │
│  │  ┌─────────────────────────────────────────────────┐    │  │
│  │  │     Embedding API (External)                     │    │  │
│  │  │  • Voyage AI / Cohere / Jina AI / OpenAI        │    │  │
│  │  │  • OR self-hosted GPU endpoint                   │    │  │
│  │  └─────────────────────────────────────────────────┘    │  │
│  └─────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

## Component-by-Component Migration

### 1. Database: SQLite → Managed PostgreSQL
- **Provider**: Neon (serverless Postgres), Supabase, or PlanetScale
- **Connection**: `DATABASE_URL=postgresql://user:pass@host/db?sslmode=require`
- **Pool**: Use `psycopg2` or `asyncpg` with connection pooling (PgBouncer via Neon)
- **Schema**: Identical — SQLAlchemy models work unchanged
- **Migrations**: Keep `ensure_schema_migrations()` or switch to Alembic

### 2. PDF Storage: Local FS → S3-Compatible Object Store
- **Provider**: AWS S3, Cloudflare R2 (zero egress), or Supabase Storage
- **Upload**: Presigned POST URLs from backend → direct browser-to-S3 upload
- **Preview**: Presigned GET URLs (short TTL) for PDF streaming & page rendering
- **Backend changes**: 
  - `document_service.py`: Replace `Path.write_bytes()` / `FileResponse` with S3 client
  - Store `s3_key` instead of `file_path` in `Document` model
  - PyMuPDF for page rendering: download to `/tmp` (512 MB limit), render, return PNG

### 3. FAISS Index: Local Files → Managed Vector Database
**Requirement: Keep FAISS as retrieval engine**

**Option A: Upstash Vector (Serverless FAISS-compatible)**
- Native FAISS HNSW/Flat indexes
- REST API + Python SDK
- Serverless, pay-per-request
- Metadata filtering support
- **Best fit: Designed for Vercel/serverless**

**Option B: Pinecone (Serverless)**
- Managed FAISS-style indexes
- More expensive but mature
- Metadata filtering + namespaces

**Option C: Self-hosted FAISS on Fly.io/Render + API**
- Run `ai_engine/search.py` as separate service
- Backend calls `/query`, `/index`, `/delete` via HTTP
- Full control but ops overhead

**Recommended: Upstash Vector** — built for this exact use case.

**Migration:**
- Replace `ai_engine/search.py` `KnowledgeIndex` with Upstash Vector client
- Keep same metadata schema (`document_id`, `version`, `page`, `chunk_index`, etc.)
- `replace_document_chunks()` → upsert vectors with metadata
- `remove_document_id()` → delete by metadata filter
- `query()` → vector search with metadata filter

### 4. Embeddings: Local SentenceTransformers → External Embedding API
**Options (pick one):**
| Provider | Model | Dimensions | Cost | Latency |
|----------|-------|------------|------|---------|
| Voyage AI | voyage-3-large | 1024 | $0.10/1M tokens | ~50ms |
| Cohere | embed-multilingual-v3.0 | 1024 | $0.10/1M tokens | ~80ms |
| Jina AI | jina-embeddings-v3 | 1024 | $0.18/1M tokens | ~100ms |
| OpenAI | text-embedding-3-large | 3072 | $0.13/1M tokens | ~150ms |

**Implementation:**
- New `embeddings_client.py` with HTTP calls to provider API
- Cache embeddings in Redis (Upstash Redis) for repeated queries
- Batch embedding for document indexing (async)

**Fallback**: If budget requires free tier, use `sentence-transformers` ONCE at build time to pre-compute embeddings for static KB (Raghu FAQs), store in vector DB. Only dynamic PDF uploads need runtime embeddings.

### 5. FastAPI on Vercel: `@vercel/python` Adapter
**Configuration** (`vercel.json`):
```json
{
  "buildCommand": "cd frontend && npm run build",
  "outputDirectory": "frontend/dist",
  "framework": null,
  "functions": {
    "backend/app/main.py": {
      "maxDuration": 30,
      "memory": 1024
    }
  },
  "rewrites": [
    { "source": "/api/(.*)", "destination": "/api/$1" },
    { "source": "/(.*)", "destination": "/index.html" }
  ]
}
```

**Backend changes:**
- Remove `lifespan` FAISS/model loading (moved to external services)
- Remove `StaticFiles` mount (Vercel serves `frontend/dist` separately)
- Keep only API routes under `/api/v1/*`
- Use `Mangum` or `@vercel/python` ASGI handler

### 6. Frontend: Static Build on Vercel
- `npm run build` → `frontend/dist/`
- Vercel Static deployment (separate from Functions)
- `VITE_API_BASE_URL=https://<project>.vercel.app` (same domain)
- No CORS issues (same origin)

---

## Staged Implementation Plan

### Stage 0: Prep & Validation (No Code Changes)
- [ ] Provision Neon Postgres database
- [ ] Provision Cloudflare R2 bucket for PDFs
- [ ] Provision Upstash Vector index (dimension matching embedding model)
- [ ] Provision Upstash Redis for embedding cache
- [ ] Choose embedding provider (Voyage AI recommended for multilingual)
- [ ] Test embedding API + vector DB integration locally

### Stage 1: Database Migration (Backend Only)
**Files to Modify:**
1. `backend/requirements.txt` — add `psycopg2-binary`, `asyncpg`, remove nothing yet
2. `backend/app/database.py` — support Postgres URL, pool config, remove SQLite pragmas
3. `backend/.env.example` — add Postgres DATABASE_URL example
4. `backend/app/models.py` — verify no SQLite-specific types (looks clean)
5. `backend/app/main.py` — remove `FRONTEND_DIST_DIR` static mount logic

**Migration:**
- Dump SQLite: `sqlite3 campusquery.db .dump > dump.sql`
- Transform for Postgres (remove `PRAGMA`, fix `AUTOINCREMENT` → `SERIAL`)
- Import to Neon
- Verify all routes work with Postgres locally

### Stage 2: PDF Storage → R2/S3
**Files to Modify:**
1. `backend/requirements.txt` — add `boto3` or `aws-s3`
2. `backend/app/services/document_service.py` — rewrite storage logic
3. `backend/app/routes/documents.py` — change preview endpoints to presigned URLs
4. `backend/app/models.py` — `file_path` → `s3_key` (string, nullable=False)
5. `backend/.env.example` — add `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`, `R2_PUBLIC_URL`

**New Files:**
- `backend/app/services/storage_service.py` — S3/R2 client wrapper

### Stage 3: FAISS + Embeddings → Upstash Vector + Voyage AI
**Files to Modify:**
1. `backend/requirements.txt` — remove `sentence-transformers`, `faiss-cpu`, `pymupdf` (keep for local PDF processing), add `upstash-vector`, `voyageai` (or `cohere`, `httpx` for generic)
2. `backend/app/services/faiss_retrieval.py` — **REPLACE ENTIRELY** with Upstash Vector client
3. `backend/app/services/retrieval_service.py` — keep interface, update implementation
4. `backend/app/main.py` — remove AI startup from lifespan
5. `ai_engine/` — **ARCHIVE** (no longer used by backend)

**New Files:**
- `backend/app/services/vector_service.py` — Upstash Vector wrapper (index, search, delete, upsert)
- `backend/app/services/embedding_service.py` — Voyage AI / Cohere client with Redis cache

**Data Migration:**
- Export current FAISS metadata: `ai_engine/data/chunks_meta.json`
- Generate embeddings for all chunks via Voyage AI (batch)
- Upsert to Upstash Vector with metadata
- Verify search quality matches local FAISS

### Stage 4: Vercel Deployment Configuration
**Files to Create:**
1. `vercel.json` — routing, function config
2. `backend/vercel_build.sh` — install script if needed

**Files to Modify:**
1. `backend/app/main.py` — add Vercel ASGI handler export
2. `frontend/.env.production` — `VITE_API_BASE_URL=https://<project>.vercel.app`

**Deploy:**
- Connect GitHub repo to Vercel
- Configure environment variables in Vercel dashboard
- Deploy and test

### Stage 5: Frontend Polish & Verification
- Test all flows: chat, admin login, document upload, preview, feedback
- Verify PDF preview works via presigned URLs
- Verify multilingual search quality
- Load test concurrent uploads (check version locking via DB constraint)
- Monitor cold start latency

---

## Exact Files Requiring Modification

### Backend Core (12 files)
| File | Change Type |
|------|-------------|
| `backend/requirements.txt` | Replace deps |
| `backend/app/database.py` | Postgres support |
| `backend/app/models.py` | `file_path` → `s3_key` |
| `backend/app/main.py` | Remove lifespan AI, static mount, add Vercel handler |
| `backend/app/services/document_service.py` | S3 upload/download |
| `backend/app/services/faiss_retrieval.py` | **Full rewrite** → Upstash Vector |
| `backend/app/services/retrieval_service.py` | Keep interface |
| `backend/app/services/auth_service.py` | No change (verify) |
| `backend/app/services/unanswered_service.py` | No change (verify) |
| `backend/app/routes/documents.py` | Presigned URL endpoints |
| `backend/app/routes/chat.py` | No change (verify) |
| `backend/app/routes/admin.py` | No change (verify) |

### New Backend Services (3 files)
| File | Purpose |
|------|---------|
| `backend/app/services/storage_service.py` | R2/S3 client |
| `backend/app/services/vector_service.py` | Upstash Vector client |
| `backend/app/services/embedding_service.py` | Voyage AI + Redis cache |

### Frontend (2 files)
| File | Change |
|------|--------|
| `frontend/.env.example` | Document `VITE_API_BASE_URL` for production |
| `frontend/vite.config.js` | Verify build output path |

### DevOps/Config (3 files)
| File | Purpose |
|------|---------|
| `vercel.json` | Vercel routing + function config |
| `backend/.env.example` | All new env vars documented |
| `.github/workflows/deploy.yml` | Optional: CI/CD |

### Archived (Reference Only)
| Path | Status |
|------|--------|
| `ai_engine/` | Archive — replaced by external services |
| `backend/uploads/` | Empty — replaced by R2 |

---

## Critical Decisions Needed

1. **Embedding Provider**: Voyage AI (best multilingual), Cohere (good free tier), or self-hosted?
2. **Vector DB**: Upstash Vector (serverless, FAISS-native) vs Pinecone vs self-hosted?
3. **Object Storage**: Cloudflare R2 (zero egress) vs AWS S3 vs Supabase Storage?
4. **Postgres**: Neon (serverless, branches) vs Supabase (auth+storage+db) vs PlanetScale?
5. **PDF Preview**: Presigned GET URLs (simple) vs proxy through backend (more control)?
6. **Version Locking**: Replace thread lock with DB unique constraint `(doc_key, version)`?

---

## Estimated Effort

| Stage | Effort | Risk |
|-------|--------|------|
| Stage 1: Database | 4-6 hrs | Low |
| Stage 2: Object Storage | 6-8 hrs | Medium (presigned URL flow) |
| Stage 3: Vector + Embeddings | 12-16 hrs | **High** (search quality parity) |
| Stage 4: Vercel Config | 2-4 hrs | Low |
| Stage 5: Testing | 8-12 hrs | Medium |
| **Total** | **32-46 hrs** | |

---

## What Is NOT Changing

- Database schema (Admin, Document, DocumentChunk, Feedback, UnansweredQuestion, ApprovedAnswer)
- API contracts (`/api/v1/chat`, `/documents`, `/admin`, `/feedback`)
- Frontend UI components and logic
- Multilingual query normalization (moved to embedding service input)
- Admin approval workflow and clustering logic
- Verification statuses and metadata schema

---

## Appendix: Local Test Commands

```bash
# Test Postgres connection
DATABASE_URL=postgresql://... python -c "from app.database import engine; print(engine.connect())"

# Test R2 upload
python -c "from app.services.storage_service import upload_pdf; ..."

# Test Upstash Vector
python -c "from app.services.vector_service import vs; vs.upsert([...]); print(vs.query('test'))"

# Test Voyage AI embeddings
python -c "from app.services.embedding_service import embed; print(embed(['test query']))"

# Full local simulation
cd backend && uvicorn app.main:app --reload
cd frontend && npm run dev
```