"""Platform tests use appforge_test only. The live appforge database is never opened."""

from __future__ import annotations

import os

TEST_DATABASE_URL = "postgresql+psycopg://appforge:123456@127.0.0.1:5432/appforge_test"
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.config import settings
from app.db import SessionLocal, engine
from app.main import app
from app.services.seed import ensure_seed_data

if not settings.database_url.endswith("/appforge_test"):
    raise RuntimeError("Refusing to run tests outside the appforge_test database")


def _admin_engine():
    return create_engine(
        "postgresql+psycopg://appforge:123456@127.0.0.1:5432/appforge",
        isolation_level="AUTOCOMMIT",
    )


def ensure_test_database() -> None:
    admin = _admin_engine()
    try:
        with admin.connect() as connection:
            exists = connection.execute(
                text("SELECT 1 FROM pg_database WHERE datname = 'appforge_test'")
            ).scalar()
            if not exists:
                connection.execute(text("CREATE DATABASE appforge_test OWNER appforge"))
    finally:
        admin.dispose()


def reset_test_schema() -> None:
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))


def truncate_and_seed() -> None:
    tables = [
        "task_dependencies",
        "tool_calls",
        "checkpoints",
        "cost_reservations",
        "jobs",
        "usage_records",
        "memory_items",
        "notification_messages",
        "notification_investigations",
        "notifications",
        "notification_channels",
        "billing_invoice_lines",
        "billing_invoices",
        "marketplace_installs",
        "approvals",
        "artifacts",
        "requirement_items",
        "requirement_messages",
        "requirement_versions",
        "project_profiles",
        "repository_bindings",
        "tasks",
        "workflow_runs",
        "audit_events",
        "ticket_messages",
        "maintenance_tickets",
        "projects",
        "team_members",
        "teams",
        "agent_prompt_versions",
        "agent_definitions",
        "workflow_templates",
        "stack_profiles",
        "secret_refs",
        "eval_runs",
        "auth_recovery_codes",
        "auth_challenges",
        "api_tokens",
        "auth_sessions",
        "users",
    ]
    with engine.begin() as connection:
        existing = {
            row[0]
            for row in connection.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
        }
        present = [name for name in tables if name in existing]
        if present:
            connection.execute(text("TRUNCATE " + ", ".join(present) + " CASCADE"))
    db = SessionLocal()
    try:
        ensure_seed_data(db)
    finally:
        db.close()


@pytest.fixture(scope="session")
def client():
    ensure_test_database()
    reset_test_schema()
    with TestClient(app) as test_client:
        yield test_client
    engine.dispose()


TEST_OWNER_PASSWORD = "test-password-ok"


@pytest.fixture(autouse=True)
def isolated_database(client):
    truncate_and_seed()
    setup = client.post("/auth/setup", json={"password": TEST_OWNER_PASSWORD})
    assert setup.status_code == 200, setup.text
    yield
