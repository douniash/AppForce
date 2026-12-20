from pydantic import BaseModel, Field


class AgentOut(BaseModel):
    key: str
    role: str
    model_class: str
    allowed_profiles: list[str]
    allowed_tools: list[str]
    max_cost_eur_per_task: float
    max_runtime_minutes: int
    max_retries: int
    write_paths_policy: str
    status: str
    prompt_version: int | None = None

    model_config = {"from_attributes": True}


class AgentScoreOut(BaseModel):
    agent_key: str
    tasks: int
    success_rate: float
    first_pass_rate: float
    avg_cost_eur: float


class AgentPatch(BaseModel):
    max_cost_eur_per_task: float | None = Field(default=None, gt=0, le=100)
    max_runtime_minutes: int | None = Field(default=None, gt=0, le=240)
    max_retries: int | None = Field(default=None, ge=0, le=10)
    status: str | None = None