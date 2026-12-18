from pydantic import BaseModel


class InboxProjectRow(BaseModel):
    project_id: str
    name: str
    status: str
    pending_answers: int
    open_approvals: int


class InboxOut(BaseModel):
    pending_answers_total: int
    open_approvals_total: int
    projects: list[InboxProjectRow]