import subprocess
from pathlib import Path

from app.db import SessionLocal
from app.models.tables import Project, RepositoryBinding
from app.services.worktree import ensure_project_repo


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
