from __future__ import annotations

import http.client
import json
import shutil

from app.db import SessionLocal
from app.models.tables import Approval, MemoryItem, Task, WorkflowRun
from app.services.ci import profile_commands, workflow_for_profiles
from app.services.memory import context_block, remember, select_memory
from app.services.preview import PREVIEW_ROOT, preview_command, preview_port, preview_status, start_web_preview
from app.services.sandbox import WORKSPACES_ROOT
from app.services.security_scan import parse_scan_output, store_scan


def _create(client, **overrides):
    payload = {
        "name": "P5 Project",
        "category": "new_application",
        "profiles": ["rest-fastapi", "web-next"],
        "budget_eur": 50,
    }
    payload.update(overrides)
    return client.post("/projects", json=payload)


def test_memory_selection_keeps_relevant_records(client):
    created = _create(client)
    project_id = created.json()["id"]
    db = SessionLocal()
    try:
        remember(db, scope="project", scope_id=project_id, kind="adr", body="Use FastAPI for bookings")
        remember(db, scope="project", scope_id=project_id, kind="note", body="Unrelated paint color")
        remember(db, scope="global", kind="note", body="Keep secrets out of prompts")
        remember(db, scope="project", scope_id="other-project", kind="adr", body="Other project FastAPI")
        db.commit()
        selected = select_memory(db, project_id=project_id, query="FastAPI bookings", limit=2)
        bodies = [item.body for item in selected]
        assert "Use FastAPI for bookings" in bodies
        assert "Other project FastAPI" not in bodies
        block = context_block(db, project_id=project_id, query="FastAPI bookings")
        assert "Relevant memory" in block
        assert "Use FastAPI for bookings" in block
    finally:
        db.close()

    listed = client.get(f"/memory?project_id={project_id}")
    assert listed.status_code == 200
    assert any(row["kind"] == "adr" for row in listed.json())


def test_cost_types_keep_non_ai_amounts_at_zero(client):
    created = _create(client)
    cost = client.get(f"/projects/{created.json()['id']}/cost")
    assert cost.status_code == 200
    body = cost.json()
    assert body["estimate_ai_eur"] == 0
    assert body["actual_ai_eur"] == 0
    assert body["infrastructure_eur"] == 0
    assert body["storage_eur"] == 0
    assert body["external_api_eur"] == 0


def test_ci_workflow_uses_the_same_profile_commands():
    web = workflow_for_profiles({"web-next", "rest-fastapi"})
    assert "npm test" in web
    assert "npm run build" in web
    assert "pytest" in web
    assert "pip install -r requirements.txt" in web
    assert "hashFiles(" not in web
    mobile = workflow_for_profiles({"mobile-flutter"})
    assert "flutter pub get" in mobile
    assert "flutter test" in mobile
    assert "flutter build apk --debug" in mobile
    assert "scripts.build" in web
    assert ["npm", "test"] in profile_commands("web-next")
    assert ["pytest"] in profile_commands("rest-fastapi")
    assert ["flutter", "test"] in profile_commands("mobile-flutter")


def test_preview_binds_localhost_only(client, monkeypatch):
    created = _create(client)
    project_id = created.json()["id"]
    web = WORKSPACES_ROOT / project_id / "apps" / "web"
    web.mkdir(parents=True, exist_ok=True)
    (web / "package.json").write_text('{"name":"preview"}', encoding="utf-8")
    calls: list[list[str]] = []

    def fake_run(argv, **_kwargs):
        calls.append(list(argv))

        class Result:
            returncode = 0
            stdout = "true" if "inspect" in argv else "container"
            stderr = ""

        return Result()

    monkeypatch.setattr("app.services.preview.docker_executable", lambda: "docker")
    monkeypatch.setattr("app.services.preview.subprocess.run", fake_run)
    monkeypatch.setattr("app.services.preview._http_ok", lambda *_: True)
    started = start_web_preview(project_id, WORKSPACES_ROOT / project_id)
    assert started["url"] == f"http://127.0.0.1:{preview_port(project_id)}"
    run_call = next(call for call in calls if "run" in call)
    assert "-p" in run_call
    published = run_call[run_call.index("-p") + 1]
    assert published.startswith("127.0.0.1:")
    assert "--rm" not in run_call
    assert f"appforge.project_id={project_id}" in run_call

    response = client.get(f"/projects/{project_id}/preview")
    assert response.status_code == 200
    assert response.json()["port"] == preview_port(project_id)
    shutil.rmtree(WORKSPACES_ROOT / project_id, ignore_errors=True)
    shutil.rmtree(PREVIEW_ROOT / project_id, ignore_errors=True)


def test_preview_starts_the_api_when_main_py_exists(client, monkeypatch):
    created = _create(client)
    project_id = created.json()["id"]
    root = WORKSPACES_ROOT / project_id
    web = root / "apps" / "web"
    api = root / "apps" / "api"
    web.mkdir(parents=True, exist_ok=True)
    api.mkdir(parents=True, exist_ok=True)
    (web / "package.json").write_text('{"name":"preview"}', encoding="utf-8")
    (api / "main.py").write_text("app = None\n", encoding="utf-8")
    calls: list[list[str]] = []

    def fake_run(argv, **_kwargs):
        calls.append(list(argv))

        class Result:
            returncode = 0
            stdout = "true" if "inspect" in argv else "container"
            stderr = ""

        return Result()

    monkeypatch.setattr("app.services.preview.docker_executable", lambda: "docker")
    monkeypatch.setattr("app.services.preview.subprocess.run", fake_run)
    monkeypatch.setattr("app.services.preview._http_ok", lambda *_: True)
    start_web_preview(project_id, root)
    names = [call[call.index("--name") + 1] for call in calls if "--name" in call]
    assert f"appforge-preview-api-{project_id[:8]}" in names
    assert f"appforge-preview-{project_id[:8]}" in names
    shutil.rmtree(root, ignore_errors=True)
    shutil.rmtree(PREVIEW_ROOT / project_id, ignore_errors=True)


def test_preview_http_check_treats_a_closed_connection_as_not_ready(monkeypatch):
    def boom(*_args, **_kwargs):
        raise http.client.RemoteDisconnected("closed")

    monkeypatch.setattr("app.services.preview.urllib.request.urlopen", boom)
    from app.services.preview import _http_ok

    assert _http_ok("http://127.0.0.1:9/") is False


def test_preview_command_serves_a_web_app_without_next(tmp_path):
    web = tmp_path / "apps" / "web"
    web.mkdir(parents=True)
    (web / "package.json").write_text('{"name":"web","scripts":{"test":"node --test"}}', encoding="utf-8")
    command = preview_command(web)
    assert "next start" not in command
    assert "/preview/server.js" in command


def test_preview_index_loads_project_styles(tmp_path):
    from app.services.preview import preview_index_html

    web = tmp_path / "apps" / "web"
    styles = web / "styles"
    styles.mkdir(parents=True)
    (styles / "font.css").write_text("body { font-style: italic; }", encoding="utf-8")
    html = preview_index_html(web)
    assert 'href="/styles/font.css"' in html
    assert "Class schedule" in html


def test_critical_scan_blocks_merge(client):
    created = _create(client)
    project_id = created.json()["id"]
    parsed = parse_scan_output(
        json.dumps({"vulnerabilities": {"left-pad": {"severity": "critical", "via": "CVE-TEST"}}})
    )
    assert parsed["critical"] == 1
    mixed = parse_scan_output(
        "Collecting pip-audit\n"
        + json.dumps(
            {
                "dependencies": [
                    {
                        "name": "pytest",
                        "vulns": [{"id": "PYSEC-TEST", "aliases": ["CVE-TEST"]}],
                    }
                ]
            }
        )
    )
    assert mixed["findings"][0]["package"] == "pytest"
    assert mixed["findings"][0]["detail"] == "PYSEC-TEST"
    assert mixed["critical"] == 0
    db = SessionLocal()
    try:
        store_scan(db, project_id, parsed)
        approval = Approval(project_id=project_id, type="merge", status="open")
        db.add(approval)
        db.commit()
        approval_id = approval.id
    finally:
        db.close()

    blocked = client.post(f"/approvals/{approval_id}/decide", json={"decision": "approved"})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "merge_blocked"


def test_ci_failure_opens_a_defect(client):
    created = _create(client)
    project_id = created.json()["id"]
    db = SessionLocal()
    try:
        run = WorkflowRun(project_id=project_id, template_key="new_web_api", status="running")
        db.add(run)
        db.flush()
        db.add(Task(run_id=run.id, key="web_impl", title="Web", agent_key="developer", status="passed"))
        db.commit()
        run_id = run.id
    finally:
        db.close()

    reported = client.post(
        f"/projects/{project_id}/ci",
        json={"status": "failure", "detail": "npm test failed"},
    )
    assert reported.status_code == 200
    assert reported.json()["status"] == "failure"

    db = SessionLocal()
    try:
        defect = db.query(Task).filter(Task.run_id == run_id, Task.source_key == "web_impl").one()
        assert defect.status == "ready"
        assert "CI failed" in (defect.last_error or "")
    finally:
        db.close()


def test_preview_status_marks_the_site_reachable_only_when_it_answers(monkeypatch):
    monkeypatch.setattr("app.services.preview._container_running", lambda _name: True)
    monkeypatch.setattr("app.services.preview._http_ok", lambda _url: True)
    up = preview_status("ebbb97af-4fcf-4303-8840-20edecf989fa")
    assert up["status"] == "running"
    assert up["reachable"] is True
    monkeypatch.setattr("app.services.preview._http_ok", lambda _url: False)
    down = preview_status("ebbb97af-4fcf-4303-8840-20edecf989fa")
    assert down["status"] == "running"
    assert down["reachable"] is False
    monkeypatch.setattr("app.services.preview._container_running", lambda _name: False)
    stopped = preview_status("ebbb97af-4fcf-4303-8840-20edecf989fa")
    assert stopped["status"] == "stopped"
    assert stopped["reachable"] is False


def test_delete_removes_project_memory(client, monkeypatch):
    created = _create(client, name="Memory Gone")
    project_id = created.json()["id"]
    client.post(
        "/memory",
        json={"scope": "project", "scope_id": project_id, "kind": "decision", "body": "Plan approved"},
    )
    monkeypatch.setattr("app.services.delete_project._stop_project_containers", lambda *_: 0)
    monkeypatch.setattr("app.services.delete_project._gh", lambda *args, **kwargs: "")
    monkeypatch.setattr("app.services.preview.stop_preview", lambda *_: None)
    deleted = client.delete(f"/projects/{project_id}")
    assert deleted.status_code == 200
    db = SessionLocal()
    try:
        leftover = db.query(MemoryItem).filter(MemoryItem.scope_id == project_id).all()
        assert leftover == []
    finally:
        db.close()


def test_ci_refresh_without_repository_is_unavailable(client):
    created = _create(client)
    refreshed = client.post(f"/projects/{created.json()['id']}/ci/refresh")
    assert refreshed.status_code == 200
    assert refreshed.json()["status"] == "unavailable"


def test_notification_summary_counts_today(client):
    summary = client.get("/notifications/summary")
    assert summary.status_code == 200
    assert summary.json()["count"] == 0
    assert "date" in summary.json()
