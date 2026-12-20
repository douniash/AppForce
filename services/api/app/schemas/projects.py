from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ProjectCategory = Literal[
    "new_application",
    "maintenance",
    "enhancement",
    "migration",
    "assessment",
    "security_optimization",
]

ProjectAutonomy = Literal["manual", "semi_autonomous", "autonomous"]


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: ProjectCategory = "new_application"
    profiles: list[str] = Field(min_length=1)
    mobile_target: Literal["android"] | None = None
    budget_eur: float = Field(default=50.0, gt=0, le=10000)
    autonomy: ProjectAutonomy = "semi_autonomous"
    existing_repo: str | None = Field(default=None, max_length=300)


class RepositoryConnect(BaseModel):
    repo: str = Field(min_length=1, max_length=300)


class RepositoryOut(BaseModel):
    connected: bool
    origin: str | None = None
    github_owner: str | None = None
    github_repo: str | None = None
    remote_url: str | None = None
    develop_branch: str | None = None


class ProjectProfileOut(BaseModel):
    profile_key: str
    target: str | None = None


class ProjectOut(BaseModel):
    id: str
    name: str
    category: str
    status: str
    autonomy: str
    budget_eur: float
    currency: str
    profiles: list[ProjectProfileOut]
    progress_percent: float = 0.0
    running_agents: int = 0
    agent_count: int = 0
    latest_run_status: str | None = None
    active_task_title: str | None = None
    open_approvals: int = 0
    pending_involvement: int = 0
    cost_month_eur: float = 0.0
    cost_actual_eur: float = 0.0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class BudgetPatch(BaseModel):
    budget_eur: float = Field(gt=0, le=10000)


class ProjectDeleteOut(BaseModel):
    id: str
    deleted: bool
    github_repo_deleted: bool
    containers_stopped: int = 0
    detail: str | None = None