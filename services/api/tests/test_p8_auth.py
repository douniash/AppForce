from tests.conftest import TEST_OWNER_PASSWORD


def test_health_stays_public(client):
    client.post("/auth/logout")
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_projects_require_session(client):
    client.post("/auth/logout")
    response = client.get("/projects")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_setup_login_logout_and_password_change(client):
    client.post("/auth/logout")
    status = client.get("/auth/status")
    assert status.status_code == 200
    body = status.json()
    assert body["authenticated"] is False
    assert body["setup_required"] is False
    assert body["two_factor_required"] is False

    denied = client.post("/auth/login", json={"email": body["owner_email"], "password": "wrong-password"})
    assert denied.status_code == 401

    login = client.post("/auth/login", json={"email": body["owner_email"], "password": TEST_OWNER_PASSWORD})
    assert login.status_code == 200
    assert login.json()["authenticated"] is True
    assert client.get("/projects").status_code == 200

    changed = client.post(
        "/auth/password",
        json={"current_password": TEST_OWNER_PASSWORD, "new_password": "another-password"},
    )
    assert changed.status_code == 200
    client.post("/auth/logout")
    old = client.post("/auth/login", json={"email": body["owner_email"], "password": TEST_OWNER_PASSWORD})
    assert old.status_code == 401
    fresh = client.post("/auth/login", json={"email": body["owner_email"], "password": "another-password"})
    assert fresh.status_code == 200


def test_first_setup_and_second_setup(client):
    from tests.conftest import truncate_and_seed

    client.cookies.clear()
    truncate_and_seed()
    status = client.get("/auth/status")
    assert status.json()["setup_required"] is True
    short = client.post("/auth/setup", json={"password": "short"})
    assert short.status_code == 422
    setup = client.post("/auth/setup", json={"password": TEST_OWNER_PASSWORD})
    assert setup.status_code == 200
    assert setup.json()["authenticated"] is True
    again = client.post("/auth/setup", json={"password": "another-password"})
    assert again.status_code == 409
