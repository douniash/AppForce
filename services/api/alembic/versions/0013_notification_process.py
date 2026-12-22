"""Notification investigation process and questions

Revision ID: 0013_notification_process
Revises: 0012_notification_agent
Create Date: 2026-12-21 15:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0013_notification_process"
down_revision: Union[str, Sequence[str], None] = "0012_notification_agent"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "notification_investigations" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("notification_investigations")}
    if "status" not in columns:
        op.add_column(
            "notification_investigations",
            sa.Column("status", sa.String(length=32), nullable=False, server_default="idle"),
        )
    if "steps" not in columns:
        op.add_column(
            "notification_investigations",
            sa.Column("steps", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        )
    if "questions" not in columns:
        op.add_column(
            "notification_investigations",
            sa.Column("questions", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        )
    if "pending_files" not in columns:
        op.add_column(
            "notification_investigations",
            sa.Column("pending_files", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        )
    if "resolution" not in columns:
        op.add_column("notification_investigations", sa.Column("resolution", sa.Text(), nullable=True))
    if "cursor_agent_id" in columns:
        op.drop_column("notification_investigations", "cursor_agent_id")


def downgrade() -> None:
    op.add_column(
        "notification_investigations",
        sa.Column("cursor_agent_id", sa.String(length=80), nullable=True),
    )
    op.drop_column("notification_investigations", "resolution")
    op.drop_column("notification_investigations", "pending_files")
    op.drop_column("notification_investigations", "questions")
    op.drop_column("notification_investigations", "steps")
    op.drop_column("notification_investigations", "status")
