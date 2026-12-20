from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import AgentPromptVersion, Project, RequirementMessage, RequirementVersion
from app.services import gateway
from app.services.cost import record_usage

ANALYST_MAX_TOKENS = 8192

ANALYST_JSON_INSTRUCTION = """
Respond with ONE minified JSON object only (no markdown). Schema:
{"message":"short summary for the user","interactions":[{"key":"id","label":"?","input_type":"text|textarea|single_choice|multi_choice","options":[],"required":true}],"items":[{"type":"goal|audience|role|story|acceptance_criterion|constraint|integration|data_entity|open_question","title":"t","body":"d","severity":"info|critical"}]}
Rules: message <= 350 chars. Max 2 new items and max 3 interactions per turn. Prefer interactions for user input. English only. No extra prose outside JSON.
"""


def _strip_json_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _extract_json_object(text: str) -> dict:
    """Parse analyst output even when the model adds prose around the JSON."""
    cleaned = _strip_json_fence(text)
    attempts = [cleaned]
    start = cleaned.find("{")
    if start > 0:
        attempts.append(cleaned[start:])

    decoder = json.JSONDecoder()
    for candidate in attempts:
        if not candidate:
            continue
        try:
            data = json.loads(candidate)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
        if candidate.lstrip().startswith("{"):
            try:
                data, _end = decoder.raw_decode(candidate.lstrip())
                if isinstance(data, dict):
                    return data
            except json.JSONDecodeError:
                pass

    match = re.search(r"\{[\s\S]*\}", cleaned)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass

    raise ValueError("Analyst response is not valid JSON")


def _unescape_json_string(value: str) -> str:
    try:
        return json.loads(f'"{value}"')
    except json.JSONDecodeError:
        return value.replace("\\n", "\n").replace('\\"', '"')


def _salvage_truncated_json(text: str) -> dict:
    """Recover when the model hits max_tokens mid-JSON."""
    start = text.find("{")
    if start >= 0:
        fragment = text[start:]
        closers = [
            "",
            '"}',
            '"}],"items":[]}',
            '"}],"interactions":[],"items":[]}',
            '"}],"interactions":[],"items":[]}',
        ]
        for suffix in closers:
            try:
                data = json.loads(fragment + suffix)
                if isinstance(data, dict) and data.get("message"):
                    return _normalize_parsed(data)
            except json.JSONDecodeError:
                continue

    match = re.search(r'"message"\s*:\s*"((?:[^"\\]|\\.)*)', text, re.DOTALL)
    if match:
        message = _unescape_json_string(match.group(1))
        return _normalize_parsed(
            {
                "message": message,
                "interactions": [],
                "items": [],
            }
        )

    raise ValueError(
        "The analyst response could not be processed. Please try again — a shorter answer may help."
    )


def _normalize_parsed(data: dict) -> dict:
    if "message" not in data:
        raise ValueError("Invalid analyst JSON shape: missing message")
    data.setdefault("items", [])
    data.setdefault("interactions", [])
    if not isinstance(data["items"], list):
        data["items"] = []
    if not isinstance(data["interactions"], list):
        data["interactions"] = []
    return data


def parse_analyst_response(raw: str) -> dict:
    if not raw or not raw.strip():
        raise ValueError("Analyst returned an empty response")
    try:
        return _normalize_parsed(_extract_json_object(raw))
    except ValueError:
        return _salvage_truncated_json(_strip_json_fence(raw))


def _project_context(project: Project) -> str:
    profiles = ", ".join(p.profile_key for p in project.profiles)
    return (
        f"Project: {project.name}\n"
        f"Category: {project.category}\n"
        f"Stack profiles: {profiles}\n"
        f"Budget EUR: {project.budget_eur}\n"
        f"Autonomy: {project.autonomy}\n"
    )


def prepare_analyst_request(db: Session, version: RequirementVersion) -> tuple[str, list[dict[str, str]]]:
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
    from app.services.memory import context_block

    memory = context_block(db, project_id=project.id, agent_key="analyst", query=project.name)
    if memory:
        system += "\n\n" + memory

    history_rows = db.scalars(
        select(RequirementMessage)
        .where(RequirementMessage.version_id == version.id)
        .order_by(RequirementMessage.created_at)
    ).all()

    messages = [{"role": row.role, "content": row.content} for row in history_rows]
    return system, messages


def _record_gateway_usage(db: Session, project_id: str, usage: dict) -> None:
    if not usage.get("model"):
        return
    record_usage(
        db,
        project_id=project_id,
        model=str(usage["model"]),
        input_tokens=int(usage.get("input_tokens", 0)),
        output_tokens=int(usage.get("output_tokens", 0)),
        agent_key="analyst",
        cache_read_tokens=int(usage.get("cache_read_tokens", 0)),
        cache_write_tokens=int(usage.get("cache_write_tokens", 0)),
    )


async def stream_analyst_raw(
    db: Session, version: RequirementVersion, usage_out: dict | None = None
) -> AsyncIterator[str]:
    system, messages = prepare_analyst_request(db, version)
    async for chunk in gateway.stream_anthropic(
        model_class="planner",
        system=system,
        messages=messages,
        max_tokens=ANALYST_MAX_TOKENS,
        usage_out=usage_out,
    ):
        yield chunk


async def run_analyst_turn(db: Session, version: RequirementVersion, user_text: str) -> dict:
    system, messages = prepare_analyst_request(db, version)
    usage: dict = {}
    raw = await gateway.complete_anthropic(
        model_class="planner",
        system=system,
        messages=messages,
        max_tokens=ANALYST_MAX_TOKENS,
        usage_out=usage,
    )
    if usage:
        _record_gateway_usage(db, version.project_id, usage)
    return parse_analyst_response(raw)