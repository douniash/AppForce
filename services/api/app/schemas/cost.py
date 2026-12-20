from datetime import datetime

from pydantic import BaseModel


class UsageRecordOut(BaseModel):
    id: str
    model: str
    agent_key: str | None
    task_id: str | None = None
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_eur: float
    created_at: datetime

    model_config = {"from_attributes": True}


class CostAgentRow(BaseModel):
    agent_key: str
    cost_eur: float
    calls: int


class CostModelRow(BaseModel):
    model: str
    cost_eur: float
    calls: int


class ProjectCostOut(BaseModel):
    project_id: str
    budget_eur: float
    reserved_eur: float = 0.0
    actual_eur: float
    actual_month_eur: float
    remaining_eur: float
    percent_of_budget: float
    limit_state: str = "ok"
    estimated_usd_month: float
    estimate_ai_eur: float = 0.0
    actual_ai_eur: float = 0.0
    infrastructure_eur: float = 0.0
    storage_eur: float = 0.0
    external_api_eur: float = 0.0
    by_agent: list[CostAgentRow] = []
    by_model: list[CostModelRow] = []
    recent: list[UsageRecordOut]