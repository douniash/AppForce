from datetime import datetime

from pydantic import BaseModel, Field


class MemoryItemOut(BaseModel):
    id: str
    scope: str
    scope_id: str | None
    kind: str
    body: str
    created_at: datetime

    model_config = {"from_attributes": True}


class MemoryCreate(BaseModel):
    scope: str = Field(pattern="^(global|project|agent|task)$")
    scope_id: str | None = None
    kind: str = Field(min_length=1, max_length=32)
    body: str = Field(min_length=1, max_length=4000)


class PreviewOut(BaseModel):
    project_id: str
    url: str | None
    port: int
    status: str
    reachable: bool = False


class CiReport(BaseModel):
    status: str = Field(pattern="^(success|failure|pending|unavailable)$")
    detail: str = ""


class ScanOut(BaseModel):
    critical: int
    findings: list[dict]
    status: str = "completed"
    notes: list[str] = []
    detail: str | None = None
