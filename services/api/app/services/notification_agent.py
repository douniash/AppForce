"""Investigate one notification with the AppForge notification agent."""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import (
    Notification,
    NotificationInvestigation,
    NotificationMessage,
    Project,
    Task,
    WorkflowRun,
)
from app.services import gateway
from app.services.analyst import _extract_json_object
from app.services.cost import record_usage
from app.services.developer import _destination

REPO_ROOT = Path(__file__).resolve().parents[4]
CONFIRM_ANSWERS = {"yes", "y", "apply", "apply the fix", "confirm", "do it", "yes apply"}
SKIP_WRITE_NAMES = {".env", ".env.local", "credentials.json"}


class NotificationAgentError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def list_messages(db: Session, notification_id: str) -> list[dict]:
    rows = db.scalars(
        select(NotificationMessage)
        .where(NotificationMessage.notification_id == notification_id)
        .order_by(NotificationMessage.created_at.asc())
    ).all()
    return [{"id": row.id, "role": row.role, "content": row.content} for row in rows]


def investigation_state(db: Session, notification_id: str) -> dict:
    investigation = db.scalar(
        select(NotificationInvestigation).where(NotificationInvestigation.notification_id == notification_id)
    )
    return _readable_state(
        list_messages(db, notification_id),
        list(investigation.steps or []) if investigation else [],
        list(investigation.questions or []) if investigation else [],
        investigation.status if investigation else "idle",
        investigation.resolution if investigation else None,
    )


def converse(db: Session, notification: Notification, content: str) -> dict:
    text = content.strip() or (
        "Investigate this notification, find the cause, and solve it."
    )
    investigation = _investigation(db, notification.id)
    db.add(NotificationMessage(notification_id=notification.id, role="user", content=text))
    db.flush()

    if investigation.pending_files and text.strip().lower() in CONFIRM_ANSWERS:
        written = _apply_files(investigation.pending_files)
        _add_step(investigation, "Applied the confirmed fix", "Wrote " + ", ".join(written), "done")
        investigation.pending_files = []
        investigation.questions = _answer_open_questions(investigation.questions, text)
        investigation.status = "solved"
        investigation.resolution = "Applied the confirmed file changes: " + ", ".join(written)
        db.add(
            NotificationMessage(
                notification_id=notification.id,
                role="agent",
                content=investigation.resolution,
            )
        )
        db.commit()
        return investigation_state(db, notification.id)

    investigation.questions = _answer_open_questions(investigation.questions, text)
    investigation.status = "running"
    _add_step(investigation, "Read the notification", f"{notification.type}: {notification.title}", "done")
    context = _context(db, notification)
    _add_step(investigation, "Collected related project and task records", context.split("\n", 1)[0], "done")
    db.flush()

    history = list_messages(db, notification.id)
    system = (
        "You are the AppForge notification agent. "
        "Solve the issue recorded in this notification. "
        "Use only the records provided. Do not invent logs, secrets, or task results. "
        "Ask a question only when the notice cannot be solved without an answer. "
        "Do not restart factory runs, do not push, and do not change git config. "
        "If a code change in this AppForge repository is required, propose the files and wait. "
        "Respond with ONE JSON object only, no markdown fence. "
        'Schema: {"steps":[{"title":"...","detail":"...","status":"done"}],'
        '"questions":["..."],"reply":"...","resolution":null,'
        '"files":[{"path":"relative/path","content":"full file text"}]}. '
        "reply is plain sentences a person can read, at most 900 characters. "
        "Do not put JSON, file contents, or command dumps inside reply. "
        "resolution is a short sentence when the issue is solved or the next action is clear. "
        "files is empty unless a repository fix is ready to apply after confirmation. "
        "English only."
    )
    prompt = (
        context
        + "\n\nConversation:\n"
        + "\n".join(f"{row['role']}: {row['content']}" for row in history)
    )
    usage: dict = {}
    raw = asyncio.run(
        gateway.complete_anthropic(
            model_class="planner",
            system=system,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=6000,
            usage_out=usage,
        )
    )
    if usage.get("model"):
        record_usage(
            db,
            project_id=notification.project_id,
            model=str(usage["model"]),
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
            agent_key="notification_agent",
            cache_read_tokens=int(usage.get("cache_read_tokens", 0)),
            cache_write_tokens=int(usage.get("cache_write_tokens", 0)),
        )

    parsed = _parse_reply(raw)
    for step in parsed["steps"]:
        _add_step(investigation, step["title"], step["detail"], step["status"])
    questions = list(investigation.questions or [])
    for item in parsed["questions"]:
        if item and not any(row.get("text") == item and not row.get("answer") for row in questions):
            questions.append({"id": str(uuid.uuid4()), "text": item, "answer": None})
    pending_files = parsed["files"]
    if pending_files:
        investigation.pending_files = pending_files
        paths = ", ".join(item["path"] for item in pending_files)
        confirm = f"Apply these file changes: {paths}?"
        if not any(row.get("text") == confirm and not row.get("answer") for row in questions):
            questions.append({"id": str(uuid.uuid4()), "text": confirm, "answer": None})
        _add_step(investigation, "Waiting for confirmation before writing files", paths, "waiting")
    else:
        investigation.pending_files = []
    investigation.questions = questions
    open_questions = [row for row in questions if not row.get("answer")]
    if open_questions:
        investigation.status = "waiting"
        _add_step(investigation, "Waiting for an answer", open_questions[0]["text"], "waiting")
    elif parsed["resolution"]:
        investigation.status = "solved"
        investigation.resolution = parsed["resolution"]
        _add_step(investigation, "Solved the notification", parsed["resolution"], "done")
    else:
        investigation.status = "waiting"
        investigation.resolution = parsed["reply"]
    reply = _plain_reply(parsed["reply"] or parsed["resolution"] or "")
    db.add(NotificationMessage(notification_id=notification.id, role="agent", content=reply[:4000]))
    db.commit()
    return investigation_state(db, notification.id)


def _investigation(db: Session, notification_id: str) -> NotificationInvestigation:
    investigation = db.scalar(
        select(NotificationInvestigation).where(NotificationInvestigation.notification_id == notification_id)
    )
    if investigation is None:
        investigation = NotificationInvestigation(
            notification_id=notification_id,
            status="running",
            steps=[],
            questions=[],
            pending_files=[],
        )
        db.add(investigation)
        db.flush()
    return investigation


def _add_step(investigation: NotificationInvestigation, title: str, detail: str, status: str) -> None:
    steps = list(investigation.steps or [])
    steps.append({"id": str(uuid.uuid4()), "title": title, "detail": detail, "status": status})
    investigation.steps = steps


def _answer_open_questions(questions: list | None, answer: str) -> list[dict]:
    rows = [dict(row) for row in (questions or [])]
    for row in rows:
        if not row.get("answer"):
            row["answer"] = answer
            break
    return rows


def _context(db: Session, notification: Notification) -> str:
    lines = [
        f"Notification type: {notification.type}",
        f"Title: {notification.title}",
        f"Body: {notification.body}",
        f"Project id: {notification.project_id or 'none'}",
    ]
    if not notification.project_id:
        return "\n".join(lines)
    project = db.get(Project, notification.project_id)
    if project:
        lines.append(f"Project: {project.name} · {project.category} · {project.status}")
    runs = db.scalars(
        select(WorkflowRun)
        .where(WorkflowRun.project_id == notification.project_id)
        .order_by(WorkflowRun.created_at.desc())
        .limit(3)
    ).all()
    for run in runs:
        lines.append(f"Run {run.id}: {run.template_key} · {run.status}")
        tasks = db.scalars(select(Task).where(Task.run_id == run.id).order_by(Task.sort_order)).all()
        for task in tasks:
            error = (task.last_error or "").strip().replace("\n", " ")[:240]
            lines.append(f"- {task.key} ({task.agent_key}): {task.status}" + (f" · {error}" if error else ""))
    return "\n".join(lines)


def _parse_reply(raw: str) -> dict:
    try:
        data = _extract_json_object(raw)
    except ValueError:
        data = _salvage_reply(raw)
        if not data:
            return {
                "steps": [],
                "questions": [],
                "reply": "The notification agent finished without a readable answer.",
                "resolution": None,
                "files": [],
            }
    steps = []
    for item in data.get("steps") or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        steps.append(
            {
                "title": title[:200],
                "detail": str(item.get("detail") or "")[:800],
                "status": str(item.get("status") or "done")[:16],
            }
        )
    questions = [str(item).strip() for item in (data.get("questions") or []) if str(item).strip()]
    files = []
    for item in data.get("files") or []:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or "").replace("\\", "/").strip()
        content = item.get("content")
        if path and isinstance(content, str) and content.strip():
            files.append({"path": path, "content": content})
    resolution = data.get("resolution")
    return {
        "steps": steps[:12],
        "questions": questions[:6],
        "reply": _plain_reply(str(data.get("reply") or "")),
        "resolution": _plain_reply(str(resolution)) if resolution else None,
        "files": files[:8],
    }


def _plain_reply(text: str) -> str:
    cleaned = text.strip()
    if not cleaned:
        return "The notification agent finished without a written answer."
    if _looks_like_agent_json(cleaned):
        salvaged = _salvage_reply(cleaned)
        recovered = (salvaged or {}).get("reply") or (salvaged or {}).get("resolution") or ""
        return recovered.strip() or "The notification agent finished without a readable answer."
    return cleaned


def _looks_like_agent_json(text: str) -> bool:
    stripped = text.strip()
    return stripped.startswith("{") and ('"steps"' in stripped or '"reply"' in stripped)


def _readable_state(
    messages: list[dict],
    steps: list,
    questions: list,
    status: str,
    resolution: str | None,
) -> dict:
    readable_messages = []
    salvaged: dict | None = None
    for message in messages:
        content = str(message.get("content") or "")
        if message.get("role") == "agent" and _looks_like_agent_json(content):
            salvaged = _salvage_reply(content) or salvaged
            content = _plain_reply(content)
        readable_messages.append({**message, "content": content})
    if salvaged:
        known_titles = {str(step.get("title") or "") for step in steps if isinstance(step, dict)}
        for step in salvaged.get("steps") or []:
            if step["title"] not in known_titles:
                steps.append(
                    {
                        "id": str(uuid.uuid4()),
                        "title": step["title"],
                        "detail": step["detail"],
                        "status": step["status"],
                    }
                )
                known_titles.add(step["title"])
        if not questions:
            questions = [
                {"id": str(uuid.uuid4()), "text": item, "answer": None}
                for item in salvaged.get("questions") or []
            ]
        if resolution and _looks_like_agent_json(resolution):
            resolution = _plain_reply(resolution)
        elif not resolution:
            resolution = salvaged.get("reply") or None
    elif resolution and _looks_like_agent_json(resolution):
        resolution = _plain_reply(resolution)
    return {
        "messages": readable_messages,
        "steps": steps,
        "questions": questions,
        "status": status,
        "resolution": resolution,
    }


def _salvage_reply(raw: str) -> dict | None:
    text = raw.strip()
    if not text.startswith("{"):
        return None
    steps = []
    for match in re.finditer(
        r'\{\s*"title"\s*:\s*"(?:\\.|[^"\\])*"\s*,\s*"detail"\s*:\s*"(?:\\.|[^"\\])*"\s*,\s*"status"\s*:\s*"(?:\\.|[^"\\])*"\s*\}',
        text,
    ):
        try:
            item = json.loads(match.group(0))
        except json.JSONDecodeError:
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        steps.append(
            {
                "title": title[:200],
                "detail": str(item.get("detail") or "")[:800],
                "status": str(item.get("status") or "done")[:16],
            }
        )
    questions = _salvage_questions(text)
    reply = _json_string_field(text, "reply")
    resolution = _json_string_field(text, "resolution")
    if not steps and not questions and not reply and not resolution:
        return None
    return {
        "steps": steps[:12],
        "questions": questions[:6],
        "reply": reply or "",
        "resolution": resolution,
        "files": [],
    }


def _salvage_questions(raw: str) -> list[str]:
    match = re.search(r'"questions"\s*:\s*\[', raw)
    if not match:
        return []
    rest = raw[match.end() :]
    questions: list[str] = []
    index = 0
    while index < len(rest):
        while index < len(rest) and rest[index] in " \n\r\t,":
            index += 1
        if index >= len(rest) or rest[index] == "]":
            break
        if rest[index] != '"':
            break
        value, next_index = _read_json_string(rest, index)
        if value.strip():
            questions.append(value.strip())
        if next_index <= index:
            break
        index = next_index
    return questions


def _json_string_field(raw: str, key: str) -> str | None:
    match = re.search(rf'"{re.escape(key)}"\s*:\s*"', raw)
    if not match:
        if re.search(rf'"{re.escape(key)}"\s*:\s*null', raw):
            return None
        return None
    value, _end = _read_json_string(raw, match.end() - 1)
    return value.strip() or None


def _read_json_string(raw: str, start: int) -> tuple[str, int]:
    if start >= len(raw) or raw[start] != '"':
        return "", start
    chars: list[str] = []
    index = start + 1
    while index < len(raw):
        char = raw[index]
        if char == '"':
            return "".join(chars), index + 1
        if char == "\\" and index + 1 < len(raw):
            nxt = raw[index + 1]
            mapping = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\", "/": "/"}
            if nxt in mapping:
                chars.append(mapping[nxt])
                index += 2
                continue
            if nxt == "u" and index + 5 < len(raw):
                try:
                    chars.append(chr(int(raw[index + 2 : index + 6], 16)))
                    index += 6
                    continue
                except ValueError:
                    pass
        chars.append(char)
        index += 1
    return "".join(chars), index


def _apply_files(files: list) -> list[str]:
    written: list[str] = []
    for item in files[:8]:
        if not isinstance(item, dict):
            continue
        rel = str(item.get("path") or "")
        content = item.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        name = Path(rel).name.lower()
        if name in SKIP_WRITE_NAMES or name.endswith(".pem"):
            raise NotificationAgentError("refused_path", f"Refusing to write {rel}")
        dest = _destination(REPO_ROOT, rel, ["**"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        written.append(rel.replace("\\", "/"))
    if not written:
        raise NotificationAgentError("no_files", "The confirmed fix contained no writable files")
    return written
