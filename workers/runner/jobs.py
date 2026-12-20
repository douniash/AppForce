from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.tables import Job, Task, WorkflowRun
from app.services.factory import enqueue_execute_task, execute_task_stub, recover_interrupted_tasks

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


def reclaim_abandoned_jobs(db: Session, worker_id: str) -> int:
    """Requeue jobs left running by a previous worker process."""
    rows = db.scalars(
        select(Job).where(Job.status == "running", Job.locked_by.is_not(None), Job.locked_by != worker_id)
    ).all()
    reclaimed = 0
    for job in rows:
        job.status = "pending"
        job.locked_by = None
        job.locked_at = None
        job.last_error = "requeued after worker restart"
        reclaimed += 1
    return reclaimed


def claim_next_job(db: Session, worker_id: str) -> Job | None:
    held_runs = select(WorkflowRun.id).where(
        WorkflowRun.status.in_(("paused", "cancelled", "failed", "succeeded"))
    )
    job = db.scalar(
        select(Job)
        .where(
            Job.status == "pending",
            Job.available_at <= _utcnow(),
            or_(Job.run_id.is_(None), Job.run_id.notin_(held_runs)),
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
            task = db.get(Task, task_id)
            run = db.get(WorkflowRun, task.run_id) if task else None
            if task and run and run.status == "running" and task.status in ("ready", "running"):
                pending = db.scalar(
                    select(Job.id).where(
                        Job.task_id == task.id,
                        Job.kind == "execute_task",
                        Job.status == "pending",
                    )
                )
                if not pending:
                    if task.status == "running":
                        task.status = "ready"
                        task.finished_at = None
                    enqueue_execute_task(db, task)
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
    started = False
    while True:
        db = db_factory()
        try:
            reclaimed = reclaim_stale_jobs(db)
            if not started:
                reclaimed += reclaim_abandoned_jobs(db, worker_id)
                reclaimed += recover_interrupted_tasks(db)
                started = True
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
