"""Apply Alembic migrations. Existing databases created before migrations are stamped, not rebuilt."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.config import settings
from app.db import engine

BASELINE_REVISION = "0001_baseline"
_API_ROOT = Path(__file__).resolve().parents[2]

_REQUIRED_TABLES = {
    "agent_definitions",
    "agent_prompt_versions",
    "approvals",
    "artifacts",
    "audit_events",
    "checkpoints",
    "cost_reservations",
    "eval_runs",
    "jobs",
    "notifications",
    "project_profiles",
    "projects",
    "repository_bindings",
    "requirement_items",
    "requirement_messages",
    "requirement_versions",
    "secret_refs",
    "stack_profiles",
    "task_dependencies",
    "tasks",
    "tool_calls",
    "usage_records",
    "users",
    "workflow_runs",
    "workflow_templates",
}
_REQUIRED_TASK_COLUMNS = {
    "last_error_signature",
    "error_repeat_count",
    "checkpoint_id",
    "source_key",
    "instruction",
}


def _alembic_config() -> Config:
    config = Config(str(_API_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", settings.database_url)
    config.set_main_option("script_location", str(_API_ROOT / "alembic"))
    return config


def upgrade_schema() -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "alembic_version" not in tables and "projects" in tables:
        missing_tables = sorted(_REQUIRED_TABLES - tables)
        task_columns = {column["name"] for column in inspector.get_columns("tasks")} if "tasks" in tables else set()
        missing_columns = sorted(_REQUIRED_TASK_COLUMNS - task_columns)
        if missing_tables or missing_columns:
            raise RuntimeError(
                "Existing database is missing schema required by the baseline migration: "
                + ", ".join(missing_tables + missing_columns)
            )
        command.stamp(_alembic_config(), BASELINE_REVISION)
    command.upgrade(_alembic_config(), "head")
