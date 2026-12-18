import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.models.tables import Approval, Artifact, AuditEvent, Project, RequirementItem, RequirementMessage, RequirementVersion
from app.schemas.common import error_dict
from app.schemas.requirements import (
    RequirementMessageIn,
    RequirementSessionOut,
    RequirementVersionOut,
    StructuredResponseIn,
)
from app.services import analyst
from app.services import gateway
from app.services.interactions import (
    apply_answers,
    format_user_turn,
    new_interaction_body,
    waive_all_pending,
)
from app.services.cost import record_usage
from app.services.requirements_helpers import (
    critical_open_count,
    load_version,
    next_sort_order,
    persist_plan_markdown,
    refresh_plan_if_stale,
    resolve_studio_version,
    version_to_dict,
)

router = APIRouter(tags=["requirements"])

_STREAM_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, default=str)}\n\n"


def _version_out(db: Session, version: RequirementVersion) -> RequirementVersionOut:
    return RequirementVersionOut(**version_to_dict(db, version))


def _persist_analyst_items(db: Session, version_id: str, parsed: dict) -> None:
    order = next_sort_order(db, version_id)
    for interaction in parsed.get("interactions", []):
        if not isinstance(interaction, dict):
            continue
        label = str(interaction.get("label") or "Question")[:300]
        db.add(
            RequirementItem(
                version_id=version_id,
                type="interaction",
                title=label,
                body=new_interaction_body(interaction),
                severity="critical" if interaction.get("required", True) else "info",
                sort_order=order,
            )
        )
        order += 1
    for item in parsed.get("items", []):
        if not isinstance(item, dict):
            continue
        db.add(
            RequirementItem(
                version_id=version_id,
                type=str(item.get("type", "goal"))[:64],
                title=str(item.get("title", "Untitled"))[:300],
                body=str(item.get("body", "")),
                severity=str(item.get("severity", "info"))[:16],
                sort_order=order,
            )
        )
        order += 1


def _finalize_analyst_turn(
    db: Session, version: RequirementVersion, parsed: dict
) -> RequirementVersionOut:
    db.add(
        RequirementMessage(
            version_id=version.id,
            role="assistant",
            content=str(parsed.get("message", "")),
        )
    )
    _persist_analyst_items(db, version.id, parsed)
    db.commit()
    refreshed = load_version(db, version.id)
    assert refreshed
    return _version_out(db, refreshed)


async def _run_analyst_and_save(
    db: Session, version: RequirementVersion, user_content: str
) -> RequirementVersionOut:
    db.add(
        RequirementMessage(
            version_id=version.id, role="user", content=user_content
        )
    )
    db.flush()

    try:
        parsed = await analyst.run_analyst_turn(db, version, user_content)
    except gateway.GatewayError as exc:
        db.rollback()
        raise HTTPException(
            status_code=exc.status_code or 503,
            detail=error_dict(exc.code, exc.message),
        ) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(
            status_code=502,
            detail=error_dict("analyst_parse_error", str(exc)),
        ) from exc

    return _finalize_analyst_turn(db, version, parsed)


def _stream_analyst_turn(db: Session, version: RequirementVersion, user_content: str):
    version_id = version.id
    project_id = version.project_id

    async def generate():
        yield _sse({"type": "status", "phase": "thinking"})
        db.add(
            RequirementMessage(
                version_id=version_id, role="user", content=user_content
            )
        )
        db.flush()
        buffer = ""
        usage_info: dict = {}
        try:
            async for chunk in analyst.stream_analyst_raw(db, version, usage_out=usage_info):
                buffer += chunk
                yield _sse({"type": "delta", "text": chunk})
        except gateway.GatewayError as exc:
            db.rollback()
            yield _sse({"type": "error", "code": exc.code, "message": exc.message})
            return
        try:
            parsed = analyst.parse_analyst_response(buffer)
        except ValueError as exc:
            db.rollback()
            yield _sse({"type": "error", "code": "analyst_parse_error", "message": str(exc)})
            return
        try:
            if usage_info.get("model"):
                record_usage(
                    db,
                    project_id=project_id,
                    model=str(usage_info["model"]),
                    input_tokens=int(usage_info.get("input_tokens", 0)),
                    output_tokens=int(usage_info.get("output_tokens", 0)),
                    agent_key="analyst",
                    cache_read_tokens=int(usage_info.get("cache_read_tokens", 0)),
                    cache_write_tokens=int(usage_info.get("cache_write_tokens", 0)),
                )
            out = _finalize_analyst_turn(db, version, parsed)
            project = db.get(Project, project_id)
            assert project
            yield _sse(
                {
                    "type": "complete",
                    "project_status": project.status,
                    "version": out.model_dump(mode="json"),
                }
            )
        except Exception as exc:  # pragma: no cover
            db.rollback()
            yield _sse({"type": "error", "code": "save_error", "message": str(exc)})

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers=_STREAM_HEADERS,
    )


@router.post("/projects/{project_id}/requirement-sessions", response_model=RequirementSessionOut)
async def start_session(project_id: str, db: Session = Depends(get_db)) -> RequirementSessionOut:
    project = db.scalar(
        select(Project).options(selectinload(Project.profiles)).where(Project.id == project_id)
    )
    if not project:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Project not found"))
    if project.status == "archived":
        raise HTTPException(status_code=409, detail=error_dict("archived", "Project is archived"))

    active_version = resolve_studio_version(db, project_id)
    if not active_version:
        number = db.scalar(
            select(func.max(RequirementVersion.number)).where(
                RequirementVersion.project_id == project_id
            )
        )
        active_version = RequirementVersion(
            project_id=project_id,
            number=(number or 0) + 1,
            status="open",
        )
        db.add(active_version)
        db.flush()
        db.add(
            RequirementMessage(
                version_id=active_version.id,
                role="assistant",
                content=(
                    "Hello. I am your Business Analyst. Describe what you want to build, "
                    "who will use it, and what success looks like. I will capture structured requirements in English."
                ),
            )
        )
        project.status = "requirements"
        db.add(
            AuditEvent(
                project_id=project_id,
                actor_type="user",
                actor_id="owner",
                action="requirements.session_started",
                entity_type="requirement_version",
                entity_id=active_version.id,
            )
        )

    if active_version.status == "awaiting_approval" and project.status != "awaiting_plan_approval":
        project.status = "awaiting_plan_approval"
    elif active_version.status == "approved" and project.status != "planned":
        project.status = "planned"
    elif active_version.status == "open" and project.status in ("draft", "awaiting_plan_approval"):
        project.status = "requirements"

    db.commit()
    version = load_version(db, active_version.id)
    assert version
    if refresh_plan_if_stale(db, version):
        db.commit()
    version = load_version(db, active_version.id)
    assert version
    return RequirementSessionOut(
        project_id=project_id,
        project_status=project.status,
        version=_version_out(db, version),
    )


@router.get("/requirement-versions/{version_id}", response_model=RequirementVersionOut)
def get_version(version_id: str, db: Session = Depends(get_db)) -> RequirementVersionOut:
    version = load_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Version not found"))
    return _version_out(db, version)


@router.post("/requirement-versions/{version_id}/messages", response_model=RequirementVersionOut)
async def post_message(
    version_id: str, body: RequirementMessageIn, db: Session = Depends(get_db)
) -> RequirementVersionOut:
    version = load_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Version not found"))
    if version.status != "open":
        raise HTTPException(
            status_code=409,
            detail=error_dict("version_locked", "Version is not open for edits"),
        )

    return await _run_analyst_and_save(db, version, body.content.strip())


@router.post("/requirement-versions/{version_id}/responses", response_model=RequirementVersionOut)
async def post_structured_responses(
    version_id: str, body: StructuredResponseIn, db: Session = Depends(get_db)
) -> RequirementVersionOut:
    version = load_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Version not found"))
    if version.status != "open":
        raise HTTPException(
            status_code=409,
            detail=error_dict("version_locked", "Version is not open for edits"),
        )

    answer_lines = apply_answers(db, version_id, body.answers)
    user_content = format_user_turn(answer_lines=answer_lines, feedback=body.feedback)
    if not user_content:
        raise HTTPException(
            status_code=422,
            detail=error_dict("empty_response", "Provide answers and/or feedback"),
        )
    return await _run_analyst_and_save(db, version, user_content)


@router.post("/requirement-versions/{version_id}/responses/stream")
async def post_structured_responses_stream(
    version_id: str, body: StructuredResponseIn, db: Session = Depends(get_db)
):
    version = load_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Version not found"))
    if version.status != "open":
        raise HTTPException(
            status_code=409,
            detail=error_dict("version_locked", "Version is not open for edits"),
        )

    answer_lines = apply_answers(db, version_id, body.answers)
    user_content = format_user_turn(answer_lines=answer_lines, feedback=body.feedback)
    if not user_content:
        raise HTTPException(
            status_code=422,
            detail=error_dict("empty_response", "Provide answers and/or feedback"),
        )
    return _stream_analyst_turn(db, version, user_content)


def _submit_plan_for_version(db: Session, version: RequirementVersion) -> RequirementVersionOut:
    version_id = version.id
    critical = critical_open_count(db, version_id)
    if critical > 0:
        raise HTTPException(
            status_code=422,
            detail=error_dict(
                "open_questions",
                f"{critical} critical open question(s) must be resolved before submit",
            ),
        )
    req_items = [i for i in version.items if i.type not in ("interaction",)]
    if not req_items:
        raise HTTPException(
            status_code=422,
            detail=error_dict("no_items", "Add requirements before submit"),
        )

    project = db.get(Project, version.project_id)
    assert project
    plan_md = persist_plan_markdown(db, version)
    version.status = "awaiting_approval"
    project.status = "awaiting_plan_approval"

    existing_plan = db.scalar(
        select(Artifact)
        .where(
            Artifact.version_id == version.id,
            Artifact.type == "implementation_plan",
        )
        .limit(1)
    )
    if existing_plan is None:
        db.add(
            Artifact(
                project_id=project.id,
                version_id=version.id,
                type="implementation_plan",
                title=f"Implementation plan v{version.number}",
                body=plan_md,
            )
        )
    db.add(
        Approval(
            project_id=project.id,
            requirement_version_id=version.id,
            type="plan",
            status="open",
        )
    )
    db.add(
        AuditEvent(
            project_id=project.id,
            actor_type="user",
            actor_id="owner",
            action="requirements.submitted",
            entity_type="requirement_version",
            entity_id=version.id,
        )
    )
    db.commit()

    refreshed = load_version(db, version_id)
    assert refreshed
    return _version_out(db, refreshed)


@router.post("/requirement-versions/{version_id}/skip-to-plan", response_model=RequirementVersionOut)
def skip_to_plan(version_id: str, db: Session = Depends(get_db)) -> RequirementVersionOut:
    version = load_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Version not found"))
    if version.status != "open":
        raise HTTPException(status_code=409, detail=error_dict("invalid_state", "Version is not open"))

    waived = waive_all_pending(db, version_id)
    order = next_sort_order(db, version_id)
    db.add(
        RequirementItem(
            version_id=version_id,
            type="constraint",
            title="Product Owner skipped remaining prompts",
            body=(
                "The Product Owner waived remaining Analyst prompts and requested plan submission. "
                f"{waived} prompt(s) were marked waived."
            ),
            severity="info",
            sort_order=order,
        )
    )
    db.add(
        AuditEvent(
            project_id=version.project_id,
            actor_type="user",
            actor_id="owner",
            action="requirements.skipped_to_plan",
            entity_type="requirement_version",
            entity_id=version_id,
            payload_redacted={"waived_count": waived},
        )
    )
    db.flush()
    refreshed = load_version(db, version_id)
    assert refreshed
    return _submit_plan_for_version(db, refreshed)


@router.post("/requirement-versions/{version_id}/regenerate-plan", response_model=RequirementVersionOut)
def regenerate_plan(version_id: str, db: Session = Depends(get_db)) -> RequirementVersionOut:
    version = load_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Version not found"))
    if version.status not in ("open", "awaiting_approval", "approved"):
        raise HTTPException(
            status_code=409,
            detail=error_dict(
                "invalid_state",
                "Plan can only be refreshed while open, awaiting approval, or after approval",
            ),
        )
    persist_plan_markdown(db, version)
    db.add(
        AuditEvent(
            project_id=version.project_id,
            actor_type="user",
            actor_id="owner",
            action="requirements.plan_regenerated",
            entity_type="requirement_version",
            entity_id=version_id,
        )
    )
    db.commit()
    refreshed = load_version(db, version_id)
    assert refreshed
    return _version_out(db, refreshed)


@router.post("/requirement-versions/{version_id}/submit", response_model=RequirementVersionOut)
def submit_version(version_id: str, db: Session = Depends(get_db)) -> RequirementVersionOut:
    version = load_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Version not found"))
    if version.status != "open":
        raise HTTPException(status_code=409, detail=error_dict("invalid_state", "Version is not open"))
    return _submit_plan_for_version(db, version)