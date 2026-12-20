"""Solution architect: turn the approved plan into an OpenAPI contract and an ADR."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import AgentPromptVersion, Artifact, Project, RequirementVersion
from app.services import gateway
from app.services.analyst import _extract_json_object
from app.services.cost import record_usage
from app.services.memory import context_block, remember
from app.services.sandbox import workspace_dir

ARCHITECT_MAX_TOKENS = 12000
_PLAN_LIMIT = 16000

ARCHITECT_JSON_INSTRUCTION = """
Respond with ONE JSON object only. No markdown fence and no text before or after it.
Schema: {"summary":"one sentence","openapi":{"openapi":"3.0.3","info":{"title":"","version":"0.1.0"},"paths":{},"components":{"schemas":{}}},"adr":"short markdown"}
Rules:
- At most 6 paths and compact schemas. No examples, no descriptions longer than one line.
- openapi.paths must be a non-empty object.
- adr is under 400 words.
- Match the approved product. English only.
"""


def _parse_contract(raw: str) -> dict:
    try:
        data = _extract_json_object(raw)
    except ValueError as exc:
        snippet = raw.strip().replace("\n", " ")[:240]
        raise ValueError(f"Architect response is not valid JSON ({exc}). Starts with: {snippet}") from exc
    openapi = data.get("openapi")
    adr = data.get("adr")
    if isinstance(openapi, str):
        openapi = json.loads(openapi)
    if not isinstance(openapi, dict) or not openapi.get("paths"):
        raise ValueError("Architect response is missing an OpenAPI paths object")
    if not isinstance(adr, str) or not adr.strip():
        raise ValueError("Architect response is missing the ADR")
    summary = str(data.get("summary") or "API contract ready for review.")
    return {"summary": summary[:500], "openapi": openapi, "adr": adr.strip()}


def _plan_excerpt(version: RequirementVersion) -> str:
    plan = (version.plan_summary or "").strip()
    if len(plan) > _PLAN_LIMIT:
        plan = plan[:_PLAN_LIMIT] + "\n\n[plan truncated for the architect prompt]"
    items = [
        item
        for item in sorted(version.items, key=lambda i: i.sort_order)
        if item.type not in ("interaction",)
    ]
    lines = []
    for item in items[:40]:
        lines.append(f"- [{item.type}] {item.title}: {item.body[:400]}")
    catalog = "\n".join(lines)
    return f"{plan}\n\n## Catalog\n{catalog}"


def write_contract(
    db: Session,
    *,
    project: Project,
    version: RequirementVersion,
    feedback: str | None = None,
    root: Path | None = None,
) -> dict:
    prompt = db.scalar(
        select(AgentPromptVersion)
        .where(AgentPromptVersion.agent_key == "architect")
        .order_by(AgentPromptVersion.version.desc())
    )
    system = (prompt.instructions if prompt else "You are the Solution Architect.") + ARCHITECT_JSON_INSTRUCTION
    user = "Approved implementation plan:\n\n" + _plan_excerpt(version)
    memory = context_block(db, project_id=project.id, agent_key="architect", query=version.plan_summary or "")
    if memory:
        user += "\n\n" + memory
    if feedback and feedback.strip():
        user += "\n\nThe Product Owner rejected the previous contract. Revise it.\n" + feedback.strip()

    usage: dict = {}
    raw = asyncio.run(
        gateway.complete_anthropic(
            model_class="planner",
            system=system,
            messages=[{"role": "user", "content": user}],
            max_tokens=ARCHITECT_MAX_TOKENS,
            timeout_seconds=180.0,
            usage_out=usage,
        )
    )
    if usage.get("model"):
        record_usage(
            db,
            project_id=project.id,
            model=str(usage["model"]),
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
            agent_key="architect",
            cache_read_tokens=int(usage.get("cache_read_tokens", 0)),
            cache_write_tokens=int(usage.get("cache_write_tokens", 0)),
        )
    parsed = _parse_contract(raw)
    root = root or workspace_dir(project.id)
    contract_path = root / "contracts" / "openapi.json"
    adr_path = root / "docs" / "adr" / "0001-api-contract.md"
    contract_path.parent.mkdir(parents=True, exist_ok=True)
    adr_path.parent.mkdir(parents=True, exist_ok=True)
    contract_path.write_text(json.dumps(parsed["openapi"], indent=2), encoding="utf-8")
    adr_path.write_text(parsed["adr"], encoding="utf-8")
    remember(db, scope="project", scope_id=project.id, kind="adr", body=parsed["adr"])
    parsed["openapi_text"] = contract_path.read_text(encoding="utf-8")
    return parsed


SCREEN_JSON_INSTRUCTION = """
Respond with ONE JSON object only. No markdown fence and no text before or after it.
Schema: {"summary":"one sentence","screen_contract":{"screens":[{"name":"","route":"","api":["GET /bookings"]}]},"adr":"short markdown"}
Rules:
- At most 4 screens. Each screen names the OpenAPI paths it calls.
- screen_contract.screens must be a non-empty array.
- adr is under 400 words.
- Match the approved product. English only.
"""


def write_screen_contract(
    db: Session,
    *,
    project: Project,
    version: RequirementVersion,
    feedback: str | None = None,
    root: Path | None = None,
) -> dict:
    prompt = db.scalar(
        select(AgentPromptVersion)
        .where(AgentPromptVersion.agent_key == "architect")
        .order_by(AgentPromptVersion.version.desc())
    )
    system = (prompt.instructions if prompt else "You are the Solution Architect.") + SCREEN_JSON_INSTRUCTION
    user = "Approved implementation plan:\n\n" + _plan_excerpt(version)
    openapi = db.scalar(
        select(Artifact.body)
        .where(Artifact.project_id == project.id, Artifact.type == "openapi")
        .order_by(Artifact.created_at.desc())
    )
    if openapi:
        user += "\n\nApproved OpenAPI paths:\n" + openapi[:4000]
    if feedback and feedback.strip():
        user += "\n\nThe Product Owner rejected the previous screen contract. Revise it.\n" + feedback.strip()

    usage: dict = {}
    raw = asyncio.run(
        gateway.complete_anthropic(
            model_class="planner",
            system=system,
            messages=[{"role": "user", "content": user}],
            max_tokens=ARCHITECT_MAX_TOKENS,
            timeout_seconds=180.0,
            usage_out=usage,
        )
    )
    if usage.get("model"):
        record_usage(
            db,
            project_id=project.id,
            model=str(usage["model"]),
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
            agent_key="architect",
            cache_read_tokens=int(usage.get("cache_read_tokens", 0)),
            cache_write_tokens=int(usage.get("cache_write_tokens", 0)),
        )
    data = _extract_json_object(raw)
    screen = data.get("screen_contract")
    adr = data.get("adr")
    if isinstance(screen, str):
        screen = json.loads(screen)
    if not isinstance(screen, dict) or not screen.get("screens"):
        raise ValueError("Architect response is missing screen_contract.screens")
    if not isinstance(adr, str) or not adr.strip():
        raise ValueError("Architect response is missing the ADR")
    root = root or workspace_dir(project.id)
    contract_path = root / "contracts" / "screens.json"
    adr_path = root / "docs" / "adr" / "0002-screen-contract.md"
    contract_path.parent.mkdir(parents=True, exist_ok=True)
    adr_path.parent.mkdir(parents=True, exist_ok=True)
    contract_path.write_text(json.dumps(screen, indent=2), encoding="utf-8")
    adr_path.write_text(adr.strip(), encoding="utf-8")
    remember(db, scope="project", scope_id=project.id, kind="adr", body=adr.strip())
    return {
        "summary": str(data.get("summary") or "Screen contract ready for review.")[:500],
        "screen_text": contract_path.read_text(encoding="utf-8"),
        "adr": adr.strip(),
    }
