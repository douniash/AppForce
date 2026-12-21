"""Local marketplace catalog. Items install into this workspace only."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import AgentDefinition, AgentPromptVersion, MarketplaceInstall, WorkflowTemplate

CATALOG = [
    {
        "key": "docs_writer",
        "kind": "agent",
        "name": "Docs writer",
        "summary": "Writes a short project note after review. Uses the cheap model class.",
    },
    {
        "key": "review_only",
        "kind": "workflow",
        "name": "Review only",
        "summary": "A one-step workflow that runs the reviewer on an existing change.",
    },
]


def catalog(db: Session) -> list[dict]:
    installed = {row.catalog_key for row in db.scalars(select(MarketplaceInstall))}
    return [{**item, "installed": item["key"] in installed} for item in CATALOG]


def install(db: Session, catalog_key: str, user_id: str) -> dict:
    item = next((row for row in CATALOG if row["key"] == catalog_key), None)
    if item is None:
        raise ValueError("Unknown marketplace item")
    if db.scalar(select(MarketplaceInstall).where(MarketplaceInstall.catalog_key == catalog_key)):
        raise ValueError("Already installed")
    if item["kind"] == "agent":
        if db.get(AgentDefinition, catalog_key) is None:
            db.add(
                AgentDefinition(
                    key=catalog_key,
                    role="Docs writer",
                    model_class="cheap",
                    allowed_profiles=["web-next", "rest-fastapi", "mobile-flutter"],
                    allowed_tools=["read_file", "write_file"],
                    max_cost_eur_per_task=0.5,
                    max_runtime_minutes=10,
                    status="active",
                    expected_artifacts=["project_note"],
                )
            )
            db.add(
                AgentPromptVersion(
                    agent_key=catalog_key,
                    version=1,
                    instructions="Write a short project note from the latest review. Do not change application code.",
                    created_by="marketplace",
                )
            )
    else:
        if db.get(WorkflowTemplate, catalog_key) is None:
            db.add(
                WorkflowTemplate(
                    key=catalog_key,
                    name=item["name"],
                    profile_keys=["web-next", "rest-fastapi", "mobile-flutter"],
                    definition={
                        "nodes": [
                            {
                                "key": "review",
                                "agent_key": "reviewer",
                                "title": "Code review",
                                "depends_on": [],
                                "ownership_globs": [],
                            }
                        ],
                        "gates": [{"after": "review", "approval_type": "merge"}],
                    },
                )
            )
    db.add(MarketplaceInstall(catalog_key=catalog_key, installed_by=user_id))
    db.flush()
    return {**item, "installed": True}
