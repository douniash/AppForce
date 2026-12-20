"""repository binding origin for connected repos

Revision ID: 0003_p6_repo_origin
Revises: 0002_p5_memory
Create Date: 2026-12-20 15:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_p6_repo_origin"
down_revision: Union[str, Sequence[str], None] = "0002_p5_memory"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("repository_bindings")}
    if "origin" in columns:
        return
    op.add_column(
        "repository_bindings",
        sa.Column("origin", sa.String(length=16), nullable=False, server_default="created"),
    )


def downgrade() -> None:
    op.drop_column("repository_bindings", "origin")
