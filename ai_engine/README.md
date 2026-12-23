# ai_engine — Member 3 (AI/ML)

Document-grounded multilingual retrieval: PDF → chunks → embeddings → FAISS → cited answers.

## Files

| File | Responsibility |
|---|---|
| `pdf_processor.py` | PDF validation (`%PDF-` magic bytes), PyMuPDF page-wise extraction, overlapping chunking (550 chars / 100 overlap, page-boundary safe) |
| `embeddings.py` | Lazy-loaded `paraphrase-multilingual-MiniLM-L12-v2`, L2-normalized vectors |
| `search.py` | FAISS `IndexFlatIP` + JSON metadata sidecar, validated atomic rebuild, threshold-gated `query()` |
| `selftest.py` | End-to-end self-test (generates a sample PDF in memory) |

## Interface for Member 2 (FastAPI backend)

```python
from ai_engine import search

search.load_on_startup()                          # once at app boot

# Admin uploads a PDF (multipart file):
info = search.index_pdf(file_bytes, file.filename)   # auto re-index, same-name = new version

# Student asks a question:
res = search.query("fee last date eppudu?", top_k=3)
# res["matched"]  -> bool
# res["answer"]   -> best passage verbatim (extractive — no hallucination)
# res["sources"]  -> [{"document": "Fee.pdf", "page": 2, "chunk_index": 0}]
# res["hits"]     -> scored passages for debugging
# unmatched -> res["answer"] == FALLBACK_MESSAGE
```

`search.health()` returns `{chunks_indexed, documents, model, threshold}`.

## Persistence

- Vectors: `ai_engine/data/faiss.index`
- Metadata: `ai_engine/data/chunks_meta.json`
- Both saved after every `index_pdf()` and loaded at startup.

## Tunables (env vars)

- `EMBEDDING_MODEL` — default `paraphrase-multilingual-MiniLM-L12-v2`
- `SIMILARITY_THRESHOLD` — default `0.40` (calibrated: Telugu hits scored 0.45–0.64, English 0.65–0.77)
- `RETRIEVAL_TOP_K` — default `4`
- `AI_ENGINE_DATA` — index directory override

## Self-test

```powershell
python ai_engine/selftest.py
# 11 cases: EN / Telugu script / Tenglish / 2 fallbacks — all passing
```

## Notes for the team

- Chunks never span pages → citations are always exact.
- Re-uploading the same filename replaces its chunks (simple version control).
- Scanned PDFs (no text layer) are rejected with a clear error — OCR is out of scope.
- FAISS + SQLite separation per plan: FAISS = vectors, Member 2's DB = document/admin/feedback metadata. The JSON sidecar mirrors chunk metadata until Member 2 wires the DB.
