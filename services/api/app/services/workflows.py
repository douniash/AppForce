"""Workflow templates for the visual designer. Built-in templates stay read-only."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import WorkflowTemplate

BUILTIN = {"new_web_api", "new_mobile", "existing_change", "ticket_change"}


def list_templates(db: Session) -> list[dict]:
    rows = db.scalars(select(WorkflowTemplate).order_by(WorkflowTemplate.key)).all()
    return [_out(row) for row in rows]


def clone_template(db: Session, source_key: str, key: str, name: str) -> dict:
    source = db.get(WorkflowTemplate, source_key)
    if source is None:
        raise ValueError("Source template not found")
    if db.get(WorkflowTemplate, key) is not None:
        raise ValueError("Template key already exists")
    row = WorkflowTemplate(key=key, name=name, profile_keys=list(source.profile_keys or []), definition=dict(source.definition or {}))
    db.add(row)
    db.flush()
    return _out(row)


def save_template(db: Session, key: str, name: str, definition: dict) -> dict:
    if key in BUILTIN:
        raise ValueError("Built-in templates are read-only. Clone one to edit it.")
    row = db.get(WorkflowTemplate, key)
    if row is None:
        raise ValueError("Template not found")
    nodes = definition.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("A template needs at least one node")
    for node in nodes:
        if not isinstance(node, dict) or not node.get("key") or not node.get("agent_key"):
            raise ValueError("Each node needs a key and an agent")
    row.name = name
    row.definition = definition
    db.flush()
    return _out(row)


def _out(row: WorkflowTemplate) -> dict:
    return {
        "key": row.key,
        "name": row.name,
        "profile_keys": row.profile_keys,
        "definition": row.definition,
        "builtin": row.key in BUILTIN,
    }
