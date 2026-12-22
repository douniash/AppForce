import json

from app.db import SessionLocal
from app.models.tables import Notification, User


def test_notification_agent_records_process_and_questions(client, monkeypatch):
    db = SessionLocal()
    try:
        user = db.query(User).first()
        row = Notification(user_id=user.id, type="task_failed", title="Task failed", body="Sandbox exited")
        db.add(row)
        db.commit()
        notification_id = row.id
    finally:
        db.close()

    async def fake_complete(**kwargs):
        assert "Sandbox exited" in kwargs["messages"][0]["content"]
        return json.dumps(
            {
                "steps": [
                    {
                        "title": "Checked the failed task",
                        "detail": "The sandbox exited because Docker was down.",
                        "status": "done",
                    }
                ],
                "questions": ["Is Docker Desktop running now?"],
                "reply": "The sandbox failed because Docker was down.",
                "resolution": None,
                "files": [],
            }
        )

    monkeypatch.setattr("app.services.notification_agent.gateway.complete_anthropic", fake_complete)
    empty = client.get(f"/notifications/{notification_id}/messages")
    assert empty.status_code == 200
    assert empty.json()["messages"] == []
    assert empty.json()["steps"] == []
    sent = client.post(f"/notifications/{notification_id}/messages", json={"content": "Why did this fail?"})
    assert sent.status_code == 200, sent.text
    body = sent.json()
    assert body["messages"][0]["role"] == "user"
    assert body["messages"][1]["role"] == "agent"
    assert "Docker was down" in body["messages"][1]["content"]
    assert body["status"] == "waiting"
    assert any(step["title"] == "Read the notification" for step in body["steps"])
    assert any(step["title"] == "Checked the failed task" for step in body["steps"])
    assert body["questions"][0]["text"] == "Is Docker Desktop running now?"
    assert body["questions"][0]["answer"] is None
    agents = client.get("/agents")
    assert any(row["key"] == "notification_agent" for row in agents.json())


def test_truncated_agent_json_is_shown_as_readable_text(client, monkeypatch):
    db = SessionLocal()
    try:
        user = db.query(User).first()
        row = Notification(user_id=user.id, type="task_failed", title="Task blocked", body="worktree locked")
        db.add(row)
        db.commit()
        notification_id = row.id
    finally:
        db.close()

    truncated = (
        '{"steps":[{"title":"Read the error","detail":"The branch is already checked out.","status":"done"}],'
        '"questions":["Which file creates the worktree?"],'
        '"reply":"Cause: the ticket branch is still checked out in the earlier worktree.'
    )

    async def fake_complete(**kwargs):
        return truncated

    monkeypatch.setattr("app.services.notification_agent.gateway.complete_anthropic", fake_complete)
    sent = client.post(f"/notifications/{notification_id}/messages", json={"content": "Why is this blocked?"})
    assert sent.status_code == 200, sent.text
    body = sent.json()
    agent = body["messages"][1]["content"]
    assert not agent.startswith("{")
    assert "ticket branch is still checked out" in agent
    assert any(step["title"] == "Read the error" for step in body["steps"])
    assert body["questions"][0]["text"] == "Which file creates the worktree?"
    assert body["resolution"] is None or not str(body["resolution"]).startswith("{")
