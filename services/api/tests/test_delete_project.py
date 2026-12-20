from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

from app.services.github_publish import PublishError
from app.services.sandbox import WORKSPACES_ROOT
from app.services.worktree import REPOS_ROOT, WORKTREES_ROOT


def _create(client, **overrides):
    payload = {
        "name": "Throwaway",
        "category": "new_application",
        "profiles": ["rest-fastapi", "web-next"],
        "budget_eur": 50,
    }
    payload.update(overrides)
    return client.post("/projects", json=payload)


def _seed_leftovers(project_id: str) -> tuple[Path, Path, Path]:
    repo = REPOS_ROOT / project_id
    worktree = WORKTREES_ROOT / project_id / "run" / "api"
    workspace = WORKSPACES_ROOT / project_id
    repo.mkdir(parents=True, exist_ok=True)
    worktree.mkdir(parents=True, exist_ok=True)
    workspace.mkdir(parents=True, exist_ok=True)
    readme = repo / "README.md"
    readme.write_text("leftover\n", encoding="utf-8")
    os.chmod(readme, stat.S_IREAD)
    (worktree / "task.txt").write_text("worktree\n", encoding="utf-8")
    (workspace / "note.txt").write_text("workspace\n", encoding="utf-8")
    subprocess.run(["git", "init"], cwd=repo, capture_output=True, text=True, check=False)
    return repo, WORKTREES_ROOT / project_id, workspace


def test_delete_missing_project_returns_not_found(client):
    response = client.delete("/projects/missing-project")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_delete_project_removes_rows_and_local_leftovers(client, monkeypatch):
    from app.db import SessionLocal
    from app.models.tables import (
        Approval,
        Artifact,
        Job,
        Notification,
        Project,
        ProjectProfile,
        RepositoryBinding,
        RequirementItem,
        RequirementMessage,
        RequirementVersion,
        Task,
        UsageRecord,
        User,
        WorkflowRun,
    )
    from app.config import settings
    from sqlalchemy import select

    created = _create(client, name="Cleanup Me")
    project_id = created.json()["id"]
    repo, worktrees, workspace = _seed_leftovers(project_id)
    github_calls: list[list[str]] = []

    monkeypatch.setattr("app.services.delete_project._stop_project_containers", lambda *_: 2)
    monkeypatch.setattr(
        "app.services.delete_project._gh",
        lambda args, timeout=120: github_calls.append(args) or "",
    )

    db = SessionLocal()
    try:
        owner = db.scalar(select(User).where(User.email == settings.owner_email))
        version = RequirementVersion(project_id=project_id, number=1, status="open")
        db.add(version)
        db.flush()
        db.add(RequirementItem(version_id=version.id, type="goal", title="Goal", body="Ship"))
        db.add(RequirementMessage(version_id=version.id, role="user", content="Hello"))
        db.add(
            Approval(
                project_id=project_id,
                requirement_version_id=version.id,
                type="plan",
                status="open",
            )
        )
        db.add(Artifact(project_id=project_id, type="plan", title="Plan", body="{}"))
        db.add(UsageRecord(project_id=project_id, model="test-model", cost_eur=0.12))
        db.add(
            Notification(
                user_id=owner.id,
                project_id=project_id,
                type="info",
                title="Note",
                body="Body",
            )
        )
        db.add(
            RepositoryBinding(
                project_id=project_id,
                github_owner="example",
                github_repo="cleanup-me",
                remote_url="https://github.com/example/cleanup-me.git",
            )
        )
        run = WorkflowRun(project_id=project_id, template_key="new_web_api", status="running")
        db.add(run)
        db.flush()
        task = Task(run_id=run.id, key="api", title="API", agent_key="developer", status="running")
        db.add(task)
        db.flush()
        db.add(Job(kind="execute_task", payload={"task_id": task.id}, status="pending", run_id=run.id, task_id=task.id))
        db.commit()
    finally:
        db.close()

    deleted = client.delete(f"/projects/{project_id}")
    assert deleted.status_code == 200
    body = deleted.json()
    assert body["deleted"] is True
    assert body["github_repo_deleted"] is True
    assert body["containers_stopped"] == 2
    assert github_calls == [["repo", "delete", "example/cleanup-me", "--yes"]]

    assert client.get(f"/projects/{project_id}").status_code == 404
    assert not repo.exists()
    assert not worktrees.exists()
    assert not workspace.exists()

    db = SessionLocal()
    try:
        assert db.get(Project, project_id) is None
        assert db.scalar(select(ProjectProfile).where(ProjectProfile.project_id == project_id)) is None
        assert db.get(RepositoryBinding, project_id) is None
        assert db.scalar(select(RequirementVersion).where(RequirementVersion.project_id == project_id)) is None
        assert db.scalar(select(WorkflowRun).where(WorkflowRun.project_id == project_id)) is None
        assert db.scalar(select(UsageRecord).where(UsageRecord.project_id == project_id)) is None
        assert db.scalar(select(Notification).where(Notification.project_id == project_id)) is None
        assert db.scalar(select(Approval).where(Approval.project_id == project_id)) is None
        assert db.scalar(select(Artifact).where(Artifact.project_id == project_id)) is None
    finally:
        db.close()


def test_delete_project_keeps_going_when_github_delete_fails(client, monkeypatch):
    created = _create(client, name="Remote Stays")
    project_id = created.json()["id"]
    repo, worktrees, workspace = _seed_leftovers(project_id)

    from app.db import SessionLocal
    from app.models.tables import RepositoryBinding

    db = SessionLocal()
    try:
        db.add(
            RepositoryBinding(
                project_id=project_id,
                github_owner="example",
                github_repo="remote-stays",
                remote_url="https://github.com/example/remote-stays.git",
            )
        )
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr("app.services.delete_project._stop_project_containers", lambda *_: 0)

    def _fail(_args, timeout=120):
        raise PublishError("HTTP 403: Resource not accessible")

    monkeypatch.setattr("app.services.delete_project._gh", _fail)

    deleted = client.delete(f"/projects/{project_id}")
    assert deleted.status_code == 200
    body = deleted.json()
    assert body["deleted"] is True
    assert body["github_repo_deleted"] is False
    assert "example/remote-stays remains" in body["detail"]
    assert client.get(f"/projects/{project_id}").status_code == 404
    assert not repo.exists()
    assert not worktrees.exists()
    assert not workspace.exists()


def test_sandbox_run_labels_the_project_container():
    source = Path(__file__).resolve().parents[1] / "app" / "services" / "sandbox.py"
    text = source.read_text(encoding="utf-8")
    assert 'f"appforge.project_id={project_id}"' in text
