from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.inbox import InboxOut, InboxProjectRow
from app.services.inbox import build_inbox

router = APIRouter(tags=["inbox"])


@router.get("/platform/inbox", response_model=InboxOut)
def platform_inbox(db: Session = Depends(get_db)) -> InboxOut:
    data = build_inbox(db)
    return InboxOut(
        pending_answers_total=data["pending_answers_total"],
        open_approvals_total=data["open_approvals_total"],
        projects=[InboxProjectRow(**row) for row in data["projects"]],
    )