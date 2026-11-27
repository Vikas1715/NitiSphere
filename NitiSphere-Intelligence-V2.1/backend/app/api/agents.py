from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agents.registry import AGENTS
from app.api.serializers import output_out, run_out
from app.core.constants import ORCHESTRATOR_STAGE, STAGE_LABELS, STAGES, scrub_obj
from app.core.permissions import ProjectCtx, project_access
from app.core.ratelimit import rate_limit
from app.database.session import get_db
from app.models import AgentOutput, AgentRun, Document, EvidenceItem
from app.api.projects import plink
from app.jobs.queue import enqueue
from app.orchestrator.graph import create_runs, save_output
from app.services.members import members_with_role
from app.services.notifications import notify
from app.services.progress import progress_for_projects
from app.schemas.api import OutputEdit, RequestReviewBody, ReviewActionBody, RunRequest
from app.services.audit import audit

router = APIRouter(prefix="/api/projects/{project_id}", tags=["agents"])


@router.get("/agents")
def agent_catalogue(ctx: ProjectCtx = Depends(project_access("viewer"))):
    return [{"stage": a.stage, "name": a.name, "purpose": a.purpose, "responsibilities": a.responsibilities,
             "sections": [{"key": s.key, "title": s.title} for s in a.sections]} for a in AGENTS.values()]


def _active_group(db: Session, project_id: str) -> bool:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=30)
    for r in db.query(AgentRun).filter(AgentRun.project_id == project_id, AgentRun.status.in_(["queued", "pending", "running"])).all():
        created = r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=timezone.utc)
        if created > cutoff:
            return True
    return False


@router.post("/runs", status_code=202, dependencies=[Depends(rate_limit("runs", 10))])
def start_run(body: RunRequest, ctx: ProjectCtx = Depends(project_access("editor")),
              db: Session = Depends(get_db)):
    if _active_group(db, ctx.project.id):
        raise HTTPException(409, "An assessment run is already in progress for this project")
    n_ev = db.query(EvidenceItem).filter(EvidenceItem.project_id == ctx.project.id, EvidenceItem.kind.in_(["fact", "finding", "statistic"])).count()
    stages = body.stages or list(STAGES)
    group = create_runs(db, ctx.project, stages, body.instructions, ctx.user)
    audit(db, ctx.user, "agents.run", "project", ctx.project.id, ctx.project.id,
          {"stages": stages, "overwrite_approved": body.overwrite_approved, "evidence_items": n_ev})
    enqueue(db, "run_stages", {"project_id": ctx.project.id, "group_id": group, "user_id": ctx.user.id, "stages": stages,
                               "instructions": body.instructions, "overwrite": body.overwrite_approved},
            project_id=ctx.project.id, dedupe_key=f"run:{group}", created_by=ctx.user.id)
    return {"group_id": group, "stages": stages, "warning": None if n_ev else
            "No analysed evidence exists yet: outputs will rely on AI analysis and methodology only and will flag information gaps."}


@router.get("/runs")
def list_runs(ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    last = db.query(AgentRun).filter_by(project_id=ctx.project.id).order_by(AgentRun.created_at.desc()).limit(60).all()
    latest = {}
    for r in last:
        latest.setdefault(r.stage, r)
    active = _active_group(db, ctx.project.id)
    return {"active": active, "latest": {k: run_out(v) for k, v in latest.items()}, "recent": [run_out(r) for r in last[:30]]}


@router.get("/outputs")
def current_outputs(ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    rows = db.query(AgentOutput).filter_by(project_id=ctx.project.id, is_current=True).all()
    return {o.stage: output_out(o) for o in rows}


@router.get("/outputs/{stage}/versions")
def output_versions(stage: str, ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    rows = db.query(AgentOutput).filter_by(project_id=ctx.project.id, stage=stage).order_by(AgentOutput.version.desc()).all()
    return [output_out(o) for o in rows]


def _current(db, ctx, stage) -> AgentOutput:
    if stage not in STAGES + [ORCHESTRATOR_STAGE]:
        raise HTTPException(404, "Unknown stage")
    o = db.query(AgentOutput).filter_by(project_id=ctx.project.id, stage=stage, is_current=True).first()
    if not o:
        raise HTTPException(404, "No output exists for this stage yet")
    return o


@router.put("/outputs/{stage}")
def edit_output(stage: str, body: OutputEdit, ctx: ProjectCtx = Depends(project_access("editor")), db: Session = Depends(get_db)):
    """Human edits create a NEW version (draft); previous versions, including approved ones, are preserved."""
    cur = _current(db, ctx, stage)
    if body.base_version is not None and body.base_version != cur.version:
        raise HTTPException(409, f"This stage was updated to version {cur.version} by someone else while you were editing. Reload to see their changes; your text is not lost until you leave the page.")
    new = save_output(db, ctx.project.id, stage, scrub_obj(body.content), None, ctx.user.id, cur.is_mock, source="human_edit")
    audit(db, ctx.user, "output.edit", "output", new.id, ctx.project.id, {"stage": stage, "version": new.version})
    return output_out(new)


@router.patch("/outputs/{stage}/review-status")
def output_review_status(stage: str, body: ReviewActionBody, ctx: ProjectCtx = Depends(project_access("reviewer")),
                         db: Session = Depends(get_db)):
    cur = _current(db, ctx, stage)
    if body.status == "changes_requested" and not body.note.strip():
        raise HTTPException(422, "Please explain what needs to change")
    if body.status in ("approved", "changes_requested") and not (ctx.can("owner") or ctx.role == "reviewer"):
        raise HTTPException(403, "Only reviewers, owners or admins can approve or request changes")
    cur.review_status, cur.review_note = body.status, body.note
    cur.reviewed_by, cur.reviewed_at = ctx.user.id, datetime.now(timezone.utc)
    db.commit()
    label = STAGE_LABELS[stage] if stage in STAGE_LABELS else stage.title()
    audit(db, ctx.user, "output.review_status", "output", cur.id, ctx.project.id, {"stage": stage, "status": body.status, "note": body.note[:200]})
    who = ctx.user.full_name or ctx.user.email
    if body.status in ("approved", "changes_requested") and cur.created_by:
        notify(db, [cur.created_by], "output_approved" if body.status == "approved" else "changes_requested", actor=ctx.user, project=ctx.project,
               title=f"{who} {'approved' if body.status == 'approved' else 'requested changes to'} the {label} stage in {ctx.project.title}",
               body=body.note[:300], link=plink(ctx.project.id, "stages", stage=stage), entity_type="output", entity_id=cur.id, dedupe=f"{cur.id}:{body.status}:{cur.reviewed_at:%H%M%S}")
    return output_out(cur)


@router.post("/outputs/{stage}/request-review")
def request_review(stage: str, body: RequestReviewBody, ctx: ProjectCtx = Depends(project_access("editor")), db: Session = Depends(get_db)):
    cur = _current(db, ctx, stage)
    reviewers = {u.id: u for u in members_with_role(db, ctx.project, {"reviewer", "owner", "editor"})}
    targets = [r for r in body.reviewer_ids if r in reviewers] or [u.id for u in members_with_role(db, ctx.project, {"reviewer"})]
    if body.reviewer_ids and len(targets) != len(set(body.reviewer_ids)):
        raise HTTPException(422, "Reviewers must be members of this project")
    if not targets:
        raise HTTPException(422, "No reviewer on this project. Add a reviewer in the Team tab first.")
    cur.review_status = "in_review"; db.commit()
    label = STAGE_LABELS.get(stage, stage.title())
    audit(db, ctx.user, "output.review_requested", "output", cur.id, ctx.project.id, {"stage": stage, "count": len(targets)})
    n = notify(db, targets, "review_requested", actor=ctx.user, project=ctx.project,
               title=f"{ctx.user.full_name or ctx.user.email} asked you to review the {label} stage in {ctx.project.title}",
               body=body.message[:300], link=plink(ctx.project.id, "stages", stage=stage), entity_type="output", entity_id=cur.id,
               dedupe=f"{cur.id}:review:{datetime.now(timezone.utc):%Y%m%d%H%M%S}")
    return {"requested": n, "output": output_out(cur)}


@router.get("/progress")
def progress(ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    return progress_for_projects(db, [ctx.project.id])[ctx.project.id]
