"""Threaded comments with structured @mentions."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.projects import plink
from app.api.serializers import iso
from app.core.constants import STAGES, STAGE_LABELS
from app.core.permissions import ProjectCtx, project_access
from app.core.ratelimit import rate_limit
from app.database.session import get_db
from app.models import Comment, CommentMention, Profile
from app.schemas.api import CommentCreate2, CommentEdit, MentionRef
from app.services.audit import audit
from app.services.members import member_ids, user_card
from app.services.notifications import notify

router = APIRouter(prefix="/api/projects/{project_id}", tags=["comments"])


def comment_out(c: Comment) -> dict:
    return {"id": c.id, "target_type": c.target_type, "target_id": c.target_id, "parent_id": c.parent_id, "body": c.body,
            "resolved": c.resolved, "created_at": iso(c.created_at), "edited_at": iso(c.edited_at), "author_id": c.author_id,
            "author_name": c.author.full_name or c.author.email, "author": user_card(c.author),
            "mentions": [{"user_id": m.user_id, "display": m.display} for m in c.mentions]}


def _where(c: Comment) -> str:
    return {"stage": f"the {STAGE_LABELS.get(c.target_id, '')} stage", "report": "a report section", "evidence": "an evidence item"}.get(c.target_type, "the project")


def _link(c: Comment) -> str:
    base = {"stage": ("stages", {"stage": c.target_id}), "report": ("reports", {}), "evidence": ("evidence", {})}.get(c.target_type, ("comments", {}))
    return plink(c.project_id, base[0], comment=c.id, **base[1])


def _valid_mentions(db: Session, ctx: ProjectCtx, body: str, refs: list[MentionRef]) -> dict[str, str]:
    """Structured mentions only. Every mentioned user must be an authorised member AND the '@name' must appear in the text."""
    allowed = member_ids(db, ctx.project)
    out: dict[str, str] = {}
    low = body.lower()
    for r in refs:
        if r.user_id not in allowed:
            raise HTTPException(422, "You can only mention people who have access to this project")
        u = db.get(Profile, r.user_id)
        display = r.display or (u.full_name or u.email)
        if f"@{display}".lower() in low:
            out[r.user_id] = display
    return out


def _notify_mentions(db: Session, ctx: ProjectCtx, c: Comment, user_ids: list[str]):
    notify(db, user_ids, "mention", actor=ctx.user, project=ctx.project,
           title=f"{ctx.user.full_name or ctx.user.email} mentioned you in {_where(c)} of {ctx.project.title}",
           body=c.body[:200], link=_link(c), entity_type="comment", entity_id=c.id, dedupe=c.id)


@router.get("/comments")
def list_comments(target_type: str | None = None, target_id: str | None = None, ctx: ProjectCtx = Depends(project_access("viewer")),
                  db: Session = Depends(get_db)):
    q = db.query(Comment).filter_by(project_id=ctx.project.id)
    if target_type:
        q = q.filter_by(target_type=target_type)
    if target_id is not None:
        q = q.filter_by(target_id=target_id)
    return [comment_out(c) for c in q.order_by(Comment.created_at).all()]


@router.post("/comments", status_code=201, dependencies=[Depends(rate_limit("comment", 60))])
def add_comment(body: CommentCreate2, ctx: ProjectCtx = Depends(project_access("reviewer")), db: Session = Depends(get_db)):
    if body.target_type == "stage" and body.target_id not in STAGES:
        raise HTTPException(422, "target_id must be a valid stage for stage comments")
    parent = None
    if body.parent_id:
        parent = db.get(Comment, body.parent_id)
        if not parent or parent.project_id != ctx.project.id:
            raise HTTPException(404, "Parent comment not found")
    mentions = _valid_mentions(db, ctx, body.body, body.mentions)
    c = Comment(project_id=ctx.project.id, author_id=ctx.user.id, body=body.body, target_type=body.target_type,
                target_id=body.target_id, parent_id=body.parent_id)
    db.add(c); db.flush()
    for uid, disp in mentions.items():
        db.add(CommentMention(comment_id=c.id, user_id=uid, display=disp))
    db.commit(); db.refresh(c)
    audit(db, ctx.user, "comment.add", "comment", c.id, ctx.project.id, {"where": _where(c).replace("the project", "the project"), "reply": bool(parent), "mentions": len(mentions)})
    _notify_mentions(db, ctx, c, list(mentions))
    if parent and parent.author_id not in mentions:
        notify(db, [parent.author_id], "comment_reply", actor=ctx.user, project=ctx.project,
               title=f"{ctx.user.full_name or ctx.user.email} replied to your comment in {ctx.project.title}", body=c.body[:200],
               link=_link(c), entity_type="comment", entity_id=c.id, dedupe=c.id)
    return comment_out(c)


@router.patch("/comments/{comment_id}")
def edit_comment(comment_id: str, body: CommentEdit, ctx: ProjectCtx = Depends(project_access("reviewer")), db: Session = Depends(get_db)):
    from datetime import datetime, timezone
    c = db.get(Comment, comment_id)
    if not c or c.project_id != ctx.project.id:
        raise HTTPException(404, "Comment not found")
    if c.author_id != ctx.user.id:
        raise HTTPException(403, "You can only edit your own comments")
    mentions = _valid_mentions(db, ctx, body.body, body.mentions)
    old = {m.user_id for m in c.mentions}
    c.body, c.edited_at = body.body, datetime.now(timezone.utc)
    for m in list(c.mentions):
        if m.user_id not in mentions:
            db.delete(m)
    for uid, disp in mentions.items():
        if uid not in old:
            db.add(CommentMention(comment_id=c.id, user_id=uid, display=disp))
    db.commit(); db.refresh(c)
    audit(db, ctx.user, "comment.edit", "comment", c.id, ctx.project.id)
    _notify_mentions(db, ctx, c, [u for u in mentions if u not in old])  # only newly mentioned people
    return comment_out(c)


@router.patch("/comments/{comment_id}/resolve")
def resolve_comment(comment_id: str, resolved: bool = True, ctx: ProjectCtx = Depends(project_access("reviewer")), db: Session = Depends(get_db)):
    c = db.get(Comment, comment_id)
    if not c or c.project_id != ctx.project.id:
        raise HTTPException(404, "Comment not found")
    c.resolved = resolved; db.commit()
    return comment_out(c)


@router.delete("/comments/{comment_id}")
def delete_comment(comment_id: str, ctx: ProjectCtx = Depends(project_access("reviewer")), db: Session = Depends(get_db)):
    c = db.get(Comment, comment_id)
    if not c or c.project_id != ctx.project.id:
        raise HTTPException(404, "Comment not found")
    if c.author_id != ctx.user.id and not ctx.can("owner"):
        raise HTTPException(403, "Only the author, project owner or an admin can delete a comment")
    db.delete(c); db.commit()
    audit(db, ctx.user, "comment.delete", "comment", comment_id, ctx.project.id)
    return {"deleted": True}
