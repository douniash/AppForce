from __future__ import annotations

import json
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import AgentPromptVersion, Project, RequirementMessage, RequirementVersion
from app.services import gateway

ANALYST_JSON_INSTRUCTION = """
Respond with a single JSON object only (no markdown fences), shaped like:
{
  "message": "your next interview question or summary for the user",
  "items": [
    {"type": "goal|audience|role|story|acceptance_criterion|constraint|integration|data_entity|open_question",
     "title": "short title",
     "body": "detail",
     "severity": "info|critical"}
  ]
}
Use type open_question with severity critical when you need a blocking answer.
Add or refine items as requirements become clear. Write all text in English.
"""


def _strip_json_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _parse_analyst_response(raw: str) -> dict:
    data = json.loads(_strip_json_fence(raw))
    if not isinstance(data, dict) or "message" not in data:
        raise ValueError("Invalid analyst JSON shape")
    data.setdefault("items", [])
    return data


def _project_context(project: Project) -> str:
    profiles = ", ".join(p.profile_key for p in project.profiles)
    return (
        f"Project: {project.name}\n"
        f"Category: {project.category}\n"
        f"Stack profiles: {profiles}\n"
        f"Budget EUR: {project.budget_eur}\n"
        f"Autonomy: {project.autonomy}\n"
    )


async def run_analyst_turn(db: Session, version: RequirementVersion, user_text: str) -> dict:
    project = db.get(Project, version.project_id)
    if not project:
        raise ValueError("Project not found")

    prompt = db.scalar(
        select(AgentPromptVersion)
        .where(AgentPromptVersion.agent_key == "analyst")
        .order_by(AgentPromptVersion.version.desc())
    )
    system = (
        (prompt.instructions if prompt else "You are a Business Analyst.")
        + "\n\nProject context:\n"
        + _project_context(project)
        + ANALYST_JSON_INSTRUCTION
    )

    history_rows = db.scalars(
        select(RequirementMessage)
        .where(RequirementMessage.version_id == version.id)
        .order_by(RequirementMessage.created_at)
    ).all()

    messages = [{"role": row.role, "content": row.content} for row in history_rows]

    raw = await gateway.complete_anthropic(
        model_class="planner",
        system=system,
        messages=messages,
        max_tokens=4096,
    )
    return _parse_analyst_response(raw)