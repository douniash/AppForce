from datetime import datetime

from pydantic import BaseModel, Field


class ApiTokenCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class ApiTokenOut(BaseModel):
    id: str
    name: str
    token_prefix: str
    created_at: datetime
    last_used_at: datetime | None = None


class ApiTokenCreatedOut(ApiTokenOut):
    token: str


class PublicMeOut(BaseModel):
    email: str
    display_name: str
    role: str | None = None
