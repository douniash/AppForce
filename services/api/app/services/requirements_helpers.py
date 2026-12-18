from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.tables import Project, RequirementItem, RequirementMessage, RequirementVersion


def critical_open_count(db: Session, version_id: str) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(RequirementItem)
            .where(
                RequirementItem.version_id == version_id,
                RequirementItem.type == "open_question",
                RequirementItem.severity == "critical",
            )
        )
        or 0
    )


def next_sort_order(db: Session, version_id: str) -> int:
    current = db.scalar(
        select(func.max(RequirementItem.sort_order)).where(
            RequirementItem.version_id == version_id
        )
    )
    return (current or 0) + 1


def load_version(db: Session, version_id: str) -> RequirementVersion | None:
    return db.scalar(
        select(RequirementVersion)
        .options(
            selectinload(RequirementVersion.items),
            selectinload(RequirementVersion.messages),
            selectinload(RequirementVersion.project).selectinload(Project.profiles),
        )
        .where(RequirementVersion.id == version_id)
    )


def version_to_dict(db: Session, version: RequirementVersion) -> dict:
    critical = critical_open_count(db, version.id)
    items = sorted(version.items, key=lambda i: (i.sort_order, i.title))
    messages = sorted(version.messages, key=lambda m: m.created_at)
    return {
        "id": version.id,
        "project_id": version.project_id,
        "number": version.number,
        "status": version.status,
        "plan_summary": version.plan_summary,
        "approved_at": version.approved_at,
        "items": items,
        "messages": messages,
        "can_submit": version.status == "open" and critical == 0 and len(items) > 0,
        "critical_open_count": critical,
        "cost_estimate_eur": None,
    }


def build_plan_markdown(project: Project, version: RequirementVersion) -> str:
    lines = [
        f"# Implementation plan — {project.name}",
        "",
        f"Version: {version.number}",
        f"Budget ceiling: EUR {project.budget_eur}",
        "",
        "## Requirements",
        "",
    ]
    for item in sorted(version.items, key=lambda i: i.sort_order):
        lines.append(f"### [{item.type}] {item.title}")
        lines.append(item.body)
        lines.append("")
    lines.extend(
        [
            "## Suggested agents",
            "- Business Analyst (complete)",
            "- Solution Architect (contracts & ADR)",
            "- Developer (web + API)",
            "- QA Engineer",
            "- Code Reviewer",
            "",
            "## Note",
            "Execution agents are enabled in phase P3 after plan approval.",
        ]
    )
    return "\n".join(lines)