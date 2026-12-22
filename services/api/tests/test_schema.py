from sqlalchemy import inspect, text

from app.db import Base, SessionLocal, engine
from app.models.tables import User
from app.services.schema import upgrade_schema
from tests.conftest import reset_test_schema, truncate_and_seed


def test_empty_database_reaches_migration_head(client):
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version == "0013_notification_process"
    tables = set(inspect(engine).get_table_names())
    assert "tasks" in tables
    assert "projects" in tables
    assert "memory_items" in tables
    assert "auth_sessions" in tables
    assert "auth_challenges" in tables
    assert "auth_recovery_codes" in tables
    assert "teams" in tables
    assert "team_members" in tables
    assert "api_tokens" in tables
    assert "notification_channels" in tables
    assert "billing_invoices" in tables
    assert "marketplace_installs" in tables
    assert "maintenance_tickets" in tables
    assert "ticket_messages" in tables
    assert "notification_messages" in tables
    assert "notification_investigations" in tables
    investigation_columns = {column["name"] for column in inspect(engine).get_columns("notification_investigations")}
    assert "steps" in investigation_columns
    assert "questions" in investigation_columns
    assert "cursor_agent_id" not in investigation_columns
    project_columns = {column["name"] for column in inspect(engine).get_columns("projects")}
    assert "team_id" in project_columns
    columns = {column["name"] for column in inspect(engine).get_columns("repository_bindings")}
    assert "origin" in columns
    assert "storage_choice" in columns
    user_columns = {column["name"] for column in inspect(engine).get_columns("users")}
    assert "password_hash" in user_columns
    assert "totp_enabled" in user_columns
    assert "totp_secret" in user_columns


def test_existing_database_is_stamped_without_losing_rows(client):
    reset_test_schema()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        db.add(User(email="kept@example.com", display_name="Kept"))
        db.commit()
    finally:
        db.close()

    upgrade_schema()

    db = SessionLocal()
    try:
        kept = db.query(User).filter(User.email == "kept@example.com").one()
        assert kept.display_name == "Kept"
    finally:
        db.close()
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version == "0013_notification_process"

    reset_test_schema()
    upgrade_schema()
    truncate_and_seed()
