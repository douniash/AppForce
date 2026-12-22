"""Live factory event viewer: errors, approvals, the job queue, and agent activity."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.models.tables import (
    Approval,
    Artifact,
    AuditEvent,
    Job,
    Project,
    Task,
    TaskDependency,
    UsageRecord,
    WorkflowRun,
)
from app.schemas.common import error_dict
from app.schemas.events import EventOut, EventsOut, RerunOut, RunBoard, RunBoardTask, StuckOut
from app.services.factory import enqueue_execute_task

router = APIRouter(tags=["events"])

_FILTERS = ("all", "warnings", "errors", "approvals", "commands", "rerun", "agents")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _clip(text: str | None, limit: int = 700) -> str | None:
    if not text:
        return None
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit] + "…"


def _level_for_action(action: str) -> str:
    lowered = action.lower()
    if "fail" in lowered or "error" in lowered:
        return "error"
    if any(word in lowered for word in ("block", "reject", "unavailable")):
        return "warning"
    return "info"


def _has_live_job(db: Session, task_id: str) -> bool:
    job_id = db.scalar(
        select(Job.id).where(
            Job.task_id == task_id,
            Job.kind == "execute_task",
            Job.status.in_(("pending", "running")),
        )
    )
    return job_id is not None


def _sandbox_exit(body: str) -> str | None:
    for line in body.splitlines():
        if line.startswith("exit_code:"):
            return line.split(":", 1)[1].strip()
    return None


def _matches(event: EventOut, kind: str) -> bool:
    if kind == "warnings":
        return event.level == "warning"
    if kind == "errors":
        return event.level == "error"
    if kind == "approvals":
        return event.category == "approval" and event.level == "warning"
    if kind == "commands":
        return event.category == "command"
    if kind == "rerun":
        return event.can_rerun
    if kind == "agents":
        return event.category == "agent"
    return True


def _reset_downstream(db: Session, task_id: str) -> None:
    child_ids = db.scalars(
        select(TaskDependency.task_id).where(TaskDependency.depends_on_task_id == task_id)
    ).all()
    for child_id in child_ids:
        child = db.get(Task, child_id)
        if not child:
            continue
        if child.status != "pending":
            child.status = "pending"
            child.started_at = None
            child.finished_at = None
            child.last_error = None
        _reset_downstream(db, child.id)


def build_events(
    db: Session,
    *,
    project_id: str | None,
    kind: str,
    page: int = 1,
    page_size: int = 15,
) -> EventsOut:
    names = {row.id: row.name for row in db.scalars(select(Project)).all()}
    events: list[EventOut] = []
    stuck: list[StuckOut] = []

    audit_query = select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(120)
    if project_id:
        audit_query = audit_query.where(AuditEvent.project_id == project_id)
    for row in db.scalars(audit_query).all():
        category = "agent" if row.actor_type in ("agent", "engine") else "audit"
        events.append(
            EventOut(
                id=f"audit:{row.id}",
                at=row.created_at,
                level=_level_for_action(row.action),
                category=category,
                title=row.action,
                detail=_clip(
                    f"{row.actor_type}/{row.actor_id}"
                    + (f" · {row.entity_type} {row.entity_id}" if row.entity_type else "")
                    + (f" · {row.payload_redacted}" if row.payload_redacted else "")
                ),
                project_id=row.project_id,
                project_name=names.get(row.project_id or ""),
                agent_key=row.actor_id if row.actor_type == "agent" else None,
            )
        )

    run_query = (
        select(WorkflowRun)
        .options(selectinload(WorkflowRun.tasks))
        .order_by(WorkflowRun.created_at.desc())
        .limit(20)
    )
    if project_id:
        run_query = run_query.where(WorkflowRun.project_id == project_id)
    runs: list[WorkflowRun] = []
    seen_projects: set[str] = set()
    for run in db.scalars(run_query).all():
        if run.project_id in seen_projects:
            continue
        seen_projects.add(run.project_id)
        runs.append(run)
    boards: list[RunBoard] = []

    for run in runs:
        board_tasks: list[RunBoardTask] = []
        for task in sorted(run.tasks, key=lambda item: item.sort_order):
            busy = _has_live_job(db, task.id) if task.status in ("failed", "blocked", "ready") else False
            can_rerun = task.status in ("failed", "blocked") and not busy
            board_tasks.append(
                RunBoardTask(
                    id=task.id,
                    key=task.key,
                    title=task.title,
                    agent_key=task.agent_key,
                    status=task.status,
                    last_error=_clip(task.last_error, 400),
                    can_rerun=can_rerun,
                )
            )
            when = task.finished_at or task.started_at or run.created_at
            if task.status == "failed":
                level = "error"
            elif task.status == "blocked":
                level = "warning"
            else:
                level = "info"
            if task.status != "pending":
                events.append(
                    EventOut(
                        id=f"task:{task.id}:{task.status}",
                        at=when,
                        level=level,
                        category="agent",
                        title=f"{task.agent_key} · {task.title} · {task.status}",
                        detail=_clip(task.last_error),
                        project_id=run.project_id,
                        project_name=names.get(run.project_id),
                        agent_key=task.agent_key,
                        task_id=task.id,
                        task_key=task.key,
                        run_id=run.id,
                        can_rerun=can_rerun,
                    )
                )
            if task.status in ("failed", "blocked"):
                stuck.append(
                    StuckOut(
                        id=f"stuck-task:{task.id}",
                        kind="task",
                        title=f"{task.title} is {task.status}",
                        detail=_clip(task.last_error),
                        project_id=run.project_id,
                        project_name=names.get(run.project_id),
                        task_id=task.id,
                        run_id=run.id,
                        can_rerun=can_rerun,
                    )
                )
            elif task.status == "ready" and not busy:
                stuck.append(
                    StuckOut(
                        id=f"stuck-ready:{task.id}",
                        kind="task",
                        title=f"{task.title} is ready but no job is queued",
                        detail="The worker will not pick this up until a job exists.",
                        project_id=run.project_id,
                        project_name=names.get(run.project_id),
                        task_id=task.id,
                        run_id=run.id,
                        can_rerun=True,
                    )
                )
        boards.append(
            RunBoard(
                run_id=run.id,
                project_id=run.project_id,
                project_name=names.get(run.project_id, run.project_id),
                status=run.status,
                template_key=run.template_key,
                tasks=board_tasks,
            )
        )

    approval_query = select(Approval).order_by(Approval.created_at.desc()).limit(40)
    if project_id:
        approval_query = approval_query.where(Approval.project_id == project_id)
    for row in db.scalars(approval_query).all():
        open_row = row.status == "open"
        events.append(
            EventOut(
                id=f"approval:{row.id}",
                at=row.decided_at or row.created_at,
                level="warning" if open_row else "info",
                category="approval",
                title=f"{row.type} approval · {row.status}",
                detail=_clip(row.notes),
                project_id=row.project_id,
                project_name=names.get(row.project_id),
                task_id=row.task_id,
            )
        )
        if open_row:
            stuck.append(
                StuckOut(
                    id=f"stuck-approval:{row.id}",
                    kind="approval",
                    title=f"Pending {row.type} approval",
                    detail=_clip(row.notes, 240),
                    project_id=row.project_id,
                    project_name=names.get(row.project_id),
                    task_id=row.task_id,
                )
            )

    job_query = select(Job).order_by(Job.created_at.desc()).limit(40)
    if project_id:
        job_query = job_query.join(WorkflowRun, Job.run_id == WorkflowRun.id).where(
            WorkflowRun.project_id == project_id
        )
    for job in db.scalars(job_query).all():
        payload = job.payload or {}
        task_key = str(payload.get("task_key") or "")
        title = f"{task_key + ' · ' if task_key else ''}{job.kind} · {job.status}"
        if job.locked_by:
            title += f" · {job.locked_by}"
        level = "error" if job.status == "failed" else "warning" if job.last_error else "info"
        run = db.get(WorkflowRun, job.run_id) if job.run_id else None
        events.append(
            EventOut(
                id=f"job:{job.id}",
                at=job.finished_at or job.locked_at or job.created_at,
                level=level,
                category="command",
                title=title,
                detail=_clip(job.last_error or f"attempts {job.attempts}/{job.max_attempts}"),
                project_id=run.project_id if run else None,
                project_name=names.get(run.project_id) if run else None,
                task_id=job.task_id,
                task_key=task_key or None,
                run_id=job.run_id,
            )
        )
        if job.status in ("pending", "running"):
            stuck.append(
                StuckOut(
                    id=f"stuck-job:{job.id}",
                    kind="command",
                    title=title,
                    detail="In the worker queue." if job.status == "pending" else "Worker is running this job.",
                    project_id=run.project_id if run else None,
                    project_name=names.get(run.project_id) if run else None,
                    task_id=job.task_id,
                    run_id=job.run_id,
                )
            )

    report_query = (
        select(Artifact)
        .where(Artifact.type == "test_report")
        .order_by(Artifact.created_at.desc())
        .limit(30)
    )
    if project_id:
        report_query = report_query.where(Artifact.project_id == project_id)
    for report in db.scalars(report_query).all():
        exit_code = _sandbox_exit(report.body)
        events.append(
            EventOut(
                id=f"sandbox:{report.id}",
                at=report.created_at,
                level="error" if exit_code not in (None, "0") else "info",
                category="command",
                title=report.title,
                detail=_clip(report.body, 900),
                project_id=report.project_id,
                project_name=names.get(report.project_id),
                task_id=report.task_id,
            )
        )

    usage_query = select(UsageRecord).order_by(UsageRecord.created_at.desc()).limit(40)
    if project_id:
        usage_query = usage_query.where(UsageRecord.project_id == project_id)
    for usage in db.scalars(usage_query).all():
        events.append(
            EventOut(
                id=f"usage:{usage.id}",
                at=usage.created_at,
                level="info",
                category="agent",
                title=f"{usage.agent_key or 'agent'} · {usage.model}",
                detail=(
                    f"in {usage.input_tokens} · out {usage.output_tokens} · "
                    f"€{float(usage.cost_eur):.4f}"
                ),
                project_id=usage.project_id,
                project_name=names.get(usage.project_id or ""),
                agent_key=usage.agent_key,
                task_id=usage.task_id,
            )
        )

    counts = {name: 0 for name in _FILTERS}
    counts["all"] = len(events)
    for event in events:
        for name in _FILTERS:
            if name != "all" and _matches(event, name):
                counts[name] += 1

    visible = [event for event in events if _matches(event, kind)]
    visible.sort(key=lambda event: event.at, reverse=True)
    stuck.sort(key=lambda item: (item.kind != "approval", item.kind != "task", item.title))
    total = len(visible)
    start = max(page - 1, 0) * page_size
    return EventsOut(
        generated_at=_now(),
        counts=counts,
        page=page,
        page_size=page_size,
        total=total,
        runs=boards,
        stuck=stuck,
        events=visible[start : start + page_size],
    )


@router.get("/events", response_model=EventsOut)
def list_events(
    kind: str = Query(default="all"),
    project_id: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=5, le=50),
    db: Session = Depends(get_db),
) -> EventsOut:
    if kind not in _FILTERS:
        raise HTTPException(
            status_code=422,
            detail=error_dict("invalid_filter", f"Filter must be one of: {', '.join(_FILTERS)}"),
        )
    return build_events(db, project_id=project_id, kind=kind, page=page, page_size=page_size)


@router.post("/tasks/{task_id}/rerun", response_model=RerunOut)
def rerun_task(task_id: str, db: Session = Depends(get_db)) -> RerunOut:
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Task not found"))
    run = db.get(WorkflowRun, task.run_id)
    if not run:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Run not found"))
    if task.status not in ("failed", "blocked", "ready"):
        raise HTTPException(
            status_code=409,
            detail=error_dict("not_rerunnable", f"Task is {task.status} and cannot be re-run"),
        )
    if _has_live_job(db, task.id):
        raise HTTPException(
            status_code=409,
            detail=error_dict("job_active", "A job for this task is already queued or running"),
        )

    previous = task.status
    task.status = "ready"
    task.finished_at = None
    task.started_at = None
    task.retry_count = (task.retry_count or 0) + 1
    _reset_downstream(db, task.id)
    run.status = "running"
    run.finished_at = None
    project = db.get(Project, run.project_id)
    if project:
        project.status = "building"
    enqueue_execute_task(db, task)
    db.add(
        AuditEvent(
            project_id=run.project_id,
            actor_type="user",
            actor_id="owner",
            action="task.rerun",
            entity_type="task",
            entity_id=task.id,
            payload_redacted={"task_key": task.key, "previous_status": previous},
        )
    )
    db.commit()
    return RerunOut(
        task_id=task.id,
        task_key=task.key,
        status=task.status,
        run_id=run.id,
        run_status=run.status,
    )
