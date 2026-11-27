"""Backend-enforced project permissions. Every project endpoint depends on these."""
from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.constants import ROLE_RANK
from app.core.security import get_current_user
from app.database.session import get_db
from app.models import Profile, Project, ProjectMember


def effective_role(db: Session, project: Project, user: Profile) -> str | None:
    if user.role == "admin":
        return "admin"
    if project.owner_id == user.id:
        return "owner"
    m = db.query(ProjectMember).filter_by(project_id=project.id, user_id=user.id).first()
    return m.role if m else None


class ProjectCtx:
    def __init__(self, project: Project, user: Profile, role: str):
        self.project, self.user, self.role = project, user, role

    def can(self, minimum: str) -> bool:
        return ROLE_RANK[self.role] >= ROLE_RANK[minimum]


def project_access(minimum: str):
    def dep(project_id: str, db: Session = Depends(get_db), user: Profile = Depends(get_current_user)) -> ProjectCtx:
        project = db.get(Project, project_id)
        # Return 404 (not 403) for non-members so project existence is not leaked.
        if not project:
            raise HTTPException(404, "Project not found")
        role = effective_role(db, project, user)
        if role is None:
            raise HTTPException(404, "Project not found")
        if ROLE_RANK[role] < ROLE_RANK[minimum]:
            raise HTTPException(403, f"This action requires the '{minimum}' role or higher (you are '{role}')")
        return ProjectCtx(project, user, role)
    return dep
