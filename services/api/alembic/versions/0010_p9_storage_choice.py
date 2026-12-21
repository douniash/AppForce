"""Add storage_choice for uploaded maintenance repositories

Revision ID: 0010_p9_storage_choice
Revises: 0009_p9_maintenance
Create Date: 2026-12-21 11:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0010_p9_storage_choice"
down_revision: Union[str, Sequence[str], None] = "0009_p9_maintenance"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "repository_bindings" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("repository_bindings")}
    if "storage_choice" not in columns:
        op.add_column("repository_bindings", sa.Column("storage_choice", sa.String(length=16), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "repository_bindings" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("repository_bindings")}
    if "storage_choice" in columns:
        op.drop_column("repository_bindings", "storage_choice")
