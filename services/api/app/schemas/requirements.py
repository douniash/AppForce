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


class InteractionOut(BaseModel):
    id: str
    key: str
    label: str
    input_type: str
    options: list[str]
    required: bool
    answer: str | list[str] | None = None
    pending: bool


class RequirementItemOut(BaseModel):
    id: str
    type: str
    title: str
    body: str
    severity: str
    sort_order: int

    model_config = {"from_attributes": True}


class InvolvementProgressOut(BaseModel):
    pending_count: int
    completed_count: int
    total_prompts: int
    percent_complete: float
    percent_remaining: float
    rounds_submitted: int
    current_step: int
    current_focus: str | None
    pending_labels: list[str]
    requirements_captured: int


class StructuredResponseIn(BaseModel):
    answers: dict[str, str | list[str]] = Field(default_factory=dict)
    feedback: str | None = Field(default=None, max_length=16000)


class RequirementVersionOut(BaseModel):
    id: str
    project_id: str
    number: int
    status: str
    plan_summary: str | None
    approved_at: datetime | None
    items: list[RequirementItemOut]
    messages: list[RequirementMessageOut]
    pending_interactions: list[InteractionOut]
    involvement_progress: InvolvementProgressOut
    can_submit: bool
    critical_open_count: int
    cost_estimate_eur: float | None = None


class RequirementSessionOut(BaseModel):
    project_id: str
    project_status: str
    version: RequirementVersionOut