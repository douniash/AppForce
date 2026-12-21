from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.db import get_db
from app.models.tables import AuditEvent, Project, ProjectProfile, StackProfile, UsageRecord, User, WorkflowRun
from app.orchestration.common import run_progress
from app.schemas.common import error_dict
from app.schemas.cost import ProjectCostOut, UsageRecordOut
from app.schemas.memory import CiReport, PreviewOut, ScanOut
from app.schemas.projects import (
    BudgetPatch,
    ProjectCreate,
    ProjectDeleteOut,
    ProjectOut,
    ProjectProfileOut,
    RepositoryConnect,
    RepositoryOut,
)
from app.services.cost import (
    cost_breakdown,
    project_budget_snapshot,
    project_cost_totals,
    resume_budget_paused_tasks,
)
from app.services.inbox import involvement_counts_for_projects, open_approval_counts
from app.services.delete_project import DeleteProjectError, delete_project
from app.services.ci import latest_ci, record_ci_status, refresh_project_ci
from app.services.migrate_mobile import MigrateMobileError, migrate_maui_to_flutter
from app.services.preview import preview_status, start_web_preview, stop_preview
from app.services.connect_repo import (
    EXISTING_CATEGORIES,
    ConnectRepoError,
    connect_existing_repo,
    repository_status,
)
from app.services.intelligence import latest_intelligence, store_intelligence
from app.services.sandbox import workspace_dir
from app.services.security_scan import latest_scan, run_dependency_scan, store_scan
from app.services.teams import ensure_default_team
from app.services.worktree import REPOS_ROOT

router = APIRouter(prefix="/projects", tags=["projects"])


def _latest_run_stats(db: Session, project_ids: list[str]) -> dict[str, dict[str, float | int | str | None]]:
    stats = {
        project_id: {
            "progress_percent": 0.0,
            "running_agents": 0,
            "agent_count": 0,
            "latest_run_status": None,
            "active_task_title": None,
        }
        for project_id in project_ids
    }
    if not project_ids:
        return stats
    runs = db.scalars(
        select(WorkflowRun)
        .options(selectinload(WorkflowRun.tasks))
        .where(WorkflowRun.project_id.in_(project_ids))
        .order_by(WorkflowRun.created_at.desc())
    ).all()
    seen: set[str] = set()
    for run in runs:
        if run.project_id in seen:
            continue
        seen.add(run.project_id)
        tasks = list(run.tasks)
        active = next((task for task in tasks if task.status == "running"), None)
        if active is None:
            active = next((task for task in tasks if task.status == "ready"), None)
        if active is None:
            active = next((task for task in tasks if task.status == "blocked"), None)
        stats[run.project_id] = {
            "progress_percent": run_progress(tasks),
            "running_agents": len({task.agent_key for task in tasks if task.status == "running"}),
            "agent_count": len({task.agent_key for task in tasks}),
            "latest_run_status": run.status,
            "active_task_title": active.title if active else None,
        }
    return stats


def _project_to_out(
    project: Project,
    *,
    open_approvals: int = 0,
    pending_involvement: int = 0,
    cost_month_eur: float = 0.0,
    cost_actual_eur: float = 0.0,
    progress_percent: float = 0.0,
    running_agents: int = 0,
    agent_count: int = 0,
    latest_run_status: str | None = None,
    active_task_title: str | None = None,
) -> ProjectOut:
    return ProjectOut(
        id=project.id,
        name=project.name,
        category=project.category,
        status=project.status,
        autonomy=project.autonomy,
        budget_eur=float(project.budget_eur),
        currency=project.currency,
        profiles=[
            ProjectProfileOut(profile_key=p.profile_key, target=p.target) for p in project.profiles
        ],
        progress_percent=progress_percent,
        running_agents=running_agents,
        agent_count=agent_count,
        latest_run_status=latest_run_status,
        active_task_title=active_task_title,
        open_approvals=open_approvals,
        pending_involvement=pending_involvement,
        cost_month_eur=cost_month_eur,
        cost_actual_eur=cost_actual_eur,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)) -> list[ProjectOut]:
    projects = db.scalars(
        select(Project)
        .options(selectinload(Project.profiles))
        .order_by(Project.created_at.desc())
    ).all()
    ids = [p.id for p in projects]
    approvals = open_approval_counts(db)
    involvement = involvement_counts_for_projects(db, ids)
    run_stats = _latest_run_stats(db, ids)
    return [
        _project_to_out(
            p,
            open_approvals=approvals.get(p.id, 0),
            pending_involvement=involvement.get(p.id, 0),
            **project_cost_totals(db, p.id),
            **run_stats.get(p.id, {}),
        )
        for p in projects
    ]


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectCreate, request: Request, db: Session = Depends(get_db)) -> ProjectOut:
    owner = request.state.user
    if not owner:
        raise HTTPException(status_code=503, detail=error_dict("not_ready", "Owner user not seeded"))
    team = ensure_default_team(db)

    for profile_key in body.profiles:
        stack = db.get(StackProfile, profile_key)
        if not stack:
            raise HTTPException(
                status_code=422,
                detail=error_dict("unknown_profile", f"Unknown profile: {profile_key}"),
            )
        if stack.status == "deferred":
            raise HTTPException(
                status_code=422,
                detail=error_dict(
                    "deferred_profile",
                    f"Profile {profile_key} is not available in this phase",
                ),
            )
    if "mobile-flutter" in body.profiles and body.mobile_target not in (None, "android"):
        raise HTTPException(
            status_code=422,
            detail=error_dict("mobile_target_required", "Choose android for mobile-flutter"),
        )
    if body.category in EXISTING_CATEGORIES and not (body.existing_repo or "").strip():
        raise HTTPException(
            status_code=422,
            detail=error_dict("existing_repo_required", "Connect an existing GitHub repository for this category"),
        )
    if body.category == "new_application" and body.existing_repo:
        raise HTTPException(
            status_code=422,
            detail=error_dict("existing_repo_not_allowed", "New applications create their own repository"),
        )

    project = Project(
        owner_id=owner.id,
        team_id=team.id,
        name=body.name,
        category=body.category,
        status="draft",
        autonomy=body.autonomy,
        budget_eur=body.budget_eur,
    )
    db.add(project)
    db.flush()

    for profile_key in body.profiles:
        target = (body.mobile_target or "android") if profile_key == "mobile-flutter" else None
        db.add(ProjectProfile(project_id=project.id, profile_key=profile_key, target=target))

    db.add(
        AuditEvent(
            project_id=project.id,
            actor_type="user",
            actor_id=owner.id,
            action="project.created",
            entity_type="project",
            entity_id=project.id,
            payload_redacted={"name": body.name, "profiles": body.profiles},
        )
    )
    db.commit()
    db.refresh(project)
    if body.existing_repo:
        try:
            connect_existing_repo(db, project, body.existing_repo)
        except ConnectRepoError as exc:
            status = 503 if exc.code == "github_unavailable" else 404 if exc.code == "repo_not_found" else 422
            raise HTTPException(status_code=status, detail=error_dict(exc.code, exc.message)) from exc
    project = db.scalar(
        select(Project).options(selectinload(Project.profiles)).where(Project.id == project.id)
    )
    assert project
    costs = project_cost_totals(db, project.id)
    return _project_to_out(
        project,
        open_approvals=open_approval_counts(db).get(project.id, 0),
        pending_involvement=involvement_counts_for_projects(db, [project.id]).get(project.id, 0),
        cost_month_eur=costs["cost_month_eur"],
        cost_actual_eur=costs["cost_actual_eur"],
        **_latest_run_stats(db, [project.id]).get(project.id, {}),
    )


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, db: Session = Depends(get_db)) -> ProjectOut:
    project = db.scalar(
        select(Project).options(selectinload(Project.profiles)).where(Project.id == project_id)
    )
    if not project:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Project not found"))
    costs = project_cost_totals(db, project_id)
    return _project_to_out(
        project,
        open_approvals=open_approval_counts(db).get(project.id, 0),
        pending_involvement=involvement_counts_for_projects(db, [project.id]).get(project.id, 0),
        cost_month_eur=costs["cost_month_eur"],
        cost_actual_eur=costs["cost_actual_eur"],
        **_latest_run_stats(db, [project.id]).get(project.id, {}),
    )


@router.get("/{project_id}/cost", response_model=ProjectCostOut)
def get_project_cost(project_id: str, db: Session = Depends(get_db)) -> ProjectCostOut:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Project not found"))
    snap = project_budget_snapshot(db, project)
    breakdown = cost_breakdown(db, project_id)
    actual_month = float(snap["actual_month_eur"])
    recent_rows = db.scalars(
        select(UsageRecord)
        .where(UsageRecord.project_id == project_id)
        .order_by(UsageRecord.created_at.desc())
        .limit(15)
    ).all()
    return ProjectCostOut(
        project_id=project_id,
        budget_eur=float(snap["budget_eur"]),
        reserved_eur=float(snap["reserved_eur"]),
        actual_eur=float(snap["actual_eur"]),
        actual_month_eur=actual_month,
        remaining_eur=float(snap["remaining_eur"]),
        percent_of_budget=float(snap["percent_of_budget"]),
        limit_state=str(snap["limit_state"]),
        estimated_usd_month=round(actual_month / settings.usd_to_eur, 4),
        estimate_ai_eur=float(snap["reserved_eur"]),
        actual_ai_eur=float(snap["actual_eur"]),
        infrastructure_eur=0.0,
        storage_eur=0.0,
        external_api_eur=0.0,
        by_agent=breakdown["by_agent"],
        by_model=breakdown["by_model"],
        recent=[UsageRecordOut.model_validate(r) for r in recent_rows],
    )


def _require_project(db: Session, project_id: str) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Project not found"))
    return project


@router.get("/{project_id}/preview", response_model=PreviewOut)
def get_preview(project_id: str, db: Session = Depends(get_db)) -> PreviewOut:
    _require_project(db, project_id)
    return PreviewOut(**preview_status(project_id))


@router.post("/{project_id}/preview", response_model=PreviewOut)
def start_preview(project_id: str, db: Session = Depends(get_db)) -> PreviewOut:
    project = _require_project(db, project_id)
    keys = {row.profile_key for row in project.profiles}
    if "web-next" not in keys:
        raise HTTPException(
            status_code=422,
            detail=error_dict("preview_unavailable", "Preview is available for the web profile"),
        )
    try:
        return PreviewOut(**start_web_preview(project_id, workspace_dir(project_id)))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=error_dict("preview_failed", str(exc))) from exc


@router.delete("/{project_id}/preview", response_model=PreviewOut)
def stop_project_preview(project_id: str, db: Session = Depends(get_db)) -> PreviewOut:
    _require_project(db, project_id)
    stop_preview(project_id)
    return PreviewOut(**preview_status(project_id))


@router.get("/{project_id}/ci")
def get_ci(project_id: str, db: Session = Depends(get_db)) -> dict:
    _require_project(db, project_id)
    return latest_ci(db, project_id) or {"status": "pending", "detail": "No CI result stored yet."}


@router.post("/{project_id}/ci")
def report_ci(project_id: str, body: CiReport, db: Session = Depends(get_db)) -> dict:
    _require_project(db, project_id)
    run = db.scalar(
        select(WorkflowRun)
        .where(WorkflowRun.project_id == project_id)
        .order_by(WorkflowRun.created_at.desc())
    )
    if run:
        run = db.scalar(
            select(WorkflowRun).options(selectinload(WorkflowRun.tasks)).where(WorkflowRun.id == run.id)
        )
    record_ci_status(db, project_id, status=body.status, detail=body.detail, run=run)
    db.commit()
    return latest_ci(db, project_id) or {"status": body.status, "detail": body.detail}


@router.post("/{project_id}/ci/refresh")
def refresh_ci(project_id: str, db: Session = Depends(get_db)) -> dict:
    project = _require_project(db, project_id)
    return refresh_project_ci(db, project)


@router.get("/{project_id}/security-scan")
def get_scan(project_id: str, db: Session = Depends(get_db)) -> dict:
    _require_project(db, project_id)
    return latest_scan(db, project_id) or {"critical": 0, "findings": [], "status": "pending"}


@router.post("/{project_id}/security-scan", response_model=ScanOut)
def run_scan(project_id: str, db: Session = Depends(get_db)) -> ScanOut:
    _require_project(db, project_id)
    result = run_dependency_scan(project_id, workspace_dir(project_id))
    store_scan(db, project_id, result)
    db.commit()
    return ScanOut(
        critical=int(result.get("critical") or 0),
        findings=list(result.get("findings") or []),
        status=str(result.get("status") or "completed"),
        notes=list(result.get("notes") or []),
        detail=result.get("detail"),
    )


@router.delete("/{project_id}", response_model=ProjectDeleteOut)
def remove_project(project_id: str, db: Session = Depends(get_db)) -> ProjectDeleteOut:
    try:
        result = delete_project(db, project_id)
    except DeleteProjectError as exc:
        raise HTTPException(status_code=404, detail=error_dict(exc.code, str(exc))) from exc
    return ProjectDeleteOut(**result)


@router.post("/{project_id}/archive", response_model=ProjectOut)
def archive_project(project_id: str, db: Session = Depends(get_db)) -> ProjectOut:
    project = db.scalar(
        select(Project).options(selectinload(Project.profiles)).where(Project.id == project_id)
    )
    if not project:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Project not found"))
    project.status = "archived"
    db.commit()
    db.refresh(project)
    costs = project_cost_totals(db, project.id)
    return _project_to_out(
        project,
        open_approvals=open_approval_counts(db).get(project.id, 0),
        pending_involvement=involvement_counts_for_projects(db, [project.id]).get(project.id, 0),
        cost_month_eur=costs["cost_month_eur"],
        cost_actual_eur=costs["cost_actual_eur"],
        **_latest_run_stats(db, [project.id]).get(project.id, {}),
    )


@router.post("/{project_id}/migrate-mobile", response_model=ProjectOut)
def migrate_mobile(project_id: str, db: Session = Depends(get_db)) -> ProjectOut:
    try:
        project = migrate_maui_to_flutter(db, project_id)
    except MigrateMobileError as exc:
        status = 404 if exc.code == "not_found" else 409 if exc.code == "run_already_active" else 422
        raise HTTPException(status_code=status, detail=error_dict(exc.code, str(exc))) from exc
    costs = project_cost_totals(db, project.id)
    return _project_to_out(
        project,
        open_approvals=open_approval_counts(db).get(project.id, 0),
        pending_involvement=involvement_counts_for_projects(db, [project.id]).get(project.id, 0),
        cost_month_eur=costs["cost_month_eur"],
        cost_actual_eur=costs["cost_actual_eur"],
        **_latest_run_stats(db, [project.id]).get(project.id, {}),
    )


@router.patch("/{project_id}/budget", response_model=ProjectOut)
def patch_budget(
    project_id: str, body: BudgetPatch, db: Session = Depends(get_db)
) -> ProjectOut:
    project = db.scalar(
        select(Project).options(selectinload(Project.profiles)).where(Project.id == project_id)
    )
    if not project:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Project not found"))
    snap = project_budget_snapshot(db, project)
    floor = float(snap["actual_eur"]) + float(snap["reserved_eur"])
    if body.budget_eur < floor:
        raise HTTPException(
            status_code=409,
            detail=error_dict(
                "budget_below_spend",
                f"Budget cannot go below spent plus reserved EUR {floor:.2f}",
            ),
        )
    previous = float(project.budget_eur)
    project.budget_eur = body.budget_eur
    db.add(
        AuditEvent(
            project_id=project.id,
            actor_type="user",
            actor_id="owner",
            action="project.budget_updated",
            entity_type="project",
            entity_id=project.id,
            payload_redacted={"from_eur": previous, "to_eur": body.budget_eur},
        )
    )
    if body.budget_eur > previous:
        resume_budget_paused_tasks(db, project.id)
    db.commit()
    db.refresh(project)
    costs = project_cost_totals(db, project.id)
    return _project_to_out(
        project,
        open_approvals=open_approval_counts(db).get(project.id, 0),
        pending_involvement=involvement_counts_for_projects(db, [project.id]).get(project.id, 0),
        cost_month_eur=costs["cost_month_eur"],
        cost_actual_eur=costs["cost_actual_eur"],
        **_latest_run_stats(db, [project.id]).get(project.id, {}),
    )


def _require_project(db: Session, project_id: str) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Project not found"))
    return project


@router.get("/{project_id}/repository", response_model=RepositoryOut)
def get_project_repository(project_id: str, db: Session = Depends(get_db)) -> RepositoryOut:
    _require_project(db, project_id)
    return RepositoryOut(**repository_status(db, project_id))


@router.post("/{project_id}/repository", response_model=RepositoryOut)
def connect_project_repository(
    project_id: str, body: RepositoryConnect, db: Session = Depends(get_db)
) -> RepositoryOut:
    project = _require_project(db, project_id)
    try:
        connect_existing_repo(db, project, body.repo)
    except ConnectRepoError as exc:
        status = 503 if exc.code == "github_unavailable" else 404 if exc.code == "repo_not_found" else 422
        raise HTTPException(status_code=status, detail=error_dict(exc.code, exc.message)) from exc
    return RepositoryOut(**repository_status(db, project_id))


@router.get("/{project_id}/intelligence")
def get_project_intelligence(project_id: str, db: Session = Depends(get_db)) -> dict:
    _require_project(db, project_id)
    report = latest_intelligence(db, project_id)
    return {"project_id": project_id, "report": report}


@router.post("/{project_id}/intelligence")
def scan_project_intelligence(project_id: str, db: Session = Depends(get_db)) -> dict:
    project = _require_project(db, project_id)
    status = repository_status(db, project_id)
    if not status["connected"]:
        raise HTTPException(
            status_code=409,
            detail=error_dict("missing_repository", "Connect a repository before scanning it"),
        )
    root = REPOS_ROOT / project.id
    if not root.is_dir():
        raise HTTPException(
            status_code=409,
            detail=error_dict("missing_checkout", "The local repository checkout is missing"),
        )
    report = store_intelligence(db, project, root)
    db.commit()
    return {"project_id": project_id, "report": report}