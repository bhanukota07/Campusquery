"""PDF upload validation, PyMuPDF text extraction, and document version management."""

import os
from pathlib import Path
import re
import threading
from typing import Dict, List, Optional, Tuple
import uuid

import fitz  # PyMuPDF
from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Document, DocumentChunk
from .retrieval_service import get_retrieval_service

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
MAX_UPLOAD_SIZE_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", "10"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024
ALLOWED_CONTENT_TYPES = {"application/pdf", "application/octet-stream"}
DEFAULT_CHUNK_SIZE = 350
DEFAULT_CHUNK_OVERLAP = 60

# ponytail: process-wide lock serializes the version-critical section of
# concurrent admin uploads (single uvicorn worker). Upgrade to a DB unique
# constraint on (doc_key, version) if ever running multiple workers.
_UPLOAD_VERSION_LOCK = threading.Lock()


def _get_upload_dir() -> Path:
    """Resolve and create the local PDF upload directory."""
    raw_dir = os.getenv("UPLOAD_DIR", "./uploads")
    upload_path = Path(raw_dir)
    if not upload_path.is_absolute():
        upload_path = BACKEND_DIR / upload_path
    upload_path.mkdir(parents=True, exist_ok=True)
    return upload_path


def _normalize_doc_key(filename: str, custom_key: Optional[str] = None) -> str:
    """Build a consistent logical key for grouping versions of the same document."""
    base = custom_key.strip() if custom_key and custom_key.strip() else Path(filename).stem
    normalized = re.sub(r"[^a-zA-Z0-9_-]+", "_", base.lower()).strip("_")
    return normalized or "document"


def _split_text_into_chunks(
    text: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> List[str]:
    """Split page text into overlapping passages for downstream AI indexing."""
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: List[str] = []
    step = max(1, chunk_size - overlap)
    start = 0
    while start < len(cleaned):
        end = start + chunk_size
        chunks.append(cleaned[start:end])
        if end >= len(cleaned):
            break
        start += step
    return chunks


_UPLOAD_READ_CHUNK_BYTES = 1024 * 1024  # 1 MB


async def _read_upload_with_limit(file: UploadFile, max_bytes: int) -> bytes:
    """Read an uploaded file in chunks and abort early if it exceeds max_bytes."""
    buffer = bytearray()
    while True:
        chunk = await file.read(_UPLOAD_READ_CHUNK_BYTES)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {MAX_UPLOAD_SIZE_MB} MB.",
            )
    return bytes(buffer)


def _extract_pdf_pages(file_bytes: bytes) -> Tuple[int, List[Dict[str, object]]]:
    """Extract text chunks per page from PDF bytes using PyMuPDF."""
    try:
        pdf_doc = fitz.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or corrupted PDF file.",
        ) from exc

    if pdf_doc.needs_pass:
        pdf_doc.close()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Encrypted or password-protected PDFs are not supported.",
        )

    chunks: List[Dict[str, object]] = []
    chunk_index = 0
    try:
        page_count = pdf_doc.page_count
        for page_idx in range(page_count):
            page = pdf_doc.load_page(page_idx)
            page_text = page.get_text("text") or ""
            for passage in _split_text_into_chunks(page_text):
                chunks.append(
                    {
                        "page_number": page_idx + 1,
                        "chunk_index": chunk_index,
                        "content": passage,
                    }
                )
                chunk_index += 1
    finally:
        pdf_doc.close()

    return page_count, chunks


async def process_pdf_upload(
    file: UploadFile,
    db: Session,
    admin_id: Optional[int] = None,
    doc_key: Optional[str] = None,
    deactivate_previous: bool = True,
) -> Document:
    """Validate, store, extract, and version a newly uploaded PDF document."""
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is required.",
        )

    safe_filename = Path(file.filename).name
    if not safe_filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported.",
        )

    if file.content_type and file.content_type.lower() not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported content type: {file.content_type}. Expected application/pdf.",
        )

    file_bytes = await _read_upload_with_limit(file, MAX_UPLOAD_BYTES)
    file_size = len(file_bytes)
    if file_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded PDF file is empty.",
        )

    if not file_bytes.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File content is not a valid PDF header.",
        )

    page_count, extracted_chunks = _extract_pdf_pages(file_bytes)
    resolved_key = _normalize_doc_key(safe_filename, doc_key)

    with _UPLOAD_VERSION_LOCK:
        max_version = (
            db.query(func.max(Document.version))
            .filter(Document.doc_key == resolved_key)
            .scalar()
        )
        next_version = (max_version or 0) + 1

        upload_dir = _get_upload_dir()
        stored_name = f"{resolved_key}_v{next_version}_{uuid.uuid4().hex[:8]}.pdf"
        stored_path = upload_dir / stored_name
        stored_path.write_bytes(file_bytes)

        deactivated_ids: List[int] = []
        if deactivate_previous:
            previous_active = (
                db.query(Document)
                .filter(
                    Document.doc_key == resolved_key,
                    Document.is_active.is_(True),
                )
                .all()
            )
            for prev in previous_active:
                prev.is_active = False
                deactivated_ids.append(prev.id)

        document = Document(
            filename=safe_filename,
            doc_key=resolved_key,
            version=next_version,
            is_active=True,
            file_path=str(stored_path),
            file_size=file_size,
            page_count=page_count,
            uploaded_by=admin_id,
        )
        db.add(document)
        db.flush()

        chunk_models = [
            DocumentChunk(
                document_id=document.id,
                page_number=int(chunk["page_number"]),
                chunk_index=int(chunk["chunk_index"]),
                content=str(chunk["content"]),
            )
            for chunk in extracted_chunks
        ]
        if chunk_models:
            db.add_all(chunk_models)
            db.flush()

        index_payload = [
            {
                "chunk_id": cm.id,
                "document_id": document.id,
                "filename": document.filename,
                "version": document.version,
                "page_number": cm.page_number,
                "chunk_index": cm.chunk_index,
                "content": cm.content,
            }
            for cm in chunk_models
        ]

        db.commit()
        db.refresh(document)

    retrieval = get_retrieval_service()
    for old_id in deactivated_ids:
        retrieval.remove_document_from_index(old_id)
    retrieval.index_document(document.id, index_payload)
    return document


def list_documents(
    db: Session,
    active_only: Optional[bool] = None,
    doc_key: Optional[str] = None,
) -> List[Document]:
    """List documents filtered by active status and/or logical doc_key."""
    query = db.query(Document)
    if active_only is not None:
        query = query.filter(Document.is_active.is_(active_only))
    if doc_key:
        query = query.filter(Document.doc_key == doc_key)
    return query.order_by(Document.doc_key.asc(), Document.version.desc()).all()


def get_document_by_id(db: Session, document_id: int) -> Document:
    """Fetch a single document or raise 404."""
    document = db.query(Document).filter(Document.id == document_id).first()
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    return document


def update_document_status(db: Session, document_id: int, is_active: bool) -> Document:
    """Activate or deactivate a specific document version."""
    document = get_document_by_id(db, document_id)
    document.is_active = is_active
    db.commit()
    db.refresh(document)

    retrieval = get_retrieval_service()
    if is_active:
        chunks = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == document.id)
            .order_by(DocumentChunk.chunk_index.asc())
            .all()
        )
        index_payload = [
            {
                "chunk_id": c.id,
                "document_id": document.id,
                "filename": document.filename,
                "version": document.version,
                "page_number": c.page_number,
                "chunk_index": c.chunk_index,
                "content": c.content,
            }
            for c in chunks
        ]
        retrieval.index_document(document.id, index_payload)
    else:
        retrieval.remove_document_from_index(document.id)
    return document


def delete_document(db: Session, document_id: int) -> None:
    """Delete a document record, its chunks, and its local PDF file."""
    document = get_document_by_id(db, document_id)
    file_path = Path(document.file_path)

    db.delete(document)
    db.commit()

    if file_path.exists() and file_path.is_file():
        file_path.unlink(missing_ok=True)

    get_retrieval_service().remove_document_from_index(document_id)


def get_accessible_document_file(db: Session, document_id: int) -> Tuple[Document, Path]:
    """Return an active document and its validated local file path without exposing paths."""
    document = get_document_by_id(db, document_id)
    if not document.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Document is inactive and unavailable for preview.",
        )

    upload_root = _get_upload_dir().resolve()
    resolved_path = Path(document.file_path).resolve()
    try:
        resolved_path.relative_to(upload_root)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document file is unavailable.",
        ) from exc

    if not resolved_path.exists() or not resolved_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document file is unavailable.",
        )

    return document, resolved_path


def render_document_page_png(
    db: Session,
    document_id: int,
    page_number: int,
    zoom: float = 1.5,
) -> Tuple[bytes, int]:
    """Render a single 1-indexed PDF page to PNG bytes using PyMuPDF."""
    document, file_path = get_accessible_document_file(db, document_id)
    safe_zoom = max(0.5, min(3.0, float(zoom)))

    try:
        pdf_doc = fitz.open(str(file_path))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to open PDF document for preview.",
        ) from exc

    try:
        total_pages = pdf_doc.page_count
        if page_number < 1 or page_number > total_pages:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Page number must be between 1 and {total_pages}.",
            )
        page = pdf_doc.load_page(page_number - 1)
        pix = page.get_pixmap(matrix=fitz.Matrix(safe_zoom, safe_zoom), alpha=False)
        return pix.tobytes("png"), total_pages
    finally:
        pdf_doc.close()
