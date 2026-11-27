import re

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api.projects import visible_projects
from app.api.serializers import iso
from app.core.constants import scrub_obj
from app.core.permissions import ProjectCtx, project_access
from app.core.ratelimit import rate_limit
from app.core.security import get_current_user
from app.database.session import get_db
from app.models import Profile, Project, ReportVersion
from app.reports.builder import build_report
from app.reports.render import render_docx, render_pdf
from app.api.projects import plink
from app.schemas.api import ReportCreate, ReportEdit, ReportReviewBody
from app.services.members import members_with_role
from app.services.notifications import notify
from app.services.audit import audit
from app.services.storage import get_storage

router = APIRouter(prefix="/api", tags=["reports"])


def report_out(r: ReportVersion, full: bool = False, project_title: str | None = None) -> dict:
    d = {"id": r.id, "project_id": r.project_id, "project_title": project_title, "version": r.version, "title": r.title,
         "note": r.note, "is_mock": r.is_mock, "review_status": r.review_status, "created_at": iso(r.created_at)}
    if full:
        d["content"] = r.content
    return d


@router.post("/projects/{project_id}/reports", status_code=201, dependencies=[Depends(rate_limit("report", 20))])
def generate_report(body: ReportCreate, ctx: ProjectCtx = Depends(project_access("editor")), db: Session = Depends(get_db)):
    content = build_report(db, ctx.project)
    last = db.query(ReportVersion).filter_by(project_id=ctx.project.id).order_by(ReportVersion.version.desc()).first()
    r = ReportVersion(project_id=ctx.project.id, version=(last.version + 1) if last else 1, title=content["title"],
                      content=content, note=body.note or "Generated from current stage outputs", is_mock=content["is_mock"],
                      created_by=ctx.user.id)
    db.add(r); db.commit()
    audit(db, ctx.user, "report.generate", "report", r.id, ctx.project.id, {"version": r.version})
    return report_out(r, True)


@router.get("/projects/{project_id}/reports")
def list_reports(ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    rows = db.query(ReportVersion).filter_by(project_id=ctx.project.id).order_by(ReportVersion.version.desc()).all()
    return [report_out(r, False, ctx.project.title) for r in rows]


def _report(db, ctx, rid) -> ReportVersion:
    r = db.get(ReportVersion, rid)
    if not r or r.project_id != ctx.project.id:
        raise HTTPException(404, "Report not found")
    return r


@router.get("/projects/{project_id}/reports/{report_id}")
def get_report(report_id: str, ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    return report_out(_report(db, ctx, report_id), True, ctx.project.title)


@router.put("/projects/{project_id}/reports/{report_id}")
def edit_report(report_id: str, body: ReportEdit, ctx: ProjectCtx = Depends(project_access("editor")), db: Session = Depends(get_db)):
    """Editing saves a new report version; the original is preserved."""
    base = _report(db, ctx, report_id)
    last = db.query(ReportVersion).filter_by(project_id=ctx.project.id).order_by(ReportVersion.version.desc()).first()
    if body.base_version is not None and body.base_version != last.version:
        raise HTTPException(409, f"A newer report version (v{last.version}) exists. Open it to continue editing; nothing was overwritten.")
    content = dict(base.content)
    secs = []
    for s in body.sections:
        if not isinstance(s.get("id"), str) or not isinstance(s.get("title"), str):
            raise HTTPException(422, "Each section needs string 'id' and 'title'")
        secs.append({"id": s["id"], "title": s["title"], "body": str(s.get("body", "")), "tables": s.get("tables", [])})
    content["sections"] = secs
    if body.title:
        content["title"] = body.title
    content = scrub_obj(content)
    new = ReportVersion(project_id=ctx.project.id, version=last.version + 1, title=content["title"], content=content,
                        note=body.note or f"Edited from version {base.version}", is_mock=base.is_mock, created_by=ctx.user.id)
    db.add(new); db.commit()
    audit(db, ctx.user, "report.edit", "report", new.id, ctx.project.id, {"version": new.version})
    return report_out(new, True)


@router.patch("/projects/{project_id}/reports/{report_id}/review-status")
def report_review_status(report_id: str, body: ReportReviewBody, ctx: ProjectCtx = Depends(project_access("editor")), db: Session = Depends(get_db)):
    r = _report(db, ctx, report_id)
    if body.status in ("approved", "changes_requested") and not (ctx.can("owner") or ctx.role == "reviewer"):
        raise HTTPException(403, "Only reviewers, owners or admins can approve or request changes")
    r.review_status = body.status; db.commit()
    audit(db, ctx.user, "report.review_status", "report", r.id, ctx.project.id, {"status": body.status, "version": r.version})
    who = ctx.user.full_name or ctx.user.email
    if body.status == "in_review":
        notify(db, [u.id for u in members_with_role(db, ctx.project, {"reviewer"})], "review_requested", actor=ctx.user, project=ctx.project,
               title=f"{who} asked for a review of report v{r.version} in {ctx.project.title}", link=plink(ctx.project.id, "reports"),
               entity_type="report", entity_id=r.id, dedupe=f"{r.id}:in_review")
    elif body.status in ("approved", "changes_requested") and r.created_by:
        notify(db, [r.created_by], "output_approved" if body.status == "approved" else "changes_requested", actor=ctx.user, project=ctx.project,
               title=f"{who} {'approved' if body.status == 'approved' else 'requested changes to'} report v{r.version} in {ctx.project.title}",
               link=plink(ctx.project.id, "reports"), entity_type="report", entity_id=r.id, dedupe=f"{r.id}:{body.status}")
    return report_out(r)


@router.get("/projects/{project_id}/reports/{report_id}/download")
def download_report(report_id: str, format: str = Query("pdf", pattern="^(pdf|docx)$"),
                    ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    r = _report(db, ctx, report_id)
    try:
        data = render_pdf(r.content) if format == "pdf" else render_docx(r.content)
    except Exception:
        raise HTTPException(500, "The report could not be rendered. Please try again or export as the other format.")
    fname = re.sub(r"[^A-Za-z0-9_-]+", "_", ctx.project.title)[:60] + f"_v{r.version}.{format}"
    try:  # keep a private copy of exported files in storage (best effort)
        get_storage().put(f"projects/{ctx.project.id}/reports/{fname}", data)
    except Exception:
        pass
    audit(db, ctx.user, "report.download", "report", r.id, ctx.project.id, {"format": format})
    mt = "application/pdf" if format == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return Response(data, media_type=mt, headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.get("/reports")
def all_reports(db: Session = Depends(get_db), user: Profile = Depends(get_current_user)):
    ids = [p.id for p in visible_projects(db, user).all()]
    titles = {p.id: p.title for p in db.query(Project).filter(Project.id.in_(ids)).all()} if ids else {}
    rows = db.query(ReportVersion).filter(ReportVersion.project_id.in_(ids)).order_by(ReportVersion.created_at.desc()).limit(200).all() if ids else []
    return [report_out(r, False, titles.get(r.project_id)) for r in rows]
