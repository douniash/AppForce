from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.tables import MaintenanceTicket, Project
from app.schemas.common import error_dict
from app.services.maintenance import (
    MaintenanceError,
    apply_ticket_now,
    choose_storage,
    complete_ticket,
    confirm_profiles,
    connect_github_maintenance,
    convert_to_maintenance,
    create_ticket,
    decide_ticket,
    list_maintenance,
    maintenance_preview_status,
    plan_ticket,
    project_archive,
    project_commits,
    project_detail,
    project_file,
    project_source,
    scan_project,
    start_maintenance_preview,
    stop_maintenance_preview,
    sync_project_branches,
    ticket_source,
    upload_zip,
)
from app.services.ticket_agent import converse, list_messages

router = APIRouter(tags=["maintenance"])


class GithubIntakeIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    repo: str = Field(min_length=1, max_length=300)


class StorageIn(BaseModel):
    destination: str = Field(min_length=4, max_length=16)


class ProfilesIn(BaseModel):
    profiles: list[str] = Field(min_length=1)


class TicketIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=8000)
    kind: str = Field(default="update", max_length=16)


class DecideIn(BaseModel):
    decision: str = Field(min_length=8, max_length=16)


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class PreviewIn(BaseModel):
    branch: str | None = Field(default=None, max_length=128)


def _raise(exc: MaintenanceError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=error_dict(exc.code, exc.message)) from exc


def _project(db: Session, project_id: str) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Project not found"))
    return project


def _ticket(db: Session, ticket_id: str) -> MaintenanceTicket:
    ticket = db.get(MaintenanceTicket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Ticket not found"))
    return ticket


@router.get("/maintenance")
def get_maintenance(db: Session = Depends(get_db)) -> dict:
    return list_maintenance(db)


@router.post("/maintenance/github", status_code=201)
def intake_github(body: GithubIntakeIn, request: Request, db: Session = Depends(get_db)) -> dict:
    try:
        project = connect_github_maintenance(db, name=body.name, owner_id=request.state.user.id, repo=body.repo)
    except MaintenanceError as exc:
        _raise(exc)
    return project_detail(db, project)


@router.post("/maintenance/upload", status_code=201)
async def intake_upload(request: Request, name: str = Query(min_length=1, max_length=200), db: Session = Depends(get_db)) -> dict:
    payload = await request.body()
    try:
        project = upload_zip(db, name=name, owner_id=request.state.user.id, payload=payload)
    except MaintenanceError as exc:
        _raise(exc)
    return project_detail(db, project)


@router.get("/maintenance/{project_id}")
def get_maintenance_project(project_id: str, db: Session = Depends(get_db)) -> dict:
    return project_detail(db, _project(db, project_id))


@router.get("/maintenance/{project_id}/source")
def get_project_source(project_id: str, branch: str | None = None, db: Session = Depends(get_db)) -> dict:
    _project(db, project_id)
    try:
        return project_source(project_id, branch)
    except MaintenanceError as exc:
        _raise(exc)


@router.get("/maintenance/{project_id}/source/file")
def get_project_file(
    project_id: str,
    path: str = Query(min_length=1, max_length=400),
    branch: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    _project(db, project_id)
    try:
        return project_file(project_id, path, branch)
    except MaintenanceError as exc:
        _raise(exc)


@router.get("/maintenance/{project_id}/source/download")
def download_project_source(project_id: str, branch: str | None = None, db: Session = Depends(get_db)) -> Response:
    _project(db, project_id)
    try:
        filename, payload = project_archive(project_id, branch)
    except MaintenanceError as exc:
        _raise(exc)
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/maintenance/{project_id}/commits")
def get_project_commits(project_id: str, db: Session = Depends(get_db)) -> dict:
    _project(db, project_id)
    try:
        return project_commits(project_id)
    except MaintenanceError as exc:
        _raise(exc)


@router.post("/maintenance/{project_id}/repository/sync")
def sync_repository(project_id: str, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    try:
        return sync_project_branches(db, project)
    except MaintenanceError as exc:
        _raise(exc)


@router.get("/maintenance/{project_id}/preview")
def get_maintenance_preview(project_id: str, db: Session = Depends(get_db)) -> dict:
    _project(db, project_id)
    return maintenance_preview_status(project_id)


@router.post("/maintenance/{project_id}/preview")
def start_project_preview(project_id: str, body: PreviewIn | None = None, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    try:
        return start_maintenance_preview(db, project, None if body is None else body.branch)
    except MaintenanceError as exc:
        _raise(exc)


@router.delete("/maintenance/{project_id}/preview")
def stop_project_preview(project_id: str, db: Session = Depends(get_db)) -> dict:
    _project(db, project_id)
    return stop_maintenance_preview(project_id)


@router.post("/projects/{project_id}/storage")
def set_storage(project_id: str, body: StorageIn, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    try:
        choose_storage(db, project, body.destination)
    except MaintenanceError as exc:
        _raise(exc)
    return project_detail(db, project)


@router.post("/projects/{project_id}/maintenance")
def switch_maintenance(project_id: str, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    try:
        convert_to_maintenance(db, project)
    except MaintenanceError as exc:
        _raise(exc)
    return project_detail(db, project)


@router.post("/projects/{project_id}/profiles/confirm")
def confirm_project_profiles(project_id: str, body: ProfilesIn, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    try:
        confirm_profiles(db, project, body.profiles)
    except MaintenanceError as exc:
        _raise(exc)
    return project_detail(db, project)


@router.post("/projects/{project_id}/stack-scan")
def rescan_stack(project_id: str, db: Session = Depends(get_db)) -> dict:
    project = _project(db, project_id)
    scan_project(db, project)
    db.commit()
    return project_detail(db, project)


@router.post("/projects/{project_id}/tickets", status_code=201)
def open_ticket(project_id: str, body: TicketIn, db: Session = Depends(get_db)) -> dict:
    try:
        ticket = create_ticket(db, _project(db, project_id), title=body.title, body=body.body, kind=body.kind)
    except MaintenanceError as exc:
        _raise(exc)
    return {"id": ticket.id, "status": ticket.status, "title": ticket.title}


@router.post("/tickets/{ticket_id}/plan")
def make_plan(ticket_id: str, db: Session = Depends(get_db)) -> dict:
    try:
        ticket = plan_ticket(db, _ticket(db, ticket_id))
    except MaintenanceError as exc:
        _raise(exc)
    return {"id": ticket.id, "status": ticket.status, "plan_summary": ticket.plan_summary}


@router.post("/tickets/{ticket_id}/decide")
def decide(ticket_id: str, body: DecideIn, db: Session = Depends(get_db)) -> dict:
    try:
        ticket = decide_ticket(db, _ticket(db, ticket_id), body.decision)
    except MaintenanceError as exc:
        _raise(exc)
    return {"id": ticket.id, "status": ticket.status, "branch": ticket.branch, "run_id": ticket.run_id}


@router.get("/tickets/{ticket_id}/source")
def source(ticket_id: str, db: Session = Depends(get_db)) -> dict:
    try:
        return ticket_source(db, _ticket(db, ticket_id))
    except MaintenanceError as exc:
        _raise(exc)


@router.post("/tickets/{ticket_id}/complete")
def complete(ticket_id: str, db: Session = Depends(get_db)) -> dict:
    try:
        ticket = complete_ticket(db, _ticket(db, ticket_id))
    except MaintenanceError as exc:
        _raise(exc)
    return {"id": ticket.id, "status": ticket.status}


@router.get("/tickets/{ticket_id}/messages")
def ticket_messages(ticket_id: str, db: Session = Depends(get_db)) -> dict:
    _ticket(db, ticket_id)
    return {"messages": list_messages(db, ticket_id)}


@router.post("/tickets/{ticket_id}/messages")
def ticket_converse(ticket_id: str, body: MessageIn, db: Session = Depends(get_db)) -> dict:
    try:
        return converse(db, _ticket(db, ticket_id), body.content)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=error_dict("invalid_message", str(exc))) from exc
    except Exception as exc:
        from app.services.gateway import GatewayError

        if isinstance(exc, GatewayError):
            raise HTTPException(status_code=503, detail=error_dict(exc.code, exc.message)) from exc
        raise


@router.post("/tickets/{ticket_id}/apply")
def ticket_apply(ticket_id: str, db: Session = Depends(get_db)) -> dict:
    try:
        ticket = apply_ticket_now(db, _ticket(db, ticket_id))
    except MaintenanceError as exc:
        _raise(exc)
    return {"id": ticket.id, "status": ticket.status, "run_id": ticket.run_id}
