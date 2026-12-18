from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.tables import Artifact, Project, RequirementItem, RequirementMessage, RequirementVersion
from app.services.interactions import (
    blocking_involvement_count,
    involvement_progress,
    pending_interactions,
)


def critical_open_count(db: Session, version_id: str) -> int:
    return blocking_involvement_count(db, version_id)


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


def resolve_studio_version(db: Session, project_id: str) -> RequirementVersion | None:
    """Version the Requirements Studio should load — never spawn a duplicate while awaiting approval."""

    def _latest_with_status(status: str) -> RequirementVersion | None:
        return db.scalar(
            select(RequirementVersion)
            .where(
                RequirementVersion.project_id == project_id,
                RequirementVersion.status == status,
            )
            .order_by(RequirementVersion.number.desc())
            .limit(1)
        )

    # A plan waiting for approval always wins over a stray newer empty "open" version.
    awaiting = _latest_with_status("awaiting_approval")
    if awaiting is not None:
        return awaiting

    project = db.get(Project, project_id)
    if project and project.status == "planned":
        approved = _latest_with_status("approved")
        if approved is not None:
            return approved

    open_version = _latest_with_status("open")
    if open_version is not None:
        return open_version

    approved = _latest_with_status("approved")
    if approved is not None:
        return approved

    return db.scalar(
        select(RequirementVersion)
        .where(RequirementVersion.project_id == project_id)
        .order_by(RequirementVersion.number.desc())
        .limit(1)
    )


def _requirement_item_count(items: list[RequirementItem]) -> int:
    return sum(1 for i in items if i.type not in ("interaction",))


def version_to_dict(db: Session, version: RequirementVersion) -> dict:
    critical = critical_open_count(db, version.id)
    items = sorted(version.items, key=lambda i: (i.sort_order, i.title))
    messages = sorted(version.messages, key=lambda m: m.created_at)
    req_count = _requirement_item_count(items)
    user_messages = sum(1 for m in messages if m.role == "user")
    progress = involvement_progress(db, version.id, user_message_count=user_messages)
    return {
        "id": version.id,
        "project_id": version.project_id,
        "number": version.number,
        "status": version.status,
        "plan_summary": version.plan_summary,
        "approved_at": version.approved_at,
        "items": items,
        "messages": messages,
        "pending_interactions": pending_interactions(db, version.id),
        "involvement_progress": progress,
        "can_submit": version.status == "open" and critical == 0 and req_count > 0,
        "critical_open_count": critical,
        "cost_estimate_eur": None,
    }


from app.services.plan_builder import build_plan_markdown


def plan_includes_po_decisions(plan_md: str | None) -> bool:
    return bool(plan_md and "## Product Owner decisions" in plan_md)


def persist_plan_markdown(db: Session, version: RequirementVersion) -> str:
    project = db.get(Project, version.project_id)
    assert project
    plan_md = build_plan_markdown(project, version)
    version.plan_summary = plan_md
    artifact = db.scalar(
        select(Artifact)
        .where(
            Artifact.version_id == version.id,
            Artifact.type == "implementation_plan",
        )
        .order_by(Artifact.created_at.desc())
        .limit(1)
    )
    if artifact is not None:
        artifact.body = plan_md
    return plan_md


def refresh_plan_if_stale(db: Session, version: RequirementVersion) -> bool:
    """Rebuild saved plan when it predates Product Owner answer sections. Returns True if updated."""
    if plan_includes_po_decisions(version.plan_summary):
        return False
    if not version.plan_summary and version.status == "open":
        return False
    has_interview = any(m.role == "user" for m in version.messages) or any(
        i.type == "interaction" for i in version.items
    )
    if not has_interview:
        return False
    persist_plan_markdown(db, version)
    return True