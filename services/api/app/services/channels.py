"""Deliver in-app notifications to configured external webhook channels."""

from __future__ import annotations

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import NotificationChannel

CHANNEL_KINDS = {"webhook", "slack", "teams", "telegram"}


def deliver_notification(
    db: Session,
    *,
    title: str,
    body: str,
    type: str,
    project_id: str | None,
    channel_id: str | None = None,
) -> None:
    query = select(NotificationChannel).where(NotificationChannel.enabled.is_(True))
    if channel_id:
        query = query.where(NotificationChannel.id == channel_id)
    channels = db.scalars(query).all()
    for channel in channels:
        try:
            response = httpx.post(channel.target_url, json=_payload(channel.kind, title, body, type, project_id), timeout=5.0)
            channel.last_status = "delivered" if response.is_success else "failed"
            channel.last_error = None if response.is_success else f"HTTP {response.status_code}"
        except Exception as exc:  # delivery must not roll back the in-app notice
            channel.last_status = "failed"
            channel.last_error = str(exc)[:300]
    db.flush()


def _payload(kind: str, title: str, body: str, type: str, project_id: str | None) -> dict:
    text = f"{title}\n{body}"
    if kind == "slack":
        return {"text": text}
    if kind == "teams":
        return {"text": text}
    if kind == "telegram":
        return {"text": text}
    return {"title": title, "body": body, "type": type, "project_id": project_id}
