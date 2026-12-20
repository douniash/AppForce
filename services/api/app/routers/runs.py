from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.models.tables import WorkflowRun
from app.schemas.common import error_dict
from app.schemas.runs import DockerStatusOut, RunOut
from app.services.docker_status import docker_available
from app.services.factory import (
    cancel_run,
    pause_run,
    resume_run,
    retry_blocked_sandbox_tasks,
    run_to_dict,
    start_run,
)
from app.services.github_publish import PublishError, publish_run_pull_request

router = APIRouter(tags=["factory"])


def _run_out(db: Session, run: WorkflowRun) -> RunOut:
    return RunOut(**run_to_dict(db, run))


@router.get("/platform/docker-status", response_model=DockerStatusOut)
def get_docker_status() -> DockerStatusOut:
    ok, message = docker_available()
    return DockerStatusOut(available=ok, message=message)


@router.get("/projects/{project_id}/runs", response_model=list[RunOut])
def list_project_runs(project_id: str, db: Session = Depends(get_db)) -> list[RunOut]:
    runs = db.scalars(
        select(WorkflowRun)
        .options(selectinload(WorkflowRun.tasks))
        .where(WorkflowRun.project_id == project_id)
        .order_by(WorkflowRun.created_at.desc())
    ).all()
    return [_run_out(db, run) for run in runs]


@router.post("/projects/{project_id}/runs", response_model=RunOut, status_code=201)
def create_project_run(project_id: str, db: Session = Depends(get_db)) -> RunOut:
    try:
        run = start_run(db, project_id)
        db.commit()
    except ValueError as exc:
        code = str(exc)
        messages = {
            "not_found": "Project not found",
            "project_not_planned": "Project must be in planned status to start a factory run",
            "run_already_active": "A factory run is already active for this project",
            "template_not_found": "Workflow template not found",
            "no_approved_requirements": "Approve a requirements plan before starting the factory",
            "missing_profiles": "Project is missing stack profiles required by the template",
            "missing_api_contract": "Mobile runs need a passed API contract or the rest-fastapi profile",
            "missing_repository": "Connect an existing GitHub repository before starting this workflow",
            "empty_template": "Workflow template has no tasks",
            "platform_month_limit": "Platform AI cost this month reached the EUR 100 cap. New runs stay closed.",
        }
        status = 404 if code == "not_found" else 409 if code == "run_already_active" else 422
        raise HTTPException(
            status_code=status,
            detail=error_dict(code, messages.get(code, code)),
        ) from exc
    run = db.scalar(
        select(WorkflowRun)
        .options(selectinload(WorkflowRun.tasks))
        .where(WorkflowRun.id == run.id)
    )
    assert run
    return _run_out(db, run)


def _control_run(db: Session, run_id: str, action) -> RunOut:
    try:
        action(db, run_id)
        db.commit()
    except ValueError as exc:
        code = str(exc)
        if code == "not_found":
            raise HTTPException(status_code=404, detail=error_dict("not_found", "Run not found")) from exc
        raise HTTPException(status_code=409, detail=error_dict(code, code.replace("_", " "))) from exc
    run = db.scalar(
        select(WorkflowRun)
        .options(selectinload(WorkflowRun.tasks))
        .where(WorkflowRun.id == run_id)
    )
    assert run
    return _run_out(db, run)


@router.post("/runs/{run_id}/pause", response_model=RunOut)
def pause_factory_run(run_id: str, db: Session = Depends(get_db)) -> RunOut:
    return _control_run(db, run_id, pause_run)


@router.post("/runs/{run_id}/resume", response_model=RunOut)
def resume_factory_run(run_id: str, db: Session = Depends(get_db)) -> RunOut:
    return _control_run(db, run_id, resume_run)


@router.post("/runs/{run_id}/cancel", response_model=RunOut)
def cancel_factory_run(run_id: str, db: Session = Depends(get_db)) -> RunOut:
    return _control_run(db, run_id, cancel_run)


@router.post("/runs/{run_id}/retry-blocked", response_model=RunOut)
def retry_blocked(run_id: str, db: Session = Depends(get_db)) -> RunOut:
    try:
        retry_blocked_sandbox_tasks(db, run_id)
        db.commit()
    except ValueError as exc:
        code = str(exc)
        if code == "not_found":
            raise HTTPException(status_code=404, detail=error_dict("not_found", "Run not found")) from exc
        raise HTTPException(status_code=409, detail=error_dict("sandbox_unavailable", code)) from exc
    run = db.scalar(
        select(WorkflowRun)
        .options(selectinload(WorkflowRun.tasks))
        .where(WorkflowRun.id == run_id)
    )
    assert run
    return _run_out(db, run)


@router.post("/runs/{run_id}/pull-request", response_model=RunOut)
def open_run_pull_request(run_id: str, db: Session = Depends(get_db)) -> RunOut:
    run = db.scalar(
        select(WorkflowRun)
        .options(selectinload(WorkflowRun.tasks))
        .where(WorkflowRun.id == run_id)
    )
    if not run:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Run not found"))
    if run.status != "succeeded":
        raise HTTPException(
            status_code=409,
            detail=error_dict("run_not_succeeded", "Open the pull request after the factory run succeeds"),
        )
    try:
        publish_run_pull_request(db, run)
        db.commit()
    except PublishError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=error_dict("github_unavailable", str(exc))) from exc
    run = db.scalar(
        select(WorkflowRun)
        .options(selectinload(WorkflowRun.tasks))
        .where(WorkflowRun.id == run_id)
    )
    assert run
    return _run_out(db, run)


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: str, db: Session = Depends(get_db)) -> RunOut:
    run = db.scalar(
        select(WorkflowRun)
        .options(selectinload(WorkflowRun.tasks))
        .where(WorkflowRun.id == run_id)
    )
    if not run:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Run not found"))
    return _run_out(db, run)