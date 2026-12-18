from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Job
from app.services.factory import execute_task_stub

logger = logging.getLogger("appforge.worker")
STALE_LOCK = timedelta(minutes=15)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def reclaim_stale_jobs(db: Session) -> int:
    """Return jobs left running by a killed worker back to the queue."""
    cutoff = _utcnow() - STALE_LOCK
    rows = db.scalars(
        select(Job).where(Job.status == "running", Job.locked_at.is_not(None), Job.locked_at < cutoff)
    ).all()
    reclaimed = 0
    for job in rows:
        job.locked_by = None
        job.locked_at = None
        if job.attempts >= job.max_attempts:
            job.status = "failed"
            job.last_error = "worker stopped before the job finished"
            job.finished_at = _utcnow()
        else:
            job.status = "pending"
            job.last_error = "requeued after worker stopped"
        reclaimed += 1
    return reclaimed


def claim_next_job(db: Session, worker_id: str) -> Job | None:
    job = db.scalar(
        select(Job)
        .where(
            Job.status == "pending",
            Job.available_at <= _utcnow(),
        )
        .order_by(Job.priority.desc(), Job.created_at)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if not job:
        return None
    job.status = "running"
    job.locked_by = worker_id
    job.locked_at = _utcnow()
    job.attempts += 1
    db.flush()
    return job


def process_job(db: Session, job: Job) -> None:
    try:
        if job.kind == "execute_task":
            task_id = str((job.payload or {}).get("task_id") or job.task_id or "")
            if not task_id:
                raise ValueError("missing task_id in job payload")
            handled = execute_task_stub(db, task_id)
            if not handled:
                job.status = "pending"
                job.locked_by = None
                job.locked_at = None
                return
        else:
            job.status = "failed"
            job.last_error = f"unsupported_job_kind:{job.kind}"
            job.finished_at = _utcnow()
            return
        job.status = "completed"
        job.finished_at = _utcnow()
    except Exception as exc:  # pragma: no cover - worker guard
        job.status = "failed" if job.attempts >= job.max_attempts else "pending"
        job.last_error = str(exc)
        job.locked_by = None
        job.locked_at = None
        if job.status == "failed":
            job.finished_at = _utcnow()


def run_once(db: Session, *, worker_id: str | None = None) -> bool:
    """Claim and process one job. Returns True if a job was processed."""
    wid = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
    job = claim_next_job(db, wid)
    if not job:
        return False
    process_job(db, job)
    db.commit()
    return True


def poll_forever(db_factory, *, sleep_seconds: float = 2.0) -> None:
    import time

    worker_id = f"worker-{uuid.uuid4().hex[:8]}"
    logger.info("Worker %s polling jobs", worker_id)
    while True:
        db = db_factory()
        try:
            reclaimed = reclaim_stale_jobs(db)
            if reclaimed:
                db.commit()
                logger.warning("Requeued %s job(s) left by a stopped worker", reclaimed)
            job = claim_next_job(db, worker_id)
            if job:
                logger.info("Job %s %s task=%s", job.id, job.kind, job.task_id)
                process_job(db, job)
                db.commit()
                logger.info("Job %s %s", job.id, job.status)
            else:
                db.rollback()
                time.sleep(sleep_seconds)
        except Exception:
            logger.exception("Worker loop error; continuing")
            db.rollback()
            time.sleep(sleep_seconds)
        finally:
            db.close()