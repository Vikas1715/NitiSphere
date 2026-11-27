"""Current-user profile, avatar, notifications, preferences, global search."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.projects import plink, visible_projects
from app.api.serializers import iso, profile_out
from app.core.ratelimit import rate_limit
from app.core.security import get_current_user, require_admin
from app.database.session import get_db
from app.models import Comment, Document, Notification, NotificationPreference, Profile, Project, Task
from app.schemas.api import AnnouncementBody, PrefsUpdate, ProfileUpdate2
from app.services.audit import audit
from app.services.avatars import process_avatar
from app.services.members import shares_project, user_card
from app.services.notifications import CATALOG, CATEGORIES, DEFAULT_EMAIL, DEFAULT_IN_APP, GROUPS, get_prefs, notify
from app.services.storage import get_storage

router = APIRouter(prefix="/api", tags=["me"])


# ---------------- profile ----------------
@router.get("/me")
def me(user: Profile = Depends(get_current_user)):
    return profile_out(user)


@router.patch("/me")
def update_me(body: ProfileUpdate2, user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    if not body.full_name.strip():
        raise HTTPException(422, "Name cannot be empty")
    user.full_name, user.designation, user.organisation, user.phone = body.full_name, body.designation, body.organisation, body.phone
    user.timezone_offset_minutes = body.timezone_offset_minutes
    db.commit()
    audit(db, user, "profile.update", "profile", user.id)
    return profile_out(user)


# ---------------- avatar ----------------
@router.post("/me/avatar", dependencies=[Depends(rate_limit("avatar", 20))])
async def upload_avatar(file: UploadFile = File(...), user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    data = process_avatar(await file.read(3 * 1024 * 1024 + 1))
    path = f"avatars/{user.id}.png"
    get_storage().put(path, data, "image/png")
    user.avatar_path, user.avatar_updated_at = path, datetime.now(timezone.utc)
    db.commit()
    audit(db, user, "profile.avatar", "profile", user.id)
    return profile_out(user)


@router.delete("/me/avatar")
def remove_avatar(user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.avatar_path:
        try:
            get_storage().delete(user.avatar_path)
        except Exception:
            pass
    user.avatar_path, user.avatar_updated_at = None, None
    db.commit()
    audit(db, user, "profile.avatar_remove", "profile", user.id)
    return profile_out(user)


@router.get("/users/{user_id}/avatar")
def get_avatar(user_id: str, user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    """Authenticated: only yourself, people who share a project with you, or admins."""
    target = db.get(Profile, user_id)
    if not target or not target.avatar_path or not (user.role == "admin" or shares_project(db, user.id, user_id)):
        raise HTTPException(404, "No picture")
    try:
        data = get_storage().get(target.avatar_path)
    except Exception:
        raise HTTPException(404, "No picture")
    return Response(data, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


# ---------------- notifications ----------------
def _n_out(n: Notification, actor: Profile | None) -> dict:
    return {"id": n.id, "type": n.type, "category": n.category, "title": n.title, "body": n.body, "link": n.link,
            "project_id": n.project_id, "is_read": n.is_read, "created_at": iso(n.created_at), "actor": user_card(actor),
            "email_status": n.email_status}


@router.get("/notifications")
def list_notifications(category: str = Query("all"), unread_only: bool = False, limit: int = Query(30, le=100), offset: int = 0,
                       user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Notification).filter_by(user_id=user.id)
    if category != "all":
        if category not in CATEGORIES:
            raise HTTPException(422, "Unknown category")
        q = q.filter_by(category=category)
    if unread_only:
        q = q.filter_by(is_read=False)
    total = q.count()
    rows = q.order_by(Notification.created_at.desc()).offset(offset).limit(limit).all()
    actors = {p.id: p for p in db.query(Profile).filter(Profile.id.in_({n.actor_id for n in rows if n.actor_id} or {""})).all()}
    return {"items": [_n_out(n, actors.get(n.actor_id)) for n in rows], "total": total,
            "unread": db.query(Notification).filter_by(user_id=user.id, is_read=False).count()}


@router.get("/notifications/unread-count")
def unread_count(user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"unread": db.query(Notification).filter_by(user_id=user.id, is_read=False).count()}


@router.post("/notifications/read-all")
def read_all(user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.query(Notification).filter_by(user_id=user.id, is_read=False).update({"is_read": True, "read_at": datetime.now(timezone.utc)})
    db.commit()
    return {"updated": n}


def _own(db, user, nid) -> Notification:
    n = db.get(Notification, nid)
    if not n or n.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    return n


@router.post("/notifications/{nid}/read")
def mark_read(nid: str, read: bool = True, user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    n = _own(db, user, nid)
    n.is_read, n.read_at = read, (datetime.now(timezone.utc) if read else None)
    db.commit()
    return {"id": n.id, "is_read": n.is_read}


@router.delete("/notifications/{nid}")
def delete_notification(nid: str, user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_own(db, user, nid)); db.commit()
    return {"deleted": True}


@router.get("/notification-preferences")
def get_preferences(user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.services.email import email_configured
    return {**get_prefs(db, user.id), "groups": GROUPS, "email_configured": email_configured(),
            "defaults": {"in_app": DEFAULT_IN_APP, "email": DEFAULT_EMAIL}}


@router.put("/notification-preferences")
def put_preferences(body: PrefsUpdate, user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    bad = (set(body.in_app) | set(body.email)) - set(GROUPS)
    if bad:
        raise HTTPException(422, f"Unknown notification group: {sorted(bad)[0]}")
    rec = db.get(NotificationPreference, user.id) or NotificationPreference(user_id=user.id)
    rec.in_app, rec.email = {**DEFAULT_IN_APP, **body.in_app}, {**DEFAULT_EMAIL, **body.email}
    rec.email_frequency, rec.quiet_start_hour, rec.quiet_end_hour = body.email_frequency, body.quiet_start_hour, body.quiet_end_hour
    db.add(rec); db.commit()
    return get_preferences(user, db)


@router.post("/notification-preferences/reset")
def reset_preferences(user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    rec = db.get(NotificationPreference, user.id)
    if rec:
        db.delete(rec); db.commit()
    return get_preferences(user, db)


@router.post("/admin/announcements", status_code=201)
def announce(body: AnnouncementBody, admin: Profile = Depends(require_admin), db: Session = Depends(get_db)):
    ids = [u.id for u in db.query(Profile).filter_by(is_active=True).all()]
    key = f"announce:{int(datetime.now(timezone.utc).timestamp())}"
    n = notify(db, ids, "system_announcement", actor=admin, title=body.title, body=body.body, link="/notifications",
               entity_type="announcement", entity_id=key, dedupe=key, skip_self=False)
    audit(db, admin, "admin.announcement", "announcement", key, None, {"title": body.title, "recipients": n})
    return {"recipients": n}


# ---------------- global search (only data you can access) ----------------
@router.get("/search")
def search(q: str = Query(min_length=2, max_length=100), user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    like = f"%{q.strip().replace('%', '').replace('_', '')}%"
    projects = visible_projects(db, user).filter(Project.lifecycle != "archived").all()
    ids = [p.id for p in projects]
    titles = {p.id: p.title for p in projects}
    out = [{"type": "project", "id": p.id, "title": p.title, "subtitle": p.sector or "", "link": plink(p.id)}
           for p in projects if q.lower() in (p.title or "").lower() or q.lower() in (p.sector or "").lower()][:8]
    if ids:
        for d in db.query(Document).filter(Document.project_id.in_(ids), Document.filename.ilike(like)).limit(8).all():
            out.append({"type": "document", "id": d.id, "title": d.filename, "subtitle": titles[d.project_id], "link": plink(d.project_id, "documents")})
        for c in db.query(Comment).filter(Comment.project_id.in_(ids), Comment.body.ilike(like)).limit(8).all():
            out.append({"type": "comment", "id": c.id, "title": c.body[:90], "subtitle": titles[c.project_id], "link": plink(c.project_id, "comments", comment=c.id)})
        for t in db.query(Task).filter(Task.project_id.in_(ids), Task.title.ilike(like)).limit(8).all():
            out.append({"type": "task", "id": t.id, "title": t.title, "subtitle": titles[t.project_id], "link": plink(t.project_id, "tasks")})
    for u in db.query(Profile).filter(Profile.is_active.is_(True), or_(Profile.full_name.ilike(like), Profile.email.ilike(like))).limit(30).all():
        if u.id != user.id and shares_project(db, user.id, u.id):
            out.append({"type": "person", "id": u.id, "title": u.full_name or u.email, "subtitle": u.email, "link": "/team"})
    return out[:40]
