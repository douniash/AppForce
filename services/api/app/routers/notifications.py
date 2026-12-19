from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.tables import Notification
from app.schemas.common import error_dict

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
