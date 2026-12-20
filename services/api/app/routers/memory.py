from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.tables import MemoryItem, Project
from app.schemas.common import error_dict
from app.schemas.memory import MemoryCreate, MemoryItemOut
from app.services.memory import remember, select_memory

router = APIRouter(tags=["memory"])


@router.get("/memory", response_model=list[MemoryItemOut])
def list_memory(
    project_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[MemoryItemOut]:
    if project_id:
        if not db.get(Project, project_id):
            raise HTTPException(status_code=404, detail=error_dict("not_found", "Project not found"))
        rows = select_memory(db, project_id=project_id, limit=50)
        return [MemoryItemOut.model_validate(row) for row in rows]
    rows = db.scalars(select(MemoryItem).order_by(MemoryItem.created_at.desc()).limit(100)).all()
    return [MemoryItemOut.model_validate(row) for row in rows]


@router.post("/memory", response_model=MemoryItemOut, status_code=201)
def create_memory(body: MemoryCreate, db: Session = Depends(get_db)) -> MemoryItemOut:
    if body.scope == "project":
        if not body.scope_id or not db.get(Project, body.scope_id):
            raise HTTPException(status_code=404, detail=error_dict("not_found", "Project not found"))
    item = remember(db, scope=body.scope, scope_id=body.scope_id, kind=body.kind, body=body.body)
    db.commit()
    db.refresh(item)
    return MemoryItemOut.model_validate(item)
