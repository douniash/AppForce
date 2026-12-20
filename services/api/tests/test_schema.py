from sqlalchemy import inspect, text

from app.db import Base, SessionLocal, engine
from app.models.tables import User
from app.services.schema import upgrade_schema
from tests.conftest import reset_test_schema, truncate_and_seed


def test_empty_database_reaches_migration_head(client):
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version == "0003_p6_repo_origin"
    tables = set(inspect(engine).get_table_names())
    assert "tasks" in tables
    assert "projects" in tables
    assert "memory_items" in tables
    columns = {column["name"] for column in inspect(engine).get_columns("repository_bindings")}
    assert "origin" in columns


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
    assert version == "0003_p6_repo_origin"

    reset_test_schema()
    upgrade_schema()
    truncate_and_seed()
