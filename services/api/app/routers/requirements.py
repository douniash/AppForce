from fastapi import APIRouter, Depends, HTTPException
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
from app.services.interactions import apply_answers, format_user_turn, new_interaction_body
from app.services.requirements_helpers import (
    build_plan_markdown,
    critical_open_count,
    load_version,
    next_sort_order,
    version_to_dict,
)

router = APIRouter(tags=["requirements"])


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
        raise HTTPException(
            status_code=exc.status_code or 503,
            detail=error_dict(exc.code, exc.message),
        ) from exc
    except (ValueError, Exception) as exc:
        raise HTTPException(
            status_code=502,
            detail=error_dict("analyst_parse_error", str(exc)),
        ) from exc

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


@router.post("/projects/{project_id}/requirement-sessions", response_model=RequirementSessionOut)
async def start_session(project_id: str, db: Session = Depends(get_db)) -> RequirementSessionOut:
    project = db.scalar(
        select(Project).options(selectinload(Project.profiles)).where(Project.id == project_id)
    )
    if not project:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Project not found"))
    if project.status == "archived":
        raise HTTPException(status_code=409, detail=error_dict("archived", "Project is archived"))

    open_version = db.scalar(
        select(RequirementVersion).where(
            RequirementVersion.project_id == project_id,
            RequirementVersion.status == "open",
        )
    )
    if not open_version:
        number = db.scalar(
            select(func.max(RequirementVersion.number)).where(
                RequirementVersion.project_id == project_id
            )
        )
        open_version = RequirementVersion(
            project_id=project_id,
            number=(number or 0) + 1,
            status="open",
        )
        db.add(open_version)
        db.flush()
        db.add(
            RequirementMessage(
                version_id=open_version.id,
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
                entity_id=open_version.id,
            )
        )

    db.commit()
    version = load_version(db, open_version.id)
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


@router.post("/requirement-versions/{version_id}/submit", response_model=RequirementVersionOut)
def submit_version(version_id: str, db: Session = Depends(get_db)) -> RequirementVersionOut:
    version = load_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Version not found"))
    if version.status != "open":
        raise HTTPException(status_code=409, detail=error_dict("invalid_state", "Version is not open"))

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
    plan_md = build_plan_markdown(project, version)
    version.plan_summary = plan_md
    version.status = "awaiting_approval"
    project.status = "awaiting_plan_approval"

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