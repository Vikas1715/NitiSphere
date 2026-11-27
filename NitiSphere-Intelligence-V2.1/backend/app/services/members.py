"""Helpers for project membership lookups and public user cards."""
from sqlalchemy.orm import Session

from app.models import Profile, Project, ProjectMember


def user_card(u: Profile | None) -> dict | None:
    if not u:
        return None
    ver = int(u.avatar_updated_at.timestamp()) if u.avatar_path and u.avatar_updated_at else None
    return {"id": u.id, "name": u.full_name or u.email.split("@")[0], "email": u.email, "avatar_version": ver,
            "oauth_avatar_url": None if ver else u.oauth_avatar_url, "designation": u.designation}


def project_members(db: Session, project: Project) -> list[Profile]:
    """Owner + explicit members (admins who are not members are deliberately excluded)."""
    users = [project.owner]
    users += [m.user for m in db.query(ProjectMember).filter_by(project_id=project.id).all() if m.user.is_active]
    return users


def member_ids(db: Session, project: Project) -> set[str]:
    return {u.id for u in project_members(db, project)}


def members_with_role(db: Session, project: Project, roles: set[str]) -> list[Profile]:
    out = [project.owner] if "owner" in roles else []
    out += [m.user for m in db.query(ProjectMember).filter_by(project_id=project.id).all() if m.role in roles and m.user.is_active]
    return out


def shares_project(db: Session, a: str, b: str) -> bool:
    if a == b:
        return True
    ids_a = {p for (p,) in db.query(Project.id).filter(Project.owner_id == a).all()} | {p for (p,) in db.query(ProjectMember.project_id).filter_by(user_id=a).all()}
    if not ids_a:
        return False
    return bool(db.query(Project.id).filter(Project.id.in_(ids_a), Project.owner_id == b).first() or
                db.query(ProjectMember.id).filter(ProjectMember.project_id.in_(ids_a), ProjectMember.user_id == b).first())
