"""P9 maintenance intake, tickets, and ticket source control."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.tables import (
    Artifact,
    MaintenanceTicket,
    Project,
    ProjectProfile,
    RepositoryBinding,
    StackProfile,
    Task,
    TaskDependency,
    WorkflowRun,
    WorkflowTemplate,
)
from app.orchestration.common import ACTIVE_RUN_STATUSES, _utcnow
from app.orchestration.gates import promote_ready_tasks
from app.services.connect_repo import ConnectRepoError, connect_existing_repo
from app.services.github_publish import PublishError, _ensure_remote, _owner, github_ready
from app.services.intelligence import latest_intelligence, store_intelligence
from app.services.stack_detect import ACTIVE_PROFILES, detect_stack
from app.services.teams import ensure_default_team
from app.services.github_publish import is_project_checkout
from app.services.preview import preview_status, start_web_preview, stop_preview
from app.services.worktree import REPOS_ROOT, WORKTREES_ROOT, WorktreeError, ensure_project_repo

MAX_ZIP_BYTES = 40 * 1024 * 1024
TICKET_KINDS = {"update", "upgrade", "extend"}
OPEN_TICKET_STATUSES = {"draft", "awaiting_approval", "running", "blocked"}


class MaintenanceError(RuntimeError):
    def __init__(self, code: str, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def upload_zip(db: Session, *, name: str, owner_id: str, payload: bytes) -> Project:
    if not payload:
        raise MaintenanceError("empty_zip", "ZIP file is empty", 422)
    if len(payload) > MAX_ZIP_BYTES:
        raise MaintenanceError("zip_too_large", "ZIP must be 40 MB or smaller", 422)
    team = ensure_default_team(db)
    project = Project(
        owner_id=owner_id,
        team_id=team.id,
        name=name.strip() or "Uploaded project",
        category="maintenance",
        status="draft",
        budget_eur=50,
        profiles_confirmed=False,
    )
    db.add(project)
    db.flush()
    local = REPOS_ROOT / project.id
    if local.exists():
        shutil.rmtree(local, ignore_errors=True)
    local.mkdir(parents=True, exist_ok=True)
    _extract_zip(payload, local)
    _init_local_git(local)
    binding = RepositoryBinding(
        project_id=project.id,
        github_owner=None,
        github_repo=None,
        default_branch="develop",
        develop_branch="develop",
        remote_url=None,
        origin="uploaded",
    )
    db.add(binding)
    _store_scan(db, project, local)
    db.commit()
    db.refresh(project)
    return project


def choose_storage(db: Session, project: Project, destination: str) -> RepositoryBinding:
    binding = db.get(RepositoryBinding, project.id)
    if binding is None or binding.origin != "uploaded":
        raise MaintenanceError("not_uploaded", "Only an uploaded project chooses storage", 422)
    if destination not in {"local", "github"}:
        raise MaintenanceError("invalid_destination", "Choose local or github", 422)
    if destination == "local":
        binding.storage_choice = "local"
        db.commit()
        return binding
    if binding.remote_url:
        return binding
    ready, message = github_ready()
    if not ready:
        raise MaintenanceError("github_unavailable", message, 503)
    try:
        owner, repo = _ensure_remote(_owner(), project)
    except PublishError as exc:
        raise MaintenanceError("github_publish_failed", str(exc)[:500], 503) from exc
    remote = f"https://github.com/{owner}/{repo}.git"
    binding.github_owner = owner
    binding.github_repo = repo
    binding.remote_url = remote
    binding.storage_choice = "github"
    db.commit()
    db.refresh(binding)
    return binding


def connect_github_maintenance(db: Session, *, name: str, owner_id: str, repo: str) -> Project:
    team = ensure_default_team(db)
    project = Project(
        owner_id=owner_id,
        team_id=team.id,
        name=name.strip() or repo,
        category="maintenance",
        status="draft",
        budget_eur=50,
        profiles_confirmed=False,
    )
    db.add(project)
    db.flush()
    try:
        connect_existing_repo(db, project, repo)
    except ConnectRepoError as exc:
        db.rollback()
        raise MaintenanceError(exc.code, exc.message, 422) from exc
    local = REPOS_ROOT / project.id
    _store_scan(db, project, local)
    db.commit()
    db.refresh(project)
    return project


def convert_to_maintenance(db: Session, project: Project) -> Project:
    active = db.scalar(
        select(WorkflowRun.id).where(
            WorkflowRun.project_id == project.id,
            WorkflowRun.status.in_(ACTIVE_RUN_STATUSES),
            WorkflowRun.ticket_id.is_(None),
        )
    )
    if active:
        raise MaintenanceError("run_active", "Finish or cancel the factory run before switching to maintenance")
    project.category = "maintenance"
    project.profiles_confirmed = True
    db.commit()
    db.refresh(project)
    return project


def confirm_profiles(db: Session, project: Project, profiles: list[str]) -> Project:
    if not profiles:
        raise MaintenanceError("profiles_required", "Confirm at least one profile", 422)
    for key in profiles:
        stack = db.get(StackProfile, key)
        if stack is None or stack.status != "active" or key not in ACTIVE_PROFILES:
            raise MaintenanceError("invalid_profile", f"Profile {key} cannot be confirmed", 422)
    for row in list(project.profiles):
        db.delete(row)
    db.flush()
    for key in profiles:
        db.add(ProjectProfile(project_id=project.id, profile_key=key, target="android" if key == "mobile-flutter" else None))
    project.profiles_confirmed = True
    db.commit()
    reloaded = db.scalar(select(Project).options(selectinload(Project.profiles)).where(Project.id == project.id))
    return reloaded or project


def scan_project(db: Session, project: Project) -> dict:
    local = REPOS_ROOT / project.id
    return _store_scan(db, project, local)


def latest_scan(db: Session, project_id: str) -> dict | None:
    row = db.scalar(
        select(Artifact)
        .where(Artifact.project_id == project_id, Artifact.type == "stack_scan")
        .order_by(Artifact.created_at.desc())
    )
    if not row:
        return None
    try:
        data = json.loads(row.body)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def create_ticket(db: Session, project: Project, *, title: str, body: str, kind: str) -> MaintenanceTicket:
    _require_ready(db, project)
    if kind not in TICKET_KINDS:
        raise MaintenanceError("invalid_kind", "Kind must be update, upgrade, or extend", 422)
    ticket = MaintenanceTicket(project_id=project.id, title=title, body=body, kind=kind, status="draft")
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


def plan_ticket(db: Session, ticket: MaintenanceTicket) -> MaintenanceTicket:
    if ticket.status not in {"draft", "awaiting_approval"}:
        raise MaintenanceError("ticket_locked", "Only a draft ticket can receive a plan")
    project = db.get(Project, ticket.project_id)
    scan = latest_scan(db, ticket.project_id) or {}
    intel = latest_intelligence(db, ticket.project_id) or {}
    ticket.plan_summary = (
        f"Ticket: {ticket.title}\n"
        f"Kind: {ticket.kind}\n"
        f"Request: {ticket.body}\n"
        f"Detected profiles: {', '.join(scan.get('profiles') or []) or 'none'}\n"
        f"Unknown stack: {', '.join(scan.get('unknown') or []) or 'none'}\n"
        f"Files in scan: {intel.get('file_count', 0)}\n"
        "Steps:\n"
        "1. Read the repository intelligence.\n"
        "2. Apply the requested change on the ticket branch.\n"
        "3. Run the existing tests.\n"
        "4. Review the diff. The change stays on the ticket branch."
    )
    ticket.status = "awaiting_approval"
    db.commit()
    db.refresh(ticket)
    return ticket


def decide_ticket(db: Session, ticket: MaintenanceTicket, decision: str) -> MaintenanceTicket:
    if ticket.status != "awaiting_approval":
        raise MaintenanceError("not_awaiting", "Ticket is not waiting for plan approval")
    if decision == "rejected":
        ticket.status = "draft"
        db.commit()
        db.refresh(ticket)
        return ticket
    if decision != "approved":
        raise MaintenanceError("invalid_decision", "Decision must be approved or rejected", 422)
    project = db.scalar(select(Project).options(selectinload(Project.profiles)).where(Project.id == ticket.project_id))
    if project is None:
        raise MaintenanceError("not_found", "Project not found", 404)
    ticket.branch = f"ticket/{ticket.id[:8]}"
    try:
        ensure_project_repo(db, project)
    except WorktreeError as exc:
        raise MaintenanceError("missing_checkout", str(exc), 409) from exc
    _ensure_ticket_branch(project.id, ticket.branch)
    run = _start_ticket_run(db, project, ticket)
    ticket.run_id = run.id
    ticket.status = "running"
    ticket.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(ticket)
    return ticket


def complete_ticket(db: Session, ticket: MaintenanceTicket) -> MaintenanceTicket:
    if ticket.status not in {"running", "blocked"}:
        raise MaintenanceError("not_completeable", "Only a running or blocked ticket can be marked complete")
    now = datetime.now(timezone.utc)
    ticket.status = "archived"
    ticket.completed_at = now
    ticket.archived_at = now
    db.commit()
    db.refresh(ticket)
    return ticket


def start_maintenance_preview(db: Session, project: Project, branch: str | None = None) -> dict:
    keys = {row.profile_key for row in project.profiles}
    if "web-next" not in keys:
        raise MaintenanceError("preview_unavailable", "Live site is available for the web profile", 422)
    chosen = (branch or "").strip() or _default_preview_branch(db, project.id)
    if chosen != "develop" and not chosen.startswith("ticket/"):
        raise MaintenanceError("invalid_branch", "Preview branch must be develop or a ticket branch", 422)
    try:
        root = _preview_checkout(db, project, chosen)
        started = start_web_preview(project.id, root)
    except (WorktreeError, RuntimeError) as exc:
        raise MaintenanceError("preview_failed", str(exc), 503) from exc
    started["branch"] = chosen
    return started


def stop_maintenance_preview(project_id: str) -> dict:
    stop_preview(project_id)
    status = preview_status(project_id)
    status["branch"] = None
    return status


def maintenance_preview_status(project_id: str) -> dict:
    status = preview_status(project_id)
    status["branch"] = None
    return status


def _default_preview_branch(db: Session, project_id: str) -> str:
    ticket = db.scalar(
        select(MaintenanceTicket)
        .where(
            MaintenanceTicket.project_id == project_id,
            MaintenanceTicket.status.in_(("running", "blocked")),
            MaintenanceTicket.branch.is_not(None),
        )
        .order_by(MaintenanceTicket.created_at.desc())
    )
    return ticket.branch if ticket and ticket.branch else "develop"


def _preview_checkout(db: Session, project: Project, branch: str) -> Path:
    repo = ensure_project_repo(db, project)
    exists = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    if exists.returncode != 0:
        raise MaintenanceError("missing_branch", f"Branch {branch} is missing", 409)
    path = WORKTREES_ROOT / project.id / "live-preview"
    if path.exists():
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(path)],
            cwd=repo,
            capture_output=True,
            text=True,
            check=False,
        )
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    _git(repo, ["worktree", "add", "--detach", str(path), branch])
    return path


def ticket_source(db: Session, ticket: MaintenanceTicket) -> dict:
    local = REPOS_ROOT / ticket.project_id
    if not is_project_checkout(local):
        raise MaintenanceError("missing_checkout", "The local repository checkout is missing", 404)
    branch = ticket.branch or "develop"
    files = _git(local, ["ls-tree", "-r", "--name-only", branch]).splitlines()
    commits = []
    log = _git(local, ["log", "--format=%H%x09%s", f"develop..{branch}"]) if ticket.branch else ""
    for line in log.splitlines():
        sha, _, subject = line.partition("\t")
        commits.append({"sha": sha, "subject": subject})
    diff = _git(local, ["diff", f"develop...{branch}"]) if ticket.branch else ""
    return {
        "branch": branch,
        "base": "develop",
        "files": files[:400],
        "commits": commits,
        "diff": diff[:20000],
    }


def list_maintenance(db: Session) -> dict:
    projects = db.scalars(
        select(Project).options(selectinload(Project.profiles)).where(Project.category == "maintenance").order_by(Project.created_at.desc())
    ).all()
    tickets = db.scalars(
        select(MaintenanceTicket)
        .where(MaintenanceTicket.status.in_(tuple(OPEN_TICKET_STATUSES)))
        .order_by(MaintenanceTicket.created_at.desc())
    ).all()
    return {
        "projects": [_project_out(db, project) for project in projects],
        "draft": [_ticket_out(row) for row in tickets if row.status == "draft"],
        "running": [_ticket_out(row) for row in tickets if row.status == "running"],
        "waiting": [_ticket_out(row) for row in tickets if row.status in {"awaiting_approval", "blocked"}],
    }


def project_detail(db: Session, project: Project) -> dict:
    tickets = db.scalars(
        select(MaintenanceTicket).where(MaintenanceTicket.project_id == project.id).order_by(MaintenanceTicket.created_at.desc())
    ).all()
    binding = db.get(RepositoryBinding, project.id)
    return {
        **_project_out(db, project),
        "scan": latest_scan(db, project.id),
        "repository": {
            "origin": binding.origin if binding else None,
            "github_owner": binding.github_owner if binding else None,
            "github_repo": binding.github_repo if binding else None,
            "needs_storage_choice": bool(binding and binding.origin == "uploaded" and not binding.storage_choice),
        },
        "tickets": [_ticket_out(row) for row in tickets if row.status != "archived"],
        "completed_tickets": [_ticket_out(row) for row in tickets if row.status == "archived"],
    }


def _project_out(db: Session, project: Project) -> dict:
    return {
        "id": project.id,
        "name": project.name,
        "category": project.category,
        "status": project.status,
        "profiles_confirmed": project.profiles_confirmed,
        "profiles": [row.profile_key for row in project.profiles],
    }


def _ticket_out(ticket: MaintenanceTicket) -> dict:
    return {
        "id": ticket.id,
        "project_id": ticket.project_id,
        "title": ticket.title,
        "body": ticket.body,
        "kind": ticket.kind,
        "status": ticket.status,
        "branch": ticket.branch,
        "plan_summary": ticket.plan_summary,
        "run_id": ticket.run_id,
    }


def _require_ready(db: Session, project: Project) -> None:
    if project.category != "maintenance":
        raise MaintenanceError("not_maintenance", "Convert the project to maintenance first")
    if not project.profiles_confirmed:
        raise MaintenanceError("profiles_unconfirmed", "Confirm the detected profiles before opening a ticket")
    if db.get(RepositoryBinding, project.id) is None:
        raise MaintenanceError("missing_repository", "Connect or upload a repository first")


def _store_scan(db: Session, project: Project, local: Path) -> dict:
    report = detect_stack(local)
    store_intelligence(db, project, local)
    db.add(Artifact(project_id=project.id, type="stack_scan", title="Stack scan", body=json.dumps(report, indent=2)))
    db.flush()
    return report


def _extract_zip(payload: bytes, dest: Path) -> None:
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile as exc:
        raise MaintenanceError("invalid_zip", "The upload is not a ZIP file", 422) from exc
    names = [info.filename.replace("\\", "/") for info in archive.infolist() if not info.is_dir()]
    prefix = _common_prefix(names)
    for info in archive.infolist():
        name = info.filename.replace("\\", "/")
        if name.endswith("/") or name.startswith("__MACOSX/"):
            continue
        relative = name[len(prefix) :] if prefix and name.startswith(prefix) else name
        if not relative or relative.startswith("/") or ".." in Path(relative).parts:
            raise MaintenanceError("unsafe_zip", "ZIP contains an unsafe path", 422)
        target = dest / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(info) as source, target.open("wb") as out:
            shutil.copyfileobj(source, out)


def _common_prefix(names: list[str]) -> str:
    if not names:
        return ""
    first = names[0].split("/", 1)
    if len(first) == 1:
        return ""
    root = first[0] + "/"
    if all(name.startswith(root) for name in names):
        return root
    return ""


def _init_local_git(local: Path) -> None:
    _git(local, ["init", "-b", "develop"])
    _git(local, ["config", "user.name", "AppForge"])
    _git(local, ["config", "user.email", "noreply@users.noreply.github.com"])
    _git(local, ["add", "."])
    _git(local, ["commit", "-m", "Import uploaded project"])


def _ensure_ticket_branch(project_id: str, branch: str) -> None:
    local = REPOS_ROOT / project_id
    if not is_project_checkout(local):
        raise MaintenanceError("missing_checkout", "The local repository checkout is missing", 404)
    develop = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", "refs/heads/develop"],
        cwd=local,
        capture_output=True,
        text=True,
        check=False,
    )
    if develop.returncode != 0:
        raise MaintenanceError("missing_develop", "The project repository has no develop branch", 409)
    exists = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
        cwd=local,
        capture_output=True,
        text=True,
        check=False,
    )
    if exists.returncode != 0:
        _git(local, ["branch", branch, "develop"])


def apply_ticket_now(db: Session, ticket: MaintenanceTicket) -> MaintenanceTicket:
    if ticket.status not in {"running", "blocked"}:
        raise MaintenanceError("not_running", "Approve the plan before the ticket agent applies the change")
    if not ticket.branch:
        raise MaintenanceError("missing_branch", "Ticket branch is missing")
    project = db.scalar(select(Project).options(selectinload(Project.profiles)).where(Project.id == ticket.project_id))
    if project is None:
        raise MaintenanceError("not_found", "Project not found", 404)
    if ticket.run_id:
        current = db.get(WorkflowRun, ticket.run_id)
        if current and current.status in ACTIVE_RUN_STATUSES and current.template_key == "ticket_change":
            raise MaintenanceError("run_active", "The ticket agent is already working on this ticket")
    run = _start_ticket_run(db, project, ticket)
    ticket.run_id = run.id
    ticket.status = "running"
    db.commit()
    db.refresh(ticket)
    return ticket


def _start_ticket_run(db: Session, project: Project, ticket: MaintenanceTicket) -> WorkflowRun:
    template = db.get(WorkflowTemplate, "ticket_change")
    if template is None:
        raise MaintenanceError("template_not_found", "ticket_change template is missing", 500)
    run = WorkflowRun(
        project_id=project.id,
        template_key="ticket_change",
        ticket_id=ticket.id,
        status="pending",
        started_at=_utcnow(),
    )
    db.add(run)
    db.flush()
    key_to_task: dict[str, Task] = {}
    nodes = template.definition.get("nodes", [])
    for index, node in enumerate(nodes):
        task = Task(
            run_id=run.id,
            key=str(node["key"]),
            title=f"{ticket.title}: {node.get('title') or node['key']}",
            agent_key=str(node["agent_key"]),
            status="pending",
            ownership_globs=list(node.get("ownership_globs") or []),
            sort_order=index,
        )
        db.add(task)
        db.flush()
        key_to_task[task.key] = task
    for node in nodes:
        task = key_to_task.get(str(node["key"]))
        if not task:
            continue
        for dep_key in node.get("depends_on") or []:
            dep = key_to_task.get(str(dep_key))
            if dep:
                db.add(TaskDependency(task_id=task.id, depends_on_task_id=dep.id))
    db.flush()
    promote_ready_tasks(db, run.id)
    return run


def _git(cwd: Path, args: list[str]) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=120, check=False)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "git failed").strip()
        raise MaintenanceError("git_failed", detail[:500], 503)
    return (result.stdout or "").strip()
