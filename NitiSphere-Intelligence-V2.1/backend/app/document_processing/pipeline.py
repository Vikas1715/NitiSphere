"""Upload -> extract -> chunk -> store pipeline (runs in a background task)."""
from datetime import datetime, timezone

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.document_processing.chunking import chunk_segments
from app.document_processing.extractors import extract
from app.models import Document, DocumentChunk, ExtractionJob
from app.services.storage import get_storage


def process_document(document_id: str) -> None:
    s = get_settings()
    with SessionLocal() as db:
        doc = db.get(Document, document_id)
        if not doc:
            return
        job = ExtractionJob(document_id=doc.id, status="running")
        doc.status = "extracting"
        db.add(job); db.commit()
        try:
            data = get_storage().get(doc.storage_path)
            res = extract(doc.filename, data)
            job.method = res.method
            doc.status, doc.status_message = res.status, res.message
            doc.page_count, doc.used_ocr = res.page_count, res.used_ocr
            doc.char_count, doc.doc_metadata = res.char_count, res.metadata or {}
            db.query(DocumentChunk).filter_by(document_id=doc.id).delete()
            if res.status != "failed":
                for i, c in enumerate(chunk_segments(res.segments, s.CHUNK_CHARS, s.CHUNK_OVERLAP)):
                    db.add(DocumentChunk(document_id=doc.id, project_id=doc.project_id, chunk_index=i,
                                         page_number=c.page, section=c.section, text=c.text))
                doc.analysis_status = "pending"
            else:
                doc.analysis_status = "skipped"
                doc.analysis_message = "Not analysed: text extraction failed."
            job.status = res.status
            job.error = res.message if res.status == "failed" else ""
        except Exception as e:
            doc.status, doc.analysis_status = "failed", "skipped"
            doc.status_message = f"Extraction failed ({type(e).__name__}). The document was NOT analysed."
            job.status, job.error = "failed", type(e).__name__
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
