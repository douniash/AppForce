from tests.conftest import TEST_OWNER_PASSWORD


def test_api_token_reads_v1_and_can_be_revoked(client):
    created = client.post("/api-tokens", json={"name": "CI"})
    assert created.status_code == 201, created.text
    secret = created.json()["token"]
    assert secret.startswith("af_")
    assert created.json()["token_prefix"] == secret[:11]

    listed = client.get("/api-tokens")
    assert listed.status_code == 200
    assert "token" not in listed.json()[0]
    assert listed.json()[0]["name"] == "CI"

    client.post("/auth/logout")
    denied = client.get("/v1/me")
    assert denied.status_code == 401

    me = client.get("/v1/me", headers={"Authorization": f"Bearer {secret}"})
    assert me.status_code == 200
    assert me.json()["email"] == "douniash@gmail.com"
    assert me.json()["role"] == "owner"

    projects = client.get("/v1/projects", headers={"Authorization": f"Bearer {secret}"})
    assert projects.status_code == 200

    client.cookies.clear()
    client.post("/auth/login", json={"email": "douniash@gmail.com", "password": TEST_OWNER_PASSWORD})
    revoked = client.delete(f"/api-tokens/{created.json()['id']}")
    assert revoked.status_code == 200
    client.post("/auth/logout")
    again = client.get("/v1/me", headers={"Authorization": f"Bearer {secret}"})
    assert again.status_code == 401


def test_viewer_token_cannot_create_a_project(client):
    client.post(
        "/team/members",
        json={
            "email": "viewer@example.com",
            "display_name": "Viewer",
            "password": "viewer-password",
            "role": "viewer",
        },
    )
    client.post("/auth/logout")
    client.post("/auth/login", json={"email": "viewer@example.com", "password": "viewer-password"})
    created = client.post("/api-tokens", json={"name": "Read"})
    assert created.status_code == 201, created.text
    secret = created.json()["token"]
    client.post("/auth/logout")

    blocked = client.post(
        "/v1/projects",
        headers={"Authorization": f"Bearer {secret}"},
        json={
            "name": "From viewer token",
            "category": "new_application",
            "profiles": ["web-next"],
            "budget_eur": 50,
            "autonomy": "semi_autonomous",
        },
    )
    assert blocked.status_code == 403
    readable = client.get("/v1/projects", headers={"Authorization": f"Bearer {secret}"})
    assert readable.status_code == 200
