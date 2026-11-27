from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.serializers import iso, my_roles, project_out, projects_out
from app.core.constants import STAGE_LABELS, STAGES
from app.core.permissions import ProjectCtx, effective_role, project_access
from app.core.ratelimit import rate_limit
from app.core.security import get_current_user
from app.database.session import get_db
from app.models import AgentOutput, Comment, Document, Profile, Project, ProjectMember, Task
from app.schemas.api import LifecycleBody, ProjectCreate, ProjectUpdate, ReviewStatusBody
from app.services.activity import activity_for_project
from app.services.audit import audit
from app.services.members import member_ids, members_with_role
from app.services.notifications import notify
from app.services.progress import progress_for_project, progress_for_projects
from app.services.storage import get_storage

router = APIRouter(prefix="/api", tags=["projects"])


def visible_projects(db: Session, user: Profile, scope: str = "mine"):
    q = db.query(Project)
    if user.role == "admin" and scope == "all":
        return q
    member_ids_q = db.query(ProjectMember.project_id).filter(ProjectMember.user_id == user.id)
    return q.filter(or_(Project.owner_id == user.id, Project.id.in_(member_ids_q)))


def plink(pid: str, tab: str = "overview", **q) -> str:
    return f"/projects/{pid}?tab={tab}" + "".join(f"&{k}={v}" for k, v in q.items())


@router.post("/projects", status_code=201, dependencies=[Depends(rate_limit("project_create", 30))])
def create_project(body: ProjectCreate, db: Session = Depends(get_db), user: Profile = Depends(get_current_user)):
    p = Project(owner_id=user.id, lifecycle="draft", **body.model_dump())
    db.add(p); db.commit()
    audit(db, user, "project.create", "project", p.id, p.id, {"title": p.title})
    return project_out(db, p, "owner", detail=True)


@router.get("/projects")
def list_projects(scope: str = Query("mine", pattern="^(mine|all)$"), status: str | None = None, q: str | None = None,
                  include_archived: bool = False, db: Session = Depends(get_db), user: Profile = Depends(get_current_user)):
    query = visible_projects(db, user, scope)
    if status:
        query = query.filter(Project.lifecycle == status)
    elif not include_archived:
        query = query.filter(Project.lifecycle != "archived")
    if q:
        query = query.filter(Project.title.ilike(f"%{q}%"))
    rows = query.order_by(Project.updated_at.desc()).limit(500).all()
    return projects_out(db, rows, my_roles(db, user, rows))


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: Profile = Depends(get_current_user)):
    rows = visible_projects(db, user).filter(Project.lifecycle != "archived").order_by(Project.updated_at.desc()).all()
    roles = my_roles(db, user, rows)
    items = projects_out(db, rows, roles)
    review_queue = []
    for it in items:
        if roles.get(it["id"]) in ("owner", "reviewer", "admin"):
            for s in it["stages"]:
                if s["status"] == "needs_review":
                    review_queue.append({"project_id": it["id"], "project_title": it["title"], "stage": s["stage"], "label": STAGE_LABELS[s["stage"]]})
    ids = [p.id for p in rows]
    tasks = db.query(Task).filter(Task.assignee_id == user.id, Task.status != "done").order_by(Task.due_date.is_(None), Task.due_date).limit(8).all()
    stage_dist = {st: {"not_started": 0, "queued": 0, "running": 0, "completed": 0, "failed": 0, "needs_review": 0, "approved": 0} for st in STAGES}
    for it in items:
        for s in it["stages"]:
            stage_dist[s["stage"]][s["status"]] += 1
    team_activity = []
    if ids:
        from app.models import AuditLog
        from app.services.activity import describe
        from app.services.members import user_card
        logs = db.query(AuditLog).filter(AuditLog.project_id.in_(ids)).order_by(AuditLog.created_at.desc()).limit(12).all()
        users = {u.id: u for u in db.query(Profile).filter(Profile.id.in_({l.user_id for l in logs if l.user_id} or {""})).all()}
        titles = {p.id: p.title for p in rows}
        for l in logs:
            d = describe(l); d["actor"] = user_card(users.get(l.user_id)) or {"id": None, "name": "System", "avatar_version": None}
            d["project_id"], d["project_title"] = l.project_id, titles.get(l.project_id, "")
            team_activity.append(d)
    return {"total": len(items), "active": sum(1 for i in items if i["lifecycle"] in ("active", "changes_requested", "in_review")),
            "awaiting_review": sum(1 for i in items if i["lifecycle"] == "in_review" or i["progress"]["needs_review"] > 0),
            "completed": sum(1 for i in items if i["lifecycle"] in ("completed", "approved")),
            "draft": sum(1 for i in items if i["lifecycle"] == "draft"),
            "recent": items[:6], "review_queue": review_queue[:10], "stage_distribution": stage_dist if items else None,
            "tasks": [{"id": t.id, "title": t.title, "project_id": t.project_id, "due_date": iso(t.due_date), "status": t.status} for t in tasks],
            "team_activity": team_activity}


@router.get("/projects/{project_id}")
def get_project(ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    return project_out(db, ctx.project, ctx.role, detail=True)


@router.patch("/projects/{project_id}")
def update_project(body: ProjectUpdate, ctx: ProjectCtx = Depends(project_access("editor")), db: Session = Depends(get_db)):
    data = body.model_dump(exclude_unset=True)
    expected = data.pop("row_version", None)
    if expected is not None and expected != ctx.project.row_version:
        raise HTTPException(409, "This project was changed by someone else. Reload to see the latest version before saving.")
    if ctx.project.lifecycle == "archived":
        raise HTTPException(409, "Archived projects are read-only. Restore the project first.")
    for k, v in data.items():
        setattr(ctx.project, k, v)
    ctx.project.row_version += 1
    db.commit()
    audit(db, ctx.user, "project.update", "project", ctx.project.id, ctx.project.id, {"fields": list(data)})
    hour = datetime.now(timezone.utc).strftime("%Y%m%d%H")
    notify(db, [i for i in member_ids(db, ctx.project)], "project_updated", actor=ctx.user, project=ctx.project,
           title=f"{ctx.user.full_name or ctx.user.email} updated {ctx.project.title}", link=plink(ctx.project.id),
           entity_type="project", entity_id=ctx.project.id, dedupe=f"{ctx.project.id}:{hour}")
    return project_out(db, ctx.project, ctx.role, detail=True)


TRANSITIONS_BY_ROLE = {
    "editor": {"draft", "active", "in_review"},
    "reviewer": {"in_review", "changes_requested", "approved", "active"},
}


def set_lifecycle(db: Session, ctx: ProjectCtx, to: str, note: str = "") -> None:
    p = ctx.project
    if ctx.role not in ("owner", "admin"):
        allowed = TRANSITIONS_BY_ROLE.get(ctx.role, set())
        if to not in allowed:
            raise HTTPException(403, f"Your role ({ctx.role}) cannot set the project status to '{to}'")
    if p.lifecycle == "archived" and to != "active" :
        raise HTTPException(409, "Archived projects can only be restored to Active")
    if to in ("approved", "completed"):
        pr = progress_for_project(db, p.id)["summary"]
        if pr["approved"] < 6:
            raise HTTPException(409, f"All six stages must be approved first ({pr['approved']}/6 approved).")
    if to == "completed" and p.lifecycle != "approved" and ctx.role not in ("owner", "admin"):
        raise HTTPException(409, "Only an approved project can be completed")
    prev, p.lifecycle = p.lifecycle, to
    p.row_version += 1
    db.commit()
    audit(db, ctx.user, "project.lifecycle", "project", p.id, p.id, {"from": prev, "to": to, "note": note[:200]})
    if to in ("approved", "changes_requested", "completed", "archived", "in_review"):
        recipients = member_ids(db, p)
        if to == "in_review":
            recipients = {u.id for u in members_with_role(db, p, {"owner", "reviewer"})}
        notify(db, recipients, {"changes_requested": "changes_requested", "approved": "output_approved", "in_review": "review_requested"}.get(to, "team_activity"),
               actor=ctx.user, project=p, title=f"{p.title} is now {to.replace('_', ' ')}", body=note[:300], link=plink(p.id),
               entity_type="project", entity_id=p.id, dedupe=f"lifecycle:{p.id}:{to}:{p.row_version}")


@router.patch("/projects/{project_id}/lifecycle")
def change_lifecycle(body: LifecycleBody, ctx: ProjectCtx = Depends(project_access("editor")), db: Session = Depends(get_db)):
    set_lifecycle(db, ctx, body.status)
    return project_out(db, ctx.project, ctx.role)


@router.patch("/projects/{project_id}/review-status")
def set_review_status(body: ReviewStatusBody, ctx: ProjectCtx = Depends(project_access("reviewer")), db: Session = Depends(get_db)):
    """Legacy-compatible endpoint: maps the V1 project review status onto the V2 lifecycle."""
    to = {"draft": "active", "in_review": "in_review", "approved": "approved"}[body.status]
    if body.status == "approved" and not ctx.can("owner") and ctx.role != "reviewer":
        raise HTTPException(403, "Only reviewers, owners or admins can approve")
    set_lifecycle(db, ctx, to)
    audit(db, ctx.user, "project.review_status", "project", ctx.project.id, ctx.project.id, {"status": body.status})
    return project_out(db, ctx.project, ctx.role)


@router.delete("/projects/{project_id}")
def delete_project(confirm_title: str = Query(...), ctx: ProjectCtx = Depends(project_access("owner")), db: Session = Depends(get_db)):
    """Permanent deletion of the project, its documents (including stored files), evidence, outputs, reports and comments."""
    p = ctx.project
    if confirm_title.strip() != p.title:
        raise HTTPException(400, "Confirmation title does not match the project title")
    storage = get_storage()
    for d in db.query(Document).filter_by(project_id=p.id).all():
        storage.delete(d.storage_path)
    pid, title = p.id, p.title
    db.query(Comment).filter_by(project_id=pid).delete()
    db.delete(p); db.commit()
    audit(db, ctx.user, "project.delete", "project", pid, None, {"title": title})
    return {"deleted": True}


@router.get("/projects/{project_id}/activity")
def project_activity(category: str = Query("all", pattern="^(all|project|documents|ai|comments|team|reviews)$"), limit: int = Query(50, le=200),
                     before: str | None = None, actor_id: str | None = None,
                     ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    return activity_for_project(db, ctx.project.id, category, limit, before, actor_id)


@router.get("/projects/{project_id}/history")
def project_history(ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    """V1-compatible alias; returns human-readable entries."""
    return activity_for_project(db, ctx.project.id, "all", 200)
