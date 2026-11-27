"""Durable database-backed job queue (no Redis required).

* Jobs live in the `jobs` table, so they survive restarts. Claiming uses an atomic status transition
  (and FOR UPDATE SKIP LOCKED on PostgreSQL) so a job never runs twice concurrently.
* `dedupe_key` is unique: enqueueing the same logical job twice is rejected.
* Running jobs send heartbeats; jobs whose heartbeat is stale are re-queued (up to `max_attempts`).
"""
import logging
import threading
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.models import Job

log = logging.getLogger("jobs")
HANDLERS: dict = {}
_claim_lock = threading.Lock()
_local = threading.local()
WORKER_ID = f"w-{uuid.uuid4().hex[:8]}"


def now():
    return datetime.now(timezone.utc)


def handler(kind: str):
    def deco(fn):
        HANDLERS[kind] = fn
        return fn
    return deco


def enqueue(db: Session, kind: str, payload: dict, project_id: str | None = None, dedupe_key: str | None = None,
            max_attempts: int = 3, created_by: str | None = None) -> Job | None:
    """Persist a job. Returns None if an identical job (same dedupe_key) already exists."""
    job = Job(kind=kind, payload=payload, project_id=project_id, dedupe_key=dedupe_key or f"{kind}:{uuid.uuid4().hex}",
              max_attempts=max_attempts, created_by=created_by, run_after=now())
    db.add(job)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return None
    if get_settings().JOBS_INLINE:
        process_available()
    return job


def touch():
    """Heartbeat for the job currently executing in this thread."""
    jid = getattr(_local, "job_id", None)
    if not jid:
        return
    with SessionLocal() as db:
        db.execute(update(Job).where(Job.id == jid).values(heartbeat_at=now()))
        db.commit()


def claim_next(db: Session) -> Job | None:
    with _claim_lock:
        q = db.query(Job).filter(Job.status == "queued", Job.run_after <= now()).order_by(Job.created_at)
        if db.bind.dialect.name == "postgresql":
            q = q.with_for_update(skip_locked=True)
        job = q.first()
        if not job:
            return None
        res = db.execute(update(Job).where(Job.id == job.id, Job.status == "queued").values(
            status="running", attempts=Job.attempts + 1, locked_by=WORKER_ID, heartbeat_at=now(), started_at=now()))
        db.commit()
        if res.rowcount != 1:
            return None
        db.refresh(job)
        return job


def _finish(job_id: str, status: str, error: str = "", result: dict | None = None, requeue_delay: float | None = None):
    with SessionLocal() as db:
        j = db.get(Job, job_id)
        if not j:
            return
        j.error = error[:2000]
        if result is not None:
            j.result = result
        if requeue_delay is not None:
            j.status, j.run_after, j.locked_by = "queued", now() + timedelta(seconds=requeue_delay), ""
        else:
            j.status, j.finished_at = status, now()
        db.commit()


def run_job(job: Job) -> None:
    import app.jobs.handlers  # noqa: F401  (registers handlers)
    fn = HANDLERS.get(job.kind)
    _local.job_id = job.id
    try:
        if not fn:
            raise RuntimeError(f"No handler for job kind {job.kind}")
        result = fn(job.payload, job) or {}
        _finish(job.id, "succeeded", result=result)
    except Exception as e:
        log.error("Job %s (%s) failed on attempt %s: %s", job.id, job.kind, job.attempts, type(e).__name__)
        if job.attempts < job.max_attempts:
            _finish(job.id, "queued", f"{type(e).__name__}: {e}", requeue_delay=0 if get_settings().JOBS_INLINE else 5 * job.attempts)
        else:
            _finish(job.id, "failed", f"{type(e).__name__}: {e}")
            on_final_failure(job)
    finally:
        _local.job_id = None


def on_final_failure(job: Job) -> None:
    import app.jobs.handlers  # noqa: F401
    fn = HANDLERS.get(job.kind + ":failed")
    if fn:
        try:
            fn(job.payload, job)
        except Exception:
            log.error("Failure hook for %s raised", job.kind)


def process_available(limit: int = 50) -> int:
    n = 0
    while n < limit:
        with SessionLocal() as db:
            job = claim_next(db)
        if not job:
            break
        run_job(job)
        n += 1
    return n


def recover_stale() -> int:
    """Re-queue jobs left 'running' by a crashed/restarted worker."""
    cutoff = now() - timedelta(seconds=get_settings().JOB_STALE_SECONDS)
    count = 0
    with SessionLocal() as db:
        for j in db.query(Job).filter(Job.status == "running").all():
            hb = j.heartbeat_at or j.started_at
            if hb is not None and hb.replace(tzinfo=timezone.utc) < cutoff:
                if j.attempts < j.max_attempts:
                    j.status, j.error, j.locked_by, j.run_after = "queued", "Recovered after worker interruption", "", now()
                else:
                    j.status, j.error, j.finished_at = "failed", "Worker interrupted too many times", now()
                    db.commit(); on_final_failure(j)
                count += 1
        db.commit()
    return count


def worker_loop(stop: threading.Event) -> None:
    from app.services.notifications import deliver_pending_emails
    last_mail = 0.0
    log.info("Job worker %s started", WORKER_ID)
    while not stop.is_set():
        try:
            recover_stale()
            process_available()
            import time
            if time.time() - last_mail > 60:
                last_mail = time.time()
                with SessionLocal() as db:
                    deliver_pending_emails(db)
        except Exception as e:
            log.error("Worker loop error: %s", type(e).__name__)
        stop.wait(get_settings().JOB_POLL_SECONDS)
