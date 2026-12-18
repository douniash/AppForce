from datetime import datetime

from pydantic import BaseModel


class UsageRecordOut(BaseModel):
    id: str
    model: str
    agent_key: str | None
    input_tokens: int
    output_tokens: int
    cost_eur: float
    created_at: datetime

    model_config = {"from_attributes": True}


class ProjectCostOut(BaseModel):
    project_id: str
    budget_eur: float
    actual_eur: float
    actual_month_eur: float
    remaining_eur: float
    percent_of_budget: float
    estimated_usd_month: float
    recent: list[UsageRecordOut]