"""Job handlers. Imported for their registration side effects."""
from datetime import datetime, timezone

from app.core.constants import ORCHESTRATOR_STAGE
from app.database.session import SessionLocal
from app.jobs.queue import handler
from app.models import AgentRun, Document, Profile, Project
from app.services.audit import audit
from app.services.notifications import notify


def _proj_link(pid: str, tab: str = "overview", **q) -> str:
    extra = "".join(f"&{k}={v}" for k, v in q.items())
    return f"/projects/{pid}?tab={tab}{extra}"


@handler("extract_document")
def extract_document(payload, job):
    from app.document_processing.pipeline import process_document
    process_document(payload["document_id"])
    with SessionLocal() as db:
        d = db.get(Document, payload["document_id"])
        if not d:
            return {}
        project = db.get(Project, d.project_id)
        uploader = db.get(Profile, d.uploaded_by) if d.uploaded_by else None
        if uploader:
            if d.status == "failed":
                notify(db, [uploader.id], "document_failed", project=project, title=f"Could not read {d.filename}",
                       body=d.status_message, link=_proj_link(d.project_id, "documents"), entity_type="document",
                       entity_id=d.id, dedupe=f"{d.id}:{job.id}", skip_self=False)
            else:
                notify(db, [uploader.id], "document_processed", project=project, title=f"{d.filename} is ready for analysis",
                       link=_proj_link(d.project_id, "documents"), entity_type="document", entity_id=d.id,
                       dedupe=f"{d.id}:{job.id}", skip_self=False)
        return {"status": d.status}


@handler("analyse_project")
def analyse(payload, job):
    from app.document_processing.intelligence import analyse_project
    analyse_project(payload["project_id"], payload.get("user_id"))
    with SessionLocal() as db:
        p = db.get(Project, payload["project_id"])
        if not p or not payload.get("user_id"):
            return {}
        ok = p.analysis_status == "done"
        notify(db, [payload["user_id"]], "analysis_completed" if ok else "analysis_failed", project=p,
               title=("Document analysis finished" if ok else "Document analysis failed") + f": {p.title}",
               body=p.analysis_message[:300], link=_proj_link(p.id, "evidence" if ok else "documents"),
               entity_type="project", entity_id=p.id, dedupe=f"analyse:{job.id}", skip_self=False)
        return {"analysis_status": p.analysis_status}


def _reset_interrupted(group_id: str):
    with SessionLocal() as db:
        for r in db.query(AgentRun).filter(AgentRun.group_id == group_id, AgentRun.status == "running").all():
            r.status, r.message = "queued", "Resumed after interruption"
        db.commit()


@handler("run_stages")
def run_stages(payload, job):
    from app.orchestrator.graph import execute_runs
    _reset_interrupted(payload["group_id"])
    execute_runs(payload["project_id"], payload["group_id"], payload["user_id"], payload["stages"],
                 payload.get("instructions", ""), payload.get("overwrite", False))
    with SessionLocal() as db:
        runs = db.query(AgentRun).filter(AgentRun.group_id == payload["group_id"]).all()
        p = db.get(Project, payload["project_id"])
        failed = [r for r in runs if r.status == "failed"]
        done = [r for r in runs if r.status == "completed" and r.stage != ORCHESTRATOR_STAGE]
        if p:
            audit(db, None, "agents.failed" if failed and not done else "agents.completed", "project", p.id, p.id,
                  {"stages": payload["stages"], "failed": [r.stage for r in failed]})
            if payload.get("user_id"):
                if failed:
                    notify(db, [payload["user_id"]], "analysis_failed", project=p, title=f"AI assessment had failures: {p.title}",
                           body=f"{len(failed)} stage(s) failed; {len(done)} completed. Previous outputs are preserved. " + (failed[0].message or "")[:200],
                           link=_proj_link(p.id, "stages"), entity_type="run", entity_id=payload["group_id"], dedupe=f"run:{payload['group_id']}", skip_self=False)
                else:
                    notify(db, [payload["user_id"]], "analysis_completed", project=p, title=f"AI assessment completed: {p.title}",
                           body=f"{len(done)} stage(s) completed. Review the outputs before approving.", link=_proj_link(p.id, "stages"),
                           entity_type="run", entity_id=payload["group_id"], dedupe=f"run:{payload['group_id']}", skip_self=False)
        return {"completed": len(done), "failed": len(failed)}


@handler("run_stages:failed")
def run_stages_failed(payload, job):
    with SessionLocal() as db:
        for r in db.query(AgentRun).filter(AgentRun.group_id == payload["group_id"], AgentRun.status.in_(["queued", "running"])).all():
            r.status, r.message, r.finished_at = "failed", "The job could not be completed after several attempts. Saved work is unaffected; please retry.", datetime.now(timezone.utc)
        db.commit()
