"""Agent performance scores. The orchestrator does not change permissions from these numbers."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import AgentDefinition, Task, UsageRecord


def agent_scores(db: Session) -> list[dict]:
    agents = db.scalars(select(AgentDefinition).order_by(AgentDefinition.key)).all()
    tasks = db.scalars(select(Task)).all()
    usage = db.scalars(select(UsageRecord)).all()
    cost_by_task: dict[str, float] = {}
    for row in usage:
        if row.task_id:
            cost_by_task[row.task_id] = cost_by_task.get(row.task_id, 0.0) + float(row.cost_eur)

    scores = []
    for agent in agents:
        owned = [task for task in tasks if task.agent_key == agent.key and task.status in {"passed", "failed", "blocked"}]
        passed = [task for task in owned if task.status == "passed"]
        first_pass = [task for task in passed if not task.source_key and (task.error_repeat_count or 0) == 0]
        costs = [cost_by_task.get(task.id, float(task.actual_eur or 0)) for task in owned]
        scores.append(
            {
                "agent_key": agent.key,
                "tasks": len(owned),
                "success_rate": round(len(passed) / len(owned), 3) if owned else 0.0,
                "first_pass_rate": round(len(first_pass) / len(owned), 3) if owned else 0.0,
                "avg_cost_eur": round(sum(costs) / len(costs), 4) if costs else 0.0,
            }
        )
    return scores
