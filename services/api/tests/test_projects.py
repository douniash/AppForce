def _create(client, **overrides):
    payload = {
        "name": "Booking",
        "category": "new_application",
        "profiles": ["rest-fastapi", "web-next"],
        "budget_eur": 50,
    }
    payload.update(overrides)
    return client.post("/projects", json=payload)


def test_create_list_and_get_project(client):
    created = _create(client)
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "Booking"
    assert body["status"] == "draft"
    assert body["budget_eur"] == 50
    assert {item["profile_key"] for item in body["profiles"]} == {"rest-fastapi", "web-next"}

    listed = client.get("/projects")
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [body["id"]]

    fetched = client.get(f"/projects/{body['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == body["id"]

    cost = client.get(f"/projects/{body['id']}/cost")
    assert cost.status_code == 200
    assert cost.json()["budget_eur"] == 50
    assert cost.json()["actual_eur"] == 0


def test_missing_project_returns_not_found(client):
    response = client.get("/projects/missing-project")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_deferred_profile_is_rejected(client):
    response = _create(client, profiles=["fabric-powerbi"])
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "deferred_profile"


def test_unknown_profile_is_rejected(client):
    response = _create(client, profiles=["not-a-profile"])
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unknown_profile"


def test_deferred_maui_profile_is_rejected(client):
    response = _create(client, profiles=["mobile-maui"], mobile_target="android")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "deferred_profile"


def _force_maui_profile(project_id: str) -> None:
    from app.db import SessionLocal
    from app.models.tables import ProjectProfile

    db = SessionLocal()
    try:
        row = db.query(ProjectProfile).filter(ProjectProfile.project_id == project_id).one()
        row.profile_key = "mobile-maui"
        row.target = "android"
        db.commit()
    finally:
        db.close()


def test_migrate_maui_project_to_flutter(client):
    created = _create(client, name="Gym Mobile", profiles=["mobile-flutter"])
    project_id = created.json()["id"]
    _force_maui_profile(project_id)

    migrated = client.post(f"/projects/{project_id}/migrate-mobile")
    assert migrated.status_code == 200
    assert migrated.json()["profiles"] == [{"profile_key": "mobile-flutter", "target": "android"}]

    again = client.post(f"/projects/{project_id}/migrate-mobile")
    assert again.status_code == 200
    assert again.json()["profiles"] == [{"profile_key": "mobile-flutter", "target": "android"}]


def test_migrate_mobile_rejects_non_maui_project(client):
    project_id = _create(client).json()["id"]
    response = client.post(f"/projects/{project_id}/migrate-mobile")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "not_maui_project"


def test_migrate_mobile_keeps_the_api_profile(client):
    created = _create(client, name="Gym Mobile", profiles=["rest-fastapi", "mobile-flutter"])
    project_id = created.json()["id"]
    from app.db import SessionLocal
    from app.models.tables import ProjectProfile

    db = SessionLocal()
    try:
        row = (
            db.query(ProjectProfile)
            .filter(ProjectProfile.project_id == project_id, ProjectProfile.profile_key == "mobile-flutter")
            .one()
        )
        row.profile_key = "mobile-maui"
        db.commit()
    finally:
        db.close()

    migrated = client.post(f"/projects/{project_id}/migrate-mobile")
    assert migrated.status_code == 200
    keys = {(item["profile_key"], item["target"]) for item in migrated.json()["profiles"]}
    assert keys == {("rest-fastapi", None), ("mobile-flutter", "android")}


def test_migrate_mobile_blocked_while_run_is_active(client):
    created = _create(client, name="Gym Mobile", profiles=["mobile-flutter"])
    project_id = created.json()["id"]
    _force_maui_profile(project_id)
    from app.db import SessionLocal
    from app.models.tables import WorkflowRun

    db = SessionLocal()
    try:
        db.add(WorkflowRun(project_id=project_id, template_key="new_mobile", status="running"))
        db.commit()
    finally:
        db.close()

    response = client.post(f"/projects/{project_id}/migrate-mobile")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "run_already_active"


def test_mobile_profile_defaults_to_android(client):
    created = _create(client, name="Mobile", profiles=["mobile-flutter"])
    assert created.status_code == 201
    profiles = created.json()["profiles"]
    assert profiles == [{"profile_key": "mobile-flutter", "target": "android"}]


def test_budget_cannot_drop_below_spend(client):
    project_id = _create(client).json()["id"]
    from app.db import SessionLocal
    from app.models.tables import UsageRecord

    db = SessionLocal()
    try:
        db.add(
            UsageRecord(
                project_id=project_id,
                model="test-model",
                cost_eur=2.18,
            )
        )
        db.commit()
    finally:
        db.close()

    rejected = client.patch(f"/projects/{project_id}/budget", json={"budget_eur": 1})
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "budget_below_spend"
    assert "2.18" in rejected.json()["error"]["message"]

    accepted = client.patch(f"/projects/{project_id}/budget", json={"budget_eur": 40})
    assert accepted.status_code == 200
    assert accepted.json()["budget_eur"] == 40


def test_project_list_reports_latest_run_progress(client):
    from app.db import SessionLocal
    from app.models.tables import Task, WorkflowRun

    project_id = _create(client).json()["id"]
    listed = client.get("/projects").json()[0]
    assert listed["progress_percent"] == 0
    assert listed["agent_count"] == 0

    db = SessionLocal()
    try:
        run = WorkflowRun(project_id=project_id, template_key="new_web_api", status="running")
        db.add(run)
        db.flush()
        db.add(
            Task(
                run_id=run.id,
                key="api",
                title="API",
                agent_key="developer",
                status="passed",
            )
        )
        db.add(
            Task(
                run_id=run.id,
                key="web",
                title="Web",
                agent_key="qa",
                status="running",
            )
        )
        db.commit()
    finally:
        db.close()

    listed = client.get("/projects").json()[0]
    assert listed["progress_percent"] == 50
    assert listed["running_agents"] == 1
    assert listed["agent_count"] == 2
    assert listed["latest_run_status"] == "running"
    assert listed["active_task_title"] == "Web"
    fetched = client.get(f"/projects/{project_id}").json()
    assert fetched["progress_percent"] == 50
    assert fetched["agent_count"] == 2


def test_archive_project(client):
    project_id = _create(client).json()["id"]
    archived = client.post(f"/projects/{project_id}/archive")
    assert archived.status_code == 200
    assert archived.json()["status"] == "archived"


def test_draft_project_cannot_start_factory(client):
    project_id = _create(client).json()["id"]
    response = client.post(f"/projects/{project_id}/runs")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "project_not_planned"
