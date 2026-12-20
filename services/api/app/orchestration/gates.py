from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Approval, Task, WorkflowRun, WorkflowTemplate
from app.orchestration.common import (
    TERMINAL_TASK_STATUSES,
    _deps_satisfied,
    _dependency_edges,
    _has_pending_job,
    _load_run,
    _task_map,
    _utcnow,
    enqueue_execute_task,
)


def refresh_run_status(db: Session, run: WorkflowRun) -> None:
    if run.status in ("cancelled", "paused"):
        return
    tasks = run.tasks
    if any(t.status == "failed" for t in tasks):
        run.status = "failed"
        run.finished_at = run.finished_at or _utcnow()
        return
    blocking = [
        t
        for t in tasks
        if t.status == "blocked"
        and not (t.last_error or "").startswith("waiting_for_defect:")
        and not (t.last_error or "").startswith("review_changes:")
    ]
    if blocking:
        run.status = "blocked"
        return
    if any(t.status == "paused" for t in tasks):
        run.status = "paused"
        run.finished_at = None
        return
    if _gated_task_keys(db, run):
        run.status = "blocked"
        run.finished_at = None
        return
    if all(t.status in TERMINAL_TASK_STATUSES for t in tasks):
        run.status = "succeeded"
        run.finished_at = run.finished_at or _utcnow()
        return
    if any(t.status in ("running", "ready") for t in tasks):
        run.status = "running"
        run.started_at = run.started_at or _utcnow()
        return
    run.status = "pending"


def _gated_task_keys(db: Session, run: WorkflowRun) -> set[str]:
    """Task keys whose downstream work waits on an open human approval."""
    db.flush()
    template = db.get(WorkflowTemplate, run.template_key)
    gates = (template.definition or {}).get("gates") if template else []
    if not isinstance(gates, list):
        return set()
    tasks_by_key = _task_map(run.tasks)
    held: set[str] = set()
    for gate in gates:
        if not isinstance(gate, dict):
            continue
        after = str(gate.get("after") or "")
        approval_type = str(gate.get("approval_type") or "")
        task = tasks_by_key.get(after)
        if not task or not approval_type:
            continue
        open_approval = db.scalar(
            select(Approval.id).where(
                Approval.task_id == task.id,
                Approval.type == approval_type,
                Approval.status == "open",
            )
        )
        if open_approval:
            held.add(after)
    return held


def _apply_approval_hold(db: Session, run: WorkflowRun) -> None:
    if _gated_task_keys(db, run):
        run.status = "blocked"


def _edges_for_run(run: WorkflowRun, template_edges: dict[str, list[str]]) -> dict[str, list[str]]:
    """Use the dependencies stored on this run, ignoring template tasks that were skipped."""
    keys = {task.key for task in run.tasks}
    id_to_key = {task.id: task.key for task in run.tasks}
    edges: dict[str, list[str]] = {}
    for task in run.tasks:
        stored = [
            id_to_key[dep.depends_on_task_id]
            for dep in (task.depends_on or [])
            if dep.depends_on_task_id in id_to_key
        ]
        if stored:
            edges[task.key] = stored
        else:
            edges[task.key] = [dep for dep in template_edges.get(task.key, []) if dep in keys]
    return edges


def promote_ready_tasks(db: Session, run_id: str) -> int:
    run = _load_run(db, run_id)
    if not run or run.status in ("paused", "cancelled", "failed", "succeeded"):
        return 0
    template = db.get(WorkflowTemplate, run.template_key)
    nodes = (template.definition or {}).get("nodes") if template else []
    edges = _edges_for_run(run, _dependency_edges(nodes if isinstance(nodes, list) else []))
    held = _gated_task_keys(db, run)
    tasks_by_key = _task_map(run.tasks)
    promoted = 0
    for task in sorted(run.tasks, key=lambda t: t.sort_order):
        if task.status != "pending":
            continue
        if any(dep in held for dep in edges.get(task.key, [])):
            continue
        if not _deps_satisfied(task, tasks_by_key, edges):
            continue
        task.status = "ready"
        promoted += 1
        if not _has_pending_job(db, task.id):
            enqueue_execute_task(db, task)
    refresh_run_status(db, run)
    _apply_approval_hold(db, run)
    return promoted
