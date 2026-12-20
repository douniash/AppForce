from app.db import SessionLocal
from app.models.tables import Artifact, Project, RequirementVersion, Task, WorkflowRun


def _planned_project(client, profiles, mobile_target=None):
    payload = {
        "name": "Factory",
        "profiles": profiles,
        "budget_eur": 50,
    }
    if mobile_target:
        payload["mobile_target"] = mobile_target
    project_id = client.post("/projects", json=payload).json()["id"]
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        project.status = "planned"
        db.add(
            RequirementVersion(
                project_id=project_id,
                number=1,
                status="approved",
                plan_summary="Approved plan",
            )
        )
        db.commit()
    finally:
        db.close()
    return project_id


def test_web_run_creates_template_tasks(client):
    project_id = _planned_project(client, ["rest-fastapi", "web-next"])
    started = client.post(f"/projects/{project_id}/runs")
    assert started.status_code == 201
    body = started.json()
    assert body["template_key"] == "new_web_api"
    assert body["status"] in {"pending", "running"}
    keys = [task["key"] for task in body["tasks"]]
    assert keys == [
        "api_contract",
        "database",
        "api_impl",
        "web_impl",
        "qa_api",
        "qa_web",
        "review",
    ]
    contract = next(task for task in body["tasks"] if task["key"] == "api_contract")
    assert contract["status"] == "ready"

    again = client.post(f"/projects/{project_id}/runs")
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "run_already_active"


def test_mobile_run_starts_at_screen_contract_when_api_exists(client):
    project_id = _planned_project(client, ["rest-fastapi", "mobile-flutter"], mobile_target="android")
    db = SessionLocal()
    try:
        db.add(Artifact(project_id=project_id, type="openapi", title="API", body="{}"))
        db.commit()
    finally:
        db.close()
    started = client.post(f"/projects/{project_id}/runs")
    assert started.status_code == 201
    body = started.json()
    keys = [task["key"] for task in body["tasks"]]
    assert "api_contract" not in keys
    screen = next(task for task in body["tasks"] if task["key"] == "screen_contract")
    assert screen["status"] == "ready"
    assert body["status"] == "running"


def test_mobile_run_requires_api_contract(client):
    project_id = _planned_project(client, ["mobile-flutter"], mobile_target="android")
    response = client.post(f"/projects/{project_id}/runs")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "missing_api_contract"


def test_pause_resume_and_cancel_run(client):
    project_id = _planned_project(client, ["rest-fastapi", "web-next"])
    run = client.post(f"/projects/{project_id}/runs").json()
    run_id = run["id"]

    paused = client.post(f"/runs/{run_id}/pause")
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"

    paused_again = client.post(f"/runs/{run_id}/pause")
    assert paused_again.status_code == 409

    resumed = client.post(f"/runs/{run_id}/resume")
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "running"

    cancelled = client.post(f"/runs/{run_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert all(task["status"] in {"passed", "cancelled"} for task in cancelled.json()["tasks"])

    project = client.get(f"/projects/{project_id}")
    assert project.json()["status"] == "planned"


def test_task_instruction_cancel_and_priority(client):
    project_id = _planned_project(client, ["rest-fastapi", "web-next"])
    run = client.post(f"/projects/{project_id}/runs").json()
    task = next(item for item in run["tasks"] if item["key"] == "api_contract")

    instructed = client.post(
        f"/tasks/{task['id']}/instructions",
        json={"instruction": "Keep the booking contract small."},
    )
    assert instructed.status_code == 200
    assert instructed.json()["status"] == "ready"

    db = SessionLocal()
    try:
        stored = db.get(Task, task["id"])
        assert stored.instruction == "Keep the booking contract small."
    finally:
        db.close()

    priority = client.post(f"/tasks/{task['id']}/priority", json={"priority": 7})
    assert priority.status_code == 200

    cancelled = client.post(f"/tasks/{task['id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    missing = client.get("/tasks/missing-task")
    assert missing.status_code == 404


def test_task_columns_exist_after_startup(client):
    from sqlalchemy import inspect

    from app.db import engine

    columns = {column["name"] for column in inspect(engine).get_columns("tasks")}
    assert {
        "last_error_signature",
        "error_repeat_count",
        "checkpoint_id",
        "source_key",
        "instruction",
    }.issubset(columns)

    project_id = _planned_project(client, ["rest-fastapi", "web-next"])
    run_id = client.post(f"/projects/{project_id}/runs").json()["id"]
    db = SessionLocal()
    try:
        run = db.get(WorkflowRun, run_id)
        assert run is not None
    finally:
        db.close()
