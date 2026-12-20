from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.tables import AgentDefinition, AgentPromptVersion, AuditEvent
from app.schemas.agents import AgentOut, AgentPatch, AgentScoreOut
from app.schemas.common import error_dict
from app.services.scores import agent_scores

router = APIRouter(prefix="/agents", tags=["agents"])


def _agent_out(db: Session, agent: AgentDefinition) -> AgentOut:
    latest = db.scalar(
        select(AgentPromptVersion)
        .where(AgentPromptVersion.agent_key == agent.key)
        .order_by(AgentPromptVersion.version.desc())
    )
    return AgentOut(
        key=agent.key,
        role=agent.role,
        model_class=agent.model_class,
        allowed_profiles=agent.allowed_profiles,
        allowed_tools=agent.allowed_tools,
        max_cost_eur_per_task=float(agent.max_cost_eur_per_task),
        max_runtime_minutes=agent.max_runtime_minutes,
        max_retries=agent.max_retries,
        write_paths_policy=agent.write_paths_policy,
        status=agent.status,
        prompt_version=latest.version if latest else None,
    )


@router.get("", response_model=list[AgentOut])
def list_agents(db: Session = Depends(get_db)) -> list[AgentOut]:
    agents = db.scalars(select(AgentDefinition).order_by(AgentDefinition.key)).all()
    return [_agent_out(db, a) for a in agents]


@router.get("/scores", response_model=list[AgentScoreOut])
def list_agent_scores(db: Session = Depends(get_db)) -> list[AgentScoreOut]:
    return [AgentScoreOut(**row) for row in agent_scores(db)]


@router.patch("/{agent_key}", response_model=AgentOut)
def patch_agent(agent_key: str, body: AgentPatch, db: Session = Depends(get_db)) -> AgentOut:
    agent = db.get(AgentDefinition, agent_key)
    if not agent:
        raise HTTPException(status_code=404, detail=error_dict("not_found", "Agent not found"))

    if body.max_cost_eur_per_task is not None:
        agent.max_cost_eur_per_task = body.max_cost_eur_per_task
    if body.max_runtime_minutes is not None:
        agent.max_runtime_minutes = body.max_runtime_minutes
    if body.max_retries is not None:
        agent.max_retries = body.max_retries
    if body.status is not None:
        if body.status not in ("active", "disabled"):
            raise HTTPException(
                status_code=422,
                detail=error_dict("invalid_status", "Status must be active or disabled"),
            )
        agent.status = body.status

    db.add(
        AuditEvent(
            actor_type="user",
            actor_id="owner",
            action="agent.updated",
            entity_type="agent",
            entity_id=agent_key,
            payload_redacted=body.model_dump(exclude_none=True),
        )
    )
    db.commit()
    db.refresh(agent)
    return _agent_out(db, agent)