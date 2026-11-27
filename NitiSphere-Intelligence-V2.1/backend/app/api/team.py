"""Team collaboration: members, invitations, tasks, team directory."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.serializers import iso
from app.api.projects import plink
from app.core.config import get_settings
from app.core.constants import STAGES
from app.core.permissions import ProjectCtx, project_access
from app.core.ratelimit import rate_limit
from app.core.security import get_current_user
from app.database.session import get_db
from app.models import Profile, Project, ProjectInvitation, ProjectMember, Task
from app.schemas.api import InviteCreate, MemberAdd, MemberUpdate, TaskCreate, TaskUpdate
from app.services.activity import activity_for_project
from app.services.audit import audit
from app.services.email import brand_html, send_email
from app.services.members import member_ids, project_members, user_card
from app.services.notifications import notify

router = APIRouter(prefix="/api", tags=["team"])


def _utc(d):
    return d.replace(tzinfo=timezone.utc) if d is not None and d.tzinfo is None else d


# ---------------- members ----------------
@router.get("/projects/{project_id}/members")
def list_members(ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    p = ctx.project
    out = [{**user_card(p.owner), "user_id": p.owner.id, "full_name": p.owner.full_name, "organisation": p.owner.organisation, "role": "owner", "joined_at": iso(p.created_at)}]
    for m in db.query(ProjectMember).filter_by(project_id=p.id).order_by(ProjectMember.created_at).all():
        out.append({**user_card(m.user), "user_id": m.user.id, "full_name": m.user.full_name, "organisation": m.user.organisation, "role": m.role, "joined_at": iso(m.created_at)})
    return out


@router.get("/projects/{project_id}/mentionable")
def mentionable(q: str = "", ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    """Authorised project members only (owner + members); used by the @mention autocomplete."""
    ql = q.strip().lower()
    users = [u for u in project_members(db, ctx.project) if not ql or ql in (u.full_name or "").lower() or ql in u.email.lower()]
    return [user_card(u) | {"user_id": u.id} for u in users[:15]]


@router.post("/projects/{project_id}/members", status_code=201)
def add_member(body: MemberAdd, ctx: ProjectCtx = Depends(project_access("owner")), db: Session = Depends(get_db)):
    target = db.query(Profile).filter_by(email=body.email.lower()).first()
    if not target:
        raise HTTPException(404, "No registered user with that email. Use 'Invite by email' to invite them to sign up.")
    if target.id == ctx.project.owner_id:
        raise HTTPException(400, "That user already owns the project")
    if db.query(ProjectMember).filter_by(project_id=ctx.project.id, user_id=target.id).first():
        raise HTTPException(409, "User is already a member")
    db.add(ProjectMember(project_id=ctx.project.id, user_id=target.id, role=body.role, added_by=ctx.user.id)); db.commit()
    audit(db, ctx.user, "member.add", "project", ctx.project.id, ctx.project.id, {"email": target.email, "name": target.full_name or target.email, "role": body.role})
    notify(db, [target.id], "project_shared" if body.role == "viewer" else "added_to_project", actor=ctx.user, project=ctx.project,
           title=f"{ctx.user.full_name or ctx.user.email} added you to {ctx.project.title} as {body.role}",
           link=plink(ctx.project.id), entity_type="project", entity_id=ctx.project.id, dedupe=f"{ctx.project.id}:{target.id}:{body.role}")
    return {"user_id": target.id, "email": target.email, "role": body.role}


@router.patch("/projects/{project_id}/members/{user_id}")
def update_member(user_id: str, body: MemberUpdate, ctx: ProjectCtx = Depends(project_access("owner")), db: Session = Depends(get_db)):
    m = db.query(ProjectMember).filter_by(project_id=ctx.project.id, user_id=user_id).first()
    if not m:
        raise HTTPException(404, "Member not found")
    m.role = body.role; db.commit()
    audit(db, ctx.user, "member.role", "project", ctx.project.id, ctx.project.id, {"user": user_id, "name": m.user.full_name or m.user.email, "role": body.role})
    notify(db, [user_id], "team_activity", actor=ctx.user, project=ctx.project, title=f"Your role in {ctx.project.title} is now {body.role}",
           link=plink(ctx.project.id), entity_type="member", entity_id=user_id, dedupe=f"role:{ctx.project.id}:{user_id}:{body.role}:{datetime.now(timezone.utc):%Y%m%d%H%M}")
    return {"user_id": user_id, "role": m.role}


@router.delete("/projects/{project_id}/members/{user_id}")
def remove_member(user_id: str, ctx: ProjectCtx = Depends(project_access("owner")), db: Session = Depends(get_db)):
    m = db.query(ProjectMember).filter_by(project_id=ctx.project.id, user_id=user_id).first()
    if not m:
        raise HTTPException(404, "Member not found")
    name = m.user.full_name or m.user.email
    db.query(Task).filter(Task.project_id == ctx.project.id, Task.assignee_id == user_id, Task.status != "done").update({"assignee_id": None})
    db.delete(m); db.commit()
    audit(db, ctx.user, "member.remove", "project", ctx.project.id, ctx.project.id, {"user": user_id, "name": name})
    notify(db, [user_id], "team_activity", actor=ctx.user, title=f"You were removed from {ctx.project.title}", link="/projects",
           entity_type="member", entity_id=user_id, dedupe=f"removed:{ctx.project.id}:{user_id}:{datetime.now(timezone.utc):%Y%m%d%H%M}")
    return {"removed": True}


@router.get("/projects/{project_id}/members/{user_id}/activity")
def member_activity(user_id: str, ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    if user_id not in member_ids(db, ctx.project):
        raise HTTPException(404, "Member not found")
    return activity_for_project(db, ctx.project.id, "all", 30, None, user_id)


# ---------------- invitations ----------------
def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _refresh_status(db: Session, inv: ProjectInvitation) -> ProjectInvitation:
    if inv.status == "pending" and _utc(inv.expires_at) < datetime.now(timezone.utc):
        inv.status = "expired"; db.commit()
    return inv


def _inv_out(inv: ProjectInvitation, token: str | None = None) -> dict:
    d = {"id": inv.id, "project_id": inv.project_id, "email": inv.email, "role": inv.role, "status": inv.status,
         "email_status": inv.email_status, "email_error": inv.email_error, "expires_at": iso(inv.expires_at),
         "created_at": iso(inv.created_at), "invited_by": user_card(inv.inviter)}
    if token:
        d["accept_link"] = f"{get_settings().FRONTEND_BASE_URL.rstrip('/')}/invite/{token}"
    return d


def _send_invite(db: Session, inv: ProjectInvitation, token: str, project: Project, inviter: Profile):
    s = get_settings()
    link = f"{s.FRONTEND_BASE_URL.rstrip('/')}/invite/{token}"
    name = inviter.full_name or inviter.email
    text = (f"{name} invited you to collaborate on \"{project.title}\" in {s.APP_NAME} as {inv.role}.\n\nAccept or decline: {link}\n"
            f"This invitation expires on {inv.expires_at:%d %b %Y}.")
    html = brand_html("You have been invited", f"<p><b>{name}</b> invited you to collaborate on <b>{project.title}</b> as <b>{inv.role}</b>.</p>"
                      f"<p>The invitation expires on {inv.expires_at:%d %b %Y}.</p>", "View invitation", link)
    status, err = send_email(inv.email, f"{name} invited you to {project.title} on {s.APP_NAME}", text, html)
    inv.email_status, inv.email_error = status, err
    inv.last_sent_at = datetime.now(timezone.utc) if status == "sent" else inv.last_sent_at
    db.commit()


@router.post("/projects/{project_id}/invitations", status_code=201, dependencies=[Depends(rate_limit("invite", 30))])
def create_invitation(body: InviteCreate, ctx: ProjectCtx = Depends(project_access("owner")), db: Session = Depends(get_db)):
    email = body.email.lower()
    existing_user = db.query(Profile).filter_by(email=email).first()
    if existing_user and (existing_user.id == ctx.project.owner_id or existing_user.id in member_ids(db, ctx.project)):
        raise HTTPException(409, "That person is already on the project team")
    for inv in db.query(ProjectInvitation).filter_by(project_id=ctx.project.id, email=email, status="pending").all():
        if _refresh_status(db, inv).status == "pending":
            raise HTTPException(409, "A pending invitation already exists for this email. Resend or revoke it.")
    token = secrets.token_urlsafe(32)
    inv = ProjectInvitation(project_id=ctx.project.id, email=email, role=body.role, token_hash=_hash(token), invited_by=ctx.user.id,
                            expires_at=datetime.now(timezone.utc) + timedelta(days=get_settings().INVITE_TTL_DAYS))
    db.add(inv); db.commit()
    _send_invite(db, inv, token, ctx.project, ctx.user)
    audit(db, ctx.user, "invitation.create", "invitation", inv.id, ctx.project.id, {"email": email, "role": body.role, "email_status": inv.email_status})
    if existing_user:
        notify(db, [existing_user.id], "project_invitation", actor=ctx.user, project=ctx.project,
               title=f"{ctx.user.full_name or ctx.user.email} invited you to {ctx.project.title} as {body.role}",
               link=f"/invite/{token}", entity_type="invitation", entity_id=inv.id, dedupe=inv.id)
    out = _inv_out(inv, token if inv.email_status != "sent" else None)  # share the link manually only if email did not go out
    out["registered_user"] = bool(existing_user)
    return out


@router.get("/projects/{project_id}/invitations")
def list_invitations(ctx: ProjectCtx = Depends(project_access("owner")), db: Session = Depends(get_db)):
    rows = db.query(ProjectInvitation).filter_by(project_id=ctx.project.id).order_by(ProjectInvitation.created_at.desc()).all()
    return [_inv_out(_refresh_status(db, r)) for r in rows]


def _proj_inv(db, ctx, iid) -> ProjectInvitation:
    inv = db.get(ProjectInvitation, iid)
    if not inv or inv.project_id != ctx.project.id:
        raise HTTPException(404, "Invitation not found")
    return _refresh_status(db, inv)


@router.post("/projects/{project_id}/invitations/{iid}/resend")
def resend_invitation(iid: str, ctx: ProjectCtx = Depends(project_access("owner")), db: Session = Depends(get_db)):
    inv = _proj_inv(db, ctx, iid)
    if inv.status in ("accepted", "revoked", "declined"):
        raise HTTPException(409, f"This invitation is {inv.status}; create a new one instead")
    token = secrets.token_urlsafe(32)  # rotate token; old link stops working
    inv.token_hash, inv.status = _hash(token), "pending"
    inv.expires_at = datetime.now(timezone.utc) + timedelta(days=get_settings().INVITE_TTL_DAYS)
    db.commit()
    _send_invite(db, inv, token, ctx.project, ctx.user)
    audit(db, ctx.user, "invitation.resend", "invitation", inv.id, ctx.project.id, {"email": inv.email, "email_status": inv.email_status})
    return _inv_out(inv, token if inv.email_status != "sent" else None)


@router.delete("/projects/{project_id}/invitations/{iid}")
def revoke_invitation(iid: str, ctx: ProjectCtx = Depends(project_access("owner")), db: Session = Depends(get_db)):
    inv = _proj_inv(db, ctx, iid)
    if inv.status != "pending":
        raise HTTPException(409, f"Only pending invitations can be revoked (this one is {inv.status})")
    inv.status, inv.responded_at = "revoked", datetime.now(timezone.utc); db.commit()
    audit(db, ctx.user, "invitation.revoke", "invitation", inv.id, ctx.project.id, {"email": inv.email})
    return {"revoked": True}


def _by_token(db: Session, token: str) -> ProjectInvitation:
    inv = db.query(ProjectInvitation).filter_by(token_hash=_hash(token)).first()
    if not inv:
        raise HTTPException(404, "This invitation link is invalid or has been replaced")
    return _refresh_status(db, inv)


@router.get("/invitations/pending")
def my_pending_invitations(user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(ProjectInvitation).filter_by(email=user.email.lower(), status="pending").all()
    return [_inv_out(r) | {"project_title": r.project.title} for r in rows if _refresh_status(db, r).status == "pending"]


@router.get("/invitations/{token}")
def invitation_details(token: str, user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    inv = _by_token(db, token)
    return {"id": inv.id, "project_title": inv.project.title, "role": inv.role, "status": inv.status,
            "invited_by": user_card(inv.inviter), "expires_at": iso(inv.expires_at),
            "email_matches": inv.email == user.email.lower(),
            "invited_email_hint": inv.email[0] + "***@" + inv.email.split("@")[1]}


@router.post("/invitations/{token}/accept")
def accept_invitation(token: str, user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    inv = _by_token(db, token)
    if inv.email != user.email.lower():
        raise HTTPException(403, "This invitation was sent to a different email address. Log in with that account to accept it.")
    if inv.status != "pending":
        raise HTTPException(409, f"This invitation is {inv.status}")
    p = inv.project
    if p.owner_id != user.id and not db.query(ProjectMember).filter_by(project_id=p.id, user_id=user.id).first():
        db.add(ProjectMember(project_id=p.id, user_id=user.id, role=inv.role, added_by=inv.invited_by))
    inv.status, inv.accepted_by, inv.responded_at = "accepted", user.id, datetime.now(timezone.utc)
    db.commit()
    audit(db, user, "invitation.accept", "invitation", inv.id, p.id, {"role": inv.role})
    notify(db, [inv.invited_by], "team_activity", actor=user, project=p, title=f"{user.full_name or user.email} accepted your invitation to {p.title}",
           link=plink(p.id, "team"), entity_type="invitation", entity_id=inv.id, dedupe=f"accepted:{inv.id}")
    return {"project_id": p.id, "role": inv.role}


@router.post("/invitations/{token}/decline")
def decline_invitation(token: str, user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    inv = _by_token(db, token)
    if inv.email != user.email.lower():
        raise HTTPException(403, "This invitation was sent to a different email address")
    if inv.status != "pending":
        raise HTTPException(409, f"This invitation is {inv.status}")
    inv.status, inv.responded_at = "declined", datetime.now(timezone.utc); db.commit()
    audit(db, user, "invitation.decline", "invitation", inv.id, inv.project_id)
    notify(db, [inv.invited_by], "team_activity", actor=user, project=inv.project, title=f"{user.full_name or user.email} declined your invitation to {inv.project.title}",
           link=plink(inv.project_id, "team"), entity_type="invitation", entity_id=inv.id, dedupe=f"declined:{inv.id}")
    return {"declined": True}


# ---------------- tasks ----------------
def _task_out(t: Task, project_title: str | None = None) -> dict:
    return {"id": t.id, "project_id": t.project_id, "project_title": project_title, "title": t.title, "description": t.description,
            "stage": t.stage, "status": t.status, "assignee": user_card(t.assignee), "created_by": user_card(t.creator),
            "due_date": iso(t.due_date), "created_at": iso(t.created_at), "completed_at": iso(t.completed_at),
            "overdue": bool(t.due_date and t.status != "done" and _utc(t.due_date) < datetime.now(timezone.utc))}


def _parse_due(v: str | None):
    if not v:
        return None
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(422, "due_date must be an ISO date (YYYY-MM-DD)")


@router.get("/projects/{project_id}/tasks")
def list_tasks(status: str | None = None, ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    q = db.query(Task).filter_by(project_id=ctx.project.id)
    if status:
        q = q.filter_by(status=status)
    return [_task_out(t, ctx.project.title) for t in q.order_by(Task.status == "done", Task.due_date.is_(None), Task.due_date, Task.created_at).all()]


@router.post("/projects/{project_id}/tasks", status_code=201)
def create_task(body: TaskCreate, ctx: ProjectCtx = Depends(project_access("editor")), db: Session = Depends(get_db)):
    if body.assignee_id and body.assignee_id not in member_ids(db, ctx.project):
        raise HTTPException(422, "Tasks can only be assigned to project team members")
    t = Task(project_id=ctx.project.id, title=body.title, description=body.description, stage=body.stage, assignee_id=body.assignee_id,
             created_by=ctx.user.id, due_date=_parse_due(body.due_date))
    db.add(t); db.commit()
    assignee = db.get(Profile, body.assignee_id) if body.assignee_id else None
    audit(db, ctx.user, "task.create", "task", t.id, ctx.project.id, {"title": t.title, "assignee": (assignee.full_name or assignee.email) if assignee else ""})
    if assignee:
        notify(db, [assignee.id], "task_assigned", actor=ctx.user, project=ctx.project, title=f"New task: {t.title}",
               body=f"Assigned by {ctx.user.full_name or ctx.user.email} in {ctx.project.title}" + (f". Due {t.due_date:%d %b %Y}" if t.due_date else ""),
               link=plink(ctx.project.id, "tasks"), entity_type="task", entity_id=t.id, dedupe=f"{t.id}:{assignee.id}")
    return _task_out(t, ctx.project.title)


@router.patch("/projects/{project_id}/tasks/{task_id}")
def update_task(task_id: str, body: TaskUpdate, ctx: ProjectCtx = Depends(project_access("viewer")), db: Session = Depends(get_db)):
    t = db.get(Task, task_id)
    if not t or t.project_id != ctx.project.id:
        raise HTTPException(404, "Task not found")
    is_assignee = t.assignee_id == ctx.user.id
    full = ctx.can("editor")
    data = body.model_dump(exclude_unset=True)
    if not full and not (is_assignee and set(data) <= {"status"}):
        raise HTTPException(403, "You can only change the status of tasks assigned to you")
    old_assignee = t.assignee_id
    if body.title is not None: t.title = body.title
    if body.description is not None: t.description = body.description
    if body.assignee_id:
        if body.assignee_id not in member_ids(db, ctx.project):
            raise HTTPException(422, "Tasks can only be assigned to project team members")
        t.assignee_id = body.assignee_id
    if body.clear_assignee: t.assignee_id = None
    if body.due_date: t.due_date = _parse_due(body.due_date)
    if body.clear_due: t.due_date = None
    if body.status:
        t.status = body.status
        t.completed_at = datetime.now(timezone.utc) if body.status == "done" else None
    db.commit()
    audit(db, ctx.user, "task.update", "task", t.id, ctx.project.id, {"title": t.title, "status": t.status})
    if t.assignee_id and t.assignee_id != old_assignee:
        notify(db, [t.assignee_id], "task_assigned", actor=ctx.user, project=ctx.project, title=f"New task: {t.title}",
               link=plink(ctx.project.id, "tasks"), entity_type="task", entity_id=t.id, dedupe=f"{t.id}:{t.assignee_id}")
    return _task_out(t, ctx.project.title)


@router.delete("/projects/{project_id}/tasks/{task_id}")
def delete_task(task_id: str, ctx: ProjectCtx = Depends(project_access("editor")), db: Session = Depends(get_db)):
    t = db.get(Task, task_id)
    if not t or t.project_id != ctx.project.id:
        raise HTTPException(404, "Task not found")
    if t.created_by != ctx.user.id and not ctx.can("owner"):
        raise HTTPException(403, "Only the creator or project owner can delete a task")
    title = t.title; db.delete(t); db.commit()
    audit(db, ctx.user, "task.delete", "task", task_id, ctx.project.id, {"title": title})
    return {"deleted": True}


@router.get("/tasks")
def my_tasks(include_done: bool = False, user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Task).filter(Task.assignee_id == user.id)
    if not include_done:
        q = q.filter(Task.status != "done")
    rows = q.order_by(Task.due_date.is_(None), Task.due_date).limit(100).all()
    titles = {p.id: p.title for p in db.query(Project).filter(Project.id.in_({t.project_id for t in rows} or {""})).all()}
    return [_task_out(t, titles.get(t.project_id)) for t in rows]


# ---------------- team directory ----------------
@router.get("/team")
def team_directory(user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    """People who share at least one project with you, with the projects you share."""
    from app.api.projects import visible_projects
    projects = visible_projects(db, user).filter(Project.lifecycle != "archived").all()
    people: dict[str, dict] = {}
    if not projects:
        return []
    ids = [p.id for p in projects]
    by_id = {p.id: p for p in projects}
    members = db.query(ProjectMember, Profile).join(Profile, Profile.id == ProjectMember.user_id).filter(ProjectMember.project_id.in_(ids), Profile.is_active.is_(True)).all()
    owners = {u.id: u for u in db.query(Profile).filter(Profile.id.in_({p.owner_id for p in projects}), Profile.is_active.is_(True)).all()}
    rows = [(p, owners[p.owner_id], "owner") for p in projects if p.owner_id in owners] + [(by_id[m.project_id], u, m.role) for m, u in members]
    for p, u, role in rows:
        if u.id == user.id:
            continue
        e = people.setdefault(u.id, {**user_card(u), "user_id": u.id, "organisation": u.organisation, "projects": []})
        e["projects"].append({"id": p.id, "title": p.title, "role": role})
    return sorted(people.values(), key=lambda x: x["name"].lower())
