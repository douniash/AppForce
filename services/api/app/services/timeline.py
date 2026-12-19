"""Task timeline: tool calls, checkpoints, tests, model usage. Secrets are redacted."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.tables import Artifact, Checkpoint, Task, ToolCall, UsageRecord

_SECRET = re.compile(
    r"(sk-ant-[A-Za-z0-9_\-]+|ghp_[A-Za-z0-9]+|github_pat_[A-Za-z0-9_]+|Bearer\s+[A-Za-z0-9._\-]+)",
    re.IGNORECASE,
)


def redact(text: str | None) -> str | None:
    if not text:
        return text
    return _SECRET.sub("[redacted]", text)


def record_tool_call(
    db: Session,
    *,
    task_id: str,
    tool_name: str,
    request: str | None,
    result: str | None,
    exit_code: int | None,
    started_at: datetime | None = None,
) -> ToolCall:
    sequence = (
        db.scalar(select(func.coalesce(func.max(ToolCall.sequence), 0)).where(ToolCall.task_id == task_id))
        or 0
    ) + 1
    row = ToolCall(
        task_id=task_id,
        sequence=sequence,
        tool_name=tool_name,
        request_redacted=redact(request),
        result_redacted=redact(result),
        exit_code=exit_code,
        started_at=started_at or datetime.now(timezone.utc),
        finished_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.flush()
    return row


def record_checkpoint(db: Session, task_id: str, git_sha: str | None, artifact_ids: list[str]) -> Checkpoint:
    sequence = (
        db.scalar(select(func.coalesce(func.max(Checkpoint.sequence), 0)).where(Checkpoint.task_id == task_id))
        or 0
    ) + 1
    row = Checkpoint(
        task_id=task_id,
        sequence=sequence,
        git_sha=git_sha,
        artifact_ids=artifact_ids,
    )
    db.add(row)
    db.flush()
    return row


def task_timeline(db: Session, task: Task) -> dict:
    calls = db.scalars(
        select(ToolCall).where(ToolCall.task_id == task.id).order_by(ToolCall.sequence)
    ).all()
    checkpoints = db.scalars(
        select(Checkpoint).where(Checkpoint.task_id == task.id).order_by(Checkpoint.sequence)
    ).all()
    artifacts = db.scalars(
        select(Artifact).where(Artifact.task_id == task.id).order_by(Artifact.created_at)
    ).all()
    usage = db.scalars(
        select(UsageRecord).where(UsageRecord.task_id == task.id).order_by(UsageRecord.created_at)
    ).all()
    duration = None
    if task.started_at and task.finished_at:
        duration = max(0.0, (task.finished_at - task.started_at).total_seconds())
    return {
        "id": task.id,
        "run_id": task.run_id,
        "key": task.key,
        "title": task.title,
        "agent_key": task.agent_key,
        "status": task.status,
        "last_error": redact(task.last_error),
        "started_at": task.started_at,
        "finished_at": task.finished_at,
        "duration_seconds": duration,
        "reserved_eur": float(task.reserved_eur or 0),
        "actual_eur": float(task.actual_eur or 0),
        "tool_calls": [
            {
                "id": row.id,
                "sequence": row.sequence,
                "tool_name": row.tool_name,
                "request": redact(row.request_redacted),
                "result": redact(row.result_redacted),
                "exit_code": row.exit_code,
                "started_at": row.started_at,
                "finished_at": row.finished_at,
            }
            for row in calls
        ],
        "checkpoints": [
            {
                "id": row.id,
                "sequence": row.sequence,
                "git_sha": row.git_sha,
                "artifact_ids": row.artifact_ids or [],
            }
            for row in checkpoints
        ],
        "artifacts": [
            {
                "id": row.id,
                "type": row.type,
                "title": row.title,
                "body": redact((row.body or "")[:4000]),
            }
            for row in artifacts
        ],
        "usage": [
            {
                "model": row.model,
                "input_tokens": row.input_tokens,
                "output_tokens": row.output_tokens,
                "cache_read_tokens": row.cache_read_tokens,
                "cache_write_tokens": row.cache_write_tokens,
                "cost_eur": float(row.cost_eur),
            }
            for row in usage
        ],
    }
