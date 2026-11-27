from datetime import timezone
from sqlalchemy.orm import Session

from app.core.constants import ORCHESTRATOR_STAGE, STAGES
from app.models import AgentOutput, AgentRun, Document, EvidenceItem, Profile, Project
from app.services.progress import progress_for_projects


def iso(d):
    """ISO-8601 with an explicit UTC offset. SQLite returns naive datetimes (always stored as UTC); without a zone the browser would read them as local time."""
    if not d:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.isoformat()


def profile_out(p: Profile) -> dict:
    from app.services.members import user_card
    return {**{k: v for k, v in (user_card(p) or {}).items() if k in ("avatar_version", "oauth_avatar_url")}, "designation": p.designation, "phone": p.phone, "timezone_offset_minutes": p.timezone_offset_minutes, "id": p.id, "email": p.email, "full_name": p.full_name, "organisation": p.organisation, "role": p.role,
            "is_active": p.is_active, "created_at": iso(p.created_at), "last_login_at": iso(p.last_login_at)}


def my_roles(db: Session, user: Profile, projects: list[Project]) -> dict[str, str | None]:
    from app.models import ProjectMember
    mem = {m.project_id: m.role for m in db.query(ProjectMember).filter(ProjectMember.user_id == user.id,
                                                                         ProjectMember.project_id.in_([p.id for p in projects] or [""])).all()}
    out = {}
    for p in projects:  # same precedence as core.permissions.effective_role
        out[p.id] = "admin" if user.role == "admin" else ("owner" if p.owner_id == user.id else mem.get(p.id))
    return out


def projects_out(db: Session, projects: list[Project], roles: dict[str, str | None], detail: bool = False) -> list[dict]:
    """Serialise projects with bulk-computed progress (single source of truth: services.progress)."""
    from sqlalchemy import func
    from app.models import Document
    from app.services.members import user_card
    prog = progress_for_projects(db, [p.id for p in projects])
    counts = dict(db.query(Document.project_id, func.count(Document.id)).filter(Document.project_id.in_([p.id for p in projects] or [""])).group_by(Document.project_id).all())
    out = []
    for p in projects:
        pr = prog[p.id]
        running = pr["summary"]["running"] > 0 or p.analysis_status == "running"
        d = {"id": p.id, "title": p.title, "sector": p.sector, "issue": p.issue, "lifecycle": p.lifecycle,
             "execution_status": "running" if running else ("failed" if pr["summary"]["failed"] else "idle"),
             "current_stage": p.current_stage, "owner_id": p.owner_id, "owner_name": p.owner.full_name or p.owner.email,
             "owner_email": p.owner.email, "owner": user_card(p.owner), "external_research_enabled": p.external_research_enabled,
             "analysis_status": p.analysis_status, "analysis_message": p.analysis_message, "created_at": iso(p.created_at),
             "updated_at": iso(p.updated_at), "my_role": roles.get(p.id), "row_version": p.row_version,
             "progress": pr["summary"], "stages": pr["stages"], "stages_completed": pr["summary"]["produced"],
             "document_count": counts.get(p.id, 0)}
        if detail:
            d.update(description=p.description, prompt=p.prompt, context=p.context)
        out.append(d)
    return out


def project_out(db: Session, p: Project, role: str | None = None, detail: bool = False) -> dict:
    return projects_out(db, [p], {p.id: role}, detail)[0]


def document_out(d: Document) -> dict:
    return {"id": d.id, "filename": d.filename, "size_bytes": d.size_bytes, "status": d.status,
            "status_message": d.status_message, "analysis_status": d.analysis_status,
            "analysis_message": d.analysis_message, "content_hash": d.content_hash, "page_count": d.page_count, "char_count": d.char_count,
            "used_ocr": d.used_ocr, "metadata": d.doc_metadata or {}, "created_at": iso(d.created_at)}


def evidence_out(e: EvidenceItem) -> dict:
    return {"id": e.id, "stage": e.stage, "kind": e.kind, "text": e.text, "source_type": e.source_type,
            "document_id": e.document_id, "document_name": e.document.filename if e.document else None,
            "page_ref": e.page_ref, "section": e.section, "source_title": e.source_title, "source_url": e.source_url,
            "source_org": e.source_org, "source_date": e.source_date, "related_ids": e.related_ids or [],
            "is_mock": e.is_mock, "created_at": iso(e.created_at)}


def run_out(r: AgentRun) -> dict:
    return {"id": r.id, "group_id": r.group_id, "stage": r.stage, "status": r.status, "message": r.message,
            "provider": r.provider, "model": r.model, "is_mock": r.is_mock, "instructions": r.instructions,
            "started_at": iso(r.started_at), "finished_at": iso(r.finished_at), "created_at": iso(r.created_at)}


def output_out(o: AgentOutput, db: Session | None = None) -> dict:
    return {"id": o.id, "stage": o.stage, "version": o.version, "is_current": o.is_current, "content": o.content,
            "review_status": o.review_status, "is_mock": o.is_mock, "source": o.source, "created_by": o.created_by,
            "created_at": iso(o.created_at), "review_note": o.review_note or ""}
