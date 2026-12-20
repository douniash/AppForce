"""Move an existing MAUI project onto the Flutter Android profile."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.tables import AuditEvent, Project, ProjectProfile, StackProfile, WorkflowRun
from app.orchestration.common import ACTIVE_RUN_STATUSES


class MigrateMobileError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def migrate_maui_to_flutter(db: Session, project_id: str) -> Project:
    project = db.scalar(
        select(Project).options(selectinload(Project.profiles)).where(Project.id == project_id)
    )
    if not project:
        raise MigrateMobileError("not_found", "Project not found")

    active = db.scalar(
        select(WorkflowRun.id)
        .where(WorkflowRun.project_id == project_id, WorkflowRun.status.in_(ACTIVE_RUN_STATUSES))
        .limit(1)
    )
    if active:
        raise MigrateMobileError("run_already_active", "Finish or cancel the active run before migrating")

    keys = {item.profile_key: item for item in project.profiles}
    maui = keys.get("mobile-maui")
    flutter = keys.get("mobile-flutter")
    if maui is None and flutter is not None:
        return project
    if maui is None:
        raise MigrateMobileError("not_maui_project", "Project is not on mobile-maui")

    stack = db.get(StackProfile, "mobile-flutter")
    if not stack or stack.status != "active":
        raise MigrateMobileError("deferred_profile", "Profile mobile-flutter is not available")

    if flutter is None:
        maui.profile_key = "mobile-flutter"
        maui.target = "android"
    else:
        flutter.target = flutter.target or "android"
        db.delete(maui)

    db.add(
        AuditEvent(
            project_id=project.id,
            actor_type="user",
            actor_id="owner",
            action="project.mobile_migrated",
            entity_type="project",
            entity_id=project.id,
            payload_redacted={"from": "mobile-maui", "to": "mobile-flutter", "target": "android"},
        )
    )
    db.commit()
    db.refresh(project)
    return db.scalar(
        select(Project).options(selectinload(Project.profiles)).where(Project.id == project_id)
    )
