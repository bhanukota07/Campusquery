"""Re-extract chunks for all stored documents using the current chunk size."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.database import SessionLocal
from app.models import Document, DocumentChunk
from app.services.document_service import _extract_pdf_pages

db = SessionLocal()
try:
    docs = db.query(Document).all()
    for doc in docs:
        pdf_path = Path(doc.file_path)
        if not pdf_path.exists():
            print(f"skip {doc.id} {doc.filename}: file missing")
            continue
        page_count, chunks = _extract_pdf_pages(pdf_path.read_bytes())
        db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
        for c in chunks:
            db.add(
                DocumentChunk(
                    document_id=doc.id,
                    page_number=int(c["page_number"]),
                    chunk_index=int(c["chunk_index"]),
                    content=str(c["content"]),
                )
            )
        doc.page_count = page_count
        print(f"doc {doc.id} {doc.filename}: {len(chunks)} chunks")
    db.commit()
finally:
    db.close()
