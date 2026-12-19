from datetime import datetime

from pydantic import BaseModel


class TaskOut(BaseModel):
    id: str
    key: str
    title: str
    agent_key: str
    status: str
    ownership_globs: list[str]
    sort_order: int
    last_error: str | None
    reserved_eur: float = 0.0
    actual_eur: float = 0.0
    started_at: datetime | None
    finished_at: datetime | None

    model_config = {"from_attributes": True}


class RunOut(BaseModel):
    id: str
    project_id: str
    template_key: str
    requirement_version_id: str | None
    status: str
    progress_percent: float
    tasks: list[TaskOut]
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    docker_available: bool
    open_gate: str | None = None
    pull_request_url: str | None = None
    cost_actual_eur: float = 0.0
    cost_reserved_eur: float = 0.0
    budget_eur: float = 0.0
    limit_state: str = "ok"

    model_config = {"from_attributes": True}


class DockerStatusOut(BaseModel):
    available: bool
    message: str