from __future__ import annotations

import json
from datetime import timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Approval, Artifact, AuditEvent, MaintenanceTicket, Project, Task, WorkflowRun
from app.orchestration.common import (
    SANDBOX_AGENT_KEYS,
    _has_pending_job,
    _load_run,
    _utcnow,
    enqueue_execute_task,
)
from app.orchestration.failures import (
    _ARCHITECT_KEYS,
    _open_defect,
    cancel_architect_defects,
    handle_task_failure,
    on_task_finished,
)
from app.orchestration.gates import promote_ready_tasks, refresh_run_status
from app.orchestration.runs import _mark_run_succeeded
from app.orchestration.support import (
    _checkpoint_ready,
    _mobile_profile_key,
    _mobile_target,
    _runtime_seconds,
    _save_checkpoint,
)
from app.services import gateway
from app.services.architect import write_contract, write_screen_contract
from app.services.cost import notify_once, reserve_task, settle_task
from app.services.developer import write_implementation
from app.services.docker_status import docker_available
from app.services.github_publish import PublishError, publish_run_pull_request
from app.services.reviewer import write_review
from app.services.sandbox import SandboxResult, prepare_workspace, run_commands
from app.services.ticket_agent import apply_ticket
from app.services.worktree import (
    IntegrationConflict,
    WorktreeError,
    commit_task,
    integrate_run,
    prepare_conflict_worktree,
    prepare_task_worktree,
)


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
    if task.agent_key in ("developer", "mobile_developer", "qa") and project:
        try:
            work_root = prepare_task_worktree(db, project, run, task)
        except WorktreeError as exc:
            handle_task_failure(db, run, task, str(exc), command="git_worktree")
            return

    sandbox_preview = task.source_key or task.key
    if task.agent_key in ("developer", "mobile_developer") or sandbox_preview == "qa_change":
        if not project:
            task.status = "failed"
            task.last_error = "Project not found"
            task.finished_at = _utcnow()
            run.status = "failed"
            return
        if task.agent_key == "mobile_developer" and work_root is not None:
            from app.services.sandbox import scaffold_mobile_project

            try:
                scaffold_mobile_project(
                    work_root,
                    _mobile_target(db, run.project_id),
                    _mobile_profile_key(db, run.project_id),
                )
            except RuntimeError as exc:
                profile_key = _mobile_profile_key(db, run.project_id)
                command = "maui_scaffold" if profile_key == "mobile-maui" else "flutter_scaffold"
                handle_task_failure(db, run, task, str(exc), command=command)
                return
        if _checkpoint_ready(db, task, work_root):
            summary = "Resumed from checkpoint; implementation files were already written."
        else:
            try:
                summary = write_implementation(
                    db, project=project, task=task, feedback=feedback, root=work_root
                )
            except (gateway.GatewayError, ValueError, json.JSONDecodeError) as exc:
                message = exc.message if isinstance(exc, gateway.GatewayError) else str(exc)
                handle_task_failure(db, run, task, message, command="write_files")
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
        db.flush()
        if not _checkpoint_ready(db, task, work_root):
            _save_checkpoint(db, task, work_root)

    sandbox_key = task.source_key or task.key
    if task.key == "integrate_fix" or sandbox_key == "integrate_fix":
        try:
            _run_profile_tests(db, run, task, work_root)
        except (WorktreeError, RuntimeError) as exc:
            handle_task_failure(db, run, task, str(exc), command="profile_tests")
            return
    elif sandbox_key in ("change_impl", "qa_change"):
        try:
            _run_existing_tests(db, run, task, work_root)
        except (WorktreeError, RuntimeError) as exc:
            handle_task_failure(db, run, task, str(exc), command="existing_tests")
            return
    else:
        try:
            image, workdir, commands = prepare_workspace(
                run.project_id,
                sandbox_key,
                work_root,
                mobile_target=_mobile_target(db, run.project_id),
                mobile_profile=_mobile_profile_key(db, run.project_id),
            )
        except RuntimeError as exc:
            handle_task_failure(db, run, task, str(exc), command="prepare_workspace")
            return
        try:
            result = run_commands(
                project_id=run.project_id,
                image=image,
                workdir=workdir,
                commands=commands,
                host_root=work_root,
                timeout_seconds=_runtime_seconds(db, task),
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
            handle_task_failure(
                db,
                run,
                task,
                detail,
                command=" ".join(result.command),
                exit_code=result.exit_code,
            )
            return

    if work_root is not None:
        try:
            commit_task(work_root, task)
        except WorktreeError as exc:
            handle_task_failure(db, run, task, str(exc), command="git_commit")
            return

    _save_checkpoint(db, task, work_root)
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


def _run_repo_intel_task(db: Session, run: WorkflowRun, task: Task) -> None:
    from app.services.intelligence import store_intelligence

    project = db.get(Project, run.project_id)
    if not project:
        task.status = "failed"
        task.last_error = "Project not found"
        task.finished_at = _utcnow()
        run.status = "failed"
        return
    try:
        root = prepare_task_worktree(db, project, run, task)
        store_intelligence(db, project, root, task_id=task.id)
    except WorktreeError as exc:
        handle_task_failure(db, run, task, str(exc), command="git_worktree")
        return
    task.status = "passed"
    task.finished_at = _utcnow()
    db.flush()
    on_task_finished(db, task.id)


def _run_existing_tests(db: Session, run: WorkflowRun, task: Task, root) -> None:
    from app.services.sandbox import existing_test_targets

    if root is None:
        raise RuntimeError("Existing repository worktree is missing")
    targets = existing_test_targets(
        root,
        mobile_target=_mobile_target(db, run.project_id),
        mobile_profile=_mobile_profile_key(db, run.project_id),
    )
    if not targets:
        raise RuntimeError("No existing tests found in the connected repository")
    for image, workdir, commands in targets:
        result = run_commands(
            project_id=run.project_id,
            image=image,
            workdir=workdir,
            commands=commands,
            host_root=root,
            timeout_seconds=_runtime_seconds(db, task),
        )
        _record_sandbox_result(db, run, task, result)
        if result.exit_code != 0:
            detail = (result.stderr or result.stdout or "existing tests failed").strip()
            raise WorktreeError(detail[:1500])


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
    screen = task.key == "screen_contract"
    try:
        root = prepare_task_worktree(db, project, run, task)
        if screen:
            contract = write_screen_contract(
                db, project=project, version=version, feedback=feedback, root=root
            )
        else:
            contract = write_contract(db, project=project, version=version, feedback=feedback, root=root)
        commit_task(root, task)
    except (gateway.GatewayError, ValueError, json.JSONDecodeError, WorktreeError) as exc:
        message = exc.message if isinstance(exc, gateway.GatewayError) else str(exc)
        handle_task_failure(db, run, task, message, command="write_contract")
        return

    db.add(
        Artifact(
            project_id=run.project_id,
            version_id=run.requirement_version_id,
            task_id=task.id,
            type="screen_contract" if screen else "openapi",
            title="Screen contract" if screen else "OpenAPI contract",
            body=contract["screen_text"] if screen else contract["openapi_text"],
        )
    )
    db.add(
        Artifact(
            project_id=run.project_id,
            version_id=run.requirement_version_id,
            task_id=task.id,
            type="adr",
            title="ADR: screen contract" if screen else "ADR: API contract",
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
            body=(
                "The screen contract is waiting for your approval."
                if screen
                else "The API contract is waiting for your approval."
            ),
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
    db.flush()
    _save_checkpoint(db, task, root)
    task.status = "passed"
    task.finished_at = _utcnow()
    db.flush()
    on_task_finished(db, task.id)


def _run_profile_tests(db: Session, run: WorkflowRun, task: Task, root) -> None:
    """Run each profile test command on the integrated tree before review."""
    keys = [
        item.key
        for item in run.tasks
        if item.key in ("database", "api_impl", "web_impl", "mobile_impl", "change_impl")
    ]
    if "change_impl" in keys:
        _run_existing_tests(db, run, task, root)
        return
    for key in keys:
        image, workdir, commands = prepare_workspace(
            run.project_id,
            key,
            root,
            mobile_target=_mobile_target(db, run.project_id),
            mobile_profile=_mobile_profile_key(db, run.project_id),
        )
        result = run_commands(
            project_id=run.project_id,
            image=image,
            workdir=workdir,
            commands=commands,
            host_root=root,
            timeout_seconds=_runtime_seconds(db, task),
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
        from app.services.security_scan import run_dependency_scan, store_scan

        store_scan(db, run.project_id, run_dependency_scan(run.project_id, integrated))
        review = write_review(
            db, project=project, run=run, task=task, feedback=feedback, root=integrated
        )
    except IntegrationConflict as exc:
        _open_conflict_task(db, project, run, task, exc)
        return
    except (gateway.GatewayError, ValueError, json.JSONDecodeError, WorktreeError, RuntimeError) as exc:
        message = exc.message if isinstance(exc, gateway.GatewayError) else str(exc)
        handle_task_failure(db, run, task, message, command="review")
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
    if review["verdict"] != "approve":
        for owner_key in ("api_impl", "web_impl", "mobile_impl", "change_impl"):
            owner = next((item for item in run.tasks if item.key == owner_key), None)
            if owner:
                _open_defect(db, run, owner, review["markdown"])
        task.status = "blocked"
        task.last_error = f"review_changes: {review['summary']}"[:2000]
        task.finished_at = None
        settle_task(db, task)
        run.status = "running"
        run.finished_at = None
        notify_once(
            db,
            project_id=run.project_id,
            type=f"review.changes.{task.id[:8]}",
            title="Review requested changes",
            body=review["summary"][:500],
        )
        return
    if run.ticket_id:
        task.status = "passed"
        task.finished_at = _utcnow()
        run.status = "succeeded"
        run.finished_at = _utcnow()
        db.flush()
        on_task_finished(db, task.id)
        return
    try:
        binding = publish_run_pull_request(db, run)
        pr_url = binding.pull_request_url
    except PublishError as exc:
        handle_task_failure(db, run, task, str(exc), command="open_pull_request")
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


def _run_ticket_agent_task(db: Session, run: WorkflowRun, task: Task) -> None:
    project = db.get(Project, run.project_id)
    ticket = db.get(MaintenanceTicket, run.ticket_id) if run.ticket_id else None
    if project is None or ticket is None:
        task.status = "failed"
        task.last_error = "Ticket not found"
        task.finished_at = _utcnow()
        run.status = "failed"
        return
    try:
        summary = apply_ticket(db, project, ticket, task)
    except (gateway.GatewayError, ValueError, json.JSONDecodeError, WorktreeError, RuntimeError) as exc:
        message = exc.message if isinstance(exc, gateway.GatewayError) else str(exc)
        handle_task_failure(db, run, task, message, command="ticket_apply")
        return
    db.add(
        Artifact(
            project_id=run.project_id,
            task_id=task.id,
            type="implementation",
            title=f"Ticket agent {ticket.title}",
            body=summary,
        )
    )
    task.status = "passed"
    task.finished_at = _utcnow()
    run.status = "succeeded"
    run.finished_at = _utcnow()
    db.flush()
    try:
        from app.services.worktree import ensure_project_repo, release_ticket_worktree

        release_ticket_worktree(ensure_project_repo(db, project), project.id, run.id, task.key)
    except WorktreeError:
        pass
    if ticket.branch:
        from app.services.maintenance import MaintenanceError, publish_ticket_branch, refresh_running_preview

        try:
            publish_ticket_branch(db, project, ticket.branch)
        except MaintenanceError:
            pass
        try:
            refresh_running_preview(db, project, ticket.branch)
        except MaintenanceError:
            pass
    on_task_finished(db, task.id)


def execute_task_stub(db: Session, task_id: str) -> bool:
    """Run one task. Returns False when the task is not runnable yet (job should stay queued)."""
    task = db.get(Task, task_id)
    if not task:
        return True
    run = db.get(WorkflowRun, task.run_id)
    if not run:
        return True
    if run.status == "cancelled" or task.status == "cancelled":
        if task.status not in ("passed", "cancelled"):
            task.status = "cancelled"
            task.finished_at = _utcnow()
            settle_task(db, task)
        return True
    if run.status == "paused" and task.status != "running":
        return False
    if task.status == "pending":
        task.status = "ready"
    if task.status not in ("ready", "running"):
        return False

    if task.source_key in _ARCHITECT_KEYS:
        cancel_architect_defects(db, run, task.source_key)
        original = next((item for item in run.tasks if item.key == task.source_key), None)
        if original and original.status == "blocked":
            original.status = "ready"
            original.finished_at = None
            if not _has_pending_job(db, original.id):
                enqueue_execute_task(db, original)
            run.status = "running"
            run.finished_at = None
        settle_task(db, task)
        loaded = _load_run(db, run.id)
        if loaded:
            refresh_run_status(db, loaded)
        return True

    if task.started_at:
        started = task.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        if (_utcnow() - started).total_seconds() > _runtime_seconds(db, task):
            task.status = "blocked"
            task.last_error = "max_runtime_minutes exceeded"
            task.finished_at = _utcnow()
            settle_task(db, task)
            run.status = "blocked"
            return True

    project = db.get(Project, run.project_id)
    if project and not reserve_task(db, project, task):
        task.status = "paused"
        task.finished_at = None
        run.status = "paused"
        run.finished_at = None
        return True

    feedback = task.instruction or task.last_error
    task.status = "running"
    task.started_at = task.started_at or _utcnow()
    task.last_error = None

    if task.key == "repo_intel":
        _run_repo_intel_task(db, run, task)
    elif task.agent_key in SANDBOX_AGENT_KEYS:
        _run_sandbox_task(db, run, task, feedback=feedback)
    elif task.agent_key == "architect":
        _run_architect_task(db, run, task, feedback=feedback)
    elif task.agent_key == "reviewer":
        _run_reviewer_task(db, run, task, feedback=feedback)
    elif task.agent_key == "ticket_agent":
        _run_ticket_agent_task(db, run, task)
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
    db.refresh(run)
    if run.status == "cancelled" and task.status not in ("passed", "cancelled"):
        task.status = "cancelled"
        task.finished_at = _utcnow()
        settle_task(db, task)
    elif run.status != "paused":
        loaded = _load_run(db, run.id)
        if loaded:
            refresh_run_status(db, loaded)
    return True
