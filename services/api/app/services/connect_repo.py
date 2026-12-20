"""Connect an existing GitHub repository to a project. Never creates or deletes that remote."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from sqlalchemy.orm import Session

from app.models.tables import Project, RepositoryBinding
from app.services.github_publish import (
    PublishError,
    _gh,
    _git,
    _owner,
    ensure_develop_branch,
    github_ready,
)
from app.services.intelligence import store_intelligence
from app.services.worktree import REPOS_ROOT

EXISTING_CATEGORIES = frozenset(
    {"maintenance", "enhancement", "migration", "assessment", "security_optimization"}
)


class ConnectRepoError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def parse_repo_ref(value: str, *, default_owner: str | None = None) -> tuple[str, str]:
    text = value.strip().removesuffix(".git")
    if text.startswith("https://github.com/"):
        text = text.split("github.com/", 1)[1]
    parts = [part for part in text.split("/") if part]
    if len(parts) == 1 and default_owner:
        return default_owner, parts[0]
    if len(parts) == 2:
        return parts[0], parts[1]
    raise ConnectRepoError("invalid_repo", "Use owner/name or a GitHub URL")


def connect_existing_repo(db: Session, project: Project, repo_ref: str) -> RepositoryBinding:
    ready, message = github_ready()
    if not ready:
        raise ConnectRepoError("github_unavailable", message)
    owner, repo = parse_repo_ref(repo_ref, default_owner=_owner())
    try:
        view = _gh(["repo", "view", f"{owner}/{repo}", "--json", "name,defaultBranchRef,url"])
    except PublishError as exc:
        raise ConnectRepoError("repo_not_found", str(exc)[:500]) from exc
    if not view:
        raise ConnectRepoError("repo_not_found", f"GitHub repo {owner}/{repo} was not found")

    remote_url = f"https://github.com/{owner}/{repo}.git"
    local = REPOS_ROOT / project.id
    if local.exists():
        shutil.rmtree(local, ignore_errors=True)
    local.parent.mkdir(parents=True, exist_ok=True)
    _clone(remote_url, local)
    try:
        ensure_develop_branch(project, owner, repo, remote_url)
    except PublishError as exc:
        raise ConnectRepoError("develop_failed", str(exc)[:500]) from exc

    binding = db.get(RepositoryBinding, project.id)
    if binding is None:
        binding = RepositoryBinding(project_id=project.id)
        db.add(binding)
    binding.github_owner = owner
    binding.github_repo = repo
    binding.default_branch = "develop"
    binding.develop_branch = "develop"
    binding.remote_url = remote_url
    binding.origin = "connected"
    db.flush()
    store_intelligence(db, project, local)
    db.commit()
    db.refresh(binding)
    return binding


def repository_status(db: Session, project_id: str) -> dict:
    binding = db.get(RepositoryBinding, project_id)
    if binding is None:
        return {"connected": False, "origin": None, "github_owner": None, "github_repo": None, "remote_url": None}
    return {
        "connected": True,
        "origin": binding.origin or "created",
        "github_owner": binding.github_owner,
        "github_repo": binding.github_repo,
        "remote_url": binding.remote_url,
        "develop_branch": binding.develop_branch,
    }


def _clone(remote_url: str, local: Path) -> None:
    result = subprocess.run(
        ["git", "clone", remote_url, str(local)],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    if result.returncode != 0:
        if local.exists():
            shutil.rmtree(local, ignore_errors=True)
        detail = (result.stderr or result.stdout or "git clone failed").strip()
        raise ConnectRepoError("clone_failed", detail[:1500])
    try:
        _git(local, ["rev-parse", "--verify", "HEAD"])
    except PublishError as exc:
        raise ConnectRepoError("clone_failed", "The repository has no commits") from exc
