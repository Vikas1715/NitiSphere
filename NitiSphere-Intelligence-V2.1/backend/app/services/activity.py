"""Human-readable activity timeline. The raw audit trail (structured action codes) is never altered."""
from sqlalchemy.orm import Session

from app.core.constants import STAGE_LABELS
from app.models import AuditLog, Profile
from app.services.members import user_card

CATEGORIES = {"all": None, "project": "project", "documents": "document", "ai": "ai", "comments": "comment",
              "team": "team", "reviews": "review"}


def _stage(d: dict) -> str:
    return STAGE_LABELS.get(d.get("stage", ""), "")


def _stages(d: dict) -> str:
    st = d.get("stages") or []
    return "all six stages" if len(st) >= 6 else ", ".join(STAGE_LABELS.get(s, s) for s in st) or "the assessment"


# action code -> (category, text builder, link tab)
def _status_phrase(d):
    return {"approved": "Approved", "changes_requested": "Requested changes to", "in_review": "Sent for review:", "draft": "Moved to draft:"}.get(d.get("status"), "Updated the review status of")


ACTIONS = {
    "project.create": ("project", lambda d: "Created the project", "overview"),
    "project.update": ("project", lambda d: "Updated the project details" + (f" ({', '.join(d['fields'])})" if d.get("fields") else ""), "overview"),
    "project.review_status": ("review", lambda d: f"Changed the project review status to {str(d.get('status', '')).replace('_', ' ')}", "overview"),
    "project.lifecycle": ("project", lambda d: f"Changed the project status to {str(d.get('to', '')).replace('_', ' ').title()}", "overview"),
    "project.delete": ("project", lambda d: "Deleted the project", "overview"),
    "document.upload": ("document", lambda d: ("Uploaded a document" if d.get("count", 1) == 1 else f"Uploaded {d.get('count')} documents") + (f": {d['filename']}" if d.get("filename") else ""), "documents"),
    "document.delete": ("document", lambda d: f"Deleted the document {d.get('filename', '')}".strip(), "documents"),
    "document.download": ("document", lambda d: "Downloaded a document", "documents"),
    "document.retry": ("document", lambda d: f"Retried text extraction for {d.get('filename', 'a document')}", "documents"),
    "analysis.start": ("ai", lambda d: "Started document analysis", "documents"),
    "external_research.run": ("ai", lambda d: "Ran external research", "evidence"),
    "agents.run": ("ai", lambda d: f"Started AI assessment for {_stages(d)}", "stages"),
    "agents.completed": ("ai", lambda d: f"AI assessment finished for {_stages(d)}", "stages"),
    "agents.failed": ("ai", lambda d: f"AI assessment failed for {_stages(d)}", "stages"),
    "output.edit": ("project", lambda d: f"Updated the {_stage(d)} analysis (version {d.get('version', '')})".replace(" (version )", ""), "stages"),
    "output.review_status": ("review", lambda d: f"{_status_phrase(d)} the {_stage(d)} stage" if d.get("status") != "draft" else f"Moved the {_stage(d)} stage back to draft", "stages"),
    "output.review_requested": ("review", lambda d: f"Requested a review of the {_stage(d)} stage", "stages"),
    "member.add": ("team", lambda d: f"Added {d.get('name') or d.get('email', 'a team member')} to the team as {d.get('role', 'member')}", "team"),
    "member.role": ("team", lambda d: f"Changed {d.get('name') or 'a team member'}'s role to {d.get('role', '')}", "team"),
    "member.remove": ("team", lambda d: f"Removed {d.get('name') or 'a team member'} from the team", "team"),
    "invitation.create": ("team", lambda d: f"Invited {d.get('email', 'someone')} to join as {d.get('role', 'member')}", "team"),
    "invitation.resend": ("team", lambda d: f"Resent the invitation to {d.get('email', 'someone')}", "team"),
    "invitation.revoke": ("team", lambda d: f"Revoked the invitation for {d.get('email', 'someone')}", "team"),
    "invitation.accept": ("team", lambda d: "Accepted the invitation and joined the team", "team"),
    "invitation.decline": ("team", lambda d: "Declined the invitation", "team"),
    "comment.add": ("comment", lambda d: ("Replied to a comment" if d.get("reply") else "Added a comment") + (f" on {d['where']}" if d.get("where") else ""), "comments"),
    "comment.edit": ("comment", lambda d: "Edited a comment", "comments"),
    "comment.delete": ("comment", lambda d: "Deleted a comment", "comments"),
    "task.create": ("team", lambda d: f"Created the task \"{d.get('title', '')}\"" + (f" for {d['assignee']}" if d.get("assignee") else ""), "tasks"),
    "task.update": ("team", lambda d: f"Updated the task \"{d.get('title', '')}\"" + (f" ({d['status'].replace('_', ' ')})" if d.get("status") else ""), "tasks"),
    "task.delete": ("team", lambda d: f"Deleted the task \"{d.get('title', '')}\"", "tasks"),
    "report.generate": ("project", lambda d: f"Generated report version {d.get('version', '')}".strip(), "reports"),
    "report.edit": ("project", lambda d: f"Edited the report (saved as version {d.get('version', '')})", "reports"),
    "report.download": ("project", lambda d: f"Downloaded the report as {str(d.get('format', '')).upper()}", "reports"),
    "report.review_status": ("review", lambda d: f"Marked a report version as {str(d.get('status', '')).replace('_', ' ')}", "reports"),
}


def _iso(d):
    from datetime import timezone
    if not d:
        return None
    return (d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d).isoformat()


def describe(row: AuditLog) -> dict:
    d = row.detail or {}
    cat, fn, tab = ACTIONS.get(row.action, ("project", lambda d: row.action.replace(".", " ").replace("_", " ").capitalize(), "overview"))
    link = {"tab": tab}
    if d.get("stage"):
        link["stage"] = d["stage"]
    return {"id": row.id, "category": cat, "text": fn(d), "created_at": _iso(row.created_at),
            "link": link, "action_code": row.action}


def activity_for_project(db: Session, project_id: str, category: str = "all", limit: int = 100, before: str | None = None,
                         actor_id: str | None = None) -> list[dict]:
    q = db.query(AuditLog).filter(AuditLog.project_id == project_id)
    if actor_id:
        q = q.filter(AuditLog.user_id == actor_id)
    rows = q.order_by(AuditLog.created_at.desc()).limit(1000).all()
    users = {u.id: u for u in db.query(Profile).filter(Profile.id.in_({r.user_id for r in rows if r.user_id})).all()} if rows else {}
    out = []
    want = CATEGORIES.get(category)
    for r in rows:
        item = describe(r)
        if want and item["category"] != want:
            continue
        if before and item["created_at"] and item["created_at"] >= before:
            continue
        item["actor"] = user_card(users.get(r.user_id)) or {"id": None, "name": "System", "avatar_version": None}
        out.append(item)
        if len(out) >= limit:
            break
    return out
