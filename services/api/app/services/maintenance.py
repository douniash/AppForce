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
from app.services.cost import notify_once
from app.services.github_publish import PublishError, _ensure_remote, _owner, github_ready, push_branch
from app.services.intelligence import latest_intelligence, store_intelligence
from app.services.stack_detect import ACTIVE_PROFILES, detect_stack
from app.services.teams import ensure_default_team
from app.services.github_publish import is_project_checkout
from app.services.preview import (
    preview_status,
    remember_preview_branch,
    remembered_preview_branch,
    start_web_preview,
    stop_preview,
)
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
        "4. Review the diff.\n"
        "5. Mark complete merges the ticket into develop and pushes develop."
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
    project = db.get(Project, ticket.project_id)
    if project is None:
        raise MaintenanceError("not_found", "Project not found", 404)
    if not ticket.branch:
        raise MaintenanceError("missing_branch", "Ticket branch is missing")
    land_ticket_on_develop(db, project, ticket)
    now = datetime.now(timezone.utc)
    ticket.status = "archived"
    ticket.completed_at = now
    ticket.archived_at = now
    db.commit()
    db.refresh(ticket)
    try:
        refresh_running_preview(db, project, _default_preview_branch(db, project.id))
    except MaintenanceError:
        pass
    return ticket


def land_ticket_on_develop(db: Session, project: Project, ticket: MaintenanceTicket) -> None:
    local = _checkout(project.id)
    branch = ticket.branch or ""
    _commit_branch_changes(local, branch, f"Complete ticket: {ticket.title}")
    develop = _branch_checkout(local, "develop")
    _fetch_develop(local)
    if _has_origin(local):
        _merge_into(develop, "origin/develop", "Update develop from GitHub")
    _merge_into(develop, branch, f"Complete ticket: {ticket.title}")
    binding = db.get(RepositoryBinding, project.id)
    if binding and binding.remote_url:
        pushed = publish_ticket_branch(db, project, branch)
        if not pushed.get("pushed"):
            raise MaintenanceError("github_push_failed", str(pushed.get("reason") or "GitHub push failed"), 503)
        develop_push = publish_ticket_branch(db, project, "develop")
        if not develop_push.get("pushed"):
            raise MaintenanceError("github_push_failed", str(develop_push.get("reason") or "GitHub push failed"), 503)
    _absorb_develop_into_open_tickets(db, project, ticket.id)


def include_develop_in_ticket(project_id: str, branch: str) -> None:
    local = _checkout(project_id)
    path = _branch_checkout(local, branch)
    _merge_into(path, "develop", "Keep completed ticket changes")


def _absorb_develop_into_open_tickets(db: Session, project: Project, completed_id: str) -> None:
    tickets = db.scalars(
        select(MaintenanceTicket).where(
            MaintenanceTicket.project_id == project.id,
            MaintenanceTicket.id != completed_id,
            MaintenanceTicket.status.in_(("running", "blocked")),
            MaintenanceTicket.branch.is_not(None),
        )
    ).all()
    for row in tickets:
        if not row.branch:
            continue
        include_develop_in_ticket(project.id, row.branch)
        binding = db.get(RepositoryBinding, project.id)
        if binding and binding.remote_url:
            publish_ticket_branch(db, project, row.branch)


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
    remember_preview_branch(project.id, chosen)
    return started


def stop_maintenance_preview(project_id: str) -> dict:
    stop_preview(project_id)
    status = preview_status(project_id)
    status["branch"] = None
    return status


def maintenance_preview_status(project_id: str) -> dict:
    status = preview_status(project_id)
    status["branch"] = remembered_preview_branch(project_id) if status.get("status") == "running" else None
    return status


def refresh_running_preview(db: Session, project: Project, branch: str) -> None:
    status = preview_status(project.id)
    if status.get("status") != "running":
        return
    start_maintenance_preview(db, project, branch)


def publish_ticket_branch(db: Session, project: Project, branch: str) -> dict:
    binding = db.get(RepositoryBinding, project.id)
    if binding is None or not binding.remote_url:
        return {"pushed": False, "branch": branch, "reason": "no_remote"}
    local = REPOS_ROOT / project.id
    if not is_project_checkout(local):
        raise MaintenanceError("missing_checkout", "The local repository checkout is missing", 404)
    try:
        push_branch(local, branch)
    except PublishError as exc:
        notify_once(
            db,
            project_id=project.id,
            type=f"github.push.{branch}",
            title="GitHub push failed",
            body=str(exc)[:500],
        )
        db.commit()
        return {"pushed": False, "branch": branch, "reason": str(exc)[:500]}
    return {"pushed": True, "branch": branch, "reason": None}


def sync_project_branches(db: Session, project: Project) -> dict:
    local = _checkout(project.id)
    binding = db.get(RepositoryBinding, project.id)
    branches = _local_branches(local)
    results = []
    if binding and binding.remote_url:
        for branch in branches:
            if branch in {"main", "master", "develop"}:
                continue
            results.append(publish_ticket_branch(db, project, branch))
    return {"branches": branch_sync_status(project.id), "pushed": results}


def branch_sync_status(project_id: str) -> list[dict]:
    local = REPOS_ROOT / project_id
    if not is_project_checkout(local):
        return []
    rows = []
    remote_heads = _remote_heads(local)
    for branch in _local_branches(local):
        local_sha = _git(local, ["rev-parse", branch])
        remote_sha = remote_heads.get(branch, "")
        rows.append(
            {
                "branch": branch,
                "sha": local_sha,
                "on_github": bool(remote_sha) and remote_sha == local_sha,
                "remote_sha": remote_sha or None,
            }
        )
    return rows


def project_source(project_id: str, branch: str | None = None) -> dict:
    local = _checkout(project_id)
    chosen = _safe_branch(local, branch or "develop")
    base = _previous_completed_ref(local, chosen)
    current = _git(local, ["ls-tree", "-r", "--name-only", chosen]).splitlines()
    changes = _file_changes(local, base, chosen)
    files = list(current)
    for path, kind in changes.items():
        if kind == "removed" and path not in files:
            files.append(path)
    files.sort()
    return {
        "branch": chosen,
        "base": base,
        "files": files,
        "changes": changes,
        "branches": _local_branches(local),
    }


def project_file(project_id: str, path: str, branch: str | None = None) -> dict:
    local = _checkout(project_id)
    chosen = _safe_branch(local, branch or "develop")
    relative = _safe_path(path)
    base = _previous_completed_ref(local, chosen)
    current_files = set(_git(local, ["ls-tree", "-r", "--name-only", chosen]).splitlines())
    previous_files = set(_git(local, ["ls-tree", "-r", "--name-only", base]).splitlines()) if base else set()
    if relative not in current_files and relative not in previous_files:
        raise MaintenanceError("not_found", "File is not in this branch", 404)
    current_text, current_binary, current_size, current_truncated = _read_blob(local, chosen, relative) if relative in current_files else ("", False, 0, False)
    previous_text, previous_binary, _, _ = _read_blob(local, base, relative) if base and relative in previous_files else ("", False, 0, False)
    binary = current_binary or previous_binary
    lines = [] if binary else _diff_lines(previous_text, current_text if relative in current_files else "")
    return {
        "branch": chosen,
        "base": base,
        "path": relative,
        "binary": binary,
        "truncated": current_truncated,
        "content": current_text,
        "size": current_size,
        "change": "removed" if relative not in current_files else ("added" if relative not in previous_files else ("edited" if previous_text != current_text else None)),
        "lines": lines,
    }


def project_archive(project_id: str, branch: str | None = None) -> tuple[str, bytes]:
    local = _checkout(project_id)
    chosen = _safe_branch(local, branch or "develop")
    raw = subprocess.run(
        ["git", "archive", "--format=zip", chosen],
        cwd=local,
        capture_output=True,
        timeout=60,
        check=False,
    )
    if raw.returncode != 0:
        detail = (raw.stderr or b"git archive failed").decode("utf-8", "replace").strip()
        raise MaintenanceError("git_failed", detail[:500], 503)
    filename = f"{project_id[:8]}-{chosen.replace('/', '-')}.zip"
    return filename, raw.stdout or b""


def project_commits(project_id: str) -> dict:
    local = _checkout(project_id)
    log = _git(local, ["log", "--all", "--date=iso-strict", "--format=%H%x09%ad%x09%s%x09%D"])
    commits = []
    for line in log.splitlines():
        sha, _, rest = line.partition("\t")
        date, _, rest = rest.partition("\t")
        subject, _, refs = rest.partition("\t")
        commits.append({"sha": sha, "date": date, "subject": subject, "refs": refs})
    return {"commits": commits, "branches": branch_sync_status(project_id)}


def _previous_completed_ref(local: Path, branch: str) -> str | None:
    if branch != "develop":
        return "develop" if "develop" in _local_branches(local) else None
    parent = subprocess.run(
        ["git", "rev-parse", "--verify", "develop^"],
        cwd=local,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if parent.returncode != 0:
        return None
    return (parent.stdout or "").strip() or None


def _file_changes(local: Path, base: str | None, branch: str) -> dict[str, str]:
    if not base:
        return {}
    raw = _git(local, ["diff", "--name-status", base, branch])
    changes: dict[str, str] = {}
    for line in raw.splitlines():
        status, _, path = line.partition("\t")
        path = path.strip()
        if not path:
            continue
        if status.startswith("A"):
            changes[path] = "added"
        elif status.startswith("D"):
            changes[path] = "removed"
        else:
            changes[path] = "edited"
    return changes


def _read_blob(local: Path, ref: str, relative: str) -> tuple[str, bool, int, bool]:
    raw = subprocess.run(
        ["git", "show", f"{ref}:{relative}"],
        cwd=local,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if raw.returncode != 0:
        detail = (raw.stderr or b"git show failed").decode("utf-8", "replace").strip()
        raise MaintenanceError("git_failed", detail[:500], 503)
    payload = raw.stdout or b""
    binary = b"\0" in payload[:8000]
    text = "" if binary else payload[:100_000].decode("utf-8", "replace")
    return text, binary, len(payload), (not binary) and len(payload) > 100_000


def _diff_lines(previous: str, current: str) -> list[dict]:
    import difflib

    old = previous.splitlines()
    new = current.splitlines()
    rows: list[dict] = []
    matcher = difflib.SequenceMatcher(a=old, b=new)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            rows.extend({"text": line, "kind": "same"} for line in new[j1:j2])
        elif tag == "insert":
            rows.extend({"text": line, "kind": "added"} for line in new[j1:j2])
        elif tag == "delete":
            rows.extend({"text": line, "kind": "removed"} for line in old[i1:i2])
        else:
            rows.extend({"text": line, "kind": "removed"} for line in old[i1:i2])
            rows.extend({"text": line, "kind": "edited"} for line in new[j1:j2])
    return rows


def _checkout(project_id: str) -> Path:
    local = REPOS_ROOT / project_id
    if not is_project_checkout(local):
        raise MaintenanceError("missing_checkout", "The local repository checkout is missing", 404)
    return local


def _remote_heads(local: Path) -> dict[str, str]:
    if not _has_origin(local):
        return {}
    remote = subprocess.run(
        ["git", "ls-remote", "--heads", "origin"],
        cwd=local,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if remote.returncode != 0:
        return {}
    heads: dict[str, str] = {}
    for line in (remote.stdout or "").splitlines():
        sha, _, ref = line.partition("\t")
        name = ref.strip().removeprefix("refs/heads/")
        if sha and name:
            heads[name] = sha.strip()
    return heads


def _local_branches(local: Path) -> list[str]:
    listed = _git(local, ["for-each-ref", "--format=%(refname:short)", "refs/heads"])
    return [line for line in listed.splitlines() if line]


def _safe_branch(local: Path, branch: str) -> str:
    name = (branch or "").strip()
    if not name or name.startswith("-") or ".." in name or "\\" in name:
        raise MaintenanceError("invalid_branch", "Branch name is not valid", 422)
    if name not in _local_branches(local):
        raise MaintenanceError("missing_branch", f"Branch {name} is missing", 409)
    return name


def _safe_path(path: str) -> str:
    relative = (path or "").replace("\\", "/").strip()
    if not relative or relative.startswith("/") or ".." in Path(relative).parts:
        raise MaintenanceError("invalid_path", "File path is not valid", 422)
    return relative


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
        "files": files,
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


_GIT_ID = ["-c", "user.name=AppForge", "-c", "user.email=noreply@users.noreply.github.com"]


def _has_origin(local: Path) -> bool:
    remotes = subprocess.run(
        ["git", "remote"],
        cwd=local,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    return remotes.returncode == 0 and "origin" in (remotes.stdout or "").split()


def _fetch_develop(local: Path) -> None:
    if not _has_origin(local):
        return
    subprocess.run(
        ["git", "fetch", "origin", "develop"],
        cwd=local,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _branch_checkout(local: Path, branch: str) -> Path:
    from app.services.worktree import list_worktrees

    for path, name in list_worktrees(local):
        if name == branch and path.exists():
            return path
    path = WORKTREES_ROOT / local.name / "branch-checkout" / branch.replace("/", "-")
    if path.exists() and (path / ".git").exists():
        return path
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    _git(local, ["worktree", "add", str(path), branch])
    return path


def _commit_branch_changes(local: Path, branch: str, message: str) -> None:
    path = _branch_checkout(local, branch)
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if status.returncode != 0 or not (status.stdout or "").strip():
        return
    _git(path, ["add", "-A"])
    result = subprocess.run(
        ["git", *_GIT_ID, "commit", "-m", message],
        cwd=path,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "git commit failed").strip()
        raise MaintenanceError("git_failed", detail[:500], 503)


def _merge_into(path: Path, source: str, message: str) -> None:
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", source, "HEAD"],
        cwd=path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if ancestor.returncode == 0:
        return
    result = subprocess.run(
        ["git", *_GIT_ID, "merge", "--no-ff", "-m", message, source],
        cwd=path,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode == 0:
        return
    subprocess.run(["git", "merge", "--abort"], cwd=path, capture_output=True, text=True, timeout=30, check=False)
    detail = (result.stderr or result.stdout or "git merge failed").strip()
    raise MaintenanceError("merge_conflict", detail[:500], 409)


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
