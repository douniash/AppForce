from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Approval, AuditEvent, Project, Task, WorkflowRun
from app.orchestration.common import _has_pending_job, _load_run, _utcnow, enqueue_execute_task
from app.orchestration.gates import _apply_approval_hold, promote_ready_tasks, refresh_run_status
from app.orchestration.runs import _mark_run_succeeded
from app.orchestration.support import _signature
from app.services.cost import notify_once, settle_task
from app.services.docker_status import docker_available

_DEFECT_OWNER = {
    "qa_api": "api_impl",
    "qa_web": "web_impl",
    "qa_mobile": "mobile_impl",
    "mobile_impl": "mobile_impl",
    "database": "database",
    "api_impl": "api_impl",
    "web_impl": "web_impl",
    "integrate_fix": "integrate_fix",
    "qa_change": "change_impl",
    "change_impl": "change_impl",
}
_IMPLEMENTATION_KEYS = frozenset(_DEFECT_OWNER.values())
_ARCHITECT_KEYS = frozenset({"api_contract", "screen_contract"})


def developer_owner_key(task: Task) -> str | None:
    """Return the implementation task a defect should repair, or None for architect/review work."""
    if task.source_key:
        return task.source_key if task.source_key in _IMPLEMENTATION_KEYS else None
    mapped = _DEFECT_OWNER.get(task.key)
    if mapped:
        return mapped
    if task.key in _IMPLEMENTATION_KEYS:
        return task.key
    return None


def cancel_architect_defects(db: Session, run: WorkflowRun, source_key: str | None = None) -> int:
    """Developer tasks cannot rewrite an architect contract. Drop leftovers once that work is done."""
    cancelled = 0
    for item in run.tasks:
        if not item.source_key or item.source_key not in _ARCHITECT_KEYS:
            continue
        if source_key and item.source_key != source_key:
            continue
        if item.status in ("passed", "cancelled"):
            continue
        item.status = "cancelled"
        item.finished_at = _utcnow()
        item.last_error = "Cancelled: architect tasks stay with the architect."
        settle_task(db, item)
        cancelled += 1
    return cancelled


def _block_for_retry(db: Session, run: WorkflowRun, task: Task, detail: str) -> None:
    task.status = "blocked"
    task.last_error = detail[:2000]
    task.finished_at = _utcnow()
    already_open = db.scalar(
        select(Approval.id).where(
            Approval.task_id == task.id,
            Approval.type == "stagnation",
            Approval.status == "open",
        )
    )
    if not already_open:
        db.add(
            Approval(
                project_id=run.project_id,
                requirement_version_id=run.requirement_version_id,
                task_id=task.id,
                type="stagnation",
                status="open",
                notes=f"Retries exhausted. {detail[:400]}",
            )
        )
        notify_once(
            db,
            project_id=run.project_id,
            type=f"task.stagnation.{task.id[:8]}",
            title=f"Task blocked: {task.key}",
            body="Retries are exhausted. Approve to retry the blocked task.",
        )
    run.status = "blocked"


def _open_defect(db: Session, run: WorkflowRun, task: Task, detail: str) -> Task | None:
    owner_key = developer_owner_key(task)
    if not owner_key:
        return None
    owner = next((item for item in run.tasks if item.key == owner_key), task)
    existing = next(
        (
            item
            for item in run.tasks
            if item.source_key == owner_key and item.status in ("pending", "ready", "running", "paused")
        ),
        None,
    )
    if existing:
        return existing
    count = sum(1 for item in run.tasks if item.source_key == owner_key) + 1
    agent_key = owner.agent_key if owner.agent_key in ("developer", "mobile_developer") else "developer"
    defect = Task(
        run_id=run.id,
        key=f"fix-{owner_key}-{count}"[:64],
        title=f"Fix {owner_key}",
        agent_key=agent_key,
        status="ready",
        ownership_globs=list(owner.ownership_globs or []),
        source_key=owner_key,
        sort_order=max((item.sort_order for item in run.tasks), default=0) + 1,
        last_error=detail[:2000],
        instruction=detail[:2000],
    )
    db.add(defect)
    db.flush()
    run.tasks.append(defect)
    enqueue_execute_task(db, defect)
    return defect


def handle_task_failure(
    db: Session,
    run: WorkflowRun,
    task: Task,
    detail: str,
    *,
    command: str = "",
    exit_code: int | None = None,
) -> None:
    """Retry, block on stagnation, or open a developer defect. Does not fail the whole run yet."""
    signature = _signature(command, detail, exit_code)
    if task.last_error_signature == signature:
        task.error_repeat_count = (task.error_repeat_count or 0) + 1
    else:
        task.last_error_signature = signature
        task.error_repeat_count = 1
    task.last_error = detail[:2000]
    task.finished_at = _utcnow()
    if task.agent_key in ("developer", "mobile_developer", "qa"):
        task.checkpoint_id = None
    settle_task(db, task)

    if (task.error_repeat_count or 0) >= 3:
        task.status = "blocked"
        db.add(
            Approval(
                project_id=run.project_id,
                requirement_version_id=run.requirement_version_id,
                task_id=task.id,
                type="stagnation",
                status="open",
                notes=f"Stagnation: the same error repeated 3 times. {detail[:400]}",
            )
        )
        notify_once(
            db,
            project_id=run.project_id,
            type=f"task.stagnation.{task.id[:8]}",
            title=f"Task blocked: {task.key}",
            body="The same test error repeated three times.",
        )
        run.status = "blocked"
        return

    if task.agent_key == "qa":
        _open_defect(db, run, task, detail)
        task.status = "blocked"
        task.last_error = f"waiting_for_defect: {detail[:1800]}"
        run.status = "running"
        run.finished_at = None
        return

    if (task.retry_count or 0) < (task.max_retries or 3):
        task.retry_count = (task.retry_count or 0) + 1
        task.status = "ready"
        task.finished_at = None
        if not _has_pending_job(db, task.id):
            enqueue_execute_task(db, task)
        run.status = "running"
        run.finished_at = None
        return

    if developer_owner_key(task) is None:
        _block_for_retry(db, run, task, detail)
        return

    _open_defect(db, run, task, detail)
    task.status = "blocked"
    task.last_error = f"waiting_for_defect: {detail[:1800]}"
    run.status = "running"
    run.finished_at = None


def on_task_finished(db: Session, task_id: str) -> None:
    task = db.get(Task, task_id)
    if not task:
        return
    run = _load_run(db, task.run_id)
    if not run:
        return
    if task.key in _ARCHITECT_KEYS and task.status == "passed":
        cancel_architect_defects(db, run, task.key)
    if task.source_key and task.status == "passed":
        original = next((item for item in run.tasks if item.key == task.source_key), None)
        if original and original.status == "blocked" and (original.last_error or "").startswith("waiting_for_defect:"):
            original.status = "ready"
            original.finished_at = None
            original.last_error = task.instruction
            if not _has_pending_job(db, original.id):
                enqueue_execute_task(db, original)
        review = next((item for item in run.tasks if item.key == "review"), None)
        if review and review.status == "blocked" and (review.last_error or "").startswith("review_changes:"):
            qa_key = {
                "api_impl": "qa_api",
                "database": "qa_api",
                "web_impl": "qa_web",
                "mobile_impl": "qa_mobile",
            }.get(task.source_key)
            qa = next((item for item in run.tasks if item.key == qa_key), None) if qa_key else None
            if qa and qa.status == "passed":
                qa.status = "ready"
                qa.finished_at = None
                if not _has_pending_job(db, qa.id):
                    enqueue_execute_task(db, qa)
    review = next((item for item in run.tasks if item.key == "review"), None)
    open_fixes = [
        item
        for item in run.tasks
        if item.source_key and item.status not in ("passed", "cancelled")
    ]
    qa_busy = any(
        item.key in ("qa_api", "qa_web", "qa_mobile") and item.status in ("pending", "ready", "running")
        for item in run.tasks
    )
    qa_passed = all(
        item.status == "passed"
        for item in run.tasks
        if item.key in ("qa_api", "qa_web", "qa_mobile")
    )
    if (
        review
        and review.status == "blocked"
        and (review.last_error or "").startswith("review_changes:")
        and not open_fixes
        and not qa_busy
        and qa_passed
    ):
        review.status = "ready"
        review.finished_at = None
        if not _has_pending_job(db, review.id):
            enqueue_execute_task(db, review)
    if task.key == "integrate_fix" and task.status == "passed":
        review = next((item for item in run.tasks if item.key == "review"), None)
        if review and review.status == "blocked" and "Integration conflict" in (review.last_error or ""):
            review.status = "ready"
            review.finished_at = None
            if not _has_pending_job(db, review.id):
                enqueue_execute_task(db, review)
    refresh_run_status(db, run)
    promote_ready_tasks(db, run.id)
    _apply_approval_hold(db, run)
    _mark_run_succeeded(db, run)


def retry_blocked_sandbox_tasks(db: Session, run_id: str) -> int:
    """Re-queue tasks blocked only because Docker was unavailable."""
    ok, message = docker_available()
    if not ok:
        raise ValueError(f"sandbox_unavailable: {message}")
    run = _load_run(db, run_id)
    if not run:
        raise ValueError("not_found")
    retried = 0
    for task in run.tasks:
        reason = task.last_error or ""
        if task.status != "blocked" or "sandbox_unavailable" not in reason:
            continue
        task.status = "ready"
        task.last_error = None
        task.finished_at = None
        if not _has_pending_job(db, task.id):
            enqueue_execute_task(db, task)
        retried += 1
    if retried:
        run.status = "running"
        run.finished_at = None
        project = db.get(Project, run.project_id)
        if project:
            project.status = "building"
        db.add(
            AuditEvent(
                project_id=run.project_id,
                actor_type="user",
                actor_id="owner",
                action="factory.sandbox_retried",
                entity_type="workflow_run",
                entity_id=run.id,
                payload_redacted={"retried": retried},
            )
        )
    return retried
