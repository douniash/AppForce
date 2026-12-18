from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.tables import RequirementItem


def parse_interaction_body(body: str) -> dict[str, Any]:
    try:
        data = json.loads(body)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    return {
        "key": "",
        "label": body[:200],
        "input_type": "textarea",
        "options": [],
        "required": True,
        "answer": None,
    }


def interaction_from_item(item: RequirementItem) -> dict[str, Any] | None:
    if item.type != "interaction":
        return None
    meta = parse_interaction_body(item.body)
    return {
        "id": item.id,
        "key": str(meta.get("key") or item.id),
        "label": str(meta.get("label") or item.title),
        "input_type": str(meta.get("input_type") or "textarea"),
        "options": list(meta.get("options") or []),
        "required": bool(meta.get("required", True)),
        "answer": meta.get("answer"),
        "pending": meta.get("answer") is None and bool(meta.get("required", True)),
    }


def pending_interactions(db: Session, version_id: str) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(RequirementItem)
        .where(
            RequirementItem.version_id == version_id,
            RequirementItem.type == "interaction",
        )
        .order_by(RequirementItem.sort_order)
    ).all()
    out: list[dict[str, Any]] = []
    for row in rows:
        parsed = interaction_from_item(row)
        if parsed and parsed["pending"]:
            out.append(parsed)
    return out


def pending_open_questions(db: Session, version_id: str) -> list[RequirementItem]:
    return list(
        db.scalars(
            select(RequirementItem)
            .where(
                RequirementItem.version_id == version_id,
                RequirementItem.type == "open_question",
                RequirementItem.severity == "critical",
            )
            .order_by(RequirementItem.sort_order)
        ).all()
    )


def blocking_involvement_count(db: Session, version_id: str) -> int:
    return len(pending_interactions(db, version_id)) + len(pending_open_questions(db, version_id))


def involvement_progress(db: Session, version_id: str, *, user_message_count: int) -> dict:
    """Summarize prompt Q&A progress for the Product Owner UI."""
    interaction_rows = db.scalars(
        select(RequirementItem)
        .where(
            RequirementItem.version_id == version_id,
            RequirementItem.type == "interaction",
        )
        .order_by(RequirementItem.sort_order)
    ).all()
    open_rows = db.scalars(
        select(RequirementItem)
        .where(
            RequirementItem.version_id == version_id,
            RequirementItem.type == "open_question",
        )
        .order_by(RequirementItem.sort_order)
    ).all()

    pending_labels: list[str] = []
    completed_count = 0
    total_prompts = 0

    for row in interaction_rows:
        parsed = interaction_from_item(row)
        if not parsed:
            continue
        if not parsed["required"] and parsed["answer"] is None:
            continue
        total_prompts += 1
        if parsed["pending"]:
            pending_labels.append(parsed["label"])
        else:
            completed_count += 1

    for row in open_rows:
        total_prompts += 1
        if row.severity == "critical":
            pending_labels.append(row.title)
        else:
            completed_count += 1

    pending_count = len(pending_labels)
    if total_prompts == 0:
        percent_complete = 100.0 if pending_count == 0 else 0.0
    else:
        percent_complete = round(100.0 * completed_count / total_prompts, 1)

    percent_remaining = round(max(0.0, 100.0 - percent_complete), 1)
    current_step = completed_count + 1 if pending_count > 0 else completed_count
    current_focus = pending_labels[0] if pending_labels else None

    requirements_captured = (
        db.scalar(
            select(func.count())
            .select_from(RequirementItem)
            .where(
                RequirementItem.version_id == version_id,
                RequirementItem.type != "interaction",
            )
        )
        or 0
    )

    return {
        "pending_count": pending_count,
        "completed_count": completed_count,
        "total_prompts": total_prompts,
        "percent_complete": percent_complete,
        "percent_remaining": percent_remaining,
        "rounds_submitted": user_message_count,
        "current_step": current_step,
        "current_focus": current_focus,
        "pending_labels": pending_labels[:12],
        "requirements_captured": requirements_captured,
    }


def apply_answers(db: Session, version_id: str, answers: dict[str, Any]) -> list[str]:
    """Update interaction items; return list of human-readable answer lines."""
    lines: list[str] = []
    rows = db.scalars(
        select(RequirementItem).where(
            RequirementItem.version_id == version_id,
            RequirementItem.type == "interaction",
        )
    ).all()
    for row in rows:
        meta = parse_interaction_body(row.body)
        key = str(meta.get("key") or row.id)
        if key not in answers and row.id not in answers:
            continue
        value = answers.get(key, answers.get(row.id))
        meta["answer"] = value
        row.body = json.dumps(meta)
        row.severity = "info"
        if isinstance(value, list):
            lines.append(f"{meta.get('label', key)}: {', '.join(str(v) for v in value)}")
        else:
            lines.append(f"{meta.get('label', key)}: {value}")

    open_rows = db.scalars(
        select(RequirementItem).where(
            RequirementItem.version_id == version_id,
            RequirementItem.type == "open_question",
            RequirementItem.severity == "critical",
        )
    ).all()
    for row in open_rows:
        if row.id not in answers:
            continue
        value = answers[row.id]
        if value is None or (isinstance(value, str) and not value.strip()):
            continue
        answer_text = ", ".join(str(v) for v in value) if isinstance(value, list) else str(value)
        row.body = f"{row.body}\n\nAnswer: {answer_text}"
        row.severity = "info"
        lines.append(f"{row.title}: {answer_text}")

    return lines


def format_user_turn(*, answer_lines: list[str], feedback: str | None) -> str:
    parts: list[str] = []
    if answer_lines:
        parts.append("[Your answers]")
        parts.extend(f"- {line}" for line in answer_lines)
    if feedback and feedback.strip():
        parts.append("")
        parts.append("[Your feedback]")
        parts.append(feedback.strip())
    return "\n".join(parts).strip()


def waive_all_pending(db: Session, version_id: str) -> int:
    """Mark pending prompts as waived so plan submission can proceed."""
    waived = 0
    rows = db.scalars(
        select(RequirementItem).where(
            RequirementItem.version_id == version_id,
            RequirementItem.type.in_(("interaction", "open_question")),
        )
    ).all()
    for row in rows:
        if row.type == "interaction":
            parsed = interaction_from_item(row)
            if not parsed or not parsed["pending"]:
                continue
            meta = parse_interaction_body(row.body)
            meta["answer"] = "Waived by Product Owner — proceeding to plan approval"
            row.body = json.dumps(meta)
            row.severity = "info"
            waived += 1
        elif row.type == "open_question" and row.severity == "critical":
            row.body = f"{row.body}\n\n(Waived by Product Owner.)"
            row.severity = "info"
            waived += 1
    return waived


def new_interaction_body(interaction: dict[str, Any]) -> str:
    return json.dumps(
        {
            "key": interaction.get("key") or interaction.get("id"),
            "label": interaction.get("label") or interaction.get("title", "Question"),
            "input_type": interaction.get("input_type", "textarea"),
            "options": interaction.get("options") or [],
            "required": interaction.get("required", True),
            "answer": None,
        }
    )