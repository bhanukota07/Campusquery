"""Document upload, listing, versioning, and status management routes."""

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Admin, DocumentChunk
from ..schemas import (
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentResponse,
    DocumentStatusUpdate,
)
from ..services.auth_service import get_current_admin
from ..services.document_service import (
    delete_document,
    get_accessible_document_file,
    get_document_by_id,
    list_documents,
    process_pdf_upload,
    render_document_page_png,
    update_document_status,
)

router = APIRouter(prefix="/documents", tags=["documents"])


def _to_document_response(document, chunk_count: int) -> DocumentDetailResponse:
    return DocumentDetailResponse(
        id=document.id,
        filename=document.filename,
        doc_key=document.doc_key,
        version=document.version,
        is_active=document.is_active,
        file_size=document.file_size,
        page_count=document.page_count,
        uploaded_by=document.uploaded_by,
        created_at=document.created_at,
        updated_at=document.updated_at,
        chunk_count=chunk_count,
    )


@router.post(
    "/upload",
    response_model=DocumentDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a PDF document (Admin only)",
)
async def upload_document(
    file: UploadFile = File(..., description="PDF file to upload"),
    doc_key: Optional[str] = Form(
        default=None,
        description="Optional logical document key for grouping versions",
    ),
    deactivate_previous: bool = Form(
        default=True,
        description="Deactivate previous active versions of the same doc_key",
    ),
    db: Session = Depends(get_db),
    current_admin: Admin = Depends(get_current_admin),
) -> DocumentDetailResponse:
    """Validate, extract text via PyMuPDF, and store a new versioned PDF document."""
    document = await process_pdf_upload(
        file=file,
        db=db,
        admin_id=current_admin.id,
        doc_key=doc_key,
        deactivate_previous=deactivate_previous,
    )
    chunk_count = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == document.id)
        .count()
    )
    return _to_document_response(document, chunk_count)


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List uploaded documents",
)
def get_documents(
    active_only: Optional[bool] = None,
    doc_key: Optional[str] = None,
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """List documents with optional filtering by active status or doc_key."""
    docs = list_documents(db=db, active_only=active_only, doc_key=doc_key)
    counts: dict[int, int] = {}
    if docs:
        doc_ids = [d.id for d in docs]
        rows = (
            db.query(DocumentChunk.document_id, func.count(DocumentChunk.id))
            .filter(DocumentChunk.document_id.in_(doc_ids))
            .group_by(DocumentChunk.document_id)
            .all()
        )
        counts = {doc_id: count for doc_id, count in rows}
    items = [_to_document_response(d, counts.get(d.id, 0)) for d in docs]
    return DocumentListResponse(total=len(items), documents=items)


@router.get(
    "/{document_id}",
    response_model=DocumentDetailResponse,
    summary="Get document details",
)
def get_document(
    document_id: int,
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    """Retrieve metadata and chunk count for a specific document."""
    document = get_document_by_id(db=db, document_id=document_id)
    chunk_count = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == document.id)
        .count()
    )
    return _to_document_response(document, chunk_count)


@router.patch(
    "/{document_id}/status",
    response_model=DocumentResponse,
    summary="Activate or deactivate a document version (Admin only)",
)
def set_document_status(
    document_id: int,
    payload: DocumentStatusUpdate,
    db: Session = Depends(get_db),
    _current_admin: Admin = Depends(get_current_admin),
) -> DocumentResponse:
    """Toggle a document's active status."""
    document = update_document_status(
        db=db,
        document_id=document_id,
        is_active=payload.is_active,
    )
    chunk_count = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == document.id)
        .count()
    )
    return _to_document_response(document, chunk_count)


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a document version (Admin only)",
)
def remove_document(
    document_id: int,
    db: Session = Depends(get_db),
    _current_admin: Admin = Depends(get_current_admin),
) -> None:
    """Delete a document, its extracted chunks, and its stored PDF file."""
    delete_document(db=db, document_id=document_id)


@router.get(
    "/{document_id}/file",
    summary="Stream an active PDF document for preview",
)
def get_document_file(
    document_id: int,
    db: Session = Depends(get_db),
) -> FileResponse:
    """Serve the PDF file for an active document without exposing server paths."""
    document, file_path = get_accessible_document_file(db=db, document_id=document_id)
    return FileResponse(
        path=str(file_path),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{document.filename}"',
        },
    )


@router.get(
    "/{document_id}/pages/{page_number}",
    summary="Render a specific PDF page as PNG for source preview",
)
def get_document_page(
    document_id: int,
    page_number: int,
    zoom: float = Query(default=1.5, ge=0.5, le=3.0),
    db: Session = Depends(get_db),
) -> Response:
    """Render a 1-indexed page of an active PDF document as a PNG image."""
    png_bytes, total_pages = render_document_page_png(
        db=db,
        document_id=document_id,
        page_number=page_number,
        zoom=zoom,
    )
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "X-Total-Pages": str(total_pages),
            "Cache-Control": "private, max-age=300",
        },
    )
