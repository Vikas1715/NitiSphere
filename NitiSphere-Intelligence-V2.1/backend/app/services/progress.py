"""Single source of truth for stage status and project progress (backend-controlled).

Stage status codes: not_started | queued | running | completed | failed | needs_review | approved
 - queued/running  : latest run is waiting / executing (a previous output, if any, is preserved and still readable)
 - failed          : latest run failed (previous output, if any, is preserved: `has_output`)
 - completed       : an agent output was executed AND persisted, awaiting human review request
 - needs_review    : output is in review, was changes-requested, or was manually edited
 - approved        : a reviewer/owner approved the current output
Execution, content, review and approval progress are reported separately.
"""
from collections import defaultdict
from typing import Iterable

from sqlalchemy.orm import Session

from app.core.constants import STAGES
from app.models import AgentOutput, AgentRun

STATUS_LABELS = {"not_started": "Not Started", "queued": "Queued", "running": "Running", "completed": "Completed",
                 "failed": "Failed", "needs_review": "Needs Review", "approved": "Approved"}
PRODUCED = {"completed", "needs_review", "approved"}
PLACEHOLDER = "No content was generated for this section"


def _content_ok(content: dict) -> bool:
    secs = (content or {}).get("sections") or []
    return bool(secs) and not any(PLACEHOLDER in (s.get("content") or "") for s in secs)


def _stage_status(run: AgentRun | None, out: AgentOutput | None) -> str:
    if run is not None and run.status in ("queued", "pending"):
        return "queued"
    if run is not None and run.status == "running":
        return "running"
    if run is not None and run.status == "failed" and (out is None or _newer(run, out)):
        return "failed"
    if out is None:
        return "not_started"
    if out.review_status == "approved":
        return "approved"
    if out.review_status in ("in_review", "changes_requested"):
        return "needs_review"
    return "completed"


def _newer(run: AgentRun, out: AgentOutput) -> bool:
    a, b = run.created_at, out.created_at
    if a is None or b is None:
        return True
    return a.replace(tzinfo=None) >= b.replace(tzinfo=None)


def progress_for_projects(db: Session, project_ids: Iterable[str]) -> dict[str, dict]:
    ids = list(project_ids)
    if not ids:
        return {}
    outs = defaultdict(dict)
    for o in db.query(AgentOutput).filter(AgentOutput.project_id.in_(ids), AgentOutput.is_current.is_(True), AgentOutput.stage.in_(STAGES)).all():
        outs[o.project_id][o.stage] = o
    runs = defaultdict(dict)
    q = db.query(AgentRun).filter(AgentRun.project_id.in_(ids), AgentRun.stage.in_(STAGES), AgentRun.status != "skipped") \
        .order_by(AgentRun.created_at.desc())
    for r in q.all():
        runs[r.project_id].setdefault(r.stage, r)  # newest first
    result = {}
    for pid in ids:
        stages, ex, content, reviewed, approved = [], 0, 0, 0, 0
        for st in STAGES:
            run, out = runs[pid].get(st), outs[pid].get(st)
            status = _stage_status(run, out)
            produced = status in PRODUCED or (out is not None and status in ("running", "queued", "failed"))
            if out is not None and produced:
                ex += 1
                content += 1 if _content_ok(out.content) else 0
                reviewed += 1 if out.review_status in ("approved", "changes_requested") else 0
                approved += 1 if out.review_status == "approved" else 0
            stages.append({"stage": st, "status": status, "label": STATUS_LABELS[status], "has_output": out is not None,
                           "version": out.version if out else None, "review_status": out.review_status if out else None,
                           "is_mock": bool(out.is_mock) if out else False, "edited": bool(out and out.source == "human_edit"),
                           "last_message": run.message if run is not None and run.status == "failed" else "",
                           "run_status": run.status if run else None})
        pct = lambda n: round(100 * n / 6)
        result[pid] = {"stages": stages,
                       "summary": {"total": 6, "produced": ex, "execution_percent": pct(ex), "content_percent": pct(content),
                                   "review_percent": pct(reviewed), "approval_percent": pct(approved),
                                   "approved": approved, "running": sum(1 for s in stages if s["status"] in ("queued", "running")),
                                   "failed": sum(1 for s in stages if s["status"] == "failed"),
                                   "needs_review": sum(1 for s in stages if s["status"] == "needs_review"),
                                   "overall_percent": pct(ex)}}
    return result


def progress_for_project(db: Session, project_id: str) -> dict:
    return progress_for_projects(db, [project_id])[project_id]
