from app.services.totp import totp_code
from tests.conftest import TEST_OWNER_PASSWORD


def _enable_2fa(client) -> tuple[str, list[str]]:
    setup = client.post("/auth/2fa/setup")
    assert setup.status_code == 200, setup.text
    secret = setup.json()["secret"]
    enable = client.post("/auth/2fa/enable", json={"code": totp_code(secret)})
    assert enable.status_code == 200, enable.text
    return secret, enable.json()["recovery_codes"]


def test_totp_login_requires_authenticator_code(client):
    secret, codes = _enable_2fa(client)
    assert len(codes) == 8
    client.post("/auth/logout")

    login = client.post(
        "/auth/login",
        json={"email": "douniash@gmail.com", "password": TEST_OWNER_PASSWORD},
    )
    assert login.status_code == 200
    body = login.json()
    assert body["authenticated"] is False
    assert body["two_factor_required"] is True
    assert client.get("/projects").status_code == 401

    denied = client.post("/auth/2fa/verify", json={"code": "000000"})
    assert denied.status_code == 401

    verified = client.post("/auth/2fa/verify", json={"code": totp_code(secret)})
    assert verified.status_code == 200
    assert verified.json()["authenticated"] is True
    assert verified.json()["two_factor_enabled"] is True
    assert client.get("/projects").status_code == 200


def test_recovery_code_works_once_and_2fa_can_be_disabled(client):
    secret, codes = _enable_2fa(client)
    recovery = codes[0]
    client.post("/auth/logout")

    client.post("/auth/login", json={"email": "douniash@gmail.com", "password": TEST_OWNER_PASSWORD})
    verified = client.post("/auth/2fa/verify", json={"code": recovery})
    assert verified.status_code == 200
    assert client.get("/projects").status_code == 200

    client.post("/auth/logout")
    client.post("/auth/login", json={"email": "douniash@gmail.com", "password": TEST_OWNER_PASSWORD})
    reused = client.post("/auth/2fa/verify", json={"code": recovery})
    assert reused.status_code == 401

    client.post("/auth/2fa/verify", json={"code": totp_code(secret)})
    disabled = client.post(
        "/auth/2fa/disable",
        json={"password": TEST_OWNER_PASSWORD, "code": totp_code(secret)},
    )
    assert disabled.status_code == 200
    assert disabled.json()["enabled"] is False

    client.post("/auth/logout")
    login = client.post(
        "/auth/login",
        json={"email": "douniash@gmail.com", "password": TEST_OWNER_PASSWORD},
    )
    assert login.json()["authenticated"] is True
    assert login.json()["two_factor_required"] is False
