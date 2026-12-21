from app.services.secrets import delete_secret, get_secret


class _Ok:
    is_success = True
    status_code = 200


def test_notification_channel_delivers_without_calling_the_real_url(client, monkeypatch):
    posted = []

    def fake_post(url, json, timeout):
        posted.append({"url": url, "json": json, "timeout": timeout})
        return _Ok()

    monkeypatch.setattr("app.services.channels.httpx.post", fake_post)
    created = client.post(
        "/notification-channels",
        json={"kind": "slack", "name": "Ops", "target_url": "https://example.test/hook"},
    )
    assert created.status_code == 201, created.text
    channel_id = created.json()["id"]
    tested = client.post(f"/notification-channels/{channel_id}/test")
    assert tested.status_code == 200, tested.text
    assert tested.json()["last_status"] == "delivered"
    assert posted[0]["url"] == "https://example.test/hook"
    assert "text" in posted[0]["json"]


def test_billing_invoice_uses_recorded_usage_only(client):
    usage = client.get("/billing")
    assert usage.status_code == 200
    assert usage.json()["usage"]["plan"] == "local"
    created = client.post("/billing/invoices", json={})
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "draft"
    issued = client.post(f"/billing/invoices/{created.json()['id']}/issue")
    assert issued.json()["status"] == "issued"
    paid = client.post(f"/billing/invoices/{created.json()['id']}/paid")
    assert paid.json()["status"] == "paid"


def test_marketplace_installs_local_catalog_items(client):
    catalog = client.get("/marketplace")
    assert catalog.status_code == 200
    keys = {row["key"] for row in catalog.json()}
    assert keys == {"docs_writer", "review_only"}
    installed = client.post("/marketplace/docs_writer/install")
    assert installed.status_code == 200, installed.text
    agents = client.get("/agents")
    assert any(row["key"] == "docs_writer" for row in agents.json())
    again = client.post("/marketplace/docs_writer/install")
    assert again.status_code == 409
    workflow = client.post("/marketplace/review_only/install")
    assert workflow.status_code == 200, workflow.text
    templates = client.get("/workflows")
    assert any(row["key"] == "review_only" for row in templates.json())


def test_workflow_designer_clones_builtin_and_saves_custom(client):
    listed = client.get("/workflows")
    assert listed.status_code == 200
    builtin = next(row for row in listed.json() if row["key"] == "new_web_api")
    assert builtin["builtin"] is True
    blocked = client.put(
        "/workflows/new_web_api",
        json={"name": "Nope", "definition": builtin["definition"]},
    )
    assert blocked.status_code == 409
    cloned = client.post(
        "/workflows/clone",
        json={"source_key": "new_web_api", "key": "web_custom", "name": "Web custom"},
    )
    assert cloned.status_code == 201, cloned.text
    definition = cloned.json()["definition"]
    definition["nodes"][0]["title"] = "Edited contract"
    saved = client.put("/workflows/web_custom", json={"name": "Web custom", "definition": definition})
    assert saved.status_code == 200, saved.text
    assert saved.json()["definition"]["nodes"][0]["title"] == "Edited contract"
    assert saved.json()["builtin"] is False


def test_vault_stores_secret_and_never_returns_value(client):
    try:
        saved = client.put("/vault/p8_test_secret", json={"value": "super-secret-value", "scope": "vault"})
        assert saved.status_code == 200, saved.text
        assert "value" not in saved.json()
        listed = client.get("/vault")
        row = next(item for item in listed.json() if item["name"] == "p8_test_secret")
        assert row["set"] is True
        assert "super-secret-value" not in listed.text
        assert get_secret("vault:p8_test_secret") == "super-secret-value"
        deleted = client.delete("/vault/p8_test_secret")
        assert deleted.status_code == 200
    finally:
        delete_secret("vault:p8_test_secret")


def test_member_cannot_change_vault_or_billing(client):
    client.post(
        "/team/members",
        json={
            "email": "member@example.com",
            "display_name": "Team Member",
            "password": "member-password",
            "role": "member",
        },
    )
    client.post("/auth/logout")
    client.post("/auth/login", json={"email": "member@example.com", "password": "member-password"})
    assert client.get("/billing").status_code == 200
    assert client.post("/billing/invoices", json={}).status_code == 403
    assert client.put("/vault/p8_test_secret", json={"value": "nope"}).status_code == 403
