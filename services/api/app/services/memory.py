"""Project memory and the slice of it that is sent to a model."""

from __future__ import annotations

import re

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.tables import MemoryItem

_WORD = re.compile(r"[a-z0-9]{3,}")
_LIMIT = 8


def remember(
    db: Session,
    *,
    scope: str,
    kind: str,
    body: str,
    scope_id: str | None = None,
) -> MemoryItem:
    text = " ".join(body.split())[:4000]
    existing = db.scalar(
        select(MemoryItem).where(
            MemoryItem.scope == scope,
            MemoryItem.scope_id == scope_id,
            MemoryItem.kind == kind,
            MemoryItem.body == text,
        )
    )
    if existing:
        return existing
    item = MemoryItem(scope=scope, scope_id=scope_id, kind=kind, body=text)
    db.add(item)
    db.flush()
    return item


def select_memory(
    db: Session,
    *,
    project_id: str | None,
    agent_key: str | None = None,
    task_id: str | None = None,
    query: str = "",
    limit: int = _LIMIT,
) -> list[MemoryItem]:
    clauses = [MemoryItem.scope == "global"]
    if project_id:
        clauses.append((MemoryItem.scope == "project") & (MemoryItem.scope_id == project_id))
    if agent_key:
        clauses.append((MemoryItem.scope == "agent") & (MemoryItem.scope_id == agent_key))
    if task_id:
        clauses.append((MemoryItem.scope == "task") & (MemoryItem.scope_id == task_id))
    rows = list(db.scalars(select(MemoryItem).where(or_(*clauses)).order_by(MemoryItem.created_at.desc())).all())
    words = set(_WORD.findall(query.lower()))
    scored = sorted(rows, key=lambda item: (_score(item, words), item.created_at), reverse=True)
    return scored[:limit]


def context_block(
    db: Session,
    *,
    project_id: str | None,
    agent_key: str | None = None,
    task_id: str | None = None,
    query: str = "",
) -> str:
    items = select_memory(
        db,
        project_id=project_id,
        agent_key=agent_key,
        task_id=task_id,
        query=query,
    )
    if not items:
        return ""
    lines = ["Relevant memory (selected records, not the repository):"]
    for item in items:
        label = item.scope if not item.scope_id else f"{item.scope}:{item.scope_id}"
        lines.append(f"- [{label}/{item.kind}] {item.body[:500]}")
    return "\n".join(lines)[:4000]


def _score(item: MemoryItem, words: set[str]) -> int:
    if not words:
        return 0
    body_words = set(_WORD.findall(item.body.lower()))
    kind_words = set(_WORD.findall(item.kind.lower()))
    return len(words & body_words) + (2 * len(words & kind_words))
