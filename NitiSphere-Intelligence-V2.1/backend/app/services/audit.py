from sqlalchemy.orm import Session

from app.models import AuditLog, Profile


def audit(db: Session, user: Profile | None, action: str, entity_type: str = "", entity_id: str = "",
          project_id: str | None = None, detail: dict | None = None, commit: bool = True) -> None:
    """Record an audit entry. Never put document contents or secrets in `detail`."""
    db.add(AuditLog(user_id=user.id if user else None, user_email=user.email if user else "",
                    action=action, entity_type=entity_type, entity_id=str(entity_id),
                    project_id=project_id, detail=detail or {}))
    if commit:
        db.commit()
