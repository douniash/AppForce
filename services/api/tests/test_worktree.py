import subprocess
from pathlib import Path

import pytest

from app.db import SessionLocal
from app.models.tables import Project, RepositoryBinding
from app.services.worktree import (
    WorktreeError,
    changed_files,
    ensure_project_repo,
    prepare_ticket_worktree,
    release_ticket_worktree,
)


def _git(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def test_ensure_project_repo_creates_develop_on_empty_remote(client, tmp_path, monkeypatch):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
    repos_root = tmp_path / "repos"
    monkeypatch.setattr("app.services.worktree.REPOS_ROOT", repos_root)
    monkeypatch.setattr("app.services.github_publish.REPOS_ROOT", repos_root)

    created = client.post(
        "/projects",
        json={
            "name": "Mobile Empty Remote",
            "category": "new_application",
            "profiles": ["rest-fastapi", "mobile-flutter"],
            "mobile_target": "android",
            "budget_eur": 50,
        },
    )
    assert created.status_code == 201
    project_id = created.json()["id"]

    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        assert project is not None
        db.add(
            RepositoryBinding(
                project_id=project_id,
                github_owner="local",
                github_repo="mobile-empty",
                default_branch="develop",
                develop_branch="develop",
                remote_url=str(remote),
            )
        )
        db.commit()
        local = ensure_project_repo(db, project)
    finally:
        db.close()

    assert (local / ".git").is_dir()
    assert _git(local, "rev-parse", "--abbrev-ref", "HEAD") == "develop"
    heads = subprocess.run(
        ["git", "show-ref", "--heads"],
        cwd=remote,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "refs/heads/develop" in heads.stdout
    assert "refs/heads/main" not in heads.stdout
    assert "refs/heads/master" not in heads.stdout


def _commit_repo(repo: Path) -> None:
    subprocess.run(["git", "init", "-b", "develop", str(repo)], check=True, capture_output=True)
    (repo / "README").write_text("hello\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "README"], check=True, capture_output=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=AppForge",
            "-c",
            "user.email=noreply@example.com",
            "commit",
            "-m",
            "start",
        ],
        check=True,
        capture_output=True,
    )


def test_finished_ticket_checkout_is_released_and_the_branch_stays(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    _commit_repo(repo)
    old = tmp_path / "worktrees" / "project" / "old-run" / "ticket_apply"
    subprocess.run(
        ["git", "-C", str(repo), "worktree", "add", "-b", "ticket/demo", str(old), "develop"],
        check=True,
        capture_output=True,
    )
    monkeypatch.setattr("app.services.worktree.WORKTREES_ROOT", tmp_path / "worktrees")
    path = prepare_ticket_worktree(repo, "project", "new-run", "ticket_apply", "ticket/demo")
    assert path.is_dir()
    assert not old.exists()
    release_ticket_worktree(repo, "project", "new-run", "ticket_apply")
    assert not path.exists()
    assert "refs/heads/ticket/demo" in _git(repo, "show-ref", "--heads")


def test_changed_files_keeps_the_first_path_character(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _commit_repo(repo)
    (repo / "README").write_text("changed\n", encoding="utf-8")
    assert changed_files(repo) == ["README"]


def test_dirty_ticket_checkout_is_not_removed(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    _commit_repo(repo)
    old = tmp_path / "worktrees" / "project" / "old-run" / "ticket_apply"
    subprocess.run(
        ["git", "-C", str(repo), "worktree", "add", "-b", "ticket/demo", str(old), "develop"],
        check=True,
        capture_output=True,
    )
    (old / "README").write_text("unsaved\n", encoding="utf-8")
    monkeypatch.setattr("app.services.worktree.WORKTREES_ROOT", tmp_path / "worktrees")
    with pytest.raises(WorktreeError, match="uncommitted"):
        prepare_ticket_worktree(repo, "project", "new-run", "ticket_apply", "ticket/demo")
    assert old.exists()
