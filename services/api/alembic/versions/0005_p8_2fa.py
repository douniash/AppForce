"""totp two-factor auth

Revision ID: 0005_p8_2fa
Revises: 0004_p8_auth
Create Date: 2026-12-21 09:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0005_p8_2fa"
down_revision: Union[str, Sequence[str], None] = "0004_p8_auth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("users")}
    if "totp_enabled" not in columns:
        op.add_column(
            "users",
            sa.Column("totp_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    if "totp_secret" not in columns:
        op.add_column("users", sa.Column("totp_secret", sa.String(length=64), nullable=True))
    if "totp_pending_secret" not in columns:
        op.add_column("users", sa.Column("totp_pending_secret", sa.String(length=64), nullable=True))
    tables = set(inspector.get_table_names())
    if "auth_challenges" not in tables:
        op.create_table(
            "auth_challenges",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("token_hash"),
        )
    if "auth_recovery_codes" not in tables:
        op.create_table(
            "auth_recovery_codes",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("code_hash", sa.String(length=64), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )


def downgrade() -> None:
    op.drop_table("auth_recovery_codes")
    op.drop_table("auth_challenges")
    op.drop_column("users", "totp_pending_secret")
    op.drop_column("users", "totp_secret")
    op.drop_column("users", "totp_enabled")
