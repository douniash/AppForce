from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import AgentDefinition, Artifact, Task
from app.services.timeline import record_checkpoint
from app.services.worktree import head_sha


def _signature(command: str, detail: str, exit_code: int | None) -> str:
    first = ""
    for line in (detail or "").splitlines():
        if line.strip():
            first = line.strip()
            break
    return f"{command}|{exit_code}|{first}"[:500]


def _mobile_profile_row(db: Session, project_id: str):
    from app.models.tables import ProjectProfile

    rows = db.scalars(
        select(ProjectProfile).where(ProjectProfile.project_id == project_id)
    ).all()
    by_key = {row.profile_key: row for row in rows}
    return by_key.get("mobile-flutter") or by_key.get("mobile-maui")


def _mobile_profile_key(db: Session, project_id: str) -> str | None:
    row = _mobile_profile_row(db, project_id)
    return row.profile_key if row else None


def _mobile_target(db: Session, project_id: str) -> str | None:
    row = _mobile_profile_row(db, project_id)
    return row.target if row else None


def _runtime_seconds(db: Session, task: Task) -> int:
    agent = db.get(AgentDefinition, task.agent_key)
    minutes = int(agent.max_runtime_minutes) if agent and agent.max_runtime_minutes else 15
    return max(60, minutes * 60)


def _save_checkpoint(db: Session, task: Task, work_root) -> None:
    sha = head_sha(work_root) if work_root is not None else None
    artifacts = db.scalars(select(Artifact.id).where(Artifact.task_id == task.id)).all()
    row = record_checkpoint(db, task.id, sha, [str(item) for item in artifacts])
    task.checkpoint_id = row.id


def _checkpoint_ready(db: Session, task: Task, work_root) -> bool:
    if not task.checkpoint_id or work_root is None:
        return False
    from app.models.tables import Checkpoint

    checkpoint = db.get(Checkpoint, task.checkpoint_id)
    if not checkpoint or not checkpoint.git_sha:
        return False
    return head_sha(work_root) == checkpoint.git_sha
