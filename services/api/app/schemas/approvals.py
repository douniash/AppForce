from datetime import datetime

from pydantic import BaseModel, Field


class ApprovalOut(BaseModel):
    id: str
    project_id: str
    requirement_version_id: str | None
    type: str
    status: str
    notes: str | None
    created_at: datetime
    decided_at: datetime | None = None
    project_name: str | None = None
    plan_summary: str | None = None

    model_config = {"from_attributes": True}


class ApprovalDecision(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    notes: str | None = Field(default=None, max_length=8000)