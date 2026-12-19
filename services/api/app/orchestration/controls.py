from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import AuditEvent, Job, Project, Task, WorkflowRun
from app.orchestration.common import _has_pending_job, _load_run, _utcnow, enqueue_execute_task
from app.orchestration.gates import promote_ready_tasks, refresh_run_status
from app.services.cost import settle_task


def _cancel_jobs(db: Session, *, run_id: str | None = None, task_id: str | None = None) -> None:
    query = select(Job).where(Job.status.in_(("pending", "running")))
    if run_id:
        query = query.where(Job.run_id == run_id)
    if task_id:
        query = query.where(Job.task_id == task_id)
    for job in db.scalars(query).all():
        job.status = "cancelled"
        job.locked_by = None
        job.locked_at = None
        job.finished_at = _utcnow()
        job.last_error = "cancelled by user"


def pause_run(db: Session, run_id: str) -> WorkflowRun:
    run = _load_run(db, run_id)
    if not run:
        raise ValueError("not_found")
    if run.status not in ("pending", "running", "blocked"):
        raise ValueError("not_pausable")
    run.status = "paused"
    run.finished_at = None
    db.add(
        AuditEvent(
            project_id=run.project_id,
            actor_type="user",
            actor_id="owner",
            action="run.paused",
            entity_type="workflow_run",
            entity_id=run.id,
        )
    )
    return run


def resume_run(db: Session, run_id: str) -> WorkflowRun:
    run = _load_run(db, run_id)
    if not run:
        raise ValueError("not_found")
    if run.status != "paused":
        raise ValueError("not_paused")
    run.status = "running"
    run.finished_at = None
    for task in run.tasks:
        if task.status == "paused":
            task.status = "ready"
            task.finished_at = None
        if task.status == "ready" and not _has_pending_job(db, task.id):
            enqueue_execute_task(db, task)
    promote_ready_tasks(db, run.id)
    db.add(
        AuditEvent(
            project_id=run.project_id,
            actor_type="user",
            actor_id="owner",
            action="run.resumed",
            entity_type="workflow_run",
            entity_id=run.id,
        )
    )
    return run


def cancel_run(db: Session, run_id: str) -> WorkflowRun:
    run = _load_run(db, run_id)
    if not run:
        raise ValueError("not_found")
    if run.status in ("succeeded", "cancelled"):
        raise ValueError("not_cancellable")
    run.status = "cancelled"
    run.finished_at = _utcnow()
    for task in run.tasks:
        if task.status not in ("passed", "cancelled"):
            task.status = "cancelled"
            task.finished_at = _utcnow()
            settle_task(db, task)
    _cancel_jobs(db, run_id=run.id)
    project = db.get(Project, run.project_id)
    if project and project.status == "building":
        project.status = "planned"
    db.add(
        AuditEvent(
            project_id=run.project_id,
            actor_type="user",
            actor_id="owner",
            action="run.cancelled",
            entity_type="workflow_run",
            entity_id=run.id,
        )
    )
    return run


def cancel_task(db: Session, task_id: str) -> Task:
    task = db.get(Task, task_id)
    if not task:
        raise ValueError("not_found")
    if task.status in ("passed", "cancelled"):
        raise ValueError("not_cancellable")
    task.status = "cancelled"
    task.finished_at = _utcnow()
    settle_task(db, task)
    _cancel_jobs(db, task_id=task.id)
    run = _load_run(db, task.run_id)
    if run:
        refresh_run_status(db, run)
    return task


def add_task_instruction(db: Session, task_id: str, instruction: str) -> Task:
    task = db.get(Task, task_id)
    if not task:
        raise ValueError("not_found")
    text = instruction.strip()
    if not text:
        raise ValueError("empty_instruction")
    run = db.get(WorkflowRun, task.run_id)
    if not run or run.status in ("cancelled", "succeeded"):
        raise ValueError("run_closed")
    if task.status == "passed":
        raise ValueError("already_passed")
    task.instruction = text[:4000]
    task.status = "ready"
    task.finished_at = None
    task.last_error = None
    if run.status == "paused":
        pass
    elif not _has_pending_job(db, task.id):
        enqueue_execute_task(db, task)
        run.status = "running"
        run.finished_at = None
    return task


def restart_from_checkpoint(db: Session, task_id: str, *, reset_retries: bool = False) -> Task:
    task = db.get(Task, task_id)
    if not task:
        raise ValueError("not_found")
    if not task.checkpoint_id:
        raise ValueError("no_checkpoint")
    run = db.get(WorkflowRun, task.run_id)
    if not run or run.status in ("cancelled", "succeeded"):
        raise ValueError("run_closed")
    if reset_retries:
        task.retry_count = 0
        task.error_repeat_count = 0
    task.status = "ready"
    task.finished_at = None
    if run.status != "paused" and not _has_pending_job(db, task.id):
        enqueue_execute_task(db, task)
        run.status = "running"
        run.finished_at = None
    return task


def set_task_priority(db: Session, task_id: str, priority: int) -> Task:
    task = db.get(Task, task_id)
    if not task:
        raise ValueError("not_found")
    jobs = db.scalars(
        select(Job).where(Job.task_id == task.id, Job.status.in_(("pending", "running")))
    ).all()
    for job in jobs:
        job.priority = priority
    if task.status == "ready" and not jobs:
        enqueue_execute_task(db, task, priority=priority)
    return task


def resume_stagnation(db: Session, task_id: str) -> None:
    task = db.get(Task, task_id)
    if not task:
        return
    task.status = "ready"
    task.finished_at = None
    task.error_repeat_count = 0
    task.last_error_signature = None
    run = db.get(WorkflowRun, task.run_id)
    if run and run.status != "paused" and not _has_pending_job(db, task.id):
        enqueue_execute_task(db, task)
        run.status = "running"
        run.finished_at = None


def recover_interrupted_tasks(db: Session) -> int:
    """After a worker restart, running tasks with no live job return to ready."""
    recovered = 0
    tasks = db.scalars(select(Task).where(Task.status == "running")).all()
    for task in tasks:
        run = db.get(WorkflowRun, task.run_id)
        if not run or run.status in ("cancelled", "succeeded", "failed"):
            continue
        if _has_pending_job(db, task.id):
            continue
        task.status = "ready"
        task.finished_at = None
        if run.status != "paused":
            enqueue_execute_task(db, task)
        recovered += 1
    return recovered
