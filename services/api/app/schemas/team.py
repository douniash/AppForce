from pydantic import BaseModel, Field


class TeamMemberCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    display_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=10, max_length=200)
    role: str = Field(min_length=4, max_length=16)


class TeamMemberPatch(BaseModel):
    role: str = Field(min_length=4, max_length=16)


class TeamMemberOut(BaseModel):
    id: str
    user_id: str
    email: str
    display_name: str
    role: str


class TeamOut(BaseModel):
    id: str
    name: str
    role: str
    members: list[TeamMemberOut]
