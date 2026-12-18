from datetime import datetime

from pydantic import BaseModel


class EventOut(BaseModel):
    id: str
    at: datetime
    level: str
    category: str
    title: str
    detail: str | None = None
    project_id: str | None = None
    project_name: str | None = None
    agent_key: str | None = None
    task_id: str | None = None
    task_key: str | None = None
    run_id: str | None = None
    can_rerun: bool = False


class StuckOut(BaseModel):
    id: str
    kind: str
    title: str
    detail: str | None = None
    project_id: str | None = None
    project_name: str | None = None
    task_id: str | None = None
    run_id: str | None = None
    can_rerun: bool = False


class RunBoardTask(BaseModel):
    id: str
    key: str
    title: str
    agent_key: str
    status: str
    last_error: str | None = None
    can_rerun: bool = False


class RunBoard(BaseModel):
    run_id: str
    project_id: str
    project_name: str
    status: str
    template_key: str
    tasks: list[RunBoardTask]


class EventsOut(BaseModel):
    generated_at: datetime
    counts: dict[str, int]
    page: int
    page_size: int
    total: int
    runs: list[RunBoard]
    stuck: list[StuckOut]
    events: list[EventOut]


class RerunOut(BaseModel):
    task_id: str
    task_key: str
    status: str
    run_id: str
    run_status: str
