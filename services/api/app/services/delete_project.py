"""Delete a project and the local, Docker, and repository leftovers that belong to it."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.models.tables import (
    Approval,
    Artifact,
    AuditEvent,
    Checkpoint,
    CostReservation,
    Job,
    MemoryItem,
    Notification,
    NotificationInvestigation,
    NotificationMessage,
    Project,
    ProjectProfile,
    RepositoryBinding,
    RequirementItem,
    RequirementMessage,
    RequirementVersion,
    Task,
    TaskDependency,
    ToolCall,
    UsageRecord,
    WorkflowRun,
)
from app.orchestration.common import ACTIVE_RUN_STATUSES, _utcnow
from app.services.docker_status import docker_env, docker_executable
from app.services.github_publish import PublishError, _gh
from app.services.sandbox import WORKSPACES_ROOT
from app.services.worktree import REPOS_ROOT, WORKTREES_ROOT

_DATA_MARKERS = ("data/repos/", "data/worktrees/", "data/workspaces/", "data\\repos\\", "data\\worktrees\\", "data\\workspaces\\")


class DeleteProjectError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def delete_project(db: Session, project_id: str) -> dict:
    project = db.scalar(
        select(Project).options(selectinload(Project.profiles)).where(Project.id == project_id)
    )
    if not project:
        raise DeleteProjectError("not_found", "Project not found")

    binding = db.get(RepositoryBinding, project_id)
    github_owner = binding.github_owner if binding else None
    github_repo = binding.github_repo if binding else None
    origin = (binding.origin or "created") if binding else "created"
    connected = origin == "connected" or (origin == "uploaded" and not github_repo)

    _cancel_active_runs(db, project_id)
    db.flush()
    from app.services.preview import stop_preview

    stop_preview(project_id)
    stopped = _stop_project_containers(project_id)
    _remove_project_files(project_id)
    if connected:
        github_deleted, github_detail = False, (
            f"Connected GitHub repo {github_owner}/{github_repo} was left in place."
            if github_repo
            else None
        )
    else:
        github_deleted, github_detail = _delete_github_repo(github_owner, github_repo)
    _delete_project_rows(db, project_id)
    db.add(
        AuditEvent(
            project_id=project_id,
            actor_type="user",
            actor_id="owner",
            action="project.deleted",
            entity_type="project",
            entity_id=project_id,
            payload_redacted={
                "name": project.name,
                "github_repo": f"{github_owner}/{github_repo}" if github_repo else None,
                "github_deleted": github_deleted,
                "containers_stopped": stopped,
            },
        )
    )
    db.commit()
    return {
        "id": project_id,
        "deleted": True,
        "github_repo_deleted": github_deleted,
        "containers_stopped": stopped,
        "detail": github_detail,
    }


def _cancel_active_runs(db: Session, project_id: str) -> None:
    runs = db.scalars(
        select(WorkflowRun)
        .options(selectinload(WorkflowRun.tasks))
        .where(WorkflowRun.project_id == project_id, WorkflowRun.status.in_(ACTIVE_RUN_STATUSES))
    ).all()
    now = _utcnow()
    for run in runs:
        run.status = "cancelled"
        run.finished_at = now
        for task in run.tasks:
            if task.status not in ("passed", "cancelled"):
                task.status = "cancelled"
                task.finished_at = now
        jobs = db.scalars(
            select(Job).where(Job.run_id == run.id, Job.status.in_(("pending", "running", "locked")))
        ).all()
        for job in jobs:
            job.status = "cancelled"
            job.finished_at = now


def _stop_project_containers(project_id: str) -> int:
    exe = docker_executable()
    if not exe:
        return 0
    ids = set(_docker_ids(exe, ["ps", "-aq", "--filter", f"label=appforge.project_id={project_id}"]))
    ids.update(_containers_mounted_for_project(exe, project_id))
    stopped = 0
    for container_id in ids:
        result = subprocess.run(
            [exe, "rm", "-f", container_id],
            capture_output=True,
            text=True,
            timeout=30,
            env=docker_env(),
            check=False,
        )
        if result.returncode == 0:
            stopped += 1
    return stopped


def _docker_ids(exe: str, args: list[str]) -> list[str]:
    result = subprocess.run(
        [exe, *args],
        capture_output=True,
        text=True,
        timeout=20,
        env=docker_env(),
        check=False,
    )
    if result.returncode != 0:
        return []
    return [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]


def _containers_mounted_for_project(exe: str, project_id: str) -> set[str]:
    ids = _docker_ids(exe, ["ps", "-aq"])
    matched: set[str] = set()
    for container_id in ids:
        inspect = subprocess.run(
            [exe, "inspect", container_id],
            capture_output=True,
            text=True,
            timeout=20,
            env=docker_env(),
            check=False,
        )
        if inspect.returncode != 0:
            continue
        try:
            payload = json.loads(inspect.stdout or "[]")
        except json.JSONDecodeError:
            continue
        blob = json.dumps(payload).replace("\\", "/")
        if project_id in blob and any(marker.replace("\\", "/") in blob for marker in _DATA_MARKERS):
            matched.add(container_id)
    return matched


def _remove_project_files(project_id: str) -> None:
    repo = REPOS_ROOT / project_id
    if repo.is_dir():
        subprocess.run(
            ["git", "worktree", "prune"],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    for path in (WORKTREES_ROOT / project_id, WORKSPACES_ROOT / project_id, repo):
        _rmtree(path)


def _rmtree(path: Path) -> None:
    if not path.exists():
        return

    def _onerror(func, target, _exc):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    shutil.rmtree(path, onerror=_onerror)
    if path.exists():
        raise OSError(f"Could not remove {path}")


def _delete_github_repo(owner: str | None, repo: str | None) -> tuple[bool, str | None]:
    if not owner or not repo:
        return False, None
    try:
        _gh(["repo", "delete", f"{owner}/{repo}", "--yes"])
        return True, None
    except PublishError as exc:
        return False, f"Local project data was deleted, but GitHub repo {owner}/{repo} remains: {exc}"


def _delete_project_rows(db: Session, project_id: str) -> None:
    run_ids = list(db.scalars(select(WorkflowRun.id).where(WorkflowRun.project_id == project_id)))
    task_ids = list(db.scalars(select(Task.id).where(Task.run_id.in_(run_ids)))) if run_ids else []
    version_ids = list(
        db.scalars(select(RequirementVersion.id).where(RequirementVersion.project_id == project_id))
    )

    if task_ids:
        db.execute(delete(ToolCall).where(ToolCall.task_id.in_(task_ids)))
        db.execute(delete(Checkpoint).where(Checkpoint.task_id.in_(task_ids)))
        db.execute(delete(TaskDependency).where(TaskDependency.task_id.in_(task_ids)))
        db.execute(delete(TaskDependency).where(TaskDependency.depends_on_task_id.in_(task_ids)))
        db.execute(delete(CostReservation).where(CostReservation.task_id.in_(task_ids)))
        db.execute(delete(Job).where(Job.task_id.in_(task_ids)))
    if run_ids:
        db.execute(delete(Job).where(Job.run_id.in_(run_ids)))
        db.execute(delete(Task).where(Task.run_id.in_(run_ids)))
        db.execute(delete(WorkflowRun).where(WorkflowRun.id.in_(run_ids)))
    leftover_jobs = [
        job.id
        for job in db.scalars(select(Job)).all()
        if isinstance(job.payload, dict) and job.payload.get("project_id") == project_id
    ]
    if leftover_jobs:
        db.execute(delete(Job).where(Job.id.in_(leftover_jobs)))

    db.execute(delete(CostReservation).where(CostReservation.project_id == project_id))
    db.execute(delete(Artifact).where(Artifact.project_id == project_id))
    db.execute(delete(Approval).where(Approval.project_id == project_id))
    if version_ids:
        db.execute(delete(RequirementItem).where(RequirementItem.version_id.in_(version_ids)))
        db.execute(delete(RequirementMessage).where(RequirementMessage.version_id.in_(version_ids)))
        db.execute(delete(RequirementVersion).where(RequirementVersion.id.in_(version_ids)))
    notification_ids = list(db.scalars(select(Notification.id).where(Notification.project_id == project_id)).all())
    if notification_ids:
        db.execute(delete(NotificationMessage).where(NotificationMessage.notification_id.in_(notification_ids)))
        db.execute(delete(NotificationInvestigation).where(NotificationInvestigation.notification_id.in_(notification_ids)))
    db.execute(delete(Notification).where(Notification.project_id == project_id))
    db.execute(delete(MemoryItem).where(MemoryItem.scope == "project", MemoryItem.scope_id == project_id))
    db.execute(delete(UsageRecord).where(UsageRecord.project_id == project_id))
    from app.models.tables import MaintenanceTicket, TicketMessage

    ticket_ids = list(db.scalars(select(MaintenanceTicket.id).where(MaintenanceTicket.project_id == project_id)).all())
    if ticket_ids:
        db.execute(delete(TicketMessage).where(TicketMessage.ticket_id.in_(ticket_ids)))
    db.execute(delete(MaintenanceTicket).where(MaintenanceTicket.project_id == project_id))
    db.execute(delete(RepositoryBinding).where(RepositoryBinding.project_id == project_id))
    db.execute(delete(ProjectProfile).where(ProjectProfile.project_id == project_id))
    db.execute(delete(AuditEvent).where(AuditEvent.project_id == project_id))
    db.execute(delete(Project).where(Project.id == project_id))
    db.expire_all()
