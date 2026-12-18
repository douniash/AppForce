from datetime import datetime

from pydantic import BaseModel, Field


class RequirementMessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=16000)


class RequirementMessageOut(BaseModel):
    id: str
    role: str
    content: str
    created_at: datetime

    model_config = {"from_attributes": True}


class RequirementItemOut(BaseModel):
    id: str
    type: str
    title: str
    body: str
    severity: str
    sort_order: int

    model_config = {"from_attributes": True}


class RequirementVersionOut(BaseModel):
    id: str
    project_id: str
    number: int
    status: str
    plan_summary: str | None
    approved_at: datetime | None
    items: list[RequirementItemOut]
    messages: list[RequirementMessageOut]
    can_submit: bool
    critical_open_count: int
    cost_estimate_eur: float | None = None


class RequirementSessionOut(BaseModel):
    project_id: str
    project_status: str
    version: RequirementVersionOut