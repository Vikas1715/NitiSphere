import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.serializers import document_out, evidence_out
from app.core.config import get_settings
from app.core.constants import ALLOWED_EXTENSIONS, STAGES
from app.core.permissions import ProjectCtx, project_access
from app.core.ratelimit import rate_limit
from app.database.session import get_db
from app.jobs.queue import enqueue
from app.models import Document, EvidenceItem
from app.schemas.api import ExternalResearchRequest
from app.services.audit import audit
from app.services.external_research import run_external_research
from app.services.storage import get_storage, safe_name

router = APIRouter(prefix="/api/projects/{project_id}", tags=["documents"])
MAX_DOCS = 50


def validate_upload(filename: str, data: bytes) -> str | None:
    """Return an error message, or None if the upload is acceptable."""
    import os
    ext = os.path.splitext(filename.lower())[1]
    if ext not in ALLOWED_EXTENSIONS:
        return f"Unsupported file type '{ext or 'none'}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
    if not data:
        return "The file is empty"
    if len(data) > get_settings().MAX_UPLOAD_MB * 1024 * 1024:
        return f"File exceeds the {get_settings().MAX_UPLOAD_MB} MB limit"
    head = data[:8]
    if ext == ".pdf" and not data[:1024].lstrip().startswith(b"%PDF"):
        return "File content does not look like a PDF"
    if ext in (".docx", ".xlsx") and not head.startswith(b"PK"):
        return f"File content does not look like a valid {ext} file"
    if ext in (".txt", ".csv") and b"\x00" in data[:4096] and not data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "File appears to be binary, not text"
    return None


@router.post("/documents", status_code=201, dependencies=[Depends(rate_limit("upload", 30))])
async def upload_documents(files: list[UploadFile] = File(...),
                           ctx: ProjectCtx = Depends(project_access("editor")), db: Session = Depends(get_db)):
    existing = db.query(Document).filter_by(project_id=ctx.project.id).count()
    accepted, rejected = [], []
    for f in files:
        name = f.filename or "file"
        if existing + len(accepted) >= MAX_DOCS:
            rejected.append({"filename": name, "error": f"Project document limit ({MAX_DOCS}) reached"}); continue
        data = await f.read(get_settings().MAX_UPLOAD_MB * 1024 * 1024 + 1)
        err = validate_upload(name, data)
        if err:
            rejected.append({"filename": name, "error": err}); continue
        path = f"projects/{ctx.project.id}/documents/{uuid.uuid4().hex}_{safe_name(name)}"
        try:
            get_storage().put(path, data, f.content_type or "application/octet-stream")
        except Exception:
            rejected.append({"filename": name, "error": "Could not store the file; please retry"}); continue
        d = Document(project_id=ctx.project.id, filename=name[:500], content_type=f.content_type or "",
                     size_bytes=len(data), storage_path=path, uploaded_by=ctx.user.id)
        db.add(d); db.commit()
        accepted.append(d)
        enqueue(db, "extract_document", {"document_id": d.id}, project_id=ctx.project.id, dedupe_key=f"extract:{d.id}", created_by=ctx.user.id)
        db.refresh(d)
    if accepted:
        audit(db, ctx.user, "document.upload", "project", ctx.project.id, ctx.project.id, {"count": len(accepted)})
    return {"documents": [document_out(d) for d in accepted], "rejected": rejected}


@router.get("/documents")
def list_documents(ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    docs = db.query(Document).filter_by(project_id=ctx.project.id).order_by(Document.created_at).all()
    return [document_out(d) for d in docs]


def _doc(db, ctx, doc_id) -> Document:
    d = db.get(Document, doc_id)
    if not d or d.project_id != ctx.project.id:
        raise HTTPException(404, "Document not found")
    return d


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, ctx: ProjectCtx = Depends(project_access("editor")), db: Session = Depends(get_db)):
    d = _doc(db, ctx, doc_id)
    get_storage().delete(d.storage_path)
    name = d.filename
    db.delete(d); db.commit()
    audit(db, ctx.user, "document.delete", "document", doc_id, ctx.project.id, {"filename": name})
    return {"deleted": True}


@router.get("/documents/{doc_id}/download")
def download_document(doc_id: str, ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    d = _doc(db, ctx, doc_id)
    try:
        data = get_storage().get(d.storage_path)
    except Exception:
        raise HTTPException(404, "The stored file could not be found")
    audit(db, ctx.user, "document.download", "document", doc_id, ctx.project.id)
    return Response(data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{safe_name(d.filename)}"'})


@router.get("/documents/{doc_id}/signed-url")
def signed_url(doc_id: str, ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    d = _doc(db, ctx, doc_id)
    url = get_storage().signed_url(d.storage_path, get_settings().SIGNED_URL_TTL_SECONDS)
    return {"url": url or f"/api/projects/{ctx.project.id}/documents/{doc_id}/download", "expires_in": get_settings().SIGNED_URL_TTL_SECONDS if url else None}


@router.post("/analyse", status_code=202, dependencies=[Depends(rate_limit("analyse", 10))])
def start_analysis(ctx: ProjectCtx = Depends(project_access("editor")), db: Session = Depends(get_db)):
    p = ctx.project
    if p.analysis_status == "running":
        raise HTTPException(409, "Document analysis is already running")
    pending = db.query(Document).filter(Document.project_id == p.id, Document.status.in_(["uploaded", "extracting"])).count()
    if pending:
        raise HTTPException(409, "Some documents are still being extracted. Wait a moment and retry.")
    usable = db.query(Document).filter(Document.project_id == p.id, Document.status.in_(["extracted", "partial"])).count()
    if usable == 0 and not p.external_research_enabled:
        raise HTTPException(422, "No documents with extractable text. Upload documents (or enable external research) first.")
    p.analysis_status = "running"; db.commit()
    audit(db, ctx.user, "analysis.start", "project", p.id, p.id)
    enqueue(db, "analyse_project", {"project_id": p.id, "user_id": ctx.user.id}, project_id=p.id, created_by=ctx.user.id)
    return {"status": "running"}


@router.get("/evidence")
def list_evidence(stage: str | None = None, source_type: str | None = None, kind: str | None = None,
                  ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    q = db.query(EvidenceItem).filter_by(project_id=ctx.project.id)
    if stage:
        if stage not in STAGES:
            raise HTTPException(422, "Invalid stage")
        q = q.filter_by(stage=stage)
    if source_type:
        q = q.filter_by(source_type=source_type)
    if kind:
        q = q.filter_by(kind=kind)
    return [evidence_out(e) for e in q.order_by(EvidenceItem.stage, EvidenceItem.created_at).limit(2000).all()]


@router.post("/external-research", dependencies=[Depends(rate_limit("external", 10))])
def external_research(body: ExternalResearchRequest, ctx: ProjectCtx = Depends(project_access("editor")), db: Session = Depends(get_db)):
    if not ctx.project.external_research_enabled:
        raise HTTPException(409, "External research is not enabled for this project. Enable it in project settings first.")
    if body.stages and any(s not in STAGES for s in body.stages):
        raise HTTPException(422, "Invalid stage")
    msg = run_external_research(db, ctx.project, ctx.user.id, body.queries, body.stages)
    audit(db, ctx.user, "external_research.run", "project", ctx.project.id, ctx.project.id)
    return {"message": msg}
