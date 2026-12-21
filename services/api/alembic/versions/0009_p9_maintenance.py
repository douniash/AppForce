"""P9 maintenance tickets and local uploaded repositories

Revision ID: 0009_p9_maintenance
Revises: 0008_p8_platform
Create Date: 2026-12-21 11:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0009_p9_maintenance"
down_revision: Union[str, Sequence[str], None] = "0008_p8_platform"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    project_columns = {column["name"] for column in inspector.get_columns("projects")} if "projects" in tables else set()
    if "profiles_confirmed" not in project_columns:
        op.add_column(
            "projects",
            sa.Column("profiles_confirmed", sa.Boolean(), nullable=False, server_default=sa.true()),
        )
    if "repository_bindings" in tables:
        op.alter_column("repository_bindings", "github_owner", existing_type=sa.String(length=128), nullable=True)
        op.alter_column("repository_bindings", "github_repo", existing_type=sa.String(length=200), nullable=True)
        op.alter_column("repository_bindings", "remote_url", existing_type=sa.String(length=512), nullable=True)
        binding_columns = {column["name"] for column in inspector.get_columns("repository_bindings")}
        if "storage_choice" not in binding_columns:
            op.add_column("repository_bindings", sa.Column("storage_choice", sa.String(length=16), nullable=True))
    run_columns = {column["name"] for column in inspector.get_columns("workflow_runs")} if "workflow_runs" in tables else set()
    if "ticket_id" not in run_columns:
        op.add_column("workflow_runs", sa.Column("ticket_id", sa.String(length=36), nullable=True))
    if "maintenance_tickets" not in tables:
        op.create_table(
            "maintenance_tickets",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("body", sa.Text(), nullable=False),
            sa.Column("kind", sa.String(length=16), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("branch", sa.String(length=128), nullable=True),
            sa.Column("plan_summary", sa.Text(), nullable=True),
            sa.Column("run_id", sa.String(length=36), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.PrimaryKeyConstraint("id"),
        )


def downgrade() -> None:
    op.drop_table("maintenance_tickets")
    op.drop_column("workflow_runs", "ticket_id")
    op.alter_column("repository_bindings", "remote_url", existing_type=sa.String(length=512), nullable=False)
    op.alter_column("repository_bindings", "github_repo", existing_type=sa.String(length=200), nullable=False)
    op.alter_column("repository_bindings", "github_owner", existing_type=sa.String(length=128), nullable=False)
    op.drop_column("repository_bindings", "storage_choice")
    op.drop_column("projects", "profiles_confirmed")
