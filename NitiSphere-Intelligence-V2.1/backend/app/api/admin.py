from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai_providers.manager import REGISTRY, manager
from app.api.serializers import iso, profile_out
from app.core.security import require_admin
from app.database.session import get_db
from app.models import AuditLog, Profile, Project, ProviderConfig, UsageRecord
from app.schemas.api import ProviderUpdate, UserAdminUpdate
from app.services.audit import audit

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/users")
def users(db: Session = Depends(get_db), admin: Profile = Depends(require_admin)):
    counts = dict(db.query(Project.owner_id, func.count(Project.id)).group_by(Project.owner_id).all())
    return [{**profile_out(u), "projects_owned": counts.get(u.id, 0)} for u in db.query(Profile).order_by(Profile.created_at).all()]


@router.patch("/users/{user_id}")
def update_user(user_id: str, body: UserAdminUpdate, db: Session = Depends(get_db), admin: Profile = Depends(require_admin)):
    u = db.get(Profile, user_id)
    if not u:
        raise HTTPException(404, "User not found")
    if u.id == admin.id and (body.role == "user" or body.is_active is False):
        raise HTTPException(400, "You cannot demote or deactivate your own account")
    if body.role is not None:
        u.role = body.role
    if body.is_active is not None:
        u.is_active = body.is_active
    db.commit()
    audit(db, admin, "admin.user_update", "profile", u.id, None, body.model_dump(exclude_none=True))
    return profile_out(u)


@router.get("/providers")
def providers(admin: Profile = Depends(require_admin)):
    return manager.status()


@router.put("/providers/{name}")
def update_provider(name: str, body: ProviderUpdate, db: Session = Depends(get_db), admin: Profile = Depends(require_admin)):
    if name not in ("gemini", "openrouter"):
        raise HTTPException(404, "Unknown provider")
    cfg = db.get(ProviderConfig, name) or ProviderConfig(name=name)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(cfg, k, v)
    db.add(cfg); db.commit()
    audit(db, admin, "admin.provider_update", "provider", name, None, body.model_dump(exclude_none=True))
    return {"ok": True}


@router.get("/usage")
def usage(db: Session = Depends(get_db), admin: Profile = Depends(require_admin)):
    since = datetime.now(timezone.utc) - timedelta(days=7)
    rows = db.query(UsageRecord).filter(UsageRecord.created_at >= since).all()
    by = {}
    for r in rows:
        d = by.setdefault(r.provider, {"provider": r.provider, "requests": 0, "failures": 0, "prompt_tokens": 0, "completion_tokens": 0})
        d["requests"] += 1; d["failures"] += 0 if r.success else 1
        d["prompt_tokens"] += r.prompt_tokens or 0; d["completion_tokens"] += r.completion_tokens or 0
    errors = db.query(UsageRecord).filter(UsageRecord.success.is_(False)).order_by(UsageRecord.created_at.desc()).limit(25).all()
    return {"window_days": 7, "by_provider": list(by.values()),
            "recent_errors": [{"provider": e.provider, "model": e.model, "task": e.task, "error": e.error, "at": iso(e.created_at)} for e in errors],
            "totals": {"users": db.query(Profile).count(), "projects": db.query(Project).count()}}


@router.get("/audit")
def audit_log(limit: int = 200, db: Session = Depends(get_db), admin: Profile = Depends(require_admin)):
    rows = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 500)).all()
    return [{"id": r.id, "user_email": r.user_email, "action": r.action, "entity_type": r.entity_type, "entity_id": r.entity_id,
             "project_id": r.project_id, "detail": r.detail, "created_at": iso(r.created_at)} for r in rows]
