from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.tables import Notification
from app.schemas.common import error_dict
from app.services.gateway import GatewayError
from app.services.notification_agent import NotificationAgentError, converse, investigation_state

router = APIRouter(tags=["notifications"])


class NotificationOut(BaseModel):
    id: str
    project_id: str | None
    type: str
    title: str
    body: str
    read_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(db: Session = Depends(get_db)) -> list[NotificationOut]:
    rows = db.scalars(select(Notification).order_by(Notification.created_at.desc()).limit(100)).all()
    return [NotificationOut.model_validate(row) for row in rows]


@router.get("/notifications/summary")
def notification_summary(db: Session = Depends(get_db)) -> dict:
    today = datetime.now(timezone.utc).date()
    rows = db.scalars(select(Notification).order_by(Notification.created_at.desc()).limit(200)).all()
    todays = [row for row in rows if row.created_at.astimezone(timezone.utc).date() == today]
    by_type: dict[str, int] = {}
    for row in todays:
        by_type[row.type] = by_type.get(row.type, 0) + 1
    return {
        "date": today.isoformat(),
        "count": len(todays),
        "unread": sum(1 for row in todays if row.read_at is None),
        "by_type": by_type,
    }


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(notification_id: str, db: Session = Depends(get_db)) -> NotificationOut:
    row = db.get(Notification, notification_id)
    if not row:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Notification not found"))
    if row.read_at is None:
        row.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(row)
    return NotificationOut.model_validate(row)


class MessageIn(BaseModel):
    content: str = ""


@router.get("/notifications/{notification_id}/messages")
def notification_messages(notification_id: str, db: Session = Depends(get_db)) -> dict:
    row = db.get(Notification, notification_id)
    if not row:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Notification not found"))
    return investigation_state(db, notification_id)


@router.post("/notifications/{notification_id}/messages")
def notification_converse(notification_id: str, body: MessageIn, db: Session = Depends(get_db)) -> dict:
    row = db.get(Notification, notification_id)
    if not row:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Notification not found"))
    try:
        return converse(db, row, body.content)
    except NotificationAgentError as exc:
        raise HTTPException(status_code=503, detail=error_dict(exc.code, exc.message)) from exc
    except GatewayError as exc:
        raise HTTPException(status_code=503, detail=error_dict(exc.code, exc.message)) from exc
