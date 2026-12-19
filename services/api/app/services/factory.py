from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.tables import (
    Approval,
    Artifact,
    AuditEvent,
    Job,
    Project,
    RepositoryBinding,
    RequirementVersion,
    Task,
    TaskDependency,
    WorkflowRun,
    WorkflowTemplate,
)
from app.services.cost import notify_once, platform_cost_month, reserve_task, settle_task
from app.config import settings
from app.services.architect import write_contract
from app.services import gateway
from app.services.developer import write_implementation
from app.services.docker_status import docker_available
from app.services.github_publish import PublishError, publish_run_pull_request
from app.services.reviewer import write_review
from app.services.sandbox import SandboxResult, prepare_workspace, run_commands
from app.services.worktree import (
    IntegrationConflict,
    WorktreeError,
    commit_task,
    integrate_run,
    prepare_conflict_worktree,
    prepare_task_worktree,
)

ACTIVE_RUN_STATUSES = ("pending", "running", "paused", "blocked")
TERMINAL_TASK_STATUSES = ("passed", "cancelled")
SANDBOX_AGENT_KEYS = frozenset({"developer", "mobile_developer", "qa"})


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def run_progress(tasks: list[Task]) -> float:
    if not tasks:
        return 0.0
    passed = sum(1 for t in tasks if t.status == "passed")
    total = len(tasks)
    return round(100.0 * passed / total, 1)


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


def refresh_run_status(db: Session, run: WorkflowRun) -> None:
    tasks = run.tasks
    if any(t.status == "failed" for t in tasks):
        run.status = "failed"
        run.finished_at = run.finished_at or _utcnow()
        return
    if any(t.status == "blocked" for t in tasks):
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


def promote_ready_tasks(db: Session, run_id: str) -> int:
    run = _load_run(db, run_id)
    if not run:
        return 0
    template = db.get(WorkflowTemplate, run.template_key)
    nodes = (template.definition or {}).get("nodes") if template else []
    edges = _dependency_edges(nodes if isinstance(nodes, list) else [])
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


def start_run(db: Session, project_id: str, *, template_key: str = "new_web_api") -> WorkflowRun:
    project = db.scalar(
        select(Project)
        .options(selectinload(Project.profiles))
        .where(Project.id == project_id)
    )
    if not project:
        raise ValueError("not_found")
    if platform_cost_month(db) >= settings.monthly_platform_warn_eur:
        raise ValueError("platform_month_limit")
    if project.status not in ("planned", "building"):
        raise ValueError("project_not_planned")
    active = db.scalar(
        select(WorkflowRun)
        .where(WorkflowRun.project_id == project_id, WorkflowRun.status.in_(ACTIVE_RUN_STATUSES))
        .limit(1)
    )
    if active:
        raise ValueError("run_already_active")

    template = db.get(WorkflowTemplate, template_key)
    if not template:
        raise ValueError("template_not_found")

    version = db.scalar(
        select(RequirementVersion)
        .where(
            RequirementVersion.project_id == project_id,
            RequirementVersion.status == "approved",
        )
        .order_by(RequirementVersion.number.desc())
        .limit(1)
    )
    if not version:
        raise ValueError("no_approved_requirements")

    profile_keys = {p.profile_key for p in project.profiles}
    required_profiles = set(template.profile_keys or [])
    if not required_profiles.issubset(profile_keys):
        raise ValueError("missing_profiles")

    nodes = template.definition.get("nodes", [])
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("empty_template")

    run = WorkflowRun(
        project_id=project_id,
        template_key=template_key,
        requirement_version_id=version.id,
        status="pending",
        started_at=_utcnow(),
    )
    db.add(run)
    db.flush()

    key_to_task: dict[str, Task] = {}
    for index, node in enumerate(nodes):
        if not isinstance(node, dict):
            continue
        task = Task(
            run_id=run.id,
            key=str(node["key"]),
            title=str(node.get("title") or node["key"]),
            agent_key=str(node["agent_key"]),
            status="pending",
            ownership_globs=list(node.get("ownership_globs") or []),
            sort_order=index,
        )
        db.add(task)
        db.flush()
        key_to_task[task.key] = task

    for node in nodes:
        if not isinstance(node, dict):
            continue
        task = key_to_task.get(str(node["key"]))
        if not task:
            continue
        for dep_key in node.get("depends_on") or []:
            dep_task = key_to_task.get(str(dep_key))
            if dep_task:
                db.add(
                    TaskDependency(task_id=task.id, depends_on_task_id=dep_task.id)
                )

    project.status = "building"
    db.add(
        AuditEvent(
            project_id=project_id,
            actor_type="user",
            actor_id="owner",
            action="factory.run_started",
            entity_type="workflow_run",
            entity_id=run.id,
            payload_redacted={"template_key": template_key},
        )
    )
    db.flush()
    promote_ready_tasks(db, run.id)
    db.refresh(run)
    return run


def _open_gate_type(db: Session, run: WorkflowRun) -> str | None:
    held = _gated_task_keys(db, run)
    if not held:
        return None
    template = db.get(WorkflowTemplate, run.template_key)
    gates = (template.definition or {}).get("gates") if template else []
    if not isinstance(gates, list):
        return None
    for gate in gates:
        if isinstance(gate, dict) and str(gate.get("after") or "") in held:
            return str(gate.get("approval_type") or "") or None
    return None


def run_to_dict(db: Session, run: WorkflowRun) -> dict:
    available, _ = docker_available()
    tasks = sorted(run.tasks, key=lambda t: t.sort_order)
    binding = db.get(RepositoryBinding, run.project_id)
    project = db.get(Project, run.project_id)
    limit = "ok"
    budget = float(project.budget_eur) if project else 0.0
    if project:
        from app.services.cost import project_budget_snapshot

        snap = project_budget_snapshot(db, project)
        limit = str(snap["limit_state"])
        budget = float(snap["budget_eur"])
    return {
        "id": run.id,
        "project_id": run.project_id,
        "template_key": run.template_key,
        "requirement_version_id": run.requirement_version_id,
        "status": run.status,
        "progress_percent": run_progress(tasks),
        "tasks": tasks,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "created_at": run.created_at,
        "docker_available": available,
        "open_gate": _open_gate_type(db, run),
        "pull_request_url": binding.pull_request_url if binding else None,
        "cost_actual_eur": float(sum(float(item.actual_eur or 0) for item in tasks)),
        "cost_reserved_eur": float(
            sum(
                float(item.reserved_eur or 0)
                for item in tasks
                if item.status in ("running", "blocked")
            )
        ),
        "budget_eur": budget,
        "limit_state": limit,
    }


def _mark_run_succeeded(db: Session, run: WorkflowRun) -> None:
    if run.status != "succeeded":
        return
    project = db.get(Project, run.project_id)
    if project:
        project.status = "planned"
    already = db.scalar(
        select(AuditEvent.id).where(
            AuditEvent.entity_id == run.id,
            AuditEvent.action == "factory.run_succeeded",
        )
    )
    if already:
        return
    db.add(
        AuditEvent(
            project_id=run.project_id,
            actor_type="engine",
            actor_id="factory",
            action="factory.run_succeeded",
            entity_type="workflow_run",
            entity_id=run.id,
        )
    )


def on_task_finished(db: Session, task_id: str) -> None:
    task = db.get(Task, task_id)
    if not task:
        return
    run = _load_run(db, task.run_id)
    if not run:
        return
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


def _record_sandbox_result(db: Session, run: WorkflowRun, task: Task, result: SandboxResult) -> None:
    command = " ".join(result.command)
    body = (
        f"image: {result.image}\n"
        f"command: {command}\n"
        f"exit_code: {result.exit_code}\n"
        f"duration_seconds: {result.duration_seconds:.1f}\n\n"
        f"--- stdout ---\n{result.stdout}\n\n--- stderr ---\n{result.stderr}\n"
    )
    db.add(
        Artifact(
            project_id=run.project_id,
            version_id=run.requirement_version_id,
            task_id=task.id,
            type="test_report",
            title=f"Sandbox {task.key}: {command}",
            body=body[:200_000],
        )
    )
    from app.services.timeline import record_tool_call

    record_tool_call(
        db,
        task_id=task.id,
        tool_name="run_sandbox",
        request=f"{result.image} {command}",
        result=body[:4000],
        exit_code=result.exit_code,
    )


def _run_sandbox_task(db: Session, run: WorkflowRun, task: Task, *, feedback: str | None = None) -> None:
    ok, message = docker_available()
    if not ok:
        task.status = "blocked"
        task.last_error = f"sandbox_unavailable: {message}"
        task.finished_at = _utcnow()
        run.status = "blocked"
        db.add(
            AuditEvent(
                project_id=run.project_id,
                actor_type="engine",
                actor_id="worker",
                action="task.blocked",
                entity_type="task",
                entity_id=task.id,
                payload_redacted={"reason": "sandbox_unavailable"},
            )
        )
        return

    project = db.get(Project, run.project_id)
    work_root = None
    if task.agent_key in ("developer", "qa") and project:
        try:
            work_root = prepare_task_worktree(db, project, run, task)
        except WorktreeError as exc:
            task.status = "failed"
            task.last_error = str(exc)[:2000]
            task.finished_at = _utcnow()
            run.status = "failed"
            run.finished_at = _utcnow()
            return

    if task.agent_key == "developer":
        if not project:
            task.status = "failed"
            task.last_error = "Project not found"
            task.finished_at = _utcnow()
            run.status = "failed"
            return
        try:
            summary = write_implementation(
                db, project=project, task=task, feedback=feedback, root=work_root
            )
        except (gateway.GatewayError, ValueError, json.JSONDecodeError) as exc:
            message = exc.message if isinstance(exc, gateway.GatewayError) else str(exc)
            task.status = "failed"
            task.last_error = message[:2000]
            task.finished_at = _utcnow()
            run.status = "failed"
            run.finished_at = _utcnow()
            return
        db.add(
            Artifact(
                project_id=run.project_id,
                version_id=run.requirement_version_id,
                task_id=task.id,
                type="implementation",
                title=f"Implementation {task.key}",
                body=summary,
            )
        )

    if task.key == "integrate_fix":
        try:
            _run_profile_tests(db, run, task, work_root)
        except (WorktreeError, RuntimeError) as exc:
            task.status = "failed"
            task.last_error = str(exc)[:2000]
            task.finished_at = _utcnow()
            run.status = "failed"
            run.finished_at = _utcnow()
            return
    else:
        image, workdir, commands = prepare_workspace(run.project_id, task.key, work_root)
        try:
            result = run_commands(
                project_id=run.project_id,
                image=image,
                workdir=workdir,
                commands=commands,
                host_root=work_root,
            )
        except RuntimeError as exc:
            task.status = "blocked"
            task.last_error = str(exc)
            task.finished_at = _utcnow()
            run.status = "blocked"
            return
        _record_sandbox_result(db, run, task, result)
        if result.exit_code != 0:
            detail = (result.stderr or result.stdout or "sandbox command failed").strip()
            task.status = "failed"
            task.last_error = detail[:2000]
            task.finished_at = _utcnow()
            run.status = "failed"
            run.finished_at = _utcnow()
            return

    if work_root is not None:
        try:
            commit_task(work_root, task)
        except WorktreeError as exc:
            task.status = "failed"
            task.last_error = str(exc)[:2000]
            task.finished_at = _utcnow()
            run.status = "failed"
            run.finished_at = _utcnow()
            return

    task.status = "passed"
    task.finished_at = _utcnow()
    on_task_finished(db, task.id)


def resume_after_gate(db: Session, task_id: str) -> None:
    """Continue downstream tasks after the Product Owner approves a gate."""
    db.flush()
    task = db.get(Task, task_id)
    if not task:
        return
    run = db.get(WorkflowRun, task.run_id)
    if run and run.status == "blocked":
        run.status = "running"
        run.finished_at = None
    promote_ready_tasks(db, task.run_id)
    if run:
        _mark_run_succeeded(db, run)


def reject_architecture_gate(db: Session, task_id: str, notes: str | None) -> None:
    """Send the API contract task back to the architect with the rejection notes."""
    _requeue_gated_task(
        db,
        task_id,
        notes,
        default_reason="Rejected: revise the API contract",
    )


def reject_review_gate(db: Session, task_id: str, notes: str | None) -> None:
    """Send the review task back to the reviewer with the rejection notes."""
    _requeue_gated_task(
        db,
        task_id,
        notes,
        default_reason="Rejected: revise the code review",
    )


def _requeue_gated_task(db: Session, task_id: str, notes: str | None, *, default_reason: str) -> None:
    task = db.get(Task, task_id)
    if not task:
        return
    task.status = "ready"
    task.finished_at = None
    task.last_error = f"Rejected: {notes.strip()}" if notes and notes.strip() else default_reason
    if not _has_pending_job(db, task.id):
        enqueue_execute_task(db, task)
    run = db.get(WorkflowRun, task.run_id)
    if run:
        run.status = "running"
        run.finished_at = None
        project = db.get(Project, run.project_id)
        if project:
            project.status = "building"


def _run_architect_task(db: Session, run: WorkflowRun, task: Task, *, feedback: str | None) -> None:
    from app.services.requirements_helpers import load_version

    version = load_version(db, run.requirement_version_id) if run.requirement_version_id else None
    project = db.get(Project, run.project_id)
    if not version or not project:
        task.status = "failed"
        task.last_error = "Approved requirements were not found"
        task.finished_at = _utcnow()
        run.status = "failed"
        run.finished_at = _utcnow()
        return
    try:
        root = prepare_task_worktree(db, project, run, task)
        contract = write_contract(db, project=project, version=version, feedback=feedback, root=root)
        commit_task(root, task)
    except (gateway.GatewayError, ValueError, json.JSONDecodeError, WorktreeError) as exc:
        message = exc.message if isinstance(exc, gateway.GatewayError) else str(exc)
        task.status = "failed"
        task.last_error = message[:2000]
        task.finished_at = _utcnow()
        run.status = "failed"
        run.finished_at = _utcnow()
        return

    db.add(
        Artifact(
            project_id=run.project_id,
            version_id=run.requirement_version_id,
            task_id=task.id,
            type="openapi",
            title="OpenAPI contract",
            body=contract["openapi_text"],
        )
    )
    db.add(
        Artifact(
            project_id=run.project_id,
            version_id=run.requirement_version_id,
            task_id=task.id,
            type="adr",
            title="ADR: API contract",
            body=contract["adr"],
        )
    )
    already_open = db.scalar(
        select(Approval.id).where(
            Approval.task_id == task.id,
            Approval.type == "architecture",
            Approval.status == "open",
        )
    )
    if not already_open:
        db.add(
            Approval(
                project_id=run.project_id,
                requirement_version_id=run.requirement_version_id,
                task_id=task.id,
                type="architecture",
                status="open",
                notes=contract["summary"],
            )
        )
        notify_once(
            db,
            project_id=run.project_id,
            type=f"approval.architecture.{task.id[:8]}",
            title="Architecture approval needed",
            body="The API contract is waiting for your approval.",
        )
    db.add(
        AuditEvent(
            project_id=run.project_id,
            actor_type="agent",
            actor_id="architect",
            action="architecture.submitted",
            entity_type="task",
            entity_id=task.id,
        )
    )
    task.status = "passed"
    task.finished_at = _utcnow()
    db.flush()
    on_task_finished(db, task.id)


def _run_profile_tests(db: Session, run: WorkflowRun, task: Task, root) -> None:
    """Run each profile test command on the integrated tree before review."""
    for key in ("database", "api_impl", "web_impl"):
        image, workdir, commands = prepare_workspace(run.project_id, key, root)
        result = run_commands(
            project_id=run.project_id,
            image=image,
            workdir=workdir,
            commands=commands,
            host_root=root,
        )
        _record_sandbox_result(db, run, task, result)
        if result.exit_code != 0:
            detail = (result.stderr or result.stdout or f"{key} tests failed").strip()
            raise WorktreeError(f"{key} tests failed: {detail[:500]}")


def _open_conflict_task(
    db: Session,
    project: Project,
    run: WorkflowRun,
    review: Task,
    conflict: IntegrationConflict,
) -> None:
    """Stop integration and open a developer task limited to the conflicting files."""
    fix = next((item for item in run.tasks if item.key == "integrate_fix"), None)
    if fix is None:
        fix = Task(
            run_id=run.id,
            key="integrate_fix",
            title=f"Resolve conflict in {conflict.task_key}",
            agent_key="developer",
            status="ready",
            ownership_globs=list(conflict.files),
            sort_order=max((item.sort_order for item in run.tasks), default=0) + 1,
        )
        db.add(fix)
        db.flush()
        run.tasks.append(fix)
    else:
        fix.title = f"Resolve conflict in {conflict.task_key}"
        fix.ownership_globs = list(conflict.files)
        fix.status = "ready"
        fix.finished_at = None
        fix.last_error = str(conflict)[:2000]
    try:
        prepare_conflict_worktree(db, project, run, fix, conflict.task_key)
    except WorktreeError as exc:
        review.status = "failed"
        review.last_error = str(exc)[:2000]
        review.finished_at = _utcnow()
        run.status = "failed"
        run.finished_at = _utcnow()
        return
    if not _has_pending_job(db, fix.id):
        enqueue_execute_task(db, fix)
    review.status = "blocked"
    review.last_error = str(conflict)[:2000]
    review.finished_at = None
    run.status = "blocked"
    run.finished_at = None
    db.add(
        AuditEvent(
            project_id=run.project_id,
            actor_type="engine",
            actor_id="integrator",
            action="integrate.conflict",
            entity_type="task",
            entity_id=fix.id,
            payload_redacted={"task_key": conflict.task_key, "files": conflict.files},
        )
    )


def _run_reviewer_task(db: Session, run: WorkflowRun, task: Task, *, feedback: str | None) -> None:
    project = db.get(Project, run.project_id)
    if not project:
        task.status = "failed"
        task.last_error = "Project not found"
        task.finished_at = _utcnow()
        run.status = "failed"
        run.finished_at = _utcnow()
        return
    try:
        integrated = integrate_run(db, project, run)
        _run_profile_tests(db, run, task, integrated)
        review = write_review(
            db, project=project, run=run, task=task, feedback=feedback, root=integrated
        )
    except IntegrationConflict as exc:
        _open_conflict_task(db, project, run, task, exc)
        return
    except (gateway.GatewayError, ValueError, json.JSONDecodeError, WorktreeError, RuntimeError) as exc:
        message = exc.message if isinstance(exc, gateway.GatewayError) else str(exc)
        task.status = "failed"
        task.last_error = message[:2000]
        task.finished_at = _utcnow()
        run.status = "failed"
        run.finished_at = _utcnow()
        return

    db.add(
        Artifact(
            project_id=run.project_id,
            version_id=run.requirement_version_id,
            task_id=task.id,
            type="review",
            title=f"Code review ({review['verdict']})",
            body=review["markdown"],
        )
    )
    try:
        binding = publish_run_pull_request(db, run)
        pr_url = binding.pull_request_url
    except PublishError as exc:
        task.status = "failed"
        task.last_error = str(exc)[:2000]
        task.finished_at = _utcnow()
        run.status = "failed"
        run.finished_at = _utcnow()
        return

    already_open = db.scalar(
        select(Approval.id).where(
            Approval.task_id == task.id,
            Approval.type == "merge",
            Approval.status == "open",
        )
    )
    if not already_open:
        db.add(
            Approval(
                project_id=run.project_id,
                requirement_version_id=run.requirement_version_id,
                task_id=task.id,
                type="merge",
                status="open",
                notes=f"{review['verdict']}: {review['summary']}"[:2000],
            )
        )
        notify_once(
            db,
            project_id=run.project_id,
            type=f"approval.merge.{task.id[:8]}",
            title="Merge approval needed",
            body=f"Code review is waiting. Pull request: {pr_url or 'opened into develop'}.",
        )

    db.add(
        AuditEvent(
            project_id=run.project_id,
            actor_type="agent",
            actor_id="reviewer",
            action="review.submitted",
            entity_type="task",
            entity_id=task.id,
            payload_redacted={"verdict": review["verdict"]},
        )
    )
    task.status = "passed"
    task.finished_at = _utcnow()
    db.flush()
    on_task_finished(db, task.id)


def execute_task_stub(db: Session, task_id: str) -> bool:
    """Run one task. Returns False when the task is not runnable yet (job should stay queued)."""
    task = db.get(Task, task_id)
    if not task:
        return True
    if task.status == "pending":
        task.status = "ready"
    if task.status not in ("ready", "running"):
        return False
    run = db.get(WorkflowRun, task.run_id)
    if not run:
        return True

    project = db.get(Project, run.project_id)
    if project and not reserve_task(db, project, task):
        task.status = "paused"
        task.finished_at = None
        run.status = "paused"
        run.finished_at = None
        return True

    feedback = task.last_error
    task.status = "running"
    task.started_at = task.started_at or _utcnow()
    task.last_error = None

    if task.agent_key in SANDBOX_AGENT_KEYS:
        _run_sandbox_task(db, run, task, feedback=feedback)
    elif task.agent_key == "architect":
        _run_architect_task(db, run, task, feedback=feedback)
    elif task.agent_key == "reviewer":
        _run_reviewer_task(db, run, task, feedback=feedback)
    else:
        task.status = "passed"
        task.finished_at = _utcnow()
        on_task_finished(db, task.id)

    if task.status in ("passed", "failed", "cancelled"):
        settle_task(db, task)
    if task.status == "failed":
        notify_once(
            db,
            project_id=run.project_id,
            type=f"task.failed.{task.id[:8]}",
            title=f"Task failed: {task.key}",
            body=(task.last_error or "The task failed.")[:500],
        )
    elif task.status == "blocked":
        notify_once(
            db,
            project_id=run.project_id,
            type=f"task.blocked.{task.id[:8]}",
            title=f"Task blocked: {task.key}",
            body=(task.last_error or "The task is blocked.")[:500],
        )
    elif task.status == "paused":
        notify_once(
            db,
            project_id=run.project_id,
            type=f"task.paused.{task.id[:8]}",
            title=f"Task paused: {task.key}",
            body=(task.last_error or "The task is paused.")[:500],
        )
    return True