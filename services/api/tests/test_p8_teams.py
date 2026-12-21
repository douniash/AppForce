from tests.conftest import TEST_OWNER_PASSWORD

MEMBER_PASSWORD = "member-password"


def test_owner_can_add_member_and_member_can_sign_in(client):
    team = client.get("/team")
    assert team.status_code == 200
    body = team.json()
    assert body["name"] == "AppForge"
    assert body["role"] == "owner"
    assert any(row["role"] == "owner" for row in body["members"])

    created = client.post(
        "/team/members",
        json={
            "email": "member@example.com",
            "display_name": "Team Member",
            "password": MEMBER_PASSWORD,
            "role": "member",
        },
    )
    assert created.status_code == 201, created.text
    assert any(row["email"] == "member@example.com" for row in created.json()["members"])

    client.post("/auth/logout")
    login = client.post("/auth/login", json={"email": "member@example.com", "password": MEMBER_PASSWORD})
    assert login.status_code == 200
    assert login.json()["authenticated"] is True
    assert login.json()["role"] == "member"
    assert client.get("/projects").status_code == 200
    denied = client.post(
        "/team/members",
        json={
            "email": "other@example.com",
            "display_name": "Other",
            "password": MEMBER_PASSWORD,
            "role": "viewer",
        },
    )
    assert denied.status_code == 403


def test_viewer_cannot_create_project_and_member_cannot_delete(client):
    project = client.post(
        "/projects",
        json={
            "name": "Team permissions",
            "category": "new_application",
            "profiles": ["web-next"],
            "budget_eur": 50,
            "autonomy": "semi_autonomous",
        },
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]

    client.post(
        "/team/members",
        json={
            "email": "viewer@example.com",
            "display_name": "Viewer",
            "password": MEMBER_PASSWORD,
            "role": "viewer",
        },
    )
    client.post(
        "/team/members",
        json={
            "email": "member@example.com",
            "display_name": "Member",
            "password": MEMBER_PASSWORD,
            "role": "member",
        },
    )

    client.post("/auth/logout")
    client.post("/auth/login", json={"email": "viewer@example.com", "password": MEMBER_PASSWORD})
    assert client.get("/projects").status_code == 200
    blocked = client.post(
        "/projects",
        json={
            "name": "Viewer project",
            "category": "new_application",
            "profiles": ["web-next"],
            "budget_eur": 50,
            "autonomy": "semi_autonomous",
        },
    )
    assert blocked.status_code == 403

    client.post("/auth/logout")
    client.post("/auth/login", json={"email": "member@example.com", "password": MEMBER_PASSWORD})
    delete_denied = client.delete(f"/projects/{project_id}")
    assert delete_denied.status_code == 403

    secret_denied = client.put("/secrets/anthropic_api_key", json={"value": "sk-test"})
    assert secret_denied.status_code == 403

    client.post("/auth/logout")
    client.post("/auth/login", json={"email": "douniash@gmail.com", "password": TEST_OWNER_PASSWORD})
    deleted = client.delete(f"/projects/{project_id}")
    assert deleted.status_code == 200
