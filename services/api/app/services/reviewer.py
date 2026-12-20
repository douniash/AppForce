"""Code reviewer: read implementation + tests, then request a human merge approval."""

from __future__ import annotations

import asyncio
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Artifact, Project, Task, WorkflowRun
from app.services import gateway
from app.services.analyst import _extract_json_object
from app.services.cost import record_usage
from app.services.developer import _contract_paths_summary
from app.services.memory import context_block
from app.services.sandbox import workspace_dir

REVIEWER_MAX_TOKENS = 4096

_REVIEW_FILES = (
    "db/schema.sql",
    "apps/api/main.py",
    "apps/api/tests/test_api.py",
    "apps/web/booking-client.js",
    "apps/web/booking-client.test.js",
    "apps/web/package.json",
)

REVIEWER_JSON_INSTRUCTION = """
Respond with ONE JSON object only. No markdown fence.
Schema: {"verdict":"approve"|"request_changes","summary":"one paragraph","findings":[{"severity":"info"|"warning"|"critical","title":"short","detail":"one sentence"}]}
Rules:
- You do not write or merge code. You only review.
- verdict=request_changes if a required path, test, or ownership file is missing, or a finding is critical.
- Otherwise verdict=approve. Warnings are allowed on approve.
- At most 8 findings. English only.
"""


def _parse_review(raw: str) -> dict:
    try:
        data = _extract_json_object(raw)
    except ValueError as exc:
        snippet = raw.strip().replace("\n", " ")[:240]
        raise ValueError(f"Reviewer response is not valid JSON ({exc}). Starts with: {snippet}") from exc
    verdict = str(data.get("verdict") or "").strip().lower().replace("-", "_")
    if verdict not in ("approve", "request_changes"):
        raise ValueError("Reviewer response is missing verdict approve|request_changes")
    summary = str(data.get("summary") or "").strip()
    if not summary:
        raise ValueError("Reviewer response is missing summary")
    findings: list[dict] = []
    for item in data.get("findings") or []:
        if not isinstance(item, dict):
            continue
        findings.append(
            {
                "severity": str(item.get("severity") or "info")[:16],
                "title": str(item.get("title") or "Finding")[:120],
                "detail": str(item.get("detail") or "")[:400],
            }
        )
    return {"verdict": verdict, "summary": summary[:1200], "findings": findings[:8]}


def _file_excerpts(project_id: str, root: Path | None = None) -> str:
    root = root or workspace_dir(project_id)
    chunks: list[str] = []
    for rel in _REVIEW_FILES:
        path = root / rel
        if not path.is_file():
            chunks.append(f"## {rel}\nMISSING")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if len(text) > 3500:
            text = text[:3500] + "\n[truncated]"
        chunks.append(f"## {rel}\n{text}")
    return "\n\n".join(chunks)


def _artifact_digest(db: Session, run: WorkflowRun) -> str:
    rows = db.scalars(
        select(Artifact)
        .where(Artifact.project_id == run.project_id)
        .where(Artifact.type.in_(("implementation", "test_report", "adr")))
        .order_by(Artifact.created_at.desc())
    ).all()
    seen: set[str] = set()
    parts: list[str] = []
    for row in rows:
        key = f"{row.type}:{row.title}"
        if key in seen:
            continue
        seen.add(key)
        body = (row.body or "").strip()
        if row.type == "test_report":
            body = body[-1200:]
        else:
            body = body[:800]
        parts.append(f"[{row.type}] {row.title}\n{body}")
        if len(parts) >= 8:
            break
    return "\n\n".join(parts) if parts else "(no artifacts)"


def format_review_markdown(review: dict) -> str:
    lines = [
        f"# Code review",
        "",
        f"**Verdict:** {review['verdict']}",
        "",
        review["summary"],
        "",
        "## Findings",
    ]
    if not review["findings"]:
        lines.append("None.")
    for item in review["findings"]:
        lines.append(f"- **{item['severity']}** {item['title']}: {item['detail']}")
    return "\n".join(lines)


def write_review(
    db: Session,
    *,
    project: Project,
    run: WorkflowRun,
    task: Task,
    feedback: str | None = None,
    root: Path | None = None,
) -> dict:
    paths = _contract_paths_summary(db, project.id)
    system = (
        "You are the Code Reviewer agent for AppForge. "
        "You did not write this code. Judge whether it matches the approved API paths "
        "and whether sandbox tests actually cover list sessions, create booking, and one admin path."
        + REVIEWER_JSON_INSTRUCTION
    )
    user = (
        f"Project: {project.name}\n"
        f"Task: {task.key} — {task.title}\n\n"
        f"Approved API paths:\n{paths}\n\n"
        f"Workspace files:\n{_file_excerpts(project.id, root)}\n\n"
        f"Recent artifacts:\n{_artifact_digest(db, run)}"
    )
    memory = context_block(
        db,
        project_id=project.id,
        agent_key="reviewer",
        task_id=task.id,
        query=f"{task.key} {paths}",
    )
    if memory:
        user += "\n\n" + memory
    if feedback and feedback.strip():
        user += "\n\nThe Product Owner rejected the previous review. Revise it.\n" + feedback.strip()[:4000]

    usage: dict = {}
    raw = asyncio.run(
        gateway.complete_anthropic(
            model_class="planner",
            system=system,
            messages=[{"role": "user", "content": user}],
            max_tokens=REVIEWER_MAX_TOKENS,
            timeout_seconds=180.0,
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
            agent_key="reviewer",
            task_id=task.id,
            cache_read_tokens=int(usage.get("cache_read_tokens", 0)),
            cache_write_tokens=int(usage.get("cache_write_tokens", 0)),
        )
    parsed = _parse_review(raw)
    parsed["markdown"] = format_review_markdown(parsed)
    return parsed
