from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.tables import Task
from app.schemas.common import error_dict
from app.services.timeline import task_timeline

router = APIRouter(tags=["tasks"])


@router.get("/tasks/{task_id}")
def get_task_timeline(task_id: str, db: Session = Depends(get_db)) -> dict:
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Task not found"))
    return task_timeline(db, task)
