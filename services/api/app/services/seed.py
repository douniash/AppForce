from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.tables import (
    AgentDefinition,
    AgentPromptVersion,
    StackProfile,
    User,
    WorkflowTemplate,
)
from app.services.factory_templates import (
    EXISTING_CHANGE_TEMPLATE,
    NEW_MOBILE_TEMPLATE,
    NEW_WEB_API_TEMPLATE,
    TICKET_CHANGE_TEMPLATE,
)
from app.services.teams import ensure_default_team

CODER_SUFFIX = (
    "When you change code that can be run, built, or type-checked, the platform will run "
    "the profile test command. Do not claim the work is done. Finish by listing the files "
    "you changed inside your ownership and the artifact ids you produced."
)

STACK_ROWS = [
    {
        "key": "web-next",
        "status": "active",
        "targets": ["node"],
        "test_command": "npm test",
        "build_command": "npm run build",
        "sandbox_image": "node:22",
        "contract_artifact_type": "screen_contract",
    },
    {
        "key": "rest-fastapi",
        "status": "active",
        "targets": ["python"],
        "test_command": "pytest",
        "build_command": "ruff check .",
        "sandbox_image": "python:3.12-slim",
        "contract_artifact_type": "openapi",
    },
    {
        "key": "mobile-flutter",
        "status": "active",
        "targets": ["android"],
        "test_command": "flutter test",
        "build_command": "flutter build apk --debug",
        "sandbox_image": "appforge-mobile-flutter:3.50.3",
        "contract_artifact_type": "screen_contract",
    },
    {
        "key": "mobile-maui",
        "status": "deferred",
        "targets": ["android", "windows"],
        "test_command": "dotnet test",
        "build_command": "dotnet build -f <target-tfm>",
        "sandbox_image": "appforge-mobile-maui:8.0",
        "contract_artifact_type": "screen_contract",
    },
    {
        "key": "fabric-powerbi",
        "status": "deferred",
        "targets": [],
        "test_command": None,
        "build_command": None,
        "sandbox_image": None,
        "contract_artifact_type": "semantic_model",
    },
]

AGENT_ROWS = [
    ("analyst", "Business Analyst", "planner", 1.5, 15, "none", ["plan"]),
    ("architect", "Solution Architect", "planner", 1.5, 15, "none", ["openapi", "adr"]),
    (
        "developer",
        "Developer",
        "coder",
        3.0,
        30,
        "declared_ownership",
        ["implementation"],
    ),
    (
        "mobile_developer",
        "Mobile Developer",
        "coder",
        3.0,
        30,
        "declared_ownership",
        ["mobile_build"],
    ),
    ("qa", "QA Engineer", "coder", 3.0, 30, "declared_ownership", ["test_report"]),
    ("reviewer", "Code Reviewer", "planner", 1.5, 15, "none", ["review"]),
    (
        "ticket_agent",
        "Ticket Agent",
        "coder",
        3.0,
        30,
        "declared_ownership",
        ["implementation"],
    ),
    (
        "notification_agent",
        "Notification Agent",
        "planner",
        1.5,
        15,
        "declared_ownership",
        ["implementation"],
    ),
    ("data_bi", "Data / BI", "planner", 1.5, 15, "none", []),
]


def _agent_tools(key: str) -> list[str]:
    common = ["read_requirements", "request_approval"]
    mapping = {
        "analyst": ["write_requirement_items"],
        "architect": ["write_artifact", "declare_tasks"],
        "developer": ["git_worktree", "write_files", "run_sandbox"],
        "mobile_developer": ["git_worktree", "write_files", "run_sandbox"],
        "qa": ["write_files", "run_sandbox", "write_artifact"],
        "reviewer": ["write_artifact"],
        "ticket_agent": ["git_worktree", "write_files"],
        "notification_agent": ["write_files"],
        "data_bi": [],
    }
    return common + mapping.get(key, [])


def _agent_profiles(key: str) -> list[str]:
    if key in ("developer",):
        return ["web-next", "rest-fastapi"]
    if key == "mobile_developer":
        return ["mobile-flutter", "mobile-maui"]
    if key == "data_bi":
        return []
    return ["web-next", "rest-fastapi", "mobile-flutter", "mobile-maui"]


def _prompt_for(key: str, role: str) -> str:
    base = f"You are the {role} agent for AppForge AI. Follow platform tools and task ownership rules."
    if key == "analyst":
        return base + " Conduct structured requirements interviews and write requirement items."
    if key == "architect":
        return base + " Produce contracts, ADR entries, and implementation plans."
    if key in ("developer", "mobile_developer", "qa"):
        return base + " " + CODER_SUFFIX
    if key == "reviewer":
        return base + " Review changes against requirements and produce approve or request-changes decisions."
    if key == "ticket_agent":
        return (
            base
            + " Carry out the maintenance ticket on its own branch. "
            + "Ask the user only when the ticket cannot be done safely without an answer. "
            + "Conversation is optional."
        )
    if key == "notification_agent":
        return (
            base
            + " Investigate a recorded notification, show the process, "
            + "and ask only the questions required to solve it."
        )
    if key == "data_bi":
        return base + " Reserved for Fabric phase."
    return base


def ensure_seed_data(db: Session) -> None:
    user = db.scalar(select(User).where(User.email == settings.owner_email))
    if not user:
        db.add(
            User(
                email=settings.owner_email,
                display_name=settings.owner_display_name,
            )
        )
        db.flush()
    ensure_default_team(db)

    for row in STACK_ROWS:
        existing = db.get(StackProfile, row["key"])
        if not existing:
            db.add(StackProfile(**row))
        else:
            existing.status = row["status"]
            existing.targets = row["targets"]
            existing.test_command = row["test_command"]
            existing.build_command = row["build_command"]
            existing.sandbox_image = row["sandbox_image"]
            existing.contract_artifact_type = row["contract_artifact_type"]

    for key, role, model_class, max_cost, max_minutes, policy, artifacts in AGENT_ROWS:
        agent = db.get(AgentDefinition, key)
        status = "disabled" if key == "data_bi" else "active"
        if not agent:
            agent = AgentDefinition(
                key=key,
                role=role,
                model_class=model_class,
                allowed_profiles=_agent_profiles(key),
                allowed_tools=_agent_tools(key),
                max_cost_eur_per_task=max_cost,
                max_runtime_minutes=max_minutes,
                write_paths_policy=policy,
                approval_rules=[],
                expected_artifacts=artifacts,
                status=status,
            )
            db.add(agent)
            db.flush()
            db.add(
                AgentPromptVersion(
                    agent_key=key,
                    version=1,
                    instructions=_prompt_for(key, role),
                    created_by="system",
                )
            )
        else:
            agent.allowed_profiles = _agent_profiles(key)

    for spec in (NEW_WEB_API_TEMPLATE, NEW_MOBILE_TEMPLATE, EXISTING_CHANGE_TEMPLATE, TICKET_CHANGE_TEMPLATE):
        template = db.get(WorkflowTemplate, spec["key"])
        if not template:
            db.add(
                WorkflowTemplate(
                    key=spec["key"],
                    name=spec["name"],
                    profile_keys=spec["profile_keys"],
                    definition=spec["definition"],
                )
            )
        else:
            template.name = spec["name"]
            template.profile_keys = spec["profile_keys"]
            template.definition = spec["definition"]

    db.commit()