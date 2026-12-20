from __future__ import annotations

from pathlib import Path

from app.db import SessionLocal
from app.models.tables import EvalRun, Project, RepositoryBinding, Task, WorkflowRun, WorkflowTemplate
from app.services.connect_repo import parse_repo_ref
from app.services.factory_templates import EXISTING_CHANGE_TEMPLATE
from app.services.intelligence import scan_repository
from app.services.sandbox import existing_test_targets, prepare_workspace
from app.services.scores import agent_scores


def _create(client, **overrides):
    payload = {
        "name": "P6 Project",
        "category": "new_application",
        "profiles": ["rest-fastapi", "web-next"],
        "budget_eur": 50,
    }
    payload.update(overrides)
    return client.post("/projects", json=payload)


def test_parse_repo_ref_accepts_owner_name_and_url():
    assert parse_repo_ref("douniash/gym-online-booking") == ("douniash", "gym-online-booking")
    assert parse_repo_ref("https://github.com/douniash/gym-online-booking.git") == (
        "douniash",
        "gym-online-booking",
    )
    assert parse_repo_ref("gym-online-booking", default_owner="douniash") == (
        "douniash",
        "gym-online-booking",
    )


def test_existing_category_requires_a_repository(client):
    created = _create(client, name="Needs repo", category="maintenance")
    assert created.status_code == 422
    assert created.json()["error"]["code"] == "existing_repo_required"


def test_connect_existing_repo_scans_and_keeps_remote_on_delete(client, monkeypatch, tmp_path):
    created = _create(client, name="Connect me")
    project_id = created.json()["id"]
    checkout = tmp_path / "repo"
    (checkout / "apps" / "api").mkdir(parents=True)
    (checkout / "apps" / "api" / "main.py").write_text(
        '@app.get("/health")\ndef health():\n    return {"ok": True}\n# TODO tighten auth\n',
        encoding="utf-8",
    )
    (checkout / "apps" / "api" / "requirements.txt").write_text("fastapi\npytest\n", encoding="utf-8")
    (checkout / "apps" / "api" / "tests").mkdir()
    (checkout / "apps" / "api" / "tests" / "test_health.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    monkeypatch.setattr("app.services.connect_repo.github_ready", lambda: (True, "ok"))
    monkeypatch.setattr("app.services.connect_repo._owner", lambda: "douniash")
    monkeypatch.setattr(
        "app.services.connect_repo._gh",
        lambda args: '{"name":"gym-online-booking"}',
    )
    monkeypatch.setattr("app.services.connect_repo.REPOS_ROOT", tmp_path)

    def fake_clone(_remote, local: Path):
        local.mkdir(parents=True, exist_ok=True)
        for path in checkout.rglob("*"):
            dest = local / path.relative_to(checkout)
            if path.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        (local / ".git").mkdir()

    monkeypatch.setattr("app.services.connect_repo._clone", fake_clone)
    monkeypatch.setattr("app.services.connect_repo.ensure_develop_branch", lambda *args, **kwargs: checkout)

    connected = client.post(
        f"/projects/{project_id}/repository",
        json={"repo": "douniash/gym-online-booking"},
    )
    assert connected.status_code == 200, connected.text
    body = connected.json()
    assert body["connected"] is True
    assert body["origin"] == "connected"
    assert body["github_repo"] == "gym-online-booking"

    intel = client.get(f"/projects/{project_id}/intelligence")
    assert intel.status_code == 200
    report = intel.json()["report"]
    assert report["file_count"] >= 3
    assert "GET /health" in report["endpoints"]
    assert any("TODO" in item for item in report["known_issues"])

    github_calls: list[list[str]] = []
    monkeypatch.setattr("app.services.delete_project._stop_project_containers", lambda *_: 0)
    monkeypatch.setattr(
        "app.services.delete_project._gh",
        lambda args, timeout=120: github_calls.append(args) or "",
    )
    deleted = client.delete(f"/projects/{project_id}")
    assert deleted.status_code == 200
    assert deleted.json()["github_repo_deleted"] is False
    assert github_calls == []
    assert "left in place" in (deleted.json()["detail"] or "")


def test_scan_repository_reads_inventory(tmp_path):
    root = tmp_path / "app"
    (root / "apps" / "web").mkdir(parents=True)
    (root / "apps" / "web" / "package.json").write_text(
        '{"dependencies":{"next":"15.0.0"},"scripts":{"test":"node --test"}}',
        encoding="utf-8",
    )
    (root / "contracts").mkdir()
    (root / "contracts" / "openapi.json").write_text(
        '{"paths":{"/sessions":{"get":{}}}}',
        encoding="utf-8",
    )
    report = scan_repository(root)
    assert "apps" in report["modules"]
    assert "next" in report["dependencies"]["apps/web/package.json"]
    assert "GET /sessions" in report["endpoints"]


def test_existing_change_workspace_does_not_scaffold(tmp_path):
    root = tmp_path / "existing"
    (root / "apps" / "api").mkdir(parents=True)
    (root / "apps" / "api" / "requirements.txt").write_text("pytest\n", encoding="utf-8")
    (root / "apps" / "api" / "main.py").write_text("app = None\n", encoding="utf-8")
    targets = existing_test_targets(root)
    assert targets
    image, workdir, commands = prepare_workspace("unused", "change_impl", root)
    assert image == "python:3.12-slim"
    assert workdir == "/workspace/apps/api"
    assert ["pytest"] in commands
    assert not (root / "apps" / "api" / "tests" / "test_health.py").exists()


def test_maintenance_run_uses_existing_change_template(client, monkeypatch, tmp_path):
    db = SessionLocal()
    try:
        assert db.get(WorkflowTemplate, "existing_change") is not None
        assert EXISTING_CHANGE_TEMPLATE["key"] == "existing_change"
    finally:
        db.close()

    created = _create(client, name="Maintain booking")
    project_id = created.json()["id"]
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        project.category = "maintenance"
        project.status = "planned"
        db.add(
            RepositoryBinding(
                project_id=project_id,
                github_owner="douniash",
                github_repo="gym-online-booking",
                remote_url="https://github.com/douniash/gym-online-booking.git",
                origin="connected",
            )
        )
        from app.models.tables import RequirementVersion

        db.add(RequirementVersion(project_id=project_id, number=1, status="approved"))
        db.commit()
    finally:
        db.close()

    started = client.post(f"/projects/{project_id}/runs")
    assert started.status_code == 201, started.text
    run = started.json()
    assert run["template_key"] == "existing_change"
    keys = [task["key"] for task in run["tasks"]]
    assert keys == ["repo_intel", "change_impl", "qa_change", "review"]


def test_existing_change_run_requires_connected_repo(client):
    created = _create(client, name="No connection")
    project_id = created.json()["id"]
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        project.category = "enhancement"
        project.status = "planned"
        from app.models.tables import RequirementVersion

        db.add(RequirementVersion(project_id=project_id, number=1, status="approved"))
        db.commit()
    finally:
        db.close()
    started = client.post(f"/projects/{project_id}/runs")
    assert started.status_code == 422
    assert started.json()["error"]["code"] == "missing_repository"


def test_agent_scores_from_finished_tasks(client):
    created = _create(client, name="Score project")
    project_id = created.json()["id"]
    db = SessionLocal()
    try:
        run = WorkflowRun(project_id=project_id, template_key="new_web_api", status="succeeded")
        db.add(run)
        db.flush()
        db.add(Task(run_id=run.id, key="api_impl", title="API", agent_key="developer", status="passed"))
        db.add(
            Task(
                run_id=run.id,
                key="web_impl",
                title="Web",
                agent_key="developer",
                status="failed",
                error_repeat_count=1,
            )
        )
        db.commit()
        scores = {row["agent_key"]: row for row in agent_scores(db)}
        assert scores["developer"]["tasks"] == 2
        assert scores["developer"]["success_rate"] == 0.5
        assert scores["developer"]["first_pass_rate"] == 0.5
    finally:
        db.close()

    listed = client.get("/agents/scores")
    assert listed.status_code == 200
    developer = next(row for row in listed.json() if row["agent_key"] == "developer")
    assert developer["tasks"] == 2


def test_benchmark_compares_two_models_without_changing_defaults(client, monkeypatch):
    calls: list[str] = []

    async def fake_complete(**kwargs):
        model = kwargs.get("model")
        calls.append(model)
        usage = kwargs.get("usage_out")
        if usage is not None:
            usage.update({"model": model, "input_tokens": 8, "output_tokens": 4})
        return '{"answer": 4}'

    monkeypatch.setattr("app.services.benchmark.gateway.complete_anthropic", fake_complete)
    before = client.get("/models").json()
    result = client.post(
        "/evals/benchmark",
        json={"models": ["claude-sonnet-5-5", "claude-haiku-5-5"]},
    )
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["default_unchanged"] is True
    assert body["status"] == "passed"
    assert [row["model"] for row in body["models"]] == ["claude-sonnet-5-5", "claude-haiku-5-5"]
    assert calls == ["claude-sonnet-5-5", "claude-haiku-5-5"]
    after = client.get("/models").json()
    assert after["classes"] == before["classes"]
    db = SessionLocal()
    try:
        stored = db.query(EvalRun).filter(EvalRun.case_key == "EV-BENCH-01").one()
        assert stored.status == "passed"
    finally:
        db.close()
