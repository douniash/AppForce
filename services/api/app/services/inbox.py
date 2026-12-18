from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.tables import Approval, Project, RequirementVersion
from app.services.interactions import blocking_involvement_count


def open_approval_counts(db: Session) -> dict[str, int]:
    rows = db.execute(
        select(Approval.project_id, func.count())
        .where(Approval.status == "open")
        .group_by(Approval.project_id)
    ).all()
    return {project_id: int(count) for project_id, count in rows}


def open_requirement_versions(db: Session) -> dict[str, str]:
    """Map project_id -> open requirement version id."""
    rows = db.scalars(
        select(RequirementVersion).where(RequirementVersion.status == "open")
    ).all()
    return {row.project_id: row.id for row in rows}


def involvement_count_for_project(db: Session, project_id: str) -> int:
    version_id = db.scalar(
        select(RequirementVersion.id).where(
            RequirementVersion.project_id == project_id,
            RequirementVersion.status == "open",
        )
    )
    if not version_id:
        return 0
    return blocking_involvement_count(db, version_id)


def involvement_counts_for_projects(db: Session, project_ids: list[str]) -> dict[str, int]:
    if not project_ids:
        return {}
    versions = db.scalars(
        select(RequirementVersion).where(
            RequirementVersion.project_id.in_(project_ids),
            RequirementVersion.status == "open",
        )
    ).all()
    out = {pid: 0 for pid in project_ids}
    for version in versions:
        out[version.project_id] = blocking_involvement_count(db, version.id)
    return out


def build_inbox(db: Session) -> dict:
    projects = db.scalars(select(Project).order_by(Project.updated_at.desc())).all()
    approvals = open_approval_counts(db)
    involvement = involvement_counts_for_projects(db, [p.id for p in projects])

    rows: list[dict] = []
    pending_answers_total = 0
    open_approvals_total = 0

    for project in projects:
        pending_answers = involvement.get(project.id, 0)
        open_approvals = approvals.get(project.id, 0)
        pending_answers_total += pending_answers
        open_approvals_total += open_approvals
        if pending_answers or open_approvals:
            rows.append(
                {
                    "project_id": project.id,
                    "name": project.name,
                    "status": project.status,
                    "pending_answers": pending_answers,
                    "open_approvals": open_approvals,
                }
            )

    return {
        "pending_answers_total": pending_answers_total,
        "open_approvals_total": open_approvals_total,
        "projects": rows,
    }