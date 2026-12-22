"""Ticket agent: optional conversation, then the change the ticket asks for."""

from __future__ import annotations

import asyncio
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import MaintenanceTicket, Project, Task, TicketMessage, WorkflowRun
from app.services import gateway
from app.services.cost import record_usage
from app.services.developer import _destination, _parse_files
from app.services.github_publish import is_project_checkout
from app.services.worktree import (
    REPOS_ROOT,
    WorktreeError,
    commit_task,
    ensure_project_repo,
    prepare_ticket_worktree,
    release_ticket_worktree,
)

SKIP_DIRS = {".git", "node_modules", ".next", "__pycache__", ".dart_tool", "dist", "build"}
THEME_HINTS = ("theme", "css", "style", "globals", "tailwind", "color")


def list_messages(db: Session, ticket_id: str) -> list[dict]:
    rows = db.scalars(
        select(TicketMessage).where(TicketMessage.ticket_id == ticket_id).order_by(TicketMessage.created_at)
    ).all()
    return [{"id": row.id, "role": row.role, "content": row.content, "created_at": row.created_at.isoformat()} for row in rows]


def converse(db: Session, ticket: MaintenanceTicket, content: str) -> dict:
    text = content.strip()
    if not text:
        raise ValueError("Message is empty")
    db.add(TicketMessage(ticket_id=ticket.id, role="user", content=text))
    db.flush()
    project = db.get(Project, ticket.project_id)
    history = list_messages(db, ticket.id)
    system = (
        "You are the Ticket Agent for AppForge. "
        "Talk with the user about this maintenance ticket. "
        "Ask a question only when the ticket cannot be done safely without an answer. "
        "Do not claim that files were changed in this conversation. "
        "File changes happen when the ticket is applied. "
        "Reply in English, plain text, at most 1200 characters."
    )
    prompt = _ticket_context(db, ticket, project) + "\n\nConversation:\n" + "\n".join(
        f"{row['role']}: {row['content']}" for row in history
    )
    usage: dict = {}
    reply = asyncio.run(
        gateway.complete_anthropic(
            model_class="planner",
            system=system,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=800,
            usage_out=usage,
        )
    ).strip()
    if usage.get("model"):
        record_usage(
            db,
            project_id=ticket.project_id,
            model=str(usage["model"]),
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
            agent_key="ticket_agent",
            cache_read_tokens=int(usage.get("cache_read_tokens", 0)),
            cache_write_tokens=int(usage.get("cache_write_tokens", 0)),
        )
    db.add(TicketMessage(ticket_id=ticket.id, role="agent", content=reply[:4000]))
    db.commit()
    return {"messages": list_messages(db, ticket.id)}


def apply_ticket(db: Session, project: Project, ticket: MaintenanceTicket, task: Task) -> str:
    if not ticket.branch:
        raise WorktreeError("Ticket branch is missing")
    repo = ensure_project_repo(db, project)
    if not is_project_checkout(repo):
        raise WorktreeError("The local repository checkout is missing")
    path = prepare_ticket_worktree(repo, project.id, task.run_id, task.key, ticket.branch)
    from app.services.maintenance import MaintenanceError, include_develop_in_ticket

    try:
        include_develop_in_ticket(project.id, ticket.branch)
    except MaintenanceError as exc:
        raise WorktreeError(exc.message) from exc
    system = (
        "You are the Ticket Agent for AppForge. "
        "Carry out the maintenance ticket. "
        "Respond with ONE JSON object only, no markdown fence. "
        'Schema: {"summary":"one sentence","files":[{"path":"relative/path","content":"full file text"}]}. '
        "At most 8 files. Paths use forward slashes. "
        "Change only what the ticket asks. Keep the rest of each file intact. English only."
    )
    user = _ticket_context(db, ticket, project) + "\n\n" + _repo_context(path)
    messages = list_messages(db, ticket.id)
    if messages:
        user += "\n\nConversation:\n" + "\n".join(f"{row['role']}: {row['content']}" for row in messages)
    usage: dict = {}
    raw = asyncio.run(
        gateway.complete_anthropic(
            model_class="coder",
            system=system,
            messages=[{"role": "user", "content": user}],
            max_tokens=8192,
            timeout_seconds=240.0,
            usage_out=usage,
        )
    )
    if usage.get("model"):
        record_usage(
            db,
            project_id=project.id,
            model=str(usage["model"]),
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
            agent_key="ticket_agent",
            task_id=task.id,
            cache_read_tokens=int(usage.get("cache_read_tokens", 0)),
            cache_write_tokens=int(usage.get("cache_write_tokens", 0)),
        )
    summary, files = _parse_files(raw)
    written: list[str] = []
    for item in files[:8]:
        if not isinstance(item, dict):
            continue
        rel = str(item.get("path") or "")
        content = item.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        dest = _destination(path, rel, ["**"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        written.append(rel.replace("\\", "/"))
    if not written:
        raise ValueError("Ticket agent response contained no writable files")
    commit_task(path, task)
    return summary + "\n\nFiles:\n" + "\n".join(f"- {item}" for item in written)


def _ticket_context(db: Session, ticket: MaintenanceTicket, project: Project | None) -> str:
    profiles = ", ".join(row.profile_key for row in (project.profiles if project else [])) or "none"
    return (
        f"Project: {project.name if project else ticket.project_id}\n"
        f"Profiles: {profiles}\n"
        f"Ticket: {ticket.title}\n"
        f"Kind: {ticket.kind}\n"
        f"Request: {ticket.body}\n"
        f"Plan:\n{ticket.plan_summary or '(none)'}"
    )


def _repo_context(root: Path) -> str:
    files: list[str] = []
    snippets: list[str] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        files.append(rel)
        if len(snippets) < 12 and any(hint in rel.lower() for hint in THEME_HINTS) and path.stat().st_size <= 20000:
            snippets.append(f"FILE {rel}\n{path.read_text(encoding='utf-8', errors='replace')}")
        if len(files) >= 250:
            break
    text = "Repository files:\n" + "\n".join(files)
    if snippets:
        text += "\n\nRelevant files:\n" + "\n\n".join(snippets)
    return text[:24000]


def _git(cwd: Path, args: list[str]) -> str:
    import subprocess

    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=120, check=False)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "git failed").strip()
        raise WorktreeError(detail[:500])
    return (result.stdout or "").strip()
