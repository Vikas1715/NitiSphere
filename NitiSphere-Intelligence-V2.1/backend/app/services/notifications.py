"""Persistent notifications with per-user preferences and honest email delivery."""
from datetime import datetime, timedelta, timezone
from typing import Iterable

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Notification, NotificationPreference, Profile, Project
from app.services.email import brand_html, email_configured, send_email

# notification type -> (preference group, category)
CATALOG = {
    "mention": ("mentions", "mentions"),
    "comment_reply": ("comment_replies", "comments"),
    "project_invitation": ("project_invitations", "team"),
    "added_to_project": ("team_membership", "team"),
    "project_shared": ("team_membership", "team"),
    "team_activity": ("team_membership", "team"),
    "task_assigned": ("task_assignments", "tasks"),
    "analysis_completed": ("ai_completed", "ai"),
    "analysis_failed": ("ai_failed", "ai"),
    "document_processed": ("document_updates", "documents"),
    "document_failed": ("document_updates", "documents"),
    "review_requested": ("review_requests", "reviews"),
    "changes_requested": ("review_requests", "reviews"),
    "output_approved": ("approvals", "reviews"),
    "project_updated": ("project_updates", "project"),
    "system_announcement": ("system_announcements", "system"),
}
GROUPS = {
    "mentions": "@Mentions", "comment_replies": "Comment replies", "project_invitations": "Project invitations",
    "team_membership": "Team membership updates", "task_assignments": "Task assignments", "ai_completed": "AI run completion",
    "ai_failed": "AI run failure", "document_updates": "Document processing updates", "review_requests": "Review requests",
    "approvals": "Approvals", "project_updates": "Important project updates", "system_announcements": "System announcements",
}
DEFAULT_IN_APP = {g: True for g in GROUPS} | {"project_updates": False}
DEFAULT_EMAIL = {g: False for g in GROUPS} | {"mentions": True, "project_invitations": True, "task_assignments": True,
                                              "review_requests": True, "approvals": True, "ai_failed": True}
CATEGORIES = ["mentions", "comments", "team", "tasks", "ai", "documents", "reviews", "project", "system"]


def get_prefs(db: Session, user_id: str) -> dict:
    p = db.get(NotificationPreference, user_id)
    return {"in_app": {**DEFAULT_IN_APP, **(p.in_app if p else {})}, "email": {**DEFAULT_EMAIL, **(p.email if p else {})},
            "email_frequency": p.email_frequency if p else "immediate",
            "quiet_start_hour": p.quiet_start_hour if p else None, "quiet_end_hour": p.quiet_end_hour if p else None}


def _quiet_now(prefs: dict, offset_min: int) -> bool:
    a, b = prefs["quiet_start_hour"], prefs["quiet_end_hour"]
    if a is None or b is None or a == b:
        return False
    h = (datetime.now(timezone.utc) + timedelta(minutes=offset_min)).hour
    return (a <= h < b) if a < b else (h >= a or h < b)


def notify(db: Session, user_ids: Iterable[str], type: str, *, actor: Profile | None = None, project: Project | None = None,
           title: str, body: str = "", link: str = "", entity_type: str = "", entity_id: str = "",
           dedupe: str | None = None, skip_self: bool = True, commit: bool = True) -> int:
    """Create notifications for each eligible user (respecting in-app preferences). Returns number created.
    Duplicate (user, dedupe key) pairs are ignored; the actor is not notified about their own action."""
    group, category = CATALOG[type]
    created = 0
    for uid in dict.fromkeys(user_ids):  # unique, ordered
        if skip_self and actor and uid == actor.id:
            continue
        user = db.get(Profile, uid)
        if not user or not user.is_active:
            continue
        prefs = get_prefs(db, uid)
        if not prefs["in_app"].get(group, True):
            continue
        key = f"{type}:{dedupe or entity_id or title}"
        if db.query(Notification.id).filter_by(user_id=uid, dedupe_key=key).first():
            continue
        wants_email = prefs["email"].get(group, False) and prefs["email_frequency"] != "off"
        n = Notification(user_id=uid, type=type, category=category, actor_id=actor.id if actor else None,
                         project_id=project.id if project else None, title=title[:300], body=body[:2000], link=link,
                         entity_type=entity_type, entity_id=str(entity_id), dedupe_key=key,
                         email_status="pending" if wants_email else "none")
        db.add(n)
        try:
            db.flush()
            created += 1
        except IntegrityError:
            db.rollback()
    if commit:
        db.commit()
    return created


# ---------------- email delivery (called by the worker) ----------------
def _email_body(n: Notification) -> tuple[str, str]:
    s = get_settings()
    url = f"{s.FRONTEND_BASE_URL.rstrip('/')}{n.link}" if n.link else s.FRONTEND_BASE_URL
    text = f"{n.title}\n\n{n.body}\n\nOpen: {url}\n\nChange email preferences: {s.FRONTEND_BASE_URL.rstrip('/')}/settings?tab=notifications"
    return text, brand_html(n.title, f"<p>{n.body}</p>", "Open in " + s.APP_NAME, url)


def deliver_pending_emails(db: Session, limit: int = 50) -> dict:
    """Send immediate emails (outside quiet hours) and daily digests. Honest statuses only."""
    counts = {"sent": 0, "failed": 0, "not_configured": 0, "deferred": 0}
    pending = db.query(Notification).filter_by(email_status="pending").order_by(Notification.created_at).limit(500).all()
    by_user: dict[str, list[Notification]] = {}
    for n in pending:
        by_user.setdefault(n.user_id, []).append(n)
    now = datetime.now(timezone.utc)
    sent_total = 0
    for uid, items in by_user.items():
        user = db.get(Profile, uid)
        prefs = get_prefs(db, uid)
        if not email_configured():
            for n in items:
                n.email_status, n.email_error = "not_configured", "SMTP is not configured; in-app notification only"
                counts["not_configured"] += 1
            continue
        if prefs["email_frequency"] == "off" or not user:
            for n in items:
                n.email_status = "suppressed"
            continue
        if prefs["email_frequency"] == "daily":
            rec = db.get(NotificationPreference, uid)
            last = rec.last_digest_at if rec else None
            local_hour = (now + timedelta(minutes=user.timezone_offset_minutes)).hour
            due = (not last or (now - last.replace(tzinfo=timezone.utc)) > timedelta(hours=23)) and local_hour >= 8
            if not due:
                counts["deferred"] += len(items); continue
            body = "\n".join(f"- {n.title}" for n in items)
            st, err = send_email(user.email, f"{get_settings().APP_NAME}: your daily digest ({len(items)})", body + "\n\nOpen the app to see details.",
                                 brand_html("Your daily digest", "<ul>" + "".join(f"<li>{n.title}</li>" for n in items) + "</ul>", "Open " + get_settings().APP_NAME, get_settings().FRONTEND_BASE_URL))
            for n in items:
                n.email_status, n.email_error = st, err
                n.emailed_at = now if st == "sent" else None
            counts[st if st in counts else "failed"] += len(items)
            if st == "sent":
                rec = rec or NotificationPreference(user_id=uid)
                rec.last_digest_at = now; db.add(rec)
            continue
        if _quiet_now(prefs, user.timezone_offset_minutes):
            counts["deferred"] += len(items); continue
        for n in items:
            if sent_total >= limit:
                break
            text, html = _email_body(n)
            st, err = send_email(user.email, f"{get_settings().APP_NAME}: {n.title}"[:200], text, html)
            n.email_status, n.email_error = st, err
            n.emailed_at = now if st == "sent" else None
            counts[st if st in counts else "failed"] += 1; sent_total += 1
    db.commit()
    return counts
