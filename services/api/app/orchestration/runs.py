from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models.tables import (
    Artifact,
    AuditEvent,
    Project,
    RepositoryBinding,
    RequirementVersion,
    Task,
    TaskDependency,
    WorkflowRun,
    WorkflowTemplate,
)
from app.orchestration.common import ACTIVE_RUN_STATUSES, _utcnow, run_progress
from app.orchestration.gates import _gated_task_keys, promote_ready_tasks
from app.services.connect_repo import EXISTING_CATEGORIES
from app.services.cost import platform_cost_month
from app.services.docker_status import docker_available


def _template_for_project(project: Project) -> str:
    if project.category in EXISTING_CATEGORIES:
        return "existing_change"
    keys = {item.profile_key for item in project.profiles}
    if ("mobile-flutter" in keys or "mobile-maui" in keys) and "web-next" not in keys:
        return "new_mobile"
    return "new_web_api"


def start_run(db: Session, project_id: str, *, template_key: str | None = None) -> WorkflowRun:
    project = db.scalar(
        select(Project)
        .options(selectinload(Project.profiles))
        .where(Project.id == project_id)
    )
    if not project:
        raise ValueError("not_found")
    if platform_cost_month(db) >= settings.monthly_platform_warn_eur:
        raise ValueError("platform_month_limit")
    if project.status not in ("planned", "building"):
        raise ValueError("project_not_planned")
    active = db.scalar(
        select(WorkflowRun)
        .where(WorkflowRun.project_id == project_id, WorkflowRun.status.in_(ACTIVE_RUN_STATUSES))
        .limit(1)
    )
    if active:
        raise ValueError("run_already_active")

    template_key = template_key or _template_for_project(project)
    template = db.get(WorkflowTemplate, template_key)
    if not template:
        raise ValueError("template_not_found")
    if template_key == "existing_change" or project.category in EXISTING_CATEGORIES:
        binding = db.get(RepositoryBinding, project_id)
        if binding is None or (binding.origin or "created") != "connected":
            raise ValueError("missing_repository")
    if template_key == "new_mobile":
        has_openapi = db.scalar(
            select(Artifact.id).where(Artifact.project_id == project_id, Artifact.type == "openapi")
        )
        profile_keys = {item.profile_key for item in project.profiles}
        if not has_openapi and "rest-fastapi" not in profile_keys:
            raise ValueError("missing_api_contract")

    version = db.scalar(
        select(RequirementVersion)
        .where(
            RequirementVersion.project_id == project_id,
            RequirementVersion.status == "approved",
        )
        .order_by(RequirementVersion.number.desc())
        .limit(1)
    )
    if not version:
        raise ValueError("no_approved_requirements")

    profile_keys = {p.profile_key for p in project.profiles}
    required_profiles = set(template.profile_keys or [])
    if not required_profiles.issubset(profile_keys):
        raise ValueError("missing_profiles")

    nodes = template.definition.get("nodes", [])
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("empty_template")
    if template_key == "new_mobile":
        has_openapi = db.scalar(
            select(Artifact.id).where(Artifact.project_id == project_id, Artifact.type == "openapi")
        )
        if has_openapi:
            trimmed = []
            for node in nodes:
                if not isinstance(node, dict) or node.get("key") == "api_contract":
                    continue
                item = dict(node)
                if item.get("key") == "screen_contract":
                    item["depends_on"] = []
                trimmed.append(item)
            nodes = trimmed

    run = WorkflowRun(
        project_id=project_id,
        template_key=template_key,
        requirement_version_id=version.id,
        status="pending",
        started_at=_utcnow(),
    )
    db.add(run)
    db.flush()

    key_to_task: dict[str, Task] = {}
    for index, node in enumerate(nodes):
        if not isinstance(node, dict):
            continue
        task = Task(
            run_id=run.id,
            key=str(node["key"]),
            title=str(node.get("title") or node["key"]),
            agent_key=str(node["agent_key"]),
            status="pending",
            ownership_globs=list(node.get("ownership_globs") or []),
            sort_order=index,
        )
        db.add(task)
        db.flush()
        key_to_task[task.key] = task

    for node in nodes:
        if not isinstance(node, dict):
            continue
        task = key_to_task.get(str(node["key"]))
        if not task:
            continue
        for dep_key in node.get("depends_on") or []:
            dep_task = key_to_task.get(str(dep_key))
            if dep_task:
                db.add(
                    TaskDependency(task_id=task.id, depends_on_task_id=dep_task.id)
                )

    project.status = "building"
    db.add(
        AuditEvent(
            project_id=project_id,
            actor_type="user",
            actor_id="owner",
            action="factory.run_started",
            entity_type="workflow_run",
            entity_id=run.id,
            payload_redacted={"template_key": template_key},
        )
    )
    db.flush()
    promote_ready_tasks(db, run.id)
    db.refresh(run)
    return run


def _open_gate_type(db: Session, run: WorkflowRun) -> str | None:
    held = _gated_task_keys(db, run)
    if not held:
        return None
    template = db.get(WorkflowTemplate, run.template_key)
    gates = (template.definition or {}).get("gates") if template else []
    if not isinstance(gates, list):
        return None
    for gate in gates:
        if isinstance(gate, dict) and str(gate.get("after") or "") in held:
            return str(gate.get("approval_type") or "") or None
    return None


def run_to_dict(db: Session, run: WorkflowRun) -> dict:
    available, _ = docker_available()
    tasks = sorted(run.tasks, key=lambda t: t.sort_order)
    binding = db.get(RepositoryBinding, run.project_id)
    project = db.get(Project, run.project_id)
    limit = "ok"
    budget = float(project.budget_eur) if project else 0.0
    if project:
        from app.services.cost import project_budget_snapshot

        snap = project_budget_snapshot(db, project)
        limit = str(snap["limit_state"])
        budget = float(snap["budget_eur"])
    return {
        "id": run.id,
        "project_id": run.project_id,
        "template_key": run.template_key,
        "requirement_version_id": run.requirement_version_id,
        "status": run.status,
        "progress_percent": run_progress(tasks),
        "tasks": tasks,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "created_at": run.created_at,
        "docker_available": available,
        "open_gate": _open_gate_type(db, run),
        "pull_request_url": binding.pull_request_url if binding else None,
        "cost_actual_eur": float(sum(float(item.actual_eur or 0) for item in tasks)),
        "cost_reserved_eur": float(
            sum(
                float(item.reserved_eur or 0)
                for item in tasks
                if item.status in ("running", "blocked")
            )
        ),
        "budget_eur": budget,
        "limit_state": limit,
    }


def _mark_run_succeeded(db: Session, run: WorkflowRun) -> None:
    if run.status != "succeeded":
        return
    project = db.get(Project, run.project_id)
    if project:
        project.status = "planned"
    already = db.scalar(
        select(AuditEvent.id).where(
            AuditEvent.entity_id == run.id,
            AuditEvent.action == "factory.run_succeeded",
        )
    )
    if already:
        return
    db.add(
        AuditEvent(
            project_id=run.project_id,
            actor_type="engine",
            actor_id="factory",
            action="factory.run_succeeded",
            entity_type="workflow_run",
            entity_id=run.id,
        )
    )
