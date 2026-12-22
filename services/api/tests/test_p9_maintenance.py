import io
import subprocess
import zipfile
from pathlib import Path

from app.models.tables import Project, RepositoryBinding, WorkflowRun
from app.db import SessionLocal
from app.services.github_publish import is_project_checkout


def _zip_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("demo/package.json", '{"dependencies":{"next":"15.0.0","react":"19.0.0"}}')
        archive.writestr("demo/app/page.tsx", "export default function Page() { return null }")
        archive.writestr("demo/requirements.txt", "fastapi\n")
    return buffer.getvalue()


def test_zip_upload_scan_ticket_and_complete(client):
    uploaded = client.post(
        "/maintenance/upload?name=Zip%20Demo",
        content=_zip_bytes(),
        headers={"Content-Type": "application/zip"},
    )
    assert uploaded.status_code == 201, uploaded.text
    project_id = uploaded.json()["id"]
    assert uploaded.json()["scan"]["profiles"] == ["web-next", "rest-fastapi"]
    assert uploaded.json()["profiles_confirmed"] is False
    assert uploaded.json()["repository"]["needs_storage_choice"] is True

    blocked = client.post(
        f"/projects/{project_id}/tickets",
        json={"title": "Fix title", "body": "Change the home title", "kind": "update"},
    )
    assert blocked.status_code == 409

    stored = client.post(f"/projects/{project_id}/storage", json={"destination": "local"})
    assert stored.status_code == 200, stored.text
    confirmed = client.post(
        f"/projects/{project_id}/profiles/confirm",
        json={"profiles": ["web-next", "rest-fastapi"]},
    )
    assert confirmed.status_code == 200, confirmed.text

    first = client.post(
        f"/projects/{project_id}/tickets",
        json={"title": "Fix title", "body": "Change the home title", "kind": "update"},
    )
    second = client.post(
        f"/projects/{project_id}/tickets",
        json={"title": "Add page", "body": "Add a second page", "kind": "extend"},
    )
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text

    for ticket_id in (first.json()["id"], second.json()["id"]):
        planned = client.post(f"/tickets/{ticket_id}/plan")
        assert planned.status_code == 200, planned.text
        assert planned.json()["status"] == "awaiting_approval"
        approved = client.post(f"/tickets/{ticket_id}/decide", json={"decision": "approved"})
        assert approved.status_code == 200, approved.text
        assert approved.json()["status"] == "running"
        assert approved.json()["branch"].startswith("ticket/")

    board = client.get("/maintenance")
    assert board.status_code == 200
    running_ids = {row["id"] for row in board.json()["running"]}
    assert first.json()["id"] in running_ids
    assert second.json()["id"] in running_ids

    source = client.get(f"/tickets/{first.json()['id']}/source")
    assert source.status_code == 200, source.text
    assert "package.json" in source.json()["files"]
    assert source.json()["branch"].startswith("ticket/")

    done = client.post(f"/tickets/{first.json()['id']}/complete")
    assert done.status_code == 200
    assert done.json()["status"] == "archived"
    detail = client.get(f"/maintenance/{project_id}")
    assert all(row["id"] != first.json()["id"] for row in detail.json()["tickets"])
    assert any(row["id"] == first.json()["id"] for row in detail.json()["completed_tickets"])


def test_ticket_agent_conversation_is_optional(client, monkeypatch):
    async def fake_complete(**kwargs):
        return "Which light theme colors should I use?"

    monkeypatch.setattr("app.services.ticket_agent.gateway.complete_anthropic", fake_complete)
    uploaded = client.post(
        "/maintenance/upload?name=Chat%20Demo",
        content=_zip_bytes(),
        headers={"Content-Type": "application/zip"},
    )
    project_id = uploaded.json()["id"]
    client.post(f"/projects/{project_id}/storage", json={"destination": "local"})
    client.post(f"/projects/{project_id}/profiles/confirm", json={"profiles": ["web-next"]})
    ticket = client.post(
        f"/projects/{project_id}/tickets",
        json={"title": "Theme", "body": "Change the theme", "kind": "update"},
    )
    ticket_id = ticket.json()["id"]
    empty = client.get(f"/tickets/{ticket_id}/messages")
    assert empty.status_code == 200
    assert empty.json()["messages"] == []
    sent = client.post(f"/tickets/{ticket_id}/messages", json={"content": "Use a light theme"})
    assert sent.status_code == 200, sent.text
    roles = [row["role"] for row in sent.json()["messages"]]
    assert roles == ["user", "agent"]
    agents = client.get("/agents")
    assert any(row["key"] == "ticket_agent" for row in agents.json())


def test_maintenance_preview_uses_ticket_branch_checkout(client, tmp_path, monkeypatch):
    uploaded = client.post(
        "/maintenance/upload?name=Preview%20Demo",
        content=_zip_bytes(),
        headers={"Content-Type": "application/zip"},
    )
    project_id = uploaded.json()["id"]
    client.post(f"/projects/{project_id}/storage", json={"destination": "local"})
    client.post(f"/projects/{project_id}/profiles/confirm", json={"profiles": ["web-next"]})
    ticket = client.post(
        f"/projects/{project_id}/tickets",
        json={"title": "Theme", "body": "Change the theme", "kind": "update"},
    )
    ticket_id = ticket.json()["id"]
    client.post(f"/tickets/{ticket_id}/plan")
    approved = client.post(f"/tickets/{ticket_id}/decide", json={"decision": "approved"})
    branch = approved.json()["branch"]
    seen: dict[str, str] = {}

    def fake_start(pid, root):
        seen["root"] = str(root)
        seen["theme"] = str((root / "package.json").is_file() or (root / "apps" / "web" / "package.json").is_file())
        return {"project_id": pid, "url": "http://127.0.0.1:41000", "port": 41000, "status": "running"}

    monkeypatch.setattr("app.services.maintenance.start_web_preview", fake_start)
    started = client.post(f"/maintenance/{project_id}/preview", json={"branch": branch})
    assert started.status_code == 200, started.text
    assert started.json()["branch"] == branch
    assert started.json()["url"] == "http://127.0.0.1:41000"
    assert "live-preview" in seen["root"]
    assert seen["theme"] == "True"


def test_convert_to_maintenance_blocks_active_run(client):
    created = client.post(
        "/projects",
        json={"name": "Convert me", "category": "new_application", "profiles": ["web-next"]},
    )
    assert created.status_code == 201, created.text
    project_id = created.json()["id"]
    db = SessionLocal()
    try:
        db.add(WorkflowRun(project_id=project_id, template_key="new_web_api", status="running"))
        db.commit()
    finally:
        db.close()
    blocked = client.post(f"/projects/{project_id}/maintenance")
    assert blocked.status_code == 409

    db = SessionLocal()
    try:
        run = db.query(WorkflowRun).filter(WorkflowRun.project_id == project_id).one()
        run.status = "succeeded"
        project = db.get(Project, project_id)
        project.status = "completed"
        db.commit()
    finally:
        db.close()
    converted = client.post(f"/projects/{project_id}/maintenance")
    assert converted.status_code == 200, converted.text
    assert converted.json()["category"] == "maintenance"


def test_approve_repairs_checkout_that_git_resolves_to_parent(client, tmp_path, monkeypatch):
    parent = tmp_path / "parent"
    parent.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=parent, check=True, capture_output=True)
    repos_root = parent / "data" / "repos"
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", "-b", "develop", str(remote)], check=True, capture_output=True)
    seed = tmp_path / "seed"
    seed.mkdir()
    subprocess.run(["git", "init", "-b", "develop"], cwd=seed, check=True, capture_output=True)
    (seed / "README.md").write_text("booking\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=seed, check=True, capture_output=True)
    subprocess.run(
        ["git", "-c", "user.name=AppForge", "-c", "user.email=noreply@users.noreply.github.com", "commit", "-m", "seed"],
        cwd=seed,
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "remote", "add", "origin", str(remote)], cwd=seed, check=True, capture_output=True)
    subprocess.run(["git", "push", "origin", "develop"], cwd=seed, check=True, capture_output=True)

    monkeypatch.setattr("app.services.worktree.REPOS_ROOT", repos_root)
    monkeypatch.setattr("app.services.github_publish.REPOS_ROOT", repos_root)
    monkeypatch.setattr("app.services.maintenance.REPOS_ROOT", repos_root)

    created = client.post(
        "/projects",
        json={"name": "Broken checkout", "category": "new_application", "profiles": ["web-next"]},
    )
    assert created.status_code == 201, created.text
    project_id = created.json()["id"]
    broken = repos_root / project_id
    (broken / ".git" / "objects").mkdir(parents=True)

    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        project.category = "maintenance"
        project.profiles_confirmed = True
        db.add(
            RepositoryBinding(
                project_id=project_id,
                github_owner="local",
                github_repo="broken-checkout",
                default_branch="develop",
                develop_branch="develop",
                remote_url=str(remote),
                origin="created",
            )
        )
        db.commit()
    finally:
        db.close()

    assert not is_project_checkout(broken)
    ticket = client.post(
        f"/projects/{project_id}/tickets",
        json={"title": "Theme", "body": "Change the theme", "kind": "update"},
    )
    assert ticket.status_code == 201, ticket.text
    planned = client.post(f"/tickets/{ticket.json()['id']}/plan")
    assert planned.status_code == 200, planned.text
    approved = client.post(f"/tickets/{ticket.json()['id']}/decide", json={"decision": "approved"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "running"
    assert is_project_checkout(broken)
    branch = approved.json()["branch"]
    heads = subprocess.run(["git", "branch", "--list", branch], cwd=broken, capture_output=True, text=True, check=True)
    assert branch in heads.stdout
    parent_heads = subprocess.run(["git", "branch", "--list", "ticket/*"], cwd=parent, capture_output=True, text=True, check=True)
    assert parent_heads.stdout.strip() == ""
    assert Path(broken / "README.md").is_file()


def test_maintenance_source_preview_download_and_commits(client):
    uploaded = client.post(
        "/maintenance/upload?name=Source%20Demo",
        content=_zip_bytes(),
        headers={"Content-Type": "application/zip"},
    )
    project_id = uploaded.json()["id"]
    client.post(f"/projects/{project_id}/storage", json={"destination": "local"})

    source = client.get(f"/maintenance/{project_id}/source")
    assert source.status_code == 200, source.text
    assert "package.json" in source.json()["files"]
    assert "develop" in source.json()["branches"]

    preview = client.get(f"/maintenance/{project_id}/source/file", params={"path": "package.json"})
    assert preview.status_code == 200, preview.text
    assert "next" in preview.json()["content"]

    blocked = client.get(f"/maintenance/{project_id}/source/file", params={"path": "../package.json"})
    assert blocked.status_code == 422

    download = client.get(f"/maintenance/{project_id}/source/download")
    assert download.status_code == 200, download.text
    assert download.headers["content-type"].startswith("application/zip")
    assert download.content[:2] == b"PK"

    commits = client.get(f"/maintenance/{project_id}/commits")
    assert commits.status_code == 200, commits.text
    assert commits.json()["commits"]
    assert any(row["branch"] == "develop" for row in commits.json()["branches"])


def test_mark_complete_keeps_earlier_ticket_changes(client):
    from app.services.worktree import REPOS_ROOT

    uploaded = client.post(
        "/maintenance/upload?name=Keep%20Changes",
        content=_zip_bytes(),
        headers={"Content-Type": "application/zip"},
    )
    project_id = uploaded.json()["id"]
    client.post(f"/projects/{project_id}/storage", json={"destination": "local"})
    client.post(f"/projects/{project_id}/profiles/confirm", json={"profiles": ["web-next"]})

    first = client.post(
        f"/projects/{project_id}/tickets",
        json={"title": "Light theme", "body": "Change theme to light", "kind": "update"},
    )
    first_id = first.json()["id"]
    client.post(f"/tickets/{first_id}/plan")
    approved = client.post(f"/tickets/{first_id}/decide", json={"decision": "approved"})
    branch = approved.json()["branch"]
    repo = REPOS_ROOT / project_id
    subprocess.run(["git", "checkout", branch], cwd=repo, check=True, capture_output=True)
    (repo / "theme.css").write_text("body { background: white; }\n", encoding="utf-8")
    subprocess.run(["git", "add", "theme.css"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "Light theme"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "checkout", "develop"], cwd=repo, check=True, capture_output=True)

    done = client.post(f"/tickets/{first_id}/complete")
    assert done.status_code == 200, done.text
    develop_files = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", "develop"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "theme.css" in develop_files.stdout

    second = client.post(
        f"/projects/{project_id}/tickets",
        json={"title": "Italic font", "body": "Change font with italic", "kind": "update"},
    )
    second_id = second.json()["id"]
    client.post(f"/tickets/{second_id}/plan")
    next_ticket = client.post(f"/tickets/{second_id}/decide", json={"decision": "approved"})
    next_files = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", next_ticket.json()["branch"]],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )
    assert "theme.css" in next_files.stdout

    source = client.get(f"/maintenance/{project_id}/source")
    assert source.status_code == 200, source.text
    assert source.json()["changes"]["theme.css"] == "added"
    preview = client.get(f"/maintenance/{project_id}/source/file", params={"path": "theme.css"})
    assert preview.status_code == 200, preview.text
    kinds = {row["kind"] for row in preview.json()["lines"]}
    assert "added" in kinds


def test_push_branch_refuses_main(tmp_path):
    from app.services.github_publish import PublishError, push_branch

    try:
        push_branch(tmp_path, "main")
    except PublishError as exc:
        assert "main" in str(exc)
    else:
        raise AssertionError("pushing main must be refused")
