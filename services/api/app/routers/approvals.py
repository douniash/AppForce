from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.tables import Approval, AuditEvent, Project, RequirementMessage, RequirementVersion
from app.schemas.approvals import ApprovalDecision, ApprovalOut
from app.schemas.common import error_dict

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.get("", response_model=list[ApprovalOut])
def list_approvals(
    status: str = Query(default="open"),
    db: Session = Depends(get_db),
) -> list[ApprovalOut]:
    rows = db.scalars(
        select(Approval)
        .where(Approval.status == status)
        .order_by(Approval.created_at.desc())
    ).all()
    result: list[ApprovalOut] = []
    for row in rows:
        project = db.get(Project, row.project_id)
        summary = None
        if row.requirement_version_id:
            version = db.get(RequirementVersion, row.requirement_version_id)
            summary = version.plan_summary[:500] if version and version.plan_summary else None
        result.append(
            ApprovalOut(
                id=row.id,
                project_id=row.project_id,
                requirement_version_id=row.requirement_version_id,
                type=row.type,
                status=row.status,
                notes=row.notes,
                created_at=row.created_at,
                project_name=project.name if project else None,
                plan_summary=summary,
            )
        )
    return result


@router.post("/{approval_id}/decide", response_model=ApprovalOut)
def decide_approval(
    approval_id: str, body: ApprovalDecision, db: Session = Depends(get_db)
) -> ApprovalOut:
    approval = db.get(Approval, approval_id)
    if not approval:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Approval not found"))
    if approval.status != "open":
        raise HTTPException(status_code=409, detail=error_dict("already_decided", "Approval closed"))

    project = db.get(Project, approval.project_id)
    version = None
    if approval.requirement_version_id:
        version = db.get(RequirementVersion, approval.requirement_version_id)

    now = datetime.now(timezone.utc)
    approval.status = body.decision
    approval.notes = body.notes
    approval.decided_at = now

    if approval.type == "plan" and version and project:
        if body.decision == "approved":
            version.status = "approved"
            version.approved_at = now
            project.status = "planned"
        else:
            version.status = "open"
            project.status = "requirements"
            if body.notes:
                db.add(
                    RequirementMessage(
                        version_id=version.id,
                        role="assistant",
                        content=f"Plan rejected. Notes from Product Owner: {body.notes}",
                    )
                )

    db.add(
        AuditEvent(
            project_id=approval.project_id,
            actor_type="user",
            actor_id="owner",
            action=f"approval.{body.decision}",
            entity_type="approval",
            entity_id=approval.id,
            payload_redacted={"type": approval.type},
        )
    )
    db.commit()

    project = db.get(Project, approval.project_id)
    summary = version.plan_summary if version else None
    return ApprovalOut(
        id=approval.id,
        project_id=approval.project_id,
        requirement_version_id=approval.requirement_version_id,
        type=approval.type,
        status=approval.status,
        notes=approval.notes,
        created_at=approval.created_at,
        project_name=project.name if project else None,
        plan_summary=summary[:500] if summary else None,
    )