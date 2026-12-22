def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_seeded_agents_and_profiles(client):
    agents = client.get("/agents")
    assert agents.status_code == 200
    keys = {row["key"] for row in agents.json()}
    assert keys == {
        "analyst",
        "architect",
        "developer",
        "mobile_developer",
        "qa",
            "reviewer",
            "ticket_agent",
            "notification_agent",
            "data_bi",
    }
    developer = next(row for row in agents.json() if row["key"] == "developer")
    assert developer["status"] == "active"
    assert developer["prompt_version"] == 1
    data_bi = next(row for row in agents.json() if row["key"] == "data_bi")
    assert data_bi["status"] == "disabled"


def test_agent_limits_can_be_updated(client):
    response = client.patch("/agents/developer", json={"max_retries": 2, "max_runtime_minutes": 20})
    assert response.status_code == 200
    body = response.json()
    assert body["max_retries"] == 2
    assert body["max_runtime_minutes"] == 20


def test_models_never_return_secret_values(client):
    response = client.get("/models")
    assert response.status_code == 200
    body = response.json()
    assert body["primary_provider"] == "anthropic"
    assert "anthropic_api_key_set" in body
    assert "openai_api_key_set" in body
    dumped = str(body)
    assert "sk-" not in dumped
    assert "api_key" not in dumped or dumped.count("api_key") == dumped.count("api_key_set")


def test_platform_status_and_inbox(client):
    status = client.get("/platform/status")
    assert status.status_code == 200
    body = status.json()
    assert body["database"] == "postgresql"
    assert body["owner_email"] == "douniash@gmail.com"
    assert "docker_ok" in body
    assert "github_ok" in body

    inbox = client.get("/platform/inbox")
    assert inbox.status_code == 200
    payload = inbox.json()
    assert payload["open_approvals_total"] == 0
    assert payload["pending_answers_total"] == 0

    created = client.post(
        "/projects",
        json={
            "name": "Needs approval",
            "category": "new_application",
            "profiles": ["rest-fastapi"],
            "budget_eur": 50,
        },
    )
    assert created.status_code == 201
    from app.db import SessionLocal
    from app.models.tables import Approval

    db = SessionLocal()
    try:
        db.add(
            Approval(
                project_id=created.json()["id"],
                type="architecture",
                status="open",
                notes="Review the API contract",
            )
        )
        db.commit()
    finally:
        db.close()

    inbox = client.get("/platform/inbox")
    assert inbox.json()["open_approvals_total"] == 1


def test_empty_approvals_and_notifications(client):
    approvals = client.get("/approvals")
    assert approvals.status_code == 200
    assert approvals.json() == []
    notifications = client.get("/notifications")
    assert notifications.status_code == 200
    assert notifications.json() == []
