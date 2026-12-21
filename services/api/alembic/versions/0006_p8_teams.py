"""teams and membership roles

Revision ID: 0006_p8_teams
Revises: 0005_p8_2fa
Create Date: 2026-12-21 10:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0006_p8_teams"
down_revision: Union[str, Sequence[str], None] = "0005_p8_2fa"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "teams" not in tables:
        op.create_table(
            "teams",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("name", sa.String(length=200), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
    if "team_members" not in tables:
        op.create_table(
            "team_members",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("team_id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("role", sa.String(length=16), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["team_id"], ["teams.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("team_id", "user_id", name="uq_team_member"),
        )
    columns = {column["name"] for column in inspector.get_columns("projects")}
    if "team_id" not in columns:
        op.add_column("projects", sa.Column("team_id", sa.String(length=36), nullable=True))
        op.create_foreign_key("fk_projects_team_id", "projects", "teams", ["team_id"], ["id"])


def downgrade() -> None:
    op.drop_constraint("fk_projects_team_id", "projects", type_="foreignkey")
    op.drop_column("projects", "team_id")
    op.drop_table("team_members")
    op.drop_table("teams")
