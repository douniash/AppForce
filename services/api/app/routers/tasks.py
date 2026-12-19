from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.tables import Task
from app.schemas.common import error_dict
from app.services.factory import (
    add_task_instruction,
    cancel_task,
    restart_from_checkpoint,
    set_task_priority,
)
from app.services.timeline import task_timeline


class InstructionIn(BaseModel):
    instruction: str = Field(min_length=1, max_length=4000)


class RestartIn(BaseModel):
    reset_retries: bool = False


class PriorityIn(BaseModel):
    priority: int = Field(ge=0, le=100)

router = APIRouter(tags=["tasks"])


@router.get("/tasks/{task_id}")
def get_task_timeline(task_id: str, db: Session = Depends(get_db)) -> dict:
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Task not found"))
    return task_timeline(db, task)


def _task_action(db: Session, task_id: str, action) -> dict:
    try:
        task = action()
        db.commit()
    except ValueError as exc:
        code = str(exc)
        status = 404 if code == "not_found" else 409
        raise HTTPException(status_code=status, detail=error_dict(code, code.replace("_", " "))) from exc
    db.refresh(task)
    return task_timeline(db, task)


@router.post("/tasks/{task_id}/instructions")
def post_task_instruction(task_id: str, body: InstructionIn, db: Session = Depends(get_db)) -> dict:
    return _task_action(db, task_id, lambda: add_task_instruction(db, task_id, body.instruction))


@router.post("/tasks/{task_id}/cancel")
def post_task_cancel(task_id: str, db: Session = Depends(get_db)) -> dict:
    return _task_action(db, task_id, lambda: cancel_task(db, task_id))


@router.post("/tasks/{task_id}/restart-checkpoint")
def post_task_restart(task_id: str, body: RestartIn, db: Session = Depends(get_db)) -> dict:
    return _task_action(
        db, task_id, lambda: restart_from_checkpoint(db, task_id, reset_retries=body.reset_retries)
    )


@router.post("/tasks/{task_id}/priority")
def post_task_priority(task_id: str, body: PriorityIn, db: Session = Depends(get_db)) -> dict:
    return _task_action(db, task_id, lambda: set_task_priority(db, task_id, body.priority))
