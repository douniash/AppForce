from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.tables import Job, Task, WorkflowRun

ACTIVE_RUN_STATUSES = ("pending", "running", "paused", "blocked")
TERMINAL_TASK_STATUSES = ("passed", "cancelled")
SANDBOX_AGENT_KEYS = frozenset({"developer", "mobile_developer", "qa"})


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def run_progress(tasks: list[Task]) -> float:
    counted = [task for task in tasks if task.status != "cancelled"]
    if not counted:
        return 0.0
    passed = sum(1 for task in counted if task.status == "passed")
    return round(100.0 * passed / len(counted), 1)


def _task_map(tasks: list[Task]) -> dict[str, Task]:
    return {t.key: t for t in tasks}


def _deps_satisfied(task: Task, tasks_by_key: dict[str, Task], edges: dict[str, list[str]]) -> bool:
    for dep_key in edges.get(task.key, []):
        dep = tasks_by_key.get(dep_key)
        if not dep or dep.status != "passed":
            return False
    return True


def _dependency_edges(nodes: list[dict]) -> dict[str, list[str]]:
    edges: dict[str, list[str]] = {}
    for node in nodes:
        edges[str(node["key"])] = list(node.get("depends_on") or [])
    return edges


def _load_run(db: Session, run_id: str) -> WorkflowRun | None:
    return db.scalar(
        select(WorkflowRun)
        .options(
            selectinload(WorkflowRun.tasks).selectinload(Task.depends_on),
        )
        .where(WorkflowRun.id == run_id)
    )


def _has_pending_job(db: Session, task_id: str, kind: str = "execute_task") -> bool:
    existing = db.scalar(
        select(func.count())
        .select_from(Job)
        .where(
            Job.task_id == task_id,
            Job.kind == kind,
            Job.status.in_(("pending", "running")),
        )
    )
    return bool(existing)


def enqueue_execute_task(db: Session, task: Task, *, priority: int = 10) -> Job:
    job = Job(
        kind="execute_task",
        payload={"task_id": task.id, "task_key": task.key},
        status="pending",
        priority=priority,
        run_id=task.run_id,
        task_id=task.id,
        available_at=_utcnow(),
    )
    db.add(job)
    return job
