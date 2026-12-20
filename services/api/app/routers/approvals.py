from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.tables import (
    Approval,
    Artifact,
    AuditEvent,
    Project,
    RepositoryBinding,
    RequirementMessage,
    RequirementVersion,
)
from app.schemas.approvals import ApprovalDecision, ApprovalOut
from app.schemas.common import error_dict
from app.services.factory import (
    reject_architecture_gate,
    reject_review_gate,
    resume_after_gate,
    resume_stagnation,
)
from app.services.memory import remember
from app.services.requirements_helpers import load_version, refresh_plan_if_stale
from app.services.security_scan import merge_block_reason

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.get("", response_model=list[ApprovalOut])
def list_approvals(
    status: str = Query(default="open"),
    db: Session = Depends(get_db),
) -> list[ApprovalOut]:
    query = select(Approval)
    if status == "decided":
        query = query.where(Approval.status.in_(("approved", "rejected"))).order_by(
            Approval.decided_at.desc(), Approval.created_at.desc()
        )
    else:
        query = query.where(Approval.status == status).order_by(Approval.created_at.desc())
    rows = db.scalars(query).all()
    result: list[ApprovalOut] = []
    stale_updated = False
    for row in rows:
        project = db.get(Project, row.project_id)
        summary = None
        if row.type == "architecture" and row.task_id:
            artifacts = db.scalars(
                select(Artifact)
                .where(
                    Artifact.task_id == row.task_id,
                    Artifact.type.in_(("openapi", "adr")),
                )
                .order_by(Artifact.created_at)
            ).all()
            if artifacts:
                summary = "\n\n".join(f"# {item.title}\n\n{item.body}" for item in artifacts)
            elif row.notes:
                summary = row.notes
        elif row.type == "merge" and row.task_id:
            review = db.scalar(
                select(Artifact)
                .where(Artifact.task_id == row.task_id, Artifact.type == "review")
                .order_by(Artifact.created_at.desc())
            )
            if review:
                summary = f"# {review.title}\n\n{review.body}"
            elif row.notes:
                summary = row.notes
            binding = db.get(RepositoryBinding, row.project_id)
            if binding and binding.pull_request_url:
                link = f"Pull request into develop: {binding.pull_request_url}"
                summary = f"{link}\n\n{summary}" if summary else link
        elif row.type == "stagnation":
            summary = row.notes
        elif row.requirement_version_id:
            version = load_version(db, row.requirement_version_id)
            if version:
                if row.type == "plan" and refresh_plan_if_stale(db, version):
                    stale_updated = True
                summary = version.plan_summary
        result.append(
            ApprovalOut(
                id=row.id,
                project_id=row.project_id,
                requirement_version_id=row.requirement_version_id,
                type=row.type,
                status=row.status,
                notes=row.notes,
                created_at=row.created_at,
                decided_at=row.decided_at,
                project_name=project.name if project else None,
                plan_summary=summary,
            )
        )
    if stale_updated:
        db.commit()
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

    if approval.type == "merge" and body.decision == "approved":
        reason = merge_block_reason(db, approval.project_id)
        if reason:
            raise HTTPException(status_code=409, detail=error_dict("merge_blocked", reason))

    project = db.get(Project, approval.project_id)
    version = None
    if approval.requirement_version_id:
        version = db.get(RequirementVersion, approval.requirement_version_id)

    now = datetime.now(timezone.utc)
    approval.status = body.decision
    approval.notes = body.notes
    approval.decided_at = now

    if approval.type == "architecture" and approval.task_id:
        if body.decision == "approved":
            resume_after_gate(db, approval.task_id)
        else:
            reject_architecture_gate(db, approval.task_id, body.notes)

    if approval.type == "merge" and approval.task_id:
        if body.decision == "approved":
            resume_after_gate(db, approval.task_id)
        else:
            reject_review_gate(db, approval.task_id, body.notes)

    if approval.type == "stagnation" and approval.task_id and body.decision == "approved":
        resume_stagnation(db, approval.task_id)

    if approval.type == "plan" and version and project:
        if body.decision == "approved":
            version.status = "approved"
            version.approved_at = now
            project.status = "planned"
            remember(
                db,
                scope="project",
                scope_id=project.id,
                kind="decision",
                body=(version.plan_summary or "Plan approved")[:4000],
            )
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
    summary = None
    if version and approval.requirement_version_id:
        version = load_version(db, approval.requirement_version_id)
        if version:
            summary = version.plan_summary
    return ApprovalOut(
        id=approval.id,
        project_id=approval.project_id,
        requirement_version_id=approval.requirement_version_id,
        type=approval.type,
        status=approval.status,
        notes=approval.notes,
        created_at=approval.created_at,
        decided_at=approval.decided_at,
        project_name=project.name if project else None,
        plan_summary=summary,
    )